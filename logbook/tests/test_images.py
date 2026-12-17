"""Images in the text: one that is not in the book never stops a build, and a new entry with one fails."""

from __future__ import annotations

import pytest

from lablogbook import check, htmlview as html, pdf, render
from lablogbook.book import open_book

from test_check import book_dir, codes, git, note, run, write_entry  # noqa: F401  (fixture)
from test_render import data_of, needs_pandoc, needs_typst

EID = "2026-10-06-0800-aa-pics"
GONE = "![Midpoint *scan*](../results/scan/plot-scan-v1.png)"
BODY = f"Before.\n\n{GONE}\n\nText with ![a small picture](figures/nowhere.png) inside the line.\n\nAfter.\n"


def test_images_are_found_outside_code():
    text = "![a](x.png)\n\n```\n![b](y.png)\n```\n\nin ![c](z.png) line, `![d](w.png)`, \\![e](v.png)\n"
    assert render.images(text) == [(0, "x.png", True), (6, "z.png", False)]


@needs_pandoc
@needs_typst
def test_the_pdf_builds_with_a_note_for_a_missing_figure(book_dir, capsys):
    write_entry(book_dir, EID, note(EID), BODY)
    out = book_dir / "build" / "out.pdf"
    pdf.build(open_book(book_dir), out)
    src = out.with_suffix(".typ").read_text()
    assert out.exists() and "Missing figure." in src and "../results/scan/plot-scan-v1.png" in src
    assert "image not shown: " in src and "After." in src
    assert f"{EID}: ../results/scan/plot-scan-v1.png" in capsys.readouterr().out


@needs_pandoc
@pytest.mark.parametrize("single", [True, False])
def test_the_view_builds_with_a_note_for_a_missing_figure(book_dir, single):
    write_entry(book_dir, EID, note(EID), BODY)
    out = book_dir / "build" / ("view.html" if single else "site")
    page = html.build(open_book(book_dir), out, single=single)
    e = next(x for x in data_of(page.read_text())["entries"] if x["id"] == EID)
    assert "Missing figure." in e["html"] and "After." in e["html"] and "<img" not in e["html"]


@needs_pandoc
@needs_typst
def test_a_figure_named_in_the_header_may_be_missing_too(book_dir):
    write_entry(book_dir, EID, note(EID, "figures:\n  - {file: figures/gone-v1.pdf, caption: A scan, alt: A long enough alt text}\n"))
    pdf.build(open_book(book_dir), book_dir / "build" / "out.pdf")
    assert "Missing figure." in (book_dir / "build" / "out.typ").read_text()


def test_a_file_outside_the_book_is_never_read(book_dir):
    (book_dir.parent / "outside.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\0" * 30)
    write_entry(book_dir, EID, note(EID), "![x](../../../outside.png)\n")
    p = render.prepare(open_book(book_dir))
    render.document(p, [])
    assert len(p.missing) == 1 and not any("outside.png" in k for k in p.figs)


def test_a_new_entry_with_a_missing_image_fails(book_dir):
    body = BODY + "\n![web](https://example.org/a.png)\n\n![gone](../../elsewhere/gone-v1.png)\n"
    r = run(book_dir, write_entry(book_dir, EID, note(EID), body))
    msgs = {f.line: f.message for f in r.findings if f.code == "image"}
    assert r.exit_code == 1 and len(msgs) == 4
    first = len(note(EID).strip().splitlines()) + 4          # the body's first line in the file
    assert "not found" in msgs[first + 2] and "figures/plot-scan-v1.png" in msgs[first + 2]
    assert "line of its own" in msgs[first + 4] and "web" in msgs[first + 8] and "outside entries/" in msgs[first + 10]


def test_an_image_that_is_there_passes(book_dir):
    pic = next(p for p in (book_dir / "entries" / "2026" / "figures").iterdir() if p.suffix == ".svg")
    assert "image" not in codes(run(book_dir, write_entry(book_dir, EID, note(EID), f"![A plot](figures/{pic.name})\n")))


def test_an_entry_already_in_the_book_only_warns(book_dir):
    write_entry(book_dir, EID, note(EID), BODY)
    r = check.run(open_book(book_dir), check.Options(today="2026-10-06"))
    assert "image" in codes(r, "warn") and "image" not in codes(r, "fail")


def test_a_wiki_page_with_a_missing_image_fails(book_dir):
    page = book_dir / "wiki" / "projects" / "pics.md"
    page.write_text("# Pics\n\n![gone](figures/gone.png)\n")
    assert "image" in codes(run(book_dir, "wiki/projects/pics.md"), "fail")
