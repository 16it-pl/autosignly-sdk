/**
 * Contract test: every field name this client reads or sends must exist in the
 * published OpenAPI schema.
 *
 * The field lists are not written by hand — the parsers are called with a Proxy
 * that records which properties they touch. A parser that starts reading a
 * different key is therefore checked automatically, which is what a hand-kept
 * list would never do.
 *
 * This runs offline against `spec/autodocuments-v1.yaml`, so it needs no
 * environment and no network.
 */

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";

import { parse as parseYaml } from "yaml";

import { AutosignlyClient } from "./client.js";
import {
  AttachmentFormat,
  AttachmentStatus,
  CancellationReason,
  DocumentStatus,
  EnvironmentType,
  PartyType,
  SignatureMode,
  SignatureType,
  SigningMode,
  SigningStatus,
  VerificationMethod,
  apiClientToPayload,
  signerToPayload,
  toApiClient,
  toAllowedSignatureType,
  toAttachment,
  toCredentials,
  toDocument,
  toDocumentSummary,
  toPage,
  toParty,
  toPartyAddress,
  partyToPayload,
  toSignerDetails,
  toSignaturePolicy,
  toSignerStatus,
  toSigningRequestResult,
  toSmsCountry,
  toTag,
  toDocumentSignedPayload,
  toDocumentAllSignaturesDonePayload,
  toDocumentCancelledPayload,
  toDocumentRestoredPayload,
  toDocumentSignedWebhook,
  toDocumentAllSignaturesDoneWebhook,
  toDocumentCancelledWebhook,
  toDocumentRestoredWebhook,
  toWebhookConfiguration,
  toWebhookKey,
  toWebhookRegistered,
} from "./models.js";

interface SpecParameter {
  name?: string;
  description?: string;
  $ref?: string;
}

const SPEC_PATH = join(import.meta.dirname, "..", "..", "..", "spec", "autodocuments-v1.yaml");
const spec = parseYaml(readFileSync(SPEC_PATH, "utf8")) as {
  components: {
    schemas: Record<string, { properties?: Record<string, unknown>; enum?: string[] }>;
    parameters?: Record<string, SpecParameter>;
  };
  webhooks?: Record<
    string,
    { parameters?: SpecParameter[]; post?: { description?: string; parameters?: SpecParameter[]; requestBody?: unknown } }
  >;
};

function propertiesOf(schema: string): Set<string> {
  const found = spec.components.schemas[schema];
  assert.ok(found, `schema ${schema} is missing from the spec`);
  return new Set(Object.keys(found.properties ?? {}));
}

/** Run a parser against a recording proxy and report which keys it read. */
function keysReadBy(parser: (payload: never) => unknown): string[] {
  const seen = new Set<string>();
  const recorder = new Proxy(
    {},
    {
      get(_target, property) {
        if (typeof property === "string") seen.add(property);
        return undefined;
      },
    },
  );
  parser(recorder as never);
  return [...seen];
}

const PARSERS: [string, string, (payload: never) => unknown][] = [
  ["toApiClient", "ClientResponse", toApiClient],
  ["toAttachment", "AttachmentResponse", toAttachment],
  ["toSignaturePolicy", "SignaturePolicy", toSignaturePolicy],
  ["toAllowedSignatureType", "AllowedSignatureType", toAllowedSignatureType],
  ["toSmsCountry", "SmsCountry", toSmsCountry],
  ["toDocument", "DocumentInfoResponse", toDocument],
  ["toDocumentSummary", "DocumentListItemResponse", toDocumentSummary],
  ["toSignerDetails", "SignerResponse", toSignerDetails],
  ["toSignerStatus", "SignerStatusResponse", toSignerStatus],
  ["toCredentials", "CredentialsResponse", toCredentials],
  ["toSigningRequestResult", "SendForSigningResponse", toSigningRequestResult],
  ["toTag", "TagResponse", toTag],
  ["toParty", "Party", toParty],
  ["toPartyAddress", "PartyAddress", toPartyAddress],
  ["toDocumentSignedPayload", "DocumentSignedPayload", toDocumentSignedPayload],
  ["toDocumentAllSignaturesDonePayload", "DocumentAllSignaturesDonePayload", toDocumentAllSignaturesDonePayload],
  ["toDocumentCancelledPayload", "DocumentCancelledPayload", toDocumentCancelledPayload],
  ["toDocumentRestoredPayload", "DocumentRestoredPayload", toDocumentRestoredPayload],
  ["toDocumentSignedWebhook", "DocumentSignedWebhook", toDocumentSignedWebhook],
  ["toDocumentAllSignaturesDoneWebhook", "DocumentAllSignaturesDoneWebhook", toDocumentAllSignaturesDoneWebhook],
  ["toDocumentCancelledWebhook", "DocumentCancelledWebhook", toDocumentCancelledWebhook],
  ["toDocumentRestoredWebhook", "DocumentRestoredWebhook", toDocumentRestoredWebhook],
  ["toWebhookRegistered", "WebhookRegistered", toWebhookRegistered],
  ["toWebhookConfiguration", "WebhookConfiguration", toWebhookConfiguration],
  ["toWebhookKey", "WebhookKey", toWebhookKey],
];

for (const [name, schema, parser] of PARSERS) {
  test(`${name} only reads fields declared in ${schema}`, () => {
    const declared = propertiesOf(schema);
    const unknown = keysReadBy(parser).filter((key) => !declared.has(key));

    assert.deepEqual(unknown, [], `${name} reads fields the API does not send: ${unknown.join(", ")}`);
  });
}

for (const [name, schema, parser] of PARSERS) {
  test(`${name} reads every field declared in ${schema}`, () => {
    const read = new Set(keysReadBy(parser));
    const uncovered = [...propertiesOf(schema)].filter((key) => !read.has(key));

    assert.deepEqual(uncovered, [], `${name} misses fields the API sends: ${uncovered.join(", ")}`);
  });
}

const CONSTANTS: [string, Record<string, string>][] = [
  ["SignatureType", SignatureType],
  ["VerificationMethod", VerificationMethod],
  ["SignatureMode", SignatureMode],
  ["DocumentSigningMode", SigningMode],
  ["SigningStatusV1", SigningStatus],
  ["DocumentStatus", DocumentStatus],
  ["EnvironmentType", EnvironmentType],
  ["PartyType", PartyType],
  ["AttachmentFormat", AttachmentFormat],
  ["DocumentAttachmentStatus", AttachmentStatus],
  ["CancellationReason", CancellationReason],
];

for (const [schema, constants] of CONSTANTS) {
  test(`the constants cover every value of ${schema}`, () => {
    const known = new Set(Object.values(constants));
    const missing = (spec.components.schemas[schema]!.enum ?? []).filter((value) => !known.has(value));

    assert.deepEqual(missing, []);
  });
}

function parameterNames(path: string, method: string): Set<string> {
  const paths = (
    spec as unknown as {
      paths: Record<string, Record<string, { parameters: { name: string }[] }>>;
    }
  ).paths;
  return new Set(paths[path]![method]!.parameters.map((parameter) => parameter.name));
}

test("apiClientToPayload sends exactly the fields the API accepts", () => {
  const payload = apiClientToPayload({ nip: "1234567890", name: "Test Company", country: "PL" });
  assert.deepEqual(new Set(Object.keys(payload)), propertiesOf("ClientRequest"));
});

test("the client and tag filters and the Vendor-Client header exist in the spec", () => {
  const clients = parameterNames("/api/publics/v1/clients", "get");
  for (const sent of ["page", "size", "sort"]) assert.ok(clients.has(sent));
  assert.ok(!clients.has("Vendor-Client"));

  const tags = parameterNames("/api/publics/v1/tags", "get");
  for (const sent of ["name", "page", "size", "sort", "Vendor-Client"]) assert.ok(tags.has(sent));

  assert.ok(parameterNames("/api/publics/v1/documents/{documentId}", "delete").has("Vendor-Client"));
});

test("toPage reads the envelope the API sends", () => {
  const envelope = propertiesOf("PageResponseDocumentListItemResponseV1");
  const unknown = keysReadBy((payload) => toPage(payload, () => null)).filter(
    (key) => !envelope.has(key),
  );

  assert.deepEqual(unknown, []);

  // The counters live one level down, in the nested page object.
  const info = propertiesOf("PageInfo");
  for (const counter of ["number", "size", "totalElements", "totalPages"]) {
    assert.ok(info.has(counter), `PageInfo lost ${counter}`);
  }
});

test("signerToPayload sends only fields the API accepts", () => {
  const declared = propertiesOf("ExternalSignerRequest");
  const sent = Object.keys(
    signerToPayload({
      firstName: "Test",
      lastName: "Signer",
      email: "signer1@example.com",
      country: "PL",
      phoneNumber: "+48000000000",
      locale: "pl",
      order: 1,
      signatureType: "AES",
      signatureVerificationMethod: "SMS",
    }),
  );

  const unknown = sent.filter((key) => !declared.has(key));
  assert.deepEqual(unknown, [], `unknown signer fields: ${unknown.join(", ")}`);
});

test("partyToPayload sends only fields the API accepts", () => {
  const declared = propertiesOf("PartyRequest");
  const payload = partyToPayload({
    type: "COMPANY",
    name: "Test Company",
    firstname: "Test",
    taxId: "1234567890",
    email: "contact@example.com",
    phone: "+48000000000",
    address: {
      street: "Test Street",
      number: "1/2",
      postalCode: "00-000",
      city: "Test City",
      countryCode: "PL",
    },
  });

  const unknown = Object.keys(payload).filter((key) => !declared.has(key));
  assert.deepEqual(unknown, [], `unknown party fields: ${unknown.join(", ")}`);

  const address = propertiesOf("PartyAddress");
  const unknownAddress = Object.keys(payload.address as Record<string, unknown>).filter(
    (key) => !address.has(key),
  );
  assert.deepEqual(unknownAddress, []);
});

test("the party filters the client sends exist in the spec", () => {
  const parameters = (
    spec as unknown as {
      paths: Record<string, { get: { parameters: { name: string }[] } }>;
    }
  ).paths["/api/publics/v1/parties"].get.parameters;
  const declared = new Set(parameters.map((parameter) => parameter.name));

  for (const sent of ["name", "type", "page", "size"]) {
    assert.ok(declared.has(sent), `the API no longer accepts ${sent}`);
  }
});

test("uploadAndSign sends only fields the API accepts", async () => {
  let body: FormData | undefined;
  const client = new AutosignlyClient("k", "s", {
    baseUrl: "https://api.test/api",
    fetch: async (_url, init) => {
      body = init?.body as FormData;
      return new Response(JSON.stringify({ documentId: "d-1" }), {
        headers: { "content-type": "application/json" },
      });
    },
  });

  await client.uploadAndSign({
    pdf: new Uint8Array([37]),
    documentName: "Umowa",
    signatureType: "SES",
    signatureMode: "SIGNATURES_CARD",
    verificationMethod: "SMS",
    initiatorEmail: "initiator@example.com",
    signers: [{ firstName: "A", lastName: "B", email: "a@b.test", country: "PL" }],
  });

  const request = JSON.parse(await (body!.get("request") as Blob).text());
  const declared = propertiesOf("UploadPdfAndSignRequest");
  const unknown = Object.keys(request).filter((key) => !declared.has(key));
  assert.deepEqual(unknown, [], `unknown request fields: ${unknown.join(", ")}`);

  const initiator = propertiesOf("SigningInitiatorData");
  const unknownInitiator = Object.keys(request.signingInitiatorData).filter(
    (key) => !initiator.has(key),
  );
  assert.deepEqual(unknownInitiator, []);
});

test("the document filters the client sends exist in the spec", () => {
  const parameters = (
    spec as unknown as {
      paths: Record<string, { get: { parameters: { name: string }[] } }>;
    }
  ).paths["/api/publics/v1/documents"].get.parameters;
  const declared = new Set(parameters.map((parameter) => parameter.name));

  for (const sent of ["status", "tagId", "cancellationReason", "page", "size", "sort"]) {
    assert.ok(declared.has(sent), `the API no longer accepts ${sent}`);
  }
});

test("every endpoint the client calls exists in the spec", () => {
  const paths = new Set(Object.keys((spec as unknown as { paths: object }).paths));
  const called = [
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
    "/api/publics/v1/clients/{clientId}",
  ];

  const missing = called.filter((path) => !paths.has(path));
  assert.deepEqual(missing, [], `endpoints gone from the API: ${missing.join(", ")}`);
});

/**
 * The verification algorithm lives on the X-Webhook-* parameter descriptions, not on
 * the operation description — and the spec may declare a parameter inline or as a
 * `$ref` into `components.parameters` (the real generator deduplicates repeated
 * parameters that way). Resolve either shape rather than assuming one.
 */
function resolveParameterDescription(parameters: SpecParameter[], name: string): string {
  for (const raw of parameters) {
    const param = raw.$ref ? spec.components.parameters?.[raw.$ref.split("/").pop()!] : raw;
    if (param?.name === name) return param.description ?? "";
  }
  throw new Error(`parameter ${name} not declared on the DOCUMENT_SIGNED webhook`);
}

test("webhook deliveries are in the spec", () => {
  const webhooks = spec.webhooks ?? {};
  for (const name of [
    "DOCUMENT_SIGNED",
    "DOCUMENT_ALL_SIGNATURES_DONE",
    "DOCUMENT_CANCELLED",
    "DOCUMENT_RESTORED",
  ]) {
    assert.ok(webhooks[name], `missing webhook ${name}`);
  }

  const signed = webhooks.DOCUMENT_SIGNED!;
  const parameters = [...(signed.parameters ?? []), ...(signed.post?.parameters ?? [])];
  const signatureDescription = resolveParameterDescription(parameters, "X-Webhook-Signature");
  const timestampDescription = resolveParameterDescription(parameters, "X-Webhook-Timestamp");
  assert.match(signatureDescription, /HMAC-SHA256/);
  assert.match(signatureDescription, /v1=/);
  assert.match(timestampDescription, /300/);
});
