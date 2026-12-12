<!--
Thanks for the PR! Fill in every section. Delete hints in <!-- --> before submitting.
PR title follows Conventional Commits, e.g. "feat(billing): verify Paymob webhook HMAC".
-->

## Summary
<!-- One or two sentences: what this PR does, in plain words. -->

Closes #<!-- issue number -->

## Why
<!-- The problem or ticket goal this solves, and any context a reviewer needs. -->

## What changed
<!-- Bullet list of the main changes, grouped by area (api / web / infra / docs). -->
-

## How to test
<!-- Exact steps a reviewer can follow locally or on staging, with expected results. -->
1.

## Screenshots / recordings
<!-- For UI changes: before/after, in English AND Arabic (RTL). Delete if not UI. -->

## Risk and rollback
<!-- What could break? Migrations? Feature flags? How do we roll back (git revert + Argo CD sync, down-migration, flag off)? -->

## Checklist
- [ ] Tests added or updated, and CI is green
- [ ] Comment above every new logical block; docstrings on new files, classes and functions
- [ ] Module README updated (features, public interface, connections, data, config)
- [ ] Scalability: stateless; no vendor SDK outside `adapters/`; heavy work goes to the queue ([rules](../docs/architecture/scalability.md))
- [ ] Security: authorization scoped by tenant and owner, input validated, no secrets, follows [security rules](../docs/architecture/security.md)
- [ ] Database migrations are backward-compatible (expand → migrate → contract)
- [ ] User-facing text in English and Arabic; layout checked right-to-left
- [ ] ADR added for any significant decision
