# Telegram bot and Mini App

Current launch controls: [LAUNCH_READINESS.md](LAUNCH_READINESS.md), [PAYMENTS.md](PAYMENTS.md),
[DEPLOY.md](DEPLOY.md). No live token or owner account is assumed.

- Bot entrypoint: `python -m zooffer_bot`; production payments require HTTPS webhook with a
  secret header. Local nonmonetized testing may use polling. Do not use real credentials for tests.
- Webhook validates secret before JSON, caps body size, serialises each update via PostgreSQL
  advisory transaction lock and commits completion only after dispatch. Payment handlers are
  independently idempotent, so retry after crash cannot grant twice.
- Production requires inline mode; the optional in-process queue remains dev-only.
- Onboarding requires explicit terms/privacy/adult declaration and public name. Existing accounts
  without current consent must complete onboarding. Telegram identity alone does not satisfy staff
  TOTP MFA. A linked account must be uniquely identified before Stars checkout.
- Bot/Mini App subscriptions use Stars only, disabled until owner approval. No crypto/TON widget
  checkout or external card link. Renewal is manual, not recurring.
- `/payment_support` and `/paysupport` provide payment support. `/stop` disables Telegram
  notifications; `/cancel` clears the current action and returns to the menu.
- `/news` uses only the configured channel URL. Optional read-only status widgets are unavailable
  on some Bot API accounts; do not promise access until verified.

## Setup checklist (owner operated)

1. Create the bot in BotFather; store token and username locally.
2. Configure domain, Mini App URL `https://YOUR-DOMAIN/tg`, and menu button.
3. Use a unique webhook secret 32-256 URL-safe characters; webhook URL is
   `https://YOUR-DOMAIN/telegram/webhook`.
4. Deploy and check API readiness, bot webhook health and BotFather settings.
5. Test /start, consent, same account login on web/Mini App, linking, shared quotas, match/chat,
   notification preferences and moderator access with synthetic/staging users.
6. Keep paid purchases disabled until legal terms, true XTR prices, support and refund verification
   are approved. Run the owner-authorised staging purchase/refund drill only when appropriate.

No real Telegram outbound message, payment, or deployment is executed by CI. See the
[official digital goods payment guide](https://core.telegram.org/bots/payments-stars).
