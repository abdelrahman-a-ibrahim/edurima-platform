# certificates

Certificates of completion (#425). There is no automatic rule: the admin sees what each student did and decides who gets one.

- `models.py`: `Certificate`. `codes.py`: the printed code. `service.py`: rules. `router.py`: every endpoint. `privacy.py`: export and erasure.

| Endpoint | Who | What |
| --- | --- | --- |
| `GET /certificates/{code}` | Everyone | Name, course, date and `valid`; never cached or indexed. An unknown code is a 404 |
| `GET /me/certificates`, `GET /me/certificates/{id}` | The student (a guardian can open their child's `{id}`, an admin any) | Valid certificates with the full name, to print |
| `GET /admin/certificates?cohort_id=` or `?course_id=` | Admin | Students of a group or a recorded course: lectures attended, lessons, exercises, and their certificate |
| `POST /admin/certificates` | Admin | Issue to up to 200 students; those who have a valid one are skipped |
| `POST /admin/certificates/{id}/withdraw` | Admin | The public page then says it was withdrawn |

## Rules
- The student's name and the course title are copied when the certificate is issued. A later change of either doesn't touch it. To correct a name: withdraw, correct the account, issue again (with a new code).
- The code is 80 random bits, in letters and digits that can't be confused. It is accepted with or without dashes, in small letters, and with O, I or L typed for 0 or 1.
- Strangers see a short name ("Omar A.") for anybody under 18, on a course for ages 9 to 17, or with a guardian's or a school's account. This is decided at issue and stays.
- The text says "certificate of completion". It must never claim accreditation.
- At most one valid certificate per student for a group, and for a recorded course; the database guarantees it.
- A certificate stays valid after the course ends or is deleted. Deleting the account deletes it, and its check page stops working.
- The student gets one email five minutes after the issue (#432), so a mistake that is withdrawn at once is never announced. The guardian of a child's account gets it instead, and can open the certificate. Accounts made by a school have no address and get none.
- Issuing and withdrawing are in the audit log under the student (`certificate.issue`, `certificate.withdraw`).

## Connections
Uses `learning` (members, lessons), `cohorts` (attendance), `exercises` (results), `family` (ages), `auth` (accounts, contacts), `catalog` (titles) and `admin` (audit), and the queue for the email. `reviews` asks who holds a certificate.

## Web
`/verify` and `/verify/{code}` are public. `/certificates/{id}` is the printable A4 page (`components/certificates/certificate-sheet.tsx`); its sizes are shares of its width, so the screen and the paper match.

## How to test
`uv run pytest tests/modules/test_certificates.py`
