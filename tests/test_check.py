"""The check must fail on every incomplete set of rulings, and pass a complete one."""
import csv
from pathlib import Path

import pytest

from adjudicate import main

REVIEWS = Path(__file__).parent / "reviews"
HEADER = ["id", "ruling", "reason", "record", "action"]
GOOD = [
    ["R01", "rejected", "A cold start with three restored tabs recorded nothing.", "real app, test vault", ""],
    ["R02", "adopted", "The scroll is lost right after opening.", "src/view.ts at abc123", "Pick up waits for render (#1)"],
    ["R03", "adopted in substance", "Right, but the fix is all or nothing at close.", "src/settings.ts", "folder move rolls back (#2)"],
    ["R04", "not a finding", "A style preference, not a defect.", "", ""],
    ["R05", "not checkable", "The reviewer did not have styles.css; the person decides whether to send it.", "", ""],
]


@pytest.fixture
def findings(tmp_path):
    path = tmp_path / "findings.csv"
    assert main(["split", str(REVIEWS / "numbered_list.md"), "-o", str(path)]) == 0
    return path


def write(path, rows, header=HEADER):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
    return path


def check(tmp_path, findings, rows, *extra, header=HEADER):
    rulings = write(tmp_path / "rulings.csv", rows, header)
    return main(["check", str(rulings), "--findings", str(findings), *extra])


def test_complete_rulings_pass(tmp_path, findings, capsys):
    log = tmp_path / "log.csv"
    log.write_text("#,change\n1,Pick up waits for the view to render\n2,A folder move is undone if it clashes\n")
    report = tmp_path / "adjudication.md"
    assert check(tmp_path, findings, GOOD, "--log", str(log), "--report", str(report)) == 0
    out = capsys.readouterr().out
    assert "RESULT: PASS" in out
    assert "adopted 1, adopted in substance 1, rejected 1, already done 0, not checkable 1, not a finding 1" in out
    assert "REVIEW NOT CHECKABLE R05" in out and "REVIEW NOT A FINDING R04" in out
    assert report.read_text().count("\n| R0") == 5


@pytest.mark.parametrize("change, problem", [
    (lambda rows: rows[:-1], "R05 has no ruling"),
    (lambda rows: rows + [rows[0]], "R01 is ruled twice"),
    (lambda rows: rows + [["R09", "rejected", "x", "y", ""]], "R09 is ruled, but there is no such finding"),
    (lambda rows: [["R01", "agreed", "x", "y", ""]] + rows[1:], "'agreed' is not a ruling"),
    (lambda rows: [["R01", "rejected", "", "y", ""]] + rows[1:], "R01 is ruled 'rejected' with no reason"),
    (lambda rows: [["R01", "rejected", "x", "", ""]] + rows[1:], "R01 is ruled 'rejected' with no record"),
    (lambda rows: [rows[0], ["R02", "adopted", "x", "y", ""]] + rows[2:], "R02 is ruled 'adopted', and nothing says"),
])
def test_incomplete_rulings_fail(tmp_path, findings, capsys, change, problem):
    assert check(tmp_path, findings, change([list(r) for r in GOOD])) == 1
    out = capsys.readouterr().out
    assert problem in out and "RESULT: FAIL" in out


def test_an_action_citing_a_missing_log_entry_fails(tmp_path, findings, capsys):
    log = tmp_path / "log.csv"
    log.write_text("#,change\n1,Pick up waits for the view to render\n")
    assert check(tmp_path, findings, GOOD, "--log", str(log)) == 1
    assert "R03: the action cites change log #2, which the log does not hold" in capsys.readouterr().out


def test_without_a_log_the_cited_entries_are_listed_to_check_later(tmp_path, findings, capsys):
    assert check(tmp_path, findings, GOOD) == 0
    assert "LOG R02: cites change log #1" in capsys.readouterr().out


def test_a_log_entry_in_the_reviewers_words_is_flagged(tmp_path, findings, capsys):
    log = tmp_path / "log.csv"
    log.write_text("#,change\n1,On a cold start every restored tab records a visit\n2,ok\n")
    rows = [list(r) for r in GOOD]
    rows[0] = ["R01", "adopted", "Right.", "main.ts", "visits ignored on start (#1)"]
    assert check(tmp_path, findings, rows, "--log", str(log)) == 0
    assert "LOG R01: change log #1 repeats the reviewer's words" in capsys.readouterr().out


def test_a_rulings_file_without_the_right_columns_is_refused(tmp_path, findings, capsys):
    assert check(tmp_path, findings, [["R01", "rejected"]], header=["id", "verdict"]) == 1
    assert "rulings.csv has no column ruling, reason, record, action" in capsys.readouterr().out


def join(tmp_path, *parts):
    """Two or more findings files as one, the way several reviews are adjudicated together."""
    rows = []
    for i, p in enumerate(parts):
        with open(p, newline="", encoding="utf-8") as fh:
            rows += list(csv.reader(fh))[0 if i == 0 else 1:]
    return write(tmp_path / "findings.csv", rows[1:], rows[0])


def split_as(tmp_path, reviewer, *prefix):
    path = tmp_path / f"{reviewer}.csv"
    assert main(["split", str(REVIEWS / "numbered_list.md"), "-o", str(path), "--reviewer", reviewer, *prefix]) == 0
    return path


def test_a_findings_file_holding_an_id_twice_is_refused(tmp_path, capsys):
    """The case that passed before: three findings, two sharing R1, two rulings, RESULT: PASS."""
    found = write(tmp_path / "found.csv", [
        ["R1", "A", "", "1.", "The scroll is lost after opening."],
        ["R2", "A", "", "2.", "A folder move clashes."],
        ["R1", "B", "", "1.", "The settings tab has no reset."],
    ], ["id", "reviewer", "section", "label", "finding"])
    rows = [["R1", "rejected", "Not seen on a cold start.", "test vault", ""], ["R2", "not a finding", "x", "", ""]]
    assert check(tmp_path, found, rows) == 1
    out = capsys.readouterr().out
    assert "ERROR: found.csv holds R1 twice: line 2 (A: The scroll is lost" in out
    assert "and line 4 (B: The settings tab has no reset.)" in out
    assert "--prefix" in out and "RESULT: PASS" not in out


def test_two_reviews_split_with_one_prefix_and_joined_are_refused(tmp_path, capsys):
    joined = join(tmp_path, split_as(tmp_path, "A"), split_as(tmp_path, "B"))
    capsys.readouterr()
    assert check(tmp_path, joined, GOOD) == 1
    out = capsys.readouterr().out
    assert sum(line.startswith("ERROR: findings.csv holds R0") for line in out.splitlines()) == 5
    assert "RESULT: PASS" not in out


def test_two_reviews_split_with_their_own_prefixes_are_checked_together(tmp_path, capsys):
    joined = join(tmp_path, split_as(tmp_path, "A", "--prefix", "A"), split_as(tmp_path, "B", "--prefix", "B"))
    rows = [[f"{p}0{n}", "not a finding", "Fixture.", "", ""] for p in "AB" for n in range(1, 6)]
    assert check(tmp_path, joined, rows) == 0
    assert "rulings: 10 for 10 finding(s)" in capsys.readouterr().out
    assert check(tmp_path, joined, rows[:-1]) == 1
    assert "B05 has no ruling" in capsys.readouterr().out


def test_rulings_are_case_insensitive(tmp_path, findings, capsys):
    rows = [list(r) for r in GOOD]
    rows[0][1] = "Rejected"
    assert check(tmp_path, findings, rows) == 0
