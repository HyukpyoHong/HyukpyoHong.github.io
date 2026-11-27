import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('sync', Path(__file__).resolve().parents[1] / 'sync_from_sheets.py')
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)


class DisplayOrderTests(unittest.TestCase):
    def test_papers_append_order_and_source_unchanged(self):
        rows = [{'title': 'older'}, {'title': 'newer'}]
        self.assertEqual([r['title'] for r in sync.newest_first('papers', rows)], ['newer', 'older'])
        self.assertEqual(rows[0]['title'], 'older')

    def test_all_tabs_follow_rows_even_when_dates_disagree(self):
        for tab in ('papers', 'talks', 'news', 'teaching_courses',
                    'teaching_mentoring', 'grants', 'service_academic',
                    'service_peer_review', 'service_outreach', 'press'):
            with self.subTest(tab=tab):
                rows = [{'date': '2027-01-01', 'id': 'first'},
                        {'date': '2026-01-01', 'id': 'last'}]
                self.assertEqual([r['id'] for r in sync.newest_first(tab, rows)], ['last', 'first'])
                self.assertEqual(rows[0]['id'], 'first')

    def test_awards_newest_first_regardless_of_sheet_direction(self):
        rows = [{'year': '2025', 'title': 'a'}, {'year': '2025', 'title': 'b'},
                {'year': '2013–2017', 'title': 'c'}, {'year': '2026', 'title': 'd'}]
        self.assertEqual([r['title'] for r in sync.newest_first('awards', rows)], ['d', 'a', 'b', 'c'])

    def test_visibility_flags_and_private_scratch_rows(self):
        rows = [dict(cv='false', web='false'),
                dict(period='2026', name='CV only', description='Research', institution='KIAS', cv='true', web='false')]
        with patch.object(sync, 'fetch_sheet', return_value=rows):
            result = sync.validated_sheet('teaching_mentoring')
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]['web'], 'FALSE')
        self.assertEqual(result[0]['cv'], 'TRUE')

    def test_invalid_visible_row_still_rejected(self):
        with patch.object(sync, 'fetch_sheet', return_value=[{'name': 'Incomplete', 'web': 'TRUE'}]):
            with self.assertRaisesRegex(RuntimeError, 'missing required'):
                sync.validated_sheet('teaching_mentoring')

    def test_explicit_header_row(self):
        import io
        with patch.object(sync.urllib.request, 'urlopen', return_value=io.BytesIO(b'name,cv\nExample,TRUE\n')) as request:
            self.assertEqual(sync.fetch_sheet('teaching_mentoring')[0]['name'], 'Example')
        self.assertIn('headers=1', request.call_args.args[0])


if __name__ == '__main__':
    unittest.main()
