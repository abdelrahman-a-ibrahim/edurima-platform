# `organisations` module

> Status: in progress. Organisations and agreements are done (#381); classes and members come with #382.

## Purpose
Schools, universities and companies that bring their own students or staff, and what we agreed with each. An organisation is a customer inside our platform. It is not a tenant.

## Features
- Organisations with a contact person and notes for the admins. They can be archived, never deleted.
- Agreements: which courses, how many seats, from which day to which day.

## Public interface
All endpoints need the admin role, and every change is in the audit log.

| Endpoint | What |
| --- | --- |
| `GET, POST /admin/organisations` | List (`archived`, `before`, `limit`) and add |
| `GET, PUT /admin/organisations/{id}` | One organisation with its agreements; change or archive it |
| `POST /admin/organisations/{id}/agreements` | Write a draft agreement |
| `PUT /admin/agreements/{id}` | Change title, seats, dates, courses or notes, also while it runs |
| `POST /admin/agreements/{id}/activate` | Both sides agreed |
| `POST /admin/agreements/{id}/end` | Stop it now, before its last day. This can't be undone |

## States of an agreement
| State | Meaning | Gives access |
| --- | --- | --- |
| `draft` | Being written | No |
| `upcoming` | Activated, before its first day | No |
| `running` | Activated, today is between the two days (both count, Cairo time) | Yes |
| `finished` | Its last day passed. A later last day opens it again | No |
| `ended` | Stopped early. It can't be changed any more | No |

The state is never stored. `state_of()` works it out from the status and the dates, and `running()` is the same rule for SQL, so no job has to run at midnight.

## Rules
- An active agreement needs at least one course, and all its courses must be published (`courses_missing`, `course_not_published`).
- An organisation with a running or upcoming agreement can't be archived (`agreement_running`).
- A change of an agreement locks its row, so two admins can't overwrite each other halfway.

## Data
| Table | Holds |
| --- | --- |
| `organisations` | Name, type, contact person, notes |
| `agreements` | Title, seats, dates, status, notes (price and payments are written there: we invoice outside the platform) |
| `agreement_courses` | The courses of an agreement |

The contact person is personal data: see `docs/security/privacy.md`.

## Connections
Reads courses through `catalog.service`. Screens: `/admin/organisations` in the web app.

## Tests
`tests/modules/test_organisations.py`
