import contextlib
import io
import os
from unittest.mock import patch
from test_curated import chat, export
import tempfile
import unittest
from pathlib import Path

import curated
from build_vault import build_vault


class TestReview(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.archive = Path(tmp.name) / 'sample.zip'
        self.out = Path(tmp.name) / 'vault'
        export(self.archive, [chat('old', 'original')])
        build_vault([str(self.archive)], str(self.out))
        self.rows = [chat('old', 'original'), chat('a', 'LZ hug'), chat('b', 'LZ job')]
        for i, row in enumerate(self.rows):
            row.update(title='Same', create_time=1710000000 + i*86400)
        export(self.archive, self.rows)
        self.plan = curated.preview(self.archive, self.out, ['LZ'], [])
        self.index = self.out / '_data/index.js'
        self.before = self.index.read_bytes()

    def swap(self, num=1):
        st = self.archive.stat()
        self.rows[num]['mapping']['n']['message']['content']['parts'][0] = 'IT job' if num else 'modified'
        export(self.archive, self.rows)
        os.utime(self.archive, ns=(st.st_atime_ns, st.st_mtime_ns))
        self.assertEqual(self.archive.stat().st_size, st.st_size)
        self.assertEqual(self.archive.stat().st_mtime_ns, st.st_mtime_ns)

    def test_same_size_time(self):
        self.swap()
        with patch('curated.build_vault') as call:
            for approve, reject in [(['a'], []), ([], ['a'])]:
                with self.assertRaisesRegex(RuntimeError, '重新预览'):
                    curated.apply(self.plan, approve, reject)
            call.assert_not_called()
        with self.assertRaisesRegex(RuntimeError, '重新预览'):
            curated.show_original(self.plan, 'a')

    def test_changed_existing(self):
        self.swap(0)
        with self.assertRaisesRegex(RuntimeError, '重新预览'):
            curated.apply(self.plan, [], [])
        self.assertEqual(self.index.read_bytes(), self.before)

    def test_swap_after_confirmation(self):
        def race(*args, **kwargs):
            self.swap()
            return build_vault(*args, **kwargs)
        with patch('curated.build_vault', side_effect=race):
            with self.assertRaisesRegex(RuntimeError, '构建时'):
                curated.apply(self.plan, ['a'], [])
        self.assertEqual(self.index.read_bytes(), self.before)
        self.assertFalse((self.out/'_data/c_chatgpt_a.js').exists())
        self.assertFalse((self.out/'_data/selection.json').exists())

    def test_same_title_and_undo(self):
        answer = iter(['v 2', '1', '2', 'YES'])
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            curated.review(self.plan, lambda _: next(answer))
        text = output.getvalue()
        for term in ['Same', '2024-03-10', '2024-03-11', '主题词「LZ」', 'LZ hug', 'LZ job', '原文']:
            self.assertIn(term, text)
        self.assertIn('LZ hug', (self.out/'_data/c_chatgpt_a.js').read_text('utf8'))
        plan = curated.preview(self.archive, self.out, None, None)
        self.assertEqual(plan['excluded'], {'b'})
        self.assertFalse(plan['candidates'])
        for confirm in ['cancel', 'YES']:
            answer = iter(['U', '1', '', confirm])
            curated.review(plan, lambda _: next(answer))
            after = curated.preview(self.archive, self.out, None, None)
            self.assertEqual('b' in after['candidates'], confirm == 'YES')
        self.assertFalse((self.out/'_data/c_chatgpt_b.js').exists())
