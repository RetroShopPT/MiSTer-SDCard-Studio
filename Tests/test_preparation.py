"""Ensaios com memória e simulações. Não lançam o pedido de administrador."""
import contextlib
import hashlib
import io
import pathlib
import socket
import tempfile
import unittest
from unittest.mock import patch
import tools as t


class Preparation(unittest.TestCase):
    def test_full_surface_and_partial_last_block(self):
        size=3*t.MIB+512
        m=io.BytesIO(b'z'*size+b'KEEP')
        progress=[]
        for reading in [False,True]:
            t._surface_pass(m,size,reading,lambda *v:progress.append(v),lambda:None)
        self.assertEqual(m.getvalue(),bytes(size)+b'KEEP')
        self.assertEqual(progress[0][1],.12)
        self.assertAlmostEqual(progress[-1][1],.48)

    def test_bad_sector(self):
        m=io.BytesIO(bytes(2*t.MIB)+bytes([1])*512)
        with self.assertRaisesRegex(ValueError,'4096'):
            t._surface_pass(m,2*t.MIB+512,True,lambda *_:None,lambda:None)

    def test_card_change_forbids_writing(self):
        m=io.BytesIO(b'z'*512)
        with self.assertRaises(ValueError):
            t._surface_pass(m,512,False,lambda *_:None,lambda:t.require(False,'changed'))
        self.assertEqual(m.getvalue(),b'z'*512)

    def test_native_prompt(self):
        args=t._auth_command('/private/tmp/sdcard-example/pedido',{'disk':'disk3','size':128*10**9},'a'*48)
        self.assertEqual(args[0],'/usr/bin/osascript')
        self.assertIn('with administrator privileges',args[2])
        self.assertNotIn('sudo',' '.join(args))
        self.assertNotIn('Terminal',' '.join(args))
        self.assertIn('disk3',args[-1])

    def test_cancellation_before_reading(self):
        with tempfile.TemporaryDirectory() as s, patch.object(t,'select',return_value=({}, {}, [])), \
                patch.object(t,'prepare_source') as origin,patch.object(t,'install_boot') as write, \
                patch.object(t,'authorize',side_effect=ValueError('cancelled')):
            with self.assertRaisesRegex(ValueError,'cancelled'):t.perform('write','disk3','id',s,'start')
            origin.assert_not_called()
            write.assert_not_called()

    def test_no_write_if_source_changed(self):
        with tempfile.TemporaryDirectory() as s, patch.object(t,'select',return_value=({'size':128*10**9}, {'label':'test','capacity':'128 GB'}, [])), \
                patch.object(t,'prepare_source',return_value=(pathlib.Path(s),{},[],0,'other')), \
                patch.object(t,'authorize',return_value=contextlib.nullcontext()),patch.object(t,'install_boot') as write:
            with self.assertRaisesRegex(ValueError,'mudou'): t.perform('write','disk3','id',s,'a'*64)
            write.assert_not_called()

    def test_failing_probe_remounts_without_erase(self):
        calls=[]
        card={'disk':'disk3'}
        with patch.object(t,'select'),patch.object(t,'same'),patch.object(t,'_ensure_dismounted'), \
                patch.object(t,'report'),patch.object(t,'launch',side_effect=lambda *x:calls.append(x)), \
                patch.object(t,'_ms_boot_sha',hashlib.sha256(bytes(515141)).hexdigest()), \
                patch.object(t,'_send') as send,patch.object(t,'_receive',side_effect=ValueError('refusado')):
            with self.assertRaisesRegex(ValueError,'refusado'):
                t.install_boot(card,'id',bytes(515141),(None,None))
            send.assert_called_once_with(None,task='probe')
            self.assertEqual([a[1] for a in calls],['unmountDisk','mountDisk'])

    def test_authorized_helper_in_memory(self):
        class Memory(io.BytesIO):
            def __exit__(self,*args): pass
        storage=Memory(b'x'*(2*t.MIB+512))
        card={'disk':'disk9','size':len(storage.getvalue())}
        chunks=[b'{"task":"probe"}\n',b'{"task":"full"}\n',b'Z'*515141,b'{"task":"boot"}\n']
        with patch.object(t,'physical',return_value=(card,{})),patch.object(t,'_raw_device',return_value=storage), \
                patch.object(t,'_ensure_dismounted'),patch.object(t,'_send') as send,patch.object(t,'launch'), \
                patch.object(t,'_ms_boot_sha',hashlib.sha256(chunks[2]).hexdigest()), \
                patch.object(t,'partition',side_effect=[{'Size':128*t.MIB},{'Size':6*t.MIB}]),patch.object(t,'_raw_boot') as boot:
            t._helper_run(None,io.BytesIO(b''.join(chunks)),t.token(card),'disk9')
            self.assertEqual(storage.getvalue(),bytes(card['size']))
            self.assertEqual([c.kwargs['ok'] for c in send.call_args_list if 'ok' in c.kwargs],['probe','surface','boot'])
            boot.assert_called_once()

    def test_read_only_bypasses_authorization(self):
        with tempfile.TemporaryDirectory() as s, patch.object(t,'select',return_value=({'size':128*10**9}, {'label':'test','capacity':'128 GB'}, [])), \
                patch.object(t,'prepare_source',return_value=(pathlib.Path(s),{},[],0,'source')), \
                patch.object(t,'authorize') as auth,patch.object(t,'install_boot') as write,patch.object(t,'emit'):
            t.perform('validate','disk3','id',s)
            auth.assert_not_called()
            write.assert_not_called()
