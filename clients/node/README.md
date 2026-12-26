# @16it/autosignly

Node.js client for the [Autosignly](https://autosignly.eu) API: send documents for
eIDAS electronic signature, follow their status, download the sealed PDF, and
verify webhook deliveries.

No runtime dependencies — it uses the `fetch` and `crypto` built into Node.

```bash
npm install @16it/autosignly
```

Requires Node 20 or newer.

**Stable release.** The supported line is `1.0.*`, ready for production use; the newest
version is listed under [tags](https://github.com/16it-pl/autosignly-sdk/tags).

## Credentials

Create an API key and secret in the Autosignly application. Every environment,
production and each sandbox, has its own pair, and **the pair decides which
environment a call operates on** — a sandbox key can never touch production data.

The secret must never reach a browser or a mobile app. This client belongs on
your own server.

```ts
import { AutosignlyClient } from "@16it/autosignly";

const client = new AutosignlyClient(
  process.env.AUTOSIGNLY_API_KEY!,
  process.env.AUTOSIGNLY_API_SECRET!,
);

const credentials = await client.describeCredentials();
console.log(credentials.environmentType); // "PROD" or "SANDBOX"
console.log(credentials.companyName); // "Test Company"
```

Checking this before the first call is worth the round trip: it is the only way
to be sure a key points where you think it does.

## Sending a document for signature

```ts
import { readFile } from "node:fs/promises";

const documentId = await client.uploadAndSign({
  pdf: await readFile("contract.pdf"),
  documentName: "Rental agreement 2026",
  fileName: "contract.pdf",
  signers: [
    { firstName: "Test", lastName: "Signer", email: "signer1@example.com", country: "PL", order: 1 },
    { firstName: "Test", lastName: "Person", email: "signer2@example.com", country: "PL", order: 2 },
  ],
});
```

Signing links are e-mailed to the signers by Autosignly. `order` is not
cosmetic: signers are notified one after another, and the next person receives
their link only once the previous one has signed.

Signing options default to a simple electronic signature (SES) with a visual
stamp. Pass `signatureType` and `signatureMode` to change that — for example
`signatureMode: "SIGNATURES_CARD"` collects signatures on a card appended to the
document instead of stamping its pages.

## Following a document and downloading the result

```ts
const document = await client.getDocument(documentId);
if (document.status === "SIGNED") {
  await writeFile("contract-signed.pdf", await client.downloadDocument(documentId));
}
```

Each entry in `document.signers` carries `signedAt`, set when that person
signed and absent while their signature is outstanding. It is the only
per-signer progress the API reports: `document.status` says whether everyone is
done, not who.

`fileUrl` on the document is a short-lived link — fetch the document again for a
fresh one rather than storing it. `downloadDocument` does that for you.

A document can be downloaded while signing is still in progress; it then carries
only the signatures collected so far. Wait for `SIGNED` if you want the final,
sealed file.

## What a signer may be asked for

The rules differ by country, and a signer sent with a combination their country does not allow is
rejected when the document goes out. Read them first:

```ts
const policy = await client.getSignaturePolicy(signer.country);
for (const allowed of policy.signatureTypes) {
  console.log(allowed.type, allowed.verificationMethods);
}
```

A country without its own rules answers with the fallback policy rather than an error.

Verifying by SMS also needs a reachable phone number:

```ts
const countries = await client.listSmsCountries();
```

A number outside that list is refused when the code is requested — which happens after the document
has already gone out, so check it while preparing the signer.

## Attachments

Files attached to a document are converted to PDF and merged into it when it is
sent for signing, behind an index page listing each one with its checksum — so a
single signature covers the document and everything attached to it.

Attachments can only be added before the document is sent, so upload it first and
send it afterwards instead of using `uploadAndSign`:

```ts
const documentId = await client.uploadPdf({
  pdf: await readFile("protocol.pdf"),
  documentName: "Handover protocol",
});

const attachment = await client.addAttachment(documentId, {
  content: await readFile("site-photo.jpg"),
  fileName: "site-photo.jpg",
});

for (const existing of await client.listAttachments(documentId)) {
  console.log(existing.fileName, existing.orderIndex, existing.sha256);
}

await client.sendForSigning(documentId, { signers });
```

An attachment can be dropped again while the document is still unsent:

```ts
await client.deleteAttachment(documentId, attachment.id);
```

PDF, JPEG and PNG are accepted, recognised from the content rather than the file
name. Attachments merge in the order they were added, and can only be changed
before the document is sent for signing.

## Listing

```ts
const page = await client.listDocuments({ status: "SIGNED", size: 50 });

for await (const document of client.iterDocuments({ status: "SIGNED" })) {
  console.log(document.id, document.name);
}
```

`iterDocuments` fetches pages as the iterator advances, so a large environment
never has to be held in memory at once.

Both calls take `tagId` as well. Several tags narrow the result — a document has
to carry all of them — and a tag that does not exist gives an empty page rather
than an error:

```ts
const tagged = await client.listDocuments({ tagId: ["contracts", "2026"], status: "SIGNED" });
```

The listing can also be narrowed to documents whose signing ended for a given reason, and sorted:

```ts
const expired = await client.listDocuments({
  cancellationReason: "EXPIRED",
  sort: "creationTimestamp,desc",
});
```

## Deleting a document

```ts
await client.deleteDocument(documentId);
```

The document disappears from the listing and its signing links stop working. The data is kept for a
short period and then removed permanently; deleting the same document again within that period
succeeds as well. A document waiting for its USB seal is refused with a 400 until the seal finishes.

## Parties

A party is the other side of a document — a business or a natural person the company signs with.

```ts
import { PartyType } from "@16it/autosignly";

const testCompany = await client.createParty({
  type: PartyType.COMPANY,
  name: "Test Company",
  taxId: "1234567890",
  email: "contact@example.com",
  address: { street: "Test Street", number: "1/2", postalCode: "00-000", city: "Test City", countryCode: "PL" },
});

const page = await client.listParties({ name: "test", type: PartyType.COMPANY });

await client.updateParty(testCompany.id!, { type: PartyType.COMPANY, name: "Test Company Renamed", taxId: "1234567890" });
await client.deleteParty(testCompany.id!);
```

A `COMPANY` needs a `taxId` and an `address`; a `PERSON` needs a `firstname` and an `email`. A
Polish address makes the tax id subject to the NIP checksum.

`updateParty` replaces the whole party, so send every field you want to keep. Creating a party
that already exists — same tax id for a `COMPANY`, same e-mail for a `PERSON` — is rejected rather
than deduplicated, so look the party up before retrying a failed create.

Parties belong to the environment of the key that created them: a sandbox key never sees a
production party. Listing has no `sort` — the searchable fields are stored encrypted, so the
server cannot order by them.

## Acting for your clients

If you serve other companies, add each one as an API client and act on its data with your own key.
Keys, rate limits, webhooks and billing stay yours.

```ts
const testCompany = await client.createClient({ nip: "1234567890", name: "Test Company" });

const testCompanyClient = client.forClient(testCompany.id);
await testCompanyClient.uploadAndSign({ pdf, documentName: "Contract", signers });

for await (const existing of client.iterClients({ sort: "name,asc" })) {
  console.log(existing.id, existing.name);
}

await client.deleteClient(testCompany.id);
```

`createClient` takes an optional `country`, an ISO code; it is `PL` when left out.
Clients belong to the environment of the key, and both the tax id and the name have to be unique
among them.

`forClient` returns a second client that sends the `Vendor-Client` header with every call and
leaves the original untouched. An id that is not one of your clients answers with
`NotFoundError`. Managing clients, webhooks and `validateCredentials` works only on
the original client: the API refuses the header there with a 400.

Deleting a client removes its documents permanently after three days. Signatures already in progress
can still be completed.

## Webhooks

Autosignly signs every delivery with `X-Webhook-Signature` and
`X-Webhook-Timestamp`. Verify it before trusting the body:

```ts
import express from "express";
import { webhooks } from "@16it/autosignly";

app.post("/webhooks/autosignly", express.raw({ type: "application/json" }), (req, res) => {
  const ok = webhooks.isValid(
    req.body,
    req.header("X-Webhook-Signature") ?? "",
    process.env.AUTOSIGNLY_WEBHOOK_KEY!,
    req.header("X-Webhook-Timestamp") ?? "",
  );
  if (!ok) return res.sendStatus(401);

  const event = JSON.parse(req.body.toString("utf8"));
  // ...
  res.sendStatus(200);
});
```

The digest is `hex(HMAC-SHA256(webhook_key, timestamp + "." + raw_body))`, sent
as `v1=<hex>`.

Two things decide whether this works:

**Verify the raw body.** The signature covers the exact bytes that were sent.
Parsing the JSON and re-serialising it changes them — hence `express.raw()`
rather than `express.json()`.

**Deliveries expire.** Anything older than five minutes is rejected even when
the signature matches, so a captured request cannot be replayed later. Pass
`{ tolerance: 0 }` to opt out, for example when replaying a stored delivery in a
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

Every failure is an `AutosignlyError` subclass carrying the API's `errorType`
and `errorId` — quote the latter when reporting a problem.

| class | when |
|---|---|
| `AuthenticationError` | the key or secret was rejected (401) |
| `PermissionDeniedError` | valid credentials, no access to this resource (403) |
| `NotFoundError` | no such document, tag or file (404) |
| `ValidationError` | the request was rejected as invalid (4xx) |
| `RateLimitError` | too many requests (429); `retryAfter` holds the delay asked for |
| `ServerError` | the API failed to process the request (5xx) |
| `ConnectionError` | the API could not be reached at all |
| `InvalidSignatureError` | a webhook signature did not match |

Transient failures — 429 and 5xx — are retried twice by default with
exponential backoff and jitter, honouring `Retry-After`. A rate limit asking for
longer than a minute is reported to you instead of blocking. Set `maxRetries: 0`
to handle retries yourself.

Writes carry an `Idempotency-Key` header, generated once per call and kept
across the retries of that call, and the API honours it: a retry whose original
has already finished gets the stored response back instead of creating a second
document, and a retry that catches the original still in flight is rejected with
`409` (a `ValidationError`) rather than duplicating the write.
Successful responses are remembered for 24 hours. Retrying a write yourself is
safe under the same rule — send the same key with the same body.

## License

Apache-2.0
