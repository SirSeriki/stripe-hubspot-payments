import logging

from .http import ApiError
from .rules import to_payment

log = logging.getLogger("stripesync")


def drain(queue, stripe, hubspot) -> tuple[int, int]:
    """Check every waiting charge. Failures stay in the queue for the next pass."""
    saved = failed = 0
    for charge_id, version in queue.waiting():
        try:
            charge = stripe.charge(charge_id)
            # Ask even when the charge isn't disputed now, because a closed dispute still matters.
            hubspot.save_payment(charge_id, to_payment(charge, stripe.disputes(charge_id)))
        except (ApiError, OSError) as err:
            log.error("%s not saved: %s", charge_id, err)
            failed += 1
            continue
        queue.done(charge_id, version)
        saved += 1
    return saved, failed
