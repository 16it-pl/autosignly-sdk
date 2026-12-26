/**
 * Node.js client for the Autosignly API.
 *
 *     import { AutosignlyClient } from "@16it/autosignly";
 *
 *     const client = new AutosignlyClient(process.env.AUTOSIGNLY_API_KEY!, process.env.AUTOSIGNLY_API_SECRET!);
 *     const documentId = await client.uploadAndSign({
 *       pdf: await readFile("contract.pdf"),
 *       documentName: "Contract",
 *       signers: [{ firstName: "Test", lastName: "Signer", email: "signer1@example.com", country: "PL" }],
 *     });
 */

export { AutosignlyClient, PRODUCTION_BASE_URL } from "./client.js";
export type {
  ClientOptions,
  ListClientsOptions,
  ListDocumentsOptions,
  SendForSigningOptions,
  UploadAndSignOptions,
} from "./client.js";
export {
  AutosignlyError,
  AuthenticationError,
  ConnectionError,
  InvalidSignatureError,
  NotFoundError,
  PermissionDeniedError,
  RateLimitError,
  ServerError,
  ValidationError,
} from "./errors.js";
export {
  AttachmentFormat,
  AttachmentStatus,
  DocumentStatus,
  EnvironmentType,
  PartyType,
  SignatureMode,
  SignatureType,
  SigningMode,
  SigningStatus,
  VerificationMethod,
  CancellationReason,
  WebhookEventType,
} from "./models.js";
export type {
  AllowedSignatureType,
  ApiClient,
  ApiClientRequest,
  Attachment,
  Credentials,
  Document,
  DocumentSummary,
  Page,
  Party,
  PartyAddress,
  Signer,
  SignaturePolicy,
  SignerDetails,
  SignerStatus,
  SigningRequestResult,
  SmsCountry,
  Tag,
  DocumentSignedPayload,
  DocumentAllSignaturesDonePayload,
  DocumentCancelledPayload,
  DocumentRestoredPayload,
  DocumentSignedWebhook,
  DocumentAllSignaturesDoneWebhook,
  DocumentCancelledWebhook,
  DocumentRestoredWebhook,
  WebhookConfiguration,
  WebhookKey,
  WebhookRegistered,
} from "./models.js";
export * as webhooks from "./webhooks.js";
export { VERSION } from "./version.js";
