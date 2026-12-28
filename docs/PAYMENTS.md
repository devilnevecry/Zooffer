# Payments

Current launch behavior and verification gates are authoritative in [LAUNCH_READINESS.md](LAUNCH_READINESS.md).

Telegram Stars is the exclusive digital payment method in Telegram. Production purchase is
disabled until the owner explicitly enables TELEGRAM_STARS_ENABLED and approves real prices.
Legacy web providers remain development/optional adapter code; crypto/TON wallet bot callbacks
are rejected and cannot create orders. Do not enable or advertise alternate payment methods
within Telegram.

## Current Stars state machine

1. Server creates a UUID order for a linked Telegram account, with immutable XTR amount
   and duration. Same-account concurrent order requests serialise; one open order.
2. Pre-checkout validates linked payer, reserved query, XTR, amount, expiry and current
   launch gate. A second distinct checkout for the same order is rejected.
3. Only an authenticated successful_payment receipt changes pending -> paid. The charge
   and payment-event uniqueness constraints deduplicate retries; a transaction records order,
   subscription and audit together. A rejected receipt is recorded for operator follow-up.
4. A signed Telegram webhook secret header is checked before parsing. Payment receipts and
   precheckout bypass UI throttles; completed updates are committed only after dispatch.
5. Manual renewal of an identical plan extends the existing period. Plan switching is blocked
   during a paid period in the Stars pilot; no double credit or recurring charge.
6. Refund: MFA superadmin creates a durable pending request before the Bot API call.
   An uncertain outcome must be reconciled; never blindly retry. A verified refund receipt
   settles idempotently, with other valid Stars periods retained. Legacy duration records
   require operator review. Reconcile reports separate kopecks and Stars.
7. The purchase gate can be turned off while previously paid receipts/refunds still settle.

## API

- `GET /api/v1/public/plans` lists server-owned approved/unapproved plans.
- `POST /api/v1/billing/stars/invoice` creates a Stars invoice link for a linked account;
  opens inside Telegram, not a redirect to an external provider.
- `GET /api/v1/billing/subscription`, `POST /api/v1/billing/cancel` read/cancel manual extension.
- `GET /api/v1/billing/orders`, `GET /api/v1/billing/orders/{id}` are owner scoped.
- `GET /api/v1/admin/payments`, `GET /api/v1/admin/payments/{id}` require staff MFA.
- `POST /api/v1/admin/payments/{id}/refund` requires superadmin MFA.
- `GET /api/v1/admin/payments-reconcile` includes pending refunds, receipts requiring review
  and separate XTR/RUB refund totals; unmatched refunded Stars are reported separately.
- `GET /api/v1/admin/stars-reviews?status=open|resolved` lists authentic unmatched/rejected
  receipts to MFA staff without raw payer identity. A superadmin with current MFA can use
  `POST /api/v1/admin/stars-reviews/{event_id}/refund` with a reason to refund the exact
  authentic XTR charge. The server supplies charge, payer and amount, commits pending state
  before the API call and never blindly retries an uncertain result.
- `POST /api/v1/admin/stars-reviews/{event_id}/resolve` requires superadmin MFA and a reason;
  only available when the same charge is already accounted for by a normal order. It moves
  no funds. An authentic refunded-payment receipt can settle a pending unmatched request.
- Pending refunds can be checked with `POST /api/v1/admin/stars-reviews/{event_id}/reconcile`
  or `POST /api/v1/admin/payments/{order_id}/reconcile-refund`, MFA superadmin only.
  The official getStarTransactions history is checked read-only, at most 500 records.
  Only an exact outgoing original charge, payer and XTR amount settles a pending record.
  No result is inconclusive; the request remains pending and never resends a refund.
- Never use unmatched-review refund to refund a paid normal order. The ordinary detail API
  returns `refund_status` and `can_refund`; pending disables duplicate action.

Real provider requests require owner credentials and staging approval.
The fake provider and optional web adapters are preserved for explicit local testing only;
no production demo confirmation. Payment behavior is documented against
[Telegram Stars](https://core.telegram.org/bots/payments-stars) and [Bot API](https://core.telegram.org/bots/api#payments).

## Historical non-Stars adapter notes

The following adapters remain in the repository for legacy web integrations. They are not the
commercial launch path. Their previous pricing/upgrade behavior does not define Stars settlement.

## Fake/demo flow

1. `POST /billing/orders` creates an order with `provider=fake`, status `pending`, and a
   confirmation URL to `/account/subscription/checkout?order=…`.
2. The checkout page clearly states that this is a simulated payment and that no money moves.
3. `POST /billing/orders/{id}/demo-confirm` creates an HMAC-SHA256-signed webhook with
   `SECRET_PEPPER` and feeds it through the same verification, idempotency and activation code as a
   real provider.
4. Tests cover success, duplicate, bad signature, amount mismatch, currency mismatch, ownership,
   refund, revoke, admin grant and reconcile.

The demo endpoint is hidden when the provider is not `fake` and returns 404, so it cannot be used in
production.

## YooKassa adapter

Implemented against the documented v3 HTTP API:

- `POST /payments` with `Idempotence-Key`, redirect confirmation, server-computed amount.
- `GET /payments/{id}` re-fetch on every notification.
- `POST /refunds` with idempotency.
- Basic-auth with shop ID and secret key.

Important caveats:

- YooKassa notifications are **not signed**. The billing service treats them only as a trigger and
  re-fetches the payment before changing state. The reverse proxy must additionally allow-list
  YooKassa IP ranges in production.
- The adapter has not been run against a real sandbox shop because no credentials exist (B4).
- Receipts / Federal Law No. 54-FZ fiscalisation, recurring consent and refund notification templates are not
  implemented.
- `YOOKASSA_RETURN_URL` must point to the public checkout/return URL.


See the current state machine above for Stars, not any historical blocker note.
