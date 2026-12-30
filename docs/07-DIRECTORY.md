# Directory operations

## What the two checks mean

The application number connects a listing with an operator's external verification case. Do not put identity papers, licence scans, phone numbers or payment instructions in the listing, audit reason or application code. Before enabling the pilot, provide applicants a staffed, authenticated channel for supplying evidence with approved retention, jurisdiction and access controls. The deployment includes no document-verification vendor or partner onboarding contract.

1. Check legal existence, the applicant's authority to act, location, category and regulated permissions against current sources. Verify that a shelter has authority to describe the animals, publish images and request the stated items. Verify merchant identity, evidence of origin and product safety before enabling the separate catalogue. Reject animal sales, fundraising, prescription sales, unverifiable claims or impersonation.
2. An MFA administrator records the case reference, reason and a validity deadline of at most a year. Set the earliest evidence expiry and shorten it for time-sensitive needs. An applicant cannot approve their own listing.
3. A separate MFA moderator checks all public fields and media for misleading statements, unsafe advice, contact details or external instructions. Approval by both roles is required before another account can see or contact the listing. Verification is scoped to the listing and expires on reads. It is no guarantee of service quality.
4. The representative can pause new requests, resume them, or close the listing. A change to public text needs a new submission. Revocation and closure cancel open requests. An incident requires immediate revocation or suspension, a reason, an affected-request review and documented follow-up.

## Requests and reservations

Services accept an owner-proposed 30-minute slot on the hour or half-hour UTC inside the evidence window and within 90 days. Display uses device time. The provider checks its own availability before accepting. PostgreSQL permits one accepted reservation per provider and time across all listings. There is no external calendar synchronization. Shelters and products take in-app inquiries only. There is no order, payment, donation, commission or delivery flow. The catalogue requires separate approval and is disabled by default.

A participant can cancel a pending or active request. Once accepted they can exchange scoped private messages, report an excerpt and block the other account. The provider can mark fulfillment once the slot has started. The requester confirms completion. A single moderated text review is accepted only after mutual confirmation on a service. These confirmations are participant statements. There are no seeded providers, scores or testimonials.

## Check locally

Run `make build test-db`, `scripts/run test -m pytest -q qa/test_directory.py` and `npm run e2e -- directory`. The browser test uses temporary provider, requester, administrator and moderator identities. Operator decisions in that test cover application behavior only. No actual organization is represented.
