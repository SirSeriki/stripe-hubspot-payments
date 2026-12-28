"""Six payments whose events arrive late, twice and out of order."""

import random

from .queue import Queue
from .rules import charge_id_from
from .worker import drain


def charge(cid, amount=5000, refunded=0, status="succeeded", currency="usd"):
    return {
        "id": cid,
        "object": "charge",
        "amount": amount,
        "amount_refunded": refunded,
        "currency": currency,
        "status": status,
        "created": 1798500000,
        "billing_details": {"email": f"{cid}@example.com"},
    }


class FakeStripe:
    """Holds the real state of each charge, whatever order the events arrive in."""

    def __init__(self):
        self.charges = {
            c["id"]: c
            for c in [
                charge("ch_paid"),
                charge("ch_part_refund", refunded=2000),
                charge("ch_full_refund", refunded=5000),
                charge("ch_dispute_open"),
                charge("ch_dispute_lost"),
                charge("ch_yen", amount=5000, currency="jpy"),
            ]
        }
        self.dispute = {"ch_dispute_open": "needs_response", "ch_dispute_lost": "lost"}

    def charge(self, cid):
        return self.charges[cid]

    def disputes(self, cid):
        return [{"status": self.dispute[cid]}] if cid in self.dispute else []


class FakeHubSpot:
    def __init__(self):
        self.payments, self.writes = {}, 0

    def save_payment(self, cid, payment):
        self.payments[cid] = payment
        self.writes += 1


def make_events(stripe):
    events = []
    for cid, c in stripe.charges.items():
        events.append({"type": "charge.succeeded", "data": {"object": c}})
        if c["amount_refunded"]:
            events.append({"type": "charge.refunded", "data": {"object": c}})
        if cid in stripe.dispute:
            dispute = {"object": "dispute", "id": f"dp_{cid}", "charge": cid}
            events.append({"type": "charge.dispute.created", "data": {"object": dispute}})
    events *= 2  # Stripe can deliver the same event more than once
    random.Random(5).shuffle(events)
    return events


def run():
    stripe, hubspot, queue = FakeStripe(), FakeHubSpot(), Queue(":memory:")
    events = make_events(stripe)
    for event in events:
        queue.add(charge_id_from(event))
    drain(queue, stripe, hubspot)
    print("Made-up data. Events were shuffled and every one was sent twice.\n")
    print(f"{'charge':<18}{'amount':>9} {'refunded':>9}  status in HubSpot")
    for cid in stripe.charges:
        p = hubspot.payments[cid]
        amount = f"{p['hs_initial_amount']} {p['hs_currency_code']}"
        print(f"{cid:<18}{amount:>9} {p['stripe_refunded_amount']:>9}  {p['hs_latest_status']}")
    print(f"\nEvents received: {len(events)}. Payments written: {hubspot.writes}.")
    return hubspot, len(events)
