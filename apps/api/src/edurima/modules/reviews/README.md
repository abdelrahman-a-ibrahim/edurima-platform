# reviews

What students say about a course they finished (#458). A student writes, an admin publishes or hides, and the course page shows the published ones with their average.

## Endpoints

| Endpoint | Who | What |
| --- | --- | --- |
| `GET /catalog/courses/{slug}/reviews` | Everybody | Published reviews, their average, and how many are hidden or not read yet |
| `GET /me/reviews` | Adults | Courses they or their children finished, with the review if there is one |
| `PUT /me/reviews/{course_id}` | Adults | Write a review or change it; `child_id` for a child's course |
| `DELETE /me/reviews/{course_id}` | Whoever wrote it | Take it back, at any time |
| `GET /admin/reviews?status=` | Admins | `waiting` (oldest first), `published` or `hidden` |
| `PUT /admin/reviews/{id}/decision` | Admins | Publish, or hide with a reason; in the audit log |

## Rules

- **Who:** only somebody who finished the course, once per course. Finished means a valid certificate, or a group whose lectures are all over and who was not absent from all of them, or every lesson of a recorded course.
- **Consent:** nothing is saved without `consent: true`, and the moment is kept. Taking a review back deletes the row.
- **Reading first:** a new or changed review waits until an admin has read it. A decision names the version it is about (`seen`), so an admin can't publish words they have not read.
- **No editing:** admins publish or hide. Hiding needs a reason (`abuse`, `private`, `off_topic`, `fake`), which the student sees. A low rating is not one of them.
- **No silent choice:** the average counts every published review and shows from three on. The course page always says how many are hidden and how many wait.
- **Ages 9 to 17:** the guardian writes, and no name is ever shown. The API ignores a name that is sent for a child. Accounts of a school can't write: we don't know the age, and nobody at home agreed.
- Visitors see the month, not the day.

## Uses

`auth` (accounts, children), `family` (ages), `catalog` (courses), `certificates`, `cohorts` (attendance), `learning` (places, lesson progress) and `admin` (audit). No module uses this one. Screens in the web app: `/reviews`, the three course pages and `/admin/reviews`.
