# Terminal 3 device and functional audit — 12 December 2026

## Scope and evidence

Baseline: the published, non-demo snapshot generated 12 December 2026 at 23:12 GMT, downloaded as a 55,734,797-byte HTML document. The audit uses that same financial payload rebuilt through the current production presentation pipeline. The rebuild checks that the financial JSON is unchanged. All ten tabs, retained navigation, sources and financial calculations remain in scope.

Test sizes: iPhone portrait 390×844 and 375×667, phone landscape 667×375, iPad landscape 1024×768, desktop 1440×900. Chromium checks use actual low-level touch start/move/end events, calibrated on an independent scrolling page, and real tab taps. WebKit checks use the Safari rendering engine, real tab taps and programmatic scrolling because Playwright's mobile WebKit does not expose a native swipe API. This is browser-engine testing, not a claim of a physical iPhone/Safari-address-bar test.

## Confirmed defects and corrections

### Vertical scrolling dead zones in tables

Old release styles set `overscroll-behavior:contain` on table wrappers. A subsequent presentation layer removed their vertical height limits. Horizontal overflow then causes computed `overflow-y:auto`, while the wrappers have **zero vertical scroll range**. Finger movements inside the table cannot scroll the wrapper and are prevented from reaching the page.

Isolated proof on the same published Markets page: the touched ancestor was `.scroll.r28-table-scroll`, with vertical range 0 and `overscroll-behavior-y:contain`. A controlled native finger drag moved the page **0px**. Applying only the corrected vertical chaining rule made the same drag move **205px**. Table data, dimensions and horizontal scrolling were unchanged.

The corrected rule allows vertical chaining to the page, including at the ends of genuinely bounded lists. It does not replace Treasury, gilt or constituent lists, hide rows or remove horizontal access to numerical columns.

### Competing tab-scroll animations

The tab controller requested a scroll to the top under global smooth-scrolling CSS. A second phone handler called `scrollIntoView` on the selected tab, which could scroll page ancestors as well as the horizontal tab strip. Baseline checks showed new tabs starting hundreds of pixels down the page and sometimes moving backwards.

Tab changes now use an immediate intentional page reset; revealing the active phone tab scrolls only the tab strip horizontally. Existing `scroll:false` routes for searches and selection updates are preserved.

### Unnecessary work during gestures

Chart touch movement rebuilt tooltip DOM on every event, triggering broader presentation observers while the page was being panned. Touch inspection now uses a stationary tap; vertical panning remains native and cancels the tooltip. Mouse hover is retained. Hidden phone charts also used a 940px desktop fallback width, shrinking their labels and plot into a shallow strip. The fallback now respects the phone viewport; the iPad/desktop fallback is unchanged. No chart values, ranges or financial formulas change.

Floating table-heading updates previously alternated geometry reads and cell-style writes. They now collect measurements first, then apply writes, with a cached table list invalidated by structural changes. Bounded tables use their existing native sticky headings; a floating clone cannot persist after its viewport has left the screen. Original sorting controls and headings remain.

### Small-screen obstructions and text controls

Phone-only selected-record sticky banners now flow with their content while the main navigation remains sticky. The phone navigation background avoids the expensive backdrop blur. Safe-area bottom padding keeps the last content clear of the home indicator. Small-screen text/select controls use at least 16px to avoid Safari's focus zoom. A WebKit-only screener overflow at 375px was traced to invisible native sort-option text extending the label overflow despite the select fitting its column. A shrinkable grid track and clipping that label’s widget overflow keep the page at 375px; the native picker, option labels and all table columns are retained. iPad/desktop typography and record-banner rules are unchanged.

### False financial coverage warnings

The coverage display checked `netIncome`, while current research statements store `netProfit`. Shell, Microsoft and HSBC were incorrectly reported as having 0/5 complete annual periods, although the actual five periods contain revenue, net profit and operating cash flow. The coverage check now reads the canonical field, retaining compatibility with legacy `netIncome` records and preserving genuine missing-field checks. Zero reported profit remains a valid figure. No accounts or valuation calculation changes.

## Data/source audit findings

- 131 ETF catalogue records; 122 quoted and charted, nine unavailable. The catalogue, source warnings and missing values remain intact. Missing provider quotes: ALAU.PA, LGQM.L, TNOG.L, JPNL.L, MEUG.L, ASIL.L, CLIM.L, ANRJ.L, CNAL.L. These require verified listing/source evidence; no replacement ticker is invented.
- All 464 Treasury securities carry the verified 11 December quotation date. FiscalData endpoint failures remain in diagnostics; they are not grounds to relabel cached prices as newly quoted.
- DMO quotations are dated 11 December with a fresh official-file download on 12 December. The Friday quotation date is appropriate for Saturday. Existing holiday-aware freshness, bid/offer handling and restricted-gilt exceptions remain unchanged.
- XMJP's official NAV cross-check is dated 10 December in the audited snapshot. Its unresolved historical London print and affected-period restrictions remain visible; no replacement closing price is manufactured.
- News contains 174 distinct IDs in this snapshot. Existing event classification, ranking, archival handling and market-alert thresholds are unchanged and remain covered by regression tests.
- Shell, Microsoft and HSBC each have five complete annual periods in the actual research data. Source dates, source recovery, financial-sector valuation exclusions and dated valuation inputs are retained.

## Remaining performance limit

The embedded snapshot is approximately 55.7MB before HTTP compression. Major payload components include company profiles (~17.6MB), main history (~13.2MB), company history (~12.2MB) and ETF data (~6.2MB), measured as separately serialised JSON. This remains a cold-load/memory cost on older phones. Splitting or deferring those datasets is an architectural change involving recovery, offline behaviour and historical access; this corrective audit does not remove or downsample financial information to make that number smaller.

## Verification

All calculation regression files, including the gilt-model hash, DCF/FX, ETF, source recovery and financial-sector checks, remain enabled. New regressions cover canonical financial coverage and its missing/zero cases, native vertical table gestures, all ten tab transitions, phone orientation changes, source/data preservation, chart touch inspection and lack of page-wide horizontal overflow. Existing floating-heading sorting and Treasury list/selection checks are retained. Screenshots use the normal `compact-*` artifact collection.

Only confirmed presentation/coverage defects are corrected. Publication requires review; this branch does not merge automatically.
