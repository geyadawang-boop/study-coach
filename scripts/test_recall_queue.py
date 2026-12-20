"""Read-only, front-only recall queues on synthetic learning libraries."""
import importlib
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
        self.kb=Path(self.temp.name)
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

if __name__=='__main__':unittest.main()
