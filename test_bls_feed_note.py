"""An empty BLS schedule warning says what the feed held: a valid calendar with no future dates, or a non-calendar (blocked) response."""
import pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import market_intelligence as m

ICS = (b"BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nDTSTART;TZID=America/New_York:20261210T083000\r\nSUMMARY:Consumer Price Index\r\nEND:VEVENT\r\n"
       b"BEGIN:VEVENT\r\nDTSTART:20261215T100000\r\nSUMMARY:Job Openings and Labor Turnover Survey\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n")


class FeedNote(unittest.TestCase):
    def test_valid_calendar_reports_latest_date(self):
        self.assertEqual(m._feed_note(ICS), 'feed holds 2 events, latest dated 2026-12-15')

    def test_blocked_page_is_named(self):
        note = m._feed_note(b'<html><title>Access Denied</title>You do not have permission</html>')
        self.assertTrue(note.startswith('response is not a calendar: Access Denied'))

    def test_empty_calendar(self):
        self.assertEqual(m._feed_note(b'BEGIN:VCALENDAR\nEND:VCALENDAR'), 'calendar has no dated events')

    def test_parser_window_unchanged(self):
        import datetime as dt
        self.assertEqual(len(m.parse_bls_ics(ICS, today=dt.date(2026, 12, 15))), 1)
        self.assertEqual(m.parse_bls_ics(ICS, today=dt.date(2026, 12, 16)), [])


if __name__ == '__main__':
    unittest.main()
