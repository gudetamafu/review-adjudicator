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


def test_rulings_are_case_insensitive(tmp_path, findings, capsys):
    rows = [list(r) for r in GOOD]
    rows[0][1] = "Rejected"
    assert check(tmp_path, findings, rows) == 0
