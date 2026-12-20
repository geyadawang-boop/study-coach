"""Persistent KB selection regressions; all locations and configuration are synthetic."""
import contextlib
import importlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


class KBLocationTests(unittest.TestCase):
    def setUp(self):
        self.location=importlib.import_module('kb_location')
        self.scope_env=patch.dict(os.environ,{'STUDY_COACH_CHAT_ID':'location-regression'},clear=False)
        self.scope_env.start();self.addCleanup(self.scope_env.stop)
        self.tmp=tempfile.TemporaryDirectory(prefix='study-coach-location-')
        self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name).resolve()
        self.ephemeral=self.base/'system-temp'
        self.ephemeral.mkdir()
        self.config=self.base/'profile'/'config'/'location.json'
        self.kb=self.base/'persistent data'/'学习库'
        self.patch=patch.object(self.location,'temporary_roots',return_value=[self.ephemeral])
        self.patch.start()
        self.addCleanup(self.patch.stop)
        original_parts=self.location.temporary_parts
        def synthetic_parts(path):
            try:return path.relative_to(self.base).parts
            except ValueError:return original_parts(path)
        self.parts_patch=patch.object(self.location,'temporary_parts',side_effect=synthetic_parts)
        self.parts_patch.start()
        self.addCleanup(self.parts_patch.stop)

    def test_status_is_read_only_and_requires_a_choice(self):
        before=set(self.base.rglob('*'))
        result=self.location.snapshot(self.config)
        self.assertEqual(result['state'],'selection_required')
        self.assertIsNone(result['kb'])
        self.assertEqual(set(self.base.rglob('*')),before)
        with self.assertRaises(self.location.LocationError):
            self.location.resolve_library(self.config)

    def test_create_empty_library_and_remember_across_cwd(self):
        self.location.select_library(str(self.kb),self.config,create=True)
        self.assertEqual(self.location.resolve_library(self.config),self.kb)
        self.assertEqual((self.kb/'records/cards.jsonl').read_bytes(),b'')
        self.assertFalse(list((self.kb/'notes').iterdir()))
        saved=json.loads(self.config.read_text(encoding='utf-8'))
        self.assertEqual(saved['kb'],str(self.kb))
        cwd=Path.cwd()
        try:
            os.chdir(self.ephemeral)
            self.assertEqual(self.location.resolve_library(self.config),self.kb)
        finally:os.chdir(cwd)

    def test_temp_and_relative_choices_never_write(self):
        for path in (str(self.ephemeral/'library'), '学习库',str(self.base/'.trae-cn/temp/library'),
                     str(self.base/'AppData/Roaming/Trae CN/Temp/library')):
            with self.subTest(path=path):
                with self.assertRaises(self.location.LocationError):
                    self.location.select_library(path,self.config,create=True)
                self.assertFalse(self.config.exists())
        self.assertFalse((self.ephemeral/'library').exists())

    def test_config_itself_cannot_be_temporary(self):
        config=self.ephemeral/'profile/location.json'
        with self.assertRaises(self.location.LocationError):
            self.location.select_library(str(self.kb),config,create=True)
        self.assertFalse(self.kb.exists())
        self.assertFalse(config.exists())

    def test_existing_library_is_attached_without_touching_data(self):
        self.kb.mkdir(parents=True)
        (self.kb/'records').mkdir()
        source=self.kb/'records/cards.jsonl'
        source.write_bytes(b'{"id":"CARD-0099"}\n')
        before={p.relative_to(self.kb):p.read_bytes() for p in self.kb.rglob('*') if p.is_file()}
        self.location.select_library(str(self.kb),self.config)
        after={p.relative_to(self.kb):p.read_bytes() for p in self.kb.rglob('*') if p.is_file()}
        self.assertEqual(before,after)

    def test_empty_directory_allowed_but_nonempty_unrelated_directory_rejected(self):
        self.kb.mkdir(parents=True)
        self.location.select_library(str(self.kb),self.config,create=True)
        other=self.base/'unrelated'
        other.mkdir()
        (other/'personal.txt').write_text('keep',encoding='utf-8')
        with self.assertRaises(self.location.LocationError):
            self.location.select_library(str(other),self.config,create=True)
        self.assertEqual(self.location.resolve_library(self.config),self.kb)
        self.assertEqual((other/'personal.txt').read_text(encoding='utf-8'),'keep')

    def test_missing_selected_library_never_recreated_or_replaced(self):
        self.location.select_library(str(self.kb),self.config,create=True)
        moved=self.kb.with_name('renamed')
        self.kb.rename(moved)
        self.assertEqual(self.location.snapshot(self.config)['state'],'unavailable')
        with self.assertRaises(self.location.LocationError):
            self.location.resolve_library(self.config)
        self.assertFalse(self.kb.exists())
        self.assertTrue(moved.is_dir())

    def test_switch_is_explicit_and_does_not_merge_libraries(self):
        self.location.select_library(str(self.kb),self.config,create=True)
        second=self.base/'new subject'
        self.location.select_library(str(second),self.config,create=True)
        self.assertEqual(self.location.resolve_library(self.config),second)
        self.assertTrue(self.kb.is_dir())

    def test_templates_and_temperature_are_not_temp(self):
        for name in ('templates','temperature'):
            kb=self.base/name
            self.location.select_library(str(kb),self.config,create=True)
            self.assertEqual(self.location.resolve_library(self.config),kb)

    def test_symlinks_to_temp_are_rejected(self):
        link=self.base/'persistent-link'
        try:link.symlink_to(self.ephemeral,target_is_directory=True)
        except OSError:self.skipTest('symlinks unavailable on this platform')
        with self.assertRaises(self.location.LocationError):
            self.location.select_library(str(link/'library'),self.config,create=True)
        self.assertFalse(self.config.exists())
        self.kb.mkdir(parents=True)
        (self.kb/'records').symlink_to(self.ephemeral,target_is_directory=True)
        (self.ephemeral/'cards.jsonl').write_text('',encoding='utf-8')
        with self.assertRaises(self.location.LocationError):
            self.location.select_library(str(self.kb),self.config)

    def test_cli_status_json_is_a_side_effect_free_preview(self):
        out=io.StringIO()
        with contextlib.redirect_stdout(out),patch.object(self.location,'default_config_path',return_value=self.config):
            code=self.location.main(['status','--json'])
        self.assertEqual(code,0)
        self.assertEqual(json.loads(out.getvalue())['state'],'selection_required')
        self.assertFalse(self.config.exists())


    def test_read_only_status_does_not_probe_temp_writability(self):
        with patch('tempfile.gettempdir',side_effect=AssertionError('status must not probe disk')):
            self.assertEqual(self.location.snapshot(self.config)['state'],'selection_required')

    def test_named_temp_and_trae_cache_directories_are_rejected(self):
        for value in ('Temp/library','TMP/library','TraeCN/Temp/library','TRAE CN/Cache/library','TEMP./library','temp /library'):
            with self.subTest(value=value):
                with self.assertRaises(self.location.LocationError):
                    self.location.select_library(str(self.base/value),self.config,create=True)
        self.assertFalse(self.config.exists())

    def test_config_link_to_temp_is_rejected_before_library_creation(self):
        self.config.parent.mkdir(parents=True)
        link=self.config.parent/'link'
        try:link.symlink_to(self.ephemeral,target_is_directory=True)
        except OSError:self.skipTest('symlinks unavailable on this platform')
        with self.assertRaises(self.location.LocationError):
            self.location.select_library(str(self.kb),link/'location.json',create=True)
        self.assertFalse(self.kb.exists())

    def test_malformed_configuration_never_falls_back_to_cwd(self):
        self.config.parent.mkdir(parents=True)
        self.config.write_text('broken',encoding='utf-8')
        self.assertEqual(self.location.snapshot(self.config)['state'],'unavailable')
        with self.assertRaises(self.location.LocationError):self.location.resolve_library(self.config)

    def test_implicit_export_never_uses_unselected_cwd(self):
        import sys
        import kb_view,export_book
        cwd=Path.cwd()
        try:
            os.chdir(self.ephemeral)
            for module in (kb_view,export_book):
                with patch.object(self.location,'default_config_path',return_value=self.config),patch.object(sys,'argv',[module.__name__]),contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(module.main(),2)
            self.assertFalse((self.ephemeral/'views').exists())
            self.assertFalse(self.config.exists())
        finally:os.chdir(cwd)

    def test_implicit_export_uses_selected_library_from_another_cwd(self):
        import sys
        import kb_view
        self.location.select_library(str(self.kb),self.config,create=True)
        cwd=Path.cwd()
        try:
            os.chdir(self.ephemeral)
            with patch.object(self.location,'default_config_path',return_value=self.config),patch.object(sys,'argv',['kb_view']),contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(kb_view.main(),0)
            self.assertTrue((self.kb/'views/题型卡片.md').is_file())
            self.assertFalse((self.ephemeral/'views').exists())
        finally:os.chdir(cwd)

    def test_selection_detects_replaced_library_and_unavailable_permissions(self):
        self.location.select_library(str(self.kb),self.config,create=True)
        with patch.object(self.location.os,'access',return_value=False):
            self.assertEqual(self.location.snapshot(self.config)['state'],'unavailable')
        self.kb.rename(self.kb.with_name('old'))
        self.kb.mkdir()
        (self.kb/'records').mkdir()
        (self.kb/'records/cards.jsonl').touch()
        state=self.location.snapshot(self.config)
        self.assertEqual(state['code'],'library_replaced')


    def test_existing_unrelated_config_or_record_file_is_never_overwritten(self):
        self.config.parent.mkdir(parents=True)
        self.config.write_text('personal content',encoding='utf-8')
        with self.assertRaises(self.location.LocationError):
            self.location.select_library(str(self.kb),self.config,create=True)
        self.assertEqual(self.config.read_text(encoding='utf-8'),'personal content')
        self.assertFalse(self.kb.exists())
        self.kb.mkdir(parents=True)
        (self.kb/'records').mkdir()
        record=self.kb/'records/cards.jsonl'
        record.write_text('{"id":"CARD-0001"}\n',encoding='utf-8')
        before=record.read_bytes()
        with self.assertRaises(self.location.LocationError):
            self.location.select_library(str(self.kb),record)
        self.assertEqual(record.read_bytes(),before)

    def test_initialization_failure_is_retryable_without_partial_library(self):
        self.kb.mkdir(parents=True)
        with patch.object(self.location,'_populate',side_effect=OSError('simulated disk full')):
            with self.assertRaises(OSError):
                self.location.select_library(str(self.kb),self.config,create=True)
        self.assertFalse(self.config.exists())
        self.assertEqual(list(self.kb.iterdir()),[])
        self.location.select_library(str(self.kb),self.config,create=True)
        self.assertEqual(self.location.resolve_library(self.config),self.kb)

    def test_unsafe_home_has_no_suggested_library(self):
        with patch.object(self.location.Path,'home',return_value=self.ephemeral):
            result=self.location.snapshot(self.config)
        self.assertIsNone(result['suggested_kb'])


    def test_existing_empty_directory_keeps_its_identity(self):
        self.kb.mkdir(parents=True)
        before=self.location._identity(self.kb)
        self.location.select_library(str(self.kb),self.config,create=True)
        self.assertEqual(self.location._identity(self.kb),before)

    def test_partial_initialization_rolls_back_only_own_empty_entries(self):
        self.kb.mkdir(parents=True)
        before=self.location._identity(self.kb)
        def interrupted(kb,created):
            directory=kb/'records'
            directory.mkdir()
            created.append((directory,self.location._identity(directory)))
            raise OSError('simulated write failure')
        with patch.object(self.location,'_populate',side_effect=interrupted):
            with self.assertRaises(OSError):self.location.select_library(str(self.kb),self.config,create=True)
        self.assertEqual(list(self.kb.iterdir()),[])
        self.assertEqual(self.location._identity(self.kb),before)
        self.location.select_library(str(self.kb),self.config,create=True)

    def test_invalid_nul_paths_return_structured_errors(self):
        with patch.object(self.location,'default_config_path',return_value=Path(str(self.config)+'\0')):
            out=io.StringIO()
            with contextlib.redirect_stdout(out):code=self.location.main(['status','--json'])
            self.assertEqual(code,2)
            self.assertEqual(json.loads(out.getvalue())['code'],'invalid_path')
        out=io.StringIO()
        with patch.object(self.location,'default_config_path',return_value=self.config),contextlib.redirect_stdout(out):
            code=self.location.main(['select',str(self.kb)+'\0','--create','--json'])
        self.assertEqual(code,2)
        self.assertEqual(json.loads(out.getvalue())['code'],'invalid_path')
        self.assertFalse(self.kb.exists())


    def test_failed_initialization_preserves_intervening_data_and_blocks_ready(self):
        self.kb.mkdir(parents=True)
        def interrupted(kb,created):
            directory=kb/'records'
            directory.mkdir()
            created.append((directory,self.location._identity(directory)))
            item=directory/'cards.jsonl'
            item.touch()
            created.append((item,self.location._identity(item)))
            item.write_text('keep user data',encoding='utf-8')
            raise OSError('simulated disk failure')
        with patch.object(self.location,'_populate',side_effect=interrupted):
            with self.assertRaises(OSError):self.location.select_library(str(self.kb),self.config,create=True)
        self.assertEqual((self.kb/'records/cards.jsonl').read_text(encoding='utf-8'),'keep user data')
        with self.assertRaises(self.location.LocationError):self.location.select_library(str(self.kb),self.config)
        self.assertFalse(self.config.exists())

    @unittest.skipUnless(os.name=='nt','Windows junction-specific regression')
    def test_windows_junction_to_temp_is_rejected(self):
        import subprocess
        self.kb.mkdir(parents=True)
        link=self.kb/'records'
        run=subprocess.run(['cmd','/c','mklink','/J',str(link),str(self.ephemeral)],capture_output=True)
        self.assertEqual(run.returncode,0,run.stderr)
        (self.ephemeral/'cards.jsonl').touch()
        try:
            with self.assertRaises(self.location.LocationError):self.location.select_library(str(self.kb),self.config)
        finally:
            # Remove only this directory junction, never its target contents.
            link.rmdir()
        self.assertTrue(self.ephemeral.is_dir())

if __name__=='__main__':unittest.main()
