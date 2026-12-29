# Browser smoke

This smoke test calls the production-built Next app and a synthetic, loopback-only HTTP fixture. It tests the community-first landing page, navigation and responsive layout, public community routes, successful/empty/unavailable API states, 320px and 390px navigation, dark mode, mobile overflow, a disabled Telegram payment route, explicit Telegram consent, web MFA step-up with rotated CSRF, safe deep-link redirects, focus restoration in reporting dialogs, a moderator review queue, search/listing/favorite flow, mutual interest and keyboard-safe match dialog, chat history preservation during polling, local message send, and Mini App pagination after the final visible card, and publication/renewal consent checklists, and mocked Stars review permissions, irreversible confirmation, uncertain provider response and duplicate-request prevention. No Telegram or payment provider calls are made.

In one terminal, run `npm ci --legacy-peer-deps` and `npm run build`, then `npm run start -- --hostname 127.0.0.1 --port 3100` from `web/`. In another terminal, with Python 3.12 and Chromium installed:

```bash
python -m pip install playwright==1.66.1
CHROMIUM_EXECUTABLE="$(command -v chromium)" python tests/community_smoke.py
```

The fixture binds to 127.0.0.1:8000. Do not run against a real API or a deployed app. Screenshots are saved to `/tmp/zooffer-ui` (override with `ZOFFER_TEST_ARTIFACTS`).
