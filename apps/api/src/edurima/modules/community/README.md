# `community` module

> Status: spaces, posts, comments, answers, likes and basic moderation (#356), images (#357), reports and suspensions (#358), notices (#359), member pages (#360) and admin pages (#361) in `apps/web`. Part of epic #355.

## Purpose
A place where members talk and help each other. Everything is behind login.

## Features
- **Spaces.** General ones for every account, and course spaces only for that course's students, its instructors and admins. For everyone else a course space does not exist: every route answers `404`. A refund closes it at once.
- **Posts** are a discussion or a question. The asker, or staff, accepts one comment as the answer.
- **Comments** with one level of replies.
- **Feed**: latest activity first, unanswered questions, my posts, and search in Arabic and English.
- **Moderation**: staff of a space pin (three at most), lock and take down. Instructors do this only in their own courses' spaces. Staff can never rewrite a member's words. Actions are in the audit log, without the text.

- **Images**: up to 4 in a post, each with a description for people who can't see it.

## Images (#357)
1. `POST /community/images` returns a signed URL; the browser sends the file straight to private storage.
2. The ids go into `images` of a new or edited post. Only the author's own finished uploads are accepted.
3. The worker scans the file with ClamAV and draws a new WebP from its pixels (2000 px at most), so GPS position, camera and hidden data are gone. The original is always deleted.
4. Readers get links that work for a few minutes. Until the copy is ready only the author sees the image, as `processing` or `rejected`.

Images that no post uses are deleted within a day, and all of a member's images with their account.

## Reports and suspensions (#358)
- A member reports a post or comment once, with a reason. After three different members it is hidden: only its author and staff still see it, marked as hidden. What staff write is never hidden automatically.
- Admins see the queue and keep the content (it is shown again, and those reports are closed) or take it down.
- An admin can suspend a member for some days or until lifted. They still read, and may delete their own texts and likes; every other request answers `403` with code `community_suspended` and `until`.

## Notices (#359)
- A comment on your post, a reply to your comment, or your accepted answer gives you a notice in the platform. The latest 50 are listed; all are deleted after 90 days.
- Five minutes later the worker sends an email, unless you read the notice, switched emails off, or already have an unread email about the same post. The email has the post's title, never the comment's text.
- Nobody is told about their own actions. The right to open the post is checked when the notice is stored, listed and emailed, so a refund, a hidden comment or a removed post stops it.

## Endpoints
| Endpoint | Who | What |
| --- | --- | --- |
| `GET /community/spaces` | Members | The spaces they see, and whether they may post |
| `GET /community/posts` | Members | The feed: `space_id`, `view` (`all`, `unanswered`, `mine`), `q`, `cursor`, `limit` |
| `POST /community/posts` | Members | Publish |
| `POST /community/images` | Members | Where to upload one image (40 an hour) |
| `GET` / `PUT` / `DELETE /community/posts/{id}` | Members; author; author or staff | Read, edit, take down |
| `PUT /community/posts/{id}/answer` | Asker or staff | Accept a comment (`null` takes it back) |
| `PATCH /community/posts/{id}/flags` | Staff | Pin, lock |
| `POST /community/posts/{id}/comments` | Members | Comment or reply |
| `PUT` / `DELETE /community/comments/{id}` | Author; author or staff | Edit, take down |
| `PUT` / `DELETE .../like` | Members | Like, unlike (safe to repeat) |
| `GET` / `PUT /community/me` | Members | Suspension, unread notices, email switch |
| `GET /community/notices`, `POST .../read` | Members | The latest notices; mark all, or one post's, as read |
| `POST /community/reports` | Members | Report a post or comment (20 an hour) |
| `GET /admin/community/reports`, `POST .../decide` | Admin | The queue; keep or take down |
| `GET /admin/community/suspensions`, `PUT` / `DELETE /admin/community/members/{user_id}/suspension` | Admin | Suspend, lift |
| `GET` / `POST /admin/community/spaces`, `PATCH .../{id}` | Admin | Manage spaces |

Reasons in errors: `space_closed`, `staff_posts_only`, `not_author`, `not_a_question`, `too_many_pinned`, `too_many_comments`, `too_many_links`, `slug_taken`, `course_has_space`, `image_type`, `image_size`, `image_missing`, `too_many_images`, `own_content`, `is_admin`; codes `post_locked`, `community_suspended`.

## Rules worth knowing
- `access.py` decides who sees a space. Every function starts there; never query posts around it.
- Texts are plain text. The web app shows code blocks and links; the API never stores or returns HTML.
- Members appear as "Mona A.", staff by full name with a badge. Emails and account ids never leave the API; `mine` tells the page which texts are the reader's own.
- Limits per member and hour: 10 posts, 60 comments, 60 edits, 300 likes. Members without a course may add 2 links to one text.
- Taken-down texts stay in the database for review until the account is deleted. Deleting an account empties its texts and removes its likes; replies by others stay.
- The community is for adults: students known to be under 18 get 403 `young_account`, and a course for ages 9 to 17 can't have a space (#375).

## Files
- `models.py`: the tables. `images.py`: uploads and clean copies. `handlers.py`: their jobs. `spaces.py`: admin side and the default spaces (created by `edurima.seed`).
- `service.py`: posts, comments, answers, likes. `moderation.py`: reports, queue, suspensions. `notices.py`: who is told, and emails. `privacy.py`: export and erasure.

## Connections
- Depends on: `core`, `auth` (names, email addresses), `cohorts` and `learning` (who studies and teaches what), `admin` (audit log), `media` (signed URLs, clean copies). `notifications` sends the emails (job `notifications.send_community_activity`).

## Tests
`tests/modules/test_community.py`, `tests/modules/test_community_images.py`, `tests/modules/test_community_moderation.py`, `tests/modules/test_community_notices.py`
