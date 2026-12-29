# Pilot web user experience and QA

Zooffer now uses its own warm forest, cream and clay neighbourhood identity, locally served Onest typography, a new original pet-shaped speech-bubble mark, and an original vector illustration. The home prioritises everyday community before matching or commerce. These are screenshots of the actual production-built Next.js app using synthetic local API fixtures; the people, listings, prices and messages are test records, not launch inventory.

| Home desktop | Home mobile (dark) |
| --- | --- |
| ![Home desktop](assets/home.webp) | ![Home mobile dark](assets/pilot-ui/home-dark-390.webp) |

| Web community directory                                     | Telegram onboarding                                                         |
| ----------------------------------------------------------- | --------------------------------------------------------------------------- |
| ![Community screen](assets/pilot-ui/community-desktop.webp) | ![Mini App consent screen](assets/pilot-ui/miniapp-onboarding-fixture.webp) |

| Mobile dark directory                                          | Local match/chat conversation                               |
| -------------------------------------------------------------- | ----------------------------------------------------------- |
| ![Directory dark mode](assets/pilot-ui/services-dark-390.webp) | ![Synthetic chat screen](assets/pilot-ui/chat-fixture.webp) |

## Verified user journeys

- The production-built web entry point responds to synthesized API data. Community directories distinguish unavailable service, successful empty list and actual records. Existing listings/search/discovery remain accessible.
- 320 and 390 px desktop-web browser layouts, mobile navigation, dark theme persistence and reduced-motion behavior.
- Initial Telegram session cannot access Mini App domain screens before explicit public name and separate adult/terms/privacy confirmation.
- Pending MFA is verified before consent, the session cookie/CSRF response is consumed after verification, and the intended local account route is preserved.
- Search → listing → favorite/inquiry, mutual interest → match dialog → chat; keyboard input while the match dialog is open does not trigger another swipe.
- Chat history remains in the interface after polling and sending a synthetic message.
- Reporting dialog retains input focus, restores the trigger on Escape, and posts only to the local fixture. Moderator review requires a reason before submission.
- Default pilot hides sale/mating/breeding, protects direct disabled routes and does not offer market checkout. Telegram checkout is disabled when the provider is unavailable or is not Telegram Stars.
- Listing management uses separate, unchecked welfare/publication confirmations on each publish or renew action.

## Test commands

See [browser smoke](../web/tests/README.md). The browser suite uses a local synthetic API, never calls live Telegram or payment providers and does not make any real payments, reports or registrations. The web typecheck, lint, format check, build and dependency audit verify the frontend source/dependencies. Container workflow builds the standalone web image and checks non-root UID and writable cache.

## Limitations

Browser fixture verification is not a claim that all production integrations are live or that WCAG conformance is certified. The deployment must be configured with actual credentials, domain/TLS, legal documents, support and moderation operations. Current marketplace directories are read-only; the pilot is adoption/rehoming-focused, with community publication subject to server review. Production payment provider acceptance and real Telegram device behavior require deployment-owner smoke checks.
