"""The isotope and run fields: parsing, the checker, the form, the export filter, the view and the PDF."""

from __future__ import annotations

import json
import re
import shutil

import pytest
import yaml

from lablogbook import check, fields, github, htmlview as html, pdf
from lablogbook.book import open_book
from lablogbook.selection import Filter

from test_check import EXAMPLE, book_dir, codes, git, note, run, write_entry  # noqa: F401  (fixture)
from test_render import data_of, needs_pandoc, needs_typst


def require(d, project="Example experiment", what=("isotope", "run")):
    p = d / "projects.yaml"
    projects = yaml.safe_load(p.read_text())
    for x in projects:
        if x["name"] == project:
            x["requires"] = list(what)
    p.write_text(yaml.safe_dump(projects, sort_keys=False))


# ------------------------------------------------------------------------------ parsing ------
@pytest.mark.parametrize("given,want", [("229Th", "229Th"), ("Th-229", "229Th"), ("th229", "229Th"), ("229 th", "229Th"),
                                        ("229mTh", "229mTh"), ("Th229m", "229mTh"), ("229TH", "229Th"), ("U-238", "238U"),
                                        ("Xx-12", None), ("0Th", None), ("thorium", None)])
def test_isotopes_are_normalised(given, want):
    assert fields.normalize_isotope(given) == want
    assert fields.isotope_ok(given) == (given == want)


def test_runs():
    assert fields.parse_runs("42, 45, 40 - 47") == [42, 45, "40-47"]
    assert fields.parse_runs("run 0042 r43") == [42, 43]
    assert fields.run_ranges([42, "40-47"]) == [(42, 42), (40, 47)]
    assert fields.run_ranges("47-40") is None and fields.run_ranges(True) is None and fields.run_ranges("x") is None
    assert fields.runs_text([42, "40-47"]) == "42, 40–47"
    assert sorted(["229Th", "133Cs", "229mTh", "84Kr"], key=fields.isotope_key) == ["84Kr", "133Cs", "229Th", "229mTh"]


# ------------------------------------------------------------------------------ checker ------
def test_a_project_can_require_isotope_and_run(book_dir):
    require(book_dir)
    p = write_entry(book_dir, "2026-10-06-0800-aa-ana", note("2026-10-06-0800-aa-ana"))
    r = run(book_dir, p)
    msgs = " ".join(f.message for f in r.findings if f.code == "project")
    assert "needs 'isotope'" in msgs and "needs 'run'" in msgs and r.exit_code == 1
    p = write_entry(book_dir, "2026-10-06-0900-aa-ana2", note("2026-10-06-0900-aa-ana2", "isotope: 229Th\nrun: [42, 40-47]\n"))
    assert not codes(run(book_dir, p), "fail")


def test_isotope_and_run_forms_are_checked(book_dir):
    p = write_entry(book_dir, "2026-10-06-0800-aa-bad", note("2026-10-06-0800-aa-bad", "isotope: Th-229\nrun: 47-40\n"))
    r = run(book_dir, p)
    assert {"isotope", "run"} <= codes(r, "fail")
    assert "'229Th'" in " ".join(f.message for f in r.findings if f.code == "isotope")
    # elsewhere both stay optional
    p = write_entry(book_dir, "2026-10-06-0900-aa-plain", note("2026-10-06-0900-aa-plain"))
    assert not codes(run(book_dir, p), "fail")


# ------------------------------------------------------------------------------ the form -----
def test_form_asks_for_them_only_when_a_project_does(book_dir):
    ids = lambda b: [x.get("id") for x in github.issue_form(open_book(b))["body"]]
    assert "isotope" not in ids(book_dir)
    require(book_dir)
    form = github.issue_form(open_book(book_dir))
    got = {x["id"]: x for x in form["body"] if x.get("id") in ("isotope", "run")}
    assert set(got) == {"isotope", "run"} and "Example experiment" in got["isotope"]["attributes"]["description"]
    assert got["run"]["attributes"]["label"] == "Run numbers"
    labels = {x["attributes"]["label"] for x in form["body"] if "label" in x.get("attributes", {})}
    assert github.PROJECT_LABELS <= labels


def test_form_answers_become_the_header(book_dir, tmp_path):
    require(book_dir)
    body = ("### Project\n\nExample experiment\n\n### Isotope\n\nTh-229\n\n### Run numbers\n\nrun 42, 45-47\n\n"
            "### Entry\n\nFit of the decay curve.\n")
    answers = github.parse_issue_body(body)
    header, _ = github.draft_from_issue(open_book(book_dir), {**answers, "title": "Fit"}, [], tmp_path, None)
    assert header["isotope"] == "229Th" and header["run"] == [42, "45-47"]


# ------------------------------------------------------------------------------ export -------
def test_export_filter(book_dir):
    write_entry(book_dir, "2026-10-06-0800-aa-a1", note("2026-10-06-0800-aa-a1", "isotope: 229Th\nrun: 40-47\n"))
    write_entry(book_dir, "2026-10-06-0900-aa-a2", note("2026-10-06-0900-aa-a2", "isotope: 230Th\nrun: 50\n"))
    book = open_book(book_dir)
    ids = lambda f: [e.id for e in f.apply(book)]
    assert ids(Filter(isotopes=["th-229"])) == ["2026-10-06-0800-aa-a1"]
    assert ids(Filter(runs=["43"])) == ["2026-10-06-0800-aa-a1"]
    assert ids(Filter(runs=["47-50"])) == ["2026-10-06-0800-aa-a1", "2026-10-06-0900-aa-a2"]


# ------------------------------------------------------------------------------ view, PDF ----
@needs_pandoc
def test_view_data(book_dir):
    write_entry(book_dir, "2026-10-06-0800-aa-a1", note("2026-10-06-0800-aa-a1", "isotope: 229Th\nrun: [42, 40-47]\n"))
    out = book_dir / "build" / "view.html"
    html.build(open_book(book_dir), out, single=True)
    e = next(x for x in data_of(out.read_text())["entries"] if x["id"] == "2026-10-06-0800-aa-a1")
    assert e["isotope"] == ["229Th"] and e["run"] == [[42, 42], [40, 47]]


@needs_pandoc
@needs_typst
def test_pdf_shows_isotope_and_runs(book_dir):
    write_entry(book_dir, "2026-10-06-0800-aa-a1", note("2026-10-06-0800-aa-a1", "isotope: 229Th\nrun: [42, 40-47]\n"))
    out = book_dir / "build" / "out.pdf"
    pdf.build(open_book(book_dir), out)
    src = out.with_suffix(".typ").read_text()
    assert "*Isotope:* #super[229]Th" in src and '*Runs:* #"42, 40–47"' in src
