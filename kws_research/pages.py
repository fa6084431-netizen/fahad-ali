"""Existing pages and their target keywords: load them, find keywords claimed twice, match them to the report."""

from __future__ import annotations

import re
from pathlib import Path

from .cluster import stem
from .sources import read_rows

PAGE_HEADERS = ["url", "page url", "url path", "path", "slug", "url slug", "landing page", "page"]
# "Related" and "Blog" keyword columns are left out on purpose: the page does not target those.
KEYWORD_HEADERS = {f"{kind}keyword{s}" for kind in ("", "target ", "focus ", "main ", "primary ", "secondary ",
                                                  "tertiary ") for s in ("", "s")}
FILLER = {"a", "an", "the", "for"}


def normalise(keyword: str) -> str:
    """Lower-case, punctuation removed, single spaces."""
    return " ".join(re.sub(r"[^\w\s]", " ", keyword.lower()).split())


def match_key(keyword: str) -> tuple[str, ...]:
    """Equal for keywords that differ only in word order, plural/verb ending or filler words."""
    words = normalise(keyword).split()
    return tuple(sorted(stem(w) for w in words if w not in FILLER) or words)


def page_key(url: str) -> str:
    """So http/https, www, letter case, #fragments and outer slashes don't make one page look like two."""
    u = re.sub(r"^(https?://)?(www\.)?", "", url.strip().lower())
    return u.split("#")[0].strip("/")


def load_pages(path: str | Path) -> tuple[list[dict], int]:
    """Read a CSV/TSV with a page column and one or more keyword columns.

    A cell may hold several keywords separated by comma, semicolon, | or a new line, and a page may use several
    rows. Returns ([{"page", "keyword"}], number of rows skipped because the page cell is empty)."""
    rows = read_rows(path)
    for h, row in enumerate(rows[:10]):
        header = [" ".join(c.lower().split()) for c in row]
        page_col = next((header.index(name) for name in PAGE_HEADERS if name in header), None)
        kw_cols = [i for i, c in enumerate(header) if c in KEYWORD_HEADERS]
        if page_col is not None and kw_cols:
            break
    else:
        raise ValueError(f"{path}: need a page column (e.g. URL) and a keyword column (e.g. Target keyword)")

    claims, skipped = [], 0
    shown: dict[str, str] = {}
    seen: set[tuple[str, str]] = set()
    for row in rows[h + 1:]:
        cells = [row[i] for i in kw_cols if i < len(row)]
        # "links up to: other-page" is a note about internal links, not a keyword.
        keywords = [k for cell in cells if not cell.strip().lower().startswith("links up to")
                    for k in re.split(r"[,;|\n]", cell) if normalise(k)]
        if not keywords:
            continue
        page = row[page_col].strip() if page_col < len(row) else ""
        if not page:
            skipped += 1
            continue
        page = shown.setdefault(page_key(page), page)
        for k in keywords:
            k = " ".join(k.lower().split())
            if (page, k) not in seen:
                seen.add((page, k))
                claims.append({"page": page, "keyword": k})
    return claims, skipped


def _group(claims: list[dict]) -> dict[tuple[str, ...], list[dict]]:
    groups: dict[tuple[str, ...], list[dict]] = {}
    for c in claims:
        groups.setdefault(match_key(c["keyword"]), []).append(c)
    return groups


def _pages(claims: list[dict]) -> list[str]:
    return list(dict.fromkeys(c["page"] for c in claims))


def find_conflicts(claims: list[dict]) -> list[dict]:
    """Keywords claimed by more than one page. `match` is exact when two pages use the same keyword, near when
    they only use variants of it (word order, plural, filler words). Exact conflicts come first."""
    out = []
    for group in _group(claims).values():
        pages = _pages(group)
        if len(pages) < 2:
            continue
        by_text: dict[str, set[str]] = {}
        for c in group:
            by_text.setdefault(normalise(c["keyword"]), set()).add(c["page"])
        out.append({
            "keyword": group[0]["keyword"],
            "match": "exact" if any(len(p) > 1 for p in by_text.values()) else "near",
            "page_count": len(pages),
            "pages": " | ".join(pages),
            "claims": " | ".join(f"{c['page']}: {c['keyword']}" for c in group),
        })
    out.sort(key=lambda c: (c["match"] != "exact", -c["page_count"], c["keyword"]))
    return out


def map_pages(rows: list[dict], clusters: list[dict], claims: list[dict]) -> None:
    """Add `existing_page` and `page_conflict` to rows, and `existing_pages` to cluster summaries."""
    groups = _group(claims)
    by_cluster: dict[str, list[str]] = {}
    for row in rows:
        pages = _pages(groups.get(match_key(row["keyword"]), []))
        row["existing_page"] = " | ".join(pages)
        row["page_conflict"] = len(pages) > 1
        by_cluster.setdefault(row["cluster"], []).extend(pages)
    for c in clusters:
        c["existing_pages"] = " | ".join(dict.fromkeys(by_cluster[c["cluster"]]))
