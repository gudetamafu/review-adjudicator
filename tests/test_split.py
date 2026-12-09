"""The splitter must give every finding its own row, whatever shape the reviewer used.

Each sample review in tests/reviews/ is written in one shape reviewers use. The expected labels are listed in
order; "" is a finding with no label of its own (a bullet, a severity heading, a point split out of one).
"""
from pathlib import Path

import pytest

from adjudicate import main, split

REVIEWS = Path(__file__).parent / "reviews"


def run(name):
    return split((REVIEWS / name).read_text(encoding="utf-8"))


def kinds(review):
    return [line.split(":")[0] for line in review]


@pytest.mark.parametrize("name, labels", [
    ("numbered_list.md", ["1", "2", "4", "", ""]),
    ("dotted_under_numbered.md", ["1", "1.1", "1.2", ""]),      # the case the first version merged into one
    ("dotted_sections.md", ["1.1", "1.2", "2.1"]),
    ("heading_findings.md", ["1", "1", "2", "2"]),
    ("finding_keyword.md", ["1", "2", "3"]),
    ("bold_ids.md", ["B1", "B2", "N1"]),
    ("severity_headings.md", ["", "", "", "", ""]),
    ("table_findings.md", ["6", "7"]),
    ("tab_table.md", ["5", "6"]),
    ("escaped.md", ["1", "2"]),
    ("bullets_only.md", ["", "", ""]),
    ("unclosed_fence.md", ["1", "2"]),
    ("false_labels.md", ["1", "2"]),
    ("inside_flag.md", ["1", "2"]),
    ("restart_numbering.md", ["1", "2", "1", "2", "4"]),
    ("section_with_prose.md", ["3", "1", "2"]),
    ("reference_labels.md", ["D-1", "D-19"]),
    ("patch_paragraph.md", ["1", "2"]),
    ("nested_steps.md", ["1", "2"]),
])
def test_every_finding_has_its_own_row(name, labels):
    findings, _, _ = run(name)
    assert [f.label for f in findings] == labels
    assert [f.id for f in findings] == [f"R{n:02d}" for n in range(1, len(labels) + 1)]


def test_dotted_sub_points_are_not_glued_to_their_parent():
    findings, _, review = run("dotted_under_numbered.md")
    assert findings[0].text == "Restored tabs count as visits."
    assert findings[0].lines == []
    assert any(r.startswith("GROUP: R01 (1) has sub-points R02, R03") for r in review)


def test_a_heading_takes_its_text_code_and_steps_stay_visible():
    findings, outside, review = run("heading_findings.md")
    first = " ".join(findings[0].lines)
    assert "High confidence." in first and "[code block, 3 lines]" in first
    assert findings[1].text == "Run the export." and findings[2].text == "Count the rows."
    assert any(r.startswith("SECTION: R01") and "R02, R03" in r for r in review)
    assert not any("this comment is not a finding" in f.text for f in findings)
    assert "I did not have the test data, so I could not run the export." in outside
    assert "NOT SEEN" in kinds(review)


def test_severity_headings_keep_their_fields_and_split_their_points():
    findings, _, review = run("severity_headings.md")
    assert findings[0].text == "High - The cache never expires"
    assert any("The risk:" in line for line in findings[0].lines)
    assert any("Action:" in line for line in findings[0].lines)
    assert findings[3].text.startswith("**Retry count is undocumented:**")
    assert findings[4].text.startswith("**Log level in tests:**")
    assert any(r.startswith("POINTS: bullets under R03") and "R04, R05" in r for r in review)


def test_tables_give_one_row_per_labelled_line_and_one_note_per_other_table():
    findings, outside, _ = run("table_findings.md")
    assert findings[0].text == "**The date column is unsorted.** | Sort by date."
    assert outside == ["[table, 3 rows] | Parser | Checked, sound. |"]


def test_a_pasted_table_header_is_not_a_heading():
    findings, _, _ = run("tab_table.md")
    assert {f.section for f in findings} == {"Non-blocking"}


def test_chat_window_escapes_and_quote_marks_are_undone():
    findings, _, _ = run("escaped.md")
    assert findings[0].section == "2. Decisions"
    assert findings[1].text.startswith("**Skip the field or the whole entity?**")


def test_words_that_look_like_labels_are_not_findings():
    findings, _, review = run("false_labels.md")
    assert len(findings) == 2
    assert any(line.startswith("UTF-8 handling") for line in findings[0].lines)
    assert not any(r.startswith("INSIDE") for r in review)


def test_labels_inside_a_finding_are_flagged():
    _, _, review = run("inside_flag.md")
    inside = [r for r in review if r.startswith("INSIDE")]
    assert len(inside) == 2 and all("R01" in r for r in inside)


def test_numbering_gaps_are_reported_per_section_when_the_reviewer_restarts():
    _, _, review = run("restart_numbering.md")
    assert review == ["NUMBERING: the reviewer's labels skip 3 in section 'Non-blocking'"]
    _, _, review = run("numbered_list.md")
    assert "NUMBERING: the reviewer's labels skip 3" in review


def test_sparse_references_to_the_reviewed_document_are_not_a_numbering_gap():
    _, _, review = run("reference_labels.md")
    assert not [r for r in review if r.startswith("NUMBERING")]


def test_an_unclosed_code_fence_is_reported_and_nothing_after_it_is_lost():
    findings, _, review = run("unclosed_fence.md")
    assert findings[1].text == "The writer truncates long names."
    assert any(r.startswith("FENCE: a code fence opened at line 3") for r in review)


def test_a_bold_patch_paragraph_stays_with_its_finding():
    findings, outside, _ = run("patch_paragraph.md")
    assert any(line.startswith("**Patch to") for line in findings[0].lines)
    assert outside == []
    assert findings[0].text == "The close can pass while an endpoint creates a table. The audit checks writes only."


def test_nested_numbered_steps_belong_to_their_finding():
    findings, _, _ = run("nested_steps.md")
    assert findings[0].lines == ["1. Run `npm ci`.", "2. See the path error."]


def test_prefix_names_the_ids():
    findings, _, _ = split((REVIEWS / "bold_ids.md").read_text(), prefix="G")
    assert [f.id for f in findings] == ["G01", "G02", "G03"]


def test_text_outside_the_findings_and_not_seen_are_listed():
    _, outside, review = run("numbered_list.md")
    assert outside == ["Here is my review of the plugin.", "Overall a solid plugin."]
    assert "NOT SEEN: in R05 the reviewer says it could not open or check something" in review


def test_cli_writes_findings_csv(tmp_path, capsys):
    out = tmp_path / "findings.csv"
    assert main(["split", str(REVIEWS / "dotted_under_numbered.md"), "-o", str(out), "--reviewer", "Model A"]) == 0
    rows = out.read_text(encoding="utf-8").splitlines()
    assert rows[0] == "id,reviewer,section,label,finding"
    assert rows[2] == "R02,Model A,Blocking,1.1,Pick up fails in reading view."
    assert "split: 4 finding(s)" in capsys.readouterr().out


def test_cli_refuses_a_review_with_no_findings(tmp_path, capsys):
    assert main(["split", str(REVIEWS / "no_findings.md"), "-o", str(tmp_path / "f.csv")]) == 1
    assert "ERROR: no findings in the review" in capsys.readouterr().out
