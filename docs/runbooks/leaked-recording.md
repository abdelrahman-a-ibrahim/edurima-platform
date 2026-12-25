# Runbook: a paid recording was leaked

Use this when a lesson of a recorded course shows up on Telegram, YouTube, a shared drive or anywhere else. The invisible watermark (#165) can name the account it was copied from.

## Before the first course: switch it on
The watermark is off by default, because it doubles encoding time and storage, and a person should look at the result first.

1. In a test environment set `WATERMARK_ENABLED=true` for the transcoder and upload a real lesson.
2. Watch it full screen on a good monitor, mostly on empty slides. You should see no clouds, no flicker and no change of brightness every few seconds.
3. Record a few minutes with a screen recorder, and film a few minutes with a phone. Trace both with the steps below.
4. When all of that is fine, set `WATERMARK_ENABLED: "true"` in `infra/k8s/values/prod/transcoder.yaml`. Give long videos room there: `writableDirSizeLimit` must hold the source and twice the stream.

Only videos processed after that carry a mark. Upload older ones again.

## Trace a copy
1. Save the leaked file and note where and when you found it. Take screenshots of the page.
2. Find the lesson's video id in the admin panel, under Videos.
3. Run the tool where ffmpeg and the database are available:
   ```sh
   cd apps/api
   uv run python -m edurima.trace VIDEO_ID leaked.mp4
   ```
4. If the screen fills only part of the picture (a phone, or a recorded browser window), give its corners in pixels: top left, top right, bottom left, bottom right.
   ```sh
   uv run python -m edurima.trace VIDEO_ID leaked.mp4 --corners "90,60 1190,80 100,650 1200,640"
   ```

## Read the result
| The tool says | Meaning |
| --- | --- |
| `RESULT: the first account's copy was leaked` | Chance alone would do this less than once in 10,000 |
| `RESULT: not certain` | Do not act on it, even when one account is clearly first |

When it is not certain:
- use a longer piece of the copy: about five minutes of a clean screen recording is the least that can be conclusive, and a film of the screen needs 10 to 15 minutes;
- give the corners;
- if the start looks wrong, find a slide change in both videos and pass `--start` with the second of the lesson where the copy begins (negative when the copy starts earlier);
- check that it is the right lesson.

## Then
The mark names an **account**, not a person. The password may have been stolen. Before any action:
1. Look at the account's sign-ins and the sharing alerts (#168), and ask its owner.
2. A person decides, following the terms of service. The tool blocks nobody.
3. Ask the site to remove the copy.
4. Keep the leaked file, the tool's output and the dates together.
