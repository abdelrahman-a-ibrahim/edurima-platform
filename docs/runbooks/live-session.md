# Running a live lecture (instructor runbook)

> The routine for every live lecture on Edurima's self-hosted Jitsi, from the day before to the upload of the recording. Follow it each time; the checklist at the end fits on one screen. Security background: [`docs/architecture/security.md`](../architecture/security.md) §7.

Everyone enters the room through Edurima with a personal ticket. There is no shareable meeting link: a copied room address is useless to anyone who isn't enrolled. The instructor and admins join as **moderators**; students join as participants with the name on their account, which they can't change.

## 1. The day before

- Check the lecture in **My learning**: date, time (shown in your time zone) and title. Admins fix the schedule in **Admin → Cohorts**; a lecture can't be changed once it has started.
- Students get reminder emails 24 hours and 1 hour before. Nothing to send yourself.
- Prepare slides, demos and terminals. Close chat apps and notifications that could show on a shared screen. Never share a screen that shows passwords, tokens, kubeconfigs or other students' data.
- Set up local recording (section 4) and do a 1-minute test recording.

## 2. Thirty minutes before

1. Use a wired connection if you can, a headset, and Chrome or Edge (best Jitsi support).
2. Restart the browser, then log in to Edurima. Admin and instructor accounts need MFA, and they must log in again 12 hours after each login, so log in fresh now rather than mid-lecture.
3. Joining opens **15 minutes before** the start. Open **My learning** and press **Join** on the lecture.
4. Allow the camera and microphone. Check that you appear as a moderator (a star by your name in the participants list).

## 3. Start the lecture

1. Above the room, under **Lecture controls**, press **Start lecture**. The lecture is marked live.
2. Start your local recording (section 4).
3. Welcome students as they arrive. Ask them to mute when not speaking.

**Moderator tools** (participants list, `⋯` next to a name):
- **Mute** someone, or **Mute everyone** from the participants panel.
- **Remove** (kick) a disruptive participant. Enrolled students can come back with a fresh ticket; for repeated abuse, ask an admin to deactivate the account.
- **Grant moderator** only to a co-instructor or teaching assistant.

**Screen sharing:** press the share button, choose a single window or tab (not the whole screen), and turn on "share audio" only when you play a video.

## 4. Record the lecture

Record on your own computer with OBS Studio (or another screen recorder), not in Jitsi: local recording keeps full quality and doesn't depend on the server.

- Output: **MP4**, H.264 video, AAC audio, 1080p or 720p, 30 fps. A 2-hour lecture at 720p is usually 1–3 GB (the upload limit is 10 GB).
- Record the shared screen and your microphone. Include student audio only if you announced it at the start.
- Stop recording before the closing chat if students speak about personal matters.

## 5. End the lecture

1. Stop the recording.
2. Under **Lecture controls**, press **End for everyone** and confirm. Joining closes for all students, and My learning shows the lecture as ended. If you forget, joining still closes automatically 12 hours after the planned end.
3. Upload the recording the same day: **Admin → Cohorts → the cohort → the lecture → Upload recording** (MP4 only). When it shows "Recording uploaded", students see **Watch recording** in My learning. If you upload a new file, it replaces the old one; **Remove** deletes it.

## 6. When something goes wrong

| Problem | Do this |
| --- | --- |
| A student can't join | They must be logged in and enrolled in this group, and joining must be open. They should press **Try again**, then reload the page. A wrong group or an ended lecture can't be fixed from the room: send them to support@edurima.com |
| You were disconnected | Press **Try again** or reload; the room fetches a new ticket. Students stay in the room meanwhile. Your recording keeps running |
| Bad audio or video for everyone | Turn off your camera first; then lower the video quality (`⋯ → Settings → Video quality`). Ask students to turn off their cameras |
| Jitsi is down for everyone (room doesn't load for 10 minutes) | Keep teaching to your local recording so the content isn't lost. Tell an admin, who follows the [incident runbook](incident-response.md) (SEV1 during a lecture). Upload the recording as usual and agree with the owner on a live make-up Q&A; the admin adds it as a new lecture |
| The lecture can't happen (illness, outage before the start) | Tell an admin before the start. The admin cancels the lecture (students see "cancelled") and schedules a make-up lecture |

**Never** move a lecture to a public meeting link (Zoom, Google Meet, meet.jit.si) on your own: anyone with the link could join, and paid content would leave the platform. Only the owner may decide an emergency alternative.

## Checklist

- [ ] Day before: schedule checked, slides ready, notifications off, test recording done
- [ ] 30 min before: wired, headset, fresh login, joined, moderator star visible
- [ ] Start: **Start lecture** pressed, recording running
- [ ] During: share a window, not the whole screen; no secrets on screen
- [ ] End: recording stopped, **End for everyone** pressed
- [ ] Same day: MP4 uploaded, "Recording uploaded" shown
