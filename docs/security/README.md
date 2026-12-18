# Security reviews

Evidence that Edurima meets its security bar. The rules themselves live in
[`docs/architecture/security.md`](../architecture/security.md).

| Document | What it is |
|---|---|
| [`asvs-review.md`](asvs-review.md) | OWASP ASVS 4.0.3 checklist for auth, sessions and payments (#122) |
| [`pentest-2026-12.md`](pentest-2026-12.md) | Internal pentest report: attacks tried, results, findings (#156) |
| [`privacy.md`](privacy.md) | Personal data: retention, export, account deletion and the PDPL checklist (#159) |
| [`../runbooks/incident-response.md`](../runbooks/incident-response.md) | What to do when something goes wrong: severity, contain, rotate secrets, restore, notify (72 h PDPL notice), post-mortem (#155) |

Dependencies are audited for known vulnerabilities by `.github/workflows/audit.yml` (on lock changes, pushes to `main` and every Monday).

## Code and secret scanning (#147)
`.github/workflows/security.yml` runs on every pull request and every push to `main`:

- **Semgrep (SAST):** community rule packs for Python, TypeScript, React, GitHub Actions and Dockerfiles. Any finding fails the job. Skipped paths are in `.semgrepignore` (dependencies, Helm templates, generated code, tests). A false positive is marked in place with a `# nosemgrep: <rule>` comment and the reason, so every exception is reviewed in a PR.
- **Gitleaks (secrets):** scans the whole git history, so a secret that was committed and deleted later still fails. Fake values (test vectors, dev-only keys) are allow-listed by exact value in `.gitleaks.toml`; never by path.
- **Pinned tools:** both scanners run from container images pinned by digest. Every action in every workflow is pinned to a commit SHA (version in a comment), and `.github/dependabot.yml` opens one weekly PR to update the pins.
- **Signed images and SBOMs (#148):** `images.yml` signs every pushed image with cosign keyless (GitHub OIDC; no key to leak) and attaches a signed SPDX SBOM. Opt-in with the repository variable `IMAGE_SIGNING=true`, because each signature is a permanent public Rekor entry that names the repository. Kyverno (#145) checks that images are signed by `images.yml` on `main`: audit only until signing is on, then deny (see `infra/k8s/platform/kyverno/README.md`).
- **Admission policies (#145):** Kyverno denies privileged containers everywhere except `kube-system` and `kyverno`, and denies pods without CPU and memory requests and a memory limit in `staging` and `prod`. CI unit-tests the policies and applies them to the app chart.
- **Repository settings (owner):** branch protection on `main` (PR required; `semgrep`, `gitleaks` and the test jobs required; no force pushes) and GitHub secret scanning with push protection, which stops a known secret before it reaches GitHub.

If a real secret is ever found, rotate it first, then remove it. Deleting the commit is not enough: forks and caches keep it.

Every pentest attack is also a test in `apps/api/tests/security/test_pentest.py`, which runs in CI.
Repeat both reviews before launch, and whenever `modules/auth`, `modules/billing` or `modules/cohorts` changes access rules.
Findings get a GitHub issue. No HIGH finding may be open at launch.
