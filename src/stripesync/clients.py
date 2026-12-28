from .http import ApiError, request
from .rules import KEY


class Stripe:
    def __init__(self, key: str, base: str = "https://api.stripe.com"):
        self.base, self.headers = base, {"Authorization": f"Bearer {key}"}

    def charge(self, charge_id: str) -> dict:
        return request("GET", f"{self.base}/v1/charges/{charge_id}", self.headers)

    def disputes(self, charge_id: str) -> list[dict]:
        url = f"{self.base}/v1/disputes?charge={charge_id}&limit=100"
        return request("GET", url, self.headers)["data"]


class HubSpot:
    def __init__(self, token: str, base: str = "https://api.hubapi.com"):
        self.base, self.headers = base, {"Authorization": f"Bearer {token}"}

    def save_payment(self, charge_id: str, payment: dict) -> None:
        body = {
            "inputs": [
                {"idProperty": KEY, "id": charge_id, "properties": {**payment, KEY: charge_id}}
            ]
        }
        url = f"{self.base}/crm/objects/2026-09/commerce_payments/batch/upsert"
        result = request("POST", url, self.headers, body)
        if result.get("errors"):
            raise ApiError(207, str(result["errors"]))
