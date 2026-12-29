# Zooffer 2 · Product direction

**A fresh codebase for responsible pet matchmaking and a useful neighbourhood for owners.**

The old product is preserved on the `v1-archive` branch. The v2 repository tree will contain only new code, not a parallel legacy implementation. No existing database is automatically overwritten or migrated.

## Product hierarchy

1. **Find a suitable match.** A pet-specific profile, breed/species and location filters, owner welfare declarations, matching between eligible profiles, mutual interest followed by private messaging. No claim of clinical/genetic suitability. Matching provides an introduction, not veterinary advice or an instruction to breed. Clinical decisions belong to qualified veterinarians and responsible owners.
2. **Keep coming back.** City and breed communities, stories and questions, reports of lost animals and sightings, useful places, local experts, events, optional coarse-area walk meetups. No precise tracking by default, no public phone numbers, and all critical safety and lost-pet functionality remains free.
3. **Build an ecosystem.** Verified organisations, shelters, services and shops, catalogues and opt-in inquiries. No animal brokerage or live commerce enabled merely by deploying the code. Operators must approve each commercial flow and applicable legal requirements first.
4. **Make the free service sustainable.** Telegram Stars for optional digital perks; billing and entitlements verified server-side. No paid matchmaking coercion and no sale of private information.

## Interaction direction

- White/off-white paper, black editorial type, hand-drawn original pets and sparse yellow accents, lilac for secondary states. Bold typography and strong whitespace rather than dashboard gradients.
- On a phone, the main actions are match, community, chat and one's own pets. Accessible tap targets, responsive cards, predictable keyboard navigation; reduced-motion alternatives.
- A consistent error-state identity: original mascot illustration, useful explanation, retry and return-home actions. Empty states never invent people/listings to make the platform appear established.
- Every data-changing action has a visible, honest result. Loading states do not masquerade as success. Moderation pending records are not labelled as public.
- Distinct visual hierarchy for critical lost-pet actions; no paywall or upsell in the urgent flow.
- Be explicit at profile setup about publicly visible fields, veterinary attestations (not proof), consent, and privacy. Users must be able to retract public visibility or delete a profile. Blocking stops further contact.

## Verification before launch

- Two-account signup, profile, mutual matching, message delivery and block flows; cross-user visibility/access tests; concurrent/idempotent writes.
- Community posting, reading, groups, moderation, reports, deletion and coarse location checks.
- Payment provider payload and exact currency/amount/payer binding, duplicate updates, entitlement, refund reconciliation; mock first, then operator-approved real staged purchase/refund.
- Desktop and mobile navigation, 320px viewport, loading/empty/error and reduced-motion. A Telegram Mini App is tested with a synthetic platform object locally; real Telegram device acceptance is an owner launch gate.
- Actual PostgreSQL, schema migration, nonroot deployment/container or accurately disclosed limitations, backups including media and restoration. No live data imported automatically.

## Launch order

1. Deploy a private staging instance with owned domain, independent secrets, Telegram bot, storage and backups. Do not use demo data in public.
2. Finish operator identity, legal documents, age/consent policy, breeding/animal welfare policy, reporting and moderation staffing. Verify veterinary and market claims with operators.
3. Pilot one city or region with partner volunteers and responsible owners. Ensure enough approved profiles to make matching meaningful; no manufactured social proof.
4. Open community and adoption/help channels while collecting retention, completed profiles, response and safety metrics.
5. Enable monetization only after validating actual price, payout eligibility, tax and refund/support processes. Start with a single clear optional tier; do not make promises about revenue.

## Monetization experiment

The suggested 149 XTR price is a **hypothesis**, not an approved price. Compare to a second price after observing activation and repeat usage; measure paid conversion and repeat renewal separately. Using the illustrative $0.013 per-star reward scenario, 149 XTR corresponds to approximately $1.94 before fees/host/tax/buffer; around 52 payments would reach $100 gross reward, not necessarily available cash or profit. Check current Telegram terms and payout eligibility before any real launch.

Prioritize retention and genuine successful introductions over tokenized engagement. Report weekly: approved profiles, first useful action, conversation starts, week-1 retention, safety reports/response time, optional conversion, refunds and net costs. No guaranteed revenue.

## Not a promise of competitor parity

The goal is a serious product, not a pixel-for-pixel clone of GAVS or Tinder. This release's exact scope is determined by tested routes and features in its final README and QA report. Real-time precise map tracking, native apps, push infrastructure, payment provider approval, and regulated transactions are separate launch milestones unless explicitly implemented and independently verified.
