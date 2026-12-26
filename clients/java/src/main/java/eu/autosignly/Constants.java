package eu.autosignly;

/**
 * Values the API understands.
 *
 * <p>Plain strings rather than enums on purpose: the API may gain new values
 * over time, and a client that fails on an unknown value would break on a
 * server-side addition. These constants list what is known at release time.
 */
public final class Constants {

    private Constants() {}

    /** Legal strength of a signature. */
    public static final class SignatureType {
        private SignatureType() {}
        /** Qualified — the strongest, backed by a qualified certificate. */
        public static final String QES = "QES";
        /** Advanced — identity verified by SMS or a bank login. */
        public static final String AES = "AES";
        /** Simple — the default. */
        public static final String SES = "SES";
    }

    /** How an advanced signature verifies the signer's identity. */
    public static final class VerificationMethod {
        private VerificationMethod() {}
        /** A one-time code sent to the phone number of the signer. */
        public static final String SMS = "SMS";
        /** Bank or national identity provider. */
        public static final String WK = "WK";
        /** A key held on the registered mobile device of the signer. */
        public static final String BIOMETRIC = "BIOMETRIC";
        /** A WebAuthn authenticator of the browser device: Face ID, fingerprint or PIN. */
        public static final String WEBAUTHN = "WEBAUTHN";
    }

    /** Where signatures are placed on the document. */
    public static final class SignatureMode {
        private SignatureMode() {}
        /** The signer places a visual stamp on the document. */
        public static final String STAMP = "STAMP";
        /** Signatures are collected on a card appended to the document. */
        public static final String SIGNATURES_CARD = "SIGNATURES_CARD";
    }

    /** Lifecycle of a document. */
    public static final class DocumentStatus {
        private DocumentStatus() {}
        /** Created, signers not yet assigned. */
        public static final String GENERATED = "GENERATED";
        /** Signers assigned, nothing sent yet. */
        public static final String SIGNERS_ASSIGNED = "SIGNERS_ASSIGNED";
        /** The initial USB seal is in progress; invitations have not gone out yet. */
        public static final String AWAITING_INITIAL_USB_SIGN = "AWAITING_INITIAL_USB_SIGN";
        /** The initial seal failed and is retried automatically every hour, for up to 12 hours. */
        public static final String NEED_RETRY_USB_INITIAL = "NEED_RETRY_USB_INITIAL";
        /** The initial seal ran out of retries and waits for a manual one. */
        public static final String USB_SIGN_INITIAL_FAILED = "USB_SIGN_INITIAL_FAILED";
        /** Invitations sent, nobody has signed yet. */
        public static final String WAITING_FOR_SIGNATURE = "WAITING_FOR_SIGNATURE";
        /** At least one signer has signed. */
        public static final String SIGNING_IN_PROGRESS = "SIGNING_IN_PROGRESS";
        /** The final USB seal is in progress. */
        public static final String AWAITING_FINAL_USB_SIGN = "AWAITING_FINAL_USB_SIGN";
        /** The final seal failed and is retried automatically every hour, for up to 12 hours. */
        public static final String NEED_RETRY_USB_FINALIZE = "NEED_RETRY_USB_FINALIZE";
        /** The final seal ran out of retries and waits for a manual one. */
        public static final String USB_SIGN_FINAL_FAILED = "USB_SIGN_FINAL_FAILED";
        /** Every signature is in and the closing seal has been applied. */
        public static final String SIGNED = "SIGNED";
        /** Ended for good: a refusal, an expired link, or a cancellation after a signature. */
        public static final String CANCELLED = "CANCELLED";
        /** Cancelled by the sender before any signature; can be restored to GENERATED. */
        public static final String CANCELLED_REMOVABLE = "CANCELLED_REMOVABLE";
    }

    /** Whether a document still needs signatures. */
    public static final class SigningMode {
        private SigningMode() {}
        public static final String REQUIRES_SIGNATURE = "REQUIRES_SIGNATURE";
        public static final String ALREADY_SIGNED = "ALREADY_SIGNED";
        public static final String NO_SIGNATURE_REQUIRED = "NO_SIGNATURE_REQUIRED";
    }

    /** State of a signing request or of one signer within it. */
    public static final class SigningStatus {
        private SigningStatus() {}
        public static final String SENT = "SENT";
        public static final String AWAITING_SIGNATURE = "AWAITING_SIGNATURE";
        public static final String PENDING = "PENDING";
    }

    /** What kind of party this is. */
    public static final class PartyType {
        private PartyType() {}
        /** A business, identified by its tax id. */
        public static final String COMPANY = "COMPANY";
        /** A natural person, identified by a name and an e-mail. */
        public static final String PERSON = "PERSON";
    }

    /** Format of an attached file, detected from its content. */
    public static final class AttachmentFormat {
        private AttachmentFormat() {}
        public static final String PDF = "PDF";
        public static final String JPEG = "JPEG";
        public static final String PNG = "PNG";
        public static final String HEIC = "HEIC";
    }

    /** Whether an attachment is ready to be merged into the document. */
    public static final class AttachmentStatus {
        private AttachmentStatus() {}
        /** Converted to PDF and ready to be merged. */
        public static final String READY = "READY";
        /** Conversion failed; the attachment is skipped when the document is signed. */
        public static final String FAILED = "FAILED";
    }

    /** Which environment a key and secret pair belongs to. */
    public static final class EnvironmentType {
        private EnvironmentType() {}
        public static final String PROD = "PROD";
        public static final String SANDBOX = "SANDBOX";
    }

    /**
     * Why signing ended when the document is cancelled.
     */
    public static final class CancellationReason {
        private CancellationReason() {}
        /** A signer refused to sign. */
        public static final String REJECTED_BY_SIGNER = "REJECTED_BY_SIGNER";
        /** The link of the current signer expired before they signed. */
        public static final String EXPIRED = "EXPIRED";
        /** The sender cancelled the signing. */
        public static final String CANCELLED_BY_SENDER = "CANCELLED_BY_SENDER";
    }

    /**
     * Events Autosignly can POST to a webhook URL.
     *
     * <p>The HTTP body is a JSON object with {@code eventId}, {@code companyId},
     * {@code eventType}, {@code payload} and {@code companyApiId}
     * (the environment id). Verify the signature of the raw body before parsing it.
     */
    public static final class WebhookEventType {
        private WebhookEventType() {}
        public static final String DOCUMENT_SIGNED = "DOCUMENT_SIGNED";
        public static final String DOCUMENT_ALL_SIGNATURES_DONE = "DOCUMENT_ALL_SIGNATURES_DONE";
        public static final String DOCUMENT_CANCELLED = "DOCUMENT_CANCELLED";
        public static final String DOCUMENT_RESTORED = "DOCUMENT_RESTORED";
    }
}
