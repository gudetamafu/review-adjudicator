# review-adjudicator

**Rule on an AI's review one finding at a time, against the record, and prove none was skipped.**

From [darklorebbs.com](https://www.darklorebbs.com). Its story is in the [loft](https://www.darklorebbs.com/loft/review-adjudicator).

![The script at a terminal: a review split into four numbered findings, then the rulings checked, ending RESULT: PASS](images/review-adjudicator.jpg)

Ask GPT, Gemini or DeepSeek to review your code, spec or document, and you get back a list of findings.
Some are real bugs. Some describe a file the reviewer never had, a line that isn't there, or a premise that
is simply wrong, and they are written just as confidently. Apply the review wholesale and you import its
mistakes. Skim it and you lose the real bugs.

This is a method and a small script for the step in between. Number every finding. Rule each one against
the work itself: adopted, adopted in substance, rejected, already done, not checkable, or not a finding,
with a reason and the source it was checked against. Then prove, by script, that every finding has exactly
one complete ruling before anything changes.

It ships as a [Claude](https://claude.com) skill (`SKILL.md`), so Claude can run the whole method. The
script also works on its own, with no AI and no dependencies.

## How it works

**1. Split** the review into numbered findings:

```
$ python scripts/adjudicate.py split review.md -o findings.csv --reviewer "Reviewer A" --prefix A
split: 4 finding(s) from review.md -> findings.csv
  A01  [Blocking] 1 Restored tabs count as visits.
  A02  [Blocking] 1.1 Pick up fails in reading view.
  A03  [Blocking] 1.2 The folder change is not atomic.
  A04  [Suggestions] Rename applyScroll.
REVIEW GROUP: A01 (1) has sub-points A02, A03. If A01 is only their title, rule it 'not a finding'.
```

**2. Rule** each finding in `rulings.csv`, against the record, not against the reviewer's word:

```csv
id,ruling,reason,record,action
A01,rejected,"A cold start with three restored tabs recorded no visit.","real app, test vault",
A02,adopted in substance,"Pick up is lost in reading view, but because the scroll runs before the view is drawn.","src/view.ts at 9a1acb4","Pick up waits for the view (change log #1)"
A03,adopted,"A clash leaves the old folder half moved.","src/settings.ts at 9a1acb4","the move is all or nothing (change log #2)"
A04,not a finding,"A naming preference; claims no defect.",,
```

**3. Check** that the rulings are complete:

```
$ python scripts/adjudicate.py check rulings.csv --findings findings.csv
rulings: 4 for 4 finding(s): adopted 1, adopted in substance 1, rejected 1, already done 0, not checkable 0, not a finding 1
  A02  adopted in substance: Pick up waits for the view (change log #1)
  A03  adopted: the move is all or nothing (change log #2)
REVIEW LOG A02: cites change log #1. Give --log to check that it is there.
REVIEW LOG A03: cites change log #2. Give --log to check that it is there.
REVIEW NOT A FINDING A04: Rename applyScroll. -> A naming preference; claims no defect.
RESULT: PASS
```

The check fails on a finding with no ruling, a finding ruled twice, a ruling for a finding that doesn't
exist, an unknown ruling, a ruling with no reason, a rejection or adoption with no source, an adoption that
doesn't say what changes, and an action citing a change-log entry that isn't there. It refuses a findings
file that holds one id twice, which happens when two reviews are split with the same `--prefix` and joined:
give each review its own. With `--report` it writes the whole adjudication as a Markdown table, to keep
with the work.

The full method, including the brief to send a reviewer and the failures to watch for, is in
[`SKILL.md`](SKILL.md).

## A worked example: Where Was I

[Where Was I](https://github.com/gudetamafu/where-was-i) is an Obsidian plugin. Before its release,
version 1.0.2 went to GPT and to DeepSeek as one bundle of 28 files, each stamped with its SHA-256, pinned to
commit `9a1acb4`. Every finding was ruled against that commit:

| Reviewer | Findings | Adopted | In substance | Rejected | Already done |
|---|---|---|---|---|---|
| GPT | 20 | 7 | 12 | 0 | 1 |
| DeepSeek | 31 | 7 | 11 | 7 | 6 |

Some of the rulings:

- **Rejected after a real-app test.** DeepSeek's first blocker said a restart would count every restored
  tab as a visit. The code couldn't settle it, so it was ruled not checkable until the real app could. A
  cold start with three project tabs open recorded nothing, and the ruling became a rejection.
- **Adopted in substance.** DeepSeek said Pick up failed in reading view. It did, but not for the reason
  given: the scroll ran before the view was drawn. The fix went where the test pointed, not where the
  review did.
- **Adopted in substance.** DeepSeek found that a folder name with a character Windows forbids made every
  write fail. It also left the setting stuck on a folder that couldn't be made. The setting now refuses
  `* " < > : | ?`.
- **Rejected.** Turning the plugin off does not stop Obsidian, so a save already started still finishes.
  Making the plugin wait for it was not needed.

Version 1.0.3 shipped from those rulings, with 89 tests; 21 of its 25 new safety tests fail on 1.0.2. The
build story is on [darklorebbs.com](https://darklorebbs.com/loft/where-was-i).

## What the splitter reads

Reviewers don't agree on a format, so the splitter reads the shapes they use:

| Shape | Example |
|---|---|
| numbered items | `1.` `1)` `(1)` `1.1` `2.3.1` |
| lettered items | `B1.` `F-7:` `**N2.**` `- **B1.** text` `Finding 3:` `Issue #4 -` |
| numbered headings | `### 1. Title` `#### 2.1 Title` `### Finding 3: Title` |
| severity headings | `### High - Title` `### [Medium] Title` |
| table rows | `\| 6 \| finding \| patch \|`, and tables pasted as tab-separated text |
| bullets | each one a finding when the review has no labels |

A heading takes the paragraphs, bullets and code under it. Bullets that repeat across findings
(`**Where:**`, `**Fix:**`) stay as fields of their finding. A bullet with a topic of its own is split
out as a separate point. Code blocks are never findings, and text copied from a chat window with escaped
markdown (`2\. Title`) reads as the reviewer wrote it.

When it is unsure, it splits more, not less. An extra row costs one ruling ("not a finding", with a reason).
Two findings glued into one would lose a ruling without a trace, which is the failure this tool exists to
prevent. Everything it can't place is listed for a person: text outside every finding, a line inside a
finding that looks like a label of its own, gaps or repeats in the reviewer's numbering, and anything the
reviewer says it could not open or check.

## How it was tested

The first version of this script read numbered and bulleted lists only. Given `1.`, then `1.1` and `1.2`,
it glued all three into one finding, and its own check still passed. Two findings would have gone unruled
with no warning. On real reviews it did worse: it found no findings at all in 3 of 21, and counted every
bullet of a finding as a finding of its own in others. This version was rebuilt against those reviews:

- **21 real replies** from GPT, DeepSeek and Gemini, from a private project (not included here). An
  independent scan of every numbered label found each one as a finding or a section, except one numbered
  step quoted inside a patch, which rightly stays with its finding. On the five replies whose rulings were
  on record, every finding that was ruled has its own row.
- **20 sample reviews** in [`tests/reviews/`](tests/reviews), one per shape, and **49 tests**, run on Python
  3.10 and 3.13.
- **8 planted defects**, such as gluing dotted labels again, ignoring code fences, or letting a finding go
  unruled. The tests catch every one.

## Use it

**As a Claude Code skill:** copy this folder to `~/.claude/skills/review-adjudicator/`. When a review comes
in, ask Claude to adjudicate it.

**On its own:** Python 3.10 or later. No dependencies, except `openpyxl` if the change log is a workbook.

```
python scripts/adjudicate.py split REVIEW.md -o findings.csv [--reviewer NAME] [--prefix R]
python scripts/adjudicate.py check rulings.csv --findings findings.csv [--log changelog.csv] [--report adjudication.md]
```

**Run the tests:** `pip install pytest`, then `python -m pytest`.

## Limits

- It can't tell a real finding from an endorsement or a verdict. It gives each a row, and you rule the ones
  that claim no defect "not a finding".
- A finding written as plain prose, with no number, heading or bullet, is listed as text outside the
  findings rather than split. Asking the reviewer for numbered findings (the brief in `SKILL.md` does) avoids
  it.
- It proves the rulings are complete, not that they are right. That part is the method: open the source,
  run what can be run, and let the record win.

## License

[MIT](LICENSE)

## Also from the tavern

- [Dark Lore](https://community.obsidian.md/themes/dark-lore), the same tavern as a theme for Obsidian.
- [Dark Lore Tavern](https://github.com/gudetamafu/dark-lore-claude-code), the tavern painted behind your conversation in Claude Code, in the Claude desktop app.
- [Where Was I](https://github.com/gudetamafu/where-was-i), a plugin for Obsidian: open your vault and see where you left off and what's next.

How each was made is in the loft at [darklorebbs.com](https://www.darklorebbs.com/loft).

## Coffee

Review Adjudicator is free. Coffee money, if you've a coin and the mood: [ko-fi.com/darklorebbs](https://ko-fi.com/darklorebbs).

