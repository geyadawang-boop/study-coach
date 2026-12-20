"""Per-conversation selection: synthetic profile, no real user state."""
import contextlib
import io
import json
import os
import importlib
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import kb_location as location


class ChatIsolationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='study-coach-chat-')
        self.addCleanup(self.temp.cleanup)
        self.base=Path(self.temp.name).resolve()
        self.home=self.base/'profile'
        self.home.mkdir()
        self.a=self.base/'math A'
        self.b=self.base/'math B'
        self.home_patch=patch.object(location.Path,'home',return_value=self.home)
        self.home_patch.start();self.addCleanup(self.home_patch.stop)
        self.roots_patch=patch.object(location,'temporary_roots',return_value=[self.base/'system-temp'])
        self.roots_patch.start();self.addCleanup(self.roots_patch.stop)
        original=location.temporary_parts
        def parts(path):
            try:return path.relative_to(self.base).parts
            except ValueError:return original(path)
        self.parts_patch=patch.object(location,'temporary_parts',side_effect=parts)
        self.parts_patch.start();self.addCleanup(self.parts_patch.stop)
        self.environment=patch.dict(os.environ,{},clear=False)
        self.environment.start();self.addCleanup(self.environment.stop)
        for key in ('CODEX_THREAD_ID','STUDY_COACH_CHAT_ID'):os.environ.pop(key,None)

    def legacy_config(self):
        self.a.mkdir()
        (self.a/'records').mkdir()
        (self.a/'records/cards.jsonl').write_text('{"id":"CARD-0001"}\n',encoding='utf-8')
        config=self.home/'.config/study-coach/location.json'
        config.parent.mkdir(parents=True)
        config.write_text(json.dumps({'schema':1,'kind':'study-coach-library-selection','kb':str(self.a),
                                    'identity':location._identity(self.a),'selected_at':'2026-12-20T00:00:00+00:00'}),encoding='utf-8')
        return config

    def test_new_chat_never_reads_legacy_global_selection(self):
        legacy=self.legacy_config()
        before=legacy.read_bytes()
        self.assertEqual(location.snapshot()['state'],'chat_required')
        state=location.snapshot(chat_id='new conversation')
        self.assertEqual(state['state'],'selection_required')
        self.assertIsNone(state['kb'])
        self.assertNotIn(str(self.a),json.dumps(state))
        self.assertEqual(legacy.read_bytes(),before)

    def test_same_cwd_subject_and_title_do_not_share_selection(self):
        location.select_library(str(self.a),create=True,chat_id='conversation A')
        location.select_library(str(self.b),create=True,chat_id='conversation B')
        self.assertEqual(location.resolve_library(chat_id='conversation A'),self.a)
        self.assertEqual(location.resolve_library(chat_id='conversation B'),self.b)
        self.assertIsNone(location.snapshot(chat_id='conversation C')['kb'])
        second=self.base/'new subject A'
        location.select_library(str(second),create=True,chat_id='conversation A')
        self.assertEqual(location.resolve_library(chat_id='conversation B'),self.b)

    def test_suggestions_and_private_config_names_are_scoped(self):
        first=location.snapshot(chat_id='title / alpha ?')
        second=location.snapshot(chat_id='title \\ alpha ?')
        self.assertNotEqual(first['config'],second['config'])
        self.assertNotEqual(first['suggested_kb'],second['suggested_kb'])
        self.assertNotIn('title',first['config'])
        self.assertFalse((self.home/'.config').exists())

    def test_shared_or_overlapping_library_requires_explicit_action(self):
        location.select_library(str(self.a),create=True,chat_id='A')
        with self.assertRaises(location.LocationError):
            location.select_library(str(self.a),chat_id='B')
        with self.assertRaises(location.LocationError):
            location.select_library(str(self.a/'nested'),create=True,chat_id='B',share=True)
        location.select_library(str(self.a),chat_id='B',share=True)
        self.assertEqual(location.resolve_library(chat_id='B'),self.a)

    def test_explicit_kb_cannot_override_a_supplied_conversation(self):
        location.select_library(str(self.a),create=True,chat_id='A')
        with self.assertRaises(location.LocationError):location.selected_or_explicit(str(self.b),chat_id='A')
        with self.assertRaises(location.LocationError):location.selected_or_explicit(str(self.a),chat_id='B')
        self.assertEqual(location.selected_or_explicit(str(self.b)),self.b)

    def test_no_host_id_has_an_actual_reusable_context_key_workflow(self):
        before=set(self.base.rglob('*'))
        out=io.StringIO()
        with contextlib.redirect_stdout(out):code=location.main(['new-chat','--json'])
        self.assertEqual(code,0)
        key=json.loads(out.getvalue())['chat_id']
        self.assertGreaterEqual(len(key),24)
        self.assertEqual(set(self.base.rglob('*')),before)
        location.select_library(str(self.a),create=True,chat_id=key)
        self.assertEqual(location.resolve_library(chat_id=key),self.a)
        self.assertEqual(location.snapshot()['state'],'chat_required')


    def invoke(self,module,args):
        out,err=io.StringIO(),io.StringIO()
        with patch.object(sys,'argv',[module.__name__,*args]),contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
            code=module.main()
        return code,out.getvalue(),err.getvalue()

    def test_normal_read_write_entrypoints_reject_stale_kb_and_output(self):
        location.select_library(str(self.a),create=True,chat_id='A')
        location.select_library(str(self.b),create=True,chat_id='B')
        (self.b/'progress.md').write_text('PRIVATE OTHER DIALOGUE',encoding='utf-8')
        for name in ('session_digest','review_schedule','export_cards','export_anki','kb_view','export_book','weekly_report','structure_map','cheatsheet'):
            with self.subTest(tool=name):
                module=importlib.import_module(name)
                code,out,err=self.invoke(module,['--chat-id','A','--kb',str(self.b)])
                self.assertEqual(code,2,(name,out,err))
                self.assertNotIn(str(self.b),out+err)
                self.assertNotIn('PRIVATE',out+err)
        for name,option,target in [('export_cards','--out',self.b/'notes/cards'),('export_anki','--out',self.b/'views/new.tsv'),
                                    ('export_book','--out',self.b/'views/new.md'),('cheatsheet','--outdir',self.b/'views'),
                                    ('weekly_report','--out',self.b/'views/week.md'),('structure_map','--out',self.b/'views/map.md')]:
            code,out,err=self.invoke(importlib.import_module(name),['--chat-id','A','--kb',str(self.a),option,str(target)])
            self.assertEqual(code,2,(name,out,err))
            self.assertNotIn(str(self.b),out+err)
        self.assertEqual(list((self.b/'views').iterdir()),[])

    def test_index_checks_database_scope_and_default_is_inside_library(self):
        import kb_index
        location.select_library(str(self.a),create=True,chat_id='A')
        code,out,err=self.invoke(kb_index,['search',str(self.b/'index.db'),'private query','--chat-id','A'])
        self.assertEqual(code,2)
        self.assertNotIn(str(self.b),out+err)
        code,out,err=self.invoke(kb_index,['build',str(self.a),'--chat-id','A'])
        self.assertEqual(code,0,err)
        self.assertTrue((self.a/'.index/index.db').is_file())

    def test_legacy_adoption_is_explicit_and_identity_checked(self):
        legacy=self.legacy_config();before=legacy.read_bytes()
        with self.assertRaises(location.LocationError):location.adopt_legacy('new',confirm=False)
        location.adopt_legacy('new',confirm=True)
        self.assertEqual(legacy.read_bytes(),before)
        self.assertEqual(location.resolve_library(chat_id='new'),self.a)
        self.a.rename(self.base/'old A')
        self.a.mkdir()
        (self.a/'records').mkdir()
        (self.a/'records/cards.jsonl').touch()
        with self.assertRaises(location.LocationError):location.adopt_legacy('second',confirm=True)
        self.assertIsNone(location.snapshot(chat_id='second')['kb'])

    def test_status_checks_identity_before_inspecting_replaced_library(self):
        location.select_library(str(self.a),create=True,chat_id='A')
        self.a.rename(self.base/'old A');self.a.mkdir()
        with patch.object(location,'inspect_scoped_library',side_effect=AssertionError('must not inspect replacement')):
            self.assertEqual(location.snapshot(chat_id='A')['code'],'library_replaced')

    def test_external_record_link_is_rejected_without_reading_other_chat(self):
        location.select_library(str(self.a),create=True,chat_id='A')
        location.select_library(str(self.b),create=True,chat_id='B')
        record=self.a/'records/cards.jsonl';record.unlink()
        try:record.symlink_to(self.b/'records/cards.jsonl')
        except OSError:self.skipTest('file symlinks unavailable')
        with self.assertRaises(location.LocationError):location.selected_or_explicit(str(self.a),chat_id='A')

    def child_command(self,*args,crash=False):
        root=Path(__file__).resolve().parent
        script=r"""
import os,sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import kb_location as l
base=Path(sys.argv[2]);home=base/'profile'
os.environ['USERPROFILE']=str(home);os.environ['HOME']=str(home)
for k in ('STUDY_COACH_CHAT_ID','CODEX_THREAD_ID'):os.environ.pop(k,None)
l.temporary_roots=lambda:[base/'system-temp']
l.temporary_parts=lambda p:p.relative_to(base).parts if p.is_relative_to(base) else p.parts
if sys.argv[3]=='crash':
 with l.selection_lock(home/'.config/study-coach/chats'):os._exit(17)
raise SystemExit(l.main(sys.argv[4:]))
"""
        return [sys.executable,'-c',script,str(root),str(self.base),'crash' if crash else 'main',*args]

    def test_concurrent_processes_cannot_silently_claim_the_same_library(self):
        processes=[subprocess.Popen(self.child_command('select',str(self.a),'--create','--chat-id',scope,'--json'),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8') for scope in ('A','B')]
        results=[(process,process.communicate(timeout=20)) for process in processes]
        self.assertEqual(sorted(process.returncode for process,_ in results),[0,2])
        for process,(out,err) in results:
            data=json.loads(out)
            self.assertIn(data.get('code','ready'),('ready','library_in_use'))
        selected=[location.snapshot(chat_id=scope)['kb'] for scope in ('A','B')]
        self.assertEqual(selected.count(str(self.a)),1)

    def test_abrupt_process_exit_releases_selection_lock(self):
        run=subprocess.run(self.child_command(crash=True),capture_output=True,timeout=10)
        self.assertEqual(run.returncode,17)
        location.select_library(str(self.a),create=True,chat_id='A')
        self.assertEqual(location.resolve_library(chat_id='A'),self.a)

    def test_scope_id_precedence_and_no_raw_id_in_persistent_metadata(self):
        with patch.dict(os.environ,{'CODEX_THREAD_ID':'host-thread','STUDY_COACH_CHAT_ID':'explicit-env'}):
            self.assertEqual(location.chat_scope(),location.chat_scope('explicit-env'))
            self.assertNotEqual(location.chat_scope(),location.chat_scope('explicit-argument'))
        raw='private title / same subject / same cwd'
        location.select_library(str(self.a),create=True,chat_id=raw)
        state=location.snapshot(chat_id=raw)
        self.assertNotIn(raw,Path(state['config']).read_text(encoding='utf-8'))
        self.assertRegex(Path(state['config']).name,r'^chat-[0-9a-f]{64}\.json$')


    def test_stats_and_book_alignment_check_input_and_export_paths(self):
        location.select_library(str(self.a),create=True,chat_id='A')
        location.select_library(str(self.b),create=True,chat_id='B')
        for name,arguments in [('kb_stats',[str(self.b/'records/confusions.jsonl')]),('book_align',[str(self.b/'.index/index.db')])]:
            code,out,err=self.invoke(importlib.import_module(name),[*arguments,'--chat-id','A'])
            self.assertEqual(code,2,(name,out,err))
            self.assertNotIn(str(self.b),out+err)
        for name,args in [('kb_stats',[str(self.a/'records/confusions.jsonl'),'--output',str(self.b/'views/report.md')]),
                          ('book_align',[str(self.a/'.index/index.db'),'--out',str(self.b/'views/report.md')])]:
            code,out,err=self.invoke(importlib.import_module(name),[*args,'--chat-id','A'])
            self.assertEqual(code,2,(name,out,err))

    def test_deep_markdown_links_and_anki_identity_cannot_cross_libraries(self):
        location.select_library(str(self.a),create=True,chat_id='A')
        location.select_library(str(self.b),create=True,chat_id='B')
        (self.a/'notes/deep').mkdir()
        source=self.b/'notes/private.md';source.write_text('PRIVATE OTHER CHAT',encoding='utf-8')
        link=self.a/'notes/deep/linked.md'
        try:link.symlink_to(source)
        except OSError:self.skipTest('file symlinks unavailable')
        for name,args in [('kb_index',['build',str(self.a)]),('kb_view',['--kb',str(self.a)])]:
            code,out,err=self.invoke(importlib.import_module(name),[*args,'--chat-id','A'])
            self.assertEqual(code,2,(name,out,err))
            self.assertNotIn('PRIVATE OTHER CHAT',out+err)
        link.unlink()
        metadata=self.a/'.study-coach';metadata.mkdir()
        (metadata/'anki-identity.json').symlink_to(source)
        code,out,err=self.invoke(importlib.import_module('export_anki'),['--kb',str(self.a),'--chat-id','A'])
        self.assertEqual(code,2)
        self.assertFalse((self.a/'views/anki-cards.tsv').exists())


    def test_alternating_same_card_id_reviews_and_digests_remain_separate(self):
        import review_schedule,session_digest
        for kb,scope in [(self.a,'A'),(self.b,'B')]:
            location.select_library(str(kb),create=True,chat_id=scope)
            (kb/'records/cards.jsonl').write_text(json.dumps({'id':'CARD-0001','title':'same title','method':'same method','status':'verified'}),encoding='utf-8')
            (kb/'progress.md').write_text(scope+'_PRIVATE_PROGRESS',encoding='utf-8')
        for minute,(scope,rating) in enumerate([('A',1),('B',4),('A',2),('B',3)]):
            code,out,err=self.invoke(review_schedule,['--chat-id',scope,'--grade',f'CARD-0001:{rating}','--record','--engine','ladder','--at',f'2026-12-20T10:{minute:02d}:00+00:00','--json'])
            self.assertEqual(code,0,err)
        for kb,scope,ratings,other in [(self.a,'A',[1,2],'B'),(self.b,'B',[4,3],'A')]:
            self.assertEqual([json.loads(line)['rating'] for line in (kb/'records/reviews.jsonl').read_text(encoding='utf-8').splitlines()],ratings)
            code,out,err=self.invoke(session_digest,['--chat-id',scope,'--json'])
            self.assertEqual(code,0,err)
            self.assertIn(scope+'_PRIVATE_PROGRESS',out)
            self.assertNotIn(other+'_PRIVATE_PROGRESS',out)

    def test_independent_processes_preserve_each_chat_selection(self):
        processes=[subprocess.Popen(self.child_command('select',str(kb),'--create','--chat-id',scope,'--json'),stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8') for scope,kb in [('A',self.a),('B',self.b)]]
        for process in processes:
            out,err=process.communicate(timeout=20)
            self.assertEqual(process.returncode,0,(out,err))
        self.assertEqual(location.resolve_library(chat_id='A'),self.a)
        self.assertEqual(location.resolve_library(chat_id='B'),self.b)

    def test_new_chat_key_never_starts_with_an_option_dash(self):
        out=io.StringIO()
        with patch.object(location.secrets,'token_urlsafe',return_value='-leading-token'),contextlib.redirect_stdout(out):
            self.assertEqual(location.main(['new-chat','--json']),0)
        self.assertTrue(json.loads(out.getvalue())['chat_id'].startswith('chat_'))

if __name__=='__main__':unittest.main()
