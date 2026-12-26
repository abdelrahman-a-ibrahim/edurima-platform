# instructors

Public profiles of the people who teach (#466), and the two ways to become one of them (#476, #482). An instructor writes a profile, an admin publishes it, and the page of a group shows who teaches it.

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
| `POST /instructor-applications` | Everybody, no account | Apply (5 an hour from one address) |
| `POST /instructor-invitations/open` | Whoever has the emailed link | Whose link it is, and whether that address has an account |
| `POST /instructor-invitations/accept` | Whoever has the emailed link | Open the instructor's account; works once |
| `GET /admin/instructor-applications`, `POST .../{id}/approve`, `POST .../{id}/reject` | Admins | Read and decide; in the audit log |
| `GET`, `POST /admin/instructor-invitations`, `DELETE .../{id}` | Admins | Invite, send again, take back; in the audit log |

## Becoming an instructor (`joining.py`, #476, #482)

- **By application:** a visitor without an account sends their name, email, what they want to teach, a few words about themselves, and maybe a link. The answer is the same whether or not the address has an account, and a form with the hidden `website` field filled in is dropped. An admin approves or refuses. Refusing needs a reason, which the person reads by email; they may apply again.
- **By invitation:** an admin gives an address.
- **Both** send one email with a personal link, valid for 14 days. We store only the hash of its token. Sending an invitation again replaces the link, and an email that is still in the queue is dropped.
- **Behind the link** (`auth.people.open_instructor`): somebody new chooses a name and a password and gets an instructor's account with a confirmed address. A confirmed account only changes its role and keeps its password, so the link can't be used to take it over. An account that was never confirmed may belong to somebody else, so it gets the new name and password. The next sign-in sets up the second step.
- **Who can't:** accounts with children under them, children, suspended accounts, and people who teach already. The admin is told when they approve or invite.
- **Kept for 180 days** after the decision, or 30 days after an unanswered invitation ended, and deleted with the account that uses the same confirmed address. The audit log has no words or addresses.
- Applications that wait are counted for the admin overview and the team's morning email.

## Rules of profiles

- **Two copies:** `draft` is what the instructor wrote, `published` is what visitors get. A change waits, and visitors keep the version an admin read. Publishing names the version (`seen`), so nobody publishes words they have not read.
- **Gone at once:** taking a profile down empties `published`. A suspended account, or one that no longer teaches, shows nothing either. Public answers are not cached.
- **Private:** no public answer holds the email, the account's name or its id. The page's address comes from the name on the profile and never changes.
- **Links** use HTTPS, and one that says LinkedIn, GitHub or YouTube goes there.
- **The photo** takes the same way as images in the community: a signed upload to private storage, a virus scan, and a new copy without position or camera data (at most 800 pixels a side). Visitors get links that work for a few minutes. Replaced photos are deleted.
- Deleting the account deletes the profile and every photo.

## Uses

`auth` (accounts, roles), `catalog` and `cohorts` (groups), `media` (uploads, clean copies) and `admin` (audit). `reports` counts the applications and profiles that wait for the team's morning email. Emails go through `notifications`. Screens in the web app: `/teach-with-us`, `/instructor-invitation`, `/instructors/{slug}`, `/teaching/profile` and `/admin/instructors`.
