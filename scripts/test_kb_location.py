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
        with contextlib.redirect_stdout(out):
            code=self.location.main(['--config',str(self.config),'status','--json'])
        self.assertEqual(code,0)
        self.assertEqual(json.loads(out.getvalue())['state'],'selection_required')
        self.assertFalse(self.config.exists())

if __name__=='__main__':unittest.main()
