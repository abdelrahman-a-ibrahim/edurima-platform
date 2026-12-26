# Privacy: retention, export, deletion and the PDPL checklist (#159)

How Edurima handles personal data, and how the code matches the public
[privacy policy](../../apps/web/src/content/legal/en.ts) (`/legal/privacy`).
The law is Egypt's Personal Data Protection Law, No. 151 of 2020 (PDPL), and
its executive regulations. GDPR basics are followed too, for students abroad.

> This is an engineering record, not legal advice. A lawyer reviews the policy
> and this checklist before launch (owner: Abdelrahman).

## What we hold, and for how long

| Data | Where | Kept | How it ends |
| --- | --- | --- | --- |
| Account: email, name, language, role, password hash, MFA secret | `users` (auth) | While the account is open | Owner deletes the account: anonymised at once (see below) |
| Sign-in records: time, browser, IP, country, hash that recognises the browser | `auth_refresh_tokens` (auth) | 12 months after the session ended | `auth.purge_old_records` (hourly); deleted at once with the account |
| One-time links (verify email, reset password) | `auth_one_time_tokens` (auth) | 7 days after expiry | `auth.purge_old_records`; deleted with the account |
| MFA recovery codes (hashed) | `auth_mfa_recovery_codes` (auth) | While MFA is on | Deleted with the account |
| Children's accounts: username, guardian, date of birth | `users` (auth), `young_students` (family) | While the account is open | Anonymised or deleted at once when the guardian deletes the child's account or their own |
| Tries at exercises: answers, right or wrong, time | `exercise_attempts` (exercises) | While the account is open | Deleted at once with the account |
| Calendar address: a hash and when it was made | `calendar_addresses` (cohorts) | Until the person stops it | Deleted at once with the account |
| Homework: text, links, files, the instructor's answer | `homework_works`, `homework_files` (homework) and private storage | While the account is open | Rows deleted at once with the account; the files by a job right after (`homework.delete_files`) |
| Reviews of courses: stars, text, the name to show, when they agreed | `reviews` (reviews) | Until the person takes it back | Deleted at once when taken back, and with the account |
| Points, nickname and board choices of students aged 9 to 17 | `point_entries`, `point_profiles` (points) | While the account is open | Deleted at once with the account |
| A guardian's choice about the weekly email, and the last week sent | `weekly_emails` (reports) | While the account is open | Deleted at once with the account |
| Guardians' answers: given or withdrawn, time, text version, language, IP | `guardian_consents` (family) | While the child's account is open | Deleted at once with the child's account |
| Orders and refunds: item, amount, provider reference, transfer reference | `orders`, `order_refunds` (billing) | As long as tax and accounting law requires | Kept after deletion, but the account they point to is anonymised |
| Agreements to the legal texts (#486): which texts, version, language, time, order, IP | `terms_records` (terms) | Same as the order | Kept with the anonymised account as proof of the agreement; the IP is deleted at once with the account |
| Refund requests (#487): what the student wrote, what the policy said, our answer | `refund_requests` (billing) | While the account is open | Deleted at once with the account; the refunds themselves stay with the order |
| Courses inside a series order | `order_items` (billing) | Same as the order | Kept with the order |
| Enrollments | `enrollments` (learning) | Same as orders (they link to them) | Kept, anonymised through the account |
| Lesson progress: where the student stopped, what is complete | `lesson_progress` (learning) | While the account is open | Deleted at once with the account |
| Community posts, comments and likes | `community_posts`, `community_comments`, `community_likes` (community) | While the account is open | With the account, at once: texts emptied and taken down, likes deleted. Replies by others stay |
| Images in community posts | `community_images` (community) and private storage | While the account is open; originals (with GPS data) are deleted as soon as a clean copy is made; unused uploads after one day | Rows at once with the account, files by a job right after |
| Community reports and suspensions | `community_reports`, `community_suspensions` (community) | While the account of the reporter or suspended member is open | Deleted at once with that account |
| Community notices and the email setting | `community_notices`, `community_preferences` (community) | Notices 90 days; the setting while the account is open | `community.purge_old_notices` (hourly); deleted at once with the account |
| Waitlist places | `cohort_waitlist` (cohorts) | While the account is open | Deleted with the account; a held seat moves to the next person |
| Requests to hear when a group of a course opens | `course_alerts` (cohorts) | Until the email is sent, or the student cancels | Deleted at once with the account |
| Requests to hear when a product (live courses, workshops, recorded courses, labs) opens | `launch_alerts` (cohorts) | Until the email is sent, or the person cancels | Deleted at once with the account |
| Consulting and training requests, and questions from the help page: name, email, company, phone, message | `leads` (leads) | 12 months | `leads.purge_old` (hourly); deleted at once with the account that uses the same email |
| Contact person of an organisation: name, email, phone | `organisations` (organisations) | While we work with the organisation | By hand: an admin clears the fields when the person leaves or asks. The audit log only says that the contact changed, not who it is |
| Members of an organisation: role, classes, and who confirmed the guardians' consent (with IP) for an account a school made | `organisation_members`, `organisation_class_members` (organisations). Its managers and the class's teachers also see the student's progress in the class's courses (#384), worked out when they open the page | While the person belongs to the organisation | By its manager, or with the account. Removing a student whose account the school made erases the account and all its data |
| Application to teach (#476, #482), sent without an account: name, email, what somebody wants to teach, about them, a link, our reason if we refuse | `instructor_applications` (instructors) | Until 180 days after the decision | `instructors.purge_joining` (hourly); deleted at once with the account that uses the same email |
| Invitation to teach (#476, #482), also after an approved application: email, name | `instructor_invitations` (instructors) | Without an answer: 14 days, and 30 more for the admin to send it again; 180 days once accepted | `instructors.purge_joining` (hourly); deleted at once with the account that uses the same email |
| Invitations to an organisation: email and name | `organisation_invitations` (organisations) | Until answered, 30 days at most | `organisations.purge_invitations` (hourly); deleted at once with the account that uses the same email |
| Attempts to record paid videos: screenshot or recording, platform, which lesson | `capture_events` (protection) | 12 months | `protection.purge_old` (hourly); deleted at once with the account. Only our apps report them, so nothing is collected until the apps exist |
| Sent events and emails (payload has email and name; after sending only the address, the kind and the time stay, for support, #488) | `outbox_events`, `jobs` (core) | 30 days after sending | `core.purge_old_queue_rows` (hourly); deleted at once with the account |
| Admin audit log (admin email, IP) | `audit_log` (admin) | Kept (it can't be edited or deleted) | Staff data; staff accounts are not self-deleted |
| Application logs (user id, IP) | Log backend | 30 days (set in the log stack) | Rotation |
| Database backups | R2, encrypted | Must be 90 days at most (#6) | Rotation; deleted accounts leave backups within 90 days |

Retention windows are settings: `RETENTION_SIGN_IN_DAYS` (365),
`RETENTION_LEADS_DAYS` (365), `RETENTION_CAPTURE_DAYS` (365) and `RETENTION_QUEUE_DAYS` (30). The tax-law period for purchase records is to be
confirmed by the lawyer; until then nothing purges orders.

## Export (right of access)
- Settings, "Download my data", calls `GET /me/export`.
- The file is JSON with one section per module: `account`, `sign_ins`,
  `orders`, `order_items`, `order_refunds`, `refund_requests`, `enrollments`, `lesson_progress`, `waitlist`, `group_alerts`, `launch_alerts`, `team_requests`,
  `new_emails`, `attendance`, `lecture_feedback`,
  `community_posts`, `community_comments`, `community_images`, `community_likes`,
  `community_reports`, `community_suspension`, `community_notices`,
  `young_student`, `guardian_consents`, `terms_agreements`, `calendar_address`, `exercise_attempts`, `homework`, `homework_files`, `reviews`, `points`, `weekly_email`, plus `exported_at`.
- Each module registers its own exporter (`core/privacy.py`), so a new table
  with personal data adds a section in its module's `privacy.py`.
- Never exported: password hash, MFA secret, token hashes.
- A child's account holds a name, a date of birth and a username, nothing else. In the live
  rooms of students under 18 others see a first name and one letter, and no email. They have no community (#375). The
  weekly board shows a made-up nickname (#377).
- What a student says about a lecture (#437) reaches the instructor without a name, and
  only from three answers on. Admins see the name.
- A review (#458) shows to visitors only with the student's agreement, under the name they chose. For a
  student under 18 the guardian writes it, and no name is shown.
- A guardian reads a child's attendance, lessons, homework (status and answer), exercise results and points on
  `/family/[childId]` (#378); a weekly email repeats the numbers and can be switched off.
- A guardian downloads a child's file from the Family page (`GET /family/children/{id}/export`).
- From 18 the student decides alone (#412): the guardian can't read the file, change, stop or delete the
  account any more, and the student can add an own email, which removes the guardian or school from it.
- Login required; 5 exports an hour per user; `Cache-Control: no-store`.

## Deletion (right of erasure)
- Settings, "Delete my account", calls `POST /me/delete` with the password and a
  ticked confirmation. CSRF header required; 5 tries per 15 minutes.
- A child can't delete the account: the guardian does it from the Family page with
  their own password. A guardian's deletion erases the children first (#373).
- Order of work:
  1. Each module's eraser runs (leave and delete waitlist places, delete
     payment screenshots, delete consulting requests).
  2. Sign-in records, one-time links and recovery codes are deleted.
  3. Queued events and jobs that name the person are deleted.
  4. The account row is anonymised: `deleted-<id>@deleted.edurima.com`, empty
     name, no password, no MFA, inactive, `deleted_at` set.
- The row stays so purchase records keep a valid owner; nothing in it identifies
  the person. The same email can sign up again as a new account.
- Admins and instructors get `409 staff_account`: the owner closes staff
  accounts by hand, because the audit log must keep who did what.
- An access token already issued keeps working until it expires (15 minutes at
  most). `/me` refuses it at once, and every refresh fails.

## PDPL 151/2020 checklist

| Requirement | Status | Where |
| --- | --- | --- |
| Lawful basis for each use (contract, legal duty, legitimate interest, consent) | Done | Privacy policy, "Why we use it" |
| Tell people what we collect and why, before we collect it | Done | Privacy policy; sign-up links to it |
| Collect only what we need | Done | No address or ID number collected; phone only if someone adds it to a consulting request; country only from Cloudflare |
| Right of access and a copy | Done | `GET /me/export` |
| Right to correction | Done | Name and language in Settings; email through support |
| Right to erasure | Done | `POST /me/delete` |
| Withdraw marketing consent | Not needed yet | No marketing emails are sent: "tell me when it opens" is one email that the person asked for, and can be taken back; add an unsubscribe before the first one |
| Answer requests within 30 days | Process | `support@edurima.com`, owner answers |
| Retention limits | Done | Table above; purge jobs |
| Security of processing | Done | `docs/architecture/security.md` (ASVS L2, encryption, least privilege) |
| Breach notice to the Data Protection Center within 72 hours, and to people affected | Process | [Incident runbook](../runbooks/incident-response.md) (#154 alerts); owner notifies |
| Processors bound by contract (hosting, email, payments) | To check | Cloudflare, Oracle, Brevo, Paymob terms; lawyer review |
| Transfers outside Egypt with adequate safeguards | To check | Lawyer review of provider locations |
| Data Protection Officer and Center licence, if required by size | To check | Lawyer review |
| Children's data needs a guardian's consent | Built, to check | Consent under 15 is recorded with its text version (`family`); the age is one setting; lawyer review |
