"""Works out what a HubSpot payment should say, given how Stripe sees the charge right now."""

from datetime import UTC, datetime
from decimal import Decimal

KEY = "stripe_charge_id"  # custom HubSpot payment property, set to unique values
REFUNDED = "stripe_refunded_amount"  # custom, because HubSpot's own refund total is read-only

# Stripe counts in the smallest unit of a currency, which isn't always a hundredth.
NO_DECIMALS = {
    "bif",
    "clp",
    "djf",
    "gnf",
    "jpy",
    "kmf",
    "krw",
    "mga",
    "pyg",
    "rwf",
    "vnd",
    "vuv",
    "xaf",
    "xof",
    "xpf",
}
THREE_DECIMALS = {"bhd", "jod", "kwd", "omr", "tnd"}

DISPUTES = {
    "needs_response": "disputed_action_required",
    "warning_needs_response": "disputed_action_required",
    "under_review": "disputed_awaiting_decision",
    "warning_under_review": "disputed_awaiting_decision",
    "lost": "disputed_lost",
    "won": "disputed_won",
}
# If a charge has several disputes, show the one that needs attention most.
URGENCY = [
    "disputed_action_required",
    "disputed_awaiting_decision",
    "disputed_lost",
    "disputed_won",
]


def charge_id_from(event: dict) -> str | None:
    """The only thing taken from an event is which charge to look at."""
    thing = event["data"]["object"]
    return thing["id"] if thing.get("object") == "charge" else thing.get("charge")


def money(amount: int, currency: str) -> str:
    places = 0 if currency in NO_DECIMALS else 3 if currency in THREE_DECIMALS else 2
    return str(Decimal(amount).scaleb(-places))


def status_of(charge: dict, disputes: list[dict]) -> str:
    if charge["status"] == "failed":
        return "failed"
    if charge["status"] == "pending":
        return "processing"
    found = {DISPUTES[d["status"]] for d in disputes if d["status"] in DISPUTES}
    for status in URGENCY[:3]:
        if status in found:
            return status
    # A refund says more than a dispute that was won and closed.
    if charge["amount_refunded"] >= charge["amount"]:
        return "refunded"
    if charge["amount_refunded"]:
        return "partially_refunded"
    return "disputed_won" if "disputed_won" in found else "succeeded"


def to_payment(charge: dict, disputes: list[dict]) -> dict:
    currency = charge["currency"]
    created = datetime.fromtimestamp(charge["created"], UTC)
    email = (charge.get("billing_details") or {}).get("email") or charge.get("receipt_email")
    payment = {
        "hs_initial_amount": money(charge["amount"], currency),
        "hs_currency_code": currency.upper(),
        "hs_initiated_date": created.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "hs_latest_status": status_of(charge, disputes),
        REFUNDED: money(charge["amount_refunded"], currency),
    }
    if email:
        payment["hs_customer_email"] = email
    return payment
