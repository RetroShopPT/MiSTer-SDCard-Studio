"""Independent source validation never selects or opens a physical destination."""
import hashlib
from pathlib import Path
import tarfile
import tempfile
import threading
import unittest
from contextlib import ExitStack
from unittest.mock import patch
import tools as t


class SourceOnly(unittest.TestCase):
    def setUp(self):
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        self.root=Path(self.stack.enter_context(tempfile.TemporaryDirectory(prefix='studio-source-only-')))
        src=self.root/'master';src.mkdir()
        for name,data in {'MiSTer':b'app','menu.rbf':b'rbf','linux/linux.img':b'linux','linux/uboot.img':b'boot','linux/zImage_dtb':b'kernel','games/Amiga/demo.adf':bytes(range(256))*32768}.items():
            p=src/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
        self.tar=self.root/'master.tar.gz'
        with tarfile.open(self.tar,'w:gz') as archive: archive.add(src,arcname='master')
        self.sidecar=self.root/'master.sha256';self.sidecar.write_text(hashlib.sha256(self.tar.read_bytes()).hexdigest()+'  master.tar.gz\n')
        self.events=[];self.done=threading.Event()
        def emit(kind,**fields):
            self.events.append((kind,fields))
            if kind in ('sourceVerified','sourceError','sourceCancelled'): self.done.set()
        self.stack.enter_context(patch.object(t,'emit',side_effect=emit))
        self.stack.enter_context(patch.object(t,'_ms_boot_sha',hashlib.sha256(b'boot').hexdigest()))
        for name in ('select','authorize_batch','install_boot','_lock_disk','launch','list_cards','validate_space'):
            self.stack.enter_context(patch.object(t,name,side_effect=AssertionError('Physical operation: '+name)))
        self.service=t.Studio();self.addCleanup(self.service.close)

    def request(self,key='source-1'):
        return {'op':'validateSource','job':key,'source':str(self.tar),'format':'mister','language':'pt'}

    def finish(self,kind):
        self.assertTrue(self.done.wait(10),'No terminal source event')
        self.assertEqual(self.events[-1][0],kind)
        self.assertTrue(all('cid' not in fields and 'receipt' not in fields for _,fields in self.events))
        self.assertEqual(self.service.running,{})
        self.assertIsNone(self.service.source_job)

    def test_tar_gz_without_card_and_reuse(self):
        self.service.handle(self.request());self.finish('sourceVerified')
        phases=[fields.get('phase') for _,fields in self.events]
        self.assertIn('A extrair a cópia',phases)
        self.assertLess(phases.index('A extrair a cópia'),phases.index('Origem verificada'))
        self.assertEqual(self.events[-1][1]['fraction'],1)
        self.done.clear();self.events.clear();self.service.handle(self.request('source-2'));self.finish('sourceVerified')
        self.assertTrue(any(f.get('phase')=='Origem em memória' for _,f in self.events))
        self.service.handle({'op':'release'});self.assertIsNone(self.service.origin.source)

    def test_wrong_sha256_refuses_source(self):
        self.sidecar.write_text('0'*64+'  master.tar.gz\n')
        self.service.handle(self.request());self.finish('sourceError')
        self.assertIn('SHA-256',self.events[-1][1]['detail'])
        self.assertIsNone(self.service.origin.source)

    def test_cancel_and_no_other_commands_during_review(self):
        entered=threading.Event();resume=threading.Event();original=self.service.origin.get
        def delayed(*args):
            entered.set();self.assertTrue(resume.wait(10));return original(*args)
        with patch.object(self.service.origin,'get',side_effect=delayed):
            self.service.handle(self.request())
            try:
                self.assertTrue(entered.wait(5))
                self.service.handle({'op':'cancelSource','job':'stale'})
                self.assertFalse(self.service.source_job[1].is_set())
                with self.assertRaises(ValueError): self.service.handle({'op':'write','job':'bad'})
                with self.assertRaises(ValueError): self.service.handle(self.request('other'))
                with self.assertRaises(ValueError): self.service.handle({'op':'release'})
                self.service.handle({'op':'cancelSource','job':'source-1'})
            finally: resume.set()
            self.finish('sourceCancelled')
        self.assertIsNone(self.service.origin.source)

    def test_reject_device_items_and_relative_source(self):
        with self.assertRaises(ValueError): self.service.handle(dict(self.request(),items=[]))
        with self.assertRaises(ValueError): self.service.handle(dict(self.request(),source='relative.tar.gz'))
        self.assertFalse(self.events)
