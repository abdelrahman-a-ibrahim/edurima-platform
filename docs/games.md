# Making a game for Edurima NextGen

A game is **one HTML file** with everything inside it: styles, code, pictures and sounds. An admin uploads it on the **Games** page of the admin panel, tries it there, and publishes it. Nothing in the code of the platform changes.

Start from [`examples/robot-path.html`](examples/robot-path.html), a small complete game that follows every rule below.

## Rules
| Rule | Why |
| --- | --- |
| One `.html` file, 10 MB at most, saved as UTF-8 | It is downloaded on phones, once per visit |
| Pictures, sounds and fonts are inside the file (`data:` addresses) | The game can't load anything from the internet |
| Fits any screen: from 320 px wide, and in full screen | The frame is as wide as the page |
| Works with touch and with the keyboard | Half of the visitors have no keyboard |
| Reads the language from the address: `?lang=ar` or `?lang=en` | The same file serves both |
| Teaches one idea, for one age group, in 5 to 10 minutes | That is how the sections are organised |
| Asks for no name, age or anything else about the player | Players can be 9 years old |

## What a game can't do
The game runs in an isolated frame, because it is code that children open. So these don't work, by design:

- Requests to any server (`fetch` to an address, web fonts, analytics, ads)
- `localStorage`, `sessionStorage`, IndexedDB and cookies: **using them stops the game with an error**. Keep the score in a variable; it starts again on every visit
- Links to other sites, pop-ups, `alert`, `confirm`, `prompt`, forms and downloads
- The camera, the microphone and the location

Workers, WebAssembly, WebGL, canvas, Web Audio and `eval` work, so games exported by most engines do too, if they are exported as a single file. With Vite, use `vite-plugin-singlefile`.

## The language
```js
const ar = new URLSearchParams(location.search).get("lang") !== "en";
document.documentElement.lang = ar ? "ar" : "en";
document.documentElement.dir = ar ? "rtl" : "ltr";
```

Write Modern Standard Arabic, as on the rest of the site. A board with directions (left, right) keeps `dir="ltr"`, so a move to the right is to the right in both languages.

## Adding it to the site
1. Admin panel, **Games**, **Add a game**: titles, summaries and how to play in both languages, the section (programming or AI), the ages.
2. Upload the file, press **Play** and try it in both languages.
3. Tick **Published** and save. It appears on `/nextgen/games` and on the page of its ages.

A newer file replaces the old one for everybody at once. The rules of the frame are in `apps/api/src/edurima/modules/games/service.py` (`play_policy`).
