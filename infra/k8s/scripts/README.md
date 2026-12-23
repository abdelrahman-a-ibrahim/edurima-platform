# infra/k8s/scripts

Helpers that CI runs against the Kubernetes files.

| Script | Used by | What it does |
| ------ | ------- | ------------ |
| `set-image.py <values.yaml> <sha> <digest>` | `.github/workflows/deploy.yml` (#62) | Pins the `image:` block of one values file to a commit SHA and image digest. It keeps comments and layout, prints `changed` or `unchanged`, and refuses anything that is not a full SHA or a `sha256:` digest. |

## Tests

`tests/set-image-test.sh` runs the script on copies of every values file.
It checks idempotence and the refusals, and that the chart renders
`repository:sha@digest`. CI runs it in the `chart` job of
`.github/workflows/infra.yml`.

Deploys and rollbacks themselves: [`docs/runbooks/deploy-and-rollback.md`](../../../docs/runbooks/deploy-and-rollback.md).
