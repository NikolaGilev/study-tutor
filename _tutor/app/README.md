# Study tutor app

A local browser chat that runs the semester tutor (Claude Code CLI) for every course in the semester folder. Python standard library only; one page (`index.html`) and one server (`server.py`).

## Start

- Double-click `start.command`, or run `python3 server.py`. The page opens at http://127.0.0.1:8765/.
- Pick the course from the menu at the top. `?c=<course-id>` in the address opens a course directly; `--course "<folder name>"` opens it at start.
- Options: `--no-open`, `--lan` (a phone on the same Wi-Fi, with the printed token URL), `--no-phone`, `TUTOR_PORT`, `TUTOR_PHONE_PORT`, `TUTOR_MODEL`, `TUTOR_SEMESTER` (another semester folder).

## Where things are

| Path | What |
|---|---|
| `server.py` | HTTP server, course list, tutor and side-chat turns, focus timer, phone listener (iPhone shortcut and the phone camera page, with its QR code), flashcards. `TUTOR_NOTE` and `SIDE_NOTE` are what the app adds to the tutor's instructions. |
| `index.html` | The page: chat, answer boxes per sub-question, multiple-choice buttons, graded-answer cards, drawing pad, phone photos, pasted screenshots, dictation, slide pictures, progress bar, focus timer, side chats, flashcards. The server fills in the token and the course list. |
| `data/` | Shared by all courses: `phone.key` (in the iPhone shortcut's address) and `app.json` (the course opened last). |
| `<course>/study/app/data/` | One course's chat, archive, side chats, drawings and phone photos, `progress.json`, `pace.json`, `phone.json`, `cards.json`, rendered slides (a cache). |
| `<course>/study/app/cards/` | One course's flashcard decks (`*.json`) and their pictures (`img/<deck>/`). |

A course is any folder of the semester folder whose name does not start with `_` or `.`. It counts as set up once it has `study/STUDY_PLAN.md`.

## Phone camera

**Photo** (next to Draw, and on every answer part) shows a QR code. Scan it with the iPhone on the same Wi-Fi: the camera page opens (`/snap` on the phone listener, port 8766, the same key as the shortcut). A photo taken there is shrunk to about 1600 px on the phone, waits in the server's memory (at most 8, for 30 min), and is attached to the answer by the open page; the student checks it and presses Send. It needs the phone listener, so not with `--no-phone`. If the phone cannot reach the page, allow incoming connections for Python in the macOS firewall.

## Screenshots

⌘V in an answer box attaches a picture on the clipboard (a screenshot taken with ⌘⌃⇧4, a copied image); dropping image files anywhere on the page does the same. Pasted or dropped on a part's box, it answers that part, and the part can be changed on the attachment. If the clipboard also holds text (Word, Excel and PowerPoint add a picture of copied text), the text is pasted instead. Each picture is scaled to at most 2000 px and sent as PNG, or as JPEG if the PNG would be over 1.5 MB. An answer carries at most 6 pictures (the server's limit). The tutor gets a "[Screenshot ...]" block.

## Dictation

**Dictate** turns speech into text with the browser's speech recognition (Chrome, Edge or Safari; not Firefox). The text goes into the box with the cursor, and the dictation moves with the cursor to another box once the phrase in progress is written. In part mode, Enter moves to the next part. Esc, **Stop dictating** or Send ends it, and so does 3 minutes without speech. The language is chosen next to **Stop dictating** and remembered. In Chrome the first click asks Chrome to install its on-device speech pack for that language; once it is installed, recognition runs on the Mac. Until then, and in other browsers, the audio goes to the browser's online speech service (Google's for Chrome). The first use asks for the microphone; if it was refused, allow it from the icon in the address bar. The tutor is told which boxes were dictated (`[dictated: (a), (c)]`) so it reads through misheard words.

## Multiple choice and graded answers

A part whose nested list lines start with A, B, C … in order is multiple choice (point 7 of `TUTOR_NOTE`). The option lines in the tutor's latest message become clickable, and the part's answer row gets letter buttons; both show the same choice. A part whose own line ends in "A … · B … · C …" gets full option buttons in its row instead. One option per part, several when the question says "all that apply". The options stay clickable after "Use one box instead": a click writes or changes the line "(7b) B" in the box, a typed line like that shows as picked, and switching back to part by part puts each line into its part. Keys on an option button: its letter picks it and moves to the next part, Enter picks the focused one, the arrows move between options, ⌘Enter sends. "Add a reason" opens a box for a reason; it is open from the start when the question asks for more than the letter ("…, and why?"). The tutor gets "(2) B", "(2) A, C" or "(2) B — reason".

The tutor's marks come in a fenced ```` ```grade ```` block (point 8): one item per part, `(label) right|wrong|partial [points]`, then `Q:`, `You:`, `Answer:`, `Why not:`, `Why:` lines. The page shows the score with a chip per part (click one to jump to its card), a card per mistake (red ✕, the question, the student's answer next to the right one, why theirs is wrong, why the right one is right), and the right answers folded away below. `detectParts` and `gradeHTML` are in the pure part of `index.html`.

## Answer area and side chat size

The bar above the answer area sets how tall it may grow (default 45 % of the window, at most 85 %): drag it, or focus it and press ↑/↓. While the answers fit, dragging up changes nothing.

The left edge of the side chat sets its width (default 420 px, at least 300 px): drag it, or focus it and press ←/→. Next to the chat on a wide window, the chat keeps at least 480 px.

Both sizes are remembered in the browser; double-click the bar or the edge to go back to the default.

## What the tutor may do in the app

The tutor runs in the course folder with Read, Edit, Write, Glob and Grep. Through `--settings` it may also read the whole semester folder, edit `_tutor/STUDENT.md`, run `python3 -I "<semester>/_tutor/tools/materials.py" ...` and `soffice --headless --convert-to pdf ...`. Any other shell command is refused. Side chats are read-only.

## Rules for changing the app

- The rules the tutor follows are in the semester `CLAUDE.md` and the course's `CLAUDE.md`; the "Web app" section of the semester `CLAUDE.md` describes this app to the tutor. Keep it in step with `TUTOR_NOTE`.
- Anything the app adds to every tutor turn must stay a one-line tag (like `[timer: ...]`).
- The session clock counts working time only; `gap_credit` in `server.py` and `paceMinutes` in `index.html` must count the same way.
