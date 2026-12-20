"""Read-only, front-only recall queues on synthetic learning libraries."""
import importlib
import contextlib
import io
from unittest.mock import patch
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parent
ENV=dict(os.environ,PYTHONUTF8='1',STUDY_COACH_TZ='UTC')
for key in ('CODEX_THREAD_ID','STUDY_COACH_CHAT_ID'):ENV.pop(key,None)

class RecallQueueTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='study-coach-recall-')
        self.addCleanup(self.temp.cleanup)
        self.kb=Path(self.temp.name).resolve()
        (self.kb/'records').mkdir()

    def write(self,name,rows):
        (self.kb/'records'/f'{name}.jsonl').write_text(''.join(json.dumps(row,ensure_ascii=False)+'\n' for row in rows),encoding='utf-8')

    def card(self,number,**extra):
        return dict({'id':f'CARD-{number:04d}','title':r'$\pi$','type':'定义','method':'SECRET ANSWER','steps':['SECRET STEP'],'boundary':'SECRET BOUNDARY','status':'verified'},**extra)

    def review(self,number,**extra):
        return dict({'id':f'REV-{number:04d}','card_id':f'CARD-{number:04d}','ts':'2026-12-19T09:00:00Z','rating':3,'due_at':'2026-12-20T09:00:00Z'},**extra)

    def call(self,*args):
        return subprocess.run([sys.executable,str(ROOT/'review_schedule.py'),'--kb',str(self.kb),*args],capture_output=True,text=True,encoding='utf-8',env=ENV)

    def test_due_first_limited_new_and_remaining_counts_without_spoilers(self):
        self.write('cards',[self.card(n) for n in (4,2,3,1)])
        self.write('reviews',[self.review(n) for n in (2,1)])
        before={p:p.read_bytes() for p in self.kb.rglob('*') if p.is_file()}
        run=self.call('--queue','--limit','3','--new-limit','1','--at','2026-12-20T10:00:00Z','--json')
        self.assertEqual(run.returncode,0,run.stderr)
        payload=json.loads(run.stdout)
        self.assertEqual([row['card_id'] for row in payload['items']],['CARD-0001','CARD-0002','CARD-0003'])
        self.assertEqual(payload['counts']['remaining_new'],1)
        self.assertNotIn('SECRET',run.stdout)
        self.assertTrue(all(set(row)<= {'card_id','kind','prompt','due_at'} for row in payload['items']))
        self.assertEqual(before,{p:p.read_bytes() for p in self.kb.rglob('*') if p.is_file()})

    def test_exact_due_time_timezone_retired_orphans_and_superseded_cards(self):
        from datetime import datetime
        queue=importlib.import_module('review_queue')
        cards=[self.card(1),self.card(2),self.card(3,status='retired'),self.card(4),self.card(5,supersedes='CARD-0004')]
        reviews=[self.review(1,due_at='2026-12-20T12:00:00+02:00'),self.review(2,due_at='2026-12-20T12:00:01+02:00'),self.review(3),self.review(4),self.review(99)]
        result=queue.build_queue(cards,reviews,datetime.fromisoformat('2026-12-20T10:00:00+00:00'),limit=10,new_limit=0)
        self.assertEqual([row['card_id'] for row in result['items']],['CARD-0001'])
        self.assertEqual(result['counts']['future'],1)

    def test_latest_valid_history_uses_timestamp_not_file_order(self):
        from datetime import datetime
        queue=importlib.import_module('review_queue')
        reviews=[self.review(1,ts='2026-12-20T09:00:00Z',due_at='2026-12-21T00:00:00Z'),self.review(1,id='REV-0002',ts='2026-12-19T09:00:00Z'),self.review(1,id='REV-0003',ts='2026-12-20T09:30:00Z',rating=9)]
        result=queue.build_queue([self.card(1)],reviews,datetime.fromisoformat('2026-12-20T10:00:00+00:00'),new_limit=0)
        self.assertEqual(result['items'],[])
        self.assertEqual(result['counts']['future'],1)

    def test_queue_rejects_grading_or_recording_without_writing(self):
        self.write('cards',[self.card(1)])
        self.write('reviews',[])
        before=(self.kb/'records/reviews.jsonl').read_bytes()
        for extra in (['--record'],['--grade','CARD-0001:3'],['--record','--grade','CARD-0001:3']):
            run=self.call('--queue',*extra,'--json')
            self.assertEqual(run.returncode,2)
        self.assertEqual((self.kb/'records/reviews.jsonl').read_bytes(),before)

    def test_digest_does_not_call_later_today_or_retired_due_now(self):
        self.write('cards',[self.card(1),self.card(2,status='retired')])
        self.write('reviews',[self.review(1,due_at='2026-12-20T18:00:00Z'),self.review(2)])
        run=subprocess.run([sys.executable,str(ROOT/'session_digest.py'),'--kb',str(self.kb),'--at','2026-12-20T10:00:00Z','--json'],capture_output=True,text=True,encoding='utf-8',env=ENV)
        self.assertEqual(run.returncode,0,run.stderr)
        self.assertIn('到期 0 张',json.loads(run.stdout)['digest'])


    def test_legacy_due_date_local_midnight_and_exact_due_priority(self):
        from datetime import datetime,timezone,timedelta
        import record_time,review_queue
        cards=[self.card(1),self.card(2)]
        reviews=[self.review(1,due_at=None,due='2026-12-21'),self.review(2,due_at='2026-12-21T01:00:00+08:00',due='2026-12-20')]
        with patch.object(record_time,'_ZONE',timezone(timedelta(hours=8))):
            before=review_queue.build_queue(cards,reviews,datetime.fromisoformat('2026-12-20T15:59:59+00:00'),new_limit=0)
            now=review_queue.build_queue(cards,reviews,datetime.fromisoformat('2026-12-20T16:00:00+00:00'),new_limit=0)
        self.assertEqual(before['items'],[])
        self.assertEqual([row['card_id'] for row in now['items']],['CARD-0001'])

    def test_limits_zero_new_disabled_and_deterministic_ties(self):
        from datetime import datetime,timezone
        import review_queue
        cards=[self.card(n) for n in (4,3,2,1)]
        reviews=[self.review(n) for n in (3,2,1)]
        at=datetime(2026,12,20,10,tzinfo=timezone.utc)
        first=review_queue.build_queue(cards,reviews,at,limit=2,new_limit=0)
        second=review_queue.build_queue(list(reversed(cards)),list(reversed(reviews)),at,limit=2,new_limit=0)
        self.assertEqual(first,second)
        self.assertEqual(first['counts']['remaining_due'],1)
        self.assertEqual(first['counts']['remaining_new'],1)
        self.assertEqual(review_queue.build_queue(cards,reviews,at,limit=0)['items'],[])
        for args in (['--queue','--limit','-1'],['--queue','--new-limit','-1'],['--limit','1']):
            self.assertEqual(self.call(*args).returncode,2)

    def test_undated_or_future_only_history_is_not_reintroduced_as_new(self):
        from datetime import datetime,timezone
        import review_queue
        reviews=[self.review(1,due_at='invalid',due='2026-12-01'),self.review(2,ts='2026-12-21T00:00:00Z'),self.review(3,rating=True)]
        result=review_queue.build_queue([self.card(n) for n in range(1,4)],reviews,datetime(2026,12,20,10,tzinfo=timezone.utc))
        self.assertEqual(result['items'],[])
        self.assertEqual(result['counts']['undated'],3)
        self.assertEqual(result['counts']['new'],0)

    def test_front_fields_are_latex_and_card_filter_cannot_revive_superseded(self):
        self.write('cards',[self.card(1),self.card(2,supersedes='CARD-0001'),self.card(3,title='SO₄²⁻ 与 π')])
        self.write('reviews',[])
        old=self.call('--queue','--card','CARD-0001','--json')
        self.assertEqual(json.loads(old.stdout)['items'],[])
        run=self.call('--queue','--card','CARD-0003','--json')
        result=json.loads(run.stdout)
        self.assertIn(r'$\pi$',result['items'][0]['prompt'])
        self.assertIn(r'\mathrm{SO}_{4}^{2-}',result['items'][0]['prompt'])
        self.assertNotIn('SECRET',run.stdout)

    def test_digest_counts_valid_local_history_without_same_day_future(self):
        self.write('cards',[self.card(1,status='retired')])
        self.write('reviews',[self.review(1,ts='2026-12-21T00:30:00+14:00'),self.review(1,id='REV-0002',ts='2026-12-20T12:00:00Z')])
        run=subprocess.run([sys.executable,str(ROOT/'session_digest.py'),'--kb',str(self.kb),'--at','2026-12-20T11:00:00Z','--json'],capture_output=True,text=True,encoding='utf-8',env=ENV)
        self.assertEqual(run.returncode,0,run.stderr)
        result=json.loads(run.stdout)
        self.assertEqual(result['reviewCount'],1)
        self.assertEqual(result['dueCount'],0)
        self.assertIn('复习 1 次；到期 0 张',result['digest'])
        self.assertNotIn('暂无复习记录',result['digest'])
        day=subprocess.run([sys.executable,str(ROOT/'session_digest.py'),'--kb',str(self.kb),'--at','2026-12-20','--json'],capture_output=True,text=True,encoding='utf-8',env=ENV)
        self.assertEqual(json.loads(day.stdout)['reviewCount'],2)

    def test_snapshot_and_health_share_effective_history_and_active_cards(self):
        import kb_view,kb_health,record_time
        from datetime import datetime,timezone
        cards=[self.card(1),self.card(2,status='retired'),self.card(3),self.card(4,supersedes='CARD-0003')]
        reviews=[self.review(1,due_at='2026-12-19T18:00:00Z'),self.review(1,id='REV-0008',ts='2026-12-20T09:00:00Z',rating=9,due_at='2026-12-21T00:00:00Z'),self.review(2),self.review(3),self.review(99)]
        class Clock(datetime):
            @classmethod
            def now(cls,tz=None):return datetime(2026,12,20,10,tzinfo=timezone.utc).astimezone(tz)
        with patch.object(kb_view,'datetime',Clock),patch.object(record_time,'_ZONE',timezone.utc):
            snapshot=kb_view.render_snapshot(cards,[],reviews,[],[],'fixed')
            self.assertIn('当前到期未复习：1',snapshot)
            self.write('cards',cards);self.write('reviews',reviews)
            report=kb_health.check(self.kb,'2026-12-20')
        overdue=[item for item in report.findings if item['code']=='review_overdue']
        self.assertEqual(len(overdue),1)
        self.assertIn('CARD-0001',overdue[0]['msg'])

    def test_existing_grading_keeps_invalid_history_diagnostics(self):
        self.write('cards',[self.card(1)])
        self.write('reviews',[self.review(1),self.review(1,id='REV-0002',rating=9),self.review(1,id='REV-0003',ts='invalid')])
        run=self.call('--engine','ladder','--at','2026-12-20T10:00:00Z','--json')
        self.assertEqual(run.returncode,0,run.stderr)
        warnings=json.loads(run.stdout)['warnings']
        self.assertTrue(any('REV-0002' in warning for warning in warnings))
        self.assertTrue(any('REV-0003' in warning for warning in warnings))


    def test_queue_uses_current_conversation_and_rejects_other_library(self):
        import kb_location as location,review_schedule
        base=self.kb
        home=base/'profile';home.mkdir()
        original=location.temporary_parts
        def parts(path):return path.relative_to(base).parts if path.is_relative_to(base) else original(path)
        with patch.object(location.Path,'home',return_value=home),patch.object(location,'temporary_roots',return_value=[base/'system-temp']),patch.object(location,'temporary_parts',side_effect=parts):
            for scope in ('A','B'):
                library=base/scope
                location.select_library(str(library),create=True,chat_id=scope)
                (library/'records/cards.jsonl').write_text(json.dumps(self.card(1,title=scope+'_PRIVATE_FRONT')),encoding='utf-8')
            for args,expected in [(['--chat-id','A','--queue','--json'],0),(['--chat-id','A','--kb',str(base/'B'),'--queue','--json'],2)]:
                out,err=io.StringIO(),io.StringIO()
                with patch.object(sys,'argv',['review_schedule',*args]),contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):code=review_schedule.main()
                self.assertEqual(code,expected,err.getvalue())
                self.assertNotIn('B_PRIVATE_FRONT',out.getvalue()+err.getvalue())
                if expected==0:self.assertIn('A_PRIVATE_FRONT',out.getvalue())

    def test_malformed_front_metadata_does_not_copy_nested_answer_objects(self):
        self.write('cards',[self.card(1,title={'answer':'SECRET TITLE'},type='步骤',signal=[{'method':'SECRET SIGNAL'},'$x$'])])
        self.write('reviews',[])
        run=self.call('--queue','--json')
        self.assertEqual(run.returncode,0,run.stderr)
        self.assertNotIn('SECRET',run.stdout)
        self.assertIn('$x$',json.loads(run.stdout)['items'][0]['prompt'])

if __name__=='__main__':unittest.main()
