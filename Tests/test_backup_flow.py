"""Backup, autorização e restauro com canais locais e cartões simulados."""
import contextlib
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import shlex
import socket
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import tools as t


class BackupFlow(unittest.TestCase):
    def setUp(self):
        self.stack = stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.dir = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.data = b'\0' * (2*t.MIB) + os.urandom(t.MIB + 512)
        self.sha = hashlib.sha256(self.data).hexdigest()
        self.card = dict(disk='disk9',size=len(self.data),readOnly=True,service=400)
        self.cid = t.token([self.card,'layout'])
        self.row = dict(disk='disk9',cid=self.cid)
        self.unit = t.Studio()
        self.notices = []
        self.auths = []
        self.mounted = True
        self.replace = False
        self.stop = False
        self.failed_eject = False
        def stub(name,*args,**kw):
            return stack.enter_context(patch.object(t,name,*args,**kw))
        def select(disk,cid):
            self.assertEqual((disk,cid),('disk9',self.cid))
            self.assertTrue(self.mounted)
            return self.card,{},[]
        def command(*args):
            self.assertEqual(args[0], t.DU)
            if args[1:] == ('unmountDisk','disk9'):
                self.mounted = False
            elif args[1:] == ('eject','disk9'):
                if self.failed_eject: raise ValueError('ejection failed')
            else: self.fail(str(args))
        def event(kind,**fields):
            self.notices.append((kind,fields))
            if self.stop and fields.get('phase') == 'A ler o cartão':
                self.unit.cancel('job1',self.cid)
        self.selected = stub('select_backup',side_effect=select)
        self.command = stub('launch',side_effect=command)
        stub('_mounted',side_effect=lambda disk:self.mounted)
        stub('physical',side_effect=lambda disk,**opts:(self.card,{}))
        stub('_lock_disk',side_effect=lambda disk:contextlib.nullcontext())
        stub('_backup_device',side_effect=lambda card:io.BytesIO(self.data))
        stub('authorize_batch',self.authorize)
        stub('emit',side_effect=event)
        self.writes = [stub(name,side_effect=AssertionError('write path forbidden')) for name in (
            'install_boot','_raw_device','_surface_pass','_helper_run','prepare_source','flash_sender')]
        stack.enter_context(patch.object(t.subprocess,'Popen',side_effect=AssertionError('real process')))
        stack.callback(self.unit.close)

    @contextlib.contextmanager
    def authorize(self,items,notify,abort,purpose):
        self.assertEqual(purpose,'backup')
        self.assertEqual(items,[(self.card,self.cid)])
        self.auths.append(purpose)
        if self.replace: self.selected.side_effect=ValueError('different card')
        a,b=socket.socketpair()
        def helper():
            with b,b.makefile('rb') as stream:
                try: t.backup_helper(b,stream,t.token(self.card),'disk9')
                except (OSError, ValueError): pass
        for sock in (a,b): sock.settimeout(3)
        thread = threading.Thread(target=helper)
        thread.start()
        try:
            with a,a.makefile('rb') as stream:
                yield {'disk9':(a,stream)}
        finally:
            thread.join(4)
            self.assertFalse(thread.is_alive())

    def packet(self,name):
        return dict(op='backup',items=[self.row],target=str(self.dir/name),language='en',job='job1')

    def run_job(self,name):
        self.unit.handle(self.packet(name))
        deadline=time.monotonic()+12
        while self.unit.running and time.monotonic()<deadline:
            time.sleep(.01)
        self.assertFalse(self.unit.running)
        for write in self.writes: write.assert_not_called()
        return self.notices[-1]

    def test_round_trip_no_expanded_temp(self):
        name='MiSTer.img.gz'
        kind,msg = self.run_job(name)
        self.assertEqual(kind,'done',msg)
        self.assertEqual(msg['receipt'],self.sha)
        self.assertEqual(msg['bytes'],len(self.data))
        self.assertEqual(self.auths,['backup'])
        self.assertEqual([a.args[1] for a in self.command.call_args_list],['unmountDisk','eject'])
        path=self.dir/name
        self.assertEqual(gzip.decompress(path.read_bytes()),self.data)
        with patch.object(t.shutil,'disk_usage',side_effect=AssertionError('no scratch disk')):
            src,n,sha=self.unit.origin.disk_image(path,lambda *a:None)
        self.assertEqual((src,n,sha),(path,len(self.data),self.sha))
        with path.open('rb') as f:
            self.assertEqual(b''.join(t._aligned_gzip(f,path.stat().st_size,n)),self.data)
        (self.dir/'MiSTer.img.sha256').write_text('0'*64)
        with self.assertRaises(ValueError):
            self.unit.origin.disk_image(path,lambda *a:None)
        self.unit.origin.clear()
        with self.assertRaisesRegex(ValueError,'SHA-256'):
            self.unit.origin.disk_image(path,lambda *a:None)

    def test_eject_failure_preserves_verified_image_with_warning(self):
        self.failed_eject=True
        kind,msg=self.run_job('raw.img')
        self.assertEqual(kind,'done',msg)
        self.assertIn('Ejeção não confirmada',msg['detail'])
        self.assertEqual((self.dir/'raw.img').read_bytes(),self.data)

    def test_exchange_after_prompt(self):
        self.replace=True
        self.assertEqual(self.run_job('untouched.img')[0],'error')
        self.command.assert_not_called()
        self.assertFalse(list(self.dir.iterdir()))

    def test_cancellation_removes_partial_output(self):
        self.stop=True
        self.assertEqual(self.run_job('stopped.img.gz')[0],'cancelled')
        self.assertFalse(list(self.dir.iterdir()))

    def test_preflight_rejects_existing_before_authorization(self):
        path=self.dir/'x.img'
        path.write_bytes(b'private')
        self.assertEqual(self.run_job('x.img')[0],'error')
        self.assertEqual(self.auths,[])
        self.command.assert_not_called()
        self.assertEqual(path.read_bytes(),b'private')

    def test_prompt_scope_and_language(self):
        for lang,word in [('pt','só de leitura'),('en','read-only'),('es','solo lectura'),('fr','lecture seule')]:
            with patch.object(t._streaming,'language',lang,create=True):
                command=t._batch_command('/private/tmp/sdcard-test/pedido',[(self.card,self.cid)],
                        [['disk9',t.token(self.card),'1'*48]],'backup')
            self.assertEqual(shlex.split(command[-2])[-1],'backup')
            self.assertIn(word,command[-1])
            self.assertIn('disk9',command[-1])
            self.assertNotIn(self.dir.name,command[-2])

    def test_no_write_payload_or_concurrent_request_accepted(self):
        for overrides in (dict(items=[]),dict(items=[self.row,self.row]),dict(approved='APAGAR'),
                          dict(source='/a.img'),dict(target='a.img'),dict(items=[dict(disk='disk0',cid=self.cid)])):
            with self.assertRaises(ValueError):
                self.unit.handle(dict(self.packet('x.img'),**overrides))
        self.unit.running['disk4']=t.Unit('other',dict(disk='disk4',cid='a'*64))
        with self.assertRaises(ValueError): self.unit.handle(self.packet('x.img'))
        self.assertEqual(self.auths,[])
        self.command.assert_not_called()

    def test_aligned_gzip_last_block_and_bad_trailer(self):
        for n in [512,t.MIB,t.MIB+512,2*t.MIB]:
            data=self.data[:n]
            packed=gzip.compress(data)
            blocks=list(t._aligned_gzip(io.BytesIO(packed),len(packed),n))
            self.assertEqual(b''.join(blocks),data)
            self.assertTrue(all(len(b)==t.MIB for b in blocks[:-1]))
            for invalid in [packed[:-5],packed+b'!',packed+packed]:
                with self.assertRaises(ValueError):
                    list(t._aligned_gzip(io.BytesIO(invalid),len(invalid),n))
