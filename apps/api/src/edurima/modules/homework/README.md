# homework

Homework of a live group (#456). An instructor asks for something, each student hands in a text, links and files, and the instructor accepts it or asks for another try.

## Endpoints

| Endpoint | Who | What |
| --- | --- | --- |
| `GET /me/homework` | Student | Homework of their groups, with where they stand |
| `GET /homework/{id}` | Student of the group | One homework with their own work |
| `PUT /homework/{id}/work` | Student of the group | Hand in, or change what was handed in |
| `POST /homework/{id}/files/upload`, `POST /homework/{id}/files` | Student of the group | Sign an upload, then attach it |
| `DELETE /homework-files/{id}` | The file's student | Take a file off |
| `GET /homework-files/{id}/download` | The file's student, staff of the group | A signed address for a few minutes |
| `GET /family/children/{id}/homework` | The child's guardian | The child's list, to read |
| `GET /cohorts/{id}/homework` | Staff of the group | The group's homework in numbers |
| `PUT /cohorts/{id}/homework/{homework_id}` | Staff of the group | Give homework (emails the group), or change it (no email) |
| `DELETE /homework/{id}` | Staff of the group | Only while nobody has worked on it |
| `GET /homework/{id}/works` | Staff of the group | Everything handed in, and who is missing |
| `PUT /homework-works/{id}/answer` | Staff of the group | `accepted` or `again`, with a comment |

Staff of the group: admins, and the instructors who are assigned to it. Everyone else gets 404. What staff do is in the audit log, without the comment.

## Rules

- Open until the end of the last day in the group's time zone. Until then a student can change their work, unless it was answered. `again` opens it once more, whatever the day. `accepted` closes it.
- An answer names the version it is about (`seen`). If the student changed the work meanwhile, the answer is refused, so nobody accepts what they have not read.
- `again` needs a comment.
- Three new homeworks a day per group, because each one emails every student.
- Work of students who left the group is not shown and not counted.

## Files

`files.py`. At most 5 files of 10 MB for each student and homework, with the types of lesson files. A file is `scanning` until the worker has looked for viruses; only a `clean` file can be opened, and only while it is still the version that was scanned. A `refused` file is deleted from storage, and the student sees why it is gone. Staff see a student's files after the work was handed in.

Storage: `tenants/{tenant}/homework/{user}/{homework}/{file}`. The student comes first, so deleting an account deletes one folder.

## Emails

| Email | To | When |
| --- | --- | --- |
| `homework_new` | Every student | At once |
| `homework_accepted`, `homework_again` | The student | At once |
| `homework_waiting` | Instructors of the group | Once a day after 9:00 in Cairo, while work waits (`homework.waiting`) |

For a child the guardian gets the email, with a link to the family page.

## Uses

`cohorts` (groups, staff, access), `learning` (members), `auth` (accounts, contacts, children), `catalog` (course titles), `media` (uploads), `admin` (audit) and the queue. No module uses this one. Screens in the web app: `/dashboard`, `/homework/{id}`, `/teaching/{group}`, `/admin/cohorts/{group}` and `/family/{child}`.
