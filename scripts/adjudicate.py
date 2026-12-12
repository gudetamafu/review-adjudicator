"""Rule on a reviewer's findings one at a time, against the record, and prove none was skipped.

    python adjudicate.py split REVIEW.md -o findings.csv [--reviewer NAME] [--prefix R]
    python adjudicate.py check rulings.csv --findings findings.csv [--log CHANGE_LOG.csv | --log log.xlsx
                               [--log-tab "CHANGE LOG"]] [--report adjudication.md]

`split` numbers every finding in a review (an AI's answer saved as text) so that each one gets a ruling.
It reads the shapes reviewers use:
  numbered items          1.  1)  (1)  1.1  2.3.1
  labelled items          B1.  F-7:  **N2.**  - **B1.** text  Finding 3:  Issue #4 -
  numbered headings       ### 1. Title   #### 2.1 Title   ### Finding 3: Title
  severity headings       ### High - Title   ### [Medium] Title
  table rows              | 6 | finding | patch |   and tables pasted from a chat window as tab-separated text
  bullets                 - text   * text   (each one a finding when the review has no labels)
A heading or item takes the lines, bullets and code under it. A numbered heading with numbered items under
it is a section, and its items are the findings. A bullet whose bold lead-in repeats across findings
(**Where:**, **Fix:**) is a field of its finding; one with a topic of its own is split out as a point.
Chat-window escapes (2\\. Title) and quote marks (> 1. Title) are undone first. When in doubt it splits more,
not less: an extra row is ruled "not a finding" with a reason, while two findings glued into one would lose a
ruling without a trace.

It lists for a person (REVIEW), never deciding alone:
  OUTSIDE   text that is part of no finding (does it hold one?)
  INSIDE    a line inside a finding that starts like a label of its own (X01:, B2 ...): is it one finding?
  GROUP     a finding whose sub-points (1.1, 1.2) are findings too: is it only their title?
  SECTION   a numbered heading with text of its own and numbered items under it: both have rows
  POINTS    bullets split out of a finding as points of their own
  NUMBERING a label the reviewer skipped or used twice
  NOT SEEN  the reviewer says it could not open or check something
  FENCE     a code block that never closes, so the lines after it were read as text

`check` reads the rulings, one row per finding: id, ruling, reason, record, action. The ruling is one of
  adopted               the finding is right as written;
  adopted in substance  right in substance, put in other words (the reason says how);
  rejected              wrong against the record (the record column names the source that shows it);
  already done          right, and already so in the record;
  not checkable         the record cannot settle it; it goes to the person, with what is missing;
  not a finding         an endorsement, a title, a repeat of another finding or a note on the review's limits.
It fails (PROBLEM) on a finding with no ruling, a ruling for no finding, a finding ruled twice, a ruling not
in that list, a ruling with no reason, a ruling (other than not checkable and not a finding) with no record,
an adopted finding with no action, and an action citing a change-log entry (#12) that the log does not hold.
It lists for a person (REVIEW) every finding not checkable or not a finding, and a change-log entry that
repeats the reviewer's own words. The ruling, in your words, is what goes into the log.
It refuses (ERROR) a findings file that holds one id twice, as when two reviews are split with the same
--prefix and joined: give each review its own.
--report writes the adjudication as a Markdown table, to keep with the record.
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

RULINGS = ("adopted", "adopted in substance", "rejected", "already done", "not checkable", "not a finding")
NEEDS_RECORD = ("adopted", "adopted in substance", "rejected", "already done")
NEEDS_ACTION = ("adopted", "adopted in substance")
FOR_THE_PERSON = ("not checkable", "not a finding")
COLUMNS = ("id", "ruling", "reason", "record", "action")

LABEL = r"\d+(?:\.\d+)*|[A-Z]{1,4}-?\d+(?:\.\d+)*"
LEAD = re.compile(
    r"^(?P<b1>\*\*|__)?"
    r"(?P<kw>(?i:finding|issue|item|point|concern|problem|comment|observation)\s+#?)?"
    r"(?:\((?P<paren>" + LABEL + r")\)|(?P<label>" + LABEL + r"))"
    r"(?P<t1>[.):])?"
    r"(?P<b2>\*\*|__)?"
    r"(?P<t2>[.):]|\s+[—–-](?=\s|$))?"
    r"(?:\s+(?P<rest>\S.*?))?\s*$")
CELL_LABEL = re.compile(r"^\(?(?:\*\*|__)?(" + LABEL + r")(?:\*\*|__)?\)?[.):]?$")
SEVERITY = re.compile(
    r"^(?:\*\*|__)?\[?(?i:critical|blocker|blocking|severe|high|major|medium|moderate|low|minor|info|"
    r"informational|nit|nitpick)\]?(?:\*\*|__)?(?:\s*[—–:|-]\s*|\]\s*|\s+\(|$)")
HEAD = re.compile(r"^ {0,3}(#{1,6}) +(.*?)\s*#*\s*$")
BOLDLINE = re.compile(r"^(\*\*|__)(?P<t>[^*_].*?)\1:?$")
BOLD_LEAD = re.compile(r"^(?:\*\*[^*]{1,100}?(?:[:.]\*\*|\*\*[:.])|__[^_]{1,100}?(?:[:.]__|__[:.]))")
KEY = re.compile(r"^(\*\*|__)(.+?)\1\s*(:)?")
FIELD_WORDS = {
    "what", "where", "why", "how", "when", "which", "fix", "fixes", "patch", "suggested", "recommended",
    "recommendation", "suggestion", "evidence", "proof", "risk", "action", "actions", "impact", "severity",
    "confidence", "sureness", "certainty", "location", "file", "files", "section", "failure", "failing",
    "test", "tests", "example", "assessment", "details", "detail", "problem", "issue", "cause", "effect",
    "context", "rationale", "reason", "result", "status", "verdict", "priority", "category", "type", "exact",
    "concrete", "smallest", "expected", "actual", "steps", "reproduction", "repro", "current", "proposed",
    "replacement", "summary", "scope", "notes", "note", "sources", "source", "references", "reference"}
BULLET = re.compile(r"^(\s*)[-*+•]\s+(.*)$")
RULE = re.compile(r"^\s{0,3}([-*_])(?:\s*\1){2,}\s*$")
ESCAPED = re.compile(r"\\([\\`*_{}\[\]()#+\-.!|>~])")
QUOTE = re.compile(r"^(\s*)(?:>\s?)+")
FENCE = re.compile(r"^\s*(```|~~~)")
SEP = re.compile(r"^:?-{2,}:?$")
LOOSE = re.compile(r"^(?:[-*+•]\s+)?(?:\*\*|__)?"
                   r"(?:\(?\d+(?:\.\d+)+\)?(?=[\s.):*_])|[A-Z]{1,3}\d+(?:\.\d+)*(?=[\s.):*_—–-])|"
                   r"[A-Z]{1,3}-\d+(?=[.):]))")
UNSEEN = re.compile(r"\b(?:could not|couldn't|cannot|can't|unable to|was not able to|did not have|don't have|"
                    r"do not have|not provided|not checked|not verified|unverified|no access|not attached)\b", re.I)
LOG_REF = re.compile(r"#(\d+)\b")


@dataclass
class Label:
    label: str
    text: str


@dataclass
class Tok:
    kind: str                 # blank, sep, head, item, bullet, text
    indent: int = 0
    level: int = 0            # headings: 1-6, a bold line 7
    label: str = ""
    style: str = ""           # head: labeled, severity, plain; item: list, row
    text: str = ""
    raw: str = ""


@dataclass
class Finding:
    kind: str                 # head, item, bullet
    section: str
    label: str
    text: str
    lines: list[str] = field(default_factory=list)
    id: str = ""


def short(s: str, n: int = 90) -> str:
    s = " ".join(s.split())
    return s if len(s) <= n else s[: n - 3] + "..."


def strip_bold(s: str) -> str:
    s = s.strip()
    for b in ("**", "__"):
        if s.startswith(b) and s.endswith(b) and len(s) > 4:
            s = s[2:-2].strip()
    return s.rstrip(":").strip()


def parse_label(s: str) -> Label | None:
    """The finding label at the start of s, if s starts with one."""
    m = LEAD.match(s.strip())
    if not m:
        return None
    label = m.group("paren") or m.group("label")
    t1, t2, b1, b2 = m.group("t1"), m.group("t2"), m.group("b1"), m.group("b2")
    marked = bool(t1 or t2)
    if not (m.group("paren") or m.group("kw")):
        if label.isdigit() and not marked:
            return None                                     # 2024 report, 3 tests
        if label[0].isalpha() and not (marked or (b1 and b2)):
            return None                                     # UTF-8 text, A1 paper
    rest = (m.group("rest") or "").strip()
    if b1 and not b2 and b1 in rest:                        # **1. A title in bold.** Then the text
        rest = rest.replace(b1, "", 1).strip()
    return Label(label, rest)


def lead_key(text: str) -> str | None:
    """The bold lead-in of a bullet, such as 'where' in '**Where:** ...', when it ends in a colon."""
    m = KEY.match(text)
    if not m:
        return None
    key = m.group(2).strip()
    if not (key.endswith(":") or m.group(3)):
        return None
    return " ".join(re.findall(r"[a-z0-9]+", key.lower())[:5]) or None


def indent_of(s: str) -> int:
    e = s.expandtabs(4)
    return len(e) - len(e.lstrip())


def clean(line: str) -> str:
    """A line as the reader sees it: chat-window escapes (2\\. or today\\_inputs) undone, quote marks removed."""
    line = ESCAPED.sub(r"\1", line.rstrip())
    return QUOTE.sub(r"\1", line)


def fences(lines: list[str]) -> tuple[dict[int, int], list[int]]:
    """Closed code fences (first line -> last line), and the lines of fences that are never closed."""
    pairs, unclosed, start = {}, [], None
    for i, line in enumerate(lines):
        if FENCE.match(line):
            if start is None:
                start = i
            else:
                pairs[start], start = i, None
    if start is not None:
        unclosed.append(start)
    return pairs, unclosed


def tokenize(lines: list[str]) -> list[Tok]:
    toks: list[Tok] = []
    lines = [clean(x) for x in lines]
    pairs, _ = fences(lines)
    skip_to = -1
    for i, raw in enumerate(lines):
        if i <= skip_to:
            continue
        if i in pairs:                                      # a code block is never a finding of its own
            skip_to = pairs[i]
            n = skip_to - i - 1
            toks.append(Tok("code", text=f"[code block, {n} line{'s' if n != 1 else ''}]",
                            raw=f"[code block, {n} line{'s' if n != 1 else ''}] {lines[i + 1].strip() if n else ''}"))
            continue
        s = raw.rstrip()
        if not s.strip() or RULE.match(s):
            toks.append(Tok("blank", raw=raw))
            continue
        h = HEAD.match(s)
        if h:
            level, text = len(h.group(1)), h.group(2)
            lab = parse_label(text)
            if lab:
                toks.append(Tok("head", level=level, label=lab.label, style="labeled", text=lab.text, raw=raw))
            else:
                style = "severity" if SEVERITY.match(text) else "plain"
                toks.append(Tok("head", level=level, style=style, text=text, raw=raw))
            continue
        ind, body = indent_of(s), s.strip()
        if body.startswith("|"):
            cells = [c.strip() for c in body.strip("|").split("|")]
            if all(SEP.match(c) for c in cells if c):
                toks.append(Tok("sep", raw=raw))
                continue
            nxt = lines[i + 1].strip() if i + 1 < len(lines) else ""
            if nxt.startswith("|") and all(SEP.match(c.strip()) for c in nxt.strip("|").split("|") if c.strip()):
                toks.append(Tok("sep", raw=raw))           # a table's header row
                continue
            m = CELL_LABEL.match(cells[0]) if cells else None
            if m and len(cells) > 1:
                toks.append(Tok("item", ind, label=m.group(1), style="row",
                                text=" | ".join(c for c in cells[1:] if c), raw=raw))
            else:
                toks.append(Tok("text", ind, text=body, raw=raw))
            continue
        if "\t" in body:                                    # a table copied out of a chat window
            cells = [c.strip() for c in body.split("\t")]
            m = CELL_LABEL.match(cells[0])
            if m and len(cells) > 1 and any(cells[1:]):
                toks.append(Tok("item", ind, label=m.group(1), style="row",
                                text=" | ".join(c for c in cells[1:] if c), raw=raw))
                continue
            if cells[0] in ("#", "No.", "No", "Id", "ID", "Ref"):
                toks.append(Tok("sep", raw=raw))           # its header row
                continue
        b = BULLET.match(s)
        if b:
            inner = b.group(2).strip()
            lab = parse_label(inner) if inner.startswith(("**", "__")) else None
            if lab:
                toks.append(Tok("item", ind, label=lab.label, style="list", text=lab.text, raw=raw))
            else:
                toks.append(Tok("bullet", ind, text=inner, raw=raw))
            continue
        lab = parse_label(body)
        if lab:
            toks.append(Tok("item", ind, label=lab.label, style="list", text=lab.text, raw=raw))
            continue
        bl = BOLDLINE.match(body)
        if bl:
            text = bl.group("t").strip()
            style = "severity" if SEVERITY.match(text) else "plain"
            toks.append(Tok("head", level=7, style=style, text=text, raw=raw))
            continue
        toks.append(Tok("text", ind, text=body, raw=raw))
    return toks


def scope_end(toks: list[Tok], i: int) -> int:
    """Index of the first token after heading i that is a heading of the same level or higher."""
    lvl = toks[i].level
    for j in range(i + 1, len(toks)):
        if toks[j].kind == "head" and toks[j].level <= lvl:
            return j
    return len(toks)


def heading_roles(toks: list[Tok]) -> tuple[dict[int, str], set[int]]:
    """Whether each labeled or severity heading is a finding or a section, and which headings to flag."""
    roles, flagged = {}, set()
    for i, t in enumerate(toks):
        if t.kind != "head" or t.style == "plain":
            continue
        end = scope_end(toks, i)
        inner = toks[i + 1:end]
        holds = [k for k, u in enumerate(inner)
                 if (u.kind == "item" and u.indent < 2)
                 or (u.kind == "head" and u.level > t.level and u.style in ("labeled", "severity"))]
        roles[i] = "section" if holds else "finding"
        if holds and t.style == "labeled" and any(u.kind == "text" for u in inner[: holds[0]]):
            flagged.add(i)
    return roles, flagged


def split(text: str, reviewer: str = "", prefix: str = "R") -> tuple[list[Finding], list[str], list[str]]:
    """Findings, outside lines and REVIEW notes for a review's text."""
    toks = tokenize(text.splitlines())
    roles, flagged = heading_roles(toks)

    # The body of a heading that is a finding: everything up to the next heading at its level or higher.
    in_body = [False] * len(toks)
    for i, role in roles.items():
        if role == "finding":
            for j in range(i + 1, scope_end(toks, i)):
                in_body[j] = True
    items = [t.indent for k, t in enumerate(toks) if t.kind == "item" and not in_body[k]]
    bullets = [t.indent for k, t in enumerate(toks) if t.kind == "bullet" and not in_body[k]]
    top = min(items) if items else (min(bullets) if bullets else 0)

    # A bullet's bold lead-in is a field of its finding when the review repeats it ("**Where:**" under every
    # finding) or it names a common field. Any other bold lead-in starts a point of its own.
    keys: dict[str, int] = {}
    for t in toks:
        key = lead_key(t.text) if t.kind == "bullet" else None
        if key:
            keys[key] = keys.get(key, 0) + 1

    def is_point(t: Tok) -> bool:
        key = lead_key(t.text) if t.kind == "bullet" else None
        return bool(key) and keys[key] < 2 and key.split()[0] not in FIELD_WORDS

    findings: list[Finding] = []
    outside: list[str] = []
    notes: list[tuple] = []
    stack: list[tuple[int, str]] = []                      # the sections around the current line
    cur, anchor, head_level, gap, table_at = None, None, None, False, -1
    points: dict[int, list[int]] = {}
    section_labels: list[tuple[str, str]] = []             # numbered headings read as sections

    def section() -> str:
        return stack[-1][1] if stack else ""

    def add(f: Finding) -> Finding:
        findings.append(f)
        return f

    def attach(t: Tok) -> None:
        nonlocal cur
        line = t.raw.strip()
        if anchor is not None and is_point(t):
            cur = add(Finding("point", section(), "", t.text))
            points.setdefault(anchor, []).append(len(findings) - 1)
            return
        cur.lines.append(line)
        if t.kind != "head" and LOOSE.match(t.text if t.kind != "item" else line.lstrip("-*+• ")):
            notes.append(("INSIDE", len(findings) - 1, line))

    for k, t in enumerate(toks):
        if t.kind == "sep":
            continue
        if t.kind == "blank":
            gap = True
            continue
        if t.kind == "head":
            if head_level is not None and t.level > head_level:
                attach(t)
                continue
            head_level, cur, gap = None, None, False
            while stack and stack[-1][0] >= t.level:
                stack.pop()
            name = strip_bold(t.text if not t.label else f"{t.label}. {t.text}")
            if roles.get(k) == "finding" or k in flagged:
                cur = add(Finding("head", section(), t.label, t.text))
                anchor, head_level = len(findings) - 1, t.level
                if k in flagged:                            # its own text, then numbered items of its own
                    stack.append((t.level, name))
                    notes.append(("SECTION", len(findings) - 1, name))
            else:
                if t.label:
                    section_labels.append((section(), t.label))
                stack.append((t.level, name))
                anchor = None
            continue
        if head_level is not None and t.kind == "item" and t.indent < 2:
            head_level = None                               # the first numbered item under the heading
        if head_level is not None:                          # inside a heading's finding
            attach(t)
            gap = False
            continue
        if t.kind == "code":
            if cur is not None:
                attach(t)
            else:
                outside.append(t.raw)
            continue
        if t.kind == "item":
            nested_step = t.indent > top and t.label.isdigit() and t.style == "list"
            if cur is not None and nested_step:
                attach(t)
            else:
                cur = add(Finding("item", section(), t.label, t.text))
                anchor = len(findings) - 1
            gap = False
            continue
        if t.kind == "bullet":
            starts = t.indent <= top and (not items or cur is None or cur.kind == "bullet" or gap)
            if starts:
                cur = add(Finding("bullet", section(), "", t.text))
                anchor = len(findings) - 1
            elif cur is not None:
                attach(t)
            else:
                outside.append(t.raw.strip())
            gap = False
            continue
        # text
        if cur is not None and (t.indent > top or not gap or (cur.kind == "item" and BOLD_LEAD.match(t.text))):
            attach(t)
        elif t.text.startswith("|") and table_at == k - 1:  # the next row of a table outside the findings
            rows, first = outside[-1]
            outside[-1] = (rows + 1, first)
            table_at = k
        else:
            outside.append((1, t.raw.strip()) if t.text.startswith("|") else t.raw.strip())
            table_at = k if t.text.startswith("|") else -1
            cur = anchor = None
        gap = False

    outside = [x if isinstance(x, str) else (x[1] if x[0] == 1 else f"[table, {x[0]} rows] {x[1]}")
               for x in outside]
    width = max(2, len(str(len(findings))))
    for n, f in enumerate(findings, 1):
        f.id = f"{prefix}{n:0{width}d}"
    review = []
    for kind, a, b in notes:
        if kind == "INSIDE":
            review.append(f"INSIDE: {findings[a].id} holds a line that starts like a label of its own: {short(b, 80)}")
        elif kind == "SECTION":
            kids = [g.id for g in findings[a + 1:] if g.section == b]
            review.append(f"SECTION: {findings[a].id} ('{short(b, 50)}') has text of its own and numbered items "
                          f"under it, split out as {', '.join(kids) or 'nothing'}. Items that are only its steps "
                          f"are ruled 'not a finding'; so is {findings[a].id} if it is only their title.")
    for a, kids in points.items():
        ids = ", ".join(findings[k].id for k in kids)
        review.append(f"POINTS: bullets under {findings[a].id} read as points of their own and were split out as "
                      f"{ids}. A bullet that is only a detail of {findings[a].id} is ruled 'not a finding'; so is "
                      f"{findings[a].id} if it is only their title.")
    review += numbering([(f.section, f.label) for f in findings if f.label] + section_labels)
    for n in fences([clean(x) for x in text.splitlines()])[1]:
        review.append(f"FENCE: a code fence opened at line {n + 1} is never closed, so the lines after it were "
                      f"read as text. Check that nothing after it is missing.")
    for f in findings:
        kids = [g.id for g in findings if g.label.startswith(f.label + ".")] if f.label else []
        if kids:
            review.append(f"GROUP: {f.id} ({f.label}) has sub-points {', '.join(kids)}. If {f.id} is only their "
                          f"title, rule it 'not a finding'.")
    for f in findings:
        if UNSEEN.search(full_text(f)):
            review.append(f"NOT SEEN: in {f.id} the reviewer says it could not open or check something")
    for line in outside:
        if UNSEEN.search(line):
            review.append(f"NOT SEEN: outside the findings, the reviewer says it could not open or check something: "
                          f"{short(line, 70)}")
    return findings, outside, review


def full_text(f: Finding) -> str:
    return " ".join([f.text] + f.lines)


def numbering(labelled: list[tuple[str, str]]) -> list[str]:
    """A label the reviewer skipped or used twice, numbered per section if the reviewer restarts per section."""
    groups: dict[str, list[tuple[str, int, str]]] = {}
    for sec, label in labelled:
        m = re.fullmatch(r"(.*?)(\d+)", label)
        if m:
            groups.setdefault(m.group(1), []).append((sec, int(m.group(2)), label))
    out = []
    for pre, seq in groups.items():
        labels = [lab for _, _, lab in seq]
        twice = sorted({lab for lab in labels if labels.count(lab) > 1})
        same_section = [lab for lab in twice
                        if len({s for s, _, x in seq if x == lab}) < labels.count(lab)]
        if same_section:
            out.append(f"NUMBERING: the reviewer's labels {', '.join(pre + x[len(pre):] for x in same_section)} "
                       f"repeat within one section (a list that restarts?). Check that no finding was lost.")
        runs = {}
        for sec, n, _ in seq:
            runs.setdefault(sec if twice else "", []).append(n)
        for sec, nums in runs.items():
            missing = sorted(set(range(min(nums), max(nums) + 1)) - set(nums))
            # Lettered labels that are mostly gaps (D-1, D-19) cite the reviewed document, not the review.
            if missing and pre and pre[0].isalpha() and len(missing) > len(set(nums)):
                continue
            if missing:
                where = f" in section '{short(sec, 40)}'" if sec else ""
                out.append(f"NUMBERING: the reviewer's labels skip {', '.join(pre + str(n) for n in missing)}{where}")
    return out


def cmd_split(a) -> int:
    text = Path(a.review).read_text(encoding="utf-8-sig")
    findings, outside, review = split(text, a.reviewer, a.prefix)
    if not findings:
        print("ERROR: no findings in the review: no numbered, labelled or bulleted items and no numbered or "
              "severity headings. Ask the reviewer for numbered findings.")
        return 1
    with open(a.output, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "reviewer", "section", "label", "finding"])
        for f in findings:
            w.writerow([f.id, a.reviewer, f.section, f.label, " ".join([f.text] + f.lines).strip()])
    print(f"split: {len(findings)} finding(s) from {Path(a.review).name} -> {a.output}")
    for f in findings:
        where = f"[{short(f.section, 30)}] " if f.section else ""
        lab = f"{f.label} " if f.label else ""
        print(f"  {f.id}  {where}{lab}{short(f.text or ' '.join(f.lines), 80)}")
    for line in review:
        print("REVIEW " + line)
    for line in outside:
        print(f"REVIEW OUTSIDE: {short(line, 100)} (does it hold a finding?)")
    return 0


def read_log(path: str, tab: str) -> dict[str, str]:
    """Change-log entries by number: '12' -> the entry's text."""
    if path.lower().endswith((".xlsx", ".xlsm")):
        import openpyxl
        wb = openpyxl.load_workbook(path, data_only=True)
        if tab not in wb.sheetnames:
            raise SystemExit(f"ERROR: the workbook has no tab named {tab!r}")
        rows = [[("" if v is None else str(v)) for v in r] for r in wb[tab].iter_rows(values_only=True)]
    else:
        with open(path, newline="", encoding="utf-8-sig") as fh:
            rows = list(csv.reader(fh))
    log = {}
    for r in rows:
        num = (r[0] if r else "").strip().lstrip("#").removesuffix(".0")
        if num.isdigit():
            log[num] = " ".join(r[1:])
    return log


def repeats(entry: str, finding: str, n: int = 8) -> bool:
    """Whether the log entry carries a run of n words straight from the finding."""
    w = re.findall(r"[a-z0-9']+", finding.lower())
    e = " " + " ".join(re.findall(r"[a-z0-9']+", entry.lower())) + " "
    return any(" " + " ".join(w[i:i + n]) + " " in e for i in range(len(w) - n + 1))


def read_findings(path: str) -> tuple[dict[str, dict], list[str]]:
    """Findings by id, and a line for each id the file holds more than once.

    A second row with an id already read would otherwise replace the first, and that finding would need no
    ruling: the check would pass with it gone. Two reviews split with the same --prefix and joined do this."""
    findings, first, clashes = {}, {}, []
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        for r in reader:
            fid = r["id"]
            if fid in findings:
                clashes.append(f"{Path(path).name} holds {fid} twice: line {first[fid]} "
                               f"({about(findings[fid])}) and line {reader.line_num} ({about(r)})")
                continue
            findings[fid], first[fid] = r, reader.line_num
    return findings, clashes


def about(row: dict) -> str:
    """A finding in a few words, with its reviewer when the row names one."""
    who = (row.get("reviewer") or "").strip()
    return (f"{who}: " if who else "") + short(row.get("finding") or "", 50)


def cmd_check(a) -> int:
    findings, clashes = read_findings(a.findings)
    if clashes:
        for c in clashes:
            print(f"ERROR: {c}")
        print("Every finding needs an id of its own, or one of them goes unruled. Split each review with its own "
              "--prefix (such as G for a Gemini review) before joining the findings files.")
        return 1
    with open(a.rulings, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        missing_cols = [c for c in COLUMNS if c not in (reader.fieldnames or [])]
        if missing_cols:
            print(f"ERROR: rulings.csv has no column {', '.join(missing_cols)}. Its header must be "
                  f"{','.join(COLUMNS)}")
            return 1
        rulings = [{k: (v or "").strip() for k, v in r.items() if k} for r in reader]
    log = read_log(a.log, a.log_tab) if a.log else None
    problems, review, seen = [], [], {}
    for r in rulings:
        rid, ruling = r.get("id", ""), r.get("ruling", "").lower()
        if rid in seen:
            problems.append(f"{rid} is ruled twice")
            continue
        seen[rid] = r
        if rid not in findings:
            problems.append(f"{rid} is ruled, but there is no such finding")
            continue
        if ruling not in RULINGS:
            problems.append(f"{rid}: '{r.get('ruling', '')}' is not a ruling. Use one of: {', '.join(RULINGS)}")
            continue
        if not r.get("reason"):
            problems.append(f"{rid} is ruled '{ruling}' with no reason")
        if ruling in NEEDS_RECORD and not r.get("record"):
            problems.append(f"{rid} is ruled '{ruling}' with no record: name the source it was checked against")
        if ruling in NEEDS_ACTION and not r.get("action"):
            problems.append(f"{rid} is ruled '{ruling}', and nothing says what changes")
        if ruling in FOR_THE_PERSON:
            review.append(f"{ruling.upper()} {rid}: {short(findings[rid]['finding'], 70)} -> {r.get('reason', '')}")
        for num in LOG_REF.findall(r.get("action", "")):
            if log is None:
                review.append(f"LOG {rid}: cites change log #{num}. Give --log to check that it is there.")
            elif num not in log:
                problems.append(f"{rid}: the action cites change log #{num}, which the log does not hold")
            elif repeats(log[num], findings[rid]["finding"]):
                review.append(f"LOG {rid}: change log #{num} repeats the reviewer's words. Record the ruling in "
                              f"your own words.")
    for fid in findings:
        if fid not in seen:
            problems.append(f"{fid} has no ruling: {short(findings[fid]['finding'], 70)}")

    counts = {k: sum(1 for r in seen.values() if r.get("ruling", "").lower() == k) for k in RULINGS}
    print(f"rulings: {len(seen)} for {len(findings)} finding(s): " + ", ".join(f"{k} {v}" for k, v in counts.items()))
    for r in seen.values():
        if r.get("ruling", "").lower() in NEEDS_ACTION and r.get("action"):
            print(f"  {r['id']}  {r['ruling']}: {short(r['action'], 100)}")
    if a.report:
        with open(a.report, "w", encoding="utf-8") as fh:
            fh.write(f"# Adjudication\n\n{len(seen)} ruling(s) for {len(findings)} finding(s): " +
                     ", ".join(f"{k} {v}" for k, v in counts.items()) + ".\n\n")
            fh.write("| Id | Finding | Ruling | Reason | Record | Action |\n|---|---|---|---|---|---|\n")
            for fid, f in findings.items():
                r = seen.get(fid, {})
                cells = [fid, short(f["finding"], 120), r.get("ruling", "(none)"), r.get("reason", ""),
                         r.get("record", ""), r.get("action", "")]
                fh.write("| " + " | ".join(c.replace("|", "/") for c in cells) + " |\n")
        print(f"  report -> {a.report}")
    for line in review:
        print("REVIEW " + line)
    for p in problems:
        print(f"PROBLEM: {p}")
    print("RESULT:", "PASS" if not problems else "FAIL")
    return 1 if problems else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("split", help="number every finding in a review")
    s.add_argument("review")
    s.add_argument("-o", "--output", default="findings.csv")
    s.add_argument("--reviewer", default="")
    s.add_argument("--prefix", default="R", help="letter for the finding ids, such as G for a Gemini review")
    c = sub.add_parser("check", help="prove every finding has one complete ruling")
    c.add_argument("rulings")
    c.add_argument("--findings", required=True)
    c.add_argument("--log")
    c.add_argument("--log-tab", default="CHANGE LOG")
    c.add_argument("--report")
    a = ap.parse_args(argv)
    return cmd_split(a) if a.cmd == "split" else cmd_check(a)


if __name__ == "__main__":
    sys.exit(main())
