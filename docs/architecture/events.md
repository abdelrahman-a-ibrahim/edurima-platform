# Domain events catalogue

Modules communicate through events published with the transactional outbox (`core.queue.outbox.publish_event`). Each event is delivered at least once to every subscribing job, so **handlers must be idempotent**. Payloads hold ids and small values only. Event and job payloads are **redacted** after use, so one-time tokens don't stay at rest.

| Topic | Published by | Payload | Subscribers (job kind) |
| --- | --- | --- | --- |
| `auth.verification_requested` | auth (sign-up, resend) | `user_id`, `email`, `name`, `locale`, `token`, `expires_hours` | `notifications.send_verification_email` |
| `auth.password_reset_requested` | auth (forgot password) | `user_id`, `email`, `name`, `locale`, `token`, `expires_minutes` | `notifications.send_password_reset_email` |
| `auth.own_email_requested` | auth (a student of 18 adds an email to a guardian's or school's account) | `user_id`, `email`, `name`, `locale`, `token`, `expires_hours` | `notifications.send_own_email` |
| `auth.new_email_requested` | auth (change email; sent to the new address) | `user_id`, `email`, `name`, `locale`, `token`, `expires_hours` | `notifications.send_new_email` |
| `auth.email_change_announced` | auth (change of email asked for or done; sent to the old address) | `user_id`, `email`, `name`, `locale`, `new_email` (masked), `done` | `notifications.send_email_change` |
| `auth.second_step_changed` | auth (two-step sign-in turned on, off or reset) | `user_id`, `email`, `name`, `locale`, `on` | `notifications.send_second_step_email` |
| `auth.new_browser` | auth (sign-in from a browser new to the account) | `user_id`, `email`, `name`, `locale`, `student` (a child, when a guardian reads it), `browser`, `system`, `at` | `notifications.send_new_browser_email` |
| `auth.password_changed` | auth (change password, reset confirm) | `user_id`, `email`, `name`, `locale` | `notifications.send_password_changed_email` |
| `billing.order_paid` | billing (`mark_paid`) | `order_id`, `user_id` (who paid), `student_id` (who gets the course), `item_type`, `item_id`, `amount_minor`, `currency` | (receipt email, #110) |
| `leads.received` | leads (public form) | `lead_id`, `kind`, `name`, `email`, `company`, `phone`, `team_size`, `message`, `lead_locale` | `notifications.send_lead_received` |

Add a row whenever a new topic or subscriber is introduced (same PR).
