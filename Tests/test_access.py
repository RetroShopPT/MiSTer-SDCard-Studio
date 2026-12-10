"""Diagnóstico de leitura com descritor e canal simulados."""
import contextlib
import errno
import io
import json
import os
import stat
import unittest
from unittest.mock import Mock, patch

import tools as t


class AccessChecks(unittest.TestCase):
    def setUp(self):
        self.stack = stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.card=dict(disk='disk7',size=32*10**9,service=55)
        self.cid=t.token([self.card, 'layout'])
        self.row=dict(disk='disk7',cid=self.cid)
        self.request=dict(op='testAccess',language='pt',job='job7',items=[self.row])
        self.device=Mock(wraps=os, O_RDONLY=os.O_RDONLY, O_NOFOLLOW=os.O_NOFOLLOW)
        self.opener=stack.enter_context(patch.object(t,'_open_card_fd',return_value=77))
        self.device.close.return_value=None
        self.device.fstat.return_value=Mock(st_mode=stat.S_IFCHR)
        self.device.read.return_value=b'x'*512
        stack.enter_context(patch.object(t,'os',self.device))
        self.hw=stack.enter_context(patch.object(t,'physical',return_value=(self.card,{})))
        self.selected=stack.enter_context(patch.object(t,'select',return_value=(self.card,{},[])))
        self.forbidden=[stack.enter_context(patch.object(t,key,side_effect=AssertionError(key)))
                        for key in ('launch','_helper_run','_raw_device','install_boot','backup_helper')]
        self.addCleanup(self.no_writes)
        self.sender=Mock()

    def no_writes(self):
        for f in self.forbidden:
            f.assert_not_called()
        self.device.write.assert_not_called()

    def helper(self,task='access'):
        t._access_helper(self.sender,io.BytesIO(json.dumps(dict(task=task)).encode()),t.token(self.card),'disk7')

    def auto_probe(self,expected):
        service=t.Studio()
        self.addCleanup(service.close)
        with patch.object(t,'authorize_batch',side_effect=AssertionError('unexpected prompt')) as auth, \
             patch.object(t,'_lock_disk',return_value=contextlib.nullcontext()),patch.object(t,'emit') as emit:
            service.handle(dict(self.request,op='probeAccess'))
            service.pool.shutdown(wait=True)
            self.assertFalse(service.running)
            auth.assert_not_called()
            self.opener.assert_not_called()
            emit.assert_called_once()
            self.assertEqual(emit.call_args.args[0],expected,emit.call_args)
            self.assertNotIn('receipt',emit.call_args.kwargs)
            self.assertNotIn('data',emit.call_args.kwargs)

    def configure_auto(self):
        self.device.O_CLOEXEC=os.O_CLOEXEC
        self.device.O_NONBLOCK=os.O_NONBLOCK
        self.device.open.return_value=71
        meta=Mock(st_mode=stat.S_IFCHR,st_rdev=333)
        self.device.lstat.return_value=meta
        self.device.fstat.return_value=meta

    def test_automatic_read_without_prompt(self):
        self.configure_auto()
        self.auto_probe('verified')
        self.device.open.assert_called_once_with('/dev/rdisk7',os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
        self.device.read.assert_called_once_with(71,512)
        self.device.close.assert_called_once_with(71)

    def test_automatic_needs_permission(self):
        self.configure_auto()
        self.device.open.side_effect=PermissionError(errno.EACCES,'denied')
        self.auto_probe('accessPending')
        self.device.read.assert_not_called()

    def test_automatic_swap(self):
        self.configure_auto()
        self.selected.side_effect=[(self.card,{},[]),ValueError('changed')]
        self.auto_probe('error')
        self.device.close.assert_called_once_with(71)

    def test_automatic_short(self):
        self.configure_auto()
        self.device.read.return_value=b'a'*511
        self.auto_probe('error')
        self.device.close.assert_called_once_with(71)

    def test_automatic_wrong_device(self):
        self.configure_auto()
        self.device.fstat.return_value=Mock(st_mode=stat.S_IFCHR,st_rdev=11)
        self.auto_probe('error')
        self.device.read.assert_not_called()
        self.device.close.assert_called_once_with(71)

    def test_automatic_rejects_write_options(self):
        service=t.Studio()
        self.addCleanup(service.close)
        for extra in [dict(approved='APAGAR'),dict(eraseMode='quick'),dict(source='x'),dict(items=[self.row]*2)]:
            with self.assertRaises(ValueError):
                service.handle(dict(self.request,op='probeAccess',**extra))
        self.assertFalse(service.running)

    def test_read_only_one_sector_no_bytes_sent(self):
        self.helper()
        self.opener.assert_called_once_with(self.card,False)
        self.device.open.assert_not_called()
        self.device.read.assert_called_once_with(77,512)
        self.device.close.assert_called_once_with(77)
        self.assertEqual(self.hw.call_count,3)
        self.sender.sendall.assert_called_once_with(b'{"ok": "access"}\n')

    def test_refuse_install_commands(self):
        for task in ('full','image','boot','probe','backup'):
            with self.assertRaises(ValueError): self.helper(task)
        self.opener.assert_not_called()
        self.device.open.assert_not_called()

    def test_short_read_and_card_change(self):
        self.device.read.return_value=b'0'*511
        with self.assertRaises(ValueError): self.helper()
        self.device.read.return_value=b'0'*512
        self.hw.side_effect=[(self.card,{}),(self.card,{}),(dict(self.card,service=77),{})]
        with self.assertRaises(ValueError): self.helper()
        self.assertEqual(self.device.close.call_count,2)
        self.sender.sendall.assert_not_called()

    def test_permission_denied_keeps_device_name(self):
        self.opener.side_effect=PermissionError(errno.EPERM,'Operation not permitted','/dev/rdisk7')
        with self.assertRaisesRegex(PermissionError,r'Errno 1.*rdisk7'): self.helper()
        self.device.read.assert_not_called()
        self.sender.sendall.assert_not_called()

    def test_localized_access_prompt(self):
        with patch.object(t,'os',os):
            for lang,notice in [('pt','Apenas leitura'),('en','Read only'),('es','Solo lectura'),('fr','Lecture seule')]:
                with patch.object(t._streaming,'language',lang,create=True):
                    prompt=t._batch_prompt([(self.card,self.cid)],'access')
                    self.assertIn(notice,prompt)
                    self.assertIn('disk7',prompt)
                    self.assertNotIn(self.cid,prompt)

    def test_no_other_payloads(self):
        s=t.Studio()
        self.addCleanup(s.close)
        for extra in [dict(approved='APAGAR'),dict(source='/path'),dict(items=[self.row]*2),
                      dict(items=[dict(self.row,receipt='x')]),dict(items=[dict(self.row,disk='disk0')])]:
            with self.assertRaises(ValueError): s.handle(dict(self.request,**extra))
        self.assertFalse(s.running)

    def submit(self,reply):
        studio=t.Studio()
        peer=Mock()
        session={'disk7':(peer,io.BytesIO(json.dumps(reply).encode()))}
        with patch.object(t,'authorize_batch',return_value=contextlib.nullcontext(session)) as auth, \
             patch.object(t,'_lock_disk',return_value=contextlib.nullcontext()), patch.object(t,'emit') as emit:
            studio.handle(self.request)
            studio.pool.shutdown(wait=True)
            self.assertFalse(studio.running)
            studio.close()
        self.assertEqual(auth.call_args.kwargs['purpose'],'access')
        self.assertEqual(auth.call_args.args[0],[(self.card,self.cid)])
        return peer,emit.call_args

    def test_result_is_not_an_install_receipt(self):
        peer,event=self.submit({'ok':'access'})
        peer.sendall.assert_called_once_with(b'{"task": "access"}\n')
        self.assertEqual(event.args,('verified',))
        self.assertEqual(event.kwargs,dict(job='job7',cid=self.cid,phase='Leitura autorizada',fraction=1,
                                          detail='Primeiro setor lido. Nenhum dado foi gravado.'))
        self.assertEqual(self.selected.call_count,3)

    def test_swap_during_authorization(self):
        self.selected.side_effect=[(self.card,{},[]),ValueError('Card changed')]
        peer,event=self.submit({'ok':'access'})
        self.assertEqual(event.args,('error',))
        peer.sendall.assert_not_called()

    def test_device_error_propagation(self):
        msg="[Errno 1] Operation not permitted: '/dev/rdisk7'"
        peer,event=self.submit({'error':msg})
        self.assertEqual(event.args,('error',))
        self.assertEqual(event.kwargs['detail'],msg)
