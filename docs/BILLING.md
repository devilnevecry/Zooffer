# Stars and Telegram launch checklist

V2 sells a **30-day digital supporter badge and expanded saved discovery filter presets** ("Zooffer Plus") rather than animal sales, access to welfare features or automatic renewal. Free users can save two city/breed filter presets; Plus extends this to ten. Existing presets remain readable and deletable after expiry, and discovery itself stays free. The server derives the badge from verified successful payment history. No subscription renewal is automatic. Lost-pet resources, safety, core chat, and reporting remain free.

Set independently, never commit credentials:

- `TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET` (random, 16+ ASCII letters/digits/-/_)
- `APP_URL` and `SUPPORT_URL` public HTTPS URLs; the latter must be staffed and accurate.
- `TELEGRAM_BOT_ENABLED=false` by default; enable only after real bot configuration.
- `TELEGRAM_STARS_ENABLED=false` by default. Set positive integer `STARS_PLUS_XTR` only after owner approval, approved refund and terms/support workflow. A configured price + the explicit flag is required. For shutdown of new sales without disabling authorized refunds, set `TELEGRAM_REFUNDS_ENABLED=true` separately (default false). No default real price.

Register `https://YOUR-DOMAIN/api/telegram/webhook` with Bot API `setWebhook` and exact `secret_token`. The provider call is an owner-operated deployment step, never part of CI. Configure BotFather app entrypoint to your Mini App, and verify signed initData on server. Use actual terms, privacy, contact information and /paysupport. Only enable Stars after controlled staging purchase/refund against authorized account. A link can be opened using Telegram WebApp openInvoice; UI success is not proof of payment—refresh the server status.

The server generates a random one-time payload, freezes price and payer, requires verified Telegram login, persists order before creating link, binds precheckout to one query, validates all receipt fields and atomically records unique charge with order. Authentic unmatched charges are recorded in the admin review queue; no entitlement is granted. Refunds require administrator authorization, written reason and explicit confirmation. Provider ambiguity leaves durable refund_pending, no automatic repeated refund. Reconcile read-only against bounded provider history or signed refund update. Manual reconciliation may require direct operator support if evidence is insufficient. Account deletion removes FK association while retaining minimum payment records for legal/accounting support; define retention and rights with counsel.

Sources: https://core.telegram.org/bots/payments-stars and https://core.telegram.org/bots/api (createInvoiceLink, answerPreCheckoutQuery, successful_payment, refundStarPayment, getStarTransactions, webhook secret).

Suggested price hypothesis: 149 XTR / 30 days; test optional supporter badge and saved-search convenience with pilot users before approval. No ads, no paid lost-pet visibility, no breeding success promises. Gross Stars received is not net cash income; exchange/reward eligibility, withdrawal lag, fees, taxes and support/hosting matter. Measure conversions and actual reward from owner account; don't promise $100 in month one. Keep merchant/refunds disabled until approved and verified.
