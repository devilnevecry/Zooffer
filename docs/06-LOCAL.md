# Neighborhood features

All authenticated APIs use the current account's city. A district is a published administrative label and a reference centroid. An account's GPS position, route, street address and Telegram identity never appear as map fields.

## Browsing

- Choose a district or browse citywide. The optional location button uses a one-time device lookup to suggest a nearby district. This approximation is neither a district boundary test nor proof of residence. Denial, timeout or a distant position leaves manual selection available. There is no location history.
- The list works on its own. Opening the map explicitly loads Leaflet. Counts are grouped by district for the current page and filters. The same selection can be made by keyboard with the district select.
- Set ZOO_TILE_URL to an operator-approved fixed HTTPS template ending in /{z}/{x}/{y}.png, ZOO_TILE_ATTRIBUTION to the required plain text credit, and ZOO_TILE_QUOTA to an approved request budget per 24-hour window. Configure egress DNS and network policy to permit only that vendor. Use only a contract allowing this proxy and attribution format, without mandatory caching. Keep settings empty otherwise.
- The gateway requests city tiles at zoom 10–14, bounds indices around the reference center, rejects redirects, compressed or oversized responses and verifies the PNG. It creates a new client and does not forward identity headers. The provider still learns the server IP, tile indices and timing. Missing configuration and transport errors preserve the list. QA alone renders a labelled test grid. No public tile server or geocoder is a default.
- A moderator reviews notices and public images. Location references in prose or images can still disclose private information. Reject private addresses, tags, people without consent, contact handles, bills, requests for payment, threats or harmful advice. Review is required even after automatic checks.

## Visibility and safety

A walk requires a future start within 90 days and an explicit public venue. Capacity includes the host. The final place is counted under a PostgreSQL row lock. Only the participant can withdraw their RSVP. Cancellation closes the listing, and opted-in participants receive an in-app notice. Hazards expire in two days, places in a year. This service is no substitute for local emergency help.

A search is visible after human review for up to 72 hours from creation. Public link and in-app district alerts require independent opt-ins. Alert recipients must also have opted in to nearby alerts. Public links contain only reviewed text, optional sanitized photo, species, district and timing. A link is transferable. A blocked account can still see what anyone without a session can see via a shared link. The owner can disable the link without closing the search. Edits to text return the notice to review without extending the deadline or sending another broadcast.

A signed-in witness can send an encrypted private observation. Only the author of the notice can read the inbox. The witness can export their own contribution. An explicit report can disclose the reported excerpt to a moderator. Closing the search removes observations and the broadcast notice. Expired and closed links return HTTP 410 and photo access ceases. Expiry is checked at read time, independently of background cleanup.

## Verification

Run `make test-db`, `make build`, `scripts/run test -m pytest -q qa/test_local.py qa/test_community.py` and `npm run e2e -- local community` with the isolated local configuration. The test provider transport is synthetic. No real public alert is sent. Browser evidence is in `artifacts/screens/<width>`. The implementation has no external notification channel for these alerts.
