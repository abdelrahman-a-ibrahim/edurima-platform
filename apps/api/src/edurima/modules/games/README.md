# games

Programming and AI games in Edurima NextGen (#406). A game is one self-contained HTML file with its texts, section, ages and place in the list. `docs/games.md` tells people how to make one.

- `models.py`: `Game`. `schemas.py`: bodies. `service.py`: rules, the file, and `play_policy`. `router.py`: every endpoint.

| Endpoint | Who | What |
| --- | --- | --- |
| `GET /catalog/games`, `GET /catalog/games/{slug}` | Everyone | Published games; one with how to play it |
| `GET /games/{slug}/play` | Everyone | The HTML file, for the frame on the game's page; 60 a minute per address |
| `GET/POST /admin/games`, `GET/PUT/DELETE /admin/games/{id}` | Admin | Manage games; publishing needs a file (`missing_file`) and a summary in both languages (`missing_summary`) |
| `PUT /admin/games/{id}/file?name=` | Admin | The file as the request's body: HTML in UTF-8 (`game_type`), 10 MB at most (`game_size`) |
| `GET /admin/games/{id}/play` | Admin | Try a draft |

Every change is in the audit log under `game`.

## Isolation
A game file is code that nobody reviews line by line. Three layers keep it away from the site:

1. The response's own Content-Security-Policy has `sandbox` without `allow-same-origin`: the file gets an origin of its own, so it can't read our cookies or storage or call the API as the visitor, even when its address is opened directly. It may not contact any server.
2. The frame on our page has the same `sandbox` attribute.
3. The web app's `frame-src` allows only the API and Jitsi, so a game can't send its frame to another site.

`SecurityHeadersMiddleware` leaves an endpoint's own policy alone; every other response keeps the strict one.

The file is stored under a new key at every upload, and the old one is deleted after the commit. Games keep no data about players.
