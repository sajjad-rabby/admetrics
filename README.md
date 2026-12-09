# admetrics

**Blended paid-media analytics for Meta and Google Ads exports. CSV in, a report a client can read out.**

[![Python](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Dependencies](https://img.shields.io/badge/dependencies-0-brightgreen.svg)](pyproject.toml)
[![Stdlib](https://img.shields.io/badge/runtime-stdlib%20only-4B8BBE.svg)](https://docs.python.org/3/library/)

---

## Why this exists

Every ad platform will happily tell you it is performing well. Meta reports a
7x ROAS. Google reports a 12x ROAS. Neither is a lie, and neither is
comparable to the other.

The number a business owner actually needs is the **blended** one: total
revenue over total spend, across every channel. That number usually lives in
a spreadsheet somebody built by hand, breaks the moment a client changes a
column, and takes an afternoon to produce.

`admetrics` reads the raw platform exports and produces the blended view,
plus the context needed to act on it:

- **Blended ROAS, CPA and CAC** across Meta and Google in one pass
- **Channel mix** so it is obvious which platform is carrying the account
- **Spend concentration**, because one campaign holding 60% of spend is a
  risk, not a strategy
- **Budget pacing** against a plan, with the month-end projection
- **Creative fatigue**, by comparing the recent window against the earlier
  one instead of a month average that mixes both
- **A Markdown report and a self-contained HTML dashboard** you can send to a
  client without explaining how to run anything

**One rule runs through all of it: a metric that cannot be computed is
reported as `n/a`, never as zero.** If one platform did not export revenue,
blended ROAS is withheld with a note explaining why. A blended number built
from half the revenue is not blended - it is partial, and it is how agencies
end up defending a ROAS they cannot reproduce.

---

## Install

```bash
git clone https://github.com/sajjad-rabby/admetrics.git
cd admetrics
```

That is the whole installation. There are no runtime dependencies.

To get the `admetrics` command:

```bash
pip install -e .
```

---

## Use

```bash
# One-off report from two exports
admetrics examples/export_meta_ads.csv examples/export_google_ads.csv

# With budget pacing against a monthly plan
admetrics --dir exports/ --budget 30000 --days-total 30 --days-elapsed 10

# Write both the Markdown report and the HTML dashboard
admetrics --dir exports/ --out report/ --title "January paid media review"

# Machine-readable output for a pipeline
admetrics --dir exports/ --format json
```

Formats: `summary` (default), `markdown`, `html`, `json`.

---

## What it measures

| Metric | Meaning | How it is computed |
|---|---|---|
| **Blended ROAS** | Revenue over spend, all channels | Sum of revenue over sum of spend |
| **Blended CPA** | Spend per conversion, all channels | Sum of spend over sum of conversions |
| **CAC** | Cost to acquire a customer | Spend over new customers, or platform conversions when customer data is not supplied |
| **CTR** | Click-through rate | Clicks over impressions |
| **CPC / CPM** | Cost per click / thousand impressions | Direct |
| **Channel mix** | Share of spend per channel | Spend share, normalised |
| **Concentration** | Spend held by the top campaigns | Cumulative share of spend |
| **Pacing** | Spend against a plan | Straight-line expectation over a projection |
| **Fatigue** | Decaying CTR or rising CPA | Recent window vs. the preceding window of equal length |

---

## Architecture

```mermaid
flowchart TB
    subgraph Inputs["Platform exports"]
        F1["Meta Ads CSV"]
        F2["Google Ads CSV"]
    end

    subgraph Pipeline["admetrics"]
        ING["ingest.py<br/>header detection, number parsing,<br/>date normalisation, channel mapping"]
        MOD["models.py<br/>AdsRecord, Summary,<br/>FatigueSignal, PacingStatus"]
        MET["metrics.py<br/>ROAS, CPA, CAC,<br/>breakdowns, concentration"]
        PAC["pacing.py<br/>daily pace series,<br/>projection"]
        FAT["fatigue.py<br/>window comparison,<br/>severity grading"]
        REP["report.py<br/>Markdown + HTML"]
        CLI["cli.py<br/>summary / markdown / html / json"]
    end

    F1 --> ING
    F2 --> ING
    ING --> MOD
    MOD --> MET
    MOD --> PAC
    MOD --> FAT
    MET --> REP
    PAC --> REP
    FAT --> REP
    MET --> CLI
    CLI --> REP
```

### The ingest layer

Meta and Google disagree about nearly everything, so the ingest layer absorbs
it and the rest of the package never has to think about it:

- **Header detection** - Google exports carry a preamble of report-name rows
  before the real header. The header row is found by looking for the first
  row with at least two known metric columns.
- **Column matching** - columns are matched on lowercased fragments, so
  `Amount Spent (USD)`, `spend` and `Cost` all resolve.
- **Number parsing** - thousands separators, currency symbols, parentheses for
  negatives and percent signs are all handled. A cell with content but no
  number raises `IngestError` rather than becoming zero.
- **Date normalisation** - `2026-01-01`, `01/05/2026` and `2026-1-5` all
  resolve to `YYYY-MM-DD`. Lifetime rows are flagged and excluded from
  daily aggregates by default, because a Meta lifetime total placed next to
  daily rows double-counts the same money.
- **Channel mapping** - Meta placements and Google network types collapse onto
  one small set, so blended reporting has no per-platform special cases. The
  Google network column wins over the campaign name: a campaign called
  "Discovery" running on the Display network is display.
- **Subtotal rows** - Meta breakdowns include an unplaced subtotal row. When
  the file contains placed rows, unplaced rows are dropped so every dollar is
  counted once.

---

## The report

### Markdown

For a Slack message, a client email, or a weekly note. It leads with the
headline numbers, then channel mix, then campaigns, then concentration, then
pacing, then fatigue.

### HTML

A single file with no external requests - no CDN, no font download, no
analytics, no tracking. It opens offline, works on a phone, and can be
attached to an email as-is.

<p align="center">
  <img src="docs/dashboard-screenshot.png" alt="The admetrics HTML dashboard showing headline spend, revenue, blended ROAS, CPA and channel mix" width="820">
</p>

---

## Try it

```bash
python examples/demo_end_to_end.py
```

Runs the full pipeline against the bundled sample exports and prints the
report. No network, no API keys, no install.

The sample data is synthetic but its *shapes* are real:

- CPM rises day over day on the Meta prospecting set - auction pressure
- CTR decays and CPA climbs on the retargeting set - creative fatigue
- Google brand search stays efficient because brand demand is captive
- Display prospecting runs below the account average, which is what the
  report surfaces

The generator is in the repo, so the sample data is reproducible rather than
a mystery file:

```bash
python examples/generate_sample_data.py
```

A typical run on the bundled data:

```
records loaded : 70  (40 Meta, 30 Google)
spend          : 10,244.25 USD
revenue        : 24,044.00
blended ROAS   : 2.35x
blended CPA    : 34.49
conversions    : 297

Pacing: day 10 of 30, spent 10,244.25 against a 30,000.00 budget
        -> on_pace (expected 10,000.00, projected 30,732.75)

Fatigue signals: 1
  [critical] Skincare - Winter Sale: CPA rose from 37.04 to 52.35 (+41.3%)
```

---

## Tests

```bash
pip install -e ".[dev]"
pytest
```

57 tests, no network, no credentials, no fixtures on disk. The suite covers
ingest edge cases (preamble rows, subtotal rows, lifetime rows, US date
formats, unreadable numbers, missing columns), every metric including the
"cannot compute" paths, pacing states, fatigue detection, and the report
writers including HTML escaping and the no-external-requests guarantee.

CI runs the tests and the demo on Python 3.9 through 3.13.

---

## Engineering principles

**No mandatory dependencies.** The standard library only. A tool that needs
`pip install` before it can say hello is a tool that fails on the machines
where you need it most.

**Offline by default.** The whole test suite runs with no network and no
credentials. Fast, deterministic, and safe in a locked-down environment.

**Purity where it counts.** Every metric is a pure function over records.
No file reads, no clock, no network inside `metrics.py`. That keeps the
arithmetic testable and lets the same function serve the CLI, the report
writer and the dashboard.

**Fail loudly, fail usefully.** A spend cell that cannot be read raises and
says which cell. It does not become zero. A missing revenue column produces
`n/a` and an explanation, not a flattering number.

**Explain the numbers.** A monitoring tool is only useful if a human can read
the output and know what to do next. Reports are Markdown first, JSON second.

---

## A note on attribution

Platform-reported conversions reflect each platform's own attribution model
and routinely overstate blended performance - the same customer is often
counted by both Meta and Google. Everything this tool produces should be
read as an **upper bound** on platform performance, which is exactly why the
blended view is the one worth looking at.

---

## License

MIT. See [LICENSE](LICENSE).

*Built by [Sajjad Rabby](https://github.com/sajjad-rabby) - AI Operations Architect and full-stack digital marketer.*
