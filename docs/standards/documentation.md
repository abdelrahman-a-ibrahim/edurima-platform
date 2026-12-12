# Documentation standard

Code in this repository must be understandable by someone reading it for the first time, without asking anyone. A pull request that adds or changes code without the matching documentation is not done.

## 1. A README in every module

Every module (each folder under `apps/api/src/edurima/modules/`, each feature folder in `apps/web`, each infra component) has a `README.md` with these sections:

```markdown
# <Module name>

## Purpose
One paragraph: what this module is responsible for, and what it is NOT responsible for.

## Features
- Bullet list of what it does today.

## Public interface
What other code may use: service functions/classes, HTTP endpoints, React components, Helm values.

## Connections
- Depends on: <modules/services it calls, and why>
- Used by: <modules that call it>
- Events published / consumed: <name → meaning>
- External services: <provider, through which adapter>
(add a small mermaid diagram when there are more than three connections)

## Data
Tables this module owns, and their key columns.

## Configuration
Environment variables it reads, with defaults.

## How to test
Commands and what the tests cover.
```

## 2. Comments in the code

- **Every file** starts with a short header comment or docstring: what the file contains and where it fits.
- **Every class, function and React component** has a docstring/JSDoc: what it does, its parameters, what it returns, the errors it raises.
- **Every logical block** inside a function (validation, a DB query, an external call, a branch of business rules) gets a comment **above it** explaining *what* the block does and *why*, especially business rules (for example, why seats are held for 15 minutes).
- Comments explain intent and reasons. They don't just restate the syntax.
- Python: Google-style docstrings. TypeScript: JSDoc/TSDoc.
- Infrastructure (Terraform, Helm, Kubernetes YAML): a comment above every resource explaining what it is for.

## 3. Architecture decisions

Every significant choice (a library, a provider, a pattern, a scale move) gets an ADR in `docs/adr/NNNN-title.md`: context, decision, alternatives considered, consequences.

## 4. Keep it current

- Docs change in the **same pull request** as the code they describe.
- The PR template has a documentation checklist; reviewers check it.
