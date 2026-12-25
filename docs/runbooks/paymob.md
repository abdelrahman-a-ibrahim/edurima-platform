# Turn on Paymob (cards and wallets, #17)

The code is built and tested against a simulation of Paymob. It stays off until the API has a merchant account (#18). Keys are passwords: never in chat, never in git.

## 1. Collect from the Paymob dashboard (test mode first)

| Value                         | Variable                                          |
| ----------------------------- | ------------------------------------------------- |
| Secret key                    | `PAYMOB_SECRET_KEY`                               |
| Public key                    | `PAYMOB_PUBLIC_KEY`                               |
| HMAC secret | `PAYMOB_HMAC_SECRET` |
| API key | `PAYMOB_API_KEY` |
| Integration ids: card, wallet | `PAYMOB_INTEGRATION_IDS`, for example `[123,456]` |

Keys and integration ids of one mode go together: test with test, live with live. The addresses are the same for both.

## 2. Give them to the API

- **Local:** in `.env`, then `docker compose up -d api worker`.
- **Cluster:** in the sealed Secret `edurima-api` of the environment (`infra/k8s/platform/sealed-secrets/README.md`), then restart the API and the worker. Staging gets test keys, production live keys; production refuses to start with a test key.

## 3. Check in test mode, before any live key

These come from Paymob's documentation and were not tried against a real account yet:

- [ ] The payment page opens with the right amount, in Arabic and English.
- [ ] A phone number of `NA` is accepted for students who gave none (`billing_data.phone_number` is required by Paymob).
- [ ] After a declined card, the same page lets the student try again.
- [ ] The webhook reaches `/webhooks/paymob`, answers 200, and the order becomes paid within seconds. This proves our signature check. Watch `webhook_rejected_total{source="paymob"}`.
- [ ] Paymob's order id in the webhook (`obj.order.id`) is the `intention_order_id` we saved. Orders are matched by it.
- [ ] A lost webhook: set a wrong `PAYMOB_NOTIFICATION_URL`, pay, and the order becomes paid within 30 minutes (`payment_webhook_was_lost` in the worker's log). This also proves the inquiry request, which we know only from secondary sources.
- [ ] With a declined payment and then a paid one on the same order, the inquiry answers with the paid one.
- [ ] After paying, the student returns to the order page with `success=true` in the address.
- [ ] Find out in which unit Paymob's `expiration` is written, then send the seat hold (15 minutes) so the page closes with the seat. It is not sent today.

Test cards are in Paymob's documentation (_Need help > FAQ > Test credentials_).

Paymob can't reach `localhost`. To try the webhook, test on staging.

## 4. Show it to students

Set `paymob: "available"` in `apps/web/src/config/features.ts`.

## Turn it off

Set the flag back to `"soon"`, then remove the keys. Orders already paid are not affected.
