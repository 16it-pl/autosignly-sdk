"""Contract test: every field name this client reads or sends must exist in the
published OpenAPI schema.

The field lists are not written by hand. Each parser is called with a mapping
that records which keys it asks for, so a parser that starts reading a different
key is checked automatically — which a hand-kept list would never do.

Runs offline against ``spec/autodocuments-v1.yaml``: no environment, no network.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

import pytest
import yaml

from autosignly.client import _to_page
from autosignly.models import (
    AllowedSignatureType,
    ApiClient,
    Attachment,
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
    Credentials,
    Document,
    DocumentSummary,
    Party,
    PartyAddress,
    SignaturePolicy,
    Signer,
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
)

SPEC = yaml.safe_load(
    (Path(__file__).resolve().parents[3] / "spec" / "autodocuments-v1.yaml").read_text()
)


def properties_of(schema: str) -> set[str]:
    found = SPEC["components"]["schemas"].get(schema)
    assert found is not None, f"schema {schema} is missing from the spec"
    return set(found.get("properties") or {})


class Recorder(dict):
    """A payload that remembers every key asked of it."""

    def __init__(self) -> None:
        super().__init__()
        self.seen: set[str] = set()

    def get(self, key: str, default: Any = None) -> Any:
        self.seen.add(key)
        return default

    def __getitem__(self, key: str) -> Any:
        self.seen.add(key)
        raise KeyError(key)


def keys_read_by(parse: Callable[[dict], Any]) -> set[str]:
    recorder = Recorder()
    try:
        parse(recorder)
    except KeyError:
        pass
    return recorder.seen


PARSERS = [
    ("ApiClient", "ClientResponse", ApiClient.from_payload),
    ("Attachment", "AttachmentResponse", Attachment.from_payload),
    ("SignaturePolicy", "SignaturePolicy", SignaturePolicy.from_payload),
    ("AllowedSignatureType", "AllowedSignatureType", AllowedSignatureType.from_payload),
    ("SmsCountry", "SmsCountry", SmsCountry.from_payload),
    ("Document", "DocumentInfoResponse", Document.from_payload),
    ("DocumentSummary", "DocumentListItemResponse", DocumentSummary.from_payload),
    ("SignerDetails", "SignerResponse", SignerDetails.from_payload),
    ("SignerStatus", "SignerStatusResponse", SignerStatus.from_payload),
    ("Credentials", "CredentialsResponse", Credentials.from_payload),
    ("SigningRequestResult", "SendForSigningResponse", SigningRequestResult.from_payload),
    ("Tag", "TagResponse", Tag.from_payload),
    ("Party", "Party", Party.from_payload),
    ("PartyAddress", "PartyAddress", PartyAddress.from_payload),
    ("DocumentSignedPayload", "DocumentSignedPayload", DocumentSignedPayload.from_payload),
    ("DocumentAllSignaturesDonePayload", "DocumentAllSignaturesDonePayload", DocumentAllSignaturesDonePayload.from_payload),
    ("DocumentCancelledPayload", "DocumentCancelledPayload", DocumentCancelledPayload.from_payload),
    ("DocumentRestoredPayload", "DocumentRestoredPayload", DocumentRestoredPayload.from_payload),
    ("DocumentSignedWebhook", "DocumentSignedWebhook", DocumentSignedWebhook.from_payload),
    ("DocumentAllSignaturesDoneWebhook", "DocumentAllSignaturesDoneWebhook", DocumentAllSignaturesDoneWebhook.from_payload),
    ("DocumentCancelledWebhook", "DocumentCancelledWebhook", DocumentCancelledWebhook.from_payload),
    ("DocumentRestoredWebhook", "DocumentRestoredWebhook", DocumentRestoredWebhook.from_payload),
    ("WebhookRegistered", "WebhookRegistered", WebhookRegistered.from_payload),
    ("WebhookConfiguration", "WebhookConfiguration", WebhookConfiguration.from_payload),
    ("WebhookKey", "WebhookKey", WebhookKey.from_payload),
]


@pytest.mark.parametrize(("name", "schema", "parse"), PARSERS, ids=[p[0] for p in PARSERS])
def test_parser_only_reads_declared_fields(name: str, schema: str, parse) -> None:
    unknown = sorted(keys_read_by(parse) - properties_of(schema))
    assert unknown == [], f"{name} reads fields the API does not send: {', '.join(unknown)}"


class CompleteRecorder(Recorder):
    def __bool__(self) -> bool:
        return True

    def get(self, key: str, default: Any = None) -> Any:
        self.seen.add(key)
        return CompleteRecorder()

    def __getitem__(self, key: str) -> Any:
        self.seen.add(key)
        return ""


@pytest.mark.parametrize(("name", "schema", "parse"), PARSERS, ids=[p[0] for p in PARSERS])
def test_parser_reads_every_declared_field(name: str, schema: str, parse) -> None:
    recorder = CompleteRecorder()
    parse(recorder)

    uncovered = sorted(properties_of(schema) - recorder.seen)
    assert uncovered == [], f"{name} misses fields the API sends: {', '.join(uncovered)}"


@pytest.mark.parametrize(
    ("schema", "constants"),
    [
        ("SignatureType", SignatureType),
        ("VerificationMethod", VerificationMethod),
        ("SignatureMode", SignatureMode),
        ("DocumentSigningMode", SigningMode),
        ("SigningStatusV1", SigningStatus),
        ("DocumentStatus", DocumentStatus),
        ("EnvironmentType", EnvironmentType),
        ("PartyType", PartyType),
        ("AttachmentFormat", AttachmentFormat),
        ("DocumentAttachmentStatus", AttachmentStatus),
        ("CancellationReason", CancellationReason),
    ],
)
def test_constants_cover_every_enum_value(schema: str, constants: type) -> None:
    missing = set(SPEC["components"]["schemas"][schema]["enum"]) - set(vars(constants))
    assert missing == set()


def _parameter_names(path: str, method: str) -> set[str]:
    return {param["name"] for param in SPEC["paths"][path][method]["parameters"]}


def test_client_and_tag_filters_and_the_vendor_header_exist() -> None:
    clients = _parameter_names("/api/publics/v1/clients", "get")
    assert {"page", "size", "sort"} <= clients
    assert "Vendor-Client" not in clients
    assert {"name", "page", "size", "sort", "Vendor-Client"} <= _parameter_names("/api/publics/v1/tags", "get")
    assert "Vendor-Client" in _parameter_names("/api/publics/v1/documents/{documentId}", "delete")
    assert properties_of("ClientRequest") == {"nip", "name", "country"}


def test_page_reads_the_envelope_the_api_sends() -> None:
    envelope = properties_of("PageResponseDocumentListItemResponseV1")
    unknown = sorted(keys_read_by(lambda payload: _to_page(payload, lambda item: None)) - envelope)
    assert unknown == []

    info = properties_of("PageInfo")
    for counter in ("number", "size", "totalElements", "totalPages"):
        assert counter in info, f"PageInfo lost {counter}"


def test_signer_sends_only_fields_the_api_accepts() -> None:
    payload = Signer(
        first_name="Test",
        last_name="Signer",
        email="signer1@example.com",
        country="PL",
        phone_number="+48000000000",
        locale="pl",
        order=1,
        signature_type="AES",
        signature_verification_method="SMS",
    ).to_payload()

    unknown = sorted(set(payload) - properties_of("ExternalSignerRequest"))
    assert unknown == [], f"unknown signer fields: {', '.join(unknown)}"


def test_party_sends_only_fields_the_api_accepts() -> None:
    payload = Party(
        type="COMPANY",
        name="Test Company",
        firstname="Test",
        tax_id="1234567890",
        email="contact@example.com",
        phone="+48000000000",
        address=PartyAddress(
            street="Test Street", number="1/2", postal_code="00-000",
            city="Test City", country_code="PL",
        ),
    ).to_payload()

    unknown = sorted(set(payload) - properties_of("PartyRequest"))
    assert unknown == [], f"unknown party fields: {', '.join(unknown)}"

    address_unknown = sorted(set(payload["address"]) - properties_of("PartyAddress"))
    assert address_unknown == [], f"unknown address fields: {', '.join(address_unknown)}"


def test_party_filters_the_client_sends_exist() -> None:
    declared = {
        param["name"]
        for param in SPEC["paths"]["/api/publics/v1/parties"]["get"]["parameters"]
    }

    assert {"name", "type", "page", "size"} <= declared


def test_party_page_envelope_is_declared() -> None:
    envelope = properties_of("PageResponsePartyResponseV1")
    assert {"content", "page"} <= envelope


def test_document_filters_the_client_sends_exist() -> None:
    declared = {
        param["name"]
        for param in SPEC["paths"]["/api/publics/v1/documents"]["get"]["parameters"]
    }

    assert {"status", "tagId", "cancellationReason", "page", "size", "sort"} <= declared


def test_every_endpoint_the_client_calls_exists() -> None:
    called = {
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
    }
    missing = sorted(called - set(SPEC["paths"]))
    assert missing == [], f"endpoints gone from the API: {', '.join(missing)}"


def _resolve_parameter_description(parameters: list[dict], name: str) -> str:
    """The verification algorithm lives on the X-Webhook-* parameter descriptions, not on
    the operation description — and the spec may declare a parameter inline or as a
    `$ref` into `components.parameters` (the real generator deduplicates repeated
    parameters that way). Resolve either shape rather than assuming one."""
    for param in parameters:
        if "$ref" in param:
            ref_name = param["$ref"].rsplit("/", 1)[1]
            param = SPEC["components"]["parameters"][ref_name]
        if param.get("name") == name:
            return param.get("description", "")
    raise AssertionError(f"parameter {name} not declared on the DOCUMENT_SIGNED webhook")


def test_webhook_deliveries_are_in_the_spec() -> None:
    webhooks = SPEC.get("webhooks") or {}
    assert set(webhooks) >= {
        "DOCUMENT_SIGNED",
        "DOCUMENT_ALL_SIGNATURES_DONE",
        "DOCUMENT_CANCELLED",
        "DOCUMENT_RESTORED",
    }

    signed = webhooks["DOCUMENT_SIGNED"]
    parameters = (signed.get("parameters") or []) + (signed["post"].get("parameters") or [])
    signature_description = _resolve_parameter_description(parameters, "X-Webhook-Signature")
    timestamp_description = _resolve_parameter_description(parameters, "X-Webhook-Timestamp")
    assert "HMAC-SHA256" in signature_description
    assert "v1=" in signature_description
    assert "300" in timestamp_description

    assert webhooks["DOCUMENT_SIGNED"]["post"]["requestBody"]["content"]["application/json"]["schema"][
        "$ref"
    ] == "#/components/schemas/DocumentSignedWebhook"
