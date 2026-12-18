# Runbooks

Step-by-step plans for operating Edurima when something needs a human. Follow them instead of improvising, and fix the runbook when reality differs.

| Runbook | Use it when |
| --- | --- |
| [`incident-response.md`](incident-response.md) | Anything goes wrong: outage, security incident, data breach, leaked secret (#155). Severity levels, containment, secret rotation, restore, notifying users and the regulator, post-mortem template |
| [`live-session.md`](live-session.md) | Every live lecture: preparing, joining as moderator, starting, recording, ending, uploading the recording, and what to do when Jitsi fails (#133) |

Planned: database restore (#6), Sealed Secrets and `kubeseal` (#54).
