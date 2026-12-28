"""Sort each cluster's keywords into Primary / Secondary / Tertiary / Related / Blog.

One cluster is treated as one page. The rules use only the existing score, intent and type, and are checked in
this order (score comparisons are relative to the cluster's Primary):

1. Blog       question type, or informational wording ("guide", "how", "meaning"...).
2. Related    navigational intent (logins, portals, brands): supporting terms and anchor text, not page targets.
3. Primary    the highest-scored keyword left. Exactly one per cluster; none if rules 1-2 took every keyword.
4. Related    score below RELATED_BELOW of the Primary's.
5. Secondary  same intent as the Primary, not long-tail, score at least SECONDARY_FROM of the Primary's,
              up to MAX_SECONDARY keywords.
6. Tertiary   everything else.
"""

from __future__ import annotations

import re

from .analyze import INTENT_PATTERNS

BUCKETS = ["Primary", "Secondary", "Tertiary", "Related", "Blog"]
SECONDARY_FROM = 0.7
RELATED_BELOW = 0.4
MAX_SECONDARY = 8


def is_blog_keyword(row: dict) -> bool:
    """Long phrases with no modifier are only *assumed* informational by classify_intent, so they don't count."""
    if row["type"] == "question":
        return True
    return row["intent_auto"] == "informational" and bool(
        re.search(INTENT_PATTERNS["informational"], row["keyword"].lower()))


def _page_intent(row: dict) -> str:
    """Intent as seen by the page buckets: an assumed informational intent is really unknown ("mixed")."""
    return "mixed" if row["intent_auto"] == "informational" else row["intent_auto"]


def _same_intent(a: str, b: str) -> bool:
    return a == b or "mixed" in (a, b)


def _bucket_cluster(members: list[dict]) -> None:
    primary = None
    secondary = 0
    for row in sorted(members, key=lambda r: -r["score"]):
        if is_blog_keyword(row):
            bucket = "Blog"
            reason = "question" if row["type"] == "question" else "informational wording"
        elif row["intent_auto"] == "navigational":
            bucket, reason = "Related", "navigational intent"
        elif primary is None:
            primary = row
            bucket, reason = "Primary", "highest-scored page keyword in the cluster"
        elif row["score"] < RELATED_BELOW * primary["score"]:
            bucket, reason = "Related", f"score under {RELATED_BELOW:.0%} of the Primary"
        elif not _same_intent(_page_intent(row), _page_intent(primary)):
            bucket, reason = "Tertiary", f"{row['intent_auto']} intent, Primary is {primary['intent_auto']}"
        elif row["type"] == "long-tail":
            bucket, reason = "Tertiary", "long-tail variant"
        elif row["score"] < SECONDARY_FROM * primary["score"]:
            bucket, reason = "Tertiary", f"score under {SECONDARY_FROM:.0%} of the Primary"
        elif secondary >= MAX_SECONDARY:
            bucket, reason = "Tertiary", f"already {MAX_SECONDARY} Secondary keywords"
        else:
            secondary += 1
            bucket, reason = "Secondary", "same intent and close in score to the Primary"
        row["bucket"], row["bucket_reason"] = bucket, reason


def assign_buckets(rows: list[dict], clusters: list[dict]) -> None:
    """Add `bucket` and `bucket_reason` to clustered rows, and one column per bucket to the cluster summaries."""
    by_cluster: dict[str, list[dict]] = {}
    for row in rows:
        by_cluster.setdefault(row["cluster"], []).append(row)
    for members in by_cluster.values():
        _bucket_cluster(members)
    for c in clusters:
        for bucket in BUCKETS:
            c[bucket.lower()] = ", ".join(r["keyword"] for r in by_cluster[c["cluster"]] if r["bucket"] == bucket)
