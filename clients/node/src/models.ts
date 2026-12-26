/**
 * Data types returned by and passed to the Autosignly API.
 *
 * Status and type values are plain strings rather than string-literal unions on
 * purpose: the API may gain new values over time, and a client that fails on an
 * unknown value would break on a server-side addition. The constants below list
 * the values known at the time of release, for convenience and autocompletion.
 */

/** Legal strength of a signature. */
export const SignatureType = {
  /** Qualified — the strongest, backed by a qualified certificate. */
  QES: "QES",
  /** Advanced — identity verified by SMS or a bank login. */
  AES: "AES",
  /** Simple — the default. */
  SES: "SES",
} as const;

/** How an advanced signature verifies the signer's identity. */
export const VerificationMethod = {
  /** A one-time code sent to the phone number of the signer. */
  SMS: "SMS",
  /** Bank or national identity provider. */
  WK: "WK",
  /** A key held on the registered mobile device of the signer. */
  BIOMETRIC: "BIOMETRIC",
  /** A WebAuthn authenticator of the browser device: Face ID, fingerprint or PIN. */
  WEBAUTHN: "WEBAUTHN",
} as const;

/** Where signatures are placed on the document. */
export const SignatureMode = {
  /** The signer places a visual stamp on the document. */
  STAMP: "STAMP",
  /** Signatures are collected on a card appended to the document. */
  SIGNATURES_CARD: "SIGNATURES_CARD",
} as const;

/** Which environment a key and secret pair belongs to. */
export const EnvironmentType = {
  PROD: "PROD",
  SANDBOX: "SANDBOX",
} as const;

/** Whether a document still needs signatures. */
export const SigningMode = {
  REQUIRES_SIGNATURE: "REQUIRES_SIGNATURE",
  ALREADY_SIGNED: "ALREADY_SIGNED",
  NO_SIGNATURE: "NO_SIGNATURE",
  NO_SIGNATURE_REQUIRED: "NO_SIGNATURE_REQUIRED",
} as const;

/** Lifecycle of a document. */
export const DocumentStatus = {
  /** Created, signers not yet assigned. */
  GENERATED: "GENERATED",
  /** Signers assigned, nothing sent yet. */
  SIGNERS_ASSIGNED: "SIGNERS_ASSIGNED",
  /** The initial USB seal is in progress; invitations have not gone out yet. */
  AWAITING_INITIAL_USB_SIGN: "AWAITING_INITIAL_USB_SIGN",
  /** The initial seal failed and is retried automatically every hour, for up to 12 hours. */
  NEED_RETRY_USB_INITIAL: "NEED_RETRY_USB_INITIAL",
  /** The initial seal ran out of retries and waits for a manual one. */
  USB_SIGN_INITIAL_FAILED: "USB_SIGN_INITIAL_FAILED",
  /** Invitations sent, nobody has signed yet. */
  WAITING_FOR_SIGNATURE: "WAITING_FOR_SIGNATURE",
  /** At least one signer has signed. */
  SIGNING_IN_PROGRESS: "SIGNING_IN_PROGRESS",
  /** The final USB seal is in progress. */
  AWAITING_FINAL_USB_SIGN: "AWAITING_FINAL_USB_SIGN",
  /** The final seal failed and is retried automatically every hour, for up to 12 hours. */
  NEED_RETRY_USB_FINALIZE: "NEED_RETRY_USB_FINALIZE",
  /** The final seal ran out of retries and waits for a manual one. */
  USB_SIGN_FINAL_FAILED: "USB_SIGN_FINAL_FAILED",
  /** Every signature is in and the closing seal has been applied. */
  SIGNED: "SIGNED",
  /** Ended for good: a refusal, an expired link, or a cancellation after a signature. */
  CANCELLED: "CANCELLED",
  /** Cancelled by the sender before any signature; can be restored to GENERATED. */
  CANCELLED_REMOVABLE: "CANCELLED_REMOVABLE",
} as const;

/** Format of an attached file, detected from its content. */
export const AttachmentFormat = {
  PDF: "PDF",
  JPEG: "JPEG",
  PNG: "PNG",
  HEIC: "HEIC",
} as const;

/** Whether an attachment is ready to be merged into the document. */
export const AttachmentStatus = {
  /** Converted to PDF and ready to be merged. */
  READY: "READY",
  /** Conversion failed; the attachment is skipped when the document is signed. */
  FAILED: "FAILED",
} as const;

/** State of a signing request or of one signer within it. */
export const SigningStatus = {
  SENT: "SENT",
  AWAITING_SIGNATURE: "AWAITING_SIGNATURE",
  PENDING: "PENDING",
  SIGNED: "SIGNED",
  REJECTED: "REJECTED",
} as const;

/** Why signing ended when the document is cancelled. */
export const CancellationReason = {
  /** A signer refused to sign. */
  REJECTED_BY_SIGNER: "REJECTED_BY_SIGNER",
  /** The link of the current signer expired before they signed. */
  EXPIRED: "EXPIRED",
  /** The sender cancelled the signing. */
  CANCELLED_BY_SENDER: "CANCELLED_BY_SENDER",
} as const;

/**
 * Events Autosignly can POST to a webhook URL.
 *
 * The HTTP body is a JSON object with `eventId`, `companyId`,
 * `eventType`, `payload` and `companyApiId` (the environment id). Verify the
 * signature of the raw body before parsing it — see `webhooks`.
 */
export const WebhookEventType = {
  DOCUMENT_SIGNED: "DOCUMENT_SIGNED",
  DOCUMENT_ALL_SIGNATURES_DONE: "DOCUMENT_ALL_SIGNATURES_DONE",
  DOCUMENT_CANCELLED: "DOCUMENT_CANCELLED",
  DOCUMENT_RESTORED: "DOCUMENT_RESTORED",
} as const;

/** A person asked to sign a document. */
export interface Signer {
  firstName: string;
  lastName: string;
  email: string;
  /** ISO 3166-1 alpha-2, e.g. "PL". Decides the applicable signature policy. */
  country: string;
  /** E.164, e.g. "+48000000000". Required for AES with SMS verification. */
  phoneNumber?: string;
  /** BCP 47 tag for the signing UI shown to this signer. */
  locale?: string;
  /** Signing order, starting at 1. Signers are notified one after another. */
  order?: number;
  signatureType?: string;
  signatureVerificationMethod?: string;
}

/** Which company and environment a key and secret pair resolves to. */
export interface Credentials {
  valid: boolean;
  companyId?: string;
  /** Absent when the name is unavailable. */
  companyName?: string;
  environmentId?: string;
  /** "PROD" or "SANDBOX". */
  environmentType?: string;
  /** Set when called through `forClient`, absent otherwise. */
  clientId?: string;
}

/** An API client of your company: another business whose data you act on. */
export interface ApiClient {
  /** Pass it to `forClient` to act on the data of this client. */
  id: string;
  name: string;
  /** Tax number without separators and without the country prefix. */
  nip?: string;
  /** Tax number as it was written. */
  displayTaxId?: string;
  /** ISO 3166-1 alpha-2, e.g. "PL". */
  country?: string;
}

/** An API client to create. */
export interface ApiClientRequest {
  /**
   * Tax number. A Polish one is checked against the NIP checksum; separators and
   * the PL prefix are accepted.
   */
  nip: string;
  /** Up to 255 characters, unique among your API clients. */
  name: string;
  /** ISO 3166-1 alpha-2, e.g. "PL". PL when omitted. */
  country?: string;
}

/** A label from the company tag pool. */
export interface Tag {
  id: string;
  name: string;
  color?: string;
}

/** A signing key, by name and dates. The value exists only in the response that issued it. */
export interface WebhookKey {
  id: string;
  name: string;
  createdAt?: string;
  /** Set once the key stops verifying deliveries. */
  revokedAt?: string;
}

/** The registration now in force, with the signing key issued for it. */
export interface WebhookRegistered {
  /** Address deliveries are POSTed to, or undefined when they go through the CLI relay. */
  url?: string;
  /** Event names this environment is subscribed to. */
  events: string[];
  /** The key issued by this call. */
  key: WebhookKey;
  /** The signing key value. Returned here and nowhere else - store it now. */
  signingKey: string;
}

/** The webhook configuration, without any key value. Safe to log or show in a support screen. */
export interface WebhookConfiguration {
  url?: string;
  events: string[];
  /** Whether at least one key still verifies deliveries. */
  hasActiveSigningKey: boolean;
  /** Every key ever issued for this environment, by name and dates. */
  keys: WebhookKey[];
}

/** Whether a party is a business or a natural person. */
export const PartyType = {
  COMPANY: "COMPANY",
  PERSON: "PERSON",
} as const;

/** Registered address of a party. */
export interface PartyAddress {
  street?: string;
  number?: string;
  postalCode?: string;
  city?: string;
  /** ISO 3166-1 alpha-2, e.g. "PL". A Polish address makes the tax id subject to the NIP checksum. */
  countryCode?: string;
}

/**
 * A counterparty of the company — the other side of a document.
 *
 * A COMPANY is identified by `taxId` and needs an `address`; a PERSON needs a
 * `firstname` and an `email`. Parties belong to the environment of the key that
 * created them, so a sandbox key never sees a production party.
 */
export interface Party {
  type: string;
  name: string;
  firstname?: string;
  taxId?: string;
  email?: string;
  phone?: string;
  address?: PartyAddress;
  id?: string;
  createdAt?: string;
}

/** A signer as recorded on a document. */
export interface SignerDetails {
  email?: string;
  firstName?: string;
  lastName?: string;
  phoneNumber?: string;
  locale?: string;
  country?: string;
  signatureType?: string;
  signatureVerificationMethod?: string;
  /** Position in the signing order, starting at 1. */
  signingOrder?: number;
  /**
   * Sandbox only: this signer's signing page.
   *
   * A sandbox sends no e-mail and no SMS, so for every signer after the first
   * this is the only way to reach their signing page. Always absent in
   * production, where each signer is e-mailed their own link when their turn
   * comes. Populated for the signer who is currently awaiting signature.
   */
  sandboxSignUrl?: string;
  /**
   * When this signer signed, or absent while their signature is outstanding.
   *
   * Set once, when the signature is stored, and never moved afterwards. This is
   * the only per-signer progress the document carries: the document status tells
   * you whether everyone is done, not who.
   */
  signedAt?: string;
  /** When this signer refused to sign, if they did. */
  rejectedAt?: string;
  /** Comment left with the refusal, if any. */
  rejectionReason?: string;
}

/**
 * Where a signer stands, and the link they were given.
 *
 * Only the first signer still to sign carries `signUrl` — the next person gets
 * theirs once the previous one has signed.
 */
export interface SignerStatus {
  email?: string;
  status?: string;
  /**
   * Sandbox only: this signer's signing page.
   *
   * No production link is returned: it authorises signing on its own, so the
   * API caller must never hold one. In production each signer is e-mailed
   * their own. A sandbox e-mails nothing and its signatures carry no legal
   * weight, so the link is handed over to make the flow testable.
   */
  sandboxSignUrl?: string;
  /** When `sandboxSignUrl` stops working. Absent when there is no link. */
  expiresAt?: string;
}

/**
 * Full details of a document, including its signers and a link to its file.
 *
 * `fileUrl` is short-lived. Fetch the document again for a fresh link rather
 * than storing it. A document still being signed can be downloaded as well; it
 * then carries only the signatures collected so far.
 */
export interface Document {
  id: string;
  name?: string;
  companyId?: string;
  status?: string;
  signingMode?: string;
  signers: SignerDetails[];
  tags: Tag[];
  fileUrl?: string;
  /** When `fileUrl` stops working, in UTC. Absent when there is no link. */
  fileUrlExpiresAt?: string;
  /** Why signing ended. Absent unless the document is cancelled. */
  cancellationReason?: string;
}

/** One signature type a signer from a given country may be asked for. */
export interface AllowedSignatureType {
  type?: string;
  /** Only for AES: how such a signer may confirm their identity. Empty for SES and QES. */
  verificationMethods: string[];
}

/**
 * What may be asked of a signer from one country.
 *
 * Sending a signer with a combination this policy does not list is rejected when
 * the document goes out, so read the policy before building your signer form.
 */
export interface SignaturePolicy {
  country?: string;
  /** True for the fallback entry, which covers every country without its own rules. */
  defaultPolicy: boolean;
  signatureTypes: AllowedSignatureType[];
}

/** A country an SMS verification code can be delivered to. */
export interface SmsCountry {
  countryCode?: string;
  name?: string;
  /** International dialing prefix the phone number has to start with, e.g. "+48". */
  dialingPrefix?: string;
}

/**
 * A file attached to a document.
 *
 * Attachments are converted to PDF and merged into the document when it is sent
 * for signing, behind an index page listing each one with its checksum, so a
 * single signature covers the document and everything attached to it.
 */
export interface Attachment {
  id: string;
  orderIndex: number;
  fileName?: string;
  format?: string;
  sizeBytes: number;
  sha256?: string;
  pageCount?: number;
  status?: string;
  fileUrl?: string;
}

/** A document as it appears in a list — no signers, no file link. */
export interface DocumentSummary {
  id: string;
  name?: string;
  status?: string;
  signingMode?: string;
  createdAt?: string;
  tags: Tag[];
  /** Why signing ended. Absent unless the document is cancelled. */
  cancellationReason?: string;
}

/** One page of a listing. */
export interface Page<T> {
  content: T[];
  number: number;
  size: number;
  totalElements: number;
  totalPages: number;
}

/** The outcome of sending an existing document for signature. */
export interface SigningRequestResult {
  documentId?: string;
  status?: string;
  signers: SignerStatus[];
}

/** One signer has signed. */
export interface DocumentSignedPayload {
  documentId: string;
  signerId?: string;
  email?: string;
}

/** Every signature has been collected. */
export interface DocumentAllSignaturesDonePayload {
  documentId: string;
}

/** Signing ended without a complete set of signatures. */
export interface DocumentCancelledPayload {
  documentId: string;
  cancellationReason?: string;
  /** The signer who refused or whose link expired. Absent when the sender cancelled. */
  signerId?: string;
  cancelledAt?: string;
}

/** A cancelled document was restored. */
export interface DocumentRestoredPayload {
  documentId: string;
  restoredAt?: string;
}

/** Delivery body for DOCUMENT_SIGNED. */
export interface DocumentSignedWebhook {
  eventId: string;
  companyId?: string;
  eventType?: string;
  payload?: DocumentSignedPayload;
  companyApiId?: string;
  /** The API client the event concerns; `companyId` is then the vendor. Absent for your own documents. */
  clientId?: string;
}

/** Delivery body for DOCUMENT_ALL_SIGNATURES_DONE. */
export interface DocumentAllSignaturesDoneWebhook {
  eventId: string;
  companyId?: string;
  eventType?: string;
  payload?: DocumentAllSignaturesDonePayload;
  companyApiId?: string;
  /** The API client the event concerns; `companyId` is then the vendor. Absent for your own documents. */
  clientId?: string;
}

/** Delivery body for DOCUMENT_CANCELLED. */
export interface DocumentCancelledWebhook {
  eventId: string;
  companyId?: string;
  eventType?: string;
  payload?: DocumentCancelledPayload;
  companyApiId?: string;
  /** The API client the event concerns; `companyId` is then the vendor. Absent for your own documents. */
  clientId?: string;
}

/** Delivery body for DOCUMENT_RESTORED. */
export interface DocumentRestoredWebhook {
  eventId: string;
  companyId?: string;
  eventType?: string;
  payload?: DocumentRestoredPayload;
  companyApiId?: string;
  /** The API client the event concerns; `companyId` is then the vendor. Absent for your own documents. */
  clientId?: string;
}

type Json = Record<string, unknown>;

const str = (value: unknown): string | undefined =>
  typeof value === "string" && value.length > 0 ? value : undefined;

export function toTag(payload: Json): Tag {
  return {
    id: String(payload.id ?? ""),
    name: String(payload.name ?? ""),
    color: str(payload.color),
  };
}

export function toWebhookKey(payload: Json): WebhookKey {
  return {
    id: String(payload.id ?? ""),
    name: String(payload.name ?? ""),
    createdAt: str(payload.createdAt),
    revokedAt: str(payload.revokedAt),
  };
}

export function toWebhookRegistered(payload: Json): WebhookRegistered {
  return {
    url: str(payload.url),
    events: Array.isArray(payload.events) ? payload.events.map(String) : [],
    key: toWebhookKey((payload.key ?? {}) as Json),
    signingKey: String(payload.signingKey ?? ""),
  };
}

export function toWebhookConfiguration(payload: Json): WebhookConfiguration {
  return {
    url: str(payload.url),
    events: Array.isArray(payload.events) ? payload.events.map(String) : [],
    hasActiveSigningKey: payload.hasActiveSigningKey === true,
    keys: Array.isArray(payload.keys) ? payload.keys.map((key) => toWebhookKey(key as Json)) : [],
  };
}

export function toPartyAddress(payload: Json): PartyAddress {
  return {
    street: str(payload.street),
    number: str(payload.number),
    postalCode: str(payload.postalCode),
    city: str(payload.city),
    countryCode: str(payload.countryCode),
  };
}

export function toParty(payload: Json): Party {
  const address = payload.address;
  return {
    type: String(payload.type ?? ""),
    name: String(payload.name ?? ""),
    firstname: str(payload.firstname),
    taxId: str(payload.taxId),
    email: str(payload.email),
    phone: str(payload.phone),
    address:
      address && typeof address === "object" ? toPartyAddress(address as Json) : undefined,
    id: str(payload.id),
    createdAt: str(payload.createdAt),
  };
}

export function partyToPayload(party: Party): Json {
  const payload: Json = { type: party.type, name: party.name };
  if (party.firstname !== undefined) payload.firstname = party.firstname;
  if (party.taxId !== undefined) payload.taxId = party.taxId;
  if (party.email !== undefined) payload.email = party.email;
  if (party.phone !== undefined) payload.phone = party.phone;
  if (party.address !== undefined) {
    const address: Json = {};
    if (party.address.street !== undefined) address.street = party.address.street;
    if (party.address.number !== undefined) address.number = party.address.number;
    if (party.address.postalCode !== undefined) address.postalCode = party.address.postalCode;
    if (party.address.city !== undefined) address.city = party.address.city;
    if (party.address.countryCode !== undefined) address.countryCode = party.address.countryCode;
    payload.address = address;
  }
  return payload;
}

export function toSignerDetails(payload: Json): SignerDetails {
  return {
    email: str(payload.email),
    firstName: str(payload.firstName),
    lastName: str(payload.lastName),
    phoneNumber: str(payload.phoneNumber),
    locale: str(payload.locale),
    country: str(payload.country),
    signatureType: str(payload.signatureType),
    signatureVerificationMethod: str(payload.signatureVerificationMethod),
    signingOrder:
      typeof payload.signingOrder === "number" ? payload.signingOrder : undefined,
    sandboxSignUrl: str(payload.sandboxSignUrl),
    signedAt: str(payload.signedAt),
    rejectedAt: str(payload.rejectedAt),
    rejectionReason: str(payload.rejectionReason),
  };
}

export function toSignerStatus(payload: Json): SignerStatus {
  return {
    email: str(payload.email),
    status: str(payload.status),
    sandboxSignUrl: str(payload.sandboxSignUrl),
    expiresAt: str(payload.expiresAt),
  };
}

const list = (value: unknown): Json[] => (Array.isArray(value) ? (value as Json[]) : []);

export function toAllowedSignatureType(payload: Json): AllowedSignatureType {
  return {
    type: str(payload.type),
    verificationMethods: list(payload.verificationMethods).map(String),
  };
}

export function toSignaturePolicy(payload: Json): SignaturePolicy {
  return {
    country: str(payload.country),
    defaultPolicy: payload.defaultPolicy === true,
    signatureTypes: list(payload.signatureTypes).map(toAllowedSignatureType),
  };
}

export function toSmsCountry(payload: Json): SmsCountry {
  return {
    countryCode: str(payload.countryCode),
    name: str(payload.name),
    dialingPrefix: str(payload.dialingPrefix),
  };
}

export function toAttachment(payload: Json): Attachment {
  return {
    id: String(payload.id ?? ""),
    orderIndex: typeof payload.orderIndex === "number" ? payload.orderIndex : 0,
    fileName: str(payload.fileName),
    format: str(payload.format),
    sizeBytes: typeof payload.sizeBytes === "number" ? payload.sizeBytes : 0,
    sha256: str(payload.sha256),
    pageCount: typeof payload.pageCount === "number" ? payload.pageCount : undefined,
    status: str(payload.status),
    fileUrl: str(payload.fileUrl),
  };
}

export function toDocument(payload: Json): Document {
  return {
    id: String(payload.id ?? ""),
    name: str(payload.name),
    companyId: str(payload.companyId),
    status: str(payload.status),
    signingMode: str(payload.signingMode),
    signers: list(payload.signerResponses).map(toSignerDetails),
    tags: list(payload.tags).map(toTag),
    fileUrl: str(payload.fileUrl),
    fileUrlExpiresAt: str(payload.fileUrlExpiresAt),
    cancellationReason: str(payload.cancellationReason),
  };
}

export function toDocumentSummary(payload: Json): DocumentSummary {
  return {
    id: String(payload.id ?? ""),
    name: str(payload.name),
    status: str(payload.status),
    signingMode: str(payload.signingMode),
    createdAt: str(payload.createdAt),
    tags: list(payload.tags).map(toTag),
    cancellationReason: str(payload.cancellationReason),
  };
}

export function toCredentials(payload: Json): Credentials {
  return {
    valid: Boolean(payload.valid),
    companyId: str(payload.companyId),
    companyName: str(payload.companyName),
    environmentId: str(payload.environmentId),
    environmentType: str(payload.environmentType),
    clientId: str(payload.clientId),
  };
}

export function toApiClient(payload: Json): ApiClient {
  return {
    id: String(payload.id ?? ""),
    name: String(payload.name ?? ""),
    nip: str(payload.nip),
    displayTaxId: str(payload.displayTaxId),
    country: str(payload.country),
  };
}

export function apiClientToPayload(request: ApiClientRequest): Json {
  const payload: Json = { nip: request.nip, name: request.name };
  if (request.country !== undefined) payload.country = request.country;
  return payload;
}

export function toSigningRequestResult(payload: Json): SigningRequestResult {
  return {
    documentId: str(payload.documentId),
    status: str(payload.status),
    signers: list(payload.signers).map(toSignerStatus),
  };
}

export function toDocumentSignedPayload(payload: Json): DocumentSignedPayload {
  return {
    documentId: String(payload.documentId ?? ""),
    signerId: str(payload.signerId),
    email: str(payload.email),
  };
}

export function toDocumentAllSignaturesDonePayload(payload: Json): DocumentAllSignaturesDonePayload {
  return { documentId: String(payload.documentId ?? "") };
}

export function toDocumentCancelledPayload(payload: Json): DocumentCancelledPayload {
  return {
    documentId: String(payload.documentId ?? ""),
    cancellationReason: str(payload.cancellationReason),
    signerId: str(payload.signerId),
    cancelledAt: str(payload.cancelledAt),
  };
}

export function toDocumentRestoredPayload(payload: Json): DocumentRestoredPayload {
  return {
    documentId: String(payload.documentId ?? ""),
    restoredAt: str(payload.restoredAt),
  };
}

function toWebhookEnvelope<T>(
  payload: Json,
  inner: (body: Json) => T,
): {
  eventId: string;
  companyId?: string;
  eventType?: string;
  payload?: T;
  companyApiId?: string;
  clientId?: string;
} {
  const nested = payload.payload;
  return {
    eventId: String(payload.eventId ?? ""),
    companyId: str(payload.companyId),
    eventType: str(payload.eventType),
    payload: nested && typeof nested === "object" ? inner(nested as Json) : undefined,
    companyApiId: str(payload.companyApiId),
    clientId: str(payload.clientId),
  };
}

export function toDocumentSignedWebhook(payload: Json): DocumentSignedWebhook {
  return toWebhookEnvelope(payload, toDocumentSignedPayload);
}

export function toDocumentAllSignaturesDoneWebhook(payload: Json): DocumentAllSignaturesDoneWebhook {
  return toWebhookEnvelope(payload, toDocumentAllSignaturesDonePayload);
}

export function toDocumentCancelledWebhook(payload: Json): DocumentCancelledWebhook {
  return toWebhookEnvelope(payload, toDocumentCancelledPayload);
}

export function toDocumentRestoredWebhook(payload: Json): DocumentRestoredWebhook {
  return toWebhookEnvelope(payload, toDocumentRestoredPayload);
}

export function toPage<T>(payload: Json | null, factory: (item: Json) => T): Page<T> {
  const content = list(payload?.content).map(factory);
  const info = (payload?.page ?? {}) as Json;
  return {
    content,
    number: Number(info.number ?? 0),
    size: Number(info.size ?? content.length),
    totalElements: Number(info.totalElements ?? content.length),
    totalPages: Number(info.totalPages ?? (content.length > 0 ? 1 : 0)),
  };
}

export function signerToPayload(signer: Signer): Json {
  const payload: Json = {
    firstName: signer.firstName,
    lastName: signer.lastName,
    email: signer.email,
    country: signer.country,
  };
  if (signer.phoneNumber) payload.phoneNumber = signer.phoneNumber;
  if (signer.locale) payload.locale = signer.locale;
  if (signer.order !== undefined) payload.order = signer.order;
  if (signer.signatureType) payload.signatureType = signer.signatureType;
  if (signer.signatureVerificationMethod) {
    payload.signatureVerificationMethod = signer.signatureVerificationMethod;
  }
  return payload;
}
