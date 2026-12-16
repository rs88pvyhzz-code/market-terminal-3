"""Status line, UK time and refresh-banner logic in data_freshness.js, run in Node with no browser."""
import json, pathlib, subprocess, textwrap, unittest

ROOT = pathlib.Path(__file__).resolve().parent
HARNESS = textwrap.dedent("""
    global.window = {MT_DATA: null};
    global.document = {readyState: 'complete', hidden: false, getElementById: () => null, querySelector: () => null,
                       addEventListener() {}, body: {}};
    global.setInterval = () => 0;
    require(process.argv[process.argv.length - 1]);
    const F = window.MT_FRESH, out = {};
    const D = (over) => Object.assign({generatedAt: '2026-12-08 11:32 UTC',
        quotes: [{asOf: '2026-12-08 11:30 UTC'}, {asOf: '2026-12-08 11:30 UTC'}],
        gilts: [{asOf: '2026-12-07'}], us_treasuries: [{asOf: '2026-12-05'}],
        uk_rates: [{date: '2026-12-04', gilt10y: 4.5}], us_rates: [{date: '2026-12-04', DGS10: 4.1}],
        news: [{published: '2026-12-08'}]}, over || {});
    const at = (s) => F.parseStamp(s);
    // UK time: winter GMT is UTC, summer BST is UTC+1
    out.winter = F.ukStamp(at('2026-12-08 11:32 UTC'));
    out.summer = F.ukStamp(at('2026-07-01 11:32 UTC'));
    out.ukText = [F.ukFromUtcText('2026-11-30 21:41 UTC'), F.ukFromUtcText('2026-07-01 11:32 UTC'), F.ukFromUtcText('30 Nov, 21:41'), F.ukFromUtcText('1 Jul 2026, 11:32 UTC'), F.ukFromUtcText('5 Nov 2026, 16:30 UTC')];
    out.ages = [F.ageText(0.2), F.ageText(14), F.ageText(125), F.ageText(60), F.ageText(3000)];
    out.allok = F.summarise(D(), at('2026-12-08 11:40 UTC'));
    out.warn = F.summarise(D({us_rates: [{date: '2026-12-02', DGS10: 4.1}]}), at('2026-12-08 11:40 UTC'));
    out.old = F.summarise(D({news: []}), at('2026-12-08 11:40 UTC'));
    out.prices = F.summarise(D({quotes: [{asOf: '2026-12-08 11:30 UTC'}, {asOf: '2026-12-01 21:00 UTC'}]}), at('2026-12-08 11:40 UTC'));
    out.stale = F.summarise(D({quotes: [{asOf: '2026-11-20 21:00 UTC'}]}), at('2026-12-08 11:40 UTC'));
    out.lateWeekday = F.pageState(at('2026-12-08 08:00 UTC'), at('2026-12-08 09:00 UTC'));   // Tue 60 min old
    out.freshWeekday = F.pageState(at('2026-12-08 08:50 UTC'), at('2026-12-08 09:00 UTC'));  // 10 min
    out.overnight = F.pageState(at('2026-12-08 00:00 UTC'), at('2026-12-08 04:00 UTC'));     // 04:00 UK, not working hours
    out.sunday = F.pageState(at('2026-12-06 08:00 UTC'), at('2026-12-06 12:00 UTC'));        // weekend
    out.newer = [F.isNewer('2026-12-08 11:32 UTC', '2026-12-08 11:47 UTC'), F.isNewer('2026-12-08 11:32 UTC', '2026-12-08 11:32 UTC'),
                 F.isNewer('2026-12-08 11:32 UTC', '2026-12-08 11:10 UTC'), F.isNewer('No data', '2026-12-08 11:47 UTC'), F.isNewer('2026-12-08 11:32 UTC', null)];
    const current={generatedAt:'2026-12-15 16:52 UTC',_deferred:{generation:'current'}};
    out.precision=[F.isNewer(current.generatedAt,'2026-12-15T16:52:16.643161+00:00'),
      F.isNewer('2026-12-15T16:52:05Z','2026-12-15T16:52:16Z')];
    out.snapshots=[F.isNewerSnapshot(current,{generatedAt:'2026-12-15T16:52:16Z',generation:'current'}),
      F.isNewerSnapshot(current,{generatedAt:'2026-12-15 16:52 UTC',generation:'new'}),
      F.isNewerSnapshot(current,{generatedAt:'2026-12-15 16:51 UTC',generation:'old'}),
      F.isNewerSnapshot(current,{generatedAt:'2026-12-15 16:53 UTC'}),
      F.isNewerSnapshot(current,{generatedAt:'2026-12-15T16:52:16Z'})];
    out.sweep = [F.ukSweepText('Built 2026-12-08 14:41 UTC · not a guarantee'), F.ukSweepText('Built 2026-07-01 11:32 UTC'),
                 F.ukSweepText('As of (UTC)'), F.ukSweepText('last quote 5 Nov 2026, 16:30 UTC'), F.ukSweepText('no zone here 2026-07-01 11:32'),
                 F.ukSweepText('Quote 2026-07-01 23:30 UTC')];
    out.iso = [F.ukIsoFromUtcText('2026-07-01 23:30 UTC'), F.ukIsoFromUtcText('2026-12-08 14:41:09 UTC'), F.ukIsoFromUtcText('2026-12-08 14:41')];
    console.log(JSON.stringify(out));
""")


class FreshStatus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(['node', '-e', HARNESS, str(ROOT / 'data_freshness.js')], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        cls.o = json.loads(r.stdout.strip().splitlines()[-1])

    def test_uk_time_follows_gmt_and_bst(self):
        self.assertEqual((self.o['winter']['time'], self.o['winter']['zone']), ('11:32', 'GMT'))
        self.assertEqual((self.o['summer']['time'], self.o['summer']['zone']), ('12:32', 'BST'))
        self.assertEqual(self.o['winter']['date'], '8 Dec')

    def test_only_text_saying_utc_is_converted(self):
        self.assertEqual(self.o['ukText'], ['30 Nov, 21:41', '1 Jul, 12:32', '30 Nov, 21:41', '1 Jul, 12:32', '5 Nov, 16:30'])

    def test_page_wide_sweep_converts_every_utc_timestamp_and_heading(self):
        self.assertEqual(self.o['sweep'], [
            'Built 8 Dec, 14:41 GMT · not a guarantee', 'Built 1 Jul, 12:32 BST', 'As of (UK time)',
            'last quote 5 Nov, 16:30 GMT', 'no zone here 2026-07-01 11:32', 'Quote 2 Jul, 00:30 BST'])

    def test_iso_form_rolls_the_date_over_in_summer(self):
        self.assertEqual(self.o['iso'], ['2026-07-02 00:30', '2026-12-08 14:41', '2026-12-08 14:41'])

    def test_timestamp_precision_does_not_invent_an_update(self):
        self.assertEqual(self.o['precision'], [False, True])

    def test_generation_and_legacy_update_detection(self):
        self.assertEqual(self.o['snapshots'], [False, True, False, True, False])

    def test_age_wording(self):
        self.assertEqual(self.o['ages'], ['just now', '14 min ago', '2 h 5 min ago', '1 h ago', '2 days ago'])

    def test_all_current_when_everything_is_within_normal_delay(self):
        self.assertEqual(self.o['allok']['level'], 'ok')
        self.assertEqual(self.o['allok']['text'], 'All sources current')

    def test_one_source_a_little_behind_is_named(self):
        w = self.o['warn']
        self.assertEqual(w['level'], 'warn')
        self.assertIn('a little behind: US curve (2 Dec)', w['text'])

    def test_missing_source_is_out_of_date_and_beats_amber(self):
        o = self.o['old']
        self.assertEqual(o['level'], 'old')
        self.assertIn('out of date: News (unavailable)', o['text'])

    def test_older_price_quotes_turn_the_line_amber(self):
        p = self.o['prices']
        self.assertEqual(p['level'], 'warn')
        self.assertIn('Prices (1 quote older or missing)', p['text'])

    def test_very_old_prices_are_red(self):
        self.assertEqual(self.o['stale']['level'], 'old')

    def test_behind_schedule_only_in_working_hours(self):
        self.assertTrue(self.o['lateWeekday']['late'])
        self.assertFalse(self.o['freshWeekday']['late'])
        self.assertFalse(self.o['overnight']['late'])
        self.assertFalse(self.o['sunday']['late'])

    def test_banner_only_for_a_strictly_newer_page(self):
        self.assertEqual(self.o['newer'], [True, False, False, False, False])


if __name__ == '__main__':
    unittest.main()
