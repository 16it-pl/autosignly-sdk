package eu.autosignly;

import com.fasterxml.jackson.annotation.JsonProperty;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.MethodSource;
import org.yaml.snakeyaml.Yaml;

import java.io.IOException;
import java.lang.reflect.RecordComponent;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.stream.Stream;

import static org.assertj.core.api.Assertions.assertThat;

/**
 * Contract test: every field name this client reads or sends must exist in the
 * published OpenAPI schema.
 *
 * <p>The field lists are not written by hand — they come from the record
 * components through reflection, so a model that gains or renames a field is
 * checked automatically, which a hand-kept list would never do.
 *
 * <p>Runs offline against {@code spec/autodocuments-v1.yaml}: no environment,
 * no network.
 */
class ContractTest {

    private static final Map<String, Object> SPEC = loadSpec();

    @SuppressWarnings("unchecked")
    private static Map<String, Object> loadSpec() {
        Path spec = Path.of("..", "..", "spec", "autodocuments-v1.yaml").toAbsolutePath().normalize();
        try {
            return (Map<String, Object>) new Yaml().load(Files.readString(spec));
        } catch (IOException e) {
            throw new IllegalStateException("Cannot read the API spec at " + spec, e);
        }
    }

    @SuppressWarnings("unchecked")
    private static Set<String> propertiesOf(String schema) {
        Map<String, Object> schemas =
                (Map<String, Object>) ((Map<String, Object>) SPEC.get("components")).get("schemas");
        Map<String, Object> found = (Map<String, Object>) schemas.get(schema);
        assertThat(found).as("schema %s is missing from the spec", schema).isNotNull();
        Map<String, Object> properties = (Map<String, Object>) found.get("properties");
        return properties == null ? Set.of() : new LinkedHashSet<>(properties.keySet());
    }

    /**
     * The wire names a record maps to, honouring an explicit {@code @JsonProperty}.
     *
     * <p>The annotation has to be looked up on the field and the accessor as well
     * as the component: {@code @JsonProperty} does not target record components,
     * so the compiler propagates it to the field, which is where Jackson reads it
     * from and where a naive reflection helper would miss it.
     */
    private static Set<String> wireNamesOf(Class<?> type) {
        Set<String> names = new LinkedHashSet<>();
        for (RecordComponent component : type.getRecordComponents()) {
            names.add(jsonNameOf(type, component));
        }
        return names;
    }

    private static String jsonNameOf(Class<?> type, RecordComponent component) {
        JsonProperty onComponent = component.getAnnotation(JsonProperty.class);
        if (onComponent != null) {
            return onComponent.value();
        }
        try {
            JsonProperty onField = type.getDeclaredField(component.getName()).getAnnotation(JsonProperty.class);
            if (onField != null) {
                return onField.value();
            }
        } catch (NoSuchFieldException ignored) {
            // A record always has the backing field; nothing to do if it is absent.
        }
        JsonProperty onAccessor = component.getAccessor().getAnnotation(JsonProperty.class);
        return onAccessor != null ? onAccessor.value() : component.getName();
    }

    static Stream<org.junit.jupiter.params.provider.Arguments> models() {
        return Stream.of(
                org.junit.jupiter.params.provider.Arguments.of(Models.ApiClient.class, "ClientResponse"),
                org.junit.jupiter.params.provider.Arguments.of(Models.Attachment.class, "AttachmentResponse"),
                org.junit.jupiter.params.provider.Arguments.of(Models.SignaturePolicy.class, "SignaturePolicy"),
                org.junit.jupiter.params.provider.Arguments.of(Models.AllowedSignatureType.class, "AllowedSignatureType"),
                org.junit.jupiter.params.provider.Arguments.of(Models.SmsCountry.class, "SmsCountry"),
                org.junit.jupiter.params.provider.Arguments.of(Models.Document.class, "DocumentInfoResponse"),
                org.junit.jupiter.params.provider.Arguments.of(Models.DocumentSummary.class, "DocumentListItemResponse"),
                org.junit.jupiter.params.provider.Arguments.of(Models.SignerDetails.class, "SignerResponse"),
                org.junit.jupiter.params.provider.Arguments.of(Models.SignerStatus.class, "SignerStatusResponse"),
                org.junit.jupiter.params.provider.Arguments.of(Models.Credentials.class, "CredentialsResponse"),
                org.junit.jupiter.params.provider.Arguments.of(Models.SigningRequestResult.class, "SendForSigningResponse"),
                org.junit.jupiter.params.provider.Arguments.of(Models.Tag.class, "TagResponse"),
                org.junit.jupiter.params.provider.Arguments.of(Models.PartyAddress.class, "PartyAddress"),
                org.junit.jupiter.params.provider.Arguments.of(Models.PageInfo.class, "PageInfo"),
                org.junit.jupiter.params.provider.Arguments.of(Models.Signer.class, "ExternalSignerRequest"),
                org.junit.jupiter.params.provider.Arguments.of(Models.DocumentSignedPayload.class, "DocumentSignedPayload"),
                org.junit.jupiter.params.provider.Arguments.of(Models.DocumentAllSignaturesDonePayload.class, "DocumentAllSignaturesDonePayload"),
                org.junit.jupiter.params.provider.Arguments.of(Models.DocumentCancelledPayload.class, "DocumentCancelledPayload"),
                org.junit.jupiter.params.provider.Arguments.of(Models.DocumentRestoredPayload.class, "DocumentRestoredPayload"),
                org.junit.jupiter.params.provider.Arguments.of(Models.DocumentSignedWebhook.class, "DocumentSignedWebhook"),
                org.junit.jupiter.params.provider.Arguments.of(Models.DocumentAllSignaturesDoneWebhook.class, "DocumentAllSignaturesDoneWebhook"),
                org.junit.jupiter.params.provider.Arguments.of(Models.DocumentCancelledWebhook.class, "DocumentCancelledWebhook"),
                org.junit.jupiter.params.provider.Arguments.of(Models.DocumentRestoredWebhook.class, "DocumentRestoredWebhook"),
                org.junit.jupiter.params.provider.Arguments.of(Models.WebhookRegistered.class, "WebhookRegistered"),
                org.junit.jupiter.params.provider.Arguments.of(
                        Models.WebhookConfiguration.class, "WebhookConfiguration"),
                org.junit.jupiter.params.provider.Arguments.of(Models.WebhookKey.class, "WebhookKey"));
    }

    @ParameterizedTest(name = "{0} matches {1}")
    @MethodSource("models")
    void modelOnlyUsesFieldsDeclaredInTheSchema(Class<?> model, String schema) {
        Set<String> declared = propertiesOf(schema);
        List<String> unknown = new ArrayList<>(wireNamesOf(model));
        unknown.removeAll(declared);

        assertThat(unknown)
                .as("%s uses fields the API does not know: %s", model.getSimpleName(), unknown)
                .isEmpty();
    }

    @ParameterizedTest(name = "{0} covers {1}")
    @MethodSource("models")
    void modelCoversEveryFieldOfTheSchema(Class<?> model, String schema) {
        Set<String> uncovered = propertiesOf(schema);
        uncovered.removeAll(wireNamesOf(model));

        assertThat(uncovered)
                .as("%s misses fields the API sends: %s", model.getSimpleName(), uncovered)
                .isEmpty();
    }

    static Stream<org.junit.jupiter.params.provider.Arguments> constants() {
        return Stream.of(
                org.junit.jupiter.params.provider.Arguments.of(Constants.SignatureType.class, "SignatureType"),
                org.junit.jupiter.params.provider.Arguments.of(Constants.VerificationMethod.class, "VerificationMethod"),
                org.junit.jupiter.params.provider.Arguments.of(Constants.SignatureMode.class, "SignatureMode"),
                org.junit.jupiter.params.provider.Arguments.of(Constants.SigningMode.class, "DocumentSigningMode"),
                org.junit.jupiter.params.provider.Arguments.of(Constants.SigningStatus.class, "SigningStatusV1"),
                org.junit.jupiter.params.provider.Arguments.of(Constants.DocumentStatus.class, "DocumentStatus"),
                org.junit.jupiter.params.provider.Arguments.of(Constants.EnvironmentType.class, "EnvironmentType"),
                org.junit.jupiter.params.provider.Arguments.of(Constants.PartyType.class, "PartyType"),
                org.junit.jupiter.params.provider.Arguments.of(Constants.AttachmentFormat.class, "AttachmentFormat"),
                org.junit.jupiter.params.provider.Arguments.of(Constants.AttachmentStatus.class, "DocumentAttachmentStatus"),
                org.junit.jupiter.params.provider.Arguments.of(Constants.CancellationReason.class, "CancellationReason"));
    }

    @ParameterizedTest(name = "{0} covers {1}")
    @MethodSource("constants")
    @SuppressWarnings("unchecked")
    void constantsCoverEveryValueOfTheEnum(Class<?> constants, String schema) {
        Map<String, Object> schemas =
                (Map<String, Object>) ((Map<String, Object>) SPEC.get("components")).get("schemas");
        List<String> values = (List<String>) ((Map<String, Object>) schemas.get(schema)).get("enum");

        assertThat(Arrays.stream(constants.getDeclaredFields()).map(java.lang.reflect.Field::getName).toList())
                .containsAll(values);
    }

    @Test
    void theClientRequestSchemaIsTheOneTheClientSends() {
        assertThat(propertiesOf("ClientRequest")).containsExactlyInAnyOrder("nip", "name", "country");
    }

    @Test
    @SuppressWarnings("unchecked")
    void theVendorClientHeaderIsDeclaredOnTheEndpointsThatAcceptIt() {
        Map<String, Object> paths = (Map<String, Object>) SPEC.get("paths");

        assertThat(parameterNames(paths, "/api/publics/v1/documents", "get")).contains("Vendor-Client");
        assertThat(parameterNames(paths, "/api/publics/v1/documents/{documentId}", "delete")).contains("Vendor-Client");
        assertThat(parameterNames(paths, "/api/publics/v1/clients", "get"))
                .contains("page", "size", "sort")
                .doesNotContain("Vendor-Client");
        assertThat(parameterNames(paths, "/api/publics/v1/tags", "get")).contains("name", "page", "size", "sort");
    }

    @SuppressWarnings("unchecked")
    private static List<String> parameterNames(Map<String, Object> paths, String path, String method) {
        Map<String, Object> operation = (Map<String, Object>) ((Map<String, Object>) paths.get(path)).get(method);
        return ((List<Map<String, Object>>) operation.get("parameters")).stream()
                .map(parameter -> (String) parameter.get("name"))
                .toList();
    }

    @Test
    void thePartyModelMatchesBothTheResponseAndTheRequestSchema() {
        Set<String> response = propertiesOf("Party");
        List<String> unknownInResponse = new ArrayList<>(wireNamesOf(Models.Party.class));
        unknownInResponse.removeAll(response);

        assertThat(unknownInResponse)
                .as("Party reads fields the API does not send: %s", unknownInResponse)
                .isEmpty();

        Set<String> request = propertiesOf("PartyRequest");
        List<String> unknownInRequest = new ArrayList<>(wireNamesOf(Models.Party.class));
        unknownInRequest.removeAll(request);
        unknownInRequest.removeAll(List.of("id", "createdAt"));

        assertThat(unknownInRequest)
                .as("Party sends fields the API does not accept: %s", unknownInRequest)
                .isEmpty();
    }

    @Test
    @SuppressWarnings("unchecked")
    void thePartyFiltersTheClientSendsExist() {
        Map<String, Object> parties = (Map<String, Object>) ((Map<String, Object>) SPEC.get("paths"))
                .get("/api/publics/v1/parties");
        List<Map<String, Object>> parameters =
                (List<Map<String, Object>>) ((Map<String, Object>) parties.get("get")).get("parameters");

        List<String> declared = parameters.stream().map(parameter -> (String) parameter.get("name")).toList();

        assertThat(declared).contains("name", "type", "page", "size");
    }

    @Test
    @SuppressWarnings("unchecked")
    void theDocumentFiltersTheClientSendsExist() {
        Map<String, Object> documents = (Map<String, Object>) ((Map<String, Object>) SPEC.get("paths"))
                .get("/api/publics/v1/documents");
        List<Map<String, Object>> parameters =
                (List<Map<String, Object>>) ((Map<String, Object>) documents.get("get")).get("parameters");

        List<String> declared = parameters.stream().map(parameter -> (String) parameter.get("name")).toList();

        assertThat(declared).contains("status", "tagId", "cancellationReason", "page", "size", "sort");
    }

    @Test
    void everyEndpointTheClientCallsExists() {
        @SuppressWarnings("unchecked")
        Set<String> paths = ((Map<String, Object>) SPEC.get("paths")).keySet();

        List<String> called = Arrays.asList(
                "/api/publics/v1/api-key",
                "/api/publics/v1/credentials",
                "/api/publics/v1/documents",
                "/api/publics/v1/documents/{documentId}",
                "/api/publics/v1/documents/{documentId}/attachments",
                "/api/publics/v1/signature-policies/{country}",
                "/api/publics/v1/sms-countries",
                "/api/publics/v1/documents/{documentId}/attachments/{attachmentId}",
                "/api/publics/v1/documents/signings",
                "/api/publics/v1/documents/{documentId}/signings",
                "/api/publics/v1/documents/{documentId}/tags",
                "/api/publics/v1/tags",
                "/api/publics/v1/tags/{tagId}",
                "/api/publics/v1/parties",
                "/api/publics/v1/parties/{partyId}",
                "/api/publics/v1/webhooks",
                "/api/publics/v1/clients",
                "/api/publics/v1/clients/{clientId}");

        List<String> missing = new ArrayList<>(called);
        missing.removeAll(paths);

        assertThat(missing).as("endpoints gone from the API: %s", missing).isEmpty();
    }

    @Test
    @SuppressWarnings("unchecked")
    void webhookDeliveriesAreInTheSpec() {
        Map<String, Object> webhooks = (Map<String, Object>) SPEC.get("webhooks");
        assertThat(webhooks).containsKeys(
                "DOCUMENT_SIGNED",
                "DOCUMENT_ALL_SIGNATURES_DONE",
                "DOCUMENT_CANCELLED",
                "DOCUMENT_RESTORED");

        Map<String, Object> signed = (Map<String, Object>) webhooks.get("DOCUMENT_SIGNED");
        Map<String, Object> post = (Map<String, Object>) signed.get("post");

        List<Map<String, Object>> parameters = new ArrayList<>();
        if (signed.get("parameters") != null) {
            parameters.addAll((List<Map<String, Object>>) signed.get("parameters"));
        }
        if (post.get("parameters") != null) {
            parameters.addAll((List<Map<String, Object>>) post.get("parameters"));
        }
        String signatureDescription = resolveParameterDescription(parameters, "X-Webhook-Signature");
        String timestampDescription = resolveParameterDescription(parameters, "X-Webhook-Timestamp");
        assertThat(signatureDescription).contains("HMAC-SHA256", "v1=");
        assertThat(timestampDescription).contains("300");
    }

    /**
     * The verification algorithm lives on the X-Webhook-* parameter descriptions, not on
     * the operation description — and the spec may declare a parameter inline or as a
     * {@code $ref} into {@code components.parameters} (the real generator deduplicates
     * repeated parameters that way). Resolve either shape rather than assuming one.
     */
    @SuppressWarnings("unchecked")
    private static String resolveParameterDescription(List<Map<String, Object>> parameters, String name) {
        Map<String, Object> components = (Map<String, Object>) SPEC.get("components");
        Map<String, Object> sharedParameters = (Map<String, Object>) components.get("parameters");
        for (Map<String, Object> raw : parameters) {
            Map<String, Object> param = raw;
            String ref = (String) raw.get("$ref");
            if (ref != null) {
                param = (Map<String, Object>) sharedParameters.get(ref.substring(ref.lastIndexOf('/') + 1));
            }
            if (name.equals(param.get("name"))) {
                return (String) param.get("description");
            }
        }
        throw new AssertionError("parameter " + name + " not declared on the DOCUMENT_SIGNED webhook");
    }

    @Test
    void theSigningRequestSendsOnlyFieldsTheApiAccepts() {
        Set<String> declared = propertiesOf("UploadPdfAndSignRequest");

        // Built the same way the client builds it, so the assertion covers the
        // real request rather than a restatement of it.
        var body = AutosignlyClient.SigningOptions
                .of(List.of(Models.Signer.of("A", "B", "a@b.test", "PL")))
                .withSignature("SES", "SIGNATURES_CARD")
                .withVerificationMethod("SMS")
                .withInitiator("initiator@example.com", "pl")
                .toJson(new com.fasterxml.jackson.databind.ObjectMapper());
        body.put("documentName", "Umowa");

        List<String> unknown = new ArrayList<>();
        body.fieldNames().forEachRemaining(name -> {
            if (!declared.contains(name)) {
                unknown.add(name);
            }
        });

        assertThat(unknown).as("unknown request fields: %s", unknown).isEmpty();
        assertThat(propertiesOf("SigningInitiatorData")).contains("email", "locale");
    }
}
