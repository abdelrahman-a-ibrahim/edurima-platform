# instructors

Public profiles of the people who teach (#466). An instructor writes, an admin publishes, and the page of a group shows who teaches it.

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

## Rules

- **Two copies:** `draft` is what the instructor wrote, `published` is what visitors get. A change waits, and visitors keep the version an admin read. Publishing names the version (`seen`), so nobody publishes words they have not read.
- **Gone at once:** taking a profile down empties `published`. A suspended account, or one that no longer teaches, shows nothing either. Public answers are not cached.
- **Private:** no public answer holds the email, the account's name or its id. The page's address comes from the name on the profile and never changes.
- **Links** use HTTPS, and one that says LinkedIn, GitHub or YouTube goes there.
- **The photo** takes the same way as images in the community: a signed upload to private storage, a virus scan, and a new copy without position or camera data (at most 800 pixels a side). Visitors get links that work for a few minutes. Replaced photos are deleted.
- Deleting the account deletes the profile and every photo.

## Uses

`auth` (accounts), `catalog` and `cohorts` (groups), `media` (uploads, clean copies) and `admin` (audit). `reports` counts the profiles that wait for the team's morning email. Screens in the web app: `/instructors/{slug}`, `/teaching/profile` and `/admin/instructors`.
