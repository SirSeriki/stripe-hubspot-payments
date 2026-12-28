# Stripe to HubSpot payments

A payment is easy to copy into HubSpot. The trouble starts later, when it's refunded or disputed and HubSpot still says it was paid. This keeps the original payment record right.

## See it run

No accounts needed. Events are shuffled, and each one is sent twice.

    pip install -e ".[dev]"
    stripesync demo

    Events received: 20. Payments written: 6.

## The idea

Stripe doesn't promise to send events in order, and it can send one twice. The usual fix is code that sorts and removes duplicates.

This does something simpler. An event only says "look at this charge again". The worker asks Stripe how the charge stands now and writes that to HubSpot. Order and repeats stop mattering.

## The choices that matter

| Problem | What this does |
| --- | --- |
| Someone sends a fake event | Checks Stripe's signature and refuses it |
| HubSpot is slow or down | Answers Stripe straight away and keeps the charge in a queue |
| A new event lands mid-update | The charge stays in the queue and is checked again |
| 5,000 yen becomes 50 | Handles currencies with no decimals and with three |
| A charge has a refund and a dispute | Shows the one that needs action first |

## Use it for real

1. On HubSpot payments, create `stripe_charge_id` (unique values) and `stripe_refunded_amount` (number). HubSpot's own refund total is read-only.
2. Set the names in `.env.example` in your environment.
3. Run `stripesync listen` to receive events on `/stripe`, behind HTTPS.
4. Run `stripesync work` every minute.
5. In Stripe, send `charge.succeeded`, `charge.failed`, `charge.refunded` and the `charge.dispute` events.

## Limits

- HubSpot's payments guide doesn't say whether a custom payment property can be unique. Check step 1 first, because matching depends on it.
- Payments taken through HubSpot's own payment processing can't be changed through its API.
- Payments aren't linked to contacts yet. The customer's email is saved on each one.

Contains no employer or client code or data.
