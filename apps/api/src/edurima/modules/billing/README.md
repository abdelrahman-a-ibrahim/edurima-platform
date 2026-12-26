# `billing` module

> Status: billing core, InstaPay and the admin payments queue are done (#96-#100, #105, #107), for groups and recorded courses (#30). Paymob (#17) is built and waits for the merchant account. Coming: Paddle (#31).

## Purpose
Everything about money: what something costs, holding a seat while the student pays, confirming payment, and granting access once paid. Prices are always computed on the server.

## Features
| Feature | How it works |
| --- | --- |
| Provider port (#96) | `ports.PaymentProvider`: `create_checkout` returns a redirect URL or instructions plus a provider reference. Adapters live in `providers/`, selected by `providers/registry.py`. |
| InstaPay (#105) | Zero fees. Instructions show the InstaPay address, the exact amount and a unique code like `EDU-7K3M9Q`; the student submits their transfer reference; an admin confirms. Holds the seat for the hours an admin set (48 by default). |
| Paymob (#101) | Cards, Meeza and wallets on Paymob's own page (`adapters/paymob.py`). Off until its keys are set. Checkout only holds the seat (15 min); `POST /orders/{id}/pay` then creates the payment and returns the page, so a slow gateway never keeps seats locked. The page is saved in `orders.checkout_url`: asking again returns the same one. If Paymob is down the order stays and the student can retry (`payment_unavailable`). |
| Paymob webhook (#102) | `POST /webhooks/paymob` checks the HMAC-SHA512 signature (401 and an alert when wrong), queues the result and answers at once. `settlement.settle` applies it in the worker. The same payment twice enrolls once (job dedupe key, order lock, `provider_payment_id`). Orders are found by Paymob's order id only: our own id in the callback is **not signed**. The amount must be exactly the order's. Money that can't be matched or delivered raises `PaymentNeedsAttention`; nobody is refunded automatically. |
| Lost webhooks (#103) | Every 5 minutes, unpaid Paymob orders older than 15 minutes are asked about at Paymob, one job each (`reconciliation.py`), and the answer is applied like a webhook. Every 10 minutes for the first 2 hours, then every 2 hours, for 2 days. A paid order whose webhook was lost is settled within 30 minutes. If Paymob can't be asked, the job is retried and then raises `JobsGivenUp`. |
| Cancel | `POST /orders/{id}/cancel` ends the student's own unpaid order at once (it becomes `expired`) and releases its seats, e.g. to pay in another way. Refused with `payment_started` after a transfer reference, a screenshot or an opened payment page: money may be on its way. |
| A guardian buys (#374) | `student_id` in `POST /checkout` is the caller's child: the place goes to them (`Order.learner_id`), the order, its emails and its payment stay with the payer. Who may take which course is decided by `family/places.py`; a refusal is `not_eligible` with a reason. `GET /checkout/students` lists the possible students for the page; it takes `cohort_id`, or `course_id` for a recorded course (#403). `POST /checkout/ask-guardian` takes the same and emails the guardian of a child's account a link to buy, once a day for each item. A student and their guardian can't both hold an order for the same place. |
| Cancel a group (#465) | `POST /admin/cohorts/{id}/cancel` `{reason}` ends a live group with everything attached to it; `GET /admin/cohorts/{id}/cancellation` shows whom it concerns before, and what is left to return after: see below. |
| State machine (#97) | `pending → paid / failed / expired`, `paid → refunded`, plus `expired → paid` for late payments. Transitions are idempotent (`state.py`). |
| Checkout (#98) | Requires `Idempotency-Key`. Refuses if already enrolled; reuses a live pending order; computes the price from the database (`items.py`: cohort override, else course; a recorded course has one price); applies a coupon; reserves the seat atomically; creates the pending order. |
| Coupons (#99) | Percent or fixed, start and expiry, total uses, per-user limit, optional item restriction, case-insensitive codes; each failure has a precise `reason`. Total and per-user limits count paid orders plus unpaid orders still holding the coupon, under a row lock, so two buyers can't take its last use (#122). `used_count` goes up when paid; a late payment on a coupon used up meanwhile still enrolls and logs `coupon_over_limit_late_payment`. |
| Payment screenshot (#152) | Optional image of the InstaPay transfer (`proofs.py`). The browser uploads it straight to private storage with a URL signed for its exact type and size; a job then checks the real file type and scans it. Only a `clean` file can be opened, by an admin, with a link that works for 5 minutes. A bad file is deleted and the student is asked for another. Deleted after 90 days, and at once when the student deletes their account. |
| Paid → enrolled (#100) | `mark_paid` in one transaction: order paid, enrollment granted (idempotent), coupon use counted, `billing.order_paid` published. Late payments re-take a seat if one is free. |
| Sales report (#436) | `GET /admin/sales?from=&to=` sums what was paid, refunded and kept per month and per course; `GET /admin/sales.csv` is the file for the accountant: see below. |
| Refunds (#421) | `POST /admin/orders/{id}/refund` records money an admin **already sent back** (bank app or provider dashboard) and closes the chosen courses: see below. |
| Telling the team (#464) | The first transfer reference, or a screenshot that passed the scan, queues one email per order to the team's inbox. It holds the order number, the course and the amount, and nothing about the student. |
| Expiry | Periodic task (every 60 s, one worker at a time via an advisory lock) expires unpaid holds and releases their seats. A hold never outlives booking: it ends when booking closes (an hour before the first lecture), with at least 30 minutes to pay. |
| Admin queue (#107) | `GET /admin/orders?status=pending` and `POST /admin/orders/{id}/mark-paid` (admin role). |

## Public interface
HTTP: `POST /checkout`, `GET /me/orders` (My payments: the orders the caller pays, newest first, #444), `GET /orders/{id}` (with the refunds, for the receipt), `POST /orders/{id}/pay`, `POST /orders/{id}/payment-reference`, `GET /admin/orders`, `POST /admin/orders/{id}/mark-paid`. No Python interface for other modules yet; other modules react to `billing.order_paid`. `GET /admin/orders` rows include the student's name and email, the item and the short `order_number` (batched lookups, #114). Confirming a payment queues the receipt email (`notifications.send_payment_receipt`, dedupe key `receipt:{order_id}`, so one per order) in the same transaction, and logs the admin's id. Order responses include `item` (cohort slug and name, course title) so the web order pages can show what was bought without a second call (#104).

## Connections
- **Calls:** `admin.service` (audit log of payment confirmations and coupon changes, #153), `cohorts.service` (get cohort, reserve and release seats), `catalog.service` (course prices), `learning.service` (enrollment checks and grants), `auth.service` (buyer contact), `auth.deps` (login, roles).
- **Publishes:** `billing.order_paid` (see the [events catalogue](../../../../../../docs/architecture/events.md)).
- **Runs in the worker:** `billing.expire_stale_orders`, `billing.remind_unpaid_orders` (one email before an unpaid order expires; none when the payer sent a transfer reference or a screenshot, #445), `billing.queue_payment_checks`, `billing.settle_payment`, `billing.check_payment` and `billing.sample_order_metrics` (periodic; the last sets `billing_orders` and `billing_orders_awaiting_review` for the dashboards, #118).

## Data
Personal data (#159): `privacy.py` exports the user's orders for `GET /me/export`. Orders and payments are kept after account deletion for tax law; the user row they point to is anonymised.

`order_items` (#326): what a series order contains, written once at checkout. Orders of a single item have no rows.

`orders` (amounts in minor units, provider reference unique per provider, idempotency key unique per user, seat-hold `expires_at`, `customer_reference`), `order_refunds` (#421) and `coupons`. See the data-model constraints in `models.py`.

## Configuration
| Variable | Default | Meaning |
| --- | --- | --- |
| `PAYMENT_PROOF_MAX_BYTES` | `8388608` | Largest screenshot accepted (8 MB) |
| `PAYMENT_PROOF_RETENTION_DAYS` | `90` | Screenshots are deleted after this many days |
| `PAYMOB_SECRET_KEY`, `PAYMOB_PUBLIC_KEY`, `PAYMOB_HMAC_SECRET`, `PAYMOB_API_KEY`, `PAYMOB_INTEGRATION_IDS` | empty | The Paymob account; Paymob is off while any is missing. Ids are JSON: `[123,456]`. Production refuses test keys |
| `PAYMOB_NOTIFICATION_URL` | local address | Our webhook, called by Paymob after a payment (#102) |
| `PAYMOB_API_URL`, `PAYMOB_CHECKOUT_URL` | Egypt | Paymob's addresses, the same for test and live |
| `CARD_HOLD_MINUTES` | `15` | Seat hold for card payments (Paymob) |

InstaPay has no server settings: see the next section.

## InstaPay settings (#484)
An admin sets them under Settings (`GET/PUT /admin/transfer-settings`, `transfers.py`), and they count at once.

| Setting | Until it is set | Meaning |
| --- | --- | --- |
| Address, account name | none | Where students send the money, and the name their bank app shows. Production refuses InstaPay orders without an address; elsewhere an example stands in |
| Hours a place is held | 48 (2 to 168) | Counts for new orders |
| Hours before the end for the reminder | 12 | One email to whoever hasn't paid (#445); `0`: none. At most half of the hold, or it would follow the first email at once |

- An order page always shows the address that counts **now**. The email about paying keeps the one it was sent with, so keep an old address open for as long as a place is held.
- Another address or name is emailed to **every** admin and is in the audit log: whoever takes over one admin account could otherwise collect the students' money unnoticed.
- `transfer_settings` holds one row per tenant.

## How to test
`uv run pytest tests/modules/test_billing.py`: server-side pricing, idempotent retries, coupons, admin confirmation (once), sold-out holds, expiry and late payment, coupon limits with unpaid holds and late payments, booking closing time, privacy of orders, free orders, and periodic tasks running on one worker at a time.

`uv run pytest tests/modules/test_paymob.py`: the request to Paymob, one payment page per order, signatures, replays, repeated webhooks, and payments that need a person. Paymob is simulated.

## Coupons admin (#115)
`GET/POST /admin/coupons`, `PATCH /admin/coupons/{id}` (`coupons_admin.py`). Percent 1-100 without currency; fixed > 0 with EGP/USD; end after start; codes unique per tenant, case-insensitive. Coupons are never deleted (switch off with `is_active: false`). Once used, `code`, `kind`, `value` and `currency` are locked (`coupon_in_use`), and `max_uses` can't go below `used_count`. Admin writes are logged with the admin's id.

## Recorded courses (#30)
`POST /checkout` takes `cohort_id` or `course_id`, exactly one. `items.py` holds everything that differs between the two: the price, seats (recorded courses have none), enrollment, and names for pages and emails. A recorded course can be bought when it is published and has at least one lesson. Orders, coupons, InstaPay and expiry are the same for both.

## Sales report (#436)
`sales.py` and `sales_router.py`, for admins, at most 366 days at a time.

- **Days** are Cairo days. A payment counts on the day it was confirmed (`paid_at`), a refund on the day it was recorded, so a month can be below zero.
- **Currencies** are never added together: every total, month and course has one line per currency.
- **Courses:** all groups of a course are one line. A series is its own line, because its one price can't be divided over its courses.
- **What isn't a sale:** free places, unpaid orders, and refunds of 0 (a course that closed without money going back).
- **The file** has one row per payment and per refund, with the refund in its own column and no email addresses. Cells that start like a formula are neutralised (`core/spreadsheet.py`). Every download is in the audit log (`sales.export`).

## A price that changes while the page is open (#485)
`POST /checkout` takes `seen_minor`: the price the page showed, before any coupon. It is **never** used as the price. When it differs from the price now (an early price ended, an admin changed it), nothing is held and the answer is `price_changed`; the page then shows the new price. An order keeps the price it was made with until it expires, and a coupon takes its discount off the early price.

## Cancelling a group (#465)

`cancellations.py` and `cancel_router.py`, admins only, audited as `cohort.cancel`. One transaction:

1. The group becomes `cancelled` with the admin's reason, and its lectures to come are cancelled (`cohorts.admin.cancel`). Refused while a lecture is live (`lecture_live`) and after completion (`group_over`). It can't be undone.
2. The waitlist ends and nobody is offered a seat.
3. Unpaid orders with this group expire, series included, and release every seat they held. Money that arrives later needs a person, like any late payment.
4. Each person gets one email (`notifications.send_group_cancelled`), about the most important thing they had with the group: a paid or free place, an unpaid order, the waitlist, or teaching it. The guardian reads for a child. Repeating the request sends nothing.

No money moves. `list_to_return` lists the paid places whose order still has money left, until the refund is recorded or the student is moved to another group; the team's morning email counts them. Ended orders with a transfer that nobody confirmed are listed apart (`sent`), because only the bank app knows whether the money arrived.

Locks are taken in the order the rest of billing uses: orders, then groups by id.

## Refunds (#421)
`refunds.record_refund` writes one `order_refunds` row in the same transaction as everything that follows from it. It never moves money.

- **Money:** `orders.refunded_minor` is the sum of the order's refunds. The order is locked and a database constraint keeps the sum within what was paid. `Idempotency-Key` makes a repeated click harmless.
- **Access:** only the enrollment made by this order ends (`refunded`). The same course from another order or through a class stays open.
- **Seats:** each returned group frees one seat, offered first to whoever is waiting.
- **Status:** the order becomes `refunded` when every course in it was returned, whatever the amount. Until then it stays `paid`, so a series can be returned in part. The rest of the money can still be sent back after that.
- **Money only:** no course chosen, for example for a lecture that wasn't delivered. The student keeps the course.
- **After:** the payer gets one email (`notifications.send_refund`), and the audit log gets `order.refund`.
- **Coupons:** a refunded order doesn't count towards the student's own limit, but `used_count` stays, so an early-bird code doesn't come back to life.
- **Not here:** a payment that arrived twice, or for an order that expired. No order of ours holds that money, so send it back at the bank or provider only.

Tests: `uv run pytest tests/modules/test_refunds.py`.

## Asking for a refund (#487)
A student asks from the page of a paid order. Nothing here moves money, and nothing is decided by itself.

- **Policy:** `refund_policy.verdict` applies the public text at `/legal/refunds` to the order: for each course the rule, the last moment and whether it is inside, and the money the policy promises. Change the text and the rules together. A student who was moved is judged by the group they are in now; a cancelled group is always inside. For part of a series it is what was paid minus the single price now of the courses that stay.
- **Request:** `refund_requests.py`, one open request per order. It keeps the policy as it was when the student asked, so waiting for us never costs them their window.
- **Answer:** `record_refund` answers it, or an admin declines with a reason (`notifications.send_refund_declined`, audited as `order.refund_declined` without the texts). The student can take it back, and can ask again after an answer.
- **Finding them:** `GET /admin/orders?refund_requested=true`, longest waiting first, and the team's morning email.

| Endpoint | Who | What |
| --- | --- | --- |
| `GET /orders/{id}/refund-request` | Payer | The policy for this order and the last request |
| `POST`, `DELETE /orders/{id}/refund-request` | Payer | Ask (10 a day), take it back |
| `POST /admin/orders/{id}/refund-request/decline` | Admin | Say no, with a reason |

Tests: `uv run pytest tests/modules/test_refund_requests.py`.

## Series (#326)
`POST /checkout` also takes `series_id` with `cohort_ids`: the chosen group of each live course and workshop. `items.plan` turns any order into **lines** (seats and recorded courses), and every step works on the lines.

- **Price:** the price of the series, from the database. A coupon can be limited to a series.
- **Seats:** all chosen groups are held in one transaction, always in the same order, so two buyers can't block each other. If one group is full, nothing is held.
- **Contents:** courses the student already has are left out. The lines are saved in `order_items`, so a series that changes later doesn't change old orders.
- **Late payment:** takes every seat again, or changes nothing and answers `sold_out` to the admin who confirms it.
- **Overlap:** a student can't have two unpaid orders for the same course, one alone and one inside a series, or in two series (`unpaid_order`), even when the groups differ.

### Reduced price for owners of some courses (#327)
A student who already has some courses of a series pays its price minus what they paid for those courses, never below zero. `GET /me/series/{id}/quote` shows it before checkout; checkout computes it again and stores it in `orders.credit_minor`.

- Only paid orders of a single group or recorded course count, in the same currency. Refunded orders and free or manual enrollments take nothing off.
- **Order of reductions:** first what was paid before, then the coupon on what is left.
- Nothing left to pay: the missing courses open at once.
- A student who has every course can't buy the series (`already_enrolled`). A student who bought the series before can't buy it again when a course is added later (`series_bought`); the new course is sold on its own.
