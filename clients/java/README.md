# autosignly-client

Java client for the [Autosignly](https://autosignly.eu) API: send documents for
eIDAS electronic signature, follow their status, download the sealed PDF, and
verify webhook deliveries.

HTTP comes from the JDK client, so the only dependency you inherit is Jackson.

```xml
<dependency>
  <groupId>eu.autosignly</groupId>
  <artifactId>autosignly-client</artifactId>
  <version>1.0.0</version>
</dependency>
```

Requires Java 17 or newer.

**Stable release.** The supported line is `1.0.*`, ready for production use; the newest
version is listed under [tags](https://github.com/16it-pl/autosignly-sdk/tags).

## Credentials

Create an API key and secret in the Autosignly application. Every environment,
production and each sandbox, has its own pair, and **the pair decides which
environment a call operates on** — a sandbox key can never touch production data.

The secret must never reach a browser or a mobile app. This client belongs on
your own server. Instances are immutable and safe to share between threads.

```java
var client = AutosignlyClient.of(System.getenv("AUTOSIGNLY_API_KEY"),
                                 System.getenv("AUTOSIGNLY_API_SECRET"));

var credentials = client.describeCredentials();
System.out.println(credentials.environmentType());  // "PROD" or "SANDBOX"
System.out.println(credentials.companyName());      // "Test Company"
```

Checking this before the first call is worth the round trip: it is the only way
to be sure a key points where you think it does.

## Sending a document for signature

```java
String documentId = client.uploadAndSign(
        Files.readAllBytes(Path.of("contract.pdf")),
        "Rental agreement 2026",
        "contract.pdf",
        SigningOptions.of(List.of(
                Signer.of("Test", "Signer", "signer1@example.com", "PL").withOrder(1),
                Signer.of("Test", "Person", "signer2@example.com", "PL").withOrder(2)))
            .withSignature(SignatureType.SES, SignatureMode.SIGNATURES_CARD));
```

Signing links are e-mailed to the signers by Autosignly. The order is not
cosmetic: signers are notified one after another, and the next person receives
their link only once the previous one has signed.

## Following a document and downloading the result

```java
var document = client.getDocument(documentId);

if (DocumentStatus.SIGNED.equals(document.status())) {
    Files.write(Path.of("contract-signed.pdf"), client.downloadDocument(documentId));
}
```

Each entry in `document.signers()` carries `signedAt()`, set when that person
signed and null while their signature is outstanding. It is the only per-signer
progress the API reports: `document.status()` says whether everyone is done, not
who.

`fileUrl()` on the document is a short-lived link — fetch the document again for
a fresh one rather than storing it. `downloadDocument` does that for you.

A document can be downloaded while signing is still in progress; it then carries
only the signatures collected so far.

## What a signer may be asked for

The rules differ by country, and a signer sent with a combination their country does not allow is
rejected when the document goes out. Read them first:

```java
var policy = client.getSignaturePolicy(signer.country());
for (var allowed : policy.signatureTypes()) {
    System.out.println(allowed.type() + " " + allowed.verificationMethods());
}
```

A country without its own rules answers with the fallback policy rather than an error.

Verifying by SMS also needs a reachable phone number:

```java
var countries = client.listSmsCountries();
```

A number outside that list is refused when the code is requested — which happens after the document
has already gone out, so check it while preparing the signer.

## Attachments

Files attached to a document are converted to PDF and merged into it when it is
sent for signing, behind an index page listing each one with its checksum — so a
single signature covers the document and everything attached to it.

Attachments can only be added before the document is sent, so upload it first and
send it afterwards instead of using `uploadAndSign`:

```java
String documentId = client.uploadPdf(
        Files.readAllBytes(Path.of("protocol.pdf")), "Handover protocol", "protocol.pdf");

var attachment = client.addAttachment(
        documentId, Files.readAllBytes(Path.of("site-photo.jpg")), "site-photo.jpg");

for (var existing : client.listAttachments(documentId)) {
    System.out.println(existing.fileName() + " " + existing.orderIndex() + " " + existing.sha256());
}

client.sendForSigning(documentId, SigningOptions.of(signers));
```

An attachment can be dropped again while the document is still unsent:

```java
client.deleteAttachment(documentId, attachment.id());
```

PDF, JPEG and PNG are accepted, recognised from the content rather than the file
name. Attachments merge in the order they were added, and can only be changed
before the document is sent for signing.

## Listing

```java
var page = client.listDocuments(0, 50, List.of(DocumentStatus.SIGNED));

for (var summary : client.iterateDocuments(100, null)) {
    System.out.println(summary.id() + " " + summary.name());
}
```

`iterateDocuments` fetches pages as the iterator advances, so a large
environment never has to be held in memory at once.

Both calls have an overload taking tag ids. Several tags narrow the result — a
document has to carry all of them — and a tag that does not exist gives an empty
page rather than an error:

```java
var tagged = client.listDocuments(0, 50, List.of(DocumentStatus.SIGNED), List.of(tagId));
```

The listing can also be narrowed to documents whose signing ended for a given reason, and sorted:

```java
var expired = client.listDocuments(
        0, 50, null, null, CancellationReason.EXPIRED, "creationTimestamp,desc");
```

## Deleting a document

```java
client.deleteDocument(documentId);
```

The document disappears from the listing and its signing links stop working. The data is kept for a
short period and then removed permanently; deleting the same document again within that period
succeeds as well. A document waiting for its USB seal is refused with a 400 until the seal finishes.

## Parties

A party is the other side of a document — a business or a natural person the company signs with.

```java
Party testCompany = client.createParty(Party.company(
        "Test Company", "1234567890", "contact@example.com",
        new PartyAddress("Test Street", "1/2", "00-000", "Test City", "PL")));

Page<Party> page = client.listParties(0, 20, "test", Constants.PartyType.COMPANY);
for (Party party : client.iterateParties(50, null, null)) {
    System.out.println(party.id() + " " + party.name());
}

client.updateParty(testCompany.id(), Party.company("Test Company Renamed", "1234567890", null, null));
client.deleteParty(testCompany.id());
```

A COMPANY needs a `taxId` and an `address`; a PERSON needs a `firstname` and an `email` —
`Party.company(...)` and `Party.person(...)` build each. A Polish address makes the tax id subject
to the NIP checksum.

`updateParty` replaces the whole party, so send every field you want to keep. Creating a party
that already exists — same tax id for a COMPANY, same e-mail for a PERSON — is rejected rather
than deduplicated, so look the party up before retrying a failed create.

Parties belong to the environment of the key that created them: a sandbox key never sees a
production party. Listing has no sort — the searchable fields are stored encrypted, so the server
cannot order by them.

## Acting for your clients

If you serve other companies, add each one as an API client and act on its data with your own key.
Keys, rate limits, webhooks and billing stay yours.

```java
var testCompany = client.createClient("1234567890", "Test Company");

var testCompanyClient = client.forClient(testCompany.id());
testCompanyClient.uploadAndSign(pdf, "Contract", "contract.pdf", SigningOptions.of(signers));

for (var existing : client.iterateClients(50, "name,asc")) {
    System.out.println(existing.id() + " " + existing.name());
}

client.deleteClient(testCompany.id());
```

`createClient` takes an optional third argument, the ISO country code; it is `PL` when left out.
Clients belong to the environment of the key, and both the tax id and the name have to be unique
among them.

`forClient` returns a second client that sends the `Vendor-Client` header with every call and
leaves the original untouched. An id that is not one of your clients answers with
`AutosignlyException.NotFound`. Managing clients, webhooks and `validateCredentials` works only on
the original client: the API refuses the header there with a 400.

Deleting a client removes its documents permanently after three days. Signatures already in progress
can still be completed.

## Webhooks

Autosignly signs every delivery with `X-Webhook-Signature` and
`X-Webhook-Timestamp`. The digest is
`hex(HMAC-SHA256(webhook_key, timestamp + "." + raw_body))`, sent as `v1=<hex>`.
Verify it before trusting the body:

```java
@PostMapping("/webhooks/autosignly")
ResponseEntity<Void> receive(@RequestBody byte[] body,
                             @RequestHeader("X-Webhook-Signature") String signature,
                             @RequestHeader("X-Webhook-Timestamp") String timestamp) {

    if (!Webhooks.isValid(body, signature, webhookKey, timestamp)) {
        return ResponseEntity.status(401).build();
    }
    // ...
    return ResponseEntity.ok().build();
}
```

Two things decide whether this works:

**Verify the raw body.** The signature covers the exact bytes that were sent.
Binding the JSON to an object and re-serialising it changes them — take
`byte[]`, not a DTO.

**Deliveries expire.** Anything older than five minutes is rejected even when
the signature matches, so a captured request cannot be replayed later. Pass a
tolerance of `0` to opt out, for example when replaying a stored delivery in a
test.

During a key rotation Autosignly signs with both the new and the previous key
and sends both signatures in one header. `isValid` accepts either, so you can
swap your stored secret without dropping deliveries.

### What a delivery carries

Four event types, all naming the document in `documentId`:

| `eventType` | when | also carries |
|---|---|---|
| `DOCUMENT_SIGNED` | one signer has signed | `signerId`, and `email` of the person who signed |
| `DOCUMENT_ALL_SIGNATURES_DONE` | the document is finished, closing seal included | nothing else |
| `DOCUMENT_CANCELLED` | signing ended without a complete set of signatures | `cancellationReason`, `signerId`, `cancelledAt` |
| `DOCUMENT_RESTORED` | a cancelled document was restored | `restoredAt` |

`cancellationReason` is `REJECTED_BY_SIGNER`, `EXPIRED` or `CANCELLED_BY_SENDER`.
`signerId` is null when the sender cancelled the process.

Events about a document of one of your API clients arrive at your own webhook with `clientId` set to
that client and `companyId` set to you. `clientId` is absent for your own documents.

`DOCUMENT_ALL_SIGNATURES_DONE` arrives after finalization, not when the last
signature lands, so the file behind `fileUrl` is the final one by the time you
act on it.

## Errors

Every failure is an `AutosignlyException` — unchecked, carrying the API's
`errorType()` and `errorId()`. Quote the latter when reporting a problem.

| class | when |
|---|---|
| `AutosignlyException.Authentication` | the key or secret was rejected (401) |
| `AutosignlyException.PermissionDenied` | valid credentials, no access to this resource (403) |
| `AutosignlyException.NotFound` | no such document, tag or file (404) |
| `AutosignlyException.Validation` | the request was rejected as invalid (4xx) |
| `AutosignlyException.RateLimit` | too many requests (429); `retryAfter()` holds the delay asked for |
| `AutosignlyException.Server` | the API failed to process the request (5xx) |
| `AutosignlyException.Connection` | the API could not be reached at all |
| `AutosignlyException.InvalidSignature` | a webhook signature did not match |

Transient failures — 429 and 5xx — are retried twice by default with
exponential backoff and jitter, honouring `Retry-After`. A rate limit asking for
longer than a minute is reported to you instead of blocking the thread. Build
with `.maxRetries(0)` to handle retries yourself.

Writes carry an `Idempotency-Key` header, generated once per call and kept
across the retries of that call, and the API honours it: a retry whose original
has already finished gets the stored response back instead of creating a second
document, and a retry that catches the original still in flight is rejected with
`409` (`AutosignlyException.Validation`) rather than duplicating the write.
Successful responses are remembered for 24 hours. Retrying a write yourself is
safe under the same rule — send the same key with the same body.

## License

Apache-2.0
