package eu.autosignly;

import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;

import java.io.IOException;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.function.Consumer;

import eu.autosignly.Models.ApiClient;
import eu.autosignly.Models.Attachment;
import eu.autosignly.Models.Document;
import eu.autosignly.Models.Party;
import eu.autosignly.Models.PartyAddress;
import eu.autosignly.Models.Signer;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

/**
 * Runs against a real HTTP server from the JDK rather than a mocked client, so
 * the transport — headers, multipart framing, retries — is exercised too.
 */
class AutosignlyClientTest {

    private HttpServer server;
    private AutosignlyClient client;
    private final List<Recorded> calls = new ArrayList<>();

    record Recorded(String method, String path, String query, String body, java.net.http.HttpHeaders headers) {}

    private Consumer<HttpExchange> handler = exchange -> respond(exchange, 200, "{}");

    @BeforeEach
    void start() throws IOException {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/", exchange -> {
            byte[] body = exchange.getRequestBody().readAllBytes();
            calls.add(new Recorded(
                    exchange.getRequestMethod(),
                    exchange.getRequestURI().getPath(),
                    exchange.getRequestURI().getQuery(),
                    new String(body, StandardCharsets.UTF_8),
                    java.net.http.HttpHeaders.of(exchange.getRequestHeaders(), (a, b) -> true)));
            handler.accept(exchange);
        });
        server.start();

        client = AutosignlyClient.builder("api_key_test", "api_sct_test")
                .baseUrl("http://127.0.0.1:" + server.getAddress().getPort() + "/api")
                .maxRetries(0)
                .build();
    }

    @AfterEach
    void stop() {
        server.stop(0);
    }

    private void answer(int status, String json) {
        handler = exchange -> respond(exchange, status, json);
    }

    private static void respond(HttpExchange exchange, int status, String json) {
        try {
            byte[] body = json.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().add("Content-Type", "application/json");
            exchange.sendResponseHeaders(status, body.length);
            exchange.getResponseBody().write(body);
            exchange.close();
        } catch (IOException e) {
            throw new IllegalStateException(e);
        }
    }

    @Test
    void sendsTheCredentialsAsHeaders() {
        answer(200, "{\"valid\":true}");

        assertThat(client.validateCredentials()).isTrue();
        assertThat(calls.get(0).path()).isEqualTo("/api/publics/v1/api-key");
        assertThat(calls.get(0).headers().firstValue("x-api-key")).contains("api_key_test");
        assertThat(calls.get(0).headers().firstValue("x-api-secret")).contains("api_sct_test");
    }

    @Test
    void invalidCredentialsDoNotThrow() {
        answer(200, "{\"valid\":false}");
        assertThat(client.validateCredentials()).isFalse();
    }

    @Test
    void describeCredentialsReportsTheEnvironment() {
        answer(200, "{\"valid\":true,\"companyId\":\"co-1\",\"companyName\":\"Test Company\",\"environmentId\":\"env-1\",\"environmentType\":\"SANDBOX\"}");

        var credentials = client.describeCredentials();

        assertThat(calls.get(0).path()).endsWith("/credentials");
        assertThat(credentials.companyId()).isEqualTo("co-1");
        assertThat(credentials.environmentType()).isEqualTo("SANDBOX");
        assertThat(credentials.companyName()).isEqualTo("Test Company");
    }

    @Test
    void listDocumentsParsesThePageAndRepeatsTheStatusFilter() {
        answer(200, """
                {"content":[{"id":"d-1","name":"Umowa","status":"SIGNED","tags":[{"id":"t","name":"x"}]}],
                 "page":{"number":1,"size":5,"totalElements":6,"totalPages":2}}""");

        var page = client.listDocuments(1, 5, List.of("SIGNED", "GENERATED"));

        assertThat(calls.get(0).query()).isEqualTo("page=1&size=5&status=SIGNED&status=GENERATED");
        assertThat(page.totalElements()).isEqualTo(6);
        assertThat(page.content().get(0).name()).isEqualTo("Umowa");
        assertThat(page.content().get(0).tags().get(0).name()).isEqualTo("x");
        assertThat(page.hasNext()).isFalse();
    }

    @Test
    void listDocumentsRepeatsTheTagFilter() {
        answer(200, """
                {"content":[],"page":{"number":0,"size":20,"totalElements":0,"totalPages":0}}""");

        client.listDocuments(0, 20, List.of("SIGNED"), List.of("tag-1", "tag-2"));

        assertThat(calls.get(0).query())
                .isEqualTo("page=0&size=20&status=SIGNED&tagId=tag-1&tagId=tag-2");
    }

    @Test
    void iterateDocumentsFollowsThePages() {
        AtomicInteger call = new AtomicInteger();
        handler = exchange -> {
            int page = call.getAndIncrement();
            respond(exchange, 200, """
                    {"content":[{"id":"d-%d"}],"page":{"number":%d,"size":1,"totalElements":2,"totalPages":2}}"""
                    .formatted(page, page));
        };

        List<String> ids = new ArrayList<>();
        client.iterateDocuments(1, null).forEach(document -> ids.add(document.id()));

        assertThat(ids).containsExactly("d-0", "d-1");
    }

    @Test
    void getDocumentReadsSignerResponsesAndTheFileLink() {
        answer(200, """
                {"id":"d-1","status":"SIGNED","fileUrl":"http://files.test/d-1.pdf",
                 "signerResponses":[{"email":"signer1@example.com","signingOrder":1,"country":"PL"}]}""");

        Document document = client.getDocument("d-1");

        assertThat(document.fileUrl()).isEqualTo("http://files.test/d-1.pdf");
        assertThat(document.signers()).singleElement()
                .satisfies(signer -> {
                    assertThat(signer.email()).isEqualTo("signer1@example.com");
                    assertThat(signer.signingOrder()).isEqualTo(1);
                });
    }

    @Test
    void getDocumentReportsWhichSignersHaveSigned() {
        // The only per-signer progress the API carries: the document status says
        // whether everyone is done, not who.
        answer(200, """
                {"id":"d-1","status":"SIGNING_IN_PROGRESS","signerResponses":[
                 {"email":"signer1@example.com","signingOrder":1,"signedAt":"2026-05-06T09:31:14Z"},
                 {"email":"signer2@example.com","signingOrder":2}]}""");

        Document document = client.getDocument("d-1");

        assertThat(document.signers().get(0).signedAt()).isEqualTo("2026-05-06T09:31:14Z");
        assertThat(document.signers().get(1).signedAt()).isNull();
    }

    @Test
    void downloadDocumentResolvesAFreshLinkAndFetchesTheBytes() {
        handler = exchange -> {
            if (exchange.getRequestURI().getPath().endsWith("/documents/d-1")) {
                respond(exchange, 200, "{\"id\":\"d-1\",\"fileUrl\":\"http://127.0.0.1:"
                        + server.getAddress().getPort() + "/files/d-1.pdf\"}");
            } else {
                try {
                    byte[] pdf = {37, 80, 68, 70};
                    exchange.sendResponseHeaders(200, pdf.length);
                    exchange.getResponseBody().write(pdf);
                    exchange.close();
                } catch (IOException e) {
                    throw new IllegalStateException(e);
                }
            }
        };

        assertThat(client.downloadDocument("d-1")).containsExactly(37, 80, 68, 70);
    }

    @Test
    void downloadDocumentReportsADocumentWithNoFile() {
        answer(200, "{\"id\":\"d-1\"}");

        assertThatThrownBy(() -> client.downloadDocument("d-1"))
                .isInstanceOf(AutosignlyException.NotFound.class)
                .hasMessageContaining("no file");
    }

    @Test
    void getDocumentExposesTheSandboxSigningLinkOfEachSigner() {
        answer(200, "{\"id\":\"d-10\",\"signerResponses\":["
                + "{\"email\":\"a@example.com\",\"signingOrder\":1},"
                + "{\"email\":\"b@example.com\",\"signingOrder\":2,"
                + "\"sandboxSignUrl\":\"https://sign.example/b\"}]}");

        Models.Document document = client.getDocument("d-10");

        assertThat(document.signers().get(0).sandboxSignUrl()).isNull();
        assertThat(document.signers().get(1).sandboxSignUrl())
                .isEqualTo("https://sign.example/b");
    }

    @Test
    void uploadAndSignPostsThePdfAndTheRequestAsMultipart() {
        answer(200, "{\"documentId\":\"d-9\",\"signers\":[{\"email\":\"a@example.com\","
                + "\"sandboxSignUrl\":\"https://sign.example/d-9\"}]}");

        Models.SigningRequestResult result = client.uploadAndSign(
                new byte[] {37, 80, 68, 70},
                "Umowa",
                "umowa.pdf",
                AutosignlyClient.SigningOptions
                        .of(List.of(Signer.of("Test", "Signer", "a@example.com", "PL").withOrder(1)))
                        .withSignature(Constants.SignatureType.SES, Constants.SignatureMode.SIGNATURES_CARD));

        assertThat(result.documentId()).isEqualTo("d-9");
        assertThat(result.signers().get(0).sandboxSignUrl()).isEqualTo("https://sign.example/d-9");
        Recorded call = calls.get(0);
        assertThat(call.headers().firstValue("content-type")).hasValueSatisfying(
                type -> assertThat(type).startsWith("multipart/form-data; boundary=autosignly-"));
        assertThat(call.body())
                .contains("name=\"file\"; filename=\"umowa.pdf\"")
                .contains("name=\"request\"")
                .contains("\"signatureMode\":\"SIGNATURES_CARD\"")
                .contains("\"order\":1");
    }

    @Test
    void getSignaturePolicyAsksForTheCountryOfTheSigner() {
        answer(200, """
                {"country":"DE","defaultPolicy":false,
                 "signatureTypes":[{"type":"AES","verificationMethods":["SMS"]},{"type":"SES"}]}""");

        var policy = client.getSignaturePolicy("DE");

        assertThat(calls.get(0).path()).isEqualTo("/api/publics/v1/signature-policies/DE");
        assertThat(policy.country()).isEqualTo("DE");
        assertThat(policy.signatureTypes().get(0).verificationMethods()).containsExactly("SMS");
        // An entry with no verificationMethods must not blow up — SES and QES never carry any.
        assertThat(policy.signatureTypes().get(1).verificationMethods()).isEmpty();
    }

    @Test
    void listSmsCountriesParsesDialingPrefixes() {
        answer(200, "[{\"countryCode\":\"PL\",\"name\":\"Poland\",\"dialingPrefix\":\"+48\"}]");

        var countries = client.listSmsCountries();

        assertThat(calls.get(0).path()).isEqualTo("/api/publics/v1/sms-countries");
        assertThat(countries).singleElement().satisfies(country -> {
            assertThat(country.countryCode()).isEqualTo("PL");
            assertThat(country.dialingPrefix()).isEqualTo("+48");
        });
    }

    @Test
    void uploadPdfStoresTheDocumentWithoutSendingIt() {
        answer(200, "{\"documentId\":\"d-7\"}");

        String documentId = client.uploadPdf(new byte[] {37, 80, 68, 70}, "Umowa", "umowa.pdf");

        assertThat(documentId).isEqualTo("d-7");
        Recorded call = calls.get(0);
        assertThat(call.path()).isEqualTo("/api/publics/v1/documents");
        assertThat(call.body())
                .contains("name=\"file\"; filename=\"umowa.pdf\"")
                .contains("{\"documentName\":\"Umowa\"}")
                .doesNotContain("signers");
    }

    @Test
    void listAttachmentsParsesTheMergeOrder() {
        answer(200, """
                [{"id":"att-1","orderIndex":0,"fileName":"photo.jpg","format":"JPEG","sizeBytes":482913,
                  "sha256":"9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
                  "pageCount":1,"status":"READY","fileUrl":"http://files.test/att-1.pdf"},
                 {"id":"att-2","orderIndex":1,"fileName":"annex.pdf","format":"PDF","status":"READY"}]""");

        var attachments = client.listAttachments("d-1");

        assertThat(calls.get(0).path()).isEqualTo("/api/publics/v1/documents/d-1/attachments");
        assertThat(attachments).extracting(Attachment::id).containsExactly("att-1", "att-2");
        assertThat(attachments).extracting(Attachment::orderIndex).containsExactly(0, 1);
        assertThat(attachments.get(0).sizeBytes()).isEqualTo(482913L);
        assertThat(attachments.get(0).pageCount()).isEqualTo(1);
        assertThat(attachments.get(1).pageCount()).isNull();
    }

    @Test
    void addAttachmentPostsTheFileAsMultipart() {
        answer(200, "{\"id\":\"att-1\",\"orderIndex\":0,\"fileName\":\"photo.jpg\",\"status\":\"READY\"}");

        Attachment attachment = client.addAttachment("d-1", new byte[] {-1, -40, -1, -32}, "photo.jpg");

        assertThat(attachment.id()).isEqualTo("att-1");
        Recorded call = calls.get(0);
        assertThat(call.method()).isEqualTo("POST");
        assertThat(call.path()).isEqualTo("/api/publics/v1/documents/d-1/attachments");
        assertThat(call.headers().firstValue("content-type")).hasValueSatisfying(
                type -> assertThat(type).startsWith("multipart/form-data; boundary=autosignly-"));
        assertThat(call.body())
                .contains("name=\"file\"; filename=\"photo.jpg\"")
                .contains("Content-Type: image/jpeg")
                .doesNotContain("name=\"request\"");
    }

    @Test
    void deleteAttachmentTargetsTheAttachment() {
        answer(204, "");

        client.deleteAttachment("d-1", "att-1");

        assertThat(calls.get(0).method()).isEqualTo("DELETE");
        assertThat(calls.get(0).path()).isEqualTo("/api/publics/v1/documents/d-1/attachments/att-1");
    }

    @Test
    void downloadAttachmentFollowsTheConvertedFileLink() {
        handler = exchange -> {
            if (exchange.getRequestURI().getPath().endsWith("/attachments")) {
                respond(exchange, 200, "[{\"id\":\"att-1\",\"fileUrl\":\"http://127.0.0.1:"
                        + server.getAddress().getPort() + "/files/att-1.pdf\"}]");
            } else {
                try {
                    byte[] pdf = {37, 80, 68, 70};
                    exchange.sendResponseHeaders(200, pdf.length);
                    exchange.getResponseBody().write(pdf);
                    exchange.close();
                } catch (IOException e) {
                    throw new IllegalStateException(e);
                }
            }
        };

        assertThat(client.downloadAttachment("d-1", "att-1")).containsExactly(37, 80, 68, 70);
    }

    @Test
    void downloadAttachmentReportsAnAttachmentThatIsNotConvertedYet() {
        answer(200, "[{\"id\":\"att-1\",\"status\":\"FAILED\"}]");

        assertThatThrownBy(() -> client.downloadAttachment("d-1", "att-1"))
                .isInstanceOf(AutosignlyException.NotFound.class)
                .hasMessageContaining("not converted");
    }

    @Test
    void reportsTheVersionOfTheJarInTheUserAgent() {
        answer(200, "{\"valid\":true}");

        client.validateCredentials();

        // The version is filtered into client.properties from the pom, so an
        // unfiltered resource or a missing one shows up here rather than in a
        // support ticket about a caller "running an unknown version".
        assertThat(calls.get(0).headers().firstValue("user-agent"))
                .hasValueSatisfying(agent -> assertThat(agent)
                        .startsWith("autosignly-java/")
                        .doesNotContain("unknown")
                        .doesNotContain("${")
                        .matches("autosignly-java/\\d+\\.\\d+\\.\\d+(-SNAPSHOT)?"));
    }

    @Test
    void aRetriedWriteRepeatsTheSameIdempotencyKey() {
        AtomicInteger call = new AtomicInteger();
        handler = exchange -> {
            boolean first = call.getAndIncrement() == 0;
            respond(exchange, first ? 503 : 200, first ? "{}" : "{\"id\":\"t-1\",\"name\":\"Umowy\"}");
        };
        client = AutosignlyClient.builder("api_key_test", "api_sct_test")
                .baseUrl("http://127.0.0.1:" + server.getAddress().getPort() + "/api")
                .maxRetries(1)
                .build();

        client.createTag("Umowy");

        // A retry that invents a new key is invisible to the server's deduplication,
        // so the write would happen twice — the header would be there and mean nothing.
        assertThat(calls).hasSize(2);
        assertThat(calls.get(1).headers().firstValue("Idempotency-Key"))
                .isEqualTo(calls.get(0).headers().firstValue("Idempotency-Key"))
                .isNotEmpty();
    }

    @Test
    void aWriteCarriesAnIdempotencyKeyAndAReadDoesNot() {
        answer(200, "{\"id\":\"t-1\",\"name\":\"Umowy\"}");

        client.createTag("Umowy");
        client.listTags(0, 20);

        assertThat(calls.get(0).headers().firstValue("idempotency-key")).isPresent();
        assertThat(calls.get(1).headers().firstValue("idempotency-key")).isEmpty();
    }

    @Test
    void mapsStatusCodesOntoTypedExceptions() {
        record Case(int status, Class<? extends AutosignlyException> expected) {}
        for (Case testCase : List.of(
                new Case(401, AutosignlyException.Authentication.class),
                new Case(403, AutosignlyException.PermissionDenied.class),
                new Case(404, AutosignlyException.NotFound.class),
                new Case(400, AutosignlyException.Validation.class),
                new Case(500, AutosignlyException.Server.class))) {
            answer(testCase.status(), "{\"errorType\":\"X\",\"errorId\":\"e-1\",\"info\":\"nope\"}");

            assertThatThrownBy(() -> client.getDocument("d-1"))
                    .isInstanceOf(testCase.expected())
                    .hasMessage("nope");
        }
    }

    @Test
    void keepsTheApiErrorDetailsOnTheException() {
        answer(400, "{\"errorType\":\"INVALID_REQUEST\",\"errorId\":\"e-7\",\"info\":\"bad signer\"}");

        assertThatThrownBy(() -> client.getDocument("d-1"))
                .isInstanceOfSatisfying(AutosignlyException.class, error -> {
                    assertThat(error.errorType()).isEqualTo("INVALID_REQUEST");
                    assertThat(error.errorId()).isEqualTo("e-7");
                });
    }

    @Test
    void aRateLimitAskingForLongerThanTheCapIsReportedNotSleptOff() {
        AutosignlyClient retrying = AutosignlyClient.builder("k", "s")
                .baseUrl("http://127.0.0.1:" + server.getAddress().getPort() + "/api")
                .maxRetries(2)
                .build();
        handler = exchange -> {
            exchange.getResponseHeaders().add("Retry-After", "600");
            respond(exchange, 429, "{}");
        };

        assertThatThrownBy(() -> retrying.getDocument("d-1"))
                .isInstanceOfSatisfying(AutosignlyException.RateLimit.class,
                        error -> assertThat(error.retryAfter()).isEqualTo(600));
        assertThat(calls).hasSize(1);
    }

    @Test
    void retriesAServerErrorAndReturnsTheEventualSuccess() {
        AutosignlyClient retrying = AutosignlyClient.builder("k", "s")
                .baseUrl("http://127.0.0.1:" + server.getAddress().getPort() + "/api")
                .maxRetries(2)
                .build();
        AtomicInteger call = new AtomicInteger();
        handler = exchange -> respond(exchange,
                call.getAndIncrement() == 0 ? 503 : 200,
                call.get() == 1 ? "{}" : "{\"id\":\"d-1\"}");

        assertThat(retrying.getDocument("d-1").id()).isEqualTo("d-1");
        assertThat(calls).hasSize(2);
    }

    @Test
    void setDocumentTagsReplacesTheWholeSet() {
        answer(200, "[{\"id\":\"t-1\",\"name\":\"test-tag\"}]");

        var tags = client.setDocumentTags("d-1", null, List.of("test-tag", "policy"));

        assertThat(calls.get(0).method()).isEqualTo("PUT");
        assertThat(calls.get(0).body()).contains("\"names\":[\"test-tag\",\"policy\"]");
        assertThat(tags).singleElement().satisfies(tag -> assertThat(tag.name()).isEqualTo("test-tag"));
    }

    private static final String PARTY_JSON = """
            {"id":"party-1","type":"COMPANY","name":"Test Company","taxId":"1234567890",
             "email":"contact@example.com","phone":"+48000000000",
             "createdAt":"2026-08-27T08:14:31Z",
             "address":{"street":"Test Street","number":"1/2","postalCode":"00-000",
                        "city":"Test City","countryCode":"PL"}}
            """;

    @Test
    void listPartiesPagesAndFilters() {
        answer(200, "{\"content\":[" + PARTY_JSON + "],"
                + "\"page\":{\"number\":1,\"size\":50,\"totalElements\":101,\"totalPages\":3}}");

        var page = client.listParties(1, 50, "test", Constants.PartyType.COMPANY);

        assertThat(calls.get(0).path()).isEqualTo("/api/publics/v1/parties");
        assertThat(calls.get(0).query())
                .contains("page=1").contains("size=50").contains("name=test").contains("type=COMPANY");
        assertThat(page.hasNext()).isTrue();
        assertThat(page.content()).singleElement().satisfies(party -> {
            assertThat(party.id()).isEqualTo("party-1");
            assertThat(party.taxId()).isEqualTo("1234567890");
            assertThat(party.address().postalCode()).isEqualTo("00-000");
            assertThat(party.address().countryCode()).isEqualTo("PL");
        });
    }

    @Test
    void listPartiesWithoutFiltersSendsOnlyPaging() {
        answer(200, "{\"content\":[],\"page\":{\"number\":0,\"size\":20}}");

        client.listParties();

        assertThat(calls.get(0).query()).doesNotContain("name=").doesNotContain("type=");
    }

    @Test
    void getPartyReadsAPerson() {
        answer(200, "{\"id\":\"party-2\",\"type\":\"PERSON\",\"name\":\"Person\",\"firstname\":\"Test\"}");

        Party party = client.getParty("party-2");

        assertThat(calls.get(0).path()).isEqualTo("/api/publics/v1/parties/party-2");
        assertThat(party.type()).isEqualTo(Constants.PartyType.PERSON);
        assertThat(party.firstname()).isEqualTo("Test");
        assertThat(party.taxId()).isNull();
        assertThat(party.address()).isNull();
    }

    @Test
    void getPartyOnAnUnknownIdIsANotFound() {
        answer(404, "{\"errorType\":\"NOT_FOUND\"}");

        assertThatThrownBy(() -> client.getParty("nope"))
                .isInstanceOf(AutosignlyException.NotFound.class);
    }

    @Test
    void createPartySendsTheApiFieldNamesAndOmitsServerSideOnes() {
        answer(200, PARTY_JSON);

        Party created = client.createParty(Party.company("Test Company", "1234567890", "contact@example.com",
                new PartyAddress("Test Street", "1/2", "00-000", "Test City", "PL")));

        assertThat(calls.get(0).method()).isEqualTo("POST");
        assertThat(calls.get(0).path()).isEqualTo("/api/publics/v1/parties");
        assertThat(calls.get(0).body())
                .contains("\"type\":\"COMPANY\"")
                .contains("\"taxId\":\"1234567890\"")
                .contains("\"countryCode\":\"PL\"")
                .doesNotContain("\"id\"")
                .doesNotContain("createdAt")
                .doesNotContain("\"firstname\"");
        assertThat(created.id()).isEqualTo("party-1");
    }

    @Test
    void createPersonPartyOmitsTheCompanyOnlyFields() {
        answer(200, PARTY_JSON);

        client.createParty(Party.person("Person", "Test", "signer2@example.com"));

        assertThat(calls.get(0).body())
                .contains("\"type\":\"PERSON\"")
                .contains("\"firstname\":\"Test\"")
                .doesNotContain("taxId")
                .doesNotContain("address");
    }

    @Test
    void updatePartyReplacesTheWholeParty() {
        answer(200, PARTY_JSON);

        client.updateParty("party-1", Party.company("Test Company Renamed", "1234567890", null, null));

        assertThat(calls.get(0).method()).isEqualTo("PUT");
        assertThat(calls.get(0).path()).isEqualTo("/api/publics/v1/parties/party-1");
        assertThat(calls.get(0).body()).contains("\"name\":\"Test Company Renamed\"").doesNotContain("\"id\"");
    }

    @Test
    void deletePartyIssuesADelete() {
        answer(204, "");

        client.deleteParty("party-1");

        assertThat(calls.get(0).method()).isEqualTo("DELETE");
        assertThat(calls.get(0).path()).isEqualTo("/api/publics/v1/parties/party-1");
    }

    private static final String CLIENT_JSON = """
            {"id":"client-1","name":"Test Company","nip":"1234567890","displayTaxId":"PL 123-456-78-90","country":"PL"}""";

    @Test
    void createClientSendsTheTaxIdNameAndCountry() {
        answer(201, CLIENT_JSON);

        ApiClient created = client.createClient("PL 123-456-78-90", "Test Company", "PL");

        assertThat(calls.get(0).method()).isEqualTo("POST");
        assertThat(calls.get(0).path()).isEqualTo("/api/publics/v1/clients");
        assertThat(calls.get(0).body())
                .contains("\"nip\":\"PL 123-456-78-90\"")
                .contains("\"name\":\"Test Company\"")
                .contains("\"country\":\"PL\"");
        assertThat(created).isEqualTo(
                new ApiClient("client-1", "Test Company", "1234567890", "PL 123-456-78-90", "PL"));
    }

    @Test
    void createClientLeavesTheCountryOutWhenItIsNotGiven() {
        answer(201, CLIENT_JSON);

        client.createClient("1234567890", "Test Company");

        assertThat(calls.get(0).body()).doesNotContain("country");
    }

    @Test
    void listClientsSendsThePageAndTheSort() {
        answer(200, "{\"content\":[" + CLIENT_JSON + "],\"page\":{\"number\":1,\"size\":5,\"totalElements\":6,\"totalPages\":2}}");

        var page = client.listClients(1, 5, "name,desc");

        assertThat(calls.get(0).query()).isEqualTo("page=1&size=5&sort=name,desc");
        assertThat(page.content()).extracting(ApiClient::id).containsExactly("client-1");
        assertThat(page.totalElements()).isEqualTo(6);
    }

    @Test
    void iterateClientsWalksEveryPage() {
        handler = exchange -> {
            boolean first = exchange.getRequestURI().getQuery().contains("page=0");
            respond(exchange, 200, "{\"content\":[{\"id\":\"" + (first ? "c-1" : "c-2") + "\"}],"
                    + "\"page\":{\"number\":" + (first ? 0 : 1) + ",\"size\":1,\"totalElements\":2,\"totalPages\":2}}");
        };

        assertThat(client.iterateClients(1, null)).extracting(ApiClient::id).containsExactly("c-1", "c-2");
        assertThat(calls).hasSize(2);
    }

    @Test
    void deleteClientIssuesADelete() {
        answer(204, "");

        client.deleteClient("client-1");

        assertThat(calls.get(0).method()).isEqualTo("DELETE");
        assertThat(calls.get(0).path()).isEqualTo("/api/publics/v1/clients/client-1");
    }

    @Test
    void deleteDocumentIssuesADelete() {
        answer(204, "");

        client.deleteDocument("doc-1");

        assertThat(calls.get(0).method()).isEqualTo("DELETE");
        assertThat(calls.get(0).path()).isEqualTo("/api/publics/v1/documents/doc-1");
    }

    @Test
    void forClientSendsTheVendorClientHeaderAndLeavesTheOriginalAlone() {
        answer(200, "{\"valid\":true,\"companyId\":\"vendor-1\",\"clientId\":\"client-1\"}");

        var scoped = client.forClient("client-1").describeCredentials();
        client.describeCredentials();

        assertThat(scoped.clientId()).isEqualTo("client-1");
        assertThat(calls.get(0).headers().firstValue("vendor-client")).contains("client-1");
        assertThat(calls.get(0).headers().firstValue("x-api-key")).contains("api_key_test");
        assertThat(calls.get(1).headers().firstValue("vendor-client")).isEmpty();
    }

    @Test
    void forClientRefusesABlankId() {
        assertThatThrownBy(() -> client.forClient(" ")).isInstanceOf(IllegalArgumentException.class);
    }

    @Test
    void anUnknownVendorClientIsANotFoundWithItsErrorType() {
        answer(404, "{\"errorType\":\"VENDOR_CLIENT_NOT_FOUND\",\"info\":\"Vendor client not found\"}");

        assertThatThrownBy(() -> client.forClient("client-1").getDocument("doc-1"))
                .isInstanceOfSatisfying(AutosignlyException.NotFound.class,
                        e -> assertThat(e.errorType()).isEqualTo("VENDOR_CLIENT_NOT_FOUND"));
    }

    @Test
    void listDocumentsSendsTheCancellationReasonAndTheSort() {
        answer(200, "{\"content\":[{\"id\":\"d-1\",\"cancellationReason\":\"EXPIRED\"}]}");

        var page = client.listDocuments(0, 20, null, null, "EXPIRED", "creationTimestamp,asc");

        assertThat(calls.get(0).query())
                .isEqualTo("page=0&size=20&cancellationReason=EXPIRED&sort=creationTimestamp,asc");
        assertThat(page.content().get(0).cancellationReason()).isEqualTo("EXPIRED");
    }

    @Test
    void listTagsSendsTheNameAndTheSort() {
        answer(200, "{\"content\":[]}");

        client.listTags(0, 20, "umow", "name,desc");

        assertThat(calls.get(0).query()).isEqualTo("page=0&size=20&name=umow&sort=name,desc");
    }

    @Test
    void getDocumentReportsTheRejectionAndTheLinkExpiry() {
        answer(200, """
                {"id":"d-1","cancellationReason":"REJECTED_BY_SIGNER","fileUrlExpiresAt":"2026-12-25T10:00:00Z",
                 "signerResponses":[{"email":"a@b.test","rejectedAt":"2026-12-25T09:00:00Z","rejectionReason":"Wrong amount"}]}""");

        Document document = client.getDocument("d-1");

        assertThat(document.cancellationReason()).isEqualTo("REJECTED_BY_SIGNER");
        assertThat(document.fileUrlExpiresAt()).isEqualTo("2026-12-25T10:00:00Z");
        assertThat(document.signers().get(0).rejectedAt()).isEqualTo("2026-12-25T09:00:00Z");
        assertThat(document.signers().get(0).rejectionReason()).isEqualTo("Wrong amount");
    }

    @Test
    void reportsAnUnreachableApiAsAConnectionError() {
        AutosignlyClient unreachable = AutosignlyClient.builder("k", "s")
                .baseUrl("http://127.0.0.1:1/api")
                .maxRetries(0)
                .build();

        assertThatThrownBy(() -> unreachable.getDocument("d-1"))
                .isInstanceOf(AutosignlyException.Connection.class)
                .hasMessageContaining("Could not reach");
    }
}
