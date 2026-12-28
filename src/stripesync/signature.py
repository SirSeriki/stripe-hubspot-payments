import hashlib
import hmac
import time


def is_genuine(body: bytes, header: str, secret: str, tolerance=300, now=None) -> bool:
    """Check Stripe's signature on the raw request body."""
    entries = [part.split("=", 1) for part in header.split(",") if "=" in part]
    stamp = next((v for k, v in entries if k.strip() == "t"), "")
    if not stamp.isdigit() or not secret:
        return False
    expected = hmac.new(secret.encode(), stamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    # There can be two v1 entries while a secret is being changed over.
    matches = [
        hmac.compare_digest(expected.encode(), v.encode()) for k, v in entries if k.strip() == "v1"
    ]
    return any(matches) and abs((now or time.time()) - int(stamp)) <= tolerance
