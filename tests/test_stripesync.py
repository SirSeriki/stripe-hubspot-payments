import hashlib
import hmac
import json
import threading
import time
import urllib.error
import urllib.request

import pytest

from stripesync import demo
from stripesync.http import ApiError
from stripesync.queue import Queue
from stripesync.rules import charge_id_from, money, status_of, to_payment
from stripesync.server import make_server
from stripesync.signature import is_genuine
from stripesync.worker import drain

BODY, SECRET, NOW = b'{"id":"evt_1"}', "test-secret", 1798500000


def sign(body=BODY, secret=SECRET, at=NOW):
    return hmac.new(secret.encode(), f"{at}.".encode() + body, hashlib.sha256).hexdigest()


@pytest.mark.parametrize(
    ("amount", "currency", "expected"),
    [
        (1099, "usd", "10.99"),
        (5, "eur", "0.05"),
        (1099, "jpy", "1099"),
        (1099, "kwd", "1.099"),
        (500, "ugx", "5.00"),
    ],
)
def test_money(amount, currency, expected):
    assert money(amount, currency) == expected


@pytest.mark.parametrize(
    ("charge", "disputes", "expected"),
    [
        ({}, [], "succeeded"),
        ({"status": "pending"}, [], "processing"),
        ({"status": "failed"}, [], "failed"),
        ({"refunded": 1}, [], "partially_refunded"),
        ({"refunded": 5000}, [], "refunded"),
        ({}, ["needs_response"], "disputed_action_required"),
        ({"refunded": 1}, ["under_review"], "disputed_awaiting_decision"),
        ({"refunded": 1}, ["won"], "partially_refunded"),
        ({}, ["won"], "disputed_won"),
        ({}, ["won", "lost"], "disputed_lost"),
        ({}, ["warning_closed"], "succeeded"),
    ],
)
def test_status(charge, disputes, expected):
    assert status_of(demo.charge("ch", **charge), [{"status": s} for s in disputes]) == expected


def test_missing_email_is_left_out_not_blanked():
    charge = {**demo.charge("ch"), "billing_details": {"email": None}}
    assert "hs_customer_email" not in to_payment(charge, [])


def test_refund_and_dispute_events_point_at_the_charge():
    refund = {"data": {"object": {"object": "refund", "id": "re_1", "charge": "ch_1"}}}
    assert charge_id_from(refund) == "ch_1"


def test_signature():
    good = f"t={NOW},v1={sign()},v0=ignored,extra=1"
    assert is_genuine(BODY, good, SECRET, now=NOW + 10)
    assert is_genuine(BODY, f"t={NOW},v1=old,v1={sign()}", SECRET, now=NOW)
    assert not is_genuine(BODY + b" ", good, SECRET, now=NOW)
    assert not is_genuine(BODY, good, SECRET, now=NOW + 301)
    assert not is_genuine(BODY, f"t={NOW},v0={sign()}", SECRET, now=NOW)
    assert not is_genuine(BODY, "", SECRET, now=NOW)


def test_event_during_the_work_is_not_lost():
    queue = Queue(":memory:")
    queue.add("ch_1")
    [(charge, version)] = queue.waiting()
    queue.add("ch_1")
    queue.done(charge, version)
    assert queue.waiting() == [("ch_1", 2)]


def test_failure_stays_in_the_queue_and_others_go_through():
    class Flaky(demo.FakeStripe):
        def charge(self, cid):
            if cid == "ch_paid":
                raise ApiError(500, "down")
            return super().charge(cid)

    queue = Queue(":memory:")
    queue.add("ch_paid")
    queue.add("ch_yen")
    assert drain(queue, Flaky(), demo.FakeHubSpot()) == (1, 1)
    assert [c for c, _ in queue.waiting()] == ["ch_paid"]


def test_demo_ends_in_the_right_state():
    hubspot, events = demo.run()
    status = {c: p["hs_latest_status"] for c, p in hubspot.payments.items()}
    assert status == {
        "ch_paid": "succeeded",
        "ch_part_refund": "partially_refunded",
        "ch_full_refund": "refunded",
        "ch_dispute_open": "disputed_action_required",
        "ch_dispute_lost": "disputed_lost",
        "ch_yen": "succeeded",
    }
    assert hubspot.writes == 6 and events > 12


def test_server_accepts_signed_and_refuses_forged(tmp_path):
    path = str(tmp_path / "q.db")
    Queue(path).db.close()
    server = make_server(0, path, SECRET)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}/stripe"
    body = json.dumps({"data": {"object": {"object": "charge", "id": "ch_9"}}}).encode()
    at = int(time.time())
    good = {"Stripe-Signature": f"t={at},v1={sign(body, at=at)}"}
    assert urllib.request.urlopen(urllib.request.Request(url, body, good)).status == 200
    with pytest.raises(urllib.error.HTTPError) as refused:
        urllib.request.urlopen(urllib.request.Request(url, body, {"Stripe-Signature": "t=1,v1=x"}))
    assert refused.value.code == 400
    server.shutdown()
    server.server_close()
    assert Queue(path).waiting() == [("ch_9", 1)]
