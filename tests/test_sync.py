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


class PaperLinkTests(unittest.TestCase):
    def test_custom_button_and_existing_links(self):
        rows = [
            dict(section='published', title='Paper', authors='Author', venue='Journal',
                 url_arxiv='https://arxiv.org/', url_others=' [Code & Data] example.org/a?x=1&y=2 '),
            dict(section='preprints', title='Preprint', authors='Author',
                 url_others='[발표 자료] https://example.org/slides'),
            dict(section='book_chapters', title='Chapter', authors='Author', venue='Book',
                 url_others='[Book] http://example.org/book'),
        ]
        with patch.object(sync, 'fetch_sheet', return_value=rows), patch.object(sync, 'dump_yml') as dump:
            sync.build_papers()
        data = dump.call_args.args[0]
        self.assertEqual(data['published'][0]['url_arxiv'], 'https://arxiv.org/')
        self.assertEqual(data['published'][0]['other_link'],
                         {'label': 'Code & Data', 'url': 'https://example.org/a?x=1&y=2'})
        self.assertEqual(data['preprints'][0]['other_link']['label'], '발표 자료')
        self.assertEqual(data['book_chapters'][0]['other_link']['url'], 'http://example.org/book')

    def test_optional_and_hidden_links(self):
        paper = dict(section='preprints', title='Paper', authors='Author')
        rows = [paper, dict(paper, url_others='  '),
                dict(paper, web='FALSE', url_others='[Private] example.org'),
                dict(paper, web='FALSE', cv='FALSE', url_others='scratch')]
        with patch.object(sync, 'fetch_sheet', return_value=rows), patch.object(sync, 'dump_yml') as dump:
            sync.build_papers()
        entries = dump.call_args.args[0]['preprints']
        self.assertEqual(len(entries), 3)
        self.assertTrue(all('other_link' not in entry for entry in entries))

    def test_invalid_link_reports_source_row(self):
        for value in ('missing label', '[ ] example.org', '[Code] javascript:alert(1)',
                      '[Data] https://', '[Site] ftp://example.org', '[Code] example.org:bad'):
            paper = dict(section='preprints', title='Paper', authors='Author', url_others=value)
            with self.subTest(value=value), patch.object(sync, 'fetch_sheet', return_value=[{}, paper]):
                with self.assertRaisesRegex(RuntimeError, "Sheet 'papers', row 3: invalid url_others"):
                    sync.validated_sheet('papers')


if __name__ == '__main__':
    unittest.main()
