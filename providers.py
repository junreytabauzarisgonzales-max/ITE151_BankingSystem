import base64
import hashlib
import hmac
import json
import os
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen
from uuid import UUID

from fastapi import HTTPException


DIDIT_WORKFLOW_ID = "bdd0a6f5-b160-4e72-877a-16c3bf362456"
DIDIT_WORKFLOW_CONFIG = Path(__file__).with_name("didit-workflow.local.json")
DIDIT_STATUSES = frozenset({
    "Not Started", "In Progress", "Awaiting User", "In Review", "Approved",
    "Declined", "Resubmitted", "Abandoned", "Expired", "Kyc Expired",
})
DIDIT_HTTP_HINTS = {
    400: "Check that the Basic KYC workflow is published in the same Didit Sandbox as the API key.",
    401: "Check that your sandbox API key is current.",
    403: "Check that your sandbox API key is current and has permission to create and read verification sessions.",
    404: "Check that the workflow or verification session belongs to the same Didit Sandbox as the API key.",
    429: "Too many requests. Wait a moment and try again.",
}


def local_testing():
    return os.getenv("BANK_LOCAL_TEST") == "1"


def test_key(variable, provider):
    key = os.getenv(variable, "")
    if not key.startswith("sk_test_"):
        raise HTTPException(503, f"Configure the {provider} test secret in the backend environment.")
    return key


def request_json(provider, url, headers, data=None):
    request = Request(
        url, headers={**headers, "Content-Type": "application/json"},
        data=json.dumps(data).encode() if data is not None else None,
    )
    try:
        with urlopen(request, timeout=12) as response:
            payload = json.load(response)
    except HTTPError as error:
        hint = DIDIT_HTTP_HINTS.get(error.code) if provider == "Didit" else None
        detail = f"{provider} returned HTTP {error.code}."
        if hint:
            detail = f"{detail} {hint}"
        error.close()
        raise HTTPException(502, detail) from None
    except (URLError, TimeoutError):
        raise HTTPException(502, f"The backend could not connect to {provider}. Check its network connection and try again.") from None
    except ValueError:
        raise HTTPException(502, f"{provider} returned a response that was not valid JSON.") from None
    if not isinstance(payload, dict):
        raise HTTPException(502, f"Unexpected response from {provider}.")
    return payload


def hosted_url(value, provider, domain):
    parts = urlsplit(value or "")
    host = parts.hostname or ""
    if parts.scheme != "https" or (host != domain and not host.endswith("." + domain)):
        raise HTTPException(502, f"{provider} did not return a valid hosted URL.")
    return value


def didit_request(path, data=None):
    variable = "DIDIT_API_KEY" if os.getenv("DIDIT_API_KEY") else "DIDIT_SANDBOX_KEY"
    return request_json(
        "Didit", "https://verification.didit.me/v3/session/" + path,
        {"x-api-key": test_key(variable, "Didit")}, data,
    )


def didit_workflow_id():
    try:
        config = json.loads(DIDIT_WORKFLOW_CONFIG.read_text(encoding="utf-8-sig"))
        return str(UUID(config["workflow_id"]))
    except FileNotFoundError:
        return DIDIT_WORKFLOW_ID
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        raise HTTPException(503, "Set a valid Workflow ID in didit-workflow.local.json.") from None


def create_verification(reference):
    result = didit_request("", {"workflow_id": didit_workflow_id(), "vendor_data": reference})
    return result.get("session_id"), hosted_url(result.get("url"), "Didit", "didit.me")


def verification_decision(session_id):
    return didit_request(quote(session_id, safe="") + "/decision/")


def didit_webhook_secret():
    return os.getenv("DIDIT_WEBHOOK_SECRET", "")


def normalize_webhook_numbers(value):
    if isinstance(value, dict):
        return {key: normalize_webhook_numbers(item) for key, item in value.items()}
    if isinstance(value, list):
        return [normalize_webhook_numbers(item) for item in value]
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def authenticate_didit_event(raw, signature):
    secret = didit_webhook_secret()
    if not secret:
        raise HTTPException(503, "Didit webhook signing secret is missing.")
    try:
        event = json.loads(raw)
        canonical = json.dumps(
            normalize_webhook_numbers(event), sort_keys=True, ensure_ascii=False,
            separators=(",", ":"), allow_nan=False,
        ).encode("utf-8")
    except (ValueError, UnicodeError, RecursionError):
        raise HTTPException(400, "Invalid webhook JSON.") from None
    expected = hmac.new(secret.encode(), canonical, hashlib.sha256).hexdigest().encode("ascii")
    if not hmac.compare_digest(expected, signature.encode("utf-8")):
        raise HTTPException(401, "Invalid webhook signature.")
    timestamp = event.get("timestamp") if isinstance(event, dict) else None
    if type(timestamp) is not int or abs(int(time.time()) - timestamp) > 300:
        raise HTTPException(401, "Invalid signed webhook timestamp.")
    return event


def paymongo_request(path, data=None):
    key = test_key("PAYMONGO_TEST_SECRET", "PayMongo")
    auth = base64.b64encode(f"{key}:".encode()).decode()
    result = request_json("PayMongo", "https://api.paymongo.com/" + path, {"Authorization": f"Basic {auth}"}, data)
    resource = result.get("data")
    if not isinstance(resource, dict) or not isinstance(resource.get("attributes"), dict):
        raise HTTPException(502, "PayMongo returned an incomplete checkout.")
    return resource


def create_checkout(amount, reference):
    return_url = os.getenv("PAYMONGO_RETURN_URL", f"http://127.0.0.1:{os.getenv('BANK_PORT', '8000')}/provider-return")
    result = paymongo_request("v2/checkout_sessions", {"data": {"attributes": {
        "line_items": [{"name": "Virtual balance deposit", "amount": amount, "currency": "PHP", "quantity": 1}],
        "payment_method_types": [os.getenv("PAYMONGO_TEST_METHOD", "card")],
        "reference_number": reference,
        "success_url": return_url,
        "cancel_url": return_url,
    }}})
    return result.get("id"), hosted_url(result["attributes"].get("checkout_url"), "PayMongo", "paymongo.com")


def checkout_paid(session_id, amount, reference):
    result = paymongo_request("v1/checkout_sessions/" + quote(session_id, safe=""))
    checkout = result["attributes"]
    if result.get("id") != session_id or checkout.get("reference_number") != reference:
        raise HTTPException(502, "PayMongo returned a mismatched checkout.")
    return any(
        payment.get("status") == "paid"
        and payment.get("livemode") is False
        and payment.get("currency") == "PHP"
        and payment.get("amount") == amount
        for payment in (entry.get("attributes", {}) for entry in checkout.get("payments") or [])
    )
