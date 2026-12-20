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
        import record_time
        self.zone_patch=patch.object(record_time,'_ZONE',timezone.utc)
        self.zone_patch.start();self.addCleanup(self.zone_patch.stop)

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


    def test_default_has_no_daily_cap_and_round_limits_remain_ten_two(self):
        import review_queue
        cards=[self.card(n) for n in range(1,16)]
        result=review_queue.build_queue(cards,[],self.at)
        self.assertEqual(result['limit'],10)
        self.assertEqual(result['new_limit'],2)
        self.assertEqual(len(result['items']),2)
        self.assertIsNone(result['daily']['limit'])
        self.assertIsNone(result['daily']['new_limit'])
        self.assertIsNone(result['daily']['remaining'])
        self.assertEqual(result['counts']['daily_deferred_new'],0)
        self.assertEqual(result['counts']['round_remaining_new'],13)

    def test_daily_deferral_and_round_remainder_are_disjoint(self):
        import review_queue
        cards=[self.card(n) for n in range(1,9)]
        rows=[self.review(n,ts='2026-12-19T09:00:00Z') for n in range(1,6)]
        result=review_queue.build_queue(cards,rows,self.at,limit=2,new_limit=2,daily_limit=4,daily_new_limit=2)
        counts=result['counts']
        self.assertEqual(counts['daily_deferred_due'],1)
        self.assertEqual(counts['round_remaining_due'],2)
        self.assertEqual(counts['daily_deferred_new'],3)
        self.assertEqual(counts['round_remaining_new'],0)
        for kind in ('due','new'):
            self.assertEqual(counts['remaining_'+kind],counts['daily_deferred_'+kind]+counts['round_remaining_'+kind])

    def test_local_midnight_and_legacy_date_are_in_configured_zone(self):
        import record_time,review_queue
        rows=[self.review(1,ts='2026-12-20'),self.review(2,ts='2026-12-20T09:00:00Z')]
        with patch.object(record_time,'_ZONE',timezone(timedelta(hours=-10))):
            early=review_queue.build_queue([self.card(1),self.card(2)],rows,datetime(2026,12,20,12,tzinfo=timezone.utc),daily_limit=2)
            late=review_queue.build_queue([self.card(1),self.card(2)],rows,datetime(2026,12,20,20,tzinfo=timezone.utc),daily_limit=2)
        self.assertEqual(early['daily']['day'],'2026-12-20')
        self.assertEqual(early['daily']['used'],0)
        self.assertEqual(late['daily']['used'],1)
        self.assertEqual(late['daily']['new_used'],1)

    def test_retiring_or_replacing_a_card_does_not_refund_scored_work(self):
        import review_queue
        cards=[dict(self.card(1),status='retired'),dict(self.card(2),supersedes='CARD-0003'),self.card(3),self.card(4)]
        result=review_queue.build_queue(cards,[self.review(1),self.review(3)],self.at,daily_limit=2,daily_new_limit=2)
        self.assertEqual(result['daily']['used'],2)
        self.assertEqual(result['daily']['new_used'],2)
        self.assertEqual(result['items'],[])

    def test_invalid_identifiers_ratings_and_future_events_do_not_consume(self):
        import review_queue
        rows=[self.review(1,card_id=''),self.review(1,card_id={'id':'CARD-0001'}),self.review(1,card_id='not-a-card'),self.review(1,rating=True),self.review(1,rating=0),self.review(1,ts='2026-12-21T00:00:00Z')]
        result=review_queue.build_queue([self.card(2)],rows,self.at,daily_limit=1,daily_new_limit=1)
        self.assertEqual(result['daily']['used'],0)
        self.assertEqual(result['daily']['new_used'],0)
        self.assertEqual(len(result['items']),1)

    def test_recorded_rating_consumes_next_round_but_preview_does_not(self):
        self.write('cards',[self.card(1),self.card(2)]);self.write('reviews',[])
        args=['--queue','--daily-limit','1','--daily-new-limit','1','--at','2026-12-20T12:00:00Z','--json']
        self.assertEqual(len(json.loads(self.call(*args).stdout)['items']),1)
        self.assertEqual(len(json.loads(self.call(*args).stdout)['items']),1)
        grade=self.call('--grade','CARD-0001:3','--record','--engine','ladder','--at','2026-12-20T11:00:00Z','--json')
        self.assertEqual(grade.returncode,0,grade.stderr)
        next_round=json.loads(self.call(*args).stdout)
        self.assertEqual(next_round['daily']['used'],1)
        self.assertEqual(next_round['items'],[])
        tomorrow=self.call('--queue','--daily-limit','1','--daily-new-limit','1','--at','2026-12-21T12:00:00Z','--json')
        self.assertEqual(json.loads(tomorrow.stdout)['daily']['used'],0)


    def test_orphan_review_ids_do_not_block_existing_library_cards(self):
        import review_queue
        for card_id in ('oops','CARD-9900'):
            with self.subTest(card_id=card_id):
                result=review_queue.build_queue([self.card(1),self.card(2)],[self.review(1,card_id=card_id)],self.at,daily_limit=1,daily_new_limit=1)
                self.assertEqual(result['daily']['used'],0)
                self.assertEqual(result['daily']['new_used'],0)
                self.assertEqual(len(result['items']),1)


    def test_daily_usage_is_scoped_to_the_selected_conversation_library(self):
        import kb_location as location,review_schedule
        base=self.kb;home=base/'profile';home.mkdir()
        original=location.temporary_parts
        def parts(path):return path.relative_to(base).parts if path.is_relative_to(base) else original(path)
        with patch.object(location.Path,'home',return_value=home),patch.object(location,'temporary_roots',return_value=[base/'system-temp']),patch.object(location,'temporary_parts',side_effect=parts):
            for scope in ('A','B'):
                library=base/scope
                location.select_library(str(library),create=True,chat_id=scope)
                (library/'records/cards.jsonl').write_text(json.dumps(self.card(1)),encoding='utf-8')
            (base/'A/records/reviews.jsonl').write_text(json.dumps(self.review(1)),encoding='utf-8')
            before={p:p.read_bytes() for p in base.rglob('*') if p.is_file()}
            for scope,used in [('A',1),('B',0)]:
                out,err=io.StringIO(),io.StringIO()
                args=['review_schedule','--queue','--chat-id',scope,'--daily-limit','1','--daily-new-limit','1','--at',self.at.isoformat(),'--json']
                with patch.object(sys,'argv',args),contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):code=review_schedule.main()
                self.assertEqual(code,0,err.getvalue())
                data=json.loads(out.getvalue())
                self.assertEqual(data['daily']['used'],used)
                self.assertEqual(len(data['items']),1-used)
                self.assertNotIn('SECRET',out.getvalue())
            self.assertEqual(before,{p:p.read_bytes() for p in base.rglob('*') if p.is_file()})

if __name__=='__main__':unittest.main()
