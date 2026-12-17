# Instructions for AI assistants working in this repo

Read `README.md` first for the business and architecture.

## Non-negotiable rules

1. **Scalability and portability:** follow `docs/architecture/scalability.md`. Stateless services; provider SDKs only inside `adapters/`; S3 API, PostgreSQL and the Kubernetes API as the portable seams; UUIDv7 ids; `tenant_id` on every table; heavy work goes through the queue, never the request path.
2. **Documentation:** follow `docs/standards/documentation.md`. A README in every module (purpose, features, public interface, connections, data, config, tests); a comment above every logical code block; docstrings on every file, class and function.
3. **Full production-grade stack:** don't downgrade the architecture (k3s, Argo CD, GitOps) to save time. Keep dates by moving fast and cutting features, not by cutting engineering quality.
4. **Bilingual:** every user-facing string exists in English and Arabic; layouts must work right-to-left. Product terms (live course, workshop, cohort/مجموعة, lecture/محاضرة) follow [`docs/glossary.md`](docs/glossary.md).
5. **Security:** follow `docs/architecture/security.md` (OWASP ASVS L2, least privilege, defence in depth). Never commit secrets; the server decides prices; verify webhooks; argon2id; tenant and object-level authorization on every query; paid content only through signed, enrollment-checked access. **No visible watermarks**: use the invisible forensic watermark plus the recording blocker (DRM and apps). Token lifetimes are never tied to session or video length; tokens renew silently.
6. **Commits:** Conventional Commits; link the issue (`Closes #N`).
