# `organisations` module

> Status: in progress. Organisations and agreements (#381) and their classes and people (#382) are done; members open the courses with #383.

## Purpose
Schools, universities and companies that bring their own students or staff, and what we agreed with each. An organisation is a customer inside our platform. It is not a tenant.

## Features
- Organisations with a contact person and notes for the admins. They can be archived, never deleted.
- Agreements: which courses, how many seats, from which day to which day.

- Classes: which of the agreed courses each one studies, its teachers and its students.
- Joining by email invitation. For a young student the guardian can be invited, and chooses the child.
- Accounts a school makes for students without an email, with passwords shown once.

## Who may do what
| Who | What |
| --- | --- |
| Our admins | Everything. What they change is in the audit log |
| Manager | Everything inside their own organisation, except the agreements |
| Teacher | Sees their own classes; gives a new password to a student of theirs whose account the school made |
| Student | Nothing here: they learn |

Managers and teachers have ordinary accounts (`users.role` is `student`). `permissions.py` decides on every request, and answers `404` to anybody who doesn't belong.

## Public interface
| Endpoint | Who | What |
| --- | --- | --- |
| `GET /me/organisations` | The caller | Where they manage or teach |
| `GET /me/invitations`, `POST .../{id}/accept`, `DELETE .../{id}` | The caller | Invitations to their own confirmed email |
| `GET /organisations/{id}` | Staff | Agreements with seats, classes, people (a teacher: own classes only) |
| `POST /organisations/{id}/classes`, `PUT, DELETE /classes/{id}` | Manager | Classes; only an empty one can be deleted |
| `GET /classes/{id}` | Its teachers, managers | A class with its people |
| `POST /organisations/{id}/invitations`, `DELETE .../{id}` | Manager | Invite by email, take back |
| `POST /classes/{id}/accounts` | Manager of a school | Up to 50 accounts, all or none |
| `POST /classes/{id}/members`, `DELETE .../{member}` | Manager | Put members in a class, take them out |
| `DELETE /organisations/{id}/members/{member}` | Manager | Take out of the organisation |
| `POST /organisations/{id}/members/{member}/password` | Manager, the student's teacher | A new password for a school's account |

The admin endpoints need the admin role, and every change is in the audit log.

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

## Seats
A student of an agreement takes one seat, however many classes they are in. An invitation of a student that waits for an answer holds one too, so accepting never fails for lack of room. Whatever adds a student locks the agreement's row first and counts after (`seats.py`): two requests at the same moment take turns.

## Joining
- An invitation has no secret link. Only an account that confirmed the invited address sees it, on `/join`.
- At a school the page asks who the student is: the caller or one of their children (#373). Under the consent age only a guardian can accept. Universities and companies ask nobody's age.
- Invitations expire after 30 days and are deleted.

## Accounts a school makes
- `users.school_account`: a username, no email and no guardian. The student logs in on the usual page, and can't buy, rename or delete the account.
- The school confirms that the guardians agreed. The member row keeps who confirmed, which text, and from where. The text is `organisation.consentItems` in the web dictionaries: change `CONSENT_VERSION` with it. **A lawyer still has to review it.**
- Passwords are random and are in the answer only; we keep the hash.
- Taking such a student out of the organisation erases the account.
- Nobody is emailed about these accounts: the mailer drops messages without an address.

## Data
| Table | Holds |
| --- | --- |
| `organisations` | Name, type, contact person, notes |
| `agreements` | Title, seats, dates, status, notes (price and payments are written there: we invoice outside the platform) |
| `agreement_courses` | The courses of an agreement |
| `organisation_classes`, `organisation_class_courses` | Classes and their part of the agreed courses |
| `organisation_members`, `organisation_class_members` | People with their role, and their classes |
| `organisation_invitations` | Invitations that wait for an answer |

The contact person is personal data: see `docs/security/privacy.md`.

## Connections
Reads courses through `catalog.service`; accounts through `auth.managed`; ages through `family`. Queues `notifications.send_organisation_invitation`. Screens: `/admin/organisations`, `/organisations` and `/join` in the web app.

## Tests
`tests/modules/test_organisations.py`, `tests/modules/test_organisation_people.py`
