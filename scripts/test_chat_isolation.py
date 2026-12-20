"""Per-conversation selection: synthetic profile, no real user state."""
import contextlib
import io
import json
import os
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

if __name__=='__main__':unittest.main()
