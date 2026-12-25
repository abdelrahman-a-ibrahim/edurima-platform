# `organisations` module

> Status: in progress. Organisations and agreements (#381), their classes and people (#382) access to the courses (#383), the dashboard with progress (#384) and our projects with them (#385) are done.

## Purpose
Schools, universities and companies that bring their own students or staff, and what we agreed with each. An organisation is a customer inside our platform. It is not a tenant.

## Features
- Organisations with a contact person and notes for the admins. They can be archived, never deleted.
- Agreements: which courses, how many seats, from which day to which day.
- Classes: which of the agreed courses each one studies, its teachers and its students.
- Joining by email invitation. For a young student the guardian can be invited, and chooses the child.
- Accounts a school makes for students without an email, with passwords shown once.
- The people of a class open its courses while the agreement runs.
- Progress of each class and student, on the page and as a CSV file.
- Private groups: we can teach a live course to a class ourselves.
- Projects: curriculum and training work we do for an organisation, with a stage, dates, notes and files. Only our admins see them.

## Who may do what
| Who | What |
| --- | --- |
| Our admins | Everything. What they change is in the audit log |
| Manager | Everything inside their own organisation, except the agreements |
| Teacher | Sees their own classes; gives a new password to a student of theirs whose account the school made |
| Student | Nothing here: they learn |

Managers and teachers have ordinary accounts (`users.role` is `student`). `permissions.py` decides on every request, and answers `404` to anybody who doesn't belong.

Both need two-step sign-in (#402), because these pages show students, many of them under 18. A session with only a password gets `403 second_step_needed` from every organisation and class endpoint; `GET /me/organisations` stays open, so the web app can send them to `/two-step`. A manager who lost the phone uses a recovery code, or writes to us: we check who they are, then run `scripts/reset_mfa.py` (see the auth README).

## Public interface
| Endpoint | Who | What |
| --- | --- | --- |
| `GET /me/organisations` | The caller | Where they manage or teach |
| `GET /me/classes` | The caller | The classes they study or teach in, with the courses and dates |
| `GET /me/invitations`, `POST .../{id}/accept`, `DELETE .../{id}` | The caller | Invitations to their own confirmed email |
| `GET /organisations/{id}` | Staff | Agreements with seats, classes, people (a teacher: own classes only) |
| `POST /organisations/{id}/classes`, `PUT, DELETE /classes/{id}` | Manager | Classes; only an empty one can be deleted |
| `GET /classes/{id}` | Its teachers, managers | A class with its people |
| `GET /organisations/{id}/progress`, `.../progress.csv` | Staff | Each class in a few numbers; the file has every student (a teacher: own classes only) |
| `GET /classes/{id}/progress`, `.../progress.csv` | Its teachers, managers | Lessons, exercises and attendance per student |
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
| `PUT /admin/classes/{id}/courses/{course}/group` | Choose the private group for a live course of a class, or none (`cohort_id: null`) |
| `POST /admin/agreements/{id}/end` | Stop it now, before its last day. This can't be undone |
| `GET /admin/projects` | Every project, or one organisation's (`organisation_id`); open ones first, then by due date |
| `POST /admin/organisations/{id}/projects`, `PUT /admin/projects/{id}` | Add or change a project |
| `POST /admin/projects/{id}/files/upload`, `POST .../files` | A signed upload address, then keep the uploaded file |
| `GET /admin/project-files/{id}/download`, `DELETE /admin/project-files/{id}` | A download address that works for minutes; remove a file |

## States of an agreement
| State | Meaning | Gives access |
| --- | --- | --- |
| `draft` | Being written | No |
| `upcoming` | Activated, before its first day | No |
| `running` | Activated, today is between the two days (both count, Cairo time) | Yes |
| `finished` | Its last day passed. A later last day opens it again | No |
| `ended` | Stopped early. It can't be changed any more | No |

The state is never stored. `dates.py` works it out: `state_of()` in Python, and `running()` as the same rule for SQL, so no job has to run at midnight.

## Rules
- An active agreement needs at least one course, and all its courses must be published (`courses_missing`, `course_not_published`).
- An organisation with a running or upcoming agreement can't be archived (`agreement_running`).
- A change of an agreement locks its row, so two admins can't overwrite each other halfway.

## Seats and places for staff
A student of an agreement takes one seat, however many classes they are in. An invitation of a student that waits for an answer holds one too, so accepting never fails for lack of room. Whatever adds a student locks the agreement's row first and counts after (`seats.py`): two requests at the same moment take turns.

Teachers and managers open the courses without a seat, so `agreements.staff_places` limits them (#413; 20 unless an admin changes it). It counts the managers of the organisation, the teachers of the agreement's classes and the invitations of both that wait, each person once. The answer is `409 no_staff_places`.

## Access (#383)
`access.py` answers one question: what do running agreements open to this person today? Nothing is copied into enrollments, so access closes by itself after the last day. It closes at once when we end the agreement, when the class or the agreement loses the course, or when the person leaves the class.

- **Who:** students and teachers of the class, and the managers of the organisation. Only students are counted in seats, attendance and reminders. Teachers and managers take a place of their own, see above.
- **How:** `learning.service` adds these answers to the student's own enrollments. Every course, lesson, file, exercise, lecture and recording asks there, on every request.
- **Not owned:** selling and series count only what the student has themselves (`owns_*`, `list_own_*`). They can buy a course their school lends them, and then it stays.
- **Live courses:** without a group the organisation's own teacher gives the lessons, and all exercises of the course are open. When we teach, an admin makes a group *private* and links it to the class; the students get its lectures, recordings, reminders and calendar.

## Progress (#384)
`progress.py` collects lessons from `learning`, best tries from `exercises` and attendance from `cohorts`, with the same number of queries for one student or a thousand.

- Only the courses of the class are shown. What a student learns on their own stays private.
- The score counts each student's best try of the exercises they did. A percentage is empty when there is nothing to count.
- Attendance exists only for our private groups, from the day the student got the group.
- The numbers stay readable after the agreement ends, so the school can write its reports.

## Projects (#385)
`projects_router.py` follows the work we do for an organisation, such as writing a curriculum: `planning`, `work`, `review`, `delivered` or `stopped`. A project is *late* when its due date passed and it is still open; this is worked out, not stored. Files use the same checks and private storage as lesson files (`media.service`), under the project's own prefix, 50 at most. The notes can hold anything, so the audit log only says that they changed.

The sample curriculum that schools see is content of the web app: `apps/web/src/content/curriculum`.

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
| `agreements` | Title, seats, places for staff, dates, status, notes (price and payments are written there: we invoice outside the platform) |
| `agreement_courses` | The courses of an agreement |
| `organisation_classes`, `organisation_class_courses` | Classes, their part of the agreed courses, and the private group of a live one |
| `organisation_members`, `organisation_class_members` | People with their role, and their classes |
| `organisation_invitations` | Invitations that wait for an answer |
| `organisation_projects`, `organisation_project_files` | Our work for an organisation, and its files |

The contact person is personal data: see `docs/security/privacy.md`.

## Connections
Reads courses through `catalog.service` and groups through `cohorts.service`; `learning.service` reads `access`; accounts through `auth.managed`; ages through `family`; progress through `learning`, `exercises` and `cohorts.attendance`. Queues `notifications.send_organisation_invitation`. Screens: `/admin/organisations`, `/organisations` and `/join` in the web app.

## Tests
`tests/modules/test_organisations.py`, `tests/modules/test_organisation_people.py`, `tests/modules/test_organisation_access.py`, `tests/modules/test_organisation_progress.py`, `tests/modules/test_organisation_projects.py`
