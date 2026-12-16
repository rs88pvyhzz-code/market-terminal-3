# Reduced initial download

The delivery layer splits the verified snapshot without changing collectors,
financial calculations, financial records, source dates or recovery caches.

## Measurement

Measured with the actual published **12 December 2026, 23:12 UTC** payload and
current frontend, served over a local HTTP server:

| Artifact | Bytes | Approximate MB |
| --- | ---: | ---: |
| Complete page | 55,498,292 | 55.50 |
| Initial page | 10,743,931 | 10.74 |
| Complete page, local gzip estimate | 7,415,334 | 7.42 |
| Initial page, local gzip estimate | 1,621,969 | 1.62 |

This is **80.6% less initial HTML**, or **78.1% less using the same local gzip
compression**. Actual GitHub Pages transfer encoding and speed depend on the CDN
and browser. This is a replay of real production data, not a claim of fresh
financial-source downloads or physical-device timing.

## Loading and preservation

- Overview retains its quotes, dated briefing, conditions, calendar, warnings and
  source information. No new deferred-data request runs merely to paint hidden
  panels during initial setup.
- Recent market observations remain embedded. Full market histories load before
  Markets, Equities or Analytics opens.
- Company Research loads the selected company and selected peers; My Watchlist
  loads its selected company. Each receives complete records, evidence and
  histories, with the required FX and benchmark series. Selecting another company
  loads that company before replacing the current view. The existing default Shell record remains complete in
  the bootstrap so legacy model setup cannot start from missing inputs.
- ETF catalogue and metadata remain embedded. Complete ETF histories and market
  FX histories load before ETF tables, returns or comparisons are shown.
- Data Quality loads all deferred families so its diagnostics retain full coverage.
- Currently the research family loads together on its first use; this is not
  per-company streaming. Visiting every detailed tab eventually downloads all
  the original data, and full-snapshot memory use is not eliminated.
- Browser requests have a four-file concurrency limit per family, shared in-flight
  requests and memory reuse. Successful immutable files can also use browser cache.
- Every asset URL includes its SHA-256 digest; its size and digest are verified
  before parsing. Failed/incomplete/wrong-generation files do not open a partial
  destination. A visible notice offers Retry and the complete snapshot. A later
  navigation wins over an earlier slow request.
- Local-storage research notes and preferences are untouched.

## Build and deployment

`python build_site.py --output terminal.html --verify` still produces the complete
verified `terminal.html` used by existing regression and recovery tools. It also
produces `terminal.site/`:

- `index.html`: smaller bootstrap and manifest;
- `data/<sha256>.json`: unchanged source records and complete historical series;
- `terminal-full.html`: exact complete HTML for offline use and recovery;
- `delivery.json`: dated size/count measurements.

Publish the **whole directory**, not just index.html. The Pages workflow does
this and preserves the separate existing financial/source caches. A dedicated
Actions cache retains immutable assets from three generations so recently opened
pages can load their matching files after subsequent publications. If an older
file is unavailable, refresh is explicit; another generation is never silently
substituted. Cache eviction can remove this grace period, so the warning/retry
path remains necessary.

Data Quality includes a complete offline snapshot download. The smaller HTML
alone requires its companion assets and an HTTPS site (localhost is supported for
tests). The full offline file keeps the previous embedded-data behavior.

`tests/fetch_published_snapshot.py` recovers either a legacy full page or the
manifest's complete snapshot, validating its digest. All published fundamentals,
issuer archives, stock histories and source recovery artifacts remain in place.

## Verification

`test_deferred_site.py` checks exact records, null versus zero, provenance,
checksums, full-snapshot preservation and bounded generation retention.

`tests/deferred_delivery_browser.py terminal.html` serves real asset files over
HTTP. It checks zero initial deferred requests, complete restored histories and
records, all ten tabs, six research views for Shell/Microsoft/HSBC, phone/iPad/
desktop width, repeated-navigation reuse, navigation races, delayed section-hash scrolling, failed requests,
checksum rejection and retry, with a fresh HTTP request after a failed cached response. It compares the initial Overview with the full
snapshot. Synthetic runs remain explicitly labelled; actual-data runs do not
replace any financial values with fixtures.

The research, compact-layout and production-source workflows run this delivery
check in addition to the existing full-snapshot regressions. Publication remains
subject to the existing checks and review process.

The legacy live-research browser harness now serves HTML only for document
requests and permits 120 seconds to load the large offline snapshot. JSON
requests no longer receive a duplicate 55 MB HTML response; financial and
research assertions are unchanged.


## Follow-up reliability fixes

The mobile ETF regional headings span only the visible columns. Numeric columns
stay on one line, and the sticky heading uses matching cell geometry. The full
catalogue, return periods and comparison controls are retained.

The publication manifest carries the root snapshot timestamp and generation ID.
Refresh prompts compare that identity first, with timestamp precision respected
for older manifests. A genuine update appears in document flow above navigation.

`tests/review_fixes_browser.py` verifies phone/tablet/desktop table alignment,
selected-company loading, model/table parity with the complete snapshot,
long-history benchmark restoration, selection races and retry, and refresh alerts.
Synthetic and unchanged published-data builds are tested separately.

On the verified 15 December production payload, the initial Shell research visit
loads 13 assets (2,423,593 uncompressed bytes), rather than all 307 company and
market-history assets (43,044,074 bytes). These are local HTTP measurements, not
a claim about CDN compression, live collection or physical-device speed.
