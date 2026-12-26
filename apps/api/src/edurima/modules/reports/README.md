# `reports` module

> Status: done (#378).

## Purpose
How one student is doing, for the person responsible for them. It owns no learning data: it reads from the modules that do.

## Features
- A guardian opens a child's progress: the next lecture, attendance of each lecture, recorded lessons, exercises and points.
- A weekly email with the last week of every child, on Saturday from 10:00 in Cairo. The guardian can switch it off.

## Public interface
| Endpoint | Who | What |
| --- | --- | --- |
| `GET /family/children/{id}/progress` | Guardian | The child's progress |
| `GET, PUT /family/weekly-email` | The caller | Whether they get the weekly email (on by default) |

`service.report_of()` builds the report of any student. **It does not check who is asking: the caller must.** Somebody else's child is always `404`.

## Attendance
| State | Meaning |
| --- | --- |
| `coming`, `open` | Not joinable yet, or joinable now |
| `attended` | Over, and the student joined; `minutes` says for how long |
| `missed` | Took place, and the student never joined |
| `cancelled` | Cancelled |
| `unknown` | The time passed, but nobody started the lecture on the platform. It is not counted as an absence |

Lectures that were over before the student got their place are left out. The rules are in `cohorts/attendance.py` (`lectures_of`).

## What a guardian does not see
Other students, their number, the questions and answers of an exercise, and links to live rooms.

## The weekly email
1. The periodic task `reports.queue_weekly_emails` marks each guardian as handled for the week and queues `reports.weekly_email`. A worker that was down catches up until Monday 00:00.
2. That job collects the seven days before Saturday and queues `notifications.send_weekly_report`.

A child with no news and no planned lecture is left out. Without any child to report, no email is sent. Children whose account is stopped are not reported.

## The team's morning email
`team.py` (#464). Between 9:00 and 12:00 in Cairo, `reports.queue_team_digest` queues one email to the team's inbox with the number of payments to confirm, orders that expired after a transfer was sent (last 7 days), paid places in cancelled groups (#465), new requests and questions, reviews to read and reported community content. Nothing waits: no email.

## Connections
- Depends on: `auth`, `billing`, `catalog`, `cohorts`, `community`, `exercises`, `leads`, `learning`, `points`, `reviews`.
- Used by: the web pages `/family` and `/family/[childId]`.

## Data
`weekly_emails`: one row per guardian with the choice and the last week handled. It is exported and erased with the account.

## How to test
`uv run pytest tests/modules/test_reports.py` with `DATABASE_URL` pointing at a disposable database.
