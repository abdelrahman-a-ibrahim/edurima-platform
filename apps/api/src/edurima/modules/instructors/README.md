# instructors

Public profiles of the people who teach (#466), and the two ways to become one of them (#476). An instructor writes a profile, an admin publishes it, and the page of a group shows who teaches it.

## Endpoints

| Endpoint | Who | What |
| --- | --- | --- |
| `GET /catalog/instructors` | Everybody | Everybody with a published profile |
| `GET /catalog/instructors/{slug}` | Everybody | One instructor and the groups they teach now |
| `GET /catalog/cohorts/{slug}/instructors` | Everybody | Who teaches a public group |
| `GET`, `PUT /instructor/profile` | The instructor | Read and write their own profile |
| `DELETE /instructor/profile/published` | The instructor | Hide it from visitors at once |
| `POST /instructor/profile/photo`, `POST .../photo/uploaded`, `DELETE .../photo` | The instructor | The photo |
| `GET /admin/instructor-profiles` | Admins | Every profile, those that wait first |
| `POST /admin/instructor-profiles/{id}/publish`, `.../take-down` | Admins | Decide; in the audit log |
| `GET /me/instructor-application` | Everybody with an account | Their application, their invitation, and whether the account can teach |
| `POST`, `DELETE /me/instructor-application` | Everybody with an account | Apply (5 a day); take it back while it waits |
| `POST /me/instructor-invitation/accept`, `DELETE /me/instructor-invitation` | The invited person | Say yes or no |
| `GET /admin/instructor-applications`, `POST .../{id}/approve`, `POST .../{id}/reject` | Admins | Read and decide; in the audit log |
| `GET`, `POST /admin/instructor-invitations`, `DELETE .../{id}` | Admins | Invite, send again, take back; in the audit log |

## Becoming an instructor (`joining.py`, #476)

- **By application:** a student account sends what it wants to teach, a few words about the person, and maybe a link. An admin approves or refuses. Refusing needs a reason, which the person reads by email and on the page. After a refusal they may apply again; the new application has a new id, so an old admin page can't decide about it.
- **By invitation:** an admin gives an address. The email has no secret link: only an account with the same, confirmed address can accept, within 14 days. Sending it again starts the 14 days again.
- **Both** end in `auth.people.change_role`: the account needs its own confirmed address and no children under it, every session ends, and the next sign-in sets up the second step. A welcome email lists what to do next.
- **Kept for 180 days** after the decision, and deleted with the account. The audit log has no words or addresses.
- Applications that wait are counted for the admin overview and the team's morning email. One of a suspended account, or of somebody who teaches already, doesn't wait.

## Rules of profiles

- **Two copies:** `draft` is what the instructor wrote, `published` is what visitors get. A change waits, and visitors keep the version an admin read. Publishing names the version (`seen`), so nobody publishes words they have not read.
- **Gone at once:** taking a profile down empties `published`. A suspended account, or one that no longer teaches, shows nothing either. Public answers are not cached.
- **Private:** no public answer holds the email, the account's name or its id. The page's address comes from the name on the profile and never changes.
- **Links** use HTTPS, and one that says LinkedIn, GitHub or YouTube goes there.
- **The photo** takes the same way as images in the community: a signed upload to private storage, a virus scan, and a new copy without position or camera data (at most 800 pixels a side). Visitors get links that work for a few minutes. Replaced photos are deleted.
- Deleting the account deletes the profile and every photo.

## Uses

`auth` (accounts, roles), `catalog` and `cohorts` (groups), `media` (uploads, clean copies) and `admin` (audit). `reports` counts the applications and profiles that wait for the team's morning email. Emails go through `notifications`. Screens in the web app: `/teach-with-us`, `/instructors/{slug}`, `/teaching/profile` and `/admin/instructors`.
