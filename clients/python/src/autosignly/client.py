"""HTTP client for the Autosignly public API."""

from __future__ import annotations

import copy
import json
import mimetypes
import random
import time
import uuid
from typing import Any, Iterator, Mapping, Sequence

import httpx

from . import errors
from ._version import __version__
from .models import (
    AllowedSignatureType,
    ApiClient,
    Attachment,
    Credentials,
    Document,
    DocumentSummary,
    Page,
    Party,
    SignaturePolicy,
    Signer,
    SigningRequestResult,
    SmsCountry,
    Tag,
    WebhookConfiguration,
    WebhookRegistered,
)

PRODUCTION_BASE_URL = "https://app.autosignly.eu/api"
API_PREFIX = "/publics/v1"
_VENDOR_CLIENT_HEADER = "Vendor-Client"

_RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
_MAX_RETRY_DELAY = 60.0
_IDEMPOTENT_METHODS = frozenset({"GET", "DELETE"})


class AutosignlyClient:
    """Client for the Autosignly API.

    Credentials are a key and secret pair created in the Autosignly application.
    Each environment, production or sandbox, has its own pair, and the pair
    decides which environment a call operates on.

    The secret must never reach a browser or a mobile app. This client is meant
    to run on your own server.
    """

    def __init__(
        self,
        api_key: str,
        api_secret: str,
        *,
        base_url: str = PRODUCTION_BASE_URL,
        timeout: float = 30.0,
        max_retries: int = 2,
        http_client: httpx.Client | None = None,
    ) -> None:
        if not api_key or not api_secret:
            raise ValueError("api_key and api_secret are required")

        self._base_url = base_url.rstrip("/")
        self._max_retries = max(0, max_retries)
        self._owns_client = http_client is None
        self._http = http_client or httpx.Client(timeout=timeout)
        self._headers = {
            "X-API-KEY": api_key,
            "X-API-SECRET": api_secret,
            "Accept": "application/json",
            "User-Agent": f"autosignly-python/{__version__}",
        }

    def __enter__(self) -> "AutosignlyClient":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def close(self) -> None:
        """Release the underlying connection pool."""
        if self._owns_client:
            self._http.close()

    # -- API clients ---------------------------------------------------------

    def for_client(self, client_id: str) -> "AutosignlyClient":
        """Return a client that acts on the data of one of your API clients.

        Every call made through it carries the ``Vendor-Client`` header. Keys,
        rate limits, webhooks and billing stay yours. This instance is left
        unchanged, so both can be used side by side. They share one connection
        pool: closing this instance ends both.

        The API client has to belong to the environment of the key; an unknown
        one raises ``NotFoundError`` on the first call. API clients, webhooks
        and ``validate_credentials`` are not available this way and are refused
        with a 400: call them on the original instance.
        """
        if not client_id:
            raise ValueError("client_id is required")
        scoped = copy.copy(self)
        scoped._owns_client = False
        scoped._headers = {**self._headers, _VENDOR_CLIENT_HEADER: client_id}
        return scoped

    def create_client(self, *, nip: str, name: str, country: str | None = None) -> ApiClient:
        """Add an API client of your company, in the environment of the key.

        Pass the returned ``id`` to ``for_client`` to act on its data. A Polish
        ``nip`` is checked against its checksum; separators and the PL prefix
        are accepted. ``country`` is ISO 3166-1 alpha-2 and means PL when omitted.

        The tax number and the name must both be unique among your API clients;
        a repeated one is rejected with ``ValidationError``, so this call is not
        safe to repeat blindly.
        """
        body = {"nip": nip, "name": name}
        if country is not None:
            body["country"] = country
        return ApiClient.from_payload(self._request("POST", "/clients", json_body=body) or {})

    def list_clients(self, *, page: int = 0, size: int = 20, sort: str | None = None) -> Page[ApiClient]:
        """Return one page of the API clients of your company in this environment.

        ``sort`` takes ``name,asc`` or ``name,desc``.
        """
        params: list[tuple[str, Any]] = [("page", page), ("size", size)]
        if sort:
            params.append(("sort", sort))
        payload = self._request("GET", "/clients", params=params)
        return _to_page(payload, ApiClient.from_payload)

    def iter_clients(self, *, size: int = 50, sort: str | None = None) -> Iterator[ApiClient]:
        """Walk every API client, fetching further pages as needed."""
        page_number = 0
        while True:
            page = self.list_clients(page=page_number, size=size, sort=sort)
            yield from page.content
            if not page.has_next:
                return
            page_number += 1

    def delete_client(self, client_id: str) -> None:
        """Delete an API client together with its data.

        You lose access to it within about 90 seconds. Its documents and files
        are removed permanently after 3 days; signatures already in progress can
        still be completed. An unknown client raises ``NotFoundError``.
        """
        self._request("DELETE", f"/clients/{client_id}")

    # -- credentials ---------------------------------------------------------

    def validate_credentials(self) -> bool:
        """Report whether this key and secret pair is accepted.

        Invalid credentials return ``False`` rather than raising, mirroring the
        API, which never answers this call with an authentication error so that
        keys cannot be probed.
        """
        payload = self._request("GET", "/api-key")
        return bool(payload.get("valid", False))

    def describe_credentials(self) -> Credentials:
        """Report which company and environment this key and secret resolve to.

        Useful before a first call: it says whether the pair points at
        production or at a sandbox, without touching any document.
        """
        payload = self._request("GET", "/credentials")
        return Credentials.from_payload(payload)

    # -- signing rules -------------------------------------------------------

    def get_signature_policy(self, country: str) -> SignaturePolicy:
        """Return the rules that apply to a signer from this country.

        A country without its own rules is answered with the fallback policy
        rather than an error, so this is safe to call for any signer.
        """
        payload = self._request("GET", f"/signature-policies/{country}")
        return SignaturePolicy.from_payload(payload)

    def list_sms_countries(self) -> list[SmsCountry]:
        """Return the countries an SMS verification code can be delivered to.

        A signer verified by SMS needs a phone number from one of these; a number
        outside the list is refused when the code is requested — which happens
        after the document has already gone out.
        """
        payload = self._request("GET", "/sms-countries")
        return [SmsCountry.from_payload(item) for item in payload or []]

    # -- documents -----------------------------------------------------------

    def list_documents(
        self,
        *,
        status: str | Sequence[str] | None = None,
        tag_id: str | Sequence[str] | None = None,
        page: int = 0,
        size: int = 20,
        sort: str | None = None,
        cancellation_reason: str | None = None,
    ) -> Page[DocumentSummary]:
        """Return one page of documents belonging to this environment.

        Several tags narrow the result: a document has to carry all of them. A
        tag that does not exist yields an empty page rather than an error.

        ``cancellation_reason`` takes one of ``CancellationReason``. ``sort`` takes a
        field and a direction, e.g. ``creationTimestamp,desc``.
        """
        params: list[tuple[str, Any]] = [("page", page), ("size", size)]
        if sort:
            params.append(("sort", sort))
        if cancellation_reason:
            params.append(("cancellationReason", cancellation_reason))
        if status:
            values = [status] if isinstance(status, str) else list(status)
            params.extend(("status", value) for value in values)
        if tag_id:
            tags = [tag_id] if isinstance(tag_id, str) else list(tag_id)
            params.extend(("tagId", tag) for tag in tags)

        payload = self._request("GET", "/documents", params=params)
        return _to_page(payload, DocumentSummary.from_payload)

    def iter_documents(
        self,
        *,
        status: str | Sequence[str] | None = None,
        tag_id: str | Sequence[str] | None = None,
        size: int = 50,
        sort: str | None = None,
        cancellation_reason: str | None = None,
    ) -> Iterator[DocumentSummary]:
        """Walk every document, fetching further pages as needed."""
        page_number = 0
        while True:
            page = self.list_documents(
                status=status, tag_id=tag_id, page=page_number, size=size, sort=sort,
                cancellation_reason=cancellation_reason)
            yield from page.content
            if not page.has_next:
                return
            page_number += 1

    def get_document(self, document_id: str) -> Document:
        """Return one document with its signers."""
        payload = self._request("GET", f"/documents/{document_id}")
        return Document.from_payload(payload)

    def download_document(self, document_id: str) -> bytes:
        """Fetch the current file of a document.

        Resolves a fresh link through :meth:`get_document` and downloads it. A
        document that is still being signed can be downloaded too; it then
        carries only the signatures collected so far.
        """
        document = self.get_document(document_id)
        if not document.file_url:
            raise errors.NotFoundError(
                f"Document {document_id} has no file to download",
                status_code=404,
            )

        return self._download(document.file_url, document_id)

    def upload_pdf(self, *, pdf: bytes, document_name: str, file_name: str = "document.pdf") -> str:
        """Store a PDF as a document without sending it to anyone.

        Returns the identifier of the created document. Use this when the
        document needs attachments before it goes out: upload it, attach the
        files with :meth:`add_attachment`, then call :meth:`send_for_signing`.
        A document that has already been sent can no longer take attachments.
        """
        files = {
            "file": (file_name, pdf, "application/pdf"),
            "request": (None, json.dumps({"documentName": document_name}), "application/json"),
        }
        payload = self._request("POST", "/documents", files=files)
        return payload.get("documentId", "")

    def delete_document(self, document_id: str) -> None:
        """Delete a document and invalidate its active signing links.

        It disappears from the list and can no longer be fetched. The data is
        kept for a short period and then removed permanently; deleting it again
        within that period succeeds as well.

        A document waiting for a USB seal is refused with ``ValidationError``
        until the seal finishes. One that is unknown in this environment raises
        ``PermissionDeniedError``.
        """
        self._request("DELETE", f"/documents/{document_id}")

    # -- attachments ---------------------------------------------------------

    def list_attachments(self, document_id: str) -> list[Attachment]:
        """Return the attachments of a document, in the order they will merge."""
        payload = self._request("GET", f"/documents/{document_id}/attachments")
        return [Attachment.from_payload(item) for item in payload or []]

    def add_attachment(
        self,
        document_id: str,
        *,
        content: bytes,
        file_name: str,
    ) -> Attachment:
        """Attach a file to a document that has not been sent for signing yet.

        The file is converted to PDF and merged into the document when it is
        sent, behind an index page carrying its checksum, so one signature
        covers the document and everything attached to it. PDF, JPEG and PNG
        are accepted, recognised from the content rather than the file name.
        Attachments merge in the order they were added.
        """
        files = {"file": (file_name, content, _content_type(file_name))}
        payload = self._request("POST", f"/documents/{document_id}/attachments", files=files)
        return Attachment.from_payload(payload)

    def delete_attachment(self, document_id: str, attachment_id: str) -> None:
        """Remove an attachment from a document not yet sent for signing."""
        self._request("DELETE", f"/documents/{document_id}/attachments/{attachment_id}")

    def download_attachment(self, document_id: str, attachment_id: str) -> bytes:
        """Fetch one attachment converted to PDF — the rendition that gets merged."""
        for attachment in self.list_attachments(document_id):
            if attachment.id != attachment_id:
                continue
            if not attachment.file_url:
                raise errors.NotFoundError(
                    f"Attachment {attachment_id} is not converted yet",
                    status_code=404,
                )
            return self._download(attachment.file_url, attachment_id)
        raise errors.NotFoundError(
            f"Document {document_id} has no attachment {attachment_id}",
            status_code=404,
        )

    def send_for_signing(
        self,
        document_id: str,
        *,
        signers: Sequence[Signer] | None = None,
        signature_type: str | None = None,
        signature_mode: str | None = None,
        verification_method: str | None = None,
        initiator_email: str | None = None,
        initiator_locale: str | None = None,
    ) -> SigningRequestResult:
        """Send an existing document to its signers.

        A document in ``GENERATED`` status needs ``signers``; one already in
        ``SIGNERS_ASSIGNED`` must be sent without them, since its signers are
        already stored.
        """
        body: dict[str, Any] = {}
        if signers:
            body["signers"] = [signer.to_payload() for signer in signers]
        if signature_type:
            body["signatureType"] = signature_type
        if signature_mode:
            body["signatureMode"] = signature_mode
        if verification_method:
            body["verificationMethod"] = verification_method
        if initiator_email:
            body["signingInitiatorData"] = {
                "email": initiator_email,
                "locale": initiator_locale,
            }

        payload = self._request("POST", f"/documents/{document_id}/signings", json_body=body)
        return SigningRequestResult.from_payload(payload)

    def upload_and_sign(
        self,
        *,
        pdf: bytes,
        document_name: str,
        signers: Sequence[Signer],
        signature_type: str | None = None,
        signature_mode: str | None = None,
        verification_method: str | None = None,
        initiator_email: str | None = None,
        initiator_locale: str | None = None,
        file_name: str = "document.pdf",
    ) -> SigningRequestResult:
        """Upload a PDF and send it for signature in one call.

        Returns the same result as :meth:`send_for_signing`: the document id,
        the document status, and every signer. The first signer by ``order``
        carries a ``sign_url`` and its expiry; the rest are pending until their
        turn comes.

        That link is what gets you into a sandbox, which sends no e-mail and no
        SMS. For signers after the first, read ``sandbox_sign_url`` from
        :meth:`get_document`.
        """
        request: dict[str, Any] = {
            "documentName": document_name,
            "signers": [signer.to_payload() for signer in signers],
        }
        if signature_type:
            request["signatureType"] = signature_type
        if signature_mode:
            request["signatureMode"] = signature_mode
        if verification_method:
            request["verificationMethod"] = verification_method
        if initiator_email:
            request["signingInitiatorData"] = {
                "email": initiator_email,
                "locale": initiator_locale,
            }

        files = {
            "file": (file_name, pdf, "application/pdf"),
            "request": (None, json.dumps(request), "application/json"),
        }
        payload = self._request("POST", "/documents/signings", files=files)
        return SigningRequestResult.from_payload(payload)

    # -- parties -------------------------------------------------------------

    def list_parties(
        self,
        *,
        name: str | None = None,
        type: str | None = None,
        page: int = 0,
        size: int = 20,
    ) -> Page[Party]:
        """Return one page of the company parties for this environment.

        ``name`` matches a fragment of the name, given name, tax id, e-mail or
        phone. ``type`` narrows the page to ``COMPANY`` or ``PERSON``. There is no sort: the searchable fields are stored
        encrypted, so the server cannot order by them.
        """
        params: list[tuple[str, Any]] = [("page", page), ("size", size)]
        if name:
            params.append(("name", name))
        if type:
            params.append(("type", type))
        payload = self._request("GET", "/parties", params=params)
        return _to_page(payload, Party.from_payload)

    def get_party(self, party_id: str) -> Party:
        """Return one party. Unknown in this environment raises ``NotFoundError``."""
        payload = self._request("GET", f"/parties/{party_id}")
        return Party.from_payload(payload)

    def create_party(self, party: Party) -> Party:
        """Add a party to the company in this environment.

        A party with the same tax id (``COMPANY``) or e-mail (``PERSON``) is
        rejected rather than duplicated, so this call is not safe to repeat
        blindly — look the party up first when retrying.
        """
        payload = self._request("POST", "/parties", json_body=party.to_payload())
        return Party.from_payload(payload)

    def update_party(self, party_id: str, party: Party) -> Party:
        """Replace the party data.

        Every field is taken from ``party``, so send the whole party, not only
        what changed.
        """
        payload = self._request("PUT", f"/parties/{party_id}", json_body=party.to_payload())
        return Party.from_payload(payload)

    def delete_party(self, party_id: str) -> None:
        """Remove the party. Documents already signed keep their copy of the data."""
        self._request("DELETE", f"/parties/{party_id}")

    # -- tags ----------------------------------------------------------------

    def list_tags(
        self,
        *,
        name: str | None = None,
        page: int = 0,
        size: int = 20,
        sort: str | None = None,
    ) -> Page[Tag]:
        """Return one page of the company tag pool for this environment.

        ``name`` matches a fragment of the tag name, case-insensitive. ``sort``
        takes a field and a direction, e.g. ``name,asc``.
        """
        params: list[tuple[str, Any]] = [("page", page), ("size", size)]
        if name:
            params.append(("name", name))
        if sort:
            params.append(("sort", sort))
        payload = self._request("GET", "/tags", params=params)
        return _to_page(payload, Tag.from_payload)

    def create_tag(self, name: str) -> Tag:
        """Add a tag, or return the existing one with the same name.

        Names are matched without regard to case, so repeating this call is safe.
        """
        payload = self._request("POST", "/tags", json_body={"name": name})
        return Tag.from_payload(payload)

    def delete_tag(self, tag_id: str) -> None:
        """Remove a tag from the pool and from every document carrying it."""
        self._request("DELETE", f"/tags/{tag_id}")

    def register_webhook(
        self,
        *,
        key_name: str,
        url: str | None = None,
        events: Sequence[str] | None = None,
    ) -> WebhookRegistered:
        """Register where this environment's webhooks go, and receive the key that signs them.

        ``signing_key`` is returned only here - store it now, it cannot be read back. Works
        once per environment: an integration that already has a destination or a key is
        refused with a 409 and is changed in the Autosignly panel from then on.
        """
        body: dict[str, Any] = {"keyName": key_name}
        if url is not None:
            body["url"] = url
        if events is not None:
            body["events"] = list(events)
        return WebhookRegistered.from_payload(
            self._request("POST", "/webhooks", json_body=body) or {}
        )

    def get_webhook_configuration(self) -> WebhookConfiguration:
        """Read the destination, the events and every key by name and date.

        No key value is returned.
        """
        return WebhookConfiguration.from_payload(self._request("GET", "/webhooks") or {})

    def set_document_tags(
        self,
        document_id: str,
        *,
        tag_ids: Sequence[str] | None = None,
        names: Sequence[str] | None = None,
    ) -> list[Tag]:
        """Replace the whole tag set of a document.

        Tags left out are removed. Names that are not in the pool yet are added
        to it. Passing neither argument clears every tag.
        """
        body: dict[str, Any] = {}
        if tag_ids is not None:
            body["tagIds"] = list(tag_ids)
        if names is not None:
            body["names"] = list(names)
        payload = self._request("PUT", f"/documents/{document_id}/tags", json_body=body)
        return [Tag.from_payload(item) for item in payload or []]

    # -- transport -----------------------------------------------------------

    def _download(self, url: str, subject: str) -> bytes:
        try:
            response = self._http.get(url)
        except httpx.TransportError as exc:
            raise errors.ConnectionError(f"Could not download {subject}: {exc}") from exc

        if response.status_code >= 400:
            raise _to_error(response)
        return response.content

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: Sequence[tuple[str, Any]] | None = None,
        json_body: Mapping[str, Any] | None = None,
        files: Mapping[str, Any] | None = None,
    ) -> Any:
        url = f"{self._base_url}{API_PREFIX}{path}"
        headers = dict(self._headers)
        if method not in _IDEMPOTENT_METHODS:
            headers["Idempotency-Key"] = str(uuid.uuid4())

        last_error: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                response = self._http.request(
                    method,
                    url,
                    params=params,
                    json=json_body,
                    files=files,
                    headers=headers,
                )
            except httpx.TransportError as exc:
                last_error = exc
                if attempt >= self._max_retries:
                    raise errors.ConnectionError(f"Could not reach {url}: {exc}") from exc
                time.sleep(_backoff(attempt))
                continue

            if response.status_code in _RETRY_STATUSES and attempt < self._max_retries:
                delay = _retry_delay(response, attempt)
                if delay is not None:
                    time.sleep(delay)
                    continue

            if response.status_code >= 400:
                raise _to_error(response)

            return _decode(response)

        raise errors.ConnectionError(f"Could not reach {url}: {last_error}")


def _content_type(file_name: str) -> str:
    """The server detects the real format from the bytes; this is only a hint."""
    guessed, _ = mimetypes.guess_type(file_name)
    return guessed or "application/octet-stream"


def _backoff(attempt: int) -> float:
    """Exponential backoff with jitter.

    The jitter matters: without it every client retrying a shared outage wakes
    up at the same moment and pushes the service back over.
    """
    ceiling = min(_MAX_RETRY_DELAY, 0.5 * (2**attempt))
    return random.uniform(ceiling / 2, ceiling)


def _retry_delay(response: httpx.Response, attempt: int) -> float | None:
    """How long to wait before retrying, or ``None`` to give up now.

    A rate-limited response carries the delay the API wants; anything longer
    than the cap is reported to the caller instead of blocking the thread.
    """
    if response.status_code != 429:
        return _backoff(attempt)

    retry_after = _retry_after_seconds(response)
    if retry_after is None:
        return _backoff(attempt)
    if retry_after > _MAX_RETRY_DELAY:
        return None
    return retry_after


def _retry_after_seconds(response: httpx.Response) -> float | None:
    raw = response.headers.get("Retry-After")
    if not raw:
        return None
    try:
        return max(0.0, float(raw.strip()))
    except ValueError:
        return None


def _decode(response: httpx.Response) -> Any:
    if response.status_code == 204 or not response.content:
        return None
    try:
        return response.json()
    except ValueError as exc:
        raise errors.AutosignlyError(
            f"Expected JSON from {response.request.url}, got {response.headers.get('content-type')}",
            status_code=response.status_code,
        ) from exc


def _to_error(response: httpx.Response) -> errors.AutosignlyError:
    error_type = error_id = info = None
    try:
        body = response.json()
        if isinstance(body, dict):
            error_type = body.get("errorType")
            error_id = body.get("errorId")
            info = body.get("info")
    except ValueError:
        info = response.text[:200] or None

    status = response.status_code
    message = info or f"Request failed with status {status}"
    kwargs = {"status_code": status, "error_type": error_type, "error_id": error_id}

    if status == 401:
        return errors.AuthenticationError(message, **kwargs)
    if status == 403:
        return errors.PermissionDeniedError(message, **kwargs)
    if status == 404:
        return errors.NotFoundError(message, **kwargs)
    if status == 429:
        return errors.RateLimitError(message, retry_after=_retry_after_seconds(response), **kwargs)
    if status >= 500:
        return errors.ServerError(message, **kwargs)
    return errors.ValidationError(message, **kwargs)


def _to_page(payload: Any, factory: Any) -> Page[Any]:
    content = [factory(item) for item in (payload or {}).get("content") or []]
    info = (payload or {}).get("page") or {}
    return Page(
        content=content,
        number=info.get("number", 0),
        size=info.get("size", len(content)),
        total_elements=info.get("totalElements", len(content)),
        total_pages=info.get("totalPages", 1 if content else 0),
    )
