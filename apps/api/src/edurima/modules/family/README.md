# `family` module

> Status: done (#373).

## Purpose
Children's accounts for Edurima NextGen: a guardian creates and looks after them, and agrees before a young child can use one.

## Features
- A guardian adds up to 10 children aged 9 to 17: name, date of birth, username and password. No email is asked for the child; messages about them go to the guardian.
- Under `GUARDIAN_CONSENT_AGE` the account works only while the guardian's last answer is "given". Withdrawing signs the child out at once. From that age on, only an explicit withdrawal stops the account.
- The guardian corrects details, sets a new password, downloads the child's data and deletes the account (with their own password).
- Deleting the guardian's account deletes the children's accounts with it.
- Admins see young students, their guardian's email and the agreement in force. They can't change it.

## Public interface
| Endpoint | Who | What |
| --- | --- | --- |
| `GET /family/rules` | Anyone | Consent age, ages of the section, version of the consent text |
| `GET, POST /family/children` | Guardian | List or add children |
| `PATCH /family/children/{id}` | Guardian | Correct the name or date of birth |
| `PUT /family/children/{id}/password` | Guardian | New password; signs the child out |
| `PUT, DELETE /family/children/{id}/consent` | Guardian | Give or withdraw the agreement |
| `GET /family/children/{id}/export` | Guardian | The child's data as a file |
| `POST /family/children/{id}/delete` | Guardian | Erase the account |
| `GET /admin/young-students?before=&limit=` | Admin | The list, newest first |
| `PUT /me/birth-date` | Student with their own account | Tells their age once, before a course for ages 9 to 17 |

Somebody else's child is always `404`. `service.ages_of()` gives other modules the ages they may need.

## Who a place may be for
`places.student_for()` is the one rule, used by checkout and the waitlist (#374):

| Course | Caller | Answer |
| --- | --- | --- |
| Adults' | An own account | The caller |
| Adults' | A child's account, or a guardian for a child | Refused: `adult_course` |
| Ages 9 to 17 | A guardian, for their child | The child, if the age fits and the agreement is in force |
| Ages 9 to 17 | A student from the consent age on | The student, if the age fits |
| Ages 9 to 17 | A student under it | Refused: `guardian_buys`. They can join the waitlist and ask the guardian |
| Ages 9 to 17 | Anybody else | Refused: `birth_date_needed` or `choose_student` |

The age fits if it does today or on the group's first day.

## Connections
- Depends on: `edurima.core`, `auth` (`auth/managed.py` keeps the account: username, password, sessions, erasure), `catalog` (the course's ages).
- Used by: `billing` and `cohorts` (`places.student_for`).

## Data
- `young_students`: date of birth per student.
- `guardian_consents`: every answer, never changed: who, when, which text version, language, IP address. They are deleted with the child's account.
- `users.username`, `users.guardian_id` and `users.awaiting_consent` belong to `auth`.

The consent text is `family.consentItems` in the web dictionaries. **Change `CONSENT_VERSION` in `service.py` together with it**, so a record always names the text that was read.

## Safety rules for ages 9 to 17 (#375)
The API enforces them; `service.is_young` answers "do we know this student is under 18?" from the date of birth.

| Rule | Where |
| --- | --- |
| No community: every `/community` endpoint answers 403 `young_account` | `community/access.py` |
| A course for these ages gets no community space (409 `young_course`) | `community/spaces.py` |
| Live rooms show a first name and one letter, and no email; the join answer says `young`, so the room opens with camera and microphone off | `cohorts/student_router.py`, `cohorts/live.py` |
| The weekly board shows a made-up nickname; the guardian can switch it off | `points` module |
| Only a name, a date of birth and a username are stored; extra fields are refused or ignored | `schemas.py` |
| The guardian exports and erases the data | `privacy.py` |

The rules guardians read, with the AI policy for each age, are the web page `/legal/young`. A guardian's account for a student who turns 18 is not handed over automatically yet.

## Configuration
| Variable | Default | Meaning |
| --- | --- | --- |
| `GUARDIAN_CONSENT_AGE` | `15` | Under this age a guardian must agree. The sign-up page shows it too. The terms and privacy policy name the age in words: change them with it |

## How to test
`uv run pytest tests/modules/test_family.py tests/modules/test_young_safety.py` with `DATABASE_URL` pointing at a disposable database.
