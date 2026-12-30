import csv

import pytest
from openpyxl import load_workbook

from kws_research.analyze import enrich
from kws_research.buckets import assign_buckets
from kws_research.cli import main
from kws_research.pages import find_conflicts, load_pages


def row(keyword, score, intent="mixed", ktype="body", cluster="c"):
    return {"keyword": keyword, "score": score, "intent_auto": intent, "type": ktype, "cluster": cluster}


def buckets(*rows):
    cluster = {"cluster": "c"}
    assign_buckets(list(rows), [cluster])
    return {r["keyword"]: r["bucket"] for r in rows}, cluster


def pages_file(tmp_path, text):
    path = tmp_path / "pages.csv"
    path.write_text(text, encoding="utf-8")
    return path


def test_each_rule():
    got, cluster = buckets(
        row("how to use seo tools", 95, "informational", "question"),
        row("seo tools login", 90, "navigational"),
        row("seo tools", 80, "commercial", "head"),
        row("top seo tools", 56, "commercial"),
        row("seo tools software", 60),
        row("seo tools pricing", 70, "transactional"),
        row("best seo tools for agencies", 70, "commercial", "long-tail"),
        row("compare seo tools", 55, "commercial"),
        row("seo tools list", 31, "commercial"),
        row("seo tools guide", 75, "informational"),
    )
    assert got == {
        "how to use seo tools": "Blog", "seo tools guide": "Blog",
        "seo tools login": "Related", "seo tools list": "Related",
        "seo tools": "Primary",
        "top seo tools": "Secondary", "seo tools software": "Secondary",
        "seo tools pricing": "Tertiary", "best seo tools for agencies": "Tertiary", "compare seo tools": "Tertiary",
    }
    assert cluster["primary"] == "seo tools"
    assert cluster["secondary"] == "top seo tools, seo tools software"


def test_at_most_eight_secondary():
    got, _ = buckets(*[row(f"seo tools {i}", 80 - i) for i in range(12)])
    assert [list(got.values()).count(b) for b in ("Primary", "Secondary", "Tertiary")] == [1, 8, 3]


def test_cluster_of_questions_has_no_primary():
    got, cluster = buckets(row("what is seo", 80, "informational", "question"))
    assert got == {"what is seo": "Blog"} and cluster["primary"] == ""


def test_assumed_informational_phrase_is_not_blog():
    rows = enrich({"sim verification by cnic number": {"volume": 500}, "cnic number meaning": {"volume": 500}})
    for r in rows:
        r["cluster"] = r["keyword"]
    assign_buckets(rows, [{"cluster": r["keyword"]} for r in rows])
    got = {r["keyword"]: (r["intent_auto"], r["bucket"]) for r in rows}
    assert got == {"sim verification by cnic number": ("informational", "Primary"),
                   "cnic number meaning": ("informational", "Blog")}


def test_load_pages_with_title_rows_notes_and_several_keywords(tmp_path):
    path = pages_file(tmp_path, "Site pages,,,,\n,,,,\n"
                      "Page,URL path,Target keyword,Secondary keywords,Related keywords\n"
                      'Tools,tools/,SEO  Tools,"free seo tools; seo software",nadra\n'
                      "Tools again,/tools,seo audit,,\n"
                      "Post,blog/post/,links up to: tools,,\n"
                      "No address,,orphan keyword,,\n")
    claims, skipped = load_pages(path)
    assert [(c["page"], c["keyword"]) for c in claims] == [
        ("tools/", "seo tools"), ("tools/", "free seo tools"), ("tools/", "seo software"), ("tools/", "seo audit")]
    assert skipped == 1


def test_load_pages_needs_both_columns(tmp_path):
    with pytest.raises(ValueError, match="page column"):
        load_pages(pages_file(tmp_path, "Keyword,Volume\nseo tools,10\n"))


def test_conflicts_exact_near_and_same_page(tmp_path):
    claims, _ = load_pages(pages_file(
        tmp_path, "URL,Keyword\n"
        "https://www.a.com/x/,cnic check\nhttp://a.com/x,cnic check\n"      # one page written two ways
        "/a,sim check\n/b,Sim Check?\n"                                    # exact
        "/a,check fees\n/b,fee check\n"                                    # near
        "/a,seo audit\n/a,audit seo\n"                                     # variants on one page
        "/a,what is seo\n/b,best seo\n"))                                  # different searches
    assert [(c["keyword"], c["match"], c["pages"]) for c in find_conflicts(claims)] == [
        ("sim check", "exact", "/a | /b"), ("check fees", "near", "/a | /b")]


def read(path):
    return list(csv.DictReader(path.open(encoding="utf-8-sig")))


def test_outputs_carry_buckets_and_conflicts(tmp_path):
    exp = tmp_path / "kw.csv"
    exp.write_text("Keyword,Volume,KD\nseo tools,5000,20\nfree seo tools,900,20\nhow to use seo tools,300,10\n")
    pages = pages_file(tmp_path, "URL,Target keyword\n/a,seo tools\n/b,seo tools\n/c,free seo tools\n")
    out = tmp_path / "o"
    assert main(["--no-expand", "-i", str(exp), "--pages", str(pages), "-o", str(out)]) == 0

    rows = {r["keyword"]: r for r in read(out / "keywords.csv")}
    assert (rows["seo tools"]["bucket"], rows["seo tools"]["existing_page"], rows["seo tools"]["page_conflict"]) == (
        "Primary", "/a | /b", "True")
    assert rows["free seo tools"]["existing_page"] == "/c" and rows["free seo tools"]["page_conflict"] == "False"
    assert rows["how to use seo tools"]["bucket"] == "Blog"
    cluster = read(out / "clusters.csv")[0]
    assert cluster["primary"] == "seo tools" and cluster["existing_pages"] == "/a | /b | /c"
    assert [c["keyword"] for c in read(out / "page_conflicts.csv")] == ["seo tools"]

    wb = load_workbook(out / "kws_report.xlsx")
    assert "bucket" in [c.value for c in wb["Keywords"][1]] and "primary" in [c.value for c in wb["Clusters"][1]]
    assert [c.value for c in wb["Page Conflicts"][2]][:4] == ["seo tools", "exact", 2, "/a | /b"]
    summary = {r[0].value: r[1].value for r in wb["Summary"].iter_rows()}
    assert summary["Bucket: Primary"] == 1 and summary["Keywords claimed by more than one page"] == 1


def test_no_pages_file_means_no_conflict_output(tmp_path):
    out = tmp_path / "o"
    assert main(["--no-expand", "-s", "seo tools", "-o", str(out)]) == 0
    assert not (out / "page_conflicts.csv").exists()
    assert "Page Conflicts" not in load_workbook(out / "kws_report.xlsx").sheetnames
