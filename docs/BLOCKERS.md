# External launch blockers

No real account access, payment, hosting or public deployment is performed by repository tests.

| Item | Needed before enabling |
|---|---|
| Domain/TLS/host | Actual owner-controlled DNS and a provisioned Docker host; verify private network, readiness and TLS |
| Telegram | Owner-created token, bot username, webhook secret, BotFather settings and actual staging smoke |
| Payments | Actual owner-approved Stars prices (not one-Star placeholders), legal terms, support contact and staging purchase/refund; keep gate off until verified |
| Legal/compliance | Actual operator details, jurisdiction-specific professional review, consumer/refund rules, welfare/breeding/sale policy, privacy/retention and reporting obligations |
| Operations | Active human moderators, escalation/support and abuse/fraud procedures, monitored reconciliation and backup restoration |
| Media | Controlled video upload/rights verification and signed private-document review pipeline; disabled/not exposed in production pilot |
| Dependencies | Pillow advisory remains unresolved; narrow mitigation review expires 2027-01-28. Monitor upstream fixed releases. |
| Commercial categories | Animal commercial listing types and retail order feature flags stay disabled until corresponding legal/veterinary/merchant requirements approved |

See [LAUNCH_READINESS.md](LAUNCH_READINESS.md), [DEPLOY.md](DEPLOY.md) and [RUNBOOK.md](RUNBOOK.md).
