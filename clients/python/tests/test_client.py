import json

import httpx
import pytest

from autosignly import (
    ApiClient,
    NotFoundError,
    RateLimitError,
    AuthenticationError,
    AutosignlyClient,
    Party,
    PartyAddress,
    PartyType,
    PermissionDeniedError,
    Signer,
    ValidationError,
)

KEY = "api_key_test"
SECRET = "api_sct_test"


def build_client(handler, **kwargs):
    transport = httpx.MockTransport(handler)
    return AutosignlyClient(
        KEY,
        SECRET,
        base_url="https://api.test/api",
        http_client=httpx.Client(transport=transport),
        **kwargs,
    )


def test_describe_credentials_reports_the_environment():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        return httpx.Response(
            200,
            json={
                "valid": True,
                "companyId": "co-1",
                "companyName": "Test Company",
                "environmentId": "env-1",
                "environmentType": "SANDBOX",
            },
        )

    with build_client(handler) as client:
        credentials = client.describe_credentials()

    assert seen["url"] == "https://api.test/api/publics/v1/credentials"
    assert credentials.valid is True
    assert credentials.company_id == "co-1"
    assert credentials.environment_type == "SANDBOX"
    assert credentials.company_name == "Test Company"


def test_sends_credentials_as_headers():
    seen = {}

    def handler(request):
        seen["key"] = request.headers.get("X-API-KEY")
        seen["secret"] = request.headers.get("X-API-SECRET")
        seen["url"] = str(request.url)
        return httpx.Response(200, json={"valid": True})

    with build_client(handler) as client:
        assert client.validate_credentials() is True

    assert seen["key"] == KEY
    assert seen["secret"] == SECRET
    assert seen["url"] == "https://api.test/api/publics/v1/api-key"


def test_invalid_credentials_do_not_raise():
    def handler(request):
        return httpx.Response(200, json={"valid": False})

    with build_client(handler) as client:
        assert client.validate_credentials() is False


def test_list_documents_parses_page_and_sends_filters():
    seen = {}

    def handler(request):
        seen["params"] = request.url.params.multi_items()
        return httpx.Response(
            200,
            json={
                "content": [
                    {"id": "doc-1", "name": "Contract", "status": "SIGNED", "tags": [{"id": "t1", "name": "hr"}]}
                ],
                "page": {"number": 0, "size": 20, "totalElements": 1, "totalPages": 1},
            },
        )

    with build_client(handler) as client:
        page = client.list_documents(status=["SIGNED", "GENERATED"], size=20)

    assert len(page) == 1
    assert page.content[0].id == "doc-1"
    assert page.content[0].tags[0].name == "hr"
    assert page.has_next is False
    assert ("status", "SIGNED") in seen["params"]
    assert ("status", "GENERATED") in seen["params"]


def test_list_documents_repeats_the_tag_filter():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        return httpx.Response(200, json={"content": [], "page": {"number": 0, "size": 20, "totalElements": 0, "totalPages": 0}})

    with build_client(handler) as client:
        client.list_documents(tag_id=["tag-1", "tag-2"], status="SIGNED")

    assert "tagId=tag-1" in seen["url"]
    assert "tagId=tag-2" in seen["url"]
    assert "status=SIGNED" in seen["url"]


def test_list_documents_accepts_a_single_tag():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        return httpx.Response(200, json={"content": [], "page": {"number": 0, "size": 20, "totalElements": 0, "totalPages": 0}})

    with build_client(handler) as client:
        client.list_documents(tag_id="tag-1")

    assert seen["url"].count("tagId=") == 1


def test_iter_documents_follows_pages():
    pages = {
        "0": {
            "content": [{"id": "doc-1"}],
            "page": {"number": 0, "size": 1, "totalElements": 2, "totalPages": 2},
        },
        "1": {
            "content": [{"id": "doc-2"}],
            "page": {"number": 1, "size": 1, "totalElements": 2, "totalPages": 2},
        },
    }

    def handler(request):
        return httpx.Response(200, json=pages[request.url.params.get("page")])

    with build_client(handler) as client:
        found = [doc.id for doc in client.iter_documents(size=1)]

    assert found == ["doc-1", "doc-2"]


def test_get_document_parses_signers():
    def handler(request):
        return httpx.Response(
            200,
            json={
                "id": "doc-1",
                "name": "Contract",
                "companyId": "company-1",
                "status": "WAITING_FOR_SIGNATURE",
                "signerResponses": [{"email": "signer1@example.com", "firstName": "Test", "signingOrder": 1}],
            },
        )

    with build_client(handler) as client:
        document = client.get_document("doc-1")

    assert document.status == "WAITING_FOR_SIGNATURE"
    assert document.signers[0].email == "signer1@example.com"
    assert document.signers[0].signing_order == 1


def test_get_document_reports_which_signers_have_signed():
    # The only per-signer progress the API carries: the document status says
    # whether everyone is done, not who.
    def handler(request):
        return httpx.Response(
            200,
            json={
                "id": "doc-1",
                "companyId": "company-1",
                "status": "SIGNING_IN_PROGRESS",
                "signerResponses": [
                    {"email": "signer1@example.com", "signingOrder": 1, "signedAt": "2026-05-06T09:31:14Z"},
                    {"email": "signer2@example.com", "signingOrder": 2},
                ],
            },
        )

    with build_client(handler) as client:
        document = client.get_document("doc-1")

    assert document.signers[0].signed_at == "2026-05-06T09:31:14Z"
    assert document.signers[1].signed_at is None


def test_upload_and_sign_posts_multipart_with_json_part():
    seen = {}

    def handler(request):
        seen["content_type"] = request.headers.get("content-type", "")
        seen["body"] = request.content
        seen["idempotency"] = request.headers.get("Idempotency-Key")
        return httpx.Response(200, json={"documentId": "doc-9"})

    signer = Signer(first_name="Test", last_name="Signer", email="signer1@example.com", country="PL")

    with build_client(handler) as client:
        result = client.upload_and_sign(
            pdf=b"%PDF-1.4 fake",
            document_name="Contract",
            signers=[signer],
            signature_type="SES",
        )

    assert result.document_id == "doc-9"
    assert seen["content_type"].startswith("multipart/form-data")
    assert b"application/pdf" in seen["body"]
    assert b"application/json" in seen["body"]
    assert b"Contract" in seen["body"]
    assert seen["idempotency"]


def test_get_signature_policy_asks_for_the_country_of_the_signer():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        return httpx.Response(200, json={
            "country": "DE",
            "defaultPolicy": False,
            "signatureTypes": [{"type": "AES", "verificationMethods": ["SMS"]}, {"type": "SES"}],
        })

    with build_client(handler) as client:
        policy = client.get_signature_policy("DE")

    assert seen["url"].endswith("/signature-policies/DE")
    assert policy.country == "DE"
    assert policy.signature_types[0].verification_methods == ["SMS"]
    # An entry with no verificationMethods must not blow up - SES and QES never carry any.
    assert policy.signature_types[1].verification_methods == []


def test_list_sms_countries_parses_dialing_prefixes():
    def handler(request):
        assert str(request.url).endswith("/sms-countries")
        return httpx.Response(200, json=[{"countryCode": "PL", "name": "Poland", "dialingPrefix": "+48"}])

    with build_client(handler) as client:
        countries = client.list_sms_countries()

    assert countries[0].country_code == "PL"
    assert countries[0].dialing_prefix == "+48"


def test_upload_pdf_stores_the_document_without_sending_it():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = request.content
        return httpx.Response(200, json={"documentId": "doc-7"})

    with build_client(handler) as client:
        document_id = client.upload_pdf(pdf=b"%PDF-1.4 fake", document_name="Umowa", file_name="umowa.pdf")

    assert document_id == "doc-7"
    assert seen["url"].endswith("/documents")
    assert b'name="request"' in seen["body"]
    assert b"Umowa" in seen["body"]
    assert b"signers" not in seen["body"]


def test_list_attachments_parses_the_merge_order():
    payload = [
        {
            "id": "att-1",
            "orderIndex": 0,
            "fileName": "photo.jpg",
            "format": "JPEG",
            "sizeBytes": 482913,
            "sha256": "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08",
            "pageCount": 1,
            "status": "READY",
            "fileUrl": "https://files.example/att-1.pdf",
        },
        {"id": "att-2", "orderIndex": 1, "fileName": "annex.pdf", "format": "PDF", "status": "READY"},
    ]
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        return httpx.Response(200, json=payload)

    with build_client(handler) as client:
        attachments = client.list_attachments("doc-1")

    assert seen["url"].endswith("/documents/doc-1/attachments")
    assert [a.id for a in attachments] == ["att-1", "att-2"]
    assert [a.order_index for a in attachments] == [0, 1]
    assert attachments[0].file_name == "photo.jpg"
    assert attachments[0].page_count == 1
    assert attachments[0].sha256.startswith("9f86d081")
    assert attachments[1].page_count is None


def test_add_attachment_posts_the_file_as_multipart():
    seen = {}

    def handler(request):
        seen["method"] = request.method
        seen["url"] = str(request.url)
        seen["content_type"] = request.headers.get("content-type", "")
        seen["body"] = request.content
        return httpx.Response(200, json={"id": "att-1", "orderIndex": 0, "fileName": "photo.jpg"})

    with build_client(handler) as client:
        attachment = client.add_attachment("doc-1", content=b"\xff\xd8\xff fake jpeg", file_name="photo.jpg")

    assert attachment.id == "att-1"
    assert seen["method"] == "POST"
    assert seen["url"].endswith("/documents/doc-1/attachments")
    assert seen["content_type"].startswith("multipart/form-data")
    assert b'name="file"' in seen["body"]
    assert b"image/jpeg" in seen["body"]
    assert b"fake jpeg" in seen["body"]


def test_delete_attachment_targets_the_attachment():
    seen = {}

    def handler(request):
        seen["method"] = request.method
        seen["url"] = str(request.url)
        return httpx.Response(204)

    with build_client(handler) as client:
        client.delete_attachment("doc-1", "att-1")

    assert seen["method"] == "DELETE"
    assert seen["url"].endswith("/documents/doc-1/attachments/att-1")


def test_download_attachment_follows_the_converted_file_url():
    def handler(request):
        if request.url.path.endswith("/attachments"):
            return httpx.Response(
                200,
                json=[{"id": "att-1", "fileUrl": "https://files.example/att-1.pdf"}],
            )
        return httpx.Response(200, content=b"%PDF converted")

    with build_client(handler) as client:
        assert client.download_attachment("doc-1", "att-1") == b"%PDF converted"


def test_download_attachment_before_conversion_raises():
    def handler(request):
        return httpx.Response(200, json=[{"id": "att-1", "status": "FAILED"}])

    with build_client(handler) as client:
        with pytest.raises(NotFoundError):
            client.download_attachment("doc-1", "att-1")


def test_signer_payload_omits_empty_fields():
    payload = Signer(
        first_name="Test", last_name="Signer", email="signer1@example.com", country="PL"
    ).to_payload()

    assert payload == {
        "firstName": "Test",
        "lastName": "Signer",
        "email": "signer1@example.com",
        "country": "PL",
    }


def test_set_document_tags_replaces_whole_set():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=[{"id": "t1", "name": "hr", "color": "#eee"}])

    with build_client(handler) as client:
        tags = client.set_document_tags("doc-1", tag_ids=["t1"], names=["new"])

    assert seen["body"] == {"tagIds": ["t1"], "names": ["new"]}
    assert tags[0].name == "hr"


@pytest.mark.parametrize(
    "status,expected",
    [(401, AuthenticationError), (403, PermissionDeniedError), (400, ValidationError)],
)
def test_maps_status_codes_to_errors(status, expected):
    def handler(request):
        return httpx.Response(
            status,
            json={"errorType": "INVALID_REQUEST", "errorId": "abc", "info": "boom"},
        )

    with build_client(handler) as client:
        with pytest.raises(expected) as raised:
            client.get_document("doc-1")

    assert raised.value.status_code == status
    assert raised.value.error_type == "INVALID_REQUEST"
    assert raised.value.error_id == "abc"


def test_a_retried_write_repeats_the_same_idempotency_key():
    keys = []

    def handler(request):
        keys.append(request.headers.get("Idempotency-Key"))
        if len(keys) == 1:
            return httpx.Response(503, json={})
        return httpx.Response(200, json={"id": "t-1", "name": "Umowy"})

    with build_client(handler, max_retries=1) as client:
        client.create_tag("Umowy")

    # A retry that invents a new key is invisible to the server's deduplication,
    # so the write would happen twice - the header would be there and mean nothing.
    assert len(keys) == 2
    assert keys[0] == keys[1]
    assert keys[0]


def test_retries_server_errors_then_succeeds():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(503, json={})
        return httpx.Response(200, json={"valid": True})

    with build_client(handler, max_retries=1) as client:
        assert client.validate_credentials() is True

    assert calls["n"] == 2


def test_does_not_retry_client_errors():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(400, json={"errorType": "INVALID_REQUEST"})

    with build_client(handler, max_retries=2) as client:
        with pytest.raises(ValidationError):
            client.get_document("doc-1")

    assert calls["n"] == 1


def test_document_exposes_file_url():
    def handler(request):
        return httpx.Response(
            200,
            json={"id": "doc-1", "fileUrl": "https://files.test/doc-1.pdf"},
        )

    with build_client(handler) as client:
        document = client.get_document("doc-1")

    assert document.file_url == "https://files.test/doc-1.pdf"


def test_download_document_follows_the_file_url():
    def handler(request):
        if request.url.path.endswith("/documents/doc-1"):
            return httpx.Response(200, json={"id": "doc-1", "fileUrl": "https://files.test/doc-1.pdf"})
        return httpx.Response(200, content=b"%PDF-1.4 signed")

    with build_client(handler) as client:
        content = client.download_document("doc-1")

    assert content.startswith(b"%PDF")


def test_download_document_without_a_file_raises():
    def handler(request):
        return httpx.Response(200, json={"id": "doc-1"})

    with build_client(handler) as client:
        with pytest.raises(NotFoundError):
            client.download_document("doc-1")


def test_retries_rate_limits_using_retry_after():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "0"}, json={})
        return httpx.Response(200, json={"valid": True})

    with build_client(handler, max_retries=1) as client:
        assert client.validate_credentials() is True

    assert calls["n"] == 2


def test_gives_up_when_retry_after_is_longer_than_the_cap():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(429, headers={"Retry-After": "3600"}, json={})

    with build_client(handler, max_retries=2) as client:
        with pytest.raises(RateLimitError) as raised:
            client.validate_credentials()

    assert calls["n"] == 1
    assert raised.value.retry_after == 3600


def test_rate_limit_error_without_header_has_no_retry_after():
    def handler(request):
        return httpx.Response(429, json={})

    with build_client(handler, max_retries=0) as client:
        with pytest.raises(RateLimitError) as raised:
            client.validate_credentials()

    assert raised.value.retry_after is None


def test_sends_a_versioned_user_agent():
    seen = {}

    def handler(request):
        seen["ua"] = request.headers.get("User-Agent")
        return httpx.Response(200, json={"valid": True})

    with build_client(handler) as client:
        client.validate_credentials()

    assert seen["ua"].startswith("autosignly-python/")


def _party_payload(**overrides):
    payload = {
        "id": "party-1",
        "type": "COMPANY",
        "name": "Test Company",
        "taxId": "1234567890",
        "email": "contact@example.com",
        "phone": "+48000000000",
        "createdAt": "2026-08-27T08:14:31Z",
        "address": {
            "street": "Test Street",
            "number": "1/2",
            "postalCode": "00-000",
            "city": "Test City",
            "countryCode": "PL",
        },
    }
    payload.update(overrides)
    return payload


def test_list_parties_pages_and_filters():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        return httpx.Response(
            200,
            json={
                "content": [_party_payload()],
                "page": {"number": 1, "size": 50, "totalElements": 101, "totalPages": 3},
            },
        )

    with build_client(handler) as client:
        page = client.list_parties(name="test", type=PartyType.COMPANY, page=1, size=50)

    assert "page=1" in seen["url"]
    assert "size=50" in seen["url"]
    assert "name=test" in seen["url"]
    assert "type=COMPANY" in seen["url"]
    assert seen["url"].startswith("https://api.test/api/publics/v1/parties?")
    assert len(page) == 1
    assert page.has_next is True
    party = page.content[0]
    assert party.id == "party-1"
    assert party.type == PartyType.COMPANY
    assert party.tax_id == "1234567890"
    assert party.address.country_code == "PL"
    assert party.address.postal_code == "00-000"


def test_list_parties_without_filters_sends_only_paging():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        return httpx.Response(200, json={"content": [], "page": {"number": 0, "size": 20}})

    with build_client(handler) as client:
        client.list_parties()

    assert "name=" not in seen["url"]
    assert "type=" not in seen["url"]


def test_get_party_reads_a_person():
    def handler(request):
        assert request.url.path == "/api/publics/v1/parties/party-2"
        return httpx.Response(
            200,
            json=_party_payload(
                id="party-2", type="PERSON", name="Person", firstname="Test",
                taxId=None, address=None,
            ),
        )

    with build_client(handler) as client:
        party = client.get_party("party-2")

    assert party.type == PartyType.PERSON
    assert party.firstname == "Test"
    assert party.tax_id is None
    assert party.address is None


def test_get_party_unknown_raises_not_found():
    def handler(request):
        return httpx.Response(404, json={"errorType": "NOT_FOUND"})

    with build_client(handler) as client:
        with pytest.raises(NotFoundError):
            client.get_party("nope")


def test_create_party_sends_the_api_field_names():
    seen = {}

    def handler(request):
        seen["method"] = request.method
        seen["path"] = request.url.path
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=_party_payload())

    party = Party(
        type=PartyType.COMPANY,
        name="Test Company",
        tax_id="1234567890",
        email="contact@example.com",
        address=PartyAddress(
            street="Test Street", number="1/2", postal_code="00-000",
            city="Test City", country_code="PL",
        ),
    )

    with build_client(handler) as client:
        created = client.create_party(party)

    assert seen["method"] == "POST"
    assert seen["path"] == "/api/publics/v1/parties"
    assert seen["body"] == {
        "type": "COMPANY",
        "name": "Test Company",
        "taxId": "1234567890",
        "email": "contact@example.com",
        "address": {
            "street": "Test Street",
            "number": "1/2",
            "postalCode": "00-000",
            "city": "Test City",
            "countryCode": "PL",
        },
    }
    assert created.id == "party-1"


def test_create_party_omits_what_was_not_set():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=_party_payload())

    with build_client(handler) as client:
        client.create_party(Party(type=PartyType.PERSON, name="Person", firstname="Test",
                                  email="signer2@example.com"))

    assert seen["body"] == {
        "type": "PERSON",
        "name": "Person",
        "firstname": "Test",
        "email": "signer2@example.com",
    }


def test_update_party_replaces_the_whole_party():
    seen = {}

    def handler(request):
        seen["method"] = request.method
        seen["path"] = request.url.path
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=_party_payload(name="Test Company Renamed"))

    with build_client(handler) as client:
        updated = client.update_party(
            "party-1", Party(type=PartyType.COMPANY, name="Test Company Renamed", tax_id="1234567890"))

    assert seen["method"] == "PUT"
    assert seen["path"] == "/api/publics/v1/parties/party-1"
    assert seen["body"]["name"] == "Test Company Renamed"
    assert "id" not in seen["body"]
    assert updated.name == "Test Company Renamed"


def test_delete_party_returns_nothing():
    seen = {}

    def handler(request):
        seen["method"] = request.method
        seen["path"] = request.url.path
        return httpx.Response(204)

    with build_client(handler) as client:
        assert client.delete_party("party-1") is None

    assert seen["method"] == "DELETE"
    assert seen["path"] == "/api/publics/v1/parties/party-1"


def test_get_document_exposes_sandbox_sign_url_per_signer():
    """A sandbox e-mails nothing, so each signer carries their own link."""

    def handler(request):
        return httpx.Response(
            200,
            json={
                "id": "doc-10",
                "signerResponses": [
                    {"email": "a@example.com", "signingOrder": 1},
                    {
                        "email": "b@example.com",
                        "signingOrder": 2,
                        "sandboxSignUrl": "https://sign.example/b",
                    },
                ],
            },
        )

    with build_client(handler) as client:
        document = client.get_document("doc-10")

    assert document.signers[0].sandbox_sign_url is None
    assert document.signers[1].sandbox_sign_url == "https://sign.example/b"


API_CLIENT = {
    "id": "client-1",
    "name": "Test Company",
    "nip": "1234567890",
    "displayTaxId": "PL 123-456-78-90",
    "country": "PL",
}


def recording_client(respond):
    calls = []

    def handler(request):
        calls.append(request)
        return respond(request)

    return build_client(handler), calls


def test_create_client_sends_the_tax_id_name_and_country():
    client, calls = recording_client(lambda _: httpx.Response(201, json=API_CLIENT))

    created = client.create_client(nip="PL 123-456-78-90", name="Test Company", country="PL")

    assert calls[0].method == "POST"
    assert calls[0].url.path == "/api/publics/v1/clients"
    assert json.loads(calls[0].content) == {
        "nip": "PL 123-456-78-90", "name": "Test Company", "country": "PL",
    }
    assert created == ApiClient(
        id="client-1", name="Test Company", nip="1234567890",
        display_tax_id="PL 123-456-78-90", country="PL",
    )


def test_create_client_leaves_the_country_out_when_it_is_not_given():
    client, calls = recording_client(lambda _: httpx.Response(201, json=API_CLIENT))

    client.create_client(nip="1234567890", name="Test Company")

    assert "country" not in json.loads(calls[0].content)


def test_list_clients_sends_the_page_and_the_sort():
    client, calls = recording_client(lambda _: httpx.Response(200, json={
        "content": [API_CLIENT],
        "page": {"number": 1, "size": 5, "totalElements": 6, "totalPages": 2},
    }))

    page = client.list_clients(page=1, size=5, sort="name,desc")

    assert dict(calls[0].url.params) == {"page": "1", "size": "5", "sort": "name,desc"}
    assert [found.id for found in page] == ["client-1"]
    assert page.total_elements == 6


def test_iter_clients_walks_every_page():
    def respond(request):
        number = int(request.url.params["page"])
        return httpx.Response(200, json={
            "content": [{"id": f"c-{number + 1}"}],
            "page": {"number": number, "size": 1, "totalElements": 2, "totalPages": 2},
        })

    client, calls = recording_client(respond)

    assert [found.id for found in client.iter_clients(size=1)] == ["c-1", "c-2"]
    assert len(calls) == 2


def test_delete_client_and_delete_document_issue_a_delete():
    client, calls = recording_client(lambda _: httpx.Response(204))

    assert client.delete_client("client-1") is None
    assert client.delete_document("doc-1") is None

    assert [(call.method, call.url.path) for call in calls] == [
        ("DELETE", "/api/publics/v1/clients/client-1"),
        ("DELETE", "/api/publics/v1/documents/doc-1"),
    ]


def test_for_client_sends_the_vendor_header_and_leaves_the_original_alone():
    client, calls = recording_client(lambda _: httpx.Response(
        200, json={"valid": True, "companyId": "vendor-1", "clientId": "client-1"}))

    scoped = client.for_client("client-1").describe_credentials()
    client.describe_credentials()

    assert scoped.client_id == "client-1"
    assert calls[0].headers["Vendor-Client"] == "client-1"
    assert calls[0].headers["X-API-KEY"] == KEY
    assert "Vendor-Client" not in calls[1].headers


def test_closing_a_scoped_client_keeps_the_original_usable(monkeypatch):
    http = httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, json={"valid": True})))
    monkeypatch.setattr("autosignly.client.httpx.Client", lambda **_: http)
    client = AutosignlyClient(KEY, SECRET, base_url="https://api.test/api")

    with client.for_client("client-1") as scoped:
        scoped.describe_credentials()

    assert client.validate_credentials() is True
    client.close()
    assert http.is_closed


def test_for_client_refuses_an_empty_id():
    client, _ = recording_client(lambda _: httpx.Response(200, json={}))

    with pytest.raises(ValueError):
        client.for_client("")


def test_an_unknown_vendor_client_is_a_not_found_with_its_error_type():
    client, _ = recording_client(lambda _: httpx.Response(
        404, json={"errorType": "VENDOR_CLIENT_NOT_FOUND", "info": "Vendor client not found"}))

    with pytest.raises(NotFoundError) as raised:
        client.for_client("client-1").get_document("doc-1")

    assert raised.value.error_type == "VENDOR_CLIENT_NOT_FOUND"


def test_list_documents_sends_the_cancellation_reason():
    client, calls = recording_client(lambda _: httpx.Response(
        200, json={"content": [{"id": "d-1", "cancellationReason": "EXPIRED"}]}))

    page = client.list_documents(cancellation_reason="EXPIRED")

    assert calls[0].url.params["cancellationReason"] == "EXPIRED"
    assert page.content[0].cancellation_reason == "EXPIRED"


def test_list_tags_sends_the_sort():
    client, calls = recording_client(lambda _: httpx.Response(200, json={"content": []}))

    client.list_tags(name="umow", sort="name,desc")

    assert calls[0].url.params["name"] == "umow"
    assert calls[0].url.params["sort"] == "name,desc"


def test_get_document_reports_the_rejection_and_the_link_expiry():
    client, _ = recording_client(lambda _: httpx.Response(200, json={
        "id": "d-1",
        "cancellationReason": "REJECTED_BY_SIGNER",
        "fileUrlExpiresAt": "2026-12-25T10:00:00Z",
        "signerResponses": [{
            "email": "a@b.test",
            "rejectedAt": "2026-12-25T09:00:00Z",
            "rejectionReason": "Wrong amount",
        }],
    }))

    document = client.get_document("d-1")

    assert document.cancellation_reason == "REJECTED_BY_SIGNER"
    assert document.file_url_expires_at == "2026-12-25T10:00:00Z"
    assert document.signers[0].rejected_at == "2026-12-25T09:00:00Z"
    assert document.signers[0].rejection_reason == "Wrong amount"
