---
name: review-adjudicator
description: Rules on another AI's review of your work, one finding at a time, against the record. Numbers every finding so none is skipped, rules each one adopted, adopted in substance, rejected, already done, not checkable or not a finding, with a reason and the source checked, and proves the rulings complete before anything changes. Use when a code review, audit or second opinion from another AI or a person is brought in, or when a brief for one is wanted.
---

# Review adjudicator

Other AI tools make good reviewers and unreliable witnesses. They find real problems. They also invent
details, review files they never had, read part of a file and call the rest missing, and argue from wrong
premises. So a review is a list of claims to check, never a list of changes to make. Every finding gets a
ruling against the record, and the record wins every conflict. Claude rules and gives the reason. It never
defers to a reviewer's confidence, or to how many points it makes.

The script is `scripts/adjudicate.py` in this skill's folder. It needs Python 3.10 or later, and openpyxl
only to read a change log kept in a workbook.

## When

- A review, audit or second opinion of the work, from another AI or a person, is brought in.
- A brief for a reviewer is wanted.
- Not for making the changes. Each adopted finding becomes a task of its own, such as a commit, an edit or a
  rebuild, with its own go.

## 1. The brief

The reviewer gets a written brief, not a conversation:

```text
You are reviewing: [what the work is], attached as [files], at version [commit, tag or file hash].

What it is for: [the larger picture, and how this piece fits what came before it].

Layout: [how the material is organized: files, sections, what each part does].

Rules the work follows (do not recommend breaking them):
- [rule]

Settled, not to be reopened: [decisions that are final, with why].

What I want back:
- Findings only, numbered. No rewrite of the whole thing.
- Each finding gives its place (file and line, section, page), what is wrong, and the evidence.
- Say "not checked" for anything you could not open, read or run. Do not guess at content you do not have.
- Errors (wrong against the source) under one heading, suggestions (style, order, emphasis) under another.
```

- **Pin the version.** Name the commit, tag or file hash the reviewer gets, and rule against that version,
  not against whatever is current when the answer comes back.
- **Give context, not conclusions.** Say what the work is and how it fits. Don't say what you think is wrong
  or where to look: a brief that steers the reviewer gets your own conclusions back.
- **One review, one fresh chat.** Don't reuse a reviewer's thread for a second review or a re-review. It
  remembers its last answer and the changes it asked for, and reviews those instead of the work.
- **Give the reviewer only what the review needs.** What goes to another service is the person's decision.
  Personal details and files they have not chosen to share stay out.
- **Send files with their values.** A spreadsheet without its stored values, or a notebook without its
  outputs, reads as blanks, and the blanks get reported as errors.

## 2. Number every finding

Save the reviewer's answer as text, word for word. Markdown is best: use the chat window's copy button.
Then run:

```
python scripts/adjudicate.py split review.md -o findings.csv --reviewer "Reviewer A" --prefix A
```

It reads numbered and lettered items (`1.`, `1.1`, `B2.`, `**F-7:**`), numbered and severity headings
(`### 3. Title`, `### High - Title`), table rows (`| 6 | ... |`, and tables pasted as tab-separated text),
and bullets. Each finding gets an id (A01, A02 ...) and takes the lines under it. When in doubt it splits
more, not less: an extra row costs one ruling, while two findings glued into one lose a ruling without a
trace. Then read each REVIEW line:

| Line | What it means | What to do |
|---|---|---|
| OUTSIDE | text that is part of no finding | if it holds a finding, add it to findings.csv under the next id |
| INSIDE | a line in a finding that starts like a label of its own | if it is a second finding, add it as a new row |
| GROUP, SECTION, POINTS | a heading and its parts were given rows of their own | rule whichever is only a title or a detail "not a finding" |
| NUMBERING | the reviewer's labels skip or repeat | check that nothing was lost; a cut-off paste is the usual cause |
| NOT SEEN | the reviewer could not open or check something | it limits the review; tell the person |
| FENCE | a code block that never closes | check that nothing after it is missing |

Never merge or delete rows in findings.csv. An extra row is disposed of by a ruling, so the record shows why.
Tell the person how many findings there are before ruling begins.

## 3. Rule on each one, against the record

For each finding, in order:

- **Open the place it names, in the record itself**: the file at the reviewed version, the document, the
  data. Not memory, not a summary, not the reviewer's quotation of it.
- **When the work can be run, run it.** A test, a reproduction or the real application settles what reading
  cannot, in either direction.
- **Read what is there, and rule:**

| Ruling | When | The record column | The action column |
|---|---|---|---|
| adopted | right as written | the source that shows it | what changes, such as change log #12 |
| adopted in substance | right in substance; the reason says how it is put instead | the source | what changes |
| rejected | wrong against the record | the source that shows it is wrong | empty |
| already done | right, and already so | where it already is | empty |
| not checkable | the record cannot settle it; the reason says what would | empty | empty |
| not a finding | an endorsement, a title, a detail of another finding, or a note on the review's limits | empty | empty |

- **The reason is one or two sentences in your own words.** The record names the exact source: file and line
  at a version, document and section, or the command that was run and what it showed.
- **Watch for the usual failures:** a detail the record does not hold, such as a line, a function, a number
  or a rule; a file the reviewer never had; part of a file read and the rest called missing; a wrong premise
  about how the work is organized; advice to break a project rule or reopen a settled decision, which is
  rejected with the rule cited.
- **When the reviewer is right and the record is wrong, the finding is adopted**, however inconvenient.
  When the reviewer is confident and the record disagrees, the record wins.
- **Rule; don't defer.** Never "the reviewer may have a point". If the record cannot settle a finding, it is
  not checkable, and the reason says what would settle it.
- **"Not a finding" is not a way out.** It is for rows that claim no defect. A claim that is wrong is
  rejected, with the record that shows it.
- **A finding that touches something already shipped, released or sent** is ruled on like any other, then
  flagged to the person. How a correction goes out is their decision.
- **Two reviewers who disagree** are each ruled against the record. If the record does not settle it, both
  go to the person.

Write the rulings to `rulings.csv`, one row per finding (the format is below).

## 4. Check the rulings

```
python scripts/adjudicate.py check rulings.csv --findings findings.csv --log changelog.csv --report adjudication.md
```

`--log` is the change log: a CSV with each entry's number in its first column, or a workbook's tab
(`--log-tab` names it). An action cites an entry as `#12`. **RESULT: PASS** is required. The check fails on
a finding with no ruling, a ruling for no finding, a finding ruled twice, an unknown ruling, a ruling with no
reason, a ruling with no record where one is needed, an adopted finding with nothing saying what changes, and
an action citing a change-log entry that is not there. It refuses a findings file that holds one id twice:
two reviews split with the same `--prefix` and joined would otherwise lose a finding with the check still
passing, so give each review its own prefix. It lists every finding not checkable or not a finding, and any
change-log entry that repeats the reviewer's own words.

Run it once before any change is made, without `--log`. It then lists each change-log number cited, to be
checked once the changes are done. Run it again with `--log` after.

## 5. Give the person the result

- **The counts first.** Then each adopted finding with its action, then each one not checkable with what is
  needed, then the rejections, each with its record, briefly. Rows ruled not a finding are listed last, in
  one line each.
- **Every action is proposed, not done.** Each is its own task with its own go.
- **The change log records each adopted change as the ruling puts it**, in your own words, with the
  finding's id as its source. Never the reviewer's text.
- **Keep the report** (`adjudication.md`) with the work.

## Stop and ask

- A finding challenges a settled decision or a project rule.
- A finding would change something already shipped, released or sent.
- The record a finding points to cannot be found or opened.
- The reviewer was given material the person had not chosen to share.
- Two reviewers disagree, and the record does not settle it.
- Anyone asks for a reviewer's changes to be applied without rulings.

## The rulings file

Save as `rulings.csv`, one row per finding, in the order of findings.csv.

```csv
id,ruling,reason,record,action
A01,rejected,"The cache is cleared on every write; the reviewer read the read path only.","src/cache.py:88 at 4f2c1e0",
A02,adopted,"The export stops one row early.","tests/test_export.py run at 4f2c1e0: 99 of 100 rows","The loop runs to the last row (change log #3)"
A03,not checkable,"The reviewer had the code only; the timing needs the production logs, which are the person's call.",,
A04,not a finding,"Endorses the retry design and claims no defect.",,
```
