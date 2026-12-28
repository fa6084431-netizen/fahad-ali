# KWS Research Automation

Automated keyword research pipeline:

1. **Expand** seed keywords with Google Autocomplete (no API key) — alphabet soup (`seed a…z, 0…9`),
   question words (`how/what/why… seed`), prepositions (`seed for/vs/with…`) and commercial modifiers
   (`best/top/cheap seed`, `seed price/review/near me…`). Optional depth-2 re-expansion.
2. **Import** exports from Semrush, Ahrefs, Google Search Console, Google Keyword Planner and similar tools
   (columns are auto-detected; CSV/TSV, UTF-8 or UTF-16) and merge them with autocomplete results.
3. **Enrich** every keyword: search intent (informational / commercial / transactional / navigational),
   type (head / body / long-tail / question), funnel stage (TOFU/MOFU/BOFU), local & year flags and a
   suggested content type.
4. **Score** each keyword 0–100 (volume, KD and CPC when available; autocomplete frequency/rank otherwise).
5. **Cluster** keywords by shared stemmed terms so each cluster maps to one page.
6. **Bucket** every keyword within its cluster: Primary, Secondary, Tertiary, Related or Blog.
7. **Check existing pages** (optional): show which page already targets a keyword and flag keywords claimed by
   more than one page.
8. **Export** CSVs plus an Excel report with *Summary, Keywords, Clusters, Questions, Quick Wins*
   and, with a pages file, *Page Conflicts*
   (low-KD keywords with demand, and GSC queries ranking in positions 8–20).

## Usage

```bash
pip install -r requirements.txt

# Seeds from the command line
python -m kws_research -s "seo services, keyword research" --country us --lang en

# Seeds from a file + merge tool exports, drop unwanted terms
python -m kws_research -f seeds.txt -i semrush.csv -i gsc-queries.csv --exclude "free,jobs,reddit"

# Check against the pages you already have
python -m kws_research -f seeds.txt -i semrush.csv --pages pages.csv

# Only analyse/cluster existing exports (no Google requests)
python -m kws_research --no-expand -i ahrefs.csv -o output/ahrefs-analysis
```

Results go to `output/<timestamp>/` (or `-o DIR`): `keywords.csv`, `clusters.csv`, `questions.csv`,
`quick_wins.csv`, `kws_report.xlsx`, plus `page_conflicts.csv` when `--pages` is used.

Useful options: `--depth 2` (deeper expansion), `--brand "acme"` (brand terms → navigational),
`--min-words/--max-words`, `--cluster-threshold 0.4` (looser clusters), `--no-alphabet`, `--no-questions`,
`--no-prepositions`, `--no-commercial`. Run `python -m kws_research --help` for all flags.

Autocomplete responses are cached in `.kws_cache/` and requests are rate-limited, so re-runs are fast.

## Keyword buckets

One cluster is one page. Each keyword gets the first rule that fits, and the `bucket_reason` column says which:

| Order | Bucket | Rule |
|---|---|---|
| 1 | Blog | Question, or informational wording ("guide", "meaning", "how"...) |
| 2 | Related | Navigational intent (logins, portals, brand terms) |
| 3 | Primary | Highest-scored keyword left; one per cluster |
| 4 | Related | Score under 40% of the Primary's |
| 5 | Secondary | Same intent as the Primary, not long-tail, score at least 70% of the Primary's; 8 at most |
| 6 | Tertiary | Everything else |

- `mixed` intent means "unknown", so it counts as the same intent as anything. A phrase of 4+ words with no intent
  word is labelled informational only by default, so it is treated as `mixed` here, not sent to Blog.
- A cluster made up only of Blog and navigational keywords has no Primary: write a blog post, not a page.
- *Clusters* lists the keywords of each bucket in its own column. The limits are constants in
  `kws_research/buckets.py`.
- The rules don't look at search results, so check the SERP before you settle on a Primary.

## Existing pages file

`--pages` takes a CSV/TSV with a page column (`URL`, `URL path`, `Page`...) and one or more keyword columns
(`Keyword`, `Target keyword`, `Primary keyword`, `Secondary keywords`...):

```csv
URL,Target keyword,Secondary keywords
/seo-tools/,seo tools,"free seo tools, seo software"
/blog/seo-tools-list/,free seo tools,
```

- Put several keywords in one cell with commas, `;`, `|` or line breaks, or repeat the page on several rows.
- Title rows above the header are fine. `Related` and `Blog` keyword columns are ignored, because the page does not
  target them. So are cells starting with "links up to".
- *Page Conflicts* lists every keyword claimed by two or more pages, whether or not it is in the report. `match` is
  `exact` for the same keyword and `near` for a variant (word order, plural, "a/an/the/for").
- *Keywords* gains `existing_page` and `page_conflict`; *Clusters* gains `existing_pages`. Buckets don't change.
- Write every URL the same way: a path such as `/seo-tools/` is not matched to its full address.
- Keep this file out of `imports/`, where it would be read as a keyword export.

## GitHub Actions automation

`.github/workflows/kws-research.yml`:

- **Run on demand**: *Actions → KWS Research → Run workflow*, enter seeds, country, language, depth and
  negative words. The report is attached to the run as an artifact (`kws-report-N`).
- **Weekly schedule**: every Monday it researches the seeds in `seeds.txt`.
- Any CSV/TSV placed in `imports/` is merged automatically.
- Tests run on every change to the code.

## Tests

```bash
pip install pytest && python -m pytest -q
```
