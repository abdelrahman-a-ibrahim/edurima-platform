# Security reviews

Evidence that Edurima meets its security bar. The rules themselves live in
[`docs/architecture/security.md`](../architecture/security.md).

| Document | What it is |
|---|---|
| [`asvs-review.md`](asvs-review.md) | OWASP ASVS 4.0.3 checklist for auth, sessions and payments (#122) |
| [`pentest-2026-12.md`](pentest-2026-12.md) | Internal pentest report: attacks tried, results, findings (#156) |
| [`privacy.md`](privacy.md) | Personal data: retention, export, account deletion and the PDPL checklist (#159) |

Dependencies are audited for known vulnerabilities by `.github/workflows/audit.yml` (on lock changes, pushes to `main` and every Monday).

Every pentest attack is also a test in `apps/api/tests/security/test_pentest.py`, which runs in CI.
Repeat both reviews before launch, and whenever `modules/auth`, `modules/billing` or `modules/cohorts` changes access rules.
Findings get a GitHub issue. No HIGH finding may be open at launch.
