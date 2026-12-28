# Current launch limitations

The repository is a release candidate for self-deployment. The current pilot source of truth is
[LAUNCH_READINESS.md](LAUNCH_READINESS.md), not older October implementation reports.

| Area | Status / remaining work |
|---|---|
| Real Telegram | Owner token, BotFather domain, webhook and staging verification required. CI uses mocks, no bot calls in container drill. |
| Stars | Server-side flow and retry/refund tests implemented; production gate disabled pending actual owner-approved XTR prices, legal terms and owner-run staging purchase/refund. No recurring charges. |
| Refund reconciliation | Pending refund requests block blind retries; if provider response uncertain, operator must reconcile against Telegram. Legacy duration records require manual entitlement review. |
| Content | Free rehoming/adoption and moderated community pilot. Animal sale/mating/breeding, physical retail orders off until legal/animal-welfare/merchant review. Video uploads and vet endorsement unavailable until verified pipelines. |
| Moderation operations | Reports and MFA-protected review queue exist; staffing, appeal SLA and human review still required. Do not promise immediate moderation. |
| Privacy | Future media no-store and private draft access; prior copies already cached/downloaded cannot be recalled. Operator must purge old CDN if any, configure retention/deletion and data incident procedure. |
| Dependencies | Pillow 13.0.0 unresolved GHSA-rr9w-vmjp-9cg9 / CVE-2026-137940; vulnerable ImageMath operation not used, TIFF excluded before decoder, bounded image pipeline. CI exception explicitly expires 2027-01-28 or earlier if fix appears. Other advisories fail. |
| Hosting | Single-host Compose, TLS and private data network provided. Real host/DNS/firewall, production monitoring, load testing and owner-operated backup/restore remain launch gates. |
| Storage | Local media volume supported; use encrypted off-host backups. Do not publish signed/private-document data or enable unverified S3 workflows. |
| Legal | Operator identity, privacy/retention, consumer/refund and animal welfare obligations require independent qualified review. Adult self-attestation is not age verification. |
| Security | Tests and CI do not replace a production penetration test, infrastructure review or incident response team. |
