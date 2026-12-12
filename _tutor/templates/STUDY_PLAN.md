<!-- Template. At setup, copy this to study/STUDY_PLAN.md in the course folder, fill every <...>, and delete these comments. The rules for cutting sessions are in _tutor/SETUP.md part 3. -->

# Study plan: <Course name>

Written for the tutor (Claude) and the student. The rules for running a session are in the semester folder's `CLAUDE.md`; what is specific to this course is in [../CLAUDE.md](../CLAUDE.md); the student's state is in [PROGRESS.md](PROGRESS.md).

- <N> teaching sessions, a placement test before them, <N> checkpoints between blocks and a mock exam at the end.
- No calendar. One session is one sitting of 60 to 90 minutes; long sessions name a split point.
- The order follows dependencies, not the folder order.
- "p" means the PDF page number, which for slides is the slide number to cite.
- Objectives are written as what the student can do in this course's exam: <the format in a few words>.
- Built on <YYYY-MM-DD> from the files in the folder on that day. <Complete, or: not complete, see the course outline.>
- Session numbers are names and never change. Sessions added later take the next free number; the order of study is the order of the rows in PROGRESS.md.

## Course outline

Every lecture, chapter or topic the course has, whether or not its material is in the folder. <Source of this list, or "outline unknown".>

| Lecture or chapter | Lecturer | Date | Material | Sessions |
|---|---|---|---|---|
| <title> | <name> | <YYYY-MM-DD> | in the folder | <numbers> |
| <title> | <name> | <YYYY-MM-DD> | not uploaded yet | n/a |

## How the course's exercises and past exams are used

| Kind | Where | Used for |
|---|---|---|
| Exercise sheets | <files>, listed per session under "Exercises" | The exercise step. Every listed item is done, also in FAST sessions. |
| Worked examples | Inside the material, listed per session under "Worked examples" | The teach step. The tutor states the problem, the student attempts it, then they compare with the solution in the material. |
| Concept checks, learning objectives, summaries | Single pages, listed per session under "Recall prompts" | Recall questions after a chunk: the student states the point before the page is shown. |
| Past exam questions | [EXAM_BANK.md](EXAM_BANK.md), listed per session under "Past exam questions" | Variants in sessions; originals in the exercise step, checkpoints and the mock exam, as the bank allows. |

Evaluation draws on the same items:

- **Exit check:** at least two of the questions are variants of that session's sheet items, worked examples or past exam questions.
- **Checkpoints and mock exam:** at least half of the questions are such variants or originals from the bank.
- **Review queue:** an item the student could not solve without the full solution is added to the queue and asked again in its original form on a later day.

## Session 0: placement test

Purpose: decide for every session whether it runs FULL or FAST. Skip it and mark everything FULL if the student says the subject is new to them.

1. Ask the questions under "Open questions" in the course profile and record the answers there.
2. Ask one or two short open questions per session, about 30 at most, in batches of five, in session order. Write them from the objectives below, easiest first within a batch. Use no past exam questions. No hints. "I don't know" is a valid answer and the student should not guess.
3. Do not teach during the test. Give the score per batch only at the end.
4. Mark a session FAST when the student answered its questions correctly and with the right reasoning. Mark everything else FULL. When in doubt, FULL.
5. Write the result to PROGRESS.md: the Mode column, a short profile under "Placement test result", and the first review-queue items.

The test takes 30 to 45 minutes. If the student stops early, mark every untested session FULL.

---

## Block A: <name>

### Session 1: <title>

- **Slides:** `<path/file.pdf>` p<a>-<b>
- **Chunks:**
  - p<a>-<b>: <contents; note picture-only pages>
  - p<a>-<b>: <contents>
- **Objectives:** the student can
  - <task in the exam's form>
  - <task>
- **Exercises:** `<path/sheet.pdf>` items <...>. <Or: no sheet exists. Write <N> problems modelled on p<...>.>
- **Worked examples:** p<...> (<what is solved there>)
- **Recall prompts:** p<...> (<concept check, learning objectives, summary>)
- **Past exam questions:** <IDs from the exam bank, or leave the line out>
- **Pitfalls:** <the mistakes students usually make here>
<!-- Where they apply, add: **Split point**, **Text** (parallel pages in the course text), **Lecturer's emphasis**, **Why this matters later**. -->

### Session 2: <title> (draft)

<!-- A draft entry is completed at the start of its own session: add chunks, worked examples, recall prompts, exercises and pitfalls, correct the objectives and page range, then remove "(draft)". -->

- **Slides:** `<path/file.pdf>` p<a>-<b>
- **Objectives (from the outline, to be checked):** the student can
  - <task>

### Checkpoint C1

<Ten to twelve questions in the exam's form, mixed across sessions <a>-<b>, not in session order, about 45 minutes, under exam conditions. Include at least: <one of each main task type>. Grade with rubrics and add every weak objective to the review queue.>

---

## Mock exam M1

- <The exam's number and kinds of question, its time limit, its aids, from the course profile.>
- <Topic weighting: by past-exam frequency, or by amount of material. The reserved past paper, if there is one.>
- Give all questions at once, as in a real paper, and grade after all answers are in.
- Then list the five weakest objectives and run a repair round on each: re-teach from the material, then one new question.
- A second mock exam (M2) with new questions can be run on request.

---

## Known problems in the exercise sheets and slides

Tell the student about these when the item comes up.

| Where | Problem | What to assume |
|---|---|---|
| <sheet and item, or file and page> | <typo, missing number, contradiction> | <assumption> |

## Materials

Every file in the course folder, and loose files in the semester folder that this course uses. `sync` adds rows; nothing is removed, only marked.

| File | Kind | Pages | Used in | Notes |
|---|---|---|---|---|
| `<path/file.pdf>` | slides | <n> | sessions <a>-<b> | |
| `<path/sheet.pdf>` | exercises | <n> | sessions <a>-<b> | <answers printed or not> |
| `<path/book.pdf>` | book | <n> | background | <shared with another course> |
| `<path/old.pdf>` | superseded | <n> | not used | <older copy of which file> |
