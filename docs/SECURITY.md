# Security boundaries and operational risks

The Docker design isolates database ports, runs application containers non-root with a read-only root filesystem and bounded temporary storage. Caddy terminates TLS, adds browser policy headers and caps API/media request size. This reduces exposure but is not an assurance of invulnerability.

- Account credentials, bearer tokens, webhook secret and provider tokens must never be logged. Use independent random secrets; rotate if exposed.
- Enforce authorisation at the API and validate resource ownership on every operation. Profiles and community locations should be coarse by default, not exact home addresses.
- Uploads are untrusted; constrain size/type and dimensions, strip metadata, use server-assigned names and check visibility.
- User messages, posts, animal photos and service directory listings require moderation and report/block mechanisms; no guarantee of truth or veterinary verification.
- Stars entitlements must be bound to verified user identity, amount/currency and provider charge ID, with explicit idempotency/reconciliation. Staging fixture checks are not live payments.
- Production logs and backups may contain sensitive information. Minimise retention and scope. Encrypt backup copies, restrict access and test restores.
- Keep dependencies patched, review advisory failures rather than suppressing them, keep an incident response and rollback plan.

Security tests are evidence for tested conditions, not formal penetration testing. See the launch checklist for human and infrastructure gates.


## Reviewed upstream advisory
Pillow 13.0.0: CVE-2026-137940 / GHSA-rr9w-vmjp-9cg9 (the exact unresolved advisory reported by pip-audit at implementation, no fix listed). Only this advisory is narrowly waived in automated scanning through 2027-01-28 inclusive; the audit becomes strict on 2027-01-29. All other findings remain blocking. Bounded input and pixel limits, static JPEG/PNG/WebP only, validation and server-side re-encoding, no external URL or public file path, private bearer media and non-root process reduce exposure but do not guarantee immunity. Recheck and upgrade as soon as an upstream fix exists; review before exposure to real traffic.
