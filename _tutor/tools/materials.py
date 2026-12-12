#!/usr/bin/env python3
"""Helper for the semester tutor kit: list, compare, search and render course files.

Run it with the isolated flag and quote every path:

  python3 -I materials.py scan     <course-dir> [--all] [--flat]
  python3 -I materials.py accept   <course-dir>
  python3 -I materials.py outline  <file> [--pages A-B]
  python3 -I materials.py text     <file> [--pages A-B] [--limit N]
  python3 -I materials.py search   <file-or-dir> <regex> [--books] [--max N]
  python3 -I materials.py render   <pdf> <A-B> <out-dir> [--dpi N]
  python3 -I materials.py overview <semester-dir>

scan      what is in a course folder, and what is new, changed, moved or removed
          since the last accept. --all lists every file. --flat does not go into
          subfolders (use it on the semester folder to see loose files).
accept    remember the current files as the baseline (study/materials.json).
outline   one line per page or slide: word count, pictures, title.
text      the text layer of pages or slides (.pptx speaker notes included).
search    find a regular expression in every readable file (case is ignored).
          PDFs over 300 pages (textbooks) are skipped unless --books is given.
render    save PDF pages as PNG images, for when the Read tool cannot show them.
overview  one block per course: sessions done, review queue, exam date, new files.

PDF work needs PyMuPDF (import fitz). Everything else uses the standard library.
"""

import argparse
import binascii
import html
import json
import os
import posixpath
import re
import sys
import zipfile
from datetime import date
from xml.etree import ElementTree as ET

BASELINE = os.path.join("study", "materials.json")
SKIP_NAMES = {".DS_Store", "Thumbs.db", "desktop.ini", "CLAUDE.md", "CLAUDE.local.md"}
BOOK_PAGES = 300   # PDFs longer than this are treated as textbooks by search
LOW_TEXT = 15      # pages with fewer words than this are "picture only"

TYPES = {
    "pdf": {".pdf"},
    "slides": {".pptx", ".ppt", ".key", ".odp"},
    "doc": {".docx", ".doc", ".odt", ".rtf", ".txt", ".md"},
    "sheet": {".xlsx", ".xls", ".csv", ".tsv", ".ods"},
    "web": {".html", ".htm", ".webarchive"},
    "image": {".png", ".jpg", ".jpeg", ".heic", ".gif", ".webp", ".tif", ".tiff"},
    "archive": {".zip", ".rar", ".7z", ".tar", ".gz"},
    "media": {".mp4", ".mov", ".m4v", ".mkv", ".webm", ".mp3", ".m4a", ".wav"},
    "code": {".r", ".rmd", ".qmd", ".py", ".ipynb", ".m", ".sas", ".do", ".sql",
             ".rdata", ".rda", ".rds", ".sav", ".dat", ".json"},
}
PLAIN_TEXT = {".txt", ".md", ".csv", ".tsv", ".r", ".rmd", ".qmd", ".py", ".sql", ".dat", ".json"}

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


# ---------------------------------------------------------------- basics

def need_fitz():
    try:
        import fitz  # PyMuPDF
    except ImportError:
        sys.exit("PyMuPDF is not installed for this python3. Install it with:\n"
                 "  python3 -m pip install pymupdf")
    return fitz


def file_type(ext):
    for name, exts in TYPES.items():
        if ext in exts:
            return name
    return "other"


def human(size):
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f}{unit}" if unit in ("B", "KB") else f"{size:.1f}{unit}"
        size /= 1024


def plural(n, word):
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def parse_range(text, last):
    """'A-B' or 'A' -> (a, b), both 1-based and inside 1..last."""
    if not text:
        return 1, last
    m = re.fullmatch(r"\s*(\d+)\s*(?:-\s*(\d+))?\s*", text)
    if not m:
        sys.exit(f"Page range must look like 12 or 12-30, not: {text}")
    a = int(m.group(1))
    b = int(m.group(2)) if m.group(2) else a
    return max(1, a), min(last, b)


def fingerprint(path, size):
    """Cheap identity of a file: checksums of its first and last part, plus its size."""
    with open(path, "rb") as f:
        head = binascii.crc32(f.read(1 << 20))
        f.seek(max(0, size - (1 << 16)))
        tail = binascii.crc32(f.read())
    return f"{head:08x}{tail:08x}:{size}"


def walk(folder, flat=False):
    """Every course file under folder, skipping the tutor's own files and web-page assets."""
    folder = os.path.abspath(folder)
    if not os.path.isdir(folder):
        sys.exit(f"Not a folder: {folder}")
    found = []
    for dp, dns, fns in os.walk(folder):
        top = os.path.samefile(dp, folder)
        saved_pages = {os.path.splitext(f)[0] for f in fns if f.lower().endswith((".html", ".htm"))}
        keep = []
        for d in sorted(dns):
            if d.startswith(".") or d == "__MACOSX":
                continue
            if top and d in ("study", "_tutor"):
                continue
            if d.endswith("_files") and d[:-6] in saved_pages:
                continue  # scripts and pictures of a saved web page
            keep.append(d)
        dns[:] = [] if flat else keep
        for f in sorted(fns):
            if f in SKIP_NAMES or f.startswith(".") or f.startswith("~$"):
                continue
            found.append(os.path.join(dp, f))
    return folder, found


def describe(path, folder):
    st = os.stat(path)
    ext = os.path.splitext(path)[1].lower()
    rec = {
        "path": os.path.relpath(path, folder).replace(os.sep, "/"),
        "type": file_type(ext),
        "pages": None,
        "size": st.st_size,
        "modified": date.fromtimestamp(st.st_mtime).isoformat(),
        "fp": fingerprint(path, st.st_size),
        "note": "",
    }
    try:
        if ext == ".pdf":
            doc = need_fitz().open(path)
            rec["pages"] = doc.page_count
            if doc.needs_pass:
                rec["note"] = "password protected"
            doc.close()
        elif ext == ".pptx":
            rec["pages"] = len(pptx_order(zipfile.ZipFile(path)))
    except Exception as exc:  # a broken file must not stop the scan
        rec["note"] = f"cannot open ({type(exc).__name__})"
    return rec


# ---------------------------------------------------------------- scan / accept

def load_baseline(folder):
    path = os.path.join(folder, BASELINE)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def compare(records, baseline):
    """Sort current files into new / changed / moved / same, and list removed ones."""
    old = baseline["files"]
    current = {r["path"]: r for r in records}
    by_fp = {}
    for path, rec in old.items():
        by_fp.setdefault(rec["fp"], []).append(path)
    result = {"new": [], "changed": [], "moved": [], "same": [], "removed": []}
    claimed = set()
    for path, rec in current.items():
        if path in old:
            result["same" if old[path]["fp"] == rec["fp"] else "changed"].append(rec)
            continue
        gone = [q for q in by_fp.get(rec["fp"], []) if q not in current and q not in claimed]
        if gone:
            claimed.add(gone[0])
            rec["note"] = (rec["note"] + f" was: {gone[0]}").strip()
            result["moved"].append(rec)
        else:
            result["new"].append(rec)
    result["removed"] = [p for p in old if p not in current and p not in claimed]
    return result


def mark_copies(records):
    seen = {}
    for rec in records:
        first = seen.setdefault(rec["fp"], rec["path"])
        if first != rec["path"]:
            rec["note"] = (rec["note"] + f" same content as: {first}").strip()


def row(status, rec):
    pages = f"{rec['pages']}p" if rec["pages"] is not None else "-"
    note = f"   [{rec['note']}]" if rec["note"] else ""
    return f"{status:<8} {rec['type']:<7} {pages:>5} {human(rec['size']):>8}  {rec['modified']}  {rec['path']}{note}"


def cmd_scan(args):
    folder, paths = walk(args.folder, args.flat)
    records = [describe(p, folder) for p in paths]
    mark_copies(records)
    baseline = None if args.flat else load_baseline(folder)
    if baseline is None:
        if not args.flat:
            print("No baseline yet (study/materials.json is missing). Every file is listed.")
            print("When the study plan accounts for every file, run: accept\n")
        for rec in records:
            print(row("", rec).strip() if args.flat else row("FILE", rec))
        print(f"\n{plural(len(records), 'file')}.")
        return
    diff = compare(records, baseline)
    counts = {k: len(v) for k, v in diff.items()}
    if not any(counts[k] for k in ("new", "changed", "moved", "removed")):
        print(f"No new, changed, moved or removed files since {baseline['accepted']} "
              f"({len(records)} files).")
    else:
        for key in ("new", "changed", "moved"):
            for rec in diff[key]:
                print(row(key.upper(), rec))
        for path in diff["removed"]:
            print(f"REMOVED  {path}")
        print(f"\nSince {baseline['accepted']}: {counts['new']} new, {counts['changed']} changed, "
              f"{counts['moved']} moved or renamed, {counts['removed']} removed; "
              f"{counts['same']} unchanged.")
        print("Update the plan (sync), then run: accept")
    if args.all:
        print("\nAll files:")
        for rec in records:
            print(row("FILE", rec))


def cmd_accept(args):
    folder, paths = walk(args.folder)
    records = [describe(p, folder) for p in paths]
    data = {
        "accepted": date.today().isoformat(),
        "files": {r["path"]: {k: r[k] for k in ("size", "pages", "modified", "fp")} for r in records},
    }
    target = os.path.join(folder, BASELINE)
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    print(f"Baseline saved: {len(records)} files, {data['accepted']} -> {target}")


# ---------------------------------------------------------------- pptx / docx / html readers

def _rels(z, part):
    folder, name = posixpath.split(part)
    rel_path = f"{folder}/_rels/{name}.rels"
    if rel_path not in z.namelist():
        return {}
    out = {}
    for rel in ET.fromstring(z.read(rel_path)):
        target = rel.get("Target", "")
        target = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join(folder, target))
        out[rel.get("Id")] = (rel.get("Type", ""), target)
    return out


def pptx_order(z):
    """Slide parts in presentation order."""
    rels = _rels(z, "ppt/presentation.xml")
    pres = ET.fromstring(z.read("ppt/presentation.xml"))
    order = []
    for sld in pres.iter(P + "sldId"):
        rel = rels.get(sld.get(R + "id"))
        if rel and rel[1] in z.namelist():
            order.append(rel[1])
    return order


def _paragraphs(node):
    out = []
    for para in node.iter(A + "p"):
        text = "".join(t.text or "" for t in para.iter(A + "t")).strip()
        if text:
            out.append(text)
    return out


def _placeholder(shape):
    ph = shape.find(f"{P}nvSpPr/{P}nvPr/{P}ph")
    return ph.get("type", "body") if ph is not None else None


def pptx_slides(path):
    z = zipfile.ZipFile(path)
    slides = []
    for part in pptx_order(z):
        root = ET.fromstring(z.read(part))
        title = ""
        for shape in root.iter(P + "sp"):
            if _placeholder(shape) in ("title", "ctrTitle"):
                title = " ".join(_paragraphs(shape))
                break
        body = _paragraphs(root)
        notes = []
        for kind, target in _rels(z, part).values():
            if kind.endswith("/notesSlide") and target in z.namelist():
                for shape in ET.fromstring(z.read(target)).iter(P + "sp"):
                    if _placeholder(shape) in ("sldNum", "sldImg", "hdr", "ftr", "dt"):
                        continue
                    notes.extend(_paragraphs(shape))
        slides.append({
            "title": title or (body[0] if body else ""),
            "body": body,
            "notes": notes,
            "pics": len(list(root.iter(P + "pic"))),
            "hidden": root.get("show") == "0",
        })
    return slides


def docx_paragraphs(path):
    z = zipfile.ZipFile(path)
    root = ET.fromstring(z.read("word/document.xml"))
    out = []
    for para in root.iter(W + "p"):
        text = "".join(t.text or "" for t in para.iter(W + "t")).strip()
        if text:
            out.append(text)
    return out


def html_lines(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        raw = f.read()
    raw = re.sub(r"(?is)<(script|style|noscript|svg)\b.*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<(br|/p|/div|/li|/h\d|/tr|/span)\b[^>]*>", "\n", raw)
    text = html.unescape(re.sub(r"<[^>]+>", " ", raw))
    lines = [re.sub(r"[ \t\xa0]+", " ", ln).strip() for ln in text.splitlines()]
    return [ln for ln in lines if ln]


def plain_lines(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return [ln.rstrip() for ln in f.read().splitlines() if ln.strip()]


def units(path):
    """Yield (label, lines) for every page, slide or whole document that has text."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        doc = need_fitz().open(path)
        for i in range(doc.page_count):
            yield f"p{i + 1}", [ln.strip() for ln in doc[i].get_text().splitlines() if ln.strip()]
    elif ext == ".pptx":
        for n, slide in enumerate(pptx_slides(path), 1):
            yield f"s{n}", slide["body"]
            if slide["notes"]:
                yield f"s{n} notes", slide["notes"]
    elif ext == ".docx":
        yield "doc", docx_paragraphs(path)
    elif ext in (".html", ".htm"):
        yield "page", html_lines(path)
    elif ext in PLAIN_TEXT:
        yield "file", plain_lines(path)


def readable(path):
    ext = os.path.splitext(path)[1].lower()
    return ext in {".pdf", ".pptx", ".docx", ".html", ".htm"} | PLAIN_TEXT


# ---------------------------------------------------------------- outline / text / search / render

def big_title(page):
    """The largest text on a page, which on a slide is nearly always its title."""
    spans = []
    try:
        blocks = page.get_text("dict")["blocks"]
    except Exception:
        blocks = []
    for block in blocks:
        for line in block.get("lines", []):
            for span in line.get("spans", []):
                text = span.get("text", "").strip()
                if len(re.sub(r"[\W\d_]", "", text)) >= 3:
                    spans.append((span.get("size", 0), text))
    if not spans:
        lines = page.get_text().strip().splitlines()
        return lines[0].strip() if lines else ""
    top = max(size for size, _ in spans)
    return re.sub(r"\s+", " ", " ".join(t for size, t in spans if size >= top - 0.5))[:90]


def cmd_outline(args):
    path = args.file
    ext = os.path.splitext(path)[1].lower()
    name = os.path.basename(path)
    if ext == ".pdf":
        doc = need_fitz().open(path)
        a, b = parse_range(args.pages, doc.page_count)
        rows = []
        for i in range(a - 1, b):
            page = doc[i]
            rows.append((i + 1, len(page.get_text("words")), len(page.get_images()), big_title(page)))
        rect = doc[0].rect
        shape = "landscape" if rect.width > rect.height else "portrait"
        avg = sum(r[1] for r in rows) / max(1, len(rows))
        low = sum(1 for r in rows if r[1] < LOW_TEXT)
        if avg < 3:
            guess = "no text layer: scanned pages, read the page images"
        elif shape == "landscape" and avg < 150:
            guess = "looks like a slide deck"
        elif avg > 250:
            guess = "looks like running text (course text, book or paper)"
        else:
            guess = "mixed layout"
        print(f"{name}: {doc.page_count} pages, {shape} {rect.width:.0f}x{rect.height:.0f}, {guess}")
        print(f"pages {a}-{b}: average {avg:.0f} words per page; {low} pages with under {LOW_TEXT} words (marked *)")
        print("* = almost no text layer: the content is a picture, look at the page image\n")
        for num, words, images, title in rows:
            star = "*" if words < LOW_TEXT else " "
            print(f"p{num:<4}{star} {words:>4} w  {images:>2} img  {title}")
    elif ext == ".pptx":
        slides = pptx_slides(path)
        a, b = parse_range(args.pages, len(slides))
        with_notes = sum(1 for s in slides if s["notes"])
        print(f"{name}: {len(slides)} slides, {with_notes} with speaker notes")
        print("The slides cannot be shown as pictures from a .pptx. Ask for a PDF export to see the figures.\n")
        for n in range(a, b + 1):
            s = slides[n - 1]
            words = sum(len(x.split()) for x in s["body"])
            flags = ("notes " if s["notes"] else "      ") + ("hidden " if s["hidden"] else "")
            print(f"s{n:<4} {words:>4} w  {s['pics']:>2} pic  {flags}{s['title'][:90]}")
    else:
        sys.exit("outline works on .pdf and .pptx files. Use: text")


def cmd_text(args):
    path = args.file
    if not readable(path):
        sys.exit(f"No text reader for this file type: {os.path.basename(path)}")
    ext = os.path.splitext(path)[1].lower()
    paged = ext in (".pdf", ".pptx")
    a = b = None
    if paged:
        last = need_fitz().open(path).page_count if ext == ".pdf" else len(pptx_slides(path))
        a, b = parse_range(args.pages, last)
    printed = 0
    for label, lines in units(path):
        if paged:
            num = int(re.match(r"[ps](\d+)", label).group(1))
            if not a <= num <= b:
                continue
        chunk = f"--- {label} ---\n" + "\n".join(lines) + "\n"
        if printed + len(chunk) > args.limit:
            print(chunk[: max(0, args.limit - printed)])
            print(f"\n[stopped at {args.limit} characters; narrow --pages or raise --limit]")
            return
        print(chunk, end="")
        printed += len(chunk)


def cmd_search(args):
    try:
        rx = re.compile(args.regex, re.I)
    except re.error as exc:
        sys.exit(f"Bad regular expression: {exc}")
    if os.path.isdir(args.target):
        folder, paths = walk(args.target)
    else:
        folder, paths = os.path.dirname(os.path.abspath(args.target)), [os.path.abspath(args.target)]
    hits, per_file, skipped, shown = 0, {}, [], 0
    for path in paths:
        if not readable(path):
            continue
        rel = os.path.relpath(path, folder)
        try:
            if path.lower().endswith(".pdf") and not args.books:
                if need_fitz().open(path).page_count > BOOK_PAGES:
                    skipped.append(rel)
                    continue
            for label, lines in units(path):
                for line in lines:
                    if rx.search(line):
                        hits += 1
                        per_file[rel] = per_file.get(rel, 0) + 1
                        if shown < args.max:
                            print(f"{rel} [{label}]: {line[:200]}")
                            shown += 1
        except Exception as exc:
            print(f"{rel}: cannot read ({type(exc).__name__})")
    print(f"\n{plural(hits, 'hit')} in {plural(len(per_file), 'file')}."
          + (f" {hits - shown} not shown (raise --max)." if hits > shown else ""))
    for rel, found in sorted(per_file.items(), key=lambda kv: -kv[1]):
        print(f"  {found:>4}  {rel}")
    if skipped:
        print(f"Skipped (over {BOOK_PAGES} pages, add --books to include): " + "; ".join(skipped))


def cmd_render(args):
    fitz = need_fitz()
    doc = fitz.open(args.pdf)
    a, b = parse_range(args.pages, doc.page_count)
    os.makedirs(args.out_dir, exist_ok=True)
    stem = re.sub(r"[^\w.-]+", "_", os.path.splitext(os.path.basename(args.pdf))[0])[:60]
    for i in range(a - 1, b):
        out = os.path.join(args.out_dir, f"{stem}_p{i + 1:03d}.png")
        doc[i].get_pixmap(dpi=args.dpi).save(out)
        print(out)


# ---------------------------------------------------------------- overview

def _table_after(lines, heading):
    """Rows (lists of cells) of the first markdown table after a '## heading' line."""
    rows, inside, started = [], False, False
    for line in lines:
        if line.startswith("## "):
            if started:
                break
            inside = line[3:].strip().lower().startswith(heading)
            continue
        if not inside:
            continue
        if line.lstrip().startswith("|"):
            started = True
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                rows.append(cells)
        elif started:
            break
    return rows


def course_summary(folder):
    name = os.path.basename(folder)
    out = [f"== {name}"]
    progress = os.path.join(folder, "study", "PROGRESS.md")
    plan = os.path.join(folder, "study", "STUDY_PLAN.md")
    _, paths = walk(folder)
    if not os.path.exists(plan):
        out.append(f"   no study plan yet ({plural(len(paths), 'file')} in the folder): run setup")
        return out
    lines = []
    if os.path.exists(progress):
        with open(progress, encoding="utf-8") as f:
            lines = f.read().splitlines()
    table = _table_after(lines, "sessions")
    if table:
        head = [c.lower() for c in table[0]]
        si = head.index("status") if "status" in head else None
        di = next((i for i, c in enumerate(head) if c.startswith("date")), None)
        counts, last = {}, ""
        for cells in table[1:]:
            if si is None or si >= len(cells):
                continue
            kind = "checkpoints/mock" if re.match(r"[A-Za-z]", cells[0]) else "sessions"
            status = cells[si].lower() or "not started"
            counts.setdefault(kind, {}).setdefault(status, 0)
            counts[kind][status] += 1
            if di is not None and di < len(cells):
                found = re.findall(r"\d{4}-\d{2}-\d{2}", cells[di])
                last = max([last] + found)
        for kind, c in counts.items():
            total = sum(c.values())
            detail = ", ".join(f"{v} {k}" for k, v in c.items())
            out.append(f"   {kind}: {c.get('done', 0)}/{total} done ({detail})")
        if last:
            out.append(f"   last finished: {last}")
    queue = _table_after(lines, "review queue")
    out.append(f"   review queue: {max(0, len(queue) - 1)} items")
    for line in lines:
        m = re.match(r"\s*-\s*\*\*(Next action|Session in progress|Resume point):\*\*\s*(.*)", line)
        if m and m.group(2).strip():
            out.append(f"   {m.group(1).lower()}: {m.group(2).strip()[:170]}")
    profile = os.path.join(folder, "CLAUDE.md")
    exam = []
    if os.path.exists(profile):
        with open(profile, encoding="utf-8") as f:
            for line in f:
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                if line.lstrip().startswith("|") and len(cells) >= 2 and re.fullmatch(r"\**(exam )?(date|dates|format)\**", cells[0].lower()):
                    exam.append((cells[0].strip("*").lower(), cells[1]))
    for key, value in exam:
        extra = ""
        if "date" in key:
            future = sorted(d for d in re.findall(r"\d{4}-\d{2}-\d{2}", value) if d >= date.today().isoformat())
            if future:
                extra = f"  (first in {(date.fromisoformat(future[0]) - date.today()).days} days)"
        out.append(f"   exam {key}: {value[:150]}{extra}")
    if not exam:
        out.append("   exam: not in table form, read the course profile (CLAUDE.md)")
    baseline = load_baseline(folder)
    if baseline is None:
        out.append("   files: no baseline yet")
    else:
        diff = compare([describe(p, folder) for p in paths], baseline)
        fresh = len(diff["new"]) + len(diff["changed"])
        out.append(f"   files: {fresh} new or changed since {baseline['accepted']}" + (": run sync" if fresh else ""))
    return out


def cmd_overview(args):
    root = os.path.abspath(args.folder)
    if not os.path.isdir(root):
        sys.exit(f"Not a folder: {root}")
    courses = sorted(d for d in os.listdir(root)
                     if os.path.isdir(os.path.join(root, d)) and not d.startswith((".", "_")))
    print(f"Semester folder: {root}\nToday: {date.today().isoformat()}\n")
    for course in courses:
        print("\n".join(course_summary(os.path.join(root, course))) + "\n")
    loose = [f for f in sorted(os.listdir(root))
             if os.path.isfile(os.path.join(root, f)) and f not in SKIP_NAMES and not f.startswith(".")]
    if loose:
        print("Loose files in the semester folder (not inside a course):")
        for f in loose:
            print(f"   {f}")


# ---------------------------------------------------------------- command line

def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    s = sub.add_parser("scan")
    s.add_argument("folder")
    s.add_argument("--all", action="store_true")
    s.add_argument("--flat", action="store_true")
    s.set_defaults(run=cmd_scan)

    s = sub.add_parser("accept")
    s.add_argument("folder")
    s.set_defaults(run=cmd_accept)

    s = sub.add_parser("outline")
    s.add_argument("file")
    s.add_argument("--pages")
    s.set_defaults(run=cmd_outline)

    s = sub.add_parser("text")
    s.add_argument("file")
    s.add_argument("--pages")
    s.add_argument("--limit", type=int, default=30000)
    s.set_defaults(run=cmd_text)

    s = sub.add_parser("search")
    s.add_argument("target")
    s.add_argument("regex")
    s.add_argument("--books", action="store_true")
    s.add_argument("--max", type=int, default=60)
    s.set_defaults(run=cmd_search)

    s = sub.add_parser("render")
    s.add_argument("pdf")
    s.add_argument("pages")
    s.add_argument("out_dir")
    s.add_argument("--dpi", type=int, default=110)
    s.set_defaults(run=cmd_render)

    s = sub.add_parser("overview")
    s.add_argument("folder")
    s.set_defaults(run=cmd_overview)

    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
