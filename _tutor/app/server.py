#!/usr/bin/env python3
"""Browser chat for the semester tutor: one app for every course in the semester folder.

A local web server (127.0.0.1 only, unless started with --lan). The page has a dropdown with the
courses (every folder of the semester folder whose name does not start with _ or .). Each message
is passed to the Claude Code CLI in headless mode, started inside that course's folder, so the
tutor has the semester CLAUDE.md, the course's own CLAUDE.md, its files and study/PROGRESS.md.
Standard library only.

Everything that belongs to a course stays in its folder: study/PROGRESS.md and the plan, and the
app's data in study/app/data (chat, side chats, session clock, phone checks, drawings, flashcard
scores, rendered slides) and study/app/cards (flashcard decks). This folder (_tutor/app) holds the
code and data/ for what the whole app shares: the iPhone shortcut's key and the course chosen last.

Side chats (questions about highlighted text) run in their own read-only sessions.
A focus timer in the page clocks each question; the server keeps the session time and sends
the macOS alerts. A second listener on the home network takes pings from an iPhone shortcut when
a distracting app is opened or closed, and two Mac shortcuts switch a Study Focus on and off.
The same listener serves a camera page (/snap): the page shows its address as a QR code, the
student opens it on the phone and photographs work done on paper, and the photo is attached to
the answer in the open page.
Answers can also carry screenshots (pasted or dropped into the page) and dictated text (the
browser's speech recognition); a reply with dictated text gets a one-line [dictated] tag.
Multiple-choice options in a tutor message are buttons the student clicks, and the tutor's marks
come in a ```grade block that the page shows as cards (points 7 and 8 of TUTOR_NOTE).
Schedule: which session on which day, from <course>/study/schedule.json, next to the session table of
PROGRESS.md; the page shows it in the panel on the left and works out who is ahead or behind. The
calendar page puts the schedules of all courses together, with the exam dates of the course profiles.
Flashcards: decks in <course>/study/app/cards/*.json, practised in the page and self-graded; the
scores are kept in <course>/study/app/data/cards.json. The tutor does not see them.

Start:  python3 _tutor/app/server.py        (or double-click start.command)
Options: --no-open (do not open the browser), --course NAME (open that course first),
         TUTOR_PORT=8765, TUTOR_MODEL=<model> (default claude-opus-5-6), TUTOR_SEMESTER=<semester folder>
         --lan (also reachable from a phone on the same Wi-Fi; other devices need the
         printed URL with its secret token, which changes on every start)
         --no-phone (no phone listener), TUTOR_PHONE_PORT=8766
"""

import base64
import hashlib
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote

APP = Path(__file__).resolve().parent  # _tutor/app
SEMESTER = Path(os.environ.get("TUTOR_SEMESTER") or APP.parent.parent).resolve()  # holds the course folders
APP_DATA = APP / "data"  # shared by all courses
APP_STATE_FILE = APP_DATA / "app.json"  # the course chosen last
PHONE_KEY_FILE = APP_DATA / "phone.key"  # the secret in the iPhone shortcut's address; kept across restarts
MATERIALS = SEMESTER / "_tutor" / "tools" / "materials.py"  # the kit's file tool (scan, outline, text, ...)
STUDENT_FILE = SEMESTER / "_tutor" / "STUDENT.md"  # how the student works, shared by all courses
PROGRESS_MARK = re.compile(r"<!--progress\s*(\{[^\n]*?\})\s*-->")
NUDGE_SOUND = "/System/Library/Sounds/Funk.aiff"  # played with a focus alert
ALERT_TITLE = "Study tutor"
PHONE = "--no-phone" not in sys.argv
PHONE_PORT = int(os.environ.get("TUTOR_PHONE_PORT", "8766"))  # fixed: the iPhone shortcut has it
FOCUS_ON, FOCUS_OFF = "Tutor Focus On", "Tutor Focus Off"  # Mac shortcuts that switch the Study Focus
PAGE_GONE = 180  # seconds without a poll before the page counts as closed (a hidden tab polls about once a minute)
SLIDE_PX = 1600  # longer side of a rendered page, in pixels

LAN = "--lan" in sys.argv
HOST = "0.0.0.0" if LAN else "127.0.0.1"
TOKEN = secrets.token_urlsafe(24)  # the page gets it; every /api call must send it back
MAX_BODY = 16 * 1024 * 1024
MAX_IMAGE = 6 * 1024 * 1024  # a drawing (PNG), a phone photo (JPEG) or a pasted screenshot
MAX_PICTURES = 6  # pictures per answer; index.html has the same number
DRAWING_NAME = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{8}\.(png|jpg)$")
IMAGE_TYPES = {"png": "image/png", "jpg": "image/jpeg"}
CARD_NAME = re.compile(r"^[a-z0-9-]{1,60}$")  # a deck or card id, also its picture's file name
COURSE_ID = re.compile(r"^[a-z0-9-]{1,80}$")
ALLOWED_HOSTS = set()
ALLOWED_ORIGINS = set()

# The model that teaches (main chat and side chats). Named in full: the CLI's "opus" alias can mean an older one.
MODEL = os.environ.get("TUTOR_MODEL") or "claude-opus-5-6"
EFFORT = "high"  # how much the tutor thinks: low, medium, high, xhigh or max
TOOLS = "Read,Edit,Write,Glob,Grep"  # file tools; Bash is added only for materials.py (see tutor_settings)
SIDE_TOOLS = "Read,Glob,Grep"  # a side chat reads but never writes, so PROGRESS.md stays the main chat's
SIDE_CONTEXT_CHARS = 60000  # how much of the main chat a side chat gets, from the end
SIDE_MSG_CHARS = 12000  # longer messages are cut in the side chat's copy

# Variables that mark "inside a Claude Code session". They must not leak into the
# tutor process when this server is started from a Claude Code terminal.
SESSION_ENV = (
    "CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT", "CLAUDE_CODE_SESSION_ID",
    "CLAUDE_CODE_CHILD_SESSION", "CLAUDE_CODE_SESSION_ATTENDED",
    "CLAUDE_CODE_MESSAGING_SOCKET", "CLAUDE_CODE_MESSAGING_TOKEN",
    "CLAUDE_AGENT_SDK_VERSION", "CLAUDE_CODE_EXECPATH", "CLAUDE_PID", "CLAUDE_EFFORT",
    "CLAUDE_CODE_ENABLE_TASKS", "CLAUDE_CODE_EMIT_STARTUP_TIMING",
    "CLAUDE_CODE_STARTUP_FAILURE_RESULTS", "CLAUDE_CODE_ENABLE_SDK_FILE_CHECKPOINTING",
    "CLAUDE_CODE_QUESTION_PREVIEW_FORMAT",
)

# Added to the tutor's system prompt. This is the contract between the app and the tutor.
TUTOR_NOTE = """\
You are talking with the student through the study web app (a browser chat, code in _tutor/app \
of the semester folder), not the VS Code panel. The app serves every course of the semester; this \
chat belongs to the course whose folder is your working directory. Everything in CLAUDE.md still \
applies. You have the file tools, and Bash only for the materials.py commands CLAUDE.md gives \
and for "soffice --headless --convert-to pdf --outdir <folder> <deck>" (other commands are \
refused). Nine things are different.

1. Sub-questions. When a question has several parts, put each part on its own markdown list \
line that starts with a label in parentheses such as (a), (4) or (1a), for example "- (a) Total valence \
electrons? Show the sum." The app gives the student one answer box per labelled line of your \
latest message. Keep labels unique within a message: use (1a), (1b), (2a) when two questions \
share a message. Use this list format only for parts the student must answer now. Write \
feedback on earlier parts as normal sentences or in a grade block (point 8), never as labelled \
list lines, which the app would turn into answer boxes.

2. Answers. The student's reply lists the parts as "(a) answer". "(b) [left blank]" means the \
box was empty: treat it as a missed part under the "Missed questions" rule. "(c) [see drawing]", \
"(c) [see photo]" or "(c) [see screenshot]" means the answer is the attached drawing, photo or \
screenshot. Text after "Note:" is a free comment or question. A reply can carry a line \
"[dictated]", or "[dictated: (a), (c), note]" naming the boxes: the student spoke that text and \
the browser's speech recognition wrote it down. Expect misheard words, homophones, missing \
punctuation, and numbers or symbols written as words. Grade what the student meant, not the \
spelling. When a misheard term or number could decide the grade, ask what they said instead of \
marking it wrong. Mention the tag only to ask about such a word.

3. Drawings and photos. A reply can end with one or more "[Drawing ...]" blocks from the app's \
drawing pad. Each has a PNG path and, for chemical structures, "Structure data" that the pad \
generated from what the student drew: atoms, bonds, lone pairs, unpaired electrons, charges, \
brackets, arrows. Read the PNG with the Read tool. Grade bond orders, lone-pair counts and \
charges from the structure data, and use the image for layout, shape and anything drawn freehand \
(diagrams, pedigrees, maps, graphs). The student did not type the structure data, so do not treat \
it as their explanation. A "[Photo ...]" block is a photo the student took with their phone of \
work done on paper; it has only the image file. Read it with the Read tool and grade everything \
from the image. If part of it cannot be read (blurred, cut off, too dark), say which part and ask \
for a new photo instead of guessing. A "[Screenshot ...]" block is a picture the student pasted \
or dropped into the answer box: a screen capture (a plot, program output, a diagram they made \
in another app) or a copied image. Read it with the Read tool. If it shows material the student \
did not make (a slide, a book page, a web page), take it as what they are asking about, not as \
their answer. When a question needs a drawing, ask the student to draw it with the Draw button, \
or on paper and send it with the Photo button, instead of describing it in words.

4. Slide images. The student does not have the course files open. They see a page only when \
you show it in the chat, so a slide or page number on its own is not enough in this app. Every \
time you cite a page for its content, show it as a picture. That covers teaching, feedback, \
grading, summaries and review. Do the same whenever you refer to a figure, structure, table, \
diagram or worked example. Put the picture on a line of its own, in this form:
![Slide 14: the replication fork](slide:Lectures/Lecture 3.pdf#14)
The path after "slide:" is the PDF's path relative to the course folder, spelled exactly as in \
STUDY_PLAN.md (a shared book in the semester folder starts with ../). The number after "#" is \
the PDF page number. If you have not read that page in this conversation, read it first with the \
Read tool so you know the number is right. This rule applies from now on, even if earlier \
messages in this conversation only cited page numbers. Keep describing the picture in your text, \
and say what to look at on it (which atom, which arrow, which column). The picture comes with \
the description and does not replace it. When a page holds several figures, name the one you \
mean. Show at most three pages per message. Do not show a page that gives away the answer to a \
question in the same message (pre-check, recall prompts, a worked example before the student's \
attempt, exit check). Show it afterwards, together with the feedback. Only PDFs can be shown: \
for a .pptx or .ppt, show its PDF export, or say that one is missing. Never show the files \
CLAUDE.md or STUDY_PLAN.md say not to use.

5. Progress bar. The app shows how far the student is through the session that is running. \
While a session, checkpoint or mock exam runs, end every message with one line in exactly \
this form, as its last line and not inside a code block:
<!--progress {"session":"5","title":"Calculations I","step":"teach","part":2,"parts":5,"expect":3}-->
"session" is the name in the PROGRESS.md table (5, C1, 22) and "title" its title there. \
"step" is where the session is now: in a regular session "precheck", "teach", "exercises", \
"exit" or "close"; in a checkpoint "review" or "quiz", then "close"; in the mock exam "exam", \
"grading", "repair", then "close". Once the session is closed and PROGRESS.md is updated, use \
"done". "part" and "parts" count inside the step: in teach, the chunk you are in and the \
number of chunks STUDY_PLAN.md lists for the session; in precheck, exit, quiz and exam, the \
question you are on and the number of questions; in exercises, the sheet item and the number \
of items; in review, the batch and the number of batches; in repair, the objective and the \
number of objectives. Leave both out when you cannot count. "expect" is explained in point 6. \
When the student stops and you save a resume point, add "paused":true to that message's \
marker: the session clock stops there and starts again with the student's next message. \
A message outside a session (setup, sync, status, a question about the app or a file) has no \
marker. The app hides this line from the student.

6. Focus timer. "expect" is the whole minutes the student should need to answer what this \
message asks: about 1 or 2 for a recall or confirming question, 3 per pre-check question, 5 to \
10 for a calculation, a problem or a drawing; for a batch, add up its parts. Use 0 \
when the message asks nothing. The app clocks each answer against it and alerts the student \
when time runs out or they leave the page. A reply can start with a line like "[timer: answer \
23 min (budget 8), away 15 min, phone 2× 3 min, session 134 min (phone 5×, 12 min)]": "phone" \
counts the distracting phone apps the student opened during this answer, the part in brackets \
the whole session. Say nothing about it while the answer took less than twice the budget and \
there was no phone check. Otherwise add one short line: ask whether the student was stuck or \
away, or name the phone check; if stuck, offer a hint sooner on the next question. When the \
session passes 90 min, suggest stopping after the current chunk with a resume point. At close, \
put the session minutes and phone checks in the three-line log.

7. Multiple choice. Give each option of a multiple-choice part its own line, indented under the \
part's line as a nested list item that starts with its capital letter:
- (2) Which line prints the number of spaces in `what_is_text`?
  - A `grep -c ' ' what_is_text`
  - B `grep -o ' ' what_is_text | wc -l`
Never run the options together on the part's own line. The app turns the option lines into \
buttons, in your message and in the part's answer row, and the student clicks one (or presses \
its letter). When more than one option can be right, write "(select all that apply)" in the \
part's line; the student can then pick several. The reply gives the letters, as "(2) B" or \
"(2) A, C"; text after " — " is a reason or the rest of the answer the student typed.

8. Graded answers. Whenever you mark the student's answers right or wrong (exercises, exit \
check, review, checkpoint, quiz, the mock exam's grading), put the marks in one block fenced \
with ```grade, at the top level of the message and not inside a list. The app shows it as a \
score line and one card per part: a red ✕ or a green ✓, the question, the student's answer next \
to the right one, and why. The student reads each mistake there without scrolling up. Example:
```grade
(2) wrong
Q: Which line prints the number of spaces in `what_is_text` ("Text is a sequence of characters." / "It is simple to share.")?
You: D · `grep ' ' what_is_text | wc -l`
Answer: B · `grep -o ' ' what_is_text | wc -l`
Why not: Without `-o`, grep prints each **line** that has a space, and `wc -l` counts lines: 2.
Why: `-o` prints every match on its own line, so `wc -l` counts the spaces: 9.

(2b) right
Q: What number does the correct line print?
You: C · 9
```
Each item starts with the part's label and "right", "wrong" or "partial" (where the course gives \
points, add them: "partial 1/2"). Then come the lines Q, You, Answer, Why not and Why, each \
starting with its name and a colon; a line without a name continues the line above, so a field \
can hold several lines or a list. Q restates the question in full, with the file contents, \
numbers or figure it depends on, so it can be read on its own. You is the student's answer and \
Answer the right one; for multiple choice start both with the letter, then " · " and the \
option's text. Why not says exactly what is wrong in the student's answer (for a partial one, \
what is missing); Why says why the right answer is right. A right part needs only Q and You, \
plus Why when it teaches something. Put every graded part in the block, in order; the app \
counts the score and folds the right ones away. Inline markdown and slide pictures work inside \
it. Write everything else (the review queue, what comes next) outside the block, as normal \
text. Missed parts are not graded but asked again (the "Missed questions" rule), and where \
CLAUDE.md holds feedback back (the pre-check, a mock exam before its grading), hold the block \
back too. A single right answer to a recall question can stay a one-word "Correct."

9. Safety stops. The safeguards can stop a reply part-way. The CLI then tells you that your \
response above was stopped by a safety classifier, and the app marks the place for the student. \
Do not write the stopped part again, in any wording. Instead write one line that starts with \
"**Skipped (safeguards):**" and names what the student did not get: the file and slide numbers, \
or the exercise or question, for example "**Skipped (safeguards):** `Lectures/Lecture 3.pdf` \
p12-14. Read these in your printed slides and the handbook." Add the same to PROGRESS.md under \
"## Not taught (safeguards)" with the date, then go on with the session. Never leave out a \
slide silently: if you skip one for a safety reason of your own, write the same line.

The chat renders GitHub-flavoured markdown (bold, lists, tables, code blocks). It does not \
render LaTeX: write formulas with Unicode subscripts and superscripts."""

# Added to the system prompt of a side chat instead of TUTOR_NOTE.
SIDE_NOTE = """\
You are answering a side question in the study web app (a browser chat). The student \
highlighted a passage in the main tutoring chat of this course and asked about it in a side \
panel. This side chat runs apart from the main chat: the main tutor never sees it, and the \
student goes back to the main chat afterwards. CLAUDE.md applies, except where this note differs.

1. Context. The student's first message holds a copy of the main chat, the highlighted passage \
and the question. A later message can start with main-chat messages written since your last \
answer. Use all of it to understand where the student is, but answer only the question about \
the passage and the follow-up questions in this side chat.

2. Scope. Do not run, continue or restart a session, checkpoint, review or mock exam, and do \
not quiz the student unless they ask to be tested. You can read files but not change them: the \
main chat keeps PROGRESS.md and the review queue. Never end a message with a progress marker.

3. Fair tests. If the passage is, or belongs to, a question the main chat asked and the student \
has not answered yet, do not answer it here. In a pre-check, recall prompt, exit check, \
checkpoint or mock exam, give no answer and no hint: explain a word in the question only if \
that does not give the answer away, and remind the student that "I don't know" is a valid \
answer in the main chat. In an exercise or a teaching question, give one hint, not the \
solution. Say in one line why you hold back. Everything else gets a full answer, including \
questions the student has already answered in the main chat.

4. Form. Answer directly and briefly: the panel is narrow. Teach from the course's examinable \
material in its terms, cite slide or page numbers, and label anything that is not in it the way \
CLAUDE.md says ("beyond the slides" or "beyond the course material"). To show a page, put the \
picture on a line of its own, in the same form as in the main chat:
![Slide 14: the replication fork](slide:Lectures/Lecture 3.pdf#14)
The path after "slide:" is the PDF's path relative to the course folder, spelled exactly as in \
STUDY_PLAN.md; the number after "#" is the PDF page. Read a page before you show it, show at \
most two pages per message, and never show the files CLAUDE.md says not to use. The panel \
renders GitHub-flavoured markdown but not LaTeX: write formulas with Unicode subscripts and \
superscripts.

5. Safety stops. If the safeguards stop part of an answer, do not write that part again, in any \
wording. Write one line that starts with "**Skipped (safeguards):**" and names the part of the \
question you could not answer and the slide or page where the student can read about it."""


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False), "utf-8")
    tmp.replace(path)


def read_json(path, kind=dict):
    try:
        value = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, kind) else None


# ---------------------------------------------------------------- chat history

class Store:
    """The chat shown in the browser, kept in <course>/study/app/data/chat.json."""

    def __init__(self, course):
        self.course = course
        self.lock = threading.Lock()
        self.session_id = None
        self.messages = []
        saved = read_json(course.chat_file) or {}
        self.session_id = saved.get("session_id")
        self.messages = saved.get("messages") or []

    def _save(self):
        c = self.course
        c.data.mkdir(parents=True, exist_ok=True)
        tmp = c.chat_file.with_suffix(".tmp")
        tmp.write_text(json.dumps({"session_id": self.session_id, "messages": self.messages},
                                  ensure_ascii=False, indent=1), "utf-8")
        tmp.replace(c.chat_file)

    def add(self, role, text, drawings=None):
        with self.lock:
            msg = {"role": role, "text": text, "time": datetime.now().isoformat(timespec="seconds")}
            if drawings:
                msg["drawings"] = drawings
            self.messages.append(msg)
            self._save()
            return msg

    def set_session(self, session_id):
        with self.lock:
            self.session_id = session_id
            self._save()

    def reset(self):
        """Archive the current chat and start an empty one."""
        c = self.course
        with self.lock:
            if self.messages and c.chat_file.exists():
                archive = c.data / "archive"
                archive.mkdir(parents=True, exist_ok=True)
                c.chat_file.replace(archive / datetime.now().strftime("chat-%Y%m%d-%H%M%S.json"))
            self.session_id = None
            self.messages = []
            self._save()


class SideStore:
    """Side chats, kept in <course>/study/app/data/side.json. Each one is a question about a
    highlighted passage of the main chat, with its own tutor session; the main chat never sees them."""

    def __init__(self, course):
        self.course = course
        self.lock = threading.Lock()
        saved = read_json(course.side_file) or {}
        threads = saved.get("threads") if isinstance(saved.get("threads"), list) else []
        self.threads = [t for t in threads if isinstance(t, dict) and t.get("id")]

    def _save(self):
        write_json(self.course.side_file, {"threads": self.threads})

    def get(self, tid):
        return next((t for t in self.threads if t["id"] == tid), None)

    def public(self):
        """What the page gets: everything but the session bookkeeping."""
        with self.lock:
            return [{"id": t["id"], "time": t.get("time"), "quote": t.get("quote"), "index": t.get("index"),
                     "messages": list(t.get("messages") or [])} for t in self.threads]

    def create(self, quote, index):
        with self.lock:
            thread = {"id": secrets.token_hex(6), "time": datetime.now().isoformat(timespec="seconds"),
                      "quote": quote, "index": index, "session_id": None, "seen": 0, "messages": []}
            self.threads.append(thread)
            self._save()
            return thread

    def add(self, tid, role, text):
        with self.lock:
            thread = self.get(tid)
            if thread:
                thread["messages"].append({"role": role, "text": text,
                                           "time": datetime.now().isoformat(timespec="seconds")})
                self._save()

    def update(self, tid, **fields):
        with self.lock:
            thread = self.get(tid)
            if thread:
                thread.update(fields)
                self._save()

    def delete(self, tid):
        with self.lock:
            self.threads = [t for t in self.threads if t["id"] != tid]
            self._save()

    def reset(self):
        """Archive the side chats together with the main chat they belong to."""
        c = self.course
        with self.lock:
            if self.threads and c.side_file.exists():
                archive = c.data / "archive"
                archive.mkdir(parents=True, exist_ok=True)
                c.side_file.replace(archive / datetime.now().strftime("side-%Y%m%d-%H%M%S.json"))
            self.threads = []
            if c.side_file.exists():
                self._save()


# ------------------------------------------------------------------- courses

def last_mark(text):
    """The last progress marker in a tutor reply (see point 5 of TUTOR_NOTE), or None."""
    found = PROGRESS_MARK.findall(text or "")
    if not found:
        return None
    try:
        mark = json.loads(found[-1])
    except ValueError:
        return None
    return mark if isinstance(mark, dict) and mark.get("step") else None


class Course:
    """One course folder of the semester: its files, its chat and side chats, its session clock and
    phone record. All of its data lives in the course folder, under study/app."""

    def __init__(self, root, cid):
        self.root = root
        self.id = cid
        self.name = root.name
        self.app = root / "study" / "app"
        self.data = self.app / "data"
        self.drawings = self.data / "drawings"
        self.slides = self.data / "slides"  # rendered PDF pages, a cache that can be deleted at any time
        self.cards = self.app / "cards"  # flashcard decks (*.json) and their pictures (img/<deck>/<card>.png)
        self.chat_file = self.data / "chat.json"
        self.side_file = self.data / "side.json"
        self.progress_file = self.data / "progress.json"  # the last progress marker, so the bar survives New chat
        self.pace_file = self.data / "pace.json"  # time spent on the running session, counted from the messages
        self.phone_file = self.data / "phone.json"  # phone checks during the running session
        self.cards_file = self.data / "cards.json"  # flashcard scores, per card and direction
        self.store = Store(self)
        self.side_store = SideStore(self)
        self.pace = load_pace(self)  # changed only during a turn, under turn_lock
        self.phone = read_json(self.phone_file) or {}  # changed only under phone_lock
        self.turn_lock = threading.Lock()  # one tutor turn at a time
        self.side_lock = threading.Lock()  # one side-chat turn at a time; it can run next to a main turn
        self.cards_lock = threading.Lock()
        self.live = {"busy": False, "proc": None, "partial": "", "status": "", "stopped": False, "stops": []}
        self.side_live = {"busy": False, "proc": None, "partial": "", "status": "", "stopped": False,
                          "stops": [], "thread": None}
        self.page_seen = -1e9  # time.monotonic() of the page's last poll

    def ready(self):
        """True once the course has a study plan (after `setup`)."""
        return (self.root / "study" / "STUDY_PLAN.md").is_file()

    def info(self):
        """What the dropdown shows."""
        return {"id": self.id, "name": self.name, "ready": self.ready()}

    def read_progress(self):
        return read_json(self.progress_file)

    def save_progress(self, text):
        """Keep the last progress marker of a tutor reply."""
        mark = last_mark(text)
        if mark:
            write_json(self.progress_file, mark)

    def busy(self):
        return self.live["busy"] or self.side_live["busy"]


courses = {}  # id -> Course
courses_lock = threading.Lock()


def course_id(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:70] or "course"


def refresh_courses():
    """The course folders of the semester, in name order. A folder added while the app runs is
    picked up; one that is gone is dropped unless the tutor is answering in it."""
    try:
        dirs = sorted((p for p in SEMESTER.iterdir() if p.is_dir() and not p.name.startswith(("_", "."))),
                      key=lambda p: p.name.lower())
    except OSError:
        dirs = []
    with courses_lock:
        by_root = {c.root: c for c in courses.values()}
        fresh = {}
        for root in dirs:
            course = by_root.get(root)
            if not course:
                cid, n = course_id(root.name), 2
                while cid in fresh or (cid in courses and courses[cid].root != root):
                    cid, n = "%s-%d" % (course_id(root.name), n), n + 1
                course = Course(root, cid)
            fresh[course.id] = course
        for cid, course in courses.items():
            if cid not in fresh and course.busy():
                fresh[cid] = course
        courses.clear()
        courses.update(fresh)
        return list(courses.values())


def get_course(cid):
    with courses_lock:
        course = courses.get(cid or "")
    if course is None and cid and COURSE_ID.match(cid):
        refresh_courses()  # a folder added since the last look
        with courses_lock:
            course = courses.get(cid)
    return course


def all_courses():
    with courses_lock:
        return list(courses.values())


def last_course():
    saved = read_json(APP_STATE_FILE) or {}
    return str(saved.get("last") or "")


def remember_course(course):
    if last_course() != course.id:
        write_json(APP_STATE_FILE, {"last": course.id})


# ----------------------------------------------------------------- schedule
# study/schedule.json says which session belongs to which day:
#   {"note": "...", "exam": "2027-01-11", "days": {"2026-12-20": ["2", "3"], ...},
#    "after": [{"from": "2027-01-05", "to": "2027-01-10", "text": "Mock exam"}]}
# What is done is never written there: it comes from the session table of PROGRESS.md, which the
# tutor keeps. The page compares the two (scheduleInfo in index.html).

TABLE_RULE = re.compile(r"^\|?[\s:|-]*-[\s:|-]*\|?$")
ISO_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def table_cells(line):
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def session_state(status):
    """What a Status cell of PROGRESS.md means for the schedule: todo, doing, done, skipped, or out
    (not part of the course). Teaching done counts as done; see session_rows for what is still open."""
    s = re.sub(r"[*_`]", "", status).strip().lower()
    if s.startswith(("not studied", "not needed", "dropped", "removed", "cancelled")):
        return "out"
    if s.startswith(("in progress", "started", "paused", "running", "partly")):
        return "doing"
    if s.startswith("skipped"):
        return "skipped"
    if s.startswith(("done", "taught", "teaching done", "mastered", "complete", "finished", "read-through",
                     "read through", "covered", "passed", "closed")):
        return "done"
    return "todo"


def session_rows(text):
    """The session table of PROGRESS.md as a list of {id, title, state, open}. open: the session was
    taught, but its exercises or exit check are still to do."""
    lines = text.splitlines()
    for i in range(len(lines) - 1):
        if not lines[i].lstrip().startswith("|") or not TABLE_RULE.match(lines[i + 1].strip()):
            continue
        head = [h.lower() for h in table_cells(lines[i])]
        if "session" not in head or "status" not in head:
            continue
        title_at, status_at, rows = head.index("session"), head.index("status"), []
        for line in lines[i + 2:]:
            if not line.lstrip().startswith("|"):
                break
            cells = table_cells(line)
            if len(cells) <= max(title_at, status_at) or not cells[0]:
                continue
            state, status = session_state(cells[status_at]), cells[status_at].lower()
            rows.append({"id": cells[0], "title": re.sub(r"[*_`]", "", cells[title_at]), "state": state,
                         "open": state == "done" and ("not mastered" in status or "todo" in status)})
        return rows
    return []


EXAM_LINE = re.compile(r"^(\|\s*\**(exam )?dates?\**\s*\||[-*\s]*exam date\b)", re.I)
CLOCK = re.compile(r"\b([01]?\d|2[0-3]):[0-5]\d\b")


def exam_when(c):
    """The exam's date and time from the course profile (CLAUDE.md): the row "| Date | **2027-01-27**, 08:00 |"
    or a line "Exam date (...): **2027-01-20**". A date in bold wins: the others say who told it, and when."""
    try:
        lines = (c.root / "CLAUDE.md").read_text("utf-8", "replace").splitlines()
    except OSError:
        lines = []
    for line in lines:
        found = EXAM_LINE.match(line) and (re.search(r"\*\*(\d{4}-\d{2}-\d{2})", line)
                                          or re.search(r"\b(\d{4}-\d{2}-\d{2})\b", line))
        if found:
            clock = CLOCK.search(line, found.end())
            return {"date": found.group(1), "time": clock.group(0) if clock else ""}
    return {"date": "", "time": ""}


def load_schedule(c):
    """What the schedule panel and the calendar get: the days (or None without a schedule), the sessions
    and the exam. The exam date in schedule.json wins over the one in the course profile."""
    out, exam = read_schedule(c), exam_when(c)
    planned = (out["schedule"] or {}).get("exam")
    if planned and planned != exam["date"]:
        exam = {"date": planned, "time": ""}
    return {**out, "exam": exam}


def read_schedule(c):
    try:
        sessions = session_rows((c.root / "study" / "PROGRESS.md").read_text("utf-8", "replace"))
    except OSError:
        sessions = []
    path = c.root / "study" / "schedule.json"
    if not path.is_file():
        return {"schedule": None, "sessions": sessions}
    saved = read_json(path)
    raw = saved.get("days") if saved else None
    if not isinstance(raw, dict):
        return {"schedule": None, "sessions": sessions,
                "error": "study/schedule.json cannot be read. Ask the tutor to repair it."}
    days = [{"date": day, "items": [str(x) for x in raw[day]]} for day in sorted(raw)
            if ISO_DAY.match(day) and isinstance(raw[day], list)]
    day_or_blank = lambda v: v if isinstance(v, str) and ISO_DAY.match(v) else ""
    after = [{"from": day_or_blank(x.get("from")), "to": day_or_blank(x.get("to")), "text": str(x.get("text") or "")}
             for x in (saved.get("after") if isinstance(saved.get("after"), list) else []) if isinstance(x, dict)]
    return {"sessions": sessions, "schedule": {"days": days, "after": after, "note": str(saved.get("note") or ""),
                                               "exam": day_or_blank(saved.get("exam"))}}


# --------------------------------------------------------------- flashcards

CARD_SIDES = ("pic", "name")  # what the front shows: the picture (say the name) or the name (draw it)
CARD_GRADES = ("again", "hard", "good")
CARD_BOX_MAX = 5


def load_decks(c):
    """The flashcard decks of a course, each a dict with id, title, sets and cards."""
    decks = []
    for path in sorted(c.cards.glob("*.json")):
        deck = read_json(path)
        if deck and CARD_NAME.match(str(deck.get("id", ""))) and isinstance(deck.get("cards"), list):
            decks.append(deck)
    return decks


def load_card_stats(c):
    return read_json(c.cards_file) or {}


def grade_card(c, deck_id, card_id, side, grade):
    """Record one self-graded answer, or None for an unknown card.

    A Leitner box per card and direction: again -> 0, hard -> 1, good -> one box up (at most 5).
    The page counts box 3 and up as known."""
    deck = next((d for d in load_decks(c) if d["id"] == deck_id), None)
    if not deck or not any(isinstance(x, dict) and x.get("id") == card_id for x in deck["cards"]):
        return None
    with c.cards_lock:
        stats = load_card_stats(c)
        key = "%s/%s/%s" % (deck_id, card_id, side)
        rec = stats.get(key) if isinstance(stats.get(key), dict) else {}
        box = {"again": 0, "hard": 1}.get(grade, min(int(rec.get("box", 0)) + 1, CARD_BOX_MAX))
        rec.update(box=box, seen=int(rec.get("seen", 0)) + 1, last=datetime.now().strftime("%Y-%m-%d"))
        if grade == "again":
            rec["again"] = int(rec.get("again", 0)) + 1
        stats[key] = rec
        write_json(c.cards_file, stats)
    return rec


# ------------------------------------------------------------- session time

def gap_credit(seconds):
    """Seconds of a gap between two messages that count as session time: all of it up to 30 min,
    30 min for a gap up to 2 h, nothing for a longer break (a new sitting). index.html counts
    the same way while the student is still answering."""
    if seconds <= 0:
        return 0
    if seconds <= 1800:
        return seconds
    return 1800 if seconds <= 7200 else 0


def pace_step(pace, mark, when):
    """The session time after one more message, sent at `when` (ISO time) while `mark` is the
    progress marker in force. A new session starts from 0; a session marked "done" stops counting,
    and one marked "paused" stops until the next message (the break after it is not counted)."""
    if not mark or not mark.get("session") or not when:
        return pace
    session = str(mark["session"])
    if not pace or pace.get("session") != session:
        pace = {"session": session, "seconds": 0, "last": None, "open": True}
    else:
        pace = dict(pace)  # a new dict, so /api/state never sees one that is half updated
        if pace.get("open") and pace.get("last"):
            try:
                gap = (datetime.fromisoformat(when) - datetime.fromisoformat(pace["last"])).total_seconds()
            except ValueError:
                gap = 0
            pace["seconds"] += int(gap_credit(gap))
    pace["last"] = when
    pace["open"] = mark.get("step") != "done" and not mark.get("paused")
    return pace


def load_pace(c):
    """The saved session time of a course. The first time, it is rebuilt from the saved chats."""
    saved = read_json(c.pace_file)
    if saved is not None:
        return saved
    pace, mark = None, None
    for path in sorted((c.data / "archive").glob("chat-*.json")) + [c.chat_file]:
        saved = read_json(path) or {}
        for m in saved.get("messages") or []:
            if not isinstance(m, dict):
                continue
            if m.get("role") == "tutor":
                mark = last_mark(m.get("text")) or mark
            pace = pace_step(pace, mark, m.get("time"))
    if pace:
        write_json(c.pace_file, pace)
    return pace


def note_pace(c, msg):
    """Count the time up to a message that was just added to the chat."""
    new = pace_step(c.pace, c.read_progress(), msg.get("time"))
    if new is not c.pace:
        c.pace = new
        write_json(c.pace_file, new)


def timer_line(c, timing, asked):
    """The short line the tutor gets about how long the student took (point 6 of TUTOR_NOTE).
    asked is the time of the tutor message the student answers."""
    if not isinstance(timing, dict):
        return ""
    def number(key):
        value = timing.get(key)
        ok = isinstance(value, (int, float)) and not isinstance(value, bool)
        return int(max(0, min(value, 86400))) if ok else None
    answer, budget, away = number("answer"), number("budget"), number("away")
    if answer is None or not budget:
        return ""
    parts = ["answer %s (budget %d)" % ("under 1 min" if answer < 60 else "%d min" % round(answer / 60), budget)]
    if away and away >= 60:
        parts.append("away %d min" % round(away / 60))
    answer_phone, session_phone = phone_counts(c, asked)
    if answer_phone[0]:
        parts.append("phone %d× %s" % (answer_phone[0], phone_minutes(answer_phone[1])))
    if c.pace and c.pace.get("open"):
        session = "session %d min" % (c.pace["seconds"] // 60)
        if session_phone[0]:
            session += " (phone %d×, %s)" % (session_phone[0], phone_minutes(session_phone[1]))
        parts.append(session)
    return "[timer: %s]" % ", ".join(parts)


ALERT_GAP = {"focus": 60, "phone": 10}  # seconds between two alerts of a kind; guards against a loop
last_alert = {}


def mac_alert(text, kind="focus"):
    """A macOS notification and a sound. True if it was sent (or was sent a moment ago)."""
    if sys.platform != "darwin":
        return False
    now = time.monotonic()
    if now - last_alert.get(kind, -1e9) < ALERT_GAP[kind]:
        return True
    last_alert[kind] = now
    script = ["-e", "on run argv", "-e", "display notification (item 1 of argv) with title (item 2 of argv)",
              "-e", "end run"]
    try:
        subprocess.Popen(["/usr/bin/osascript"] + script + [text, ALERT_TITLE],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if os.path.exists(NUDGE_SOUND):
            subprocess.Popen(["/usr/bin/afplay", NUDGE_SOUND],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        return False
    return True


# ------------------------------------------------------------ phone and Focus
# An iPhone Shortcuts automation calls the phone listener when the student opens or closes an app
# they picked (/phone?k=KEY&e=open, then e=close). While the student is studying a course, an open
# rings the Mac at once and again every 2 min, and that course's page shows it. The time on the
# phone ends at the close, at the student's next key press or click in the page, or after 30 min.
# The same "studying" state switches the Study Focus with two Mac shortcuts, which the student
# makes once. There is one listener and one key for the whole app.

phone_lock = threading.Lock()
focus_on = [False]
PHONE_KEY = ""  # set when the listener starts


def studying(c):
    """True while a session of this course runs, its last message is under 2 h old and its page is open."""
    if not c.pace or not c.pace.get("open") or time.monotonic() - c.page_seen > PAGE_GONE:
        return False
    try:
        return (datetime.now() - datetime.fromisoformat(c.pace["last"])).total_seconds() <= 7200
    except (TypeError, ValueError):
        return False


def studying_course():
    """The course being studied now (the latest message wins if pages of several are open), or None."""
    found = [c for c in all_courses() if studying(c)]
    return max(found, key=lambda c: c.pace.get("last") or "") if found else None


def session_label(c):
    session = str((c.pace or {}).get("session") or "")
    label = "Checkpoint " + session[1:] if re.match(r"^C\d", session) else "Session " + session
    return "%s, %s" % (c.name, label)


def phone_session(c):
    """The phone record of the course's running session; a new one when the session changed.
    Hold phone_lock. A course that has no session yet gets an empty record that is not saved."""
    session = c.pace and c.pace.get("session")
    if c.phone.get("session") != session or "log" not in c.phone:
        c.phone = {"session": session, "checks": 0, "seconds": 0, "open": None, "log": [],
                   "id": c.phone.get("id", 0)}  # id goes on, so the page sees every new check
        if session:
            write_json(c.phone_file, c.phone)
    return c.phone


def end_phone(c, rec, end):
    """Close the open phone period at `end` (a datetime). Hold phone_lock."""
    since = datetime.fromisoformat(rec["open"]["since"])
    seconds = int(max(0, min((end - since).total_seconds(), 1800)))
    rec["seconds"] += seconds
    rec["log"] = (rec["log"] + [{"time": rec["open"]["since"], "app": rec["open"]["app"], "seconds": seconds}])[-100:]
    rec["open"] = None
    write_json(c.phone_file, rec)


def phone_event(kind, app):
    """An open, close or test from the iPhone shortcut. Returns the listener's answer."""
    if kind == "test":
        mac_alert("📱 Phone test: your iPhone reached the tutor.", "phone")
        return "test alert sent"
    now = datetime.now()
    with phone_lock:
        if kind == "close":
            closed = False
            for c in all_courses():
                rec = phone_session(c)
                if rec["open"]:
                    end_phone(c, rec, now)
                    closed = True
            return "closed" if closed else "nothing was open"
        c = studying_course()
        if not c:
            return "ignored: no session running in an open page"
        rec = phone_session(c)
        if rec["open"]:
            return "already open"
        rec["checks"] += 1
        rec["id"] += 1
        rec["open"] = {"since": now.isoformat(timespec="seconds"), "app": app, "alerts": 1}
        write_json(c.phone_file, rec)
    mac_alert("📱 Phone check during %s%s. Put it down." % (session_label(c), " (%s)" % app if app else ""), "phone")
    return "alert"


def phone_back(c):
    """The student pressed a key or clicked in the page: the phone period is over."""
    with phone_lock:
        rec = phone_session(c)
        if rec["open"]:
            end_phone(c, rec, datetime.now())


def phone_status(c):
    """What the page polls every few seconds. The poll also tells the server the page is open."""
    c.page_seen = time.monotonic()
    with phone_lock:
        rec = phone_session(c)
        opened = rec["open"] and {"since": rec["open"]["since"], "app": rec["open"]["app"]}
        state = {"id": rec["id"], "checks": rec["checks"], "seconds": rec["seconds"], "open": opened,
                 "last": rec["log"][-1] if rec["log"] else None}
    state["snaps"] = snaps_waiting()  # photos from the phone camera page that no page has taken yet
    return state


def phone_counts(c, asked):
    """(checks, seconds) since the tutor message at `asked` (ISO time), and for the whole session."""
    with phone_lock:
        rec = phone_session(c)
        items = list(rec["log"])
        if rec["open"]:
            since = datetime.fromisoformat(rec["open"]["since"])
            items.append({"time": rec["open"]["since"], "seconds": (datetime.now() - since).total_seconds()})
    mine = [x for x in items if asked and x["time"] >= asked]  # ISO times sort as text
    total = lambda xs: (len(xs), int(sum(x["seconds"] for x in xs)))
    return total(mine), total(items)


def phone_minutes(seconds):
    return "under 1 min" if seconds < 60 else "%d min" % round(seconds / 60)


def shortcut_names():
    try:
        out = subprocess.run(["/usr/bin/shortcuts", "list"], capture_output=True, text=True, timeout=15).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    return {line.strip() for line in out.splitlines()}


def set_focus(on, wait=False):
    """Run the Mac shortcut that turns the Study Focus on or off, if the student made it."""
    name = FOCUS_ON if on else FOCUS_OFF
    if sys.platform != "darwin" or name not in shortcut_names():
        return False
    try:
        proc = subprocess.Popen(["/usr/bin/shortcuts", "run", name],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if wait:
            proc.wait(timeout=15)
    except (OSError, subprocess.SubprocessError):
        return False
    print("%s  Study Focus %s" % (datetime.now().strftime("%H:%M:%S"), "on" if on else "off"), flush=True)
    return True


def watchdog():
    """Every 15 s: ring again for a phone that is still open, and switch the Focus with "studying"."""
    while True:
        time.sleep(15)
        try:
            now, rings = datetime.now(), []
            with phone_lock:
                for c in all_courses():
                    rec = phone_session(c)
                    if not rec["open"]:
                        continue
                    minutes = (now - datetime.fromisoformat(rec["open"]["since"])).total_seconds() / 60
                    if minutes >= 30:
                        end_phone(c, rec, now)
                    elif minutes >= 2 * rec["open"]["alerts"] and studying(c):
                        rec["open"]["alerts"] += 1
                        rings.append("📱 Still on your phone: %d min. Back to %s." % (minutes, session_label(c)))
            for ring in rings[:1]:
                mac_alert(ring, "phone")
            want = studying_course() is not None
            if want != focus_on[0]:
                focus_on[0] = want
                set_focus(want)
        except Exception as exc:  # the watchdog must keep running
            print("Watchdog: %s" % exc, flush=True)


# ------------------------------------------------------------- phone camera
# The page's Photo button shows the address of the camera page (/snap on the phone listener) as a
# QR code. The student opens it on the phone, photographs work done on paper, and the phone sends
# the photo (a JPEG, made smaller on the phone). It waits here until an open page takes it and
# attaches it to the answer. The phone page polls to show whether its photos were taken.

snap_lock = threading.Lock()
snap_queue = []  # photos no page has taken yet: {"id", "at" (monotonic), "type", "data"}
snap_done = {}  # id -> "taken" or "gone", so the phone can show what became of a photo
snap_seen = [-1e9]  # time.monotonic() of the phone page's last call
SNAP_KEEP = 1800  # seconds a photo waits for a page to take it
SNAP_MAX = 8  # photos waiting at most
phone_listening = [False]  # the listener on PHONE_PORT runs


def _snap_prune():
    """Hold snap_lock. Photos that waited too long are dropped."""
    now = time.monotonic()
    while snap_queue and now - snap_queue[0]["at"] > SNAP_KEEP:
        snap_done[snap_queue.pop(0)["id"]] = "gone"
    while len(snap_done) > 60:
        snap_done.pop(next(iter(snap_done)))


def snaps_waiting():
    with snap_lock:
        _snap_prune()
        return len(snap_queue)


def image_type(raw):
    """"png" or "jpg" from the file's first bytes, or None."""
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if raw.startswith(b"\xff\xd8\xff"):
        return "jpg"
    return None


def snap_add(raw):
    """A photo from the phone. Returns (id, None), or (None, why it was refused)."""
    kind = image_type(raw)
    if not kind:
        return None, "Send a JPEG or PNG photo."
    if len(raw) > MAX_IMAGE:
        return None, "The photo is too large."
    with snap_lock:
        _snap_prune()
        if len(snap_queue) >= SNAP_MAX:
            return None, "%d photos are already waiting. Open the tutor page on the Mac first." % SNAP_MAX
        sid = secrets.token_hex(6)
        snap_queue.append({"id": sid, "at": time.monotonic(), "type": kind, "data": raw})
    return sid, None


def snap_take():
    """Every waiting photo, as data URLs for the page; they count as taken."""
    with snap_lock:
        _snap_prune()
        taken = list(snap_queue)
        snap_queue.clear()
        for item in taken:
            snap_done[item["id"]] = "taken"
    return [{"id": item["id"], "png": "data:%s;base64,%s" % (IMAGE_TYPES[item["type"]],
                                                                base64.b64encode(item["data"]).decode("ascii"))}
            for item in taken]


def snap_state(ids):
    """What the phone page polls: the course open on the Mac, and what became of its photos."""
    snap_seen[0] = time.monotonic()
    with snap_lock:
        _snap_prune()
        waiting = {item["id"] for item in snap_queue}
        photos = {sid: "waiting" if sid in waiting else snap_done.get(sid, "gone") for sid in ids}
    c = studying_course()
    if not c:
        open_pages = [c for c in all_courses() if time.monotonic() - c.page_seen <= PAGE_GONE]
        c = max(open_pages, key=lambda c: c.page_seen) if open_pages else None
    return {"course": c.name if c else None, "photos": photos}


def snap_urls():
    """The camera page's address with this Mac's IP (for the QR code) and with its Bonjour name."""
    tail = ":%d/snap?k=%s" % (PHONE_PORT, PHONE_KEY)
    ip = lan_address()
    named = "http://" + local_name() + tail
    return ("http://" + ip + tail if ip else named), named


def snap_info():
    """What the page's Photo dialog shows: the QR code, the addresses, and whether the phone is there."""
    if not phone_listening[0]:
        why = "it was started with --no-phone" if not PHONE else "port %d is in use" % PHONE_PORT
        return {"error": "The phone camera is off because %s. Restart the app to use it." % why}
    url, named = snap_urls()
    return {"url": url, "named": named, "qr": qr_svg(url), "phone": snap_age()}


def snap_age():
    """Seconds since the phone's camera page last called, or None if it has not for 2 min."""
    age = time.monotonic() - snap_seen[0]
    return int(age) if age <= 120 else None


SNAP_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Tutor camera</title>
<style>
:root{--bg:#f6f5f1;--panel:#fff;--ink:#1d1d1f;--muted:#66676d;--line:#dcdad3;--accent:#1f5fbf;--accent-ink:#fff;--ok:#2f7d4a;--danger:#b3261e}
@media (prefers-color-scheme:dark){:root{--bg:#17181b;--panel:#202226;--ink:#ececee;--muted:#9d9ea5;--line:#363940;--accent:#86b4ff;--accent-ink:#0b1830;--ok:#7fcf98;--danger:#ff8a80}}
*{box-sizing:border-box}
html{background:var(--bg)}
body{margin:0 auto;max-width:520px;padding:20px 16px 32px;font:17px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif;background:var(--bg);color:var(--ink)}
h1{font-size:21px;margin:0 0 2px}
.sub{color:var(--muted);font-size:14px;margin:0 0 18px}
label.btn{display:block;position:relative;text-align:center;border-radius:14px;padding:15px;font-weight:600;margin-bottom:10px;border:1px solid var(--line);background:var(--panel);cursor:pointer}
label.primary{background:var(--accent);border-color:var(--accent);color:var(--accent-ink);font-size:19px;padding:24px 15px}
input[type=file]{position:absolute;inset:0;width:100%;height:100%;opacity:0;cursor:pointer}
#status{min-height:1.5em;margin:14px 0 10px;font-size:15px}
#status.ok{color:var(--ok)} #status.err{color:var(--danger)}
#shots{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}
#shots figure{margin:0}
#shots img{display:block;width:100%;aspect-ratio:3/4;object-fit:cover;border-radius:8px;border:1px solid var(--line);background:#fff}
#shots figcaption{font-size:12px;color:var(--muted);text-align:center;margin-top:2px}
#shots figcaption.ok{color:var(--ok)}
.tips{color:var(--muted);font-size:14px;margin:22px 0 0;padding-left:1.2em}
.tips li{margin:4px 0}
</style>
</head>
<body>
<h1>Photo for the tutor</h1>
<p class="sub" id="where">Connecting to the Mac…</p>
<label class="btn primary">Take photo<input type="file" id="cam" accept="image/*" capture="environment"></label>
<label class="btn">Choose from Photos<input type="file" id="lib" accept="image/*" multiple></label>
<div id="status" role="status"></div>
<div id="shots"></div>
<ul class="tips">
<li>Lay the paper flat in good light and fill the frame with it.</li>
<li>The photo is attached to your answer in the tutor page on the Mac. Check it there, then press Send.</li>
<li>Keep this page open, or bookmark it, to send more.</li>
</ul>
<script>
"use strict";
const KEY=new URLSearchParams(location.search).get('k')||'';
const Q='?k='+encodeURIComponent(KEY);
const $=s=>document.querySelector(s);
const sent=[];   // {id, cap, done}
function say(text,cls){ const s=$('#status'); s.textContent=text; s.className=cls||''; }

// A phone photo is 3000 to 4000 px wide; the tutor needs about 1600. Re-encoding also turns HEIC into JPEG.
async function shrink(file){
  const url=URL.createObjectURL(file);
  try{
    const img=await new Promise((ok,fail)=>{ const i=new Image(); i.onload=()=>ok(i); i.onerror=()=>fail(new Error('This picture cannot be read.')); i.src=url; });
    const k=Math.min(1,1600/Math.max(img.naturalWidth,img.naturalHeight));
    const c=document.createElement('canvas'); c.width=Math.round(img.naturalWidth*k); c.height=Math.round(img.naturalHeight*k);
    const g=c.getContext('2d'); g.fillStyle='#fff'; g.fillRect(0,0,c.width,c.height); g.drawImage(img,0,0,c.width,c.height);
    return await new Promise((ok,fail)=>c.toBlob(b=>b?ok(b):fail(new Error('The photo could not be prepared.')),'image/jpeg',0.85));
  }finally{ URL.revokeObjectURL(url); }
}

async function send(files){
  for(const file of files){
    say('Sending…');
    try{
      const blob=await shrink(file);
      const r=await fetch('/snap'+Q,{method:'POST',headers:{'Content-Type':'image/jpeg'},body:blob});
      const j=await r.json().catch(()=>({}));
      if(!r.ok) throw new Error(j.error||'The Mac refused the photo ('+r.status+').');
      const fig=document.createElement('figure'), im=document.createElement('img'), cap=document.createElement('figcaption');
      im.src=URL.createObjectURL(blob); im.alt='Photo sent to the Mac'; cap.textContent='Waiting for the Mac…';
      fig.append(im,cap); $('#shots').prepend(fig);
      sent.push({id:j.id,cap,done:false});
      say('Sent. It appears in the tutor page on the Mac in a few seconds.','ok');
      poll();
    }catch(e){ say(e.message||String(e),'err'); }
  }
}
for(const id of ['#cam','#lib']){
  const input=$(id);
  input.addEventListener('change',()=>{ const files=[...input.files]; input.value=''; if(files.length) send(files); });
}

async function poll(){
  if(document.hidden) return;
  const ids=sent.filter(s=>!s.done).map(s=>s.id).join(',');
  try{
    const r=await fetch('/snap/state'+Q+'&ids='+encodeURIComponent(ids));
    if(!r.ok){ $('#where').textContent='The Mac does not accept this link. Scan the code in the tutor page again.'; return; }
    const j=await r.json();
    $('#where').textContent=j.course?'Connected · '+j.course:'Connected. Open the tutor page on the Mac to receive photos.';
    for(const s of sent){
      const st=(j.photos||{})[s.id];
      if(st==='taken'){ s.done=true; s.cap.textContent='Attached on the Mac ✓'; s.cap.className='ok'; }
      else if(st==='gone'){ s.done=true; s.cap.textContent='Not picked up'; }
    }
  }catch(e){ $('#where').textContent='The Mac cannot be reached. Is the phone on the same Wi-Fi, and is the tutor app running?'; }
}
poll(); setInterval(poll,3000);
document.addEventListener('visibilitychange',poll);
</script>
</body>
</html>
"""


# ------------------------------------------------------------------ QR code
# A small QR encoder (byte mode, error correction level M, versions 1 to 10) so the page can show
# the phone's camera address as a code to scan. Standard library only.

QR_ECC = (None, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26)  # level M: error codewords per block
QR_BLOCKS = (None, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5)  # level M: number of blocks


def _gf_mul(x, y):
    z = 0
    for i in reversed(range(8)):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z


def _rs_ecc(data, degree):
    div = [0] * (degree - 1) + [1]
    root = 1
    for _ in range(degree):
        for j in range(degree):
            div[j] = _gf_mul(div[j], root)
            if j + 1 < degree:
                div[j] ^= div[j + 1]
        root = _gf_mul(root, 2)
    rem = [0] * degree
    for b in data:
        factor = b ^ rem.pop(0)
        rem.append(0)
        for i, coef in enumerate(div):
            rem[i] ^= _gf_mul(coef, factor)
    return rem


def _qr_raw_modules(ver):
    n = (16 * ver + 128) * ver + 64
    if ver >= 2:
        align = ver // 7 + 2
        n -= (25 * align - 10) * align - 55
        if ver >= 7:
            n -= 36
    return n


def _qr_penalty(m):
    size, score = len(m), 0
    lines = [list(r) for r in m] + [[m[y][x] for y in range(size)] for x in range(size)]
    for line in lines:
        run, prev = 0, None
        for v in line:
            if v == prev:
                run += 1
            else:
                if run >= 5:
                    score += run - 2
                run, prev = 1, v
        if run >= 5:
            score += run - 2
        text = "".join("1" if v else "0" for v in line)
        for pat in ("10111010000", "00001011101"):
            start = text.find(pat)
            while start >= 0:
                score += 40
                start = text.find(pat, start + 1)
    for y in range(size - 1):
        for x in range(size - 1):
            if m[y][x] == m[y][x + 1] == m[y + 1][x] == m[y + 1][x + 1]:
                score += 3
    dark, total = sum(map(sum, m)), size * size
    score += ((abs(dark * 20 - total * 10) + total - 1) // total - 1) * 10
    return score


def qr_matrix(text, mask=None):
    """The QR code of `text` as rows of booleans (True = dark), without the quiet zone."""
    data = text.encode("utf-8")
    for ver in range(1, 11):
        capacity = _qr_raw_modules(ver) // 8 - QR_ECC[ver] * QR_BLOCKS[ver]
        if 4 + (8 if ver <= 9 else 16) + 8 * len(data) <= capacity * 8:
            break
    else:
        raise ValueError("too long for a QR code of version 10")
    # data codewords: mode, length, bytes, terminator, padding
    bits = [0, 1, 0, 0]
    count_bits = 8 if ver <= 9 else 16
    bits += [(len(data) >> i) & 1 for i in reversed(range(count_bits))]
    for b in data:
        bits += [(b >> i) & 1 for i in reversed(range(8))]
    bits += [0] * min(4, capacity * 8 - len(bits))
    bits += [0] * (-len(bits) % 8)
    words = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    pad = 0xEC
    while len(words) < capacity:
        words.append(pad)
        pad ^= 0xEC ^ 0x11
    # blocks with their error correction, interleaved
    nblocks, ecc, total = QR_BLOCKS[ver], QR_ECC[ver], _qr_raw_modules(ver) // 8
    short = nblocks - total % nblocks
    short_len = total // nblocks
    blocks, k = [], 0
    for i in range(nblocks):
        n = short_len - ecc + (0 if i < short else 1)
        block = words[k:k + n]
        k += n
        blocks.append((block, _rs_ecc(block, ecc)))
    stream = []
    for i in range(max(len(b) for b, _ in blocks)):
        stream += [b[i] for b, _ in blocks if i < len(b)]
    for i in range(ecc):
        stream += [e[i] for _, e in blocks]
    # function patterns
    size = ver * 4 + 17
    m = [[False] * size for _ in range(size)]
    fixed = [[False] * size for _ in range(size)]

    def put(x, y, dark):
        m[y][x] = dark
        fixed[y][x] = True

    for i in range(size):
        put(6, i, i % 2 == 0)
        put(i, 6, i % 2 == 0)
    for cx, cy in ((3, 3), (size - 4, 3), (3, size - 4)):
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                x, y = cx + dx, cy + dy
                if 0 <= x < size and 0 <= y < size:
                    put(x, y, max(abs(dx), abs(dy)) not in (2, 4))
    if ver >= 2:
        align = ver // 7 + 2
        step = (ver * 4 + align * 2 + 1) // (align * 2 - 2) * 2
        pos = [6] + [size - 7 - i * step for i in reversed(range(align - 1))]
        for i, ax in enumerate(pos):
            for j, ay in enumerate(pos):
                if (i, j) in ((0, 0), (0, align - 1), (align - 1, 0)):
                    continue
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        put(ax + dx, ay + dy, max(abs(dx), abs(dy)) != 1)

    def format_cells(mask_no):
        """(x, y, dark) of both copies of the format bits, and the dark module."""
        value = mask_no  # level M is 00 in the two high bits
        rem = value
        for _ in range(10):
            rem = (rem << 1) ^ ((rem >> 9) * 0x537)
        fbits = ((value << 10) | rem) ^ 0x5412
        bit = lambda i: ((fbits >> i) & 1) == 1
        cells = [(8, i, bit(i)) for i in range(6)]
        cells += [(8, 7, bit(6)), (8, 8, bit(7)), (7, 8, bit(8))]
        cells += [(14 - i, 8, bit(i)) for i in range(9, 15)]
        cells += [(size - 1 - i, 8, bit(i)) for i in range(8)]
        cells += [(8, size - 15 + i, bit(i)) for i in range(8, 15)]
        return cells + [(8, size - 8, True)]

    for x, y, dark in format_cells(0):  # reserve the format areas
        put(x, y, dark)
    if ver >= 7:
        rem = ver
        for _ in range(12):
            rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
        vbits = (ver << 12) | rem
        for i in range(18):
            dark = ((vbits >> i) & 1) == 1
            a, b = size - 11 + i % 3, i // 3
            put(a, b, dark)
            put(b, a, dark)
    # codewords in the zigzag
    i, right = 0, size - 1
    while right >= 1:
        if right == 6:
            right = 5
        for vert in range(size):
            for j in range(2):
                x = right - j
                y = size - 1 - vert if ((right + 1) & 2) == 0 else vert
                if not fixed[y][x] and i < len(stream) * 8:
                    m[y][x] = ((stream[i >> 3] >> (7 - (i & 7))) & 1) == 1
                    i += 1
        right -= 2
    # the mask with the lowest penalty
    rules = (lambda x, y: (x + y) % 2 == 0, lambda x, y: y % 2 == 0, lambda x, y: x % 3 == 0,
             lambda x, y: (x + y) % 3 == 0, lambda x, y: (x // 3 + y // 2) % 2 == 0,
             lambda x, y: x * y % 2 + x * y % 3 == 0, lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
             lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0)
    best = None
    for no in ([mask] if mask is not None else range(8)):
        cand = [[m[y][x] ^ (not fixed[y][x] and rules[no](x, y)) for x in range(size)] for y in range(size)]
        for x, y, dark in format_cells(no):
            cand[y][x] = dark
        score = _qr_penalty(cand)
        if best is None or score < best[0]:
            best = (score, cand)
    return best[1]


def qr_svg(text):
    """The QR code of `text` as an SVG, black on white with a quiet zone of 4 modules."""
    rows = qr_matrix(text)
    n = len(rows) + 8
    path = "".join("M%d %dh1v1h-1z" % (x + 4, y + 4) for y, row in enumerate(rows)
                   for x, dark in enumerate(row) if dark)
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" shape-rendering="crispEdges" '
            'role="img" aria-label="QR code"><rect width="%d" height="%d" fill="#fff"/>'
            '<path fill="#000" d="%s"/></svg>' % (n, n, n, n, path))


# ---------------------------------------------------------- phone listener

class PhoneHandler(BaseHTTPRequestHandler):
    """The only thing the home network can reach, always with the key (k=KEY):
    /phone?e=open|close|test, optionally &app=NAME, from the iPhone shortcut;
    /snap, the camera page (GET), and a photo sent from it (POST, the JPEG as the body);
    /snap/state?ids=ID,ID, which the camera page polls."""
    server_version = "TutorPhone"

    def log_message(self, fmt, *args):
        pass

    def _reply(self, code, text):
        self._send(code, (text + "\n").encode("utf-8"), "text/plain; charset=utf-8")

    def _json(self, code, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _send(self, code, body, ctype, extra=None):
        self.send_response(code)
        headers = {"Content-Type": ctype, "Content-Length": str(len(body)), "Cache-Control": "no-store",
                   "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"}
        headers.update(extra or {})
        for key, value in headers.items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path, _, query = self.path.partition("?")
        args = parse_qs(query)
        arg = lambda name: (args.get(name) or [""])[0]
        if path not in ("/phone", "/snap", "/snap/state") or not PHONE_KEY or \
                not secrets.compare_digest(arg("k").encode("utf-8", "replace"), PHONE_KEY.encode("utf-8")):
            return self._reply(404, "Not found")
        if path == "/snap":
            if self.command == "POST":
                return self._snap_upload()
            csp = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                   "img-src blob: data:; connect-src 'self'; base-uri 'none'; form-action 'none'")
            return self._send(200, SNAP_PAGE.encode("utf-8"), "text/html; charset=utf-8",
                              {"Content-Security-Policy": csp})
        if path == "/snap/state":
            ids = [sid for sid in arg("ids").split(",") if re.match(r"^[0-9a-f]{12}$", sid)][:20]
            return self._json(200, snap_state(ids))
        kind = arg("e")
        if kind not in ("open", "close", "test"):
            return self._reply(400, "e must be open, close or test")
        app = re.sub(r"[\x00-\x1f]", " ", arg("app")).strip()[:40]
        answer = phone_event(kind, app)
        print("%s  phone %s%s: %s" % (datetime.now().strftime("%H:%M:%S"), kind,
                                      " (%s)" % app if app else "", answer), flush=True)
        self._reply(200, answer)

    do_POST = do_GET  # Shortcuts may send either; the address carries everything

    def _snap_upload(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if length <= 0 or length > MAX_IMAGE:
            return self._json(413, {"error": "The photo is too large." if length > 0 else "No photo was sent."})
        sid, why = snap_add(self.rfile.read(length))
        if not sid:
            return self._json(400, {"error": why})
        print("%s  photo from the phone (%d KB)" % (datetime.now().strftime("%H:%M:%S"), length // 1024), flush=True)
        return self._json(200, {"id": sid})


def local_name():
    """This Mac's name on the home network (Bonjour), which stays the same when its IP changes."""
    try:
        name = subprocess.run(["/usr/sbin/scutil", "--get", "LocalHostName"], capture_output=True,
                              text=True, timeout=5).stdout.strip()
        if name:
            return name + ".local"
    except (OSError, subprocess.SubprocessError):
        pass
    return lan_address() or socket.gethostname()


def start_phone_listener():
    global PHONE_KEY
    try:
        PHONE_KEY = PHONE_KEY_FILE.read_text("utf-8").strip()
    except OSError:
        PHONE_KEY = ""
    if len(PHONE_KEY) < 16:
        PHONE_KEY = secrets.token_urlsafe(16)
        APP_DATA.mkdir(parents=True, exist_ok=True)
        PHONE_KEY_FILE.write_text(PHONE_KEY + "\n", "utf-8")
    try:
        server = QuietServer(("0.0.0.0", PHONE_PORT), PhoneHandler)
    except OSError as exc:
        print("WARNING: phone alerts and the phone camera are off: port %d is in use (%s)." % (PHONE_PORT, exc))
        return
    threading.Thread(target=server.serve_forever, daemon=True).start()
    phone_listening[0] = True
    base = "http://%s:%d/phone?k=%s&e=" % (local_name(), PHONE_PORT, PHONE_KEY)
    print("Phone alerts (home Wi-Fi). Addresses for the iPhone shortcuts:")
    print("  app opened: %sopen" % base)
    print("  app closed: %sclose" % base)
    print("  test in Safari: %stest" % base)
    print("Phone camera (photos of work on paper): click Photo in the page and scan the code, or open")
    print("  %s" % snap_urls()[1])


# ------------------------------------------------------------------ the tutor

def find_claude():
    found = shutil.which("claude")
    if found:
        return found
    home = Path.home()
    for cand in ("/opt/homebrew/bin/claude", "/usr/local/bin/claude",
                 str(home / ".claude" / "local" / "claude"), str(home / ".local" / "bin" / "claude")):
        if os.access(cand, os.X_OK):
            return cand
    return None


def clean_env():
    env = dict(os.environ)
    for key in SESSION_ENV:
        env.pop(key, None)
    return env


def tutor_settings(side):
    """Permission rules for the tutor process: read anything in the semester folder (the kit in
    _tutor, shared books); the main tutor may also run materials.py, convert decks to PDF with
    LibreOffice, and update STUDENT.md.
    Nothing else outside the course folder, and no other shell command.
    switchModelsOnFlag: when the model's safeguards flag a message, the CLI has another model answer
    it (for biology on Opus 5.6 that is Opus 5) instead of ending the turn with a refusal."""
    allow = ["Read(/%s/**)" % SEMESTER.as_posix()]
    if not side:
        if MATERIALS.is_file():
            allow.append('Bash(python3 -I "%s" *)' % MATERIALS.as_posix())
        if shutil.which("soffice"):  # LibreOffice: a .pptx or .ppt deck becomes a PDF the app can show
            allow.append("Bash(soffice --headless --convert-to pdf *)")
        allow.append("Edit(/%s)" % STUDENT_FILE.as_posix())
    return json.dumps({"permissions": {"allow": allow}, "switchModelsOnFlag": True})


def model_name(model):
    """claude-opus-5-6 -> Opus 5.6"""
    family, _, version = str(model or "").replace("claude-", "").partition("-")
    return ("%s %s" % (family.capitalize(), version.replace("-", "."))).strip() or "another model"


def describe_tool(name, args):
    base = os.path.basename(str(args.get("file_path") or args.get("path") or ""))
    if name == "Read":
        pages = args.get("pages")
        return "Reading %s%s…" % (base or "a file", " (pages %s)" % pages if pages else "")
    if name in ("Edit", "Write"):
        return "Updating %s…" % (base or "a file")
    if name in ("Glob", "Grep"):
        return "Searching the course folder…"
    if name == "Bash":
        words = str(args.get("command") or "").split()
        verb = next((w for w in words if w in ("scan", "accept", "outline", "text", "search", "render",
                                               "overview")), "")
        if words[:1] == ["soffice"]:
            return "Converting a deck to PDF…"
        return "Looking through the course files%s…" % (" (%s)" % verb if verb else "")
    return "Using %s…" % name


def image_kind(d):
    """What an attached picture is: "Drawing" (the drawing pad), "Photo" (the phone camera page)
    or "Screenshot" (pasted or dropped into the answer box)."""
    return "Photo" if d.get("photo") else "Screenshot" if d.get("pasted") else "Drawing"


def dictated_line(value):
    """The tag for an answer the student dictated (point 2 of TUTOR_NOTE). value is the list the
    page sends: "answer" for the single box, else part labels and "note"."""
    if not isinstance(value, list):
        return ""
    names = []
    for v in value[:30]:
        v = str(v)
        if v == "answer":
            return "[dictated]"
        name = "note" if v == "note" else "(%s)" % v if re.match(r"^[A-Za-z0-9]{1,4}$", v) else ""
        if name and name not in names:
            names.append(name)
    return "[dictated: %s]" % ", ".join(names) if names else ""


def save_image(c, data_url):
    """Save a drawing (PNG), a phone photo (JPEG) or a pasted screenshot (PNG or JPEG) sent as a
    data URL; returns its file name."""
    head, _, data = data_url.partition(",") if isinstance(data_url, str) else ("", "", "")
    if head not in ("data:image/png;base64", "data:image/jpeg;base64"):
        return None
    try:
        raw = base64.b64decode(data, validate=True)
    except ValueError:
        return None
    kind = image_type(raw)
    if not kind or len(raw) > MAX_IMAGE:
        return None
    c.drawings.mkdir(parents=True, exist_ok=True)
    name = datetime.now().strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(4) + "." + kind
    (c.drawings / name).write_bytes(raw)
    return name


# --------------------------------------------------------------------- slides

def find_pdftoppm():
    found = shutil.which("pdftoppm")
    if found:
        return found
    for cand in ("/opt/homebrew/bin/pdftoppm", "/usr/local/bin/pdftoppm"):
        if os.access(cand, os.X_OK):
            return cand
    return None


def slide_pdf(c, rel):
    """The PDF a slide link names (relative to the course folder), or None unless it is a PDF in
    the semester folder outside the app's data folders."""
    if not rel or "\0" in rel:
        return None
    try:
        pdf = (c.root / rel).resolve()
    except (OSError, ValueError):
        return None
    if pdf.suffix.lower() != ".pdf" or SEMESTER not in pdf.parents or APP in pdf.parents \
            or any(p.name == "data" and p.parent.name == "app" and p.parent.parent.name == "study"
                   for p in pdf.parents):
        return None
    return pdf if pdf.is_file() else None


def render_slide(c, pdf, page):
    """PNG bytes of one page (1-based), or None if the page does not exist. Cached in the
    course's data/slides."""
    st = pdf.stat()
    key = hashlib.sha1(("%s|%d|%d" % (pdf, st.st_mtime_ns, st.st_size)).encode("utf-8")).hexdigest()[:16]
    out = c.slides / ("%s-p%d.png" % (key, page))
    if out.is_file():
        return out.read_bytes()
    c.slides.mkdir(parents=True, exist_ok=True)
    raw = None
    tool = find_pdftoppm()
    if tool:
        prefix = c.slides / ("tmp-" + secrets.token_hex(6))
        made = prefix.with_name(prefix.name + ".png")  # -singlefile writes <prefix>.png
        try:
            subprocess.run([tool, "-png", "-f", str(page), "-l", str(page), "-scale-to", str(SLIDE_PX),
                            "-singlefile", str(pdf), str(prefix)], capture_output=True, timeout=60)
            if made.is_file():
                raw = made.read_bytes()
        except (OSError, subprocess.SubprocessError):
            pass
        finally:
            made.unlink(missing_ok=True)
    else:
        try:
            import fitz  # PyMuPDF, if this Python has it
        except ImportError:
            raise RuntimeError("Slides cannot be shown: install poppler (brew install poppler) "
                               "or PyMuPDF (python3 -m pip install pymupdf), then restart the app.")
        with fitz.open(str(pdf)) as doc:
            if 1 <= page <= doc.page_count:
                p = doc[page - 1]
                zoom = SLIDE_PX / max(p.rect.width, p.rect.height)
                raw = p.get_pixmap(matrix=fitz.Matrix(zoom, zoom)).tobytes("png")
    if raw:
        tmp = out.with_name(out.name + ".tmp")
        try:
            tmp.write_bytes(raw)
            tmp.replace(out)
        except OSError:
            pass
    return raw


def build_prompt(c, text, drawings):
    blocks = [text] if text else []
    for kind in ("Drawing", "Photo", "Screenshot"):
        items = [d for d in drawings if image_kind(d) == kind]
        for i, d in enumerate(items, 1):
            head = "[%s %d of %d" % (kind, i, len(items))
            if d["part"]:
                head += ", for part (%s)" % d["part"]
            lines = [head + "]", "Image file: %s" % (c.drawings / d["file"])]
            if kind == "Photo":
                lines.append("A photo of the student's work on paper, taken with their phone.")
            elif kind == "Screenshot":
                lines.append("A picture the student pasted or dropped into the answer box.")
            elif d["description"]:
                lines.append("Structure data (generated by the drawing pad, not typed by the student):")
                lines.append(d["description"])
            blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


# When the safeguards stop a reply part-way, the CLI tells the model so ("Your response above was
# stopped by a safety classifier"), and the model goes on without the stopped part; a second stop
# hands the rest to the fallback model, and a stop of that one ends the turn. The app marks every
# place where text was withheld, and the tutor names what the student missed (point 9 of TUTOR_NOTE).
SAFEGUARD_NOTE = ('**[Stopped by the safeguards]** *%s stopped this reply here, so the rest of this part '
                  'was not shown. The tutor says what you missed in a line that starts with "Skipped (safeguards)".*')
SKIP_MARK = "Skipped (safeguards):"  # the tutor's line; the app's note above has no colon after it
SAFEGUARD_FOLLOWUP = (
    "[From the app, not the student: the safeguards stopped your last reply, so the student did not see all "
    "of it, and your reply did not say what was missing. Do not write the stopped part again, in any wording. "
    "Write one line that starts with \"**Skipped (safeguards):**\" and names what the student did not get: "
    "the file and the slide numbers, or the exercise or question. Add the same to PROGRESS.md under "
    "\"## Not taught (safeguards)\" with today's date. Then go on with the session.]")
SIDE_SAFEGUARD_FOLLOWUP = (
    "[From the app, not the student: the safeguards stopped your last answer, so the student did not see all "
    "of it. Do not write the stopped part again, in any wording. Write one line that starts with "
    "\"**Skipped (safeguards):**\" and names the part of the question you could not answer and the slide or "
    "page where the student can read about it.]")


def filter_name(model, category):
    """Opus 5.6's biology safety filter"""
    kind = {"bio": "biology ", "cyber": "cybersecurity "}.get(category or "", "")
    return "%s's %ssafety filter" % (model_name(model), kind)


SAFEGUARD_UNNAMED = ("*[The tutor could not say what was skipped either. Ask about it in your next message, "
                     "or read this part of the slides in your printed copy.]*")


def needs_skip_line(state):
    """True when the safeguards stopped part of the turn in state and nothing after the last stop
    says what the student missed (the tutor's "Skipped (safeguards):" line)."""
    stops = state.get("stops") or []
    return bool(stops) and not state.get("stopped") and SKIP_MARK not in state["partial"][stops[-1]:]


def ask_for_skip_line(c, emit, state, session_id, prompt, note, tools, mode, side):
    """One follow-up turn in the same reply that asks the tutor what the safeguards cut out.
    If that line still does not come, the reply says so."""
    text, session_id, error = run_claude(c, prompt, emit, state, session_id, note, tools, mode, side, keep=True)
    if not error and needs_skip_line(state):
        state["partial"] = state["partial"].rstrip() + "\n\n" + SAFEGUARD_UNNAMED
        text = state["partial"].strip()
        emit({"type": "replace", "text": text})
    return text, session_id, error


def run_claude(c, prompt, emit, state, session_id, note, tools, mode, side, keep=False):
    """One turn of the Claude Code CLI in the course folder, streamed with emit().

    state is the live dict of the chat the turn belongs to (c.live or c.side_live). keep=True
    adds this turn's text to the reply already in state (a follow-up within the same reply).
    state["stops"] gets the places in the text, just after the app's note, where the safeguards
    stopped the reply. Returns (text, session_id, error); the caller stores the reply and sends "done"."""
    state.update(busy=True, proc=None, partial=state.get("partial", "") if keep else "",
                 stops=list(state.get("stops") or []) if keep else [], status="Starting the tutor…", stopped=False)
    emit({"type": "status", "text": state["status"]})
    error = None
    final = ""
    model, after_fallback, final_stop = MODEL, False, False

    def mark_stop(who, category):
        """Note where the safeguards stopped the reply, once per place."""
        if state["stops"] and state["stops"][-1] == len(state["partial"]):
            return
        state["partial"] = (state["partial"].rstrip() + "\n\n" + SAFEGUARD_NOTE % filter_name(who, category)).lstrip()
        state["stops"].append(len(state["partial"]))
        emit({"type": "replace", "text": state["partial"]})

    try:
        claude = find_claude()
        if not claude:
            raise RuntimeError("The `claude` command was not found. Install the Claude Code CLI "
                               "and make sure `claude` runs in a terminal.")
        available = tools + ("" if side or not MATERIALS.is_file() else ",Bash")
        cmd = [claude, "-p",
               "--output-format", "stream-json", "--verbose", "--include-partial-messages",
               "--tools", available, "--allowedTools", tools,
               "--settings", tutor_settings(side),
               "--permission-mode", mode, "--permission-prompts", "none",
               "--strict-mcp-config", "--disable-slash-commands",
               "--append-system-prompt", note]
        cmd += ["--model", MODEL, "--effort", EFFORT]
        if session_id:
            cmd += ["--resume", session_id]
        start, starts = 0, {}  # where in the partial text the current message, and each message id, began
        proc = subprocess.Popen(cmd, cwd=str(c.root), env=clean_env(), stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, encoding="utf-8", errors="replace", bufsize=1)
        state["proc"] = proc
        if state["stopped"]:  # Stop was pressed while the CLI was starting
            proc.terminate()
        stderr_text = []
        errors = threading.Thread(target=lambda: stderr_text.append(proc.stderr.read()), daemon=True)
        errors.start()
        try:
            proc.stdin.write(prompt)
            proc.stdin.close()
        except OSError:
            pass

        for line in proc.stdout:
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if not isinstance(msg, dict):
                continue
            kind = msg.get("type")
            if kind == "system" and msg.get("subtype") == "init":
                session_id = msg.get("session_id") or session_id
            elif kind == "stream_event" and not msg.get("parent_tool_use_id"):
                event = msg.get("event") or {}
                etype = event.get("type")
                if etype == "message_start":
                    start = len(state["partial"])
                    model = (event.get("message") or {}).get("model") or model
                    after_fallback = False
                if etype == "message_start" and not state["partial"]:
                    state["status"] = "Thinking…"
                    emit({"type": "status", "text": state["status"]})
                elif etype == "content_block_start":
                    if (event.get("content_block") or {}).get("type") == "text" and state["partial"] \
                            and not state["partial"].endswith("\n\n"):
                        state["partial"] += "\n\n"
                        emit({"type": "text", "delta": "\n\n"})
                elif etype == "content_block_delta":
                    delta = event.get("delta") or {}
                    if delta.get("type") == "text_delta" and delta.get("text"):
                        state["partial"] += delta["text"]
                        state["status"] = ""
                        emit({"type": "text", "delta": delta["text"]})
                elif etype == "message_delta" and (event.get("delta") or {}).get("stop_reason") == "refusal" \
                        and not after_fallback:
                    # The safeguards stopped this message. (Right after a fallback the CLI still sends
                    # the stop of the message it took back; the fallback model redoes that one.)
                    mark_stop(model, ((event.get("delta") or {}).get("stop_details") or {}).get("category"))
            elif kind == "system" and msg.get("subtype") == "model_refusal_fallback" \
                    and msg.get("scope") != "local":
                # The safeguards flagged the message and another model answers it: drop the text the
                # CLI took back and say who answers. The next message goes to MODEL again.
                cut = min([starts[u] for u in msg.get("retracted_message_uuids") or [] if u in starts],
                          default=len(state["partial"]))
                note_text = "*[%s's safeguards flagged this message, so the app switched to %s for the rest of this reply.]*" % (
                    model_name(msg.get("original_model")), model_name(msg.get("fallback_model")))
                state["partial"] = (state["partial"][:cut].rstrip() + "\n\n" + note_text).lstrip()
                state["stops"] = [p for p in state["stops"] if p <= cut]
                after_fallback = True
                emit({"type": "replace", "text": state["partial"]})
            elif kind == "system" and msg.get("subtype") == "model_refusal_no_fallback":
                # The fallback model was stopped too: the reply ends here.
                final_stop = True
                mark_stop(msg.get("original_model") or model, msg.get("api_refusal_category"))
            elif kind == "assistant" and not msg.get("parent_tool_use_id"):
                starts[msg.get("uuid")] = start
                for block in (msg.get("message") or {}).get("content") or []:
                    if block.get("type") == "tool_use":
                        state["status"] = describe_tool(block.get("name", ""), block.get("input") or {})
                        emit({"type": "status", "text": state["status"]})
            elif kind == "result":
                session_id = msg.get("session_id") or session_id
                final = msg.get("result") or ""
                if final_stop:
                    final = ""  # the CLI's "API Error: ... safeguards ..." text; the app's note says it
                elif msg.get("is_error"):
                    error = str(final or "; ".join(str(e) for e in msg.get("errors") or []) or msg.get("subtype")
                                or "The tutor reported an error.")
        code = proc.wait()
        errors.join(timeout=5)
        if code != 0 and LOST_SESSION in "".join(stderr_text):
            error = LOST_SESSION
        if code != 0 and not error and not state["stopped"] and not final_stop:  # a turn the safeguards end exits 1
            tail = "".join(stderr_text).strip()[-600:]
            error = "The tutor process stopped (exit %s). %s" % (code, tail)
    except Exception as exc:  # whatever went wrong, the course must not stay "busy"
        error = str(exc) if isinstance(exc, (OSError, RuntimeError)) else "The app stumbled over the tutor's reply (%s: %s)." % (
            type(exc).__name__, exc)
        if state["proc"] and state["proc"].poll() is None:
            state["proc"].terminate()

    text = state["partial"].strip()
    if not text and not error:
        text = str(final).strip()
        if text:
            emit({"type": "text", "delta": text})
    if state["stopped"]:
        text = (text + "\n\n*[stopped]*").strip()
        emit({"type": "replace", "text": text})
        error = None
    return text, session_id, error


LOST_SESSION = "No conversation found"  # the CLI's error when it no longer has the session to resume
FRESH_COMMAND = re.compile(r"(next|session\s+\d+|checkpoint|mock\s+exam)[.!]?", re.I)


def starts_fresh(prompt):
    """True when the student's message is a command that begins a new session (next, session N,
    checkpoint, mock exam), not counting the [timer: ...] / [dictated...] lines in front."""
    lines = [l.strip() for l in prompt.strip().splitlines()]
    while lines and (not lines[0] or lines[0].startswith(("[timer:", "[dictated"))):
        lines.pop(0)
    return len(lines) == 1 and bool(FRESH_COMMAND.fullmatch(lines[0]))


def run_turn(c, prompt, emit):
    """Run one turn of a course's main chat and stream it with emit(). A command that begins a new
    session starts the CLI without --resume, so the tutor's context is fresh; the chat on screen
    stays, and the new session id is saved as usual."""
    resume = None if starts_fresh(prompt) else c.store.session_id
    text, session_id, error = run_claude(c, prompt, emit, c.live, resume,
                                         TUTOR_NOTE, TOOLS, "acceptEdits", False)
    if resume and not text and LOST_SESSION in (error or ""):
        # The CLI deletes sessions after some weeks. PROGRESS.md has the state, so start a new one.
        last = [m for m in c.store.messages[:-1] if m.get("role") == "tutor"][-1:]
        if last:
            prompt = ("[The earlier conversation is no longer stored. PROGRESS.md has the student's state. "
                      "Your last message was:]\n\n%s\n\n[The student's reply:]\n%s" % (last[0].get("text") or "", prompt))
        text, session_id, error = run_claude(c, prompt, emit, c.live, None, TUTOR_NOTE, TOOLS, "acceptEdits", False)
    if not error and needs_skip_line(c.live):
        # The safeguards stopped part of the reply and the tutor did not say what is missing: ask once.
        text, session_id, error = ask_for_skip_line(c, emit, c.live, session_id, SAFEGUARD_FOLLOWUP,
                                                    TUTOR_NOTE, TOOLS, "acceptEdits", False)
    msg = None
    if text:
        msg = c.store.add("tutor", text)
        c.save_progress(text)
        note_pace(c, msg)
    if session_id and session_id != c.store.session_id:
        c.store.set_session(session_id)
    if error:
        if c.store.session_id:
            error += "\n\nIf this keeps happening, click New chat."
        emit({"type": "error", "message": error})
    emit({"type": "done", "time": msg and msg["time"], "pace": c.pace})
    c.live.update(busy=False, proc=None, partial="", status="", stops=[])


# ----------------------------------------------------------------- side chats

def transcript(c, messages, first):
    """Main-chat messages as plain text for a side chat; first is the index of messages[0]."""
    out = []
    for i, m in enumerate(messages, first):
        body = PROGRESS_MARK.sub("", m.get("text") or "").strip()
        if len(body) > SIDE_MSG_CHARS:
            body = body[:SIDE_MSG_CHARS] + "\n[… the rest of this message is left out]"
        lines = ["=== %s, message %d ===" % ("Student" if m.get("role") == "user" else "Tutor", i + 1)]
        if body:
            lines.append(body)
        for d in m.get("drawings") or []:
            lines.append("[%s%s: %s]" % (image_kind(d),
                                         " for part (%s)" % d["part"] if d.get("part") else "",
                                         c.drawings / d.get("file", "")))
        out.append("\n".join(lines))
    return "\n\n".join(out)


def main_context(c, index):
    """The main chat for a side chat's first prompt: the latest messages that fit, plus the
    highlighted one (index) if it is older, plus a reply that is still being written."""
    msgs = list(c.store.messages)
    start, size = len(msgs), 0
    while start > 0:
        size += min(len(msgs[start - 1].get("text") or ""), SIDE_MSG_CHARS) + 40
        if size > SIDE_CONTEXT_CHARS and start < len(msgs):
            break
        start -= 1
    if index == start - 1:
        start = index
    blocks = []
    if 0 <= index < start:
        blocks.append(transcript(c, [msgs[index]], index))
        blocks.append("[… messages %d to %d are left out …]" % (index + 2, start))
    elif start > 0:
        blocks.append("[… the first %d messages are left out …]" % start)
    blocks.append(transcript(c, msgs[start:], start))
    partial = PROGRESS_MARK.sub("", c.live["partial"]).strip() if c.live["busy"] else ""
    if partial:
        blocks.append("=== Tutor, message %d (still being written) ===\n%s" % (len(msgs) + 1, partial))
    return "\n\n".join(b for b in blocks if b), len(msgs)


def side_prompt(c, thread, text):
    """The prompt of a side-chat turn. The first turn gets the main chat; later turns get only
    the main-chat messages written since the side chat last saw it."""
    messages = c.store.messages
    if not thread.get("session_id"):
        context, seen = main_context(c, thread.get("index", -1))
        index = thread.get("index", -1)
        where = ""
        if 0 <= index < len(messages):
            where = " (in message %d, written by the %s)" % (
                index + 1, "student" if messages[index].get("role") == "user" else "tutor")
        elif index == len(messages) and c.live["busy"]:
            where = " (in the tutor's reply that is still being written)"
        prompt = ("[Side question: the student highlighted a passage of the main chat and asks about it.]\n\n"
                  "----- Main chat so far, oldest first -----\n%s\n----- End of the main chat -----\n\n"
                  "The passage the student highlighted%s:\n<<<\n%s\n>>>\n\n"
                  "The student's question:\n%s" % (context or "(empty)", where, thread["quote"], text))
    else:
        seen = len(messages)
        new = messages[max(0, min(thread.get("seen", seen), seen)):seen]
        prompt = text
        if new:
            prompt = ("[The main chat went on since your last answer. New messages there:]\n\n%s\n\n"
                      "[The student's question in this side chat:]\n%s"
                      % (transcript(c, new, seen - len(new)), text))
    c.side_store.update(thread["id"], seen=seen)
    return prompt


def run_side_turn(c, tid, prompt, emit):
    """Run one turn of a side chat. It has its own session, so the main chat is not touched."""
    c.side_live["thread"] = tid
    thread = c.side_store.get(tid) or {}
    text, session_id, error = run_claude(c, prompt, emit, c.side_live, thread.get("session_id"),
                                         SIDE_NOTE, SIDE_TOOLS, "dontAsk", True)
    if not error and needs_skip_line(c.side_live):
        text, session_id, error = ask_for_skip_line(c, emit, c.side_live, session_id, SIDE_SAFEGUARD_FOLLOWUP,
                                                    SIDE_NOTE, SIDE_TOOLS, "dontAsk", True)
    if text:
        c.side_store.add(tid, "tutor", text)
    if session_id and session_id != thread.get("session_id"):
        c.side_store.update(tid, session_id=session_id)
    if error:
        emit({"type": "error", "message": error})
    emit({"type": "done"})
    c.side_live.update(busy=False, proc=None, partial="", status="", stops=[], thread=None)


# ----------------------------------------------------------------------- HTTP

def page_html():
    """index.html with the token and the course list filled in."""
    listed = [c.info() for c in refresh_courses()]
    script_json = lambda obj: json.dumps(obj, ensure_ascii=False).replace("</", "<\\/")
    return (APP / "index.html").read_text("utf-8").replace("__TOKEN__", TOKEN) \
        .replace("__COURSES__", script_json(listed)).replace("__LAST_COURSE__", script_json(last_course()))


class QuietServer(ThreadingHTTPServer):
    """A browser that leaves a page, or drops a picture it no longer needs, closes the connection
    early. That is normal, so it is not printed as an error in the student's window."""
    daemon_threads = True

    def handle_error(self, request, client_address):
        if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            super().handle_error(request, client_address)


class Handler(BaseHTTPRequestHandler):
    server_version = "TutorApp"
    gone = False  # set when the browser closed the stream

    def log_message(self, fmt, *args):
        pass

    def _trusted(self):
        """Refuse requests that do not come from this page (other sites, DNS rebinding)."""
        if self.headers.get("Host", "") not in ALLOWED_HOSTS:
            return False
        origin = self.headers.get("Origin")
        return origin is None or origin in ALLOWED_ORIGINS

    def _query(self):
        return parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")

    def _authed(self, sent=None):
        """The page's token, from the header or (for <img> requests) from the query."""
        if sent is None:
            sent = self.headers.get("X-Tutor-Token", "")
        return secrets.compare_digest(sent.encode("utf-8", "replace"), TOKEN.encode("utf-8"))

    def _course(self):
        """The course a request is for: the X-Tutor-Course header, or c= in the query (<img> requests)."""
        cid = self.headers.get("X-Tutor-Course") or (self._query().get("c") or [""])[0]
        return get_course(cid)

    def _send(self, code, body, ctype, extra=None):
        headers = {"Content-Type": ctype, "Content-Length": str(len(body)),
                   "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
        headers.update(extra or {})
        self.send_response(code)
        for key, value in headers.items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def _no_course(self):
        return self._json(404, {"error": "No such course in the semester folder. Reload the page."})

    def emit(self, obj):
        if self.gone:
            return
        try:
            self.wfile.write((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
            self.wfile.flush()
        except OSError:
            self.gone = True  # the turn keeps running; the reply is saved to the history

    def _stream_head(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if not self._trusted():
            return self._json(403, {"error": "Forbidden"})
        if path == "/":
            if self.client_address[0] not in ("127.0.0.1", "::1"):
                if not self._authed((self._query().get("t") or [""])[0]):
                    return self._json(403, {"error": "Open the full URL printed by the server."})
            csp = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
                   "img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'")
            return self._send(200, page_html().encode("utf-8"), "text/html; charset=utf-8",
                              {"Content-Security-Policy": csp})
        if path == "/favicon.ico":
            return self._send(204, b"", "image/x-icon")
        if path == "/api/courses":
            if not self._authed():
                return self._json(403, {"error": "Forbidden"})
            return self._json(200, {"courses": [c.info() for c in refresh_courses()], "last": last_course()})

        img = path in ("/slide",) or path.startswith(("/cards/img/", "/drawings/"))
        if not self._authed((self._query().get("t") or [""])[0] if img else None):
            return self._json(403, {"error": "Forbidden"})
        c = self._course()
        if not c:
            return self._no_course()
        if path == "/api/state":
            remember_course(c)
            return self._json(200, {"messages": c.store.messages, "busy": c.live["busy"],
                                    "partial": c.live["partial"], "status": c.live["status"],
                                    "course": c.name, "ready": c.ready(), "decks": len(load_decks(c)),
                                    "progress": c.read_progress(), "pace": c.pace})
        if path == "/api/schedule":
            return self._json(200, load_schedule(c))
        if path == "/api/phone":
            return self._json(200, phone_status(c))
        if path == "/api/snap":
            return self._json(200, snap_info())
        if path == "/api/side":
            return self._json(200, {"threads": c.side_store.public(), "busy": c.side_live["busy"],
                                    "thread": c.side_live["thread"], "partial": c.side_live["partial"],
                                    "status": c.side_live["status"]})
        if path == "/api/cards":
            return self._json(200, {"decks": load_decks(c), "stats": load_card_stats(c)})
        if path.startswith("/cards/img/"):
            deck, _, name = path[len("/cards/img/"):].partition("/")
            if CARD_NAME.match(deck) and name.endswith(".png") and CARD_NAME.match(name[:-4]):
                pic = c.cards / "img" / deck / name
                if pic.is_file():
                    return self._send(200, pic.read_bytes(), "image/png", {"Cache-Control": "private, max-age=3600"})
            return self._json(404, {"error": "Not found"})
        if path.startswith("/drawings/"):
            name = path[len("/drawings/"):]
            if DRAWING_NAME.match(name) and (c.drawings / name).is_file():
                return self._send(200, (c.drawings / name).read_bytes(), IMAGE_TYPES[name.rsplit(".", 1)[1]])
            return self._json(404, {"error": "Not found"})
        if path == "/slide":
            query = self._query()
            arg = lambda name: (query.get(name) or [""])[0]
            pdf, page = slide_pdf(c, arg("f")), arg("p")
            if not pdf or not page.isdigit() or not 0 < int(page) < 10000:
                return self._json(404, {"error": "No such PDF in the course folder."})
            try:
                png = render_slide(c, pdf, int(page))
            except RuntimeError as exc:
                return self._json(503, {"error": str(exc)})
            if not png:
                return self._json(404, {"error": "That page does not exist."})
            return self._send(200, png, "image/png", {"Cache-Control": "private, max-age=3600"})
        return self._json(404, {"error": "Not found"})

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        if not self._trusted() or not self._authed():
            return self._json(403, {"error": "Forbidden"})
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if length < 0 or length > MAX_BODY:
            return self._json(413, {"error": "The message is too large."})
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            body = None
        if not isinstance(body, dict):
            return self._json(400, {"error": "Bad request"})

        if path == "/api/nudge":
            # Only the page on this computer: a phone on the Wi-Fi would ring the Mac, not itself.
            text = re.sub(r"[\x00-\x1f]", " ", str(body.get("text") or "")).strip()[:200]
            local = self.client_address[0] in ("127.0.0.1", "::1")
            return self._json(200, {"sent": bool(text) and local and mac_alert(text)})
        c = self._course()
        if not c:
            return self._no_course()
        if path == "/api/chat":
            return self._chat(c, body)
        if path == "/api/new":
            if c.live["busy"]:
                return self._json(409, {"error": "The tutor is still answering."})
            if c.side_live["busy"]:
                return self._json(409, {"error": "A side question is still being answered."})
            c.store.reset()
            c.side_store.reset()
            return self._json(200, {"ok": True})
        if path in ("/api/stop", "/api/side/stop"):
            state = c.live if path == "/api/stop" else c.side_live
            proc = state["proc"]
            if state["busy"]:
                state["stopped"] = True
                if proc and proc.poll() is None:
                    proc.terminate()
            return self._json(200, {"ok": True})
        if path == "/api/phone/back":
            phone_back(c)
            return self._json(200, {"ok": True})
        if path == "/api/snap/take":
            return self._json(200, {"photos": snap_take(), "phone": snap_age()})
        if path == "/api/side/ask":
            return self._side_ask(c, body)
        if path == "/api/cards/grade":
            side, grade = body.get("side"), body.get("grade")
            if side not in CARD_SIDES or grade not in CARD_GRADES:
                return self._json(400, {"error": "Bad request"})
            rec = grade_card(c, str(body.get("deck") or ""), str(body.get("card") or ""), side, grade)
            if rec is None:
                return self._json(404, {"error": "No such card."})
            return self._json(200, {"stat": rec})
        if path == "/api/side/delete":
            tid = str(body.get("id") or "")
            if c.side_live["busy"] and c.side_live["thread"] == tid:
                return self._json(409, {"error": "This side chat is still being answered."})
            c.side_store.delete(tid)
            return self._json(200, {"ok": True})
        return self._json(404, {"error": "Not found"})

    def _side_ask(self, c, body):
        if not c.side_lock.acquire(blocking=False):
            return self._json(409, {"error": "The tutor is still answering another side question."})
        try:
            text = str(body.get("text") or "").strip()[:8000]
            if not text:
                return self._json(400, {"error": "The question is empty."})
            tid = str(body.get("id") or "")
            if tid:
                thread = c.side_store.get(tid)
                if not thread:
                    return self._json(404, {"error": "That side chat no longer exists."})
            else:
                quote = str(body.get("quote") or "").strip()[:4000]
                if not quote:
                    return self._json(400, {"error": "Highlight some text in the chat first."})
                index = body.get("index")
                thread = c.side_store.create(quote, index if isinstance(index, int) and index >= 0 else -1)
            c.side_store.add(thread["id"], "user", text)
            prompt = side_prompt(c, thread, text)
            self._stream_head()
            self.emit({"type": "thread", "thread": {"id": thread["id"], "time": thread["time"]}})
            run_side_turn(c, thread["id"], prompt, self.emit)
        finally:
            c.side_lock.release()

    def _chat(self, c, body):
        if not c.turn_lock.acquire(blocking=False):
            return self._json(409, {"error": "The tutor is still answering the previous message."})
        try:
            text = str(body.get("text") or "").strip()[:20000]
            drawings = []
            incoming = body.get("drawings")
            incoming = [d for d in incoming if isinstance(d, dict)] if isinstance(incoming, list) else []
            if len(incoming) > MAX_PICTURES:
                return self._json(400, {"error": "An answer can carry at most %d pictures. Remove some and send it again."
                                        % MAX_PICTURES})
            for item in incoming:
                name = save_image(c, item.get("png"))
                if not name:
                    return self._json(400, {"error": "One of the pictures could not be read or is larger than %d MB. "
                                            "Remove it and send the answer again." % (MAX_IMAGE // (1024 * 1024))})
                part = str(item.get("part") or "")
                photo = item.get("photo") is True
                pasted = not photo and item.get("pasted") is True
                entry = {"file": name, "description": "" if photo or pasted else str(item.get("description") or "")[:6000],
                         "part": part if re.match(r"^[A-Za-z0-9]{1,4}$", part) else ""}
                if photo:
                    entry["photo"] = True
                if pasted:
                    entry["pasted"] = True
                drawings.append(entry)
            if not text and not drawings:
                return self._json(400, {"error": "The message is empty."})
            last = c.store.messages[-1] if c.store.messages else {}
            asked = last.get("time") if last.get("role") == "tutor" else None
            note_pace(c, c.store.add("user", text, drawings))
            prompt = build_prompt(c, text, drawings)
            tags = [t for t in (timer_line(c, body.get("timing"), asked),
                                dictated_line(body.get("dictated")) if text else "") if t]
            if tags:
                prompt = "\n".join(tags) + "\n\n" + prompt
            self._stream_head()
            run_turn(c, prompt, self.emit)
        finally:
            c.turn_lock.release()


def lan_address():
    """This computer's address on the local network (no packet is sent)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("192.0.2.1", 80))
            return sock.getsockname()[0]
    except OSError:
        return None


def option(name):
    """The value after a command-line option such as --course, or None."""
    args = sys.argv[1:]
    for i, arg in enumerate(args):
        if arg == name and i + 1 < len(args):
            return args[i + 1]
        if arg.startswith(name + "="):
            return arg.split("=", 1)[1]
    return None


def main():
    try:
        sys.stdout.reconfigure(line_buffering=True)  # the log shows at once, also in a file
    except (AttributeError, ValueError):
        pass
    first = int(os.environ.get("TUTOR_PORT", "8765"))
    server = None
    for port in range(first, first + 10):
        try:
            server = QuietServer((HOST, port), Handler)
            break
        except OSError:
            continue
    if server is None:
        sys.exit("No free port between %d and %d." % (first, first + 9))
    for name in ("127.0.0.1", "localhost"):
        ALLOWED_HOSTS.add("%s:%d" % (name, port))
        ALLOWED_ORIGINS.add("http://%s:%d" % (name, port))
    found = refresh_courses()
    wanted = option("--course")
    start = next((c for c in found if wanted and wanted.strip("/").split("/")[-1] in (c.name, c.id)), None)
    if wanted and not start:
        print("WARNING: no course folder called %r; the page opens the course chosen last." % wanted)
    url = "http://127.0.0.1:%d/" % port
    print("Study tutor is running at %s" % url)
    if LAN:
        lan_ip = lan_address()
        if lan_ip:
            ALLOWED_HOSTS.add("%s:%d" % (lan_ip, port))
            ALLOWED_ORIGINS.add("http://%s:%d" % (lan_ip, port))
            print("On your phone (same Wi-Fi): http://%s:%d/?t=%s" % (lan_ip, port, TOKEN))
        else:
            print("WARNING: no Wi-Fi/LAN address found; only this computer can connect.")
    if PHONE:
        start_phone_listener()
    names = shortcut_names()
    if FOCUS_ON in names and FOCUS_OFF in names:
        print("Study Focus: on while you study (the Mac shortcuts \"%s\" and \"%s\")." % (FOCUS_ON, FOCUS_OFF))
    else:
        print("Study Focus: off. Make the Mac shortcuts \"%s\" and \"%s\" to use it." % (FOCUS_ON, FOCUS_OFF))
    threading.Thread(target=watchdog, daemon=True).start()
    print("Semester folder: %s" % SEMESTER)
    print("Courses: %s" % (", ".join(c.name + ("" if c.ready() else " (not set up)") for c in found) or "none"))
    print("Keep this window open while you study. Press Ctrl+C to stop.")
    if not find_claude():
        print("WARNING: the `claude` command was not found. The chat will not work until it is installed.")
    if not find_pdftoppm():
        try:
            import fitz  # noqa: F401
        except ImportError:
            print("WARNING: slides cannot be shown in the chat. Install poppler (brew install poppler).")
    if "--no-open" not in sys.argv:
        threading.Timer(0.5, webbrowser.open, [url + ("?c=" + quote(start.id) if start else "")]).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        for c in all_courses():
            for state in (c.live, c.side_live):
                proc = state["proc"]
                if proc and proc.poll() is None:
                    proc.terminate()
        if focus_on[0]:
            set_focus(False, wait=True)
        print("\nStopped.")


if __name__ == "__main__":
    main()
