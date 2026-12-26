# Runbook: going live (15 January 2027)

Work through this from top to bottom. A step is done when its check passes, not when the work feels finished. Sign-off is on **14 January**; on the 15th nothing changes except the switch in step 6.

People: one person does the steps, and writes the time next to each. Anything unusual goes into the notes, even when it solved itself.

## 1. Decisions and accounts (by 5 January)
These wait for other companies, so they come first. Nothing here can be hurried on the last day.

- [ ] Hosting is chosen and running (#2, #50)
- [ ] `edurima.com` DNS is on Cloudflare (#42), records exist for `www`, `api` and `meet` (#51)
- [ ] Brevo is set up with SPF, DKIM and DMARC, and a test email reaches Gmail **and** Outlook inboxes, not spam (#108)
- [ ] Private storage bucket exists (R2), without public access
- [ ] Paymob is approved and tested ([paymob.md](paymob.md)), **or** the decision is written here to open with InstaPay only
- [ ] A lawyer has read the terms, the refund rules and the privacy page
- [ ] The first group has its final price, dates, seats and early price with its last day in the admin panel (#26)

## 2. Production settings (by 10 January)
- [ ] The InstaPay address and the account name are set in the admin panel, under Settings, and the address is **ours**. Without it production refuses InstaPay orders. Send a small amount to it from another phone and see it arrive
- [ ] `STORAGE_ORIGIN` in `infra/k8s/values/prod/web.yaml` is the bucket's address. Without it browsers refuse to play recordings
- [ ] The team's email is set in the admin panel, under Settings, and its test email arrived: without it nobody hears about payments to confirm, requests or questions
- [ ] The Secret `edurima-api` is sealed for `prod` with new values, none copied from staging ([sealed-secrets](../../infra/k8s/platform/sealed-secrets/README.md))
- [ ] The backup of the sealed-secrets keys is in the password manager

## 3. Deploy (by 12 January)
- [ ] The commit ran in staging for a day without alerts
- [ ] Tag it ([deploy-and-rollback.md](deploy-and-rollback.md)); every `prod-*` application in Argo CD is Synced and Healthy
- [ ] Practise one rollback and go forward again, **before** there are students. Note how long it took
- [ ] The owner's admin account exists and has two-step login; its recovery codes are in the password manager

## 4. Automatic checks (12 January, and again on the 14th)
From inside, with the real settings and services:

```bash
kubectl -n prod exec deploy/api -- python -m edurima.preflight
```

From any computer, as the public sees it:

```bash
cd apps/api && uv run python -m edurima.preflight --outside
```

- [ ] Both end with `Nothing failed.`
- [ ] Every `WARN` line is something we chose

They store and delete one small test file, send no email and change nothing else.

| Line | What to do |
| --- | --- |
| `the role ignores row-level security` | The API uses the superuser. Stop: use the role from the CNPG `app` Secret ([cloudnative-pg](../../infra/k8s/platform/cloudnative-pg/README.md)) |
| `THE BUCKET IS PUBLIC` | Turn public access off at the provider now, then look at who read what |
| `job(s) wait for over 5 minutes` | The worker is not running: `kubectl -n prod logs deploy/worker` |
| `no answer (...)` | The service named on the line can't be reached. Check its address in the settings, then its pod |

## 5. Checks a program can't do (by 14 January)
Backups:
- [ ] A backup from the last 24 hours exists, off the server (#64)
- [ ] It was restored once into an empty database and the numbers match (#65)
- [ ] **If there is no backup yet, do not sell.** One broken disk would lose every order

Alerts:
- [ ] Stop the API in staging: the Telegram message arrives. Start it: the "resolved" message arrives

One real student, on a phone with mobile data, in Arabic:
- [ ] Sign up, confirm the email, and buy a seat with real money by each payment method that is on
- [ ] The confirmation email arrives; the seat count goes down by one
- [ ] Join a test lecture together with a computer on another network: sound and picture in both directions ([live-session.md](live-session.md))
- [ ] Send the money back in the bank app, then record it under Admin → Orders → Paid → "Record a refund"; the course closes for that student and the seat count goes down

Phone and tablet:
- [ ] The home, course and checkout pages on a real iPhone and a real Android phone

Load:
- [ ] A one-hour lecture with 10 to 20 participants on the real server (#302), and the seat limit is set from the result

## 6. Go or no-go (14 January, evening)
**Go** only when steps 1 to 5 are complete, or a gap is written here with the reason it is acceptable. Backups, the InstaPay address, and one successful real purchase have no acceptable gap.

Signed off by: ______ at ______. Version: ______.

On the 15th:
- [ ] Run both automatic checks once more
- [ ] Press "Publish (open booking)" on the group in the admin panel, and point the button on edurima.com to its page (#25)
- [ ] Buy nothing yourself now; watch the first real order from start to end

## 7. The first two days
- Look at Grafana, the orders and the waiting payment proofs at 09:00, 13:00, 17:00 and 21:00.
- Deploy only fixes for things that stop students from paying or learning.
- **Something is broken for students:** roll back first, look for the reason after ([deploy-and-rollback.md](deploy-and-rollback.md)). A rollback does not undo a database migration.
- **Payments are broken:** press "Mark as running" on the group, which stops new orders (a group with students can't go back to draft). Open orders stay, and can be confirmed by hand in the admin panel.
- **Anything about data or accounts:** [incident-response.md](incident-response.md).
