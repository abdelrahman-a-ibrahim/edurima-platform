# `notifications` module

> Status: email service in place (#109, #110). Calendar invites (#131) and session reminders (#132) come next.

## Purpose
Everything Edurima sends to people: emails today; calendar invites and reminders next. It reacts to other modules' **events**; no module calls it directly, which keeps modules independent.

## Features
- `mailer.py`: `Mailer` port with `SmtpMailer` (Mailpit locally, Brevo in production, any SMTP relay later) and `MemoryMailer` (tests). Multipart text + HTML.
- `render.py`: Jinja2 templates per language (`templates/en`, `templates/ar`), RTL layout for Arabic, autoescaping, strict variables, subjects per language.
- `handlers.py`: jobs `notifications.send_verification_email` `notifications.send_password_reset_email` and `notifications.send_password_changed_email`.
- `notifications.send_own_email` (event `auth.own_email_requested`: the link that makes an account its student's own) and `notifications.send_grown_up` (enqueued by `family`: tells a guardian that the student is 18, #412).
- `notifications.send_new_email` (the link to a new address) and `notifications.send_email_change` (tells the old address that a change was asked for or done, #435).
- `notifications.send_session_reminder` (enqueued by `cohorts`, 24 h and 1 h).
- `notifications.send_schedule_change` (enqueued by `cohorts`, #423): lectures that moved, were cancelled or were added, with the old and new times.
- `notifications.send_refund` (enqueued by `billing` when an admin records a refund, #421): the amount, the transfer reference and the courses that closed.
- `notifications.send_place` (enqueued by `admin`, #434): a free place, or a new group, with the next lectures.
- `notifications.send_group_message` (enqueued by `cohorts`, #433): what an instructor or admin wrote to a group, as plain text.
- `notifications.send_certificate` (enqueued by `certificates` five minutes after a certificate is issued, #432): a link to the page to print. For a child's account it goes to the guardian and names the child.
- `notifications.send_payment_receipt` (enqueued by `billing` when a payment is confirmed; one per order, #114). It doubles as the cohort welcome: it lists the lecture schedule in the cohort's time zone (#110).
- `notifications.send_transfer_address_changed` (enqueued by `billing` for every admin when the InstaPay address or account name changes, #484).
- `notifications.send_instapay_instructions` (enqueued by `billing` at checkout for InstaPay orders: address, exact amount, reference code, hold deadline, link to the order page; one per order, #110).
- `notifications.send_payment_reminder` (enqueued by `billing` some hours before an unpaid order expires; one per order, #445).
- `notifications.send_product_open` (enqueued by cohorts: a product somebody asked about has opened, #454)
- `notifications.send_homework_new`, `notifications.send_homework_answered` (enqueued by `homework`, #456; for a child they go to the guardian) and `notifications.send_homework_waiting` (once a day to each instructor with work to answer).
- `notifications.send_recording_available` (enqueued by cohorts, ten minutes after a lecture's first recording is attached, #455; for a child it goes to the guardian).
- `notifications.send_group_open` (enqueued by `cohorts` when a course has a group open for booking, for people who asked, #371).
- `notifications.send_instructor_invitation`, `notifications.send_instructor_approved` and `notifications.send_instructor_refused` (enqueued by `instructors`, #476, #482). The first two list the next steps and hold the personal link that opens an instructor's account. The reason of a refusal is plain text and is escaped.
- `notifications.send_organisation_invitation` (enqueued by `organisations`, #382). A payload without an address is dropped: accounts made by a school have none.
- `notifications.send_guardian_request` (enqueued by `billing` when a child asks their guardian to buy a place, #374).
- `notifications.send_weekly_report` (enqueued by `reports`: a guardian's summary of their children's last week, on Saturday, #378).
- `notifications.send_waitlist_offer` (enqueued by `cohorts` when a freed seat is held for the next student on a waitlist: course, group, hold deadline in the cohort's time zone, link to book; one per offer, #127).
- `notifications.send_community_activity` (enqueued by `community`: a comment, reply or accepted answer the member has not read after five minutes, #359).
- `notifications.send_group_cancelled` (enqueued by `billing` when an admin cancels a group, one per person, #465). `part` says what the reader had with it: `paid`, `free`, `unpaid`, `waitlist` or `instructor`. The admin's reason is plain text and is escaped. Replies go to support.
- `notifications.send_payment_waiting` (enqueued by `billing` when a student sent a transfer reference or a clean screenshot, once per order) and `notifications.send_team_digest` (enqueued by `reports` each morning), both to the team's inbox (#464). Neither names a student.
- `notifications.send_lead_received` (event `leads.received`: a consulting or training request, sent to the team's inbox with the visitor's address in Reply-To, #32).

### Emails that can wait (#414)
The relay has a daily limit (Brevo's free plan: 300), and a school that invites 500 people would use it up, so nobody would get a receipt or a password link. `MAIL_WAITING_PER_DAY` limits the emails in `CAN_WAIT` (`handlers.py`): invitations, weekly reports, certificates and "now open" emails. The rest of them go back to the queue until the next day (UTC) and go out then, the oldest first. All other emails are never held back. The number is for all tenants together, because they share the relay.

### Templates (#110)
Every template has HTML and plain-text versions in `templates/en` and `templates/ar` and extends the shared `base.html`: an outer framed table (padding on a cell, since Outlook ignores body padding), the logo block on the left in both languages (the round mark `{asset_base}/brand/email-mark.png`, served by the web app from `WEB_BASE_URL`, beside the name and tagline as text; #222, #241), then the content and a footer. Emails go out in each student's chosen language (sign-up asks, Arabic by default), which is what email-delivery guides recommend over two languages in one message. Buttons use the `button()` macro from `templates/macros.html`: the colour sits on a table cell so Outlook desktop shows it. Dates, money and time-zone names are formatted per language in `format.py` (Arabic day and month names, Western digits). A test renders every template in both languages.
- Templates: `verify_email`, `reset_password`, `password_changed`, `new_browser`, `second_step_on`, `second_step_off`, `session_reminder_24h`, `session_reminder_1h`, `schedule_change`, `waitlist_offer`, `group_open`, `guardian_request`, `organisation_invitation`, `weekly_report` (more are added with their features: receipt, InstaPay pending, cohort welcome, reminders, recording available).

## Public interface
None for other modules. Publish an event instead (see [events catalogue](../../../../../../docs/architecture/events.md)).

## Connections
- Subscribes to: `auth.verification_requested`, `auth.password_reset_requested`, `auth.password_changed`, `auth.new_browser`, `auth.own_email_requested`, `auth.new_email_requested`, `auth.email_change_announced`, `auth.second_step_changed`, `leads.received`.
- Depends on: `edurima.core` (queue registry, config); an SMTP relay.
- Runs in: the worker process (`python -m edurima.worker`), never in API requests.

## Data
No tables. Job payloads are redacted by the queue after sending.

## Configuration
| Variable | Default | Meaning |
| --- | --- | --- |
| `MAIL_BACKEND` | `smtp` | `smtp` or `memory` |
| `SMTP_HOST` / `SMTP_PORT` | `localhost` / `1025` | Relay address (Mailpit locally) |
| `SMTP_USERNAME` / `SMTP_PASSWORD` | unset | Relay credentials (sealed secret in production) |
| `SMTP_STARTTLS` | `false` | `true` for Brevo on port 587 |
| `MAIL_FROM` | `Edurima <no-reply@edurima.com>` | Sender |
| `MAIL_WAITING_PER_DAY` | `0` (no limit) | Invitations, weekly reports, certificates and "now open" emails sent in one day (#414); keep it below the relay's daily limit. `200` in production |
| `WEB_BASE_URL` | `http://localhost:3000` | Used to build links |

## How to test
`uv run pytest tests/test_notifications.py`. Locally, `make dev` and open Mailpit at http://localhost:8025 to see real rendered emails.

### Design and review (#224)
`base.html` is a 960px card outlined by one thin line (`#cfd8e6`), with the footer links inside it. The card is the whole email: nothing is painted behind it, so the mail app's own background shows. Gmail on Android darkens the card in dark mode, so the logo block is the mark on a white circle (the same as the social profile pictures) with the name and tagline as text, which Gmail recolours. Gmail also inverts some small images: without margins the mark turned black up to 64px wide, so `/brand/email-mark.png` is 90x88 with transparent margins around the 56px circle (68x66 and 42px on phones). Keep those margins if the image is redrawn. Text uses each device's system font, with semi-bold (medium on phones) for highlighted words. The card has a light brand-blue hero (`#dbe7ff`) over a white body, like the website. The hero has the logo block on the left, a `headline` block each template fills, and the cubes image (`/brand/email-blocks.png`). A small `<style>` only tunes phones (600px and below): the card uses the full width of the screen, the logo block is smaller, the cubes are hidden so the headline gets the full width, and `facts()` labels sit above their values. The layout works without it. Course and lecture titles stay in English in both languages. Reminders take `starts_at` (UTC ISO) and write the date in the student's language. Every time shows its GMT offset ("8:00 م بتوقيت القاهرة (GMT+2)"), because students live in several countries. Emails name the course, the group and the group's start date with the `facts()` macro. The 1-hour reminder states the real time left when a student is enrolled late.

Review every email locally: `SMTP_HOST=localhost SMTP_PORT=1025 uv run python scripts/preview_emails.py`, then open Mailpit. It runs the real handlers and refuses non-local SMTP.

## Emails that were sent or failed (#488)
`sent.py` reads the job queue, so nothing new is stored but the address (`jobs.recipient`). Sent means that the relay accepted the email; a mailbox that refuses it later isn't seen here.

| Endpoint | What |
| --- | --- |
| `GET /admin/people/{id}` (`admin`) | `emails`: the last 20 to the person's address: kind, state, time |
| `GET /admin/emails/failed` | Failed after every try, to anybody |
| `POST /admin/emails/retry` | Send up to 100 of them again; audited as `email.retry` |

- Content, links and error texts are never returned. The error is in the worker's log.
- `LASTS` names the emails with a link or a moment that passes. After that time they can't be sent again: the person asks for a new one.
- The rows go after `RETENTION_QUEUE_DAYS`, or at once with the account. The team's morning email counts the failures of the last day.
- A new email job needs a name in `adminEmails.kinds` of both dictionaries; a test checks it.

## The team's inbox (#474)
An admin sets the address and the language of the team's own emails in the admin panel, under Settings. No server setting is involved.

| Endpoint | What |
| --- | --- |
| `GET /admin/team-inbox` | What is set; `email` is null while nothing is |
| `PUT /admin/team-inbox` | Set or change it (10 an hour per admin). The address gets a first email at once, so a typing mistake shows |
| `DELETE /admin/team-inbox` | Stop the emails; everything still shows in the admin panel |

- `team.py` holds the rules and `team_inboxes` one row per tenant. Changes are in the audit log.
- The jobs read it for every email, so a change counts from the next one on, without a restart.
- Without an inbox the jobs send nothing and don't fail. The admin overview and `edurima.preflight` say that it is missing.
