# Corrective data-reliability review — 7 December 2026

## Changes

- A CEO departure alone no longer establishes Market Moving significance. A covered issuer or financial subject is required for briefing relevance; Key Market News requires primary-source or explicit event/significance evidence. The complete collected feed remains available, and observed-movement thresholds are unchanged. Covered-universe matching does not enlarge My Watchlist.
- Federal Reserve meeting dates and BEA release dates/times are collected from their official public calendars. Dates and times are parsed from the source; absent times remain unavailable. The verified calendar downloads are retained in Actions caches with their original retrieval dates. BLS is still attempted normally, with no access workaround. Its failure produces a visible partial-coverage notice alongside the calendar.
- Monthly GDP releases are no longer paired with quarterly GDP figures. Complete statistical periods are retained. UK BoE spot and DMO representative-gilt yields are labelled distinctly, and UK/US curve freshness is reported separately. Recovered FRED series retain their observation dates and now emit a retrieval warning.
- DMO source precision is retained in metadata. The 7 December workbook supplies Sale clean as two-decimal text and dirty as six-decimal text. Accrual comparisons now use the sum of the two rounding bounds (0.0050005 per £100 for that format), rather than assuming three-decimal clean precision. No bid/offer price, accrued-interest formula, cash flow, YTM, tax calculation or holding-return formula was changed. Older records without precision metadata keep the strict previous check. The validated model-code hash remains unchanged.
- Both named restricted gilts remain restricted. An unexplained accrual mismatch beyond recorded precision is also excluded from automatic selection and representative-yield selection; it is not silently treated as a verified yield.
- Unquoted ETF catalogue entries remain searchable with issuer-verification notices rather than filling the default shortlist. No replacement tickers, prices or returns were invented. Watchlist history anomalies are carried into the selected ETF's visible warning. The XMJP daily-history warning is not grounds to invent a split or rewrite its weekly observations or return calculations.
- Retirement of the Terminal 2 seed is explicit. Current-site and Actions caches remain in use; recovery merge logic is retained and tested with an explicitly configured synthetic predecessor. The optional unsupported bulk Yahoo earnings API is capability-checked, with issuer/per-company event paths preserved.
- Material coverage and source exceptions survive the existing presentation cleanup. No new top-level tabs or disclosures were added.

## Verification and remaining free-source limits

The existing calculation and browser suites are retained. The visit-marker browser check waits for its asynchronous DOM update instead of assuming it finishes within a fixed 200 ms; its positive assertion remains. Regression cases cover relevance, covered-universe versus watchlist matching, official calendar parsers, source precision and strict mismatch exclusions. Browser checks distinguish synthetic failure fixtures from actual collected data.

Local actual-source checks retrieved the Federal Reserve and BEA pages successfully; BLS also succeeded in the local collector environment. GitHub Actions may still receive BLS 403 responses, which must remain visible as a coverage gap. The independently downloaded 7 December DMO workbook reconciles with only the two pre-existing named restrictions remaining.

LGQM.L, TNOG.L and CFR.L still have no reliable provider quote. Their issuer catalogue metadata is retained, but current listing identifiers need verified issuer evidence; this release does not guess substitute listings. XMJP's historical daily discontinuity likewise requires issuer/provider corporate-action evidence before any raw price is corrected. Bulk earnings coverage remains limited when the installed free client has no supported bulk-calendar method.

Research-source recovery, Shell's dated valuation inputs, ETF catalogue/history, all ten tabs, financial-sector exclusions and existing calculations are preserved. This correction must be reviewed before merging; publication remains on main only.
