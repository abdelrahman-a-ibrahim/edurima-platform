# Deploy and roll back

Every deploy is a git commit on `main`. Argo CD (#56, #57) applies what the
values files say within about 3 minutes. There is no `kubectl` or `helm`
step for a deploy or a rollback (#62).

## Staging: automatic

1. Merge a pull request to `main`.
2. The `images` workflow builds, scans and pushes `edurima-api`,
   `edurima-transcoder` and `edurima-web`, tagged with the commit SHA.
3. The `deploy` workflow pins `infra/k8s/values/staging/{api,worker,transcoder,web}.yaml`
   to that SHA and the image digests. It then pushes a commit
   `chore(deploy): staging to <sha>` to `main`.
4. Argo CD syncs `staging-api`, `staging-worker`, `staging-transcoder` and `staging-web`.

To check what runs:

```bash
grep -A3 '^image:' infra/k8s/values/staging/api.yaml
kubectl -n argocd get applications staging-api staging-worker staging-web
```

## Prod: on a version tag

1. Pick a commit on `main` that ran well in staging, usually the SHA in
   `values/staging/api.yaml`.
2. Tag it and push the tag:

   ```bash
   git tag -a v1.2.0 <sha> -m "v1.2.0"
   git push origin v1.2.0
   ```

3. The `deploy` workflow checks that the tag is on `main` and that its
   images exist. It pins `infra/k8s/values/prod/*.yaml` and pushes
   `chore(deploy): prod to v1.2.0`.
4. Argo CD syncs `prod-api`, `prod-worker`, `prod-transcoder` and `prod-web`.

Migrations run as a pre-sync Job of the api chart. Keep them
backward-compatible (expand, then contract), so a rollback of the code
still works with the new schema.

## Rollback

1. Find the deploy commit:

   ```bash
   git log --oneline --grep 'chore(deploy): prod' -5
   ```

2. Revert it and push (or open a pull request, if `main` is protected):

   ```bash
   git revert <deploy-commit>
   git push origin main
   ```

3. Argo CD deploys the previous images.

A rollback does not undo a database migration. If a migration must be
undone, write a new forward migration.

## Emergency: stop automatic sync

If git cannot be fixed fast enough, pause automatic sync. Pause the root
first: its selfHeal would otherwise restore the child's policy at once.

```bash
for app in root prod-api; do
  kubectl -n argocd patch application "$app" --type merge \
    -p '{"spec":{"syncPolicy":{"automated":null}}}'
done
```

Fix git, then resume with `kubectl apply -f infra/argocd/root.yaml`. The
root then restores every child's sync policy from git.

## When the deploy workflow fails

- **"tag ... is not on main"**: the tag points at a branch commit. Delete
  the tag (`git push --delete origin vX.Y.Z`) and tag a commit on `main`.
- **Image not found**: the `images` run for that commit failed or has not
  finished. Fix or rerun it; staging then deploys by itself.
- **Push refused**: branch protection blocks the bot. Add "GitHub Actions"
  to the ruleset's bypass list for `main`.
