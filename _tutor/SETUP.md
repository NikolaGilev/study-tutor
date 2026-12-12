# Building a course plan (`setup`) and keeping it up to date (`sync`)

Written for the tutor. The rules for running sessions are in the semester folder's `CLAUDE.md`.

Commands below are subcommands of `python3 -I "<semester folder>/_tutor/tools/materials.py"`. Quote every path.

Setup turns a folder of course files into the course profile (`CLAUDE.md` in the course folder), `study/STUDY_PLAN.md` and `study/PROGRESS.md`, plus `study/EXAM_BANK.md` when past exams exist. At setup the material is usually incomplete: lectures are still to come, past exams and exam information arrive later. Plan what is there, make the gaps visible, and leave the rest to `sync`.

## Part 1: `setup`

1. **List the files.** Run `scan "<course folder>"` and `scan "<semester folder>" --flat`. The second lists loose files in the semester folder; a textbook there may serve this course or several. Ask the student which loose files belong to this course instead of guessing.

2. **Sort every file into a kind.** Run `outline` on each PDF and `.pptx` (the first 15 pages are enough for sorting), and look at a few page images where the outline does not settle it. File names are hints, not proof.

   | Kind | What it is | Role unless the student says otherwise |
   |---|---|---|
   | slides | the lecturer's lecture slides | examinable |
   | text | the lecturer's own course text, syllabus, reader or handout | examinable |
   | exercises | exercise sheets, problem sets, instructions for exercise or computer sessions | examinable; used in the exercise step |
   | solutions | answers to exercises | used for checking |
   | exam | past exam papers, or past questions written down by students | goes into the exam bank (part 4) |
   | exam info | anything on how the course is examined: course description, announcement, the student's own note | goes into the course profile |
   | outline | a schedule or list of lectures | goes into the course outline |
   | book | a published textbook, or chapters copied from one | background |
   | own notes | the student's notes and annotated copies | examinable where they record what the lecturer said or stressed |
   | others' notes | notes, summaries, flashcards made by other students | leads only, never a source |
   | reading | papers and other reading | optional unless the lecturer says it is exam material |
   | data | datasets and code for exercises | used in the exercise step |
   | duplicate, superseded | the same content as another file, or an older version | not used |
   | not course material | personal or unrelated files | ignored |
   | cannot read | video, audio, formats no tool here opens | listed, not used |

   - The scan marks exact copies. For near copies (`(1)`, `_v2`, `old_`, "Tagged", a `.pptx` beside its PDF) compare the outlines and keep the newest complete one. Prefer an annotated copy over a clean one: the annotations show what the lecturer stressed.
   - A deck built from a textbook's figures is still the lecturer's slides.
   - Book chapters that the lecturer handed out stay "book" until the student says the exam covers them.
   - For an archive, list its contents (`unzip -l`) and ask before unpacking. Unpack into a new, empty folder.

3. **Collect what the files already say about the exam.** Run `search "<course folder>" '\bexam(s|en)?\b(?!-)|\bevaluation\b|multiple.choice|\boral\b|open.book|closed.book|by heart|formula sheet'`. Exam information hides on the first and last slides of decks and in other students' notes. Look at the page image of each real hit. Keep each fact with its source: a lecturer's slide is reliable, a student's note needs confirming.

4. **Draft the course outline.** List every lecture, chapter or topic the course will have, from a schedule, the course description, an overview slide or the student. Mark for each whether its material is in the folder. This is what makes missing lectures visible. If no outline can be found, write "outline unknown" and plan what is there.

5. **Ask the student what is still unknown.** One message, numbered, short. Show your table of kinds from step 2 and the outline from step 4 and ask for corrections. Then ask only what the files did not answer:
   1. How is the course examined? Written, oral, multiple choice, at a computer, a mix? How many questions, how long, how many parts or lecturers?
   2. What may be used: open or closed book, formula sheet, calculator, tables, software? What must be known by heart?
   3. Does anything besides the exam count for the mark (assignments, reports, tests during the semester)? If something is handed in, what do the course rules say about AI tools?
   4. When is the exam?
   5. What is the exam based on: slides only, a course text, book chapters? Has the lecturer said what is or is not exam material?
   6. Do you have past exam questions, or expect to get some?
   7. Have you studied this subject before? Which parts do you already know?

   "I don't know yet" is a valid answer. Put it under "Open questions" in the course profile and ask again at each checkpoint. Until the form of the exam is known, plan for written open questions without notes.

6. **Read the examinable files and cut them into sessions.** Rules in part 3.

7. **Build the exam bank** if there are past exams. Rules in part 4.

8. **Write the files** from `_tutor/templates/`:
   - `COURSE_PROFILE.md` becomes `CLAUDE.md` in the course folder. Fill "How to practise for this exam" from `_tutor/EXAM_FORMATS.md`, adapted to this course.
   - `STUDY_PLAN.md`, `PROGRESS.md` and, with past exams, `EXAM_BANK.md` go into `study/`.
   - If the student already studied overlapping topics in another course of this semester (look at the session names in the other courses' PROGRESS.md), say so in the profile, so the pre-check expects that knowledge.
   - Then run `accept "<course folder>"`. It stores the file list that later scans compare against.

9. **Report to the student** in a few lines: how many sessions, blocks and checkpoints; which files are not used and why; which lectures have no material yet; the open questions; and what to type next (`start` for the placement test, or `next`).

## Part 2: `sync`

Sync takes in what the student added since the last sync. Progress is never lost: no scores are deleted, no session is renumbered, finished sessions keep their records.

1. Run `scan "<course folder>"`. Sort each new file into a kind, as in part 1 step 2.
2. Handle each file by its kind:

   | What arrived | What to do |
   |---|---|
   | Slides or text for a lecture not yet planned | Add sessions with the next free numbers (part 3). Put their rows in the PROGRESS.md table where they belong in the order of study. Update the course outline. Their mode is FULL. |
   | A new version of a planned file | Compare the outlines of old and new. Same content: mark the old one superseded and point the sessions to the new file, checking every page range. Changed content: update the entries of sessions not yet done; for sessions already done, list the new pages and teach them as a short top-up session with its own number. |
   | An exercise sheet or solutions | Attach the items to their sessions. For sessions already done, put the new items into the review queue marked "new sheet item"; they are done at the next review. |
   | Past exam questions | Add them to the exam bank (part 4). Update the "Past exam questions" line of each session and the "Asked before" notes on objectives. Check the reserve for the mock exam. |
   | Exam information | Update "The exam" in the course profile with the date and the source, and rewrite "How to practise for this exam" from `_tutor/EXAM_FORMATS.md`. If the form differs from what was assumed, tell the student what changes from now on. Finished sessions are not redone; the review queue, checkpoints and mock exam switch to the new form. |
   | A schedule or course outline | Update the outline table. |
   | Notes or flashcards from other students | List them as secondary aids. Search them for exam hints (part 1 step 3). |
   | A moved or renamed file | Correct the paths in STUDY_PLAN.md and EXAM_BANK.md. |
   | A removed file that sessions use | Ask the student before changing the plan. |
   | Anything else (reading, data, files that are not course material or cannot be read) | List it in the Materials table with its kind. Nothing else changes. |

3. Place a checkpoint after a block once the block is complete, and note what the mock exam cannot cover yet.
4. Update the Materials table in STUDY_PLAN.md, add one dated line to the sync log in PROGRESS.md, then run `accept "<course folder>"`.
5. Tell the student in three to six lines what changed: new sessions, new exam information and what it changes, what is still missing.

Sessions added after the placement test are FULL. If the student wants, run a short placement on the new sessions only (two questions each) to find FAST ones.

## Part 3: cutting the material into sessions

**How much to read at setup.** Planning needs the content, and page images are costly to read.

- Start each file with `outline`: one line per page, with picture-only pages marked.
- A small course (up to about 150 pages of examinable material): read every page image and write every session entry in full.
- A larger course: write full entries for the first block, so that the student can begin, and `draft` entries for the rest. A draft entry has the file, the page range, a title and three to five objectives taken from the outline and the text layer. Complete a draft entry at the start of its own session, when you read those pages anyway: add chunks, worked examples, recall prompts, exercises and pitfalls, correct the objectives and page range, and remove the `draft` mark.
- Exercise sheets, past exams and exam information are short. Always read them in full at setup.
- Work one file at a time and write its sessions to STUDY_PLAN.md before you open the next file. A long conversation may be compacted; what is on disk is safe.

**Size.** One session is one sitting of 60 to 90 minutes. That is about 20 to 35 slides of normal density, fewer when the pages are dense (derivations, many structures, calculations) and more when they are mostly pictures or summaries; or 8 to 12 pages of running text; or 4 to 6 substantial problems. Cut at the material's own section boundaries. Name a split point for a session that may run long.

**Order.** Follow dependencies, not folder order: a topic comes after the topics it builds on. Otherwise keep the lecture order. If the exam has separate parts per lecturer, make each part a block.

**Numbers.** Sessions are numbered 1, 2, 3 in the order of the first plan. Session 0 is the placement test. Checkpoints are C1, C2 and so on; mock exams are M1, M2. Numbers are never changed or reused. Later additions take the next free number wherever they sit in the order of study.

**Each session entry** has the fields below. "p" is the PDF page number, which for slides is the slide number. If the printed page numbers differ, say so once in the entry.

- **Slides** (or **Text**): file and page range.
- **Chunks:** three to six, each with its page range and contents. Note picture-only pages.
- **Objectives:** four to seven, written as "the student can ..." and as tasks of the kind this exam sets: explain, calculate, draw, compare, interpret output, choose and justify.
- **Exercises:** the sheet items that belong to this session. If there is no sheet, write "no sheet exists" and say what kinds of problem to write, modelled on which pages.
- **Worked examples:** pages where the material solves a problem.
- **Recall prompts:** pages with concept checks, learning objectives or summaries.
- **Past exam questions:** IDs from the exam bank, once it exists.
- **Pitfalls:** the mistakes students usually make here.
- Where they apply: **Split point**, **Lecturer's emphasis** ("important", "not for the exam"), **Why this matters later**.

**Checkpoints.** One after each block of about five to eight sessions. Ten to twelve questions in the exam's form, mixed across the block and not in session order, about 45 minutes, under exam conditions. Later checkpoints add two review questions from each earlier block. List what a checkpoint must include (one of each main task type).

**Mock exam.** Built from the course profile: the exam's number and kinds of question, its time limit, its aids. Weight the topics by how often past exams ask them; with no past exams, by the amount of material. If a complete past paper is reserved, the first mock exam is that paper, unchanged. Give all questions at once and grade after all answers are in. Then list the five weakest objectives and run a repair round on each: re-teach from the material, then one new question. If lectures are still missing, say what the mock exam does not cover.

**Placement test.** Described in the STUDY_PLAN.md template. Skip it and mark every session FULL when the student says the subject is new to them.

## Part 4: past exams and the exam bank

Past exams show what is asked, in what form, and how often. They are also scarce, so the bank tracks which questions the student has already seen.

1. Read every past paper in full, page images included. Note for each paper whether it is official or written down from memory by students, and whether answers come with it. Wording recalled by students may be inexact, and their answers are unverified: check them against the course material before use.
2. Enter every question into `study/EXAM_BANK.md` (template in `_tutor/templates/`): an ID, the source file and page, the type of question, the marks if given, and the session it belongs to. Use `search` to find where a question's topic is taught. For multiple choice, keep the options.
3. Mark questions the current material does not cover as "not covered" and ask the student whether that topic is still taught. Mark questions on lectures not yet uploaded as "waiting for material". Do not teach these from outside sources.
4. Set aside the reserve for the mock exam: the most recent complete paper, or two papers when there are four or more. With loose questions only, reserve about a third, spread over the sessions. Label them `reserved`, and label every other question that the material covers `checkpoint`.
5. Write the analysis at the top of the bank: the form the papers really have (kinds of question, how many, marks, time), how often each session's topics are asked, questions that return, and how deep the questions go. Where the papers contradict what the profile says about the exam, tell the student and record both.
6. Carry the result into the plan: the "Past exam questions" line of each session, an "asked N times" note on the objectives concerned, and the mock exam's weighting.
