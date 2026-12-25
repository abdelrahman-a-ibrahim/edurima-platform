# `leads` module

> Status: done (#32, #380).

## Purpose
Requests from the pages for schools, universities and companies (`/institutions`), and questions from the help page (`/help`, #446). The visitor needs no account.

| For | Kinds |
| --- | --- |
| Schools and universities | `platform_access`, `curriculum`, `teacher_training` |
| Companies | `team_training`, `platform_access`, `consultation`, `infra_review` |
| Anybody, from the help page | `question` |

The API accepts any kind from any organisation; the page decides what it offers.

## Features
- Public form with a trap field for bots and 5 requests an hour per IP address.
- One email to the team per request. "Reply" in the mail app answers the person who asked.
- Admin list by status (`new`, `contacted`, `closed`). Every status change is in the audit log.
- Requests are deleted after `RETENTION_LEADS_DAYS`.

## Public interface
| Endpoint | Who | What |
| --- | --- | --- |
| `POST /leads` | Anyone | Send a request. A bot that fills the trap gets the same `202` answer, and nothing is stored |
| `GET /admin/leads?status=&source=&before=&limit=` | Admin | One status, newest first; `source` keeps only `organisations` or only `questions`; `before` is the last id of the previous page |
| `PATCH /admin/leads/{id}` | Admin | Change the status |

## Connections
- Publishes: `leads.received` ([events catalogue](../../../../../../docs/architecture/events.md)); `notifications` sends the team email.
- Depends on: `edurima.core`, `auth` (roles, rate limit, the user's email), `admin` (audit log).

## Data
`leads`: contact details, the kind of organisation, number of students and grades, the message, language and status, with `tenant_id`. Personal data (#159): `privacy.py` exports and erases the requests sent with the account's email address. That is safe because nobody can log in before proving the address is theirs.

## Configuration
| Variable | Default | Meaning |
| --- | --- | --- |
| `TEAM_EMAIL` | unset | Inbox that receives new requests (read by the worker). Unset: no email, requests are only in the admin panel |
| `TEAM_LOCALE` | `ar` | Language of that email |
| `RETENTION_LEADS_DAYS` | `365` | Days to keep requests |

## How to test
`uv run pytest tests/modules/test_leads.py` with `DATABASE_URL` pointing at a disposable database.
