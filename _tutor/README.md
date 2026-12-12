# Tutor kit: how to use it

This kit makes Claude Code your tutor for every course in the semester folder. The rules the tutor follows are in `CLAUDE.md`, one level up. You do not need to read them.

## Starting a course

1. Put the course's files in its own folder inside the semester folder. Any structure works.
2. Open that course folder in VS Code and type `setup`.
3. The tutor shows what it found and asks a few questions: how the exam works, what counts as exam material, what you already know. "I don't know yet" is a fine answer.
4. Type `start` for a placement test, or `next` to begin with session 1.

## The study app

Double-click `_tutor/app/start.command`. A browser page opens with a menu at the top: pick the course, then type a command as you would in VS Code. Each course keeps its own chat, and everything the app saves for a course (chat, drawings, session clock, flashcard scores) stays in that course's `study/app/` folder. A course without a plan shows `setup` as its first command. More in `_tutor/app/README.md`.

## Adding files later

Put new files in the course folder whenever you get them, then type `sync`. The tutor also checks for new files at the start of every session, so nothing is missed if you forget.

| What you have | Where to put it |
|---|---|
| Lecture slides, course texts, exercise sheets | Anywhere in the course folder. |
| Past exam questions | In the course folder. A subfolder called `exams`, or "exam" in the file name, makes them easy to recognise. PDFs, photos and typed notes all work. |
| How the exam works | A file in the course folder: the course description, an announcement, a screenshot, or a few lines you type yourself into `exam info.md`. You can also just tell the tutor in the chat. |
| PowerPoint files | Export them to PDF if you can and put the PDF next to the original. The tutor can read the words of a `.pptx` but cannot see its figures. |
| A textbook that several courses use | Leave it in the semester folder and tell the tutor at setup. |

What a lecturer says in class counts too ("this is important", "this is not for the exam"). Tell the tutor and it is written into the course's profile.

## Commands

| You type | What happens |
|---|---|
| `setup` | Builds the plan for this course from the files in its folder. |
| `sync` | Takes in new files and updates the plan. Your progress is kept. |
| `status` | Where you stand in this course. In the semester folder: all courses, and what to study today. |
| `start` | The placement test, once per course. |
| `next` | The next session. |
| `continue` | Picks up a session you stopped in the middle of. |
| `session 7` | That session, even out of order. |
| `review` | Only questions on your weak spots. |
| `checkpoint` | The quiz at the end of a block. |
| `mock exam` | A full exam in the real exam's form: written, oral, multiple choice, whatever the course has. |
| `help` | This list. |

## What the tutor writes

In each course folder:

- `CLAUDE.md`: the course profile. How the exam works, which sources count, how to practise. Correct it whenever something in it is wrong, or tell the tutor to.
- `study/STUDY_PLAN.md`: the sessions, with page ranges, objectives and exercises.
- `study/PROGRESS.md`: your scores, the review queue and a log of every session.
- `study/EXAM_BANK.md`: past exam questions sorted by session, once you have added some.
- `study/materials.json`: the list of files the plan knows about. Leave it alone.
- `study/notes/`: summary sheets, only when you ask for one.

In this folder, `STUDENT.md` holds what the tutor has learned about how you work. It is shared by all courses. Read it and change anything you disagree with.

## A new semester

Copy two things into the new semester folder: `CLAUDE.md` and this `_tutor` folder. `STUDENT.md` comes along, so the tutor already knows how you work. Then make one folder per course and type `setup` in each.

## Good to know

- Session numbers never change. When a lecture arrives late, its sessions get new numbers and are placed where they belong in the order of study.
- You can ask to skip or shorten a step in a session. The tutor notes it and brings the skipped part back at the next review or checkpoint.
- To change a rule for every course, ask the tutor to edit `CLAUDE.md` in the semester folder. To change it for one course, ask it to edit that course's `CLAUDE.md`, which wins over the general one.
- A course set up before this kit existed keeps its own complete `CLAUDE.md` and works as before.
