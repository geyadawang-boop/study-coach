"""Synthetic CLI regressions. Never opens a real learning library."""
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
ROOT = Path(__file__).resolve().parent
ENV = dict(os.environ, PYTHONUTF8='1', STUDY_COACH_TZ='UTC')
for _scope_key in ('CODEX_THREAD_ID','STUDY_COACH_CHAT_ID'): ENV.pop(_scope_key,None)

class IntegrationTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(self.tmp.name)
        self.kb = self.base / 'kb'
        self.write('cards', [{'id': 'CARD-0001', 'type': '定义', 'title': '旧标题', 'method': '答案', 'status': 'verified'}])

    def write(self, name, rows):
        path = self.kb / 'records' / (name + '.jsonl')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(''.join((json.dumps(row, ensure_ascii=False) + '\n' for row in rows)), encoding='utf-8')

    def run_cli(self, script, *args, code=0, json_output=True, env=None):
        proc = subprocess.run([sys.executable, str(ROOT / script), *map(str, args)], capture_output=True, text=True, encoding='utf-8', env=env or ENV)
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        return json.loads(proc.stdout) if json_output else proc.stdout

    def review(self, *args, **kwargs):
        return self.run_cli('review_schedule.py', '--kb', self.kb, *args, '--json', **kwargs)

    def test_fsrs_replay_and_legacy_due(self):
        if not importlib.util.find_spec('fsrs'):
            self.skipTest('FSRS optional dependency not installed')
        first = self.review('--engine', 'fsrs', '--grade', 'CARD-0001:4', '--record', '--at', '2026-11-08T20:00:00Z')
        due = first['recorded'][0]['due_at']
        for _ in range(6):
            replay = self.review('--engine', 'fsrs', '--at', '2026-11-09')
            self.assertEqual(replay['cards'][0]['due'], due)
        rows = [dict(first['recorded'][0], due='2026-12-20')]
        rows[0].pop('due_at')
        self.write('reviews', rows)
        for engine in ('fsrs', 'ladder'):
            self.assertEqual(self.review('--engine', engine, '--at', '2026-11-09')['cards'][0]['due_date'], '2026-12-20')
        self.write('reviews', [{'id': 'REV-0001', 'card_id': 'CARD-0001', 'rating': 1, 'ts': '2026-11-08T20:00:00Z', 'due': '2026-11-08'}])
        replay = self.review('--engine', 'fsrs', '--at', '2026-11-09')
        self.assertGreaterEqual(replay['cards'][0]['due'], '2026-11-08T20:00')

    def test_shared_order_and_cutoff(self):
        for at, rating in [('2026-11-08T09:00:00+08:00', 4), ('2026-11-08T02:00:00Z', 1)]:
            self.review('--engine', 'ladder', '--grade', f'CARD-0001:{rating}', '--record', '--at', at)
        path = self.kb / 'records/reviews.jsonl'
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        future = dict(rows[-1], id='REV-0003', ts='2026-12-01T00:00:00Z', due='2026-12-20')
        self.write('reviews', [rows[1], rows[0], future])
        self.assertEqual(self.review('--engine', 'ladder', '--at', '2026-11-10')['cards'][0]['due_date'], '2026-11-09')
        report = self.run_cli('weekly_report.py', '--kb', self.kb, '--end', '2026-11-10', '--json')
        self.assertEqual(report['reviews']['due_count'], 1)
        digest = self.run_cli('session_digest.py', '--kb', self.kb, '--at', '2026-11-10', '--json')
        self.assertIn('到期 1 张', digest['digest'])
        self.review('--engine', 'ladder', *['--at', '2026-11-10'], code=2, json_output=False, env=dict(ENV, STUDY_COACH_TZ='Not/AZone'))

    def test_obsidian_preserves_state_and_conflicts(self):
        import export_cards

        def export(**kw):
            return self.run_cli('export_cards.py', '--kb', self.kb, '--json', **kw)
        export()
        note = next((self.kb / 'notes/cards').glob('*.md'))
        text = note.read_text(encoding='utf-8')
        self.assertIn('?\n**方法**', text)
        sr = '<!--SR:!2026-12-07,7,250-->'
        note.write_text(text.replace('\n\n#review', '\n' + sr + '\n\n#review') + '\n手写内容\n', encoding='utf-8')
        self.write('cards', [{'id': 'CARD-0001', 'title': '新标题', 'method': '新答案'}])
        export()
        changed = note.read_text(encoding='utf-8')
        self.assertIn(sr, changed)
        self.assertIn('手写内容', changed)
        self.assertIn('新答案', changed)
        self.assertIn('title: 新标题', changed)
        export()
        self.assertEqual(changed, note.read_text(encoding='utf-8'))
        note.write_text(changed.replace('title: 新标题', 'title: 手写标题'), encoding='utf-8')
        before = note.read_bytes()
        self.assertTrue(export(code=1)['conflicts'])
        self.assertEqual(before, note.read_bytes())
        note.write_text(changed.replace('新答案', '区内手写'), encoding='utf-8')
        before = note.read_bytes()
        self.assertTrue(export(code=1)['conflicts'])
        self.assertEqual(before, note.read_bytes())
        card = {'id': 'CARD-0001', 'title': '新标题', 'method': '新答案'}
        legacy = export_cards.build_note(card, '2026-01-01', legacy=True)
        note.write_text(legacy.replace('\n\n#review', '\n' + sr + '\n\n#review'), encoding='utf-8')
        export()
        self.assertIn(sr, note.read_text(encoding='utf-8'))
        note.write_text(legacy + '\n用户补充', encoding='utf-8')
        before = note.read_bytes()
        self.assertTrue(export(code=1)['conflicts'])
        self.assertEqual(before, note.read_bytes())
        note.write_text(changed.replace('study-coach:card:end', 'broken'), encoding='utf-8')
        self.assertTrue(export(code=1)['conflicts'])
        dry = self.base / 'dry'
        self.run_cli('export_cards.py', '--kb', self.kb, '--out', dry, '--dry-run', '--json')
        self.assertFalse(dry.exists())

    def test_anki_identity(self):

        def export(kb=None, *args, **kw):
            return self.run_cli('export_anki.py', '--kb', kb or self.kb, *args, '--json', **kw)

        def guid(kb):
            return [line for line in (kb / 'views/anki-cards.tsv').read_text(encoding='utf-8').splitlines() if not line.startswith('#')][0].split('\t')[-1]
        export()
        first = guid(self.kb)
        identity = self.kb / '.study-coach/anki-identity.json'
        before = identity.stat().st_mtime_ns
        export(None, '--deck', 'different')
        self.assertEqual(first, guid(self.kb))
        self.assertEqual(before, identity.stat().st_mtime_ns)
        other = self.base / 'other'
        (other / 'records').mkdir(parents=True)
        (other / 'records/cards.jsonl').write_bytes((self.kb / 'records/cards.jsonl').read_bytes())
        export(other)
        self.assertNotEqual(first, guid(other))
        moved = self.base / 'moved'
        self.kb.rename(moved)
        self.kb = moved
        export()
        self.assertEqual(first, guid(moved))
        for bad in ({}, None, [], False, {'schema': 1, 'uuid': 'bad', 'mode': 'scoped'}):
            identity = moved / '.study-coach/anki-identity.json'
            identity.write_text(json.dumps(bad))
            export(code=2, json_output=False)
        identity.unlink()
        (moved / 'views/anki-cards.tsv').write_text('front\tback\ttag\tdeck\tBasic\tCARD-0001\n')
        report = export(None, '--out', moved / 'new.tsv')
        self.assertEqual(report['guidMode'], 'legacy')
        self.assertTrue(report['warnings'])
        report = export(None, '--guid-mode', 'scoped')
        self.assertEqual(report['guidMode'], 'scoped')
        self.assertTrue(report['warnings'])
        dry = self.base / 'dry'
        (dry / 'records').mkdir(parents=True)
        export(dry, '--dry-run')
        self.assertFalse((dry / '.study-coach').exists())

    def test_anki_concurrent_first_export(self):
        commands = []
        for index in range(6):
            out = self.kb / f'export-{index}.tsv'
            commands.append((out, subprocess.Popen([sys.executable, str(ROOT / 'export_anki.py'), '--kb', str(self.kb), '--out', str(out), '--json'], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8', env=ENV)))
        guids = set()
        for out, process in commands:
            stdout, stderr = process.communicate(timeout=30)
            self.assertEqual(process.returncode, 0, stdout + stderr)
            guids.add(out.read_text(encoding='utf-8').splitlines()[-1].split('\t')[-1])
        self.assertEqual(len(guids), 1)

    def test_snapshot_uses_same_latest_review(self):
        from datetime import date, timedelta
        day = date.today() - timedelta(days=2)
        self.write('reviews', [{'id': 'REV-0001', 'card_id': 'CARD-0001', 'ts': str(day) + 'T09:00:00+08:00', 'due': str(day + timedelta(days=16)), 'rating': 4}, {'id': 'REV-0002', 'card_id': 'CARD-0001', 'ts': str(day) + 'T02:00:00Z', 'due': str(day + timedelta(days=1)), 'rating': 1}, {'id': 'REV-0003', 'card_id': 'CARD-0001', 'ts': str(day + timedelta(days=30)) + 'T02:00:00Z', 'due': str(day + timedelta(days=40)), 'rating': 4}])
        self.run_cli('kb_view.py', '--kb', self.kb, json_output=False)
        snapshot = (self.kb / 'views/学情快照.md').read_text(encoding='utf-8')
        self.assertIn('到期未复习：1', snapshot)

    def test_limits(self):
        if not importlib.util.find_spec('sympy'):
            self.skipTest('SymPy optional dependency not installed')
        for expr, target, point, code, verdict in [('Abs(x)/x', '1', '0', 2, 'FAIL'), ('sin(x)/x', '1', '0', 0, 'LIMIT'), ('1/x', '0', 'oo', 0, 'LIMIT'), ('1/x', '0', '-oo', 0, 'LIMIT'), ('exp(x)', '0', 'oo', 2, 'FAIL'), ('exp(x)', '0', '-oo', 0, 'LIMIT')]:
            result = self.run_cli('step_check.py', '--steps', expr, target, '--var', 'x', '--limit-at=' + point, '--json', code=code)
            self.assertEqual(result['steps'][0]['verdict'], verdict)

    def test_constant_verification_and_expected_symbols(self):
        if not importlib.util.find_spec('sympy'):
            self.skipTest('SymPy optional dependency not installed')
        for steps,code,summary in [(['2+2','5'],2,'FAIL'),(['sqrt(2)','1'],2,'FAIL'),(['nan','0'],1,'UNKNOWN'),(['oo','oo'],1,'UNKNOWN')]:
            result=self.run_cli('step_check.py','--steps',*steps,'--json',code=code)
            self.assertEqual(result['summary'],summary)
        result=self.run_cli('step_check.py','--steps','2','--expect','2+x','--json',code=2)
        self.assertEqual(result['var'],'x')
        self.assertEqual(result['summary'],'FAIL')

    def test_paper_points_and_markdown(self):
        path = self.base / 'questions.jsonl'
        row = {'paper': 'P', 'no': '1', 'type': '计算', 'points': 10, 'conf': 1, 'concepts': ['A', 'A', 'B'], 'difficulty': '易', 'solution_skeleton': ['计算']}
        path.write_text(json.dumps(row), encoding='utf-8')
        report = self.run_cli('paper_report.py', path, '--json')
        self.assertEqual(report['concepts']['A']['points'], 5)
        self.assertEqual(report['concepts']['B']['points'], 5)
        row.update(concepts=['|x|'], textbook_ref='章\n节|1', difficulty='易|难', type='计算|题')
        path.write_text(json.dumps(row), encoding='utf-8')
        md = self.run_cli('mock_paper.py', path, json_output=False)
        lines = [line for line in md.splitlines() if line.startswith('| ') and '章' in line]
        self.assertEqual(len(lines), 1)
        self.assertEqual(len(re.split('(?<!\\\\)\\|', lines[0])) - 2, 8)
if __name__ == '__main__':
    unittest.main()
