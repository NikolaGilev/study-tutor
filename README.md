# Study Tutor
# !!! AI SLOP ALERT !!!

A personal tutor for every course of a university semester, built on [Claude Code](https://code.claude.com/docs/en/overview).

You put each course's files (lecture slides, course texts, exercise sheets, past exams) in a folder. The tutor reads them, finds out what you already know, and teaches the course one 60–90 minute session at a time from its own material. It trains you for the exam in the form that course's exam really takes: open questions, multiple choice, oral, open book, problem solving or work at a computer. It keeps your scores, a review queue of weak spots and a log of every session, so each session starts where the last one stopped.

You can work with it in two places:

- **The study web app** (`_tutor/app/`): a local browser chat for all your courses. It has answer boxes per sub-question, clickable multiple-choice options, graded answers shown as cards, a drawing pad, photos of paper work from your phone, pasted screenshots, dictation, slide pictures, a focus timer, side chats and flashcards.
- **Claude Code directly**, in a terminal or the VS Code extension, opened in a course folder.

Both run the same tutor with the same rules and update the same progress files.

> **No course material is included.** This repository holds only the tutor kit: the rules, the templates, the file tool and the web app. Your slides, textbooks, exams and progress stay on your computer. The `.gitignore` keeps them out of git.

---

## Contents

- [How it works](#how-it-works)
- [Requirements](#requirements)
- [Installation](#installation)
- [Adding your courses](#adding-your-courses)
- [Starting the study app](#starting-the-study-app)
- [Using Claude Code without the app](#using-claude-code-without-the-app)
- [Commands](#commands)
- [A typical semester](#a-typical-semester)
- [What the tutor writes](#what-the-tutor-writes)
- [Web app features](#web-app-features)
- [Optional: phone alerts, Study Focus and phone camera](#optional-phone-alerts-study-focus-and-phone-camera)
- [Configuration](#configuration)
- [Privacy and security](#privacy-and-security)
- [Customising the tutor](#customising-the-tutor)
- [Starting a new semester](#starting-a-new-semester)
- [Troubleshooting](#troubleshooting)
- [Repository layout](#repository-layout)

---

## How it works

The repository is a **semester folder template**. You clone it once per semester and make one subfolder per course inside it.

```
My Semester/                       ← this repository
├── CLAUDE.md                      ← rules the tutor follows in every course
├── _tutor/                        ← the kit (folders starting with _ or . are not courses)
│   ├── README.md                  ← short user guide (what `help` shows)
│   ├── SETUP.md                   ← how the tutor builds a course plan (setup / sync)
│   ├── EXAM_FORMATS.md            ← how each exam form changes the practice
│   ├── STUDENT.md                 ← how you learn, filled in by the tutor over time
│   ├── templates/                 ← empty course profile, study plan, progress, exam bank
│   ├── tools/materials.py         ← lists, compares, searches and renders course files
│   └── app/                       ← the study web app (server.py + index.html)
│
├── Molecular Biology/             ← a course folder you create (not tracked by git)
│   ├── Lecture 1.pdf
│   ├── Lecture 2.pptx
│   ├── exams/2025 January.pdf
│   ├── CLAUDE.md                  ← course profile, written by the tutor at setup
│   └── study/                     ← plan, progress, exam bank, app data
└── Statistics/
    └── ...
```

Claude Code loads `CLAUDE.md` files automatically: the semester `CLAUDE.md` holds the rules that apply to every course, and each course's own `CLAUDE.md` (the *course profile*) says how that course is examined, which sources count and how to practise. Where the two differ, the course profile wins.

The web app is a small Python server (standard library only). For each message you send, it starts the Claude Code CLI in headless mode (`claude -p`) inside the chosen course folder, streams the reply back to the page and resumes the same Claude session on the next message. The tutor gets file tools (Read, Edit, Write, Glob, Grep) and may run only two shell commands: `materials.py` and the LibreOffice PDF conversion.

```
Browser (127.0.0.1:8765)  ──►  _tutor/app/server.py  ──►  claude -p  (working directory = course folder)
        ▲                                                    │ reads CLAUDE.md, the course files, study/PROGRESS.md
        └──────────────── streamed reply ◄───────────────────┘ writes study/PROGRESS.md, STUDY_PLAN.md, ...
```

---

## Requirements

| What | Needed for | Required? |
|---|---|---|
| **macOS** | Double-click start, notifications, sounds, Study Focus, phone camera name lookup | Recommended. The tutor and the chat should also run on Linux with `python3 server.py`, but this is untested and the macOS-only alerts will not work. |
| **Python 3.9+** | The web app and `materials.py` | Yes. The macOS system Python (`/usr/bin/python3`) works. |
| **Claude Code CLI**, logged in | Everything: it *is* the tutor | Yes. Needs a Claude account with Claude Code access (Pro, Max, Team/Enterprise or an API key). |
| **PyMuPDF** (`pymupdf`) | `materials.py`: reading, searching and outlining PDFs during `setup`, `sync` and every session | Yes, if your courses have PDFs (they almost always do). |
| **Poppler** (`pdftoppm`) | Showing slide pages as pictures in the web app | Recommended. PyMuPDF is used as a fallback if Poppler is missing. |
| **LibreOffice** (`soffice`) | Converting `.pptx` / `.ppt` decks to PDF so the tutor can see their figures and the app can show them | Optional, but needed if lecturers hand out PowerPoint files. |
| **Google Chrome** (or Edge/Safari) | The Dictate button (browser speech recognition) | Optional. Firefox has no speech recognition. |
| **Homebrew** | Easiest way to install Poppler, LibreOffice and Claude Code on a Mac | Optional. |

---

## Installation

### 1. Install Claude Code and log in

Native installer (macOS, Linux, WSL):

```bash
curl -fsSL https://claude.ai/install.sh | bash
```

or with Homebrew:

```bash
brew install --cask claude-code
```

Then open a **new** terminal window, check the install and log in once:

```bash
claude --version
claude            # a browser window opens to sign in; type /exit when you are done
```

The web app looks for `claude` on your `PATH`, then in `/opt/homebrew/bin`, `/usr/local/bin`, `~/.claude/local` and `~/.local/bin`.

> Homebrew installs do not update themselves. Run `brew upgrade claude-code` now and then. The app uses recent CLI flags (`--tools`, `--permission-prompts`, `--include-partial-messages`), so an old version can fail.

### 2. Clone this repository as your semester folder

Pick a name for the semester. The folder can live anywhere, for example in Documents:

```bash
cd ~/Documents
git clone https://github.com/NikolaGilev/study-tutor.git "Semester 1"
cd "Semester 1"
```

(With SSH: `git clone git@github.com:NikolaGilev/study-tutor.git "Semester 1"`.)

If you download the ZIP from GitHub instead of cloning, see [Troubleshooting](#troubleshooting) for making `start.command` double-clickable.

### 3. Install PyMuPDF for the `python3` on your PATH

The tutor runs the file tool as `python3 -I ...`. The `-I` (isolated) flag ignores user site-packages, so **`pip install --user` is not enough**: PyMuPDF has to be installed into the interpreter itself.

```bash
python3 -m pip install pymupdf
python3 -I -c "import pymupdf; print('PyMuPDF', pymupdf.__version__)"   # must print a version
```

If pip refuses with `externally-managed-environment` (Homebrew Python), either install the package anyway:

```bash
python3 -m pip install --break-system-packages pymupdf
```

or put a Python first on your `PATH` that allows it (python.org installer, pyenv or conda), then repeat the check.

### 4. Install Poppler and LibreOffice (recommended)

```bash
brew install poppler                 # pdftoppm: slide pictures in the app
brew install --cask libreoffice      # soffice: .pptx/.ppt → PDF
```

### 5. Check the setup

```bash
python3 -I _tutor/tools/materials.py overview .
```

This should print `Semester folder: ...` and today's date. Once you have courses it shows one block per course.

---

## Adding your courses

1. Make one folder per course inside the semester folder. Any name works, but it must **not** start with `_` or `.` (those are ignored).
2. Put the course's files in it, in any structure:

   | What you have | Where to put it |
   |---|---|
   | Lecture slides, course texts, exercise sheets, solutions | Anywhere in the course folder. |
   | Past exam questions | In the course folder. A subfolder called `exams`, or "exam" in the file name, helps the tutor recognise them. PDFs, photos and typed notes all work. |
   | How the exam works | A file in the course folder (course description, announcement, screenshot), or a few lines typed into `exam info.md`. You can also just tell the tutor. |
   | PowerPoint files | Export to PDF and put the PDF next to the original, or let the tutor convert it with LibreOffice. |
   | A textbook several courses use | Leave it loose in the semester folder and tell the tutor at setup which courses use it. |

3. Run `setup` in that course (from the app or from Claude Code, see below). The tutor lists and sorts every file, asks you a few questions (exam form, what counts as exam material, what you already know; "I don't know yet" is fine) and writes the course plan.

You can add files at any time during the semester. Type `sync` and the tutor takes them in without losing your progress. It also scans for new files at the start of every session.

---

## Starting the study app

**Double-click `_tutor/app/start.command`** in Finder. A Terminal window opens with the server log, and your browser opens http://127.0.0.1:8765/.

Or from a terminal:

```bash
python3 _tutor/app/server.py
```

Then:

1. Pick the course from the menu at the top of the page.
2. A course without a plan shows `setup` as its first command. Click it or type it.
3. After setup, type `start` for the placement test or `next` for session 1.

Keep the Terminal window open while you study. Press `Ctrl+C` in it to stop the app.

**Opening a course directly.** `http://127.0.0.1:8765/?c=<course-id>` opens a course, and so does `python3 _tutor/app/server.py --course "Molecular Biology"`. For a double-clickable shortcut per course, save this as `<course>/study/app/start.command` and run `chmod +x` on it:

```bash
#!/bin/bash
# Double-click to start the study app with this course selected.
cd "$(dirname "$0")/../../../_tutor/app" || exit 1
exec python3 server.py --course "Molecular Biology" "$@"
```

The first start prints what is available: the courses it found (and which are not set up yet), whether the `claude` command was found, whether slide pictures can be shown, and, unless phone features are off, the addresses for the iPhone shortcut and the phone camera.

---

## Using Claude Code without the app

Open a course folder in a terminal or in VS Code with the Claude Code extension and type the same commands:

```bash
cd "$HOME/Documents/Semester 1/Molecular Biology"
claude
> setup
```

Claude Code loads the semester `CLAUDE.md` and the course's `CLAUDE.md` automatically, so the tutor behaves the same as in the app. Drawings in this mode: draw on paper and paste a photo.

In the **semester folder** itself, `status` gives one line per course and suggests what to study today.

> Run a session in one place at a time (the app *or* the terminal), because both update `study/PROGRESS.md`.

---

## Commands

| You type | What happens |
|---|---|
| `setup` | Builds the plan for this course from the files in its folder. |
| `sync` | Takes in new or changed files (lectures, exercise sheets, past exams, exam information) and updates the plan. Progress is kept. |
| `status` | Where you stand: sessions done and mastered, review queue, what comes next, days to the exam. In the semester folder: all courses and what to study today. |
| `start` | The placement test (Session 0). Once per course. |
| `next` | The next session that is not done. |
| `continue` | Resumes a session you stopped in the middle of. |
| `session 7` | That session, even out of order. |
| `review` | Only questions from your review queue. |
| `checkpoint` | The quiz at the end of a block. |
| `mock exam` | A full exam in the real exam's form and conditions. |
| `help` | The command list and where to put files. |

You can also just talk to it: ask to skip or shorten a step, ask for a summary sheet, tell it what the lecturer said is or is not exam material (it writes that into the course profile).

### What a session looks like

1. **Open**: which session, what it covers; a scan for new files.
2. **Review**: 3–5 questions from the review queue.
3. **Pre-check**: 5–6 open questions on the session's objectives, no hints. Each objective is rated solid, shaky or unknown.
4. **Teach**: chunk by chunk through the slides or text, with page references. Worked examples are attempted first, and a recall question follows every chunk.
5. **Exercises**: every listed exercise; you try first, hints one at a time.
6. **Exit check**: 5–6 questions in the exam's form. 80 % or more means the session is mastered; weaker objectives go into the review queue.
7. **Close**: progress, scores and log are written to `study/PROGRESS.md`.

---

## A typical semester

1. **Week 1:** clone the repo, make the course folders, drop in what you have, run `setup` in each course.
2. **Each week:** add the new lecture files and type `sync` (or let the session-start scan find them). Run `next` a few times a week per course.
3. **When you learn something about the exam** (format, allowed aids, what counts): tell the tutor. It goes into the course profile and changes how you practise.
4. **When past exams arrive:** drop them in and `sync`. They are sorted into `study/EXAM_BANK.md` by session, and some are kept back for the mock exam.
5. **Before the exam:** `checkpoint`, `review`, then `mock exam`. `status` in the semester folder tells you which course needs time most.

---

## What the tutor writes

In each course folder:

| File | What it holds |
|---|---|
| `CLAUDE.md` | The course profile: exam form, examinable sources, how to practise, lecturers, rules on AI for graded work. Edit it whenever something is wrong, or tell the tutor. |
| `study/STUDY_PLAN.md` | The session map: page ranges, objectives, exercises, recall prompts, and a list of every file. |
| `study/PROGRESS.md` | Your state: sessions, scores, review queue, session log. The single record of your progress. |
| `study/EXAM_BANK.md` | Past exam questions sorted by session (once you add past exams). |
| `study/materials.json` | The baseline of files the plan knows about (used to detect new files). Leave it alone. |
| `study/notes/` | Summary sheets, only when you ask for one. |
| `study/app/data/` | The app's data for this course: chat and archive, side chats, drawings, photos, screenshots, session clock, flashcard scores, rendered slide images. |
| `study/app/cards/` | Flashcard decks for this course (made by the tutor when you ask). |

Shared across courses: `_tutor/STUDENT.md`, where the tutor writes down how you learn (preferences you ask for, habits it notices). It starts empty. Read it and change anything you disagree with.

---

## Web app features

- **Answer boxes.** When the tutor asks a question with parts (a), (b), (c), the page gives one box per part. A part left blank is asked again, not graded as wrong.
- **Multiple choice.** The options under a question are buttons: click the one you think is right (several when it says "select all that apply"), in the chat or in the answer row. It also works after "Use one box instead", where a click writes a line like "(7b) B". The letter keys and arrows work too.
- **Graded answers.** When the tutor marks your answers, you get a score line and one card per question, mistakes first: a red ✕, the question restated, your answer next to the right one, why yours is wrong and why the right one is right. Right answers are folded away below.
- **Resizable panels.** Drag the bar above the answer area to make it taller or shorter, and the left edge of a side chat to make it wider or narrower. Both sizes are remembered; double-click to reset.
- **Draw.** A drawing pad for structures, diagrams, graphs and derivations. The picture is sent with your answer.
- **Photo.** Shows a QR code; scan it with your phone (same Wi-Fi) to photograph work on paper. The photo is attached to the answer in the open page. See [phone camera](#phone-camera).
- **Screenshots.** Paste a picture into an answer box (⌘V) or drop image files on the page.
- **Dictate.** Speak your answer; the browser's speech recognition writes it into the box with the cursor. The tutor is told which parts were dictated so it reads past misheard words. In Chrome, the first use offers an on-device speech pack for the language; until it is installed, audio goes to the browser's online speech service.
- **Slide pictures.** The tutor can show a PDF page in the chat (needs Poppler or PyMuPDF). `.pptx` decks need a PDF next to them.
- **Progress bar and focus timer.** Each question has a time budget. The app warns at the budget and sends a macOS notification with a sound at twice the budget or after 5 minutes away from the page. It counts working time only (breaks with a resume point stop the clock) and tells the tutor in one short line how long you took.
- **Side chats.** Highlight text in the chat and click **Ask about this** to ask a side question in a separate, read-only session. The main tutor never sees it, and it never changes your progress.
- **Flashcards.** The Flashcards button appears when a course has decks in `study/app/cards/*.json`. You grade each card yourself in both directions; scores are kept in `study/app/data/cards.json` and are not sent to the tutor.

More technical detail is in [`_tutor/app/README.md`](_tutor/app/README.md).

---

## Optional: phone alerts, Study Focus and phone camera

These work on your home Wi-Fi only. The app starts a second listener on port **8766**, protected by a secret key that is created on first start and stored in `_tutor/app/data/phone.key` (git-ignored). Start with `--no-phone` to turn all of this off.

When the app starts it prints:

```
Phone alerts (home Wi-Fi). Addresses for the iPhone shortcuts:
  app opened: http://<your-mac>.local:8766/phone?k=<key>&e=open
  app closed: http://<your-mac>.local:8766/phone?k=<key>&e=close
  test in Safari: http://<your-mac>.local:8766/phone?k=<key>&e=test
Phone camera (photos of work on paper): click Photo in the page and scan the code, or open
  http://<your-mac>.local:8766/snap?k=<key>
```

### Phone alerts (iPhone Shortcuts)

While a study session is running in an open page, opening a distracting app on your iPhone rings your Mac at once and every 2 minutes after. The page shows the time spent on the phone, and the tutor sees the count in its timer line.

1. On the iPhone, open the **test** address in Safari. Your Mac should show "Phone test: your iPhone reached the tutor."
2. In the **Shortcuts** app → **Automation** → **New Automation** → **App** → choose the apps that distract you → **Is Opened** → **Run Immediately**.
3. Add the action **Get Contents of URL** with the **app opened** address. Optionally add `&app=Instagram` at the end so the log names the app.
4. Make a second automation for **Is Closed** with the **app closed** address.

The key stays the same across restarts, so the shortcuts keep working.

### Study Focus (Mac shortcuts)

If you create two shortcuts in the Mac **Shortcuts** app named exactly **`Tutor Focus On`** and **`Tutor Focus Off`** (for example with the **Set Focus** action turning a "Study" Focus or Do Not Disturb on and off), the app runs them when a session starts and ends. At start the server log says whether it found them.

### Phone camera

Click **Photo** in the page (next to Draw, or on an answer part) and scan the QR code with your phone on the same Wi-Fi. Take the photo; it is resized on the phone, appears on the answer in the open page, and you check it and press Send. If the phone cannot reach the page, allow incoming connections for Python in **System Settings → Network → Firewall → Options**.

### Using the chat itself from a phone or tablet

Start with `--lan`. The server then also listens on your local network and prints a URL with a one-time token (`http://<ip>:8765/?t=...`) to open on the other device. The token changes on every start.

---

## Configuration

Command-line options for `server.py` / `start.command`:

| Option | Effect |
|---|---|
| `--course "<folder name>"` | Open that course first. |
| `--no-open` | Do not open the browser. |
| `--lan` | Also listen on the local network (other devices need the printed token URL). |
| `--no-phone` | No phone listener: no phone alerts and no phone camera. |

Environment variables:

| Variable | Default | Effect |
|---|---|---|
| `TUTOR_PORT` | `8765` | Port of the web page. If it is busy, the next nine ports are tried. |
| `TUTOR_PHONE_PORT` | `8766` | Port of the phone listener (the iPhone shortcut has it in its address). |
| `TUTOR_MODEL` | Claude Code's default | Model for the tutor, passed to `claude --model` (for example `opus` or `sonnet`). |
| `TUTOR_SEMESTER` | the folder above `_tutor` | Use the app with another semester folder. |

Example:

```bash
TUTOR_MODEL=opus TUTOR_PORT=9000 python3 _tutor/app/server.py --no-phone
```

---

## Privacy and security

- The page listens on `127.0.0.1` only (unless `--lan`), and every API call must carry a token that changes on every start.
- Course files, chats, drawings and progress never leave your computer except as part of the conversation the Claude Code CLI sends to Anthropic, as with any Claude Code session.
- The tutor's permissions are limited. It can read the semester folder, write in the course folder and edit `_tutor/STUDENT.md`. The only shell commands it can run are `python3 -I <semester>/_tutor/tools/materials.py ...` and `soffice --headless --convert-to pdf ...`; any other command is refused. Side chats can only read.
- The `.gitignore` tracks only the kit. Course folders, loose files in the semester folder and `_tutor/app/data/` are ignored, so a `git push` does not publish slides, textbooks or exams (most of which are copyrighted) or your study data.
- `_tutor/STUDENT.md` is tracked. Once the tutor fills it in, it describes how you study. Do not push it to a public fork if you want to keep that private (`git update-index --skip-worktree _tutor/STUDENT.md` keeps git from noticing your changes).

---

## Customising the tutor

The tutor's behaviour lives in plain Markdown, not in code:

| To change | Edit |
|---|---|
| Rules for every course (session flow, grading, how to teach) | `CLAUDE.md` in the semester folder |
| Rules for one course | That course's `CLAUDE.md` (it wins over the semester rules) |
| How plans are built and synced | `_tutor/SETUP.md` |
| How exam forms change practice | `_tutor/EXAM_FORMATS.md` |
| Your learning preferences | `_tutor/STUDENT.md`, or just tell the tutor |
| The empty course files | `_tutor/templates/` |
| What the app adds to the tutor's instructions | `TUTOR_NOTE` and `SIDE_NOTE` in `_tutor/app/server.py` |

You can also ask the tutor to make the change ("from now on, give me multiple-choice options one per line"). It writes lasting preferences into `STUDENT.md` or the course profile.

When you change the app, keep the "Web app" section of `CLAUDE.md` in step with `TUTOR_NOTE`. Anything the app adds to every tutor turn should stay a one-line tag (like `[timer: ...]`).

---

## Starting a new semester

Clone the repository again into a new folder, or copy two things from the old semester folder: `CLAUDE.md` and `_tutor/`. If you copy, your `_tutor/STUDENT.md` comes along, so the tutor already knows how you work. Then make the course folders and run `setup` in each.

To get updates to the kit in a cloned semester folder: `git pull`. Your course folders are untracked, so they are not touched.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| "The `claude` command was not found" | Install Claude Code (step 1) and check that `claude --version` works in a **new** terminal. If it is installed in an unusual place, add that place to your `PATH`. |
| The chat starts but the tutor fails with an unknown-option error | Your Claude Code is too old for the flags the app uses. Update it (`claude update`, or `brew upgrade claude-code`). |
| `PyMuPDF is not installed for this python3` | Install it into the `python3` on your `PATH`, not with `--user` (step 3). Check with `python3 -I -c "import pymupdf"`. |
| "Slides cannot be shown in the chat" at start | `brew install poppler`, or install PyMuPDF for the Python that runs the server. |
| The tutor cannot see figures in a `.pptx` | Export the deck to PDF next to the original, or install LibreOffice so the tutor can convert it. |
| Double-clicking `start.command` does nothing or macOS blocks it | Run `chmod +x _tutor/app/start.command`. If you downloaded a ZIP, macOS may quarantine it: right-click → **Open** once, or run `xattr -d com.apple.quarantine _tutor/app/start.command`. |
| "No free port between 8765 and 8774" | Another copy is running. Close its Terminal window, or set `TUTOR_PORT`. |
| "port 8766 is in use": phone features off | Another copy is running, or set `TUTOR_PHONE_PORT` (and update the iPhone shortcut's address). |
| The phone cannot open the camera page or the test address | Same Wi-Fi? Allow incoming connections for Python in the macOS firewall. Try the IP address instead of `<name>.local`. |
| Dictate does nothing | Use Chrome, Edge or Safari, and allow the microphone from the icon in the address bar. |
| A course does not appear in the menu | Its folder name must not start with `_` or `.`. Reload the page after creating it. |
| "Course not set up" | Run `setup` in that course. A course counts as set up once it has `study/STUDY_PLAN.md`. |

---

## Repository layout

```
.
├── README.md                  this file
├── CLAUDE.md                  semester rules (loaded by Claude Code in every course)
├── .gitignore                 tracks only the kit
└── _tutor/
    ├── README.md              short user guide
    ├── SETUP.md               building and syncing a course plan
    ├── EXAM_FORMATS.md        practice per exam form
    ├── STUDENT.md             your learning profile (starts empty)
    ├── templates/
    │   ├── COURSE_PROFILE.md
    │   ├── STUDY_PLAN.md
    │   ├── PROGRESS.md
    │   └── EXAM_BANK.md
    ├── tools/
    │   └── materials.py       scan · accept · outline · text · search · render · overview
    └── app/
        ├── server.py          HTTP server, Claude Code runner, timer, phone listener
        ├── index.html         the page
        ├── start.command      double-click launcher (macOS)
        └── README.md          app internals
```

`materials.py` usage (the tutor runs these; you can too):

```bash
python3 -I _tutor/tools/materials.py scan     "<course folder>" [--all] [--flat]
python3 -I _tutor/tools/materials.py accept   "<course folder>"
python3 -I _tutor/tools/materials.py outline  "<file>" [--pages A-B]
python3 -I _tutor/tools/materials.py text     "<file>" [--pages A-B] [--limit N]
python3 -I _tutor/tools/materials.py search   "<file-or-folder>" "<regex>" [--books] [--max N]
python3 -I _tutor/tools/materials.py render   "<pdf>" A-B "<out folder>" [--dpi N]
python3 -I _tutor/tools/materials.py overview "<semester folder>"
```
