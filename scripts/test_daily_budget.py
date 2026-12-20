"""Daily recall allowances are recomputed from synthetic review history only."""
import contextlib
from datetime import datetime, timedelta, timezone
import importlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parent
ENV=dict(os.environ,PYTHONUTF8='1',STUDY_COACH_TZ='UTC')
for key in ('CODEX_THREAD_ID','STUDY_COACH_CHAT_ID'):ENV.pop(key,None)

class DailyBudgetTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='study-coach-daily-')
        self.addCleanup(self.temp.cleanup)
        self.kb=Path(self.temp.name).resolve()
        (self.kb/'records').mkdir()
        self.at=datetime(2026,12,20,12,tzinfo=timezone.utc)

    def card(self,n):return {'id':f'CARD-{n:04d}','title':r'$\pi$','type':'定义','status':'verified','method':'SECRET ANSWER'}
    def review(self,n,**extra):return dict({'id':f'REV-{n:04d}','card_id':f'CARD-{n:04d}','rating':3,'ts':'2026-12-20T09:00:00Z','due_at':'2026-12-20T10:00:00Z'},**extra)
    def write(self,name,rows):(self.kb/'records'/f'{name}.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows),encoding='utf-8')
    def call(self,*args):return subprocess.run([sys.executable,str(ROOT/'review_schedule.py'),'--kb',str(self.kb),*args],capture_output=True,text=True,encoding='utf-8',env=ENV)

    def test_prior_rounds_and_repeated_grades_consume_total_but_one_new_per_card(self):
        import review_queue
        rows=[self.review(1),self.review(2),self.review(1,id='REV-0003',ts='2026-12-20T11:00:00Z')]
        result=review_queue.build_queue([self.card(n) for n in range(1,5)],rows,self.at,daily_limit=4,daily_new_limit=2)
        self.assertEqual(result['daily']['used'],3)
        self.assertEqual(result['daily']['new_used'],2)
        self.assertEqual(result['daily']['remaining'],1)
        self.assertEqual(result['daily']['new_remaining'],0)
        self.assertEqual(len(result['items']),1)
        self.assertEqual(result['items'][0]['kind'],'due')

    def test_card_filter_cannot_reset_full_library_usage(self):
        import review_queue
        result=review_queue.build_queue([self.card(1),self.card(2)],[self.review(1)],self.at,only=['CARD-0002'],daily_limit=1)
        self.assertEqual(result['items'],[])
        self.assertEqual(result['daily']['used'],1)
        self.assertEqual(result['counts']['daily_deferred_new'],1)

    def test_new_budget_full_still_allows_old_reviews(self):
        import review_queue
        rows=[self.review(1,ts='2026-12-19T09:00:00Z'),self.review(2)]
        result=review_queue.build_queue([self.card(n) for n in range(1,4)],rows,self.at,daily_limit=4,daily_new_limit=1)
        self.assertEqual([r['card_id'] for r in result['items']],['CARD-0001','CARD-0002'])
        self.assertEqual(result['daily']['new_used'],1)
        self.assertEqual(result['counts']['daily_deferred_new'],1)

    def test_local_day_first_review_cross_offset_order_and_future_rows(self):
        import record_time,review_queue
        rows=[self.review(2,ts='2026-12-20T01:30:00+08:00'),self.review(1,ts='2026-12-19T23:30:00-05:00'),
              self.review(1,id='REV-0003',ts='2026-12-18T00:00:00Z'),self.review(3,ts='2026-12-21T23:00:00Z'),
              self.review(4,rating=9),self.review(5,ts='broken')]
        with patch.object(record_time,'_ZONE',timezone.utc):
            result=review_queue.build_queue([self.card(n) for n in range(1,7)],rows,self.at,daily_limit=10,daily_new_limit=2)
            tomorrow=review_queue.build_queue([self.card(n) for n in range(1,7)],rows,self.at+timedelta(days=1),daily_limit=10,daily_new_limit=2)
        self.assertEqual(result['daily']['used'],1)
        self.assertEqual(result['daily']['new_used'],0)
        self.assertEqual(tomorrow['daily']['used'],0)
        self.assertEqual(tomorrow['daily']['remaining'],10)

    def test_cli_zero_limits_and_read_only_preview_do_not_consume(self):
        self.write('cards',[self.card(n) for n in (1,2)])
        self.write('reviews',[])
        before={p:p.read_bytes() for p in self.kb.rglob('*') if p.is_file()}
        args=['--queue','--daily-limit','0','--daily-new-limit','0','--at',self.at.isoformat(),'--json']
        first=self.call(*args);second=self.call(*args)
        self.assertEqual(first.returncode,0,first.stderr)
        self.assertEqual(first.stdout,second.stdout)
        data=json.loads(first.stdout)
        self.assertEqual(data['items'],[])
        self.assertEqual(data['daily']['used'],0)
        self.assertEqual(data['counts']['daily_deferred_new'],2)
        self.assertEqual(before,{p:p.read_bytes() for p in self.kb.rglob('*') if p.is_file()})

    def test_daily_options_reject_invalid_or_non_queue_grading(self):
        self.write('cards',[self.card(1)]);self.write('reviews',[])
        for args in (['--queue','--daily-limit','-1'],['--queue','--daily-new-limit','-1'],['--daily-limit','2'],['--grade','CARD-0001:3','--record','--daily-limit','2'],['--queue','--daily-limit','a']):
            self.assertEqual(self.call(*args).returncode,2)
        self.assertEqual((self.kb/'records/reviews.jsonl').read_bytes(),b'')

if __name__=='__main__':unittest.main()
