"""Testes sem processos externos, autorização real ou acesso a cartões físicos."""
import contextlib
import io
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch,Mock
import tools as t


class WriteOptions(unittest.TestCase):
    def test_defaults(self):
        self.assertEqual(t._write_options({}),('full','full'))
        self.assertEqual(t._write_options(dict(eraseMode='quick')),('quick','full'))
        self.assertEqual(t._write_options(dict(verification='data')),('full','data'))

    def test_bad_values_rejected_before_auth(self):
        with patch.object(t,'authorize_batch') as auth:
            studio=t.Studio()
            self.addCleanup(studio.close)
            request=dict(op='write',job='x',approved='APAGAR',source='/example',
                         items=[dict(disk='disk2',cid='a'*64)])
            for key in ['eraseMode','verification','verify']:
                for value in [True,None,'','quickly',0,[],{}]:
                    with self.assertRaises(ValueError): studio.handle(dict(request,**{key:value}))
            with self.assertRaises(ValueError): studio.handle(dict(request,op='validate',verification='off'))
            auth.assert_not_called()

    def test_no_substitution_after_approval(self):
        with patch.object(t,'_raw_device') as raw, patch.object(t._streaming,'options',('quick','off'),create=True):
            with self.assertRaisesRegex(ValueError,'inicial'):
                t._helper_run(Mock(),io.BytesIO(b'{"task":"probe"}\n'),'a'*64,'disk2')
            raw.assert_not_called()

    def test_prompts(self):
        for lang,quick,off in [('pt','rápida','Sem verificação'),('en','Quick','No target verification'),
                               ('fr','rapide','Sans vérification'),('es','rápido','Sin verificación')]:
            with patch.object(t._streaming,'language',lang,create=True):
                for purpose in ('mister','format','image'):
                    msg=t._batch_prompt([(dict(disk='disk2',size=10**9),'cid')],purpose,('quick','off'))
                    for part in (quick,off,'disk2'): self.assertIn(part,msg)

    def test_off_does_not_bypass_input_sha(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(t,'emit'), \
             patch.object(t._streaming,'options',('quick','off'),create=True):
            image=Path(folder)/'test.img'
            image.write_bytes(b'x'*1024)
            peer=Mock()
            with self.assertRaisesRegex(ValueError,'origem mudou'):
                t.flash_sender(peer,io.BytesIO(b'{"write":0}\n'),image,1024,'0'*64)
            peer.sendall.assert_not_called()

    def test_image_matrix(self):
        for erase in ('quick','full'):
            for verification in ('full','data','off'):
                with self.subTest(erase=erase,verification=verification):
                    self.image_operation(erase,verification)

    def image_operation(self,erase,verification):
        original=b'X'*4096+b'EFI PART'+b'Y'*504
        card=dict(disk='disk7',size=len(original),service=4)
        payload=b'Q'*1024
        media=io.BytesIO(original)
        events=[]
        with contextlib.ExitStack() as stack:
            def stub(name,**kw):
                return stack.enter_context(patch.object(t,name,**kw))
            @contextlib.contextmanager
            def device(card,mode):
                self.assertEqual(mode,'r+b')
                media.seek(0)
                yield media
            stack.enter_context(patch.object(t.subprocess,'Popen',side_effect=AssertionError('process')))
            stub('_mac_authorization',return_value=contextlib.nullcontext(bytes(32)))
            stub('physical',return_value=(card,{}))
            stub('select',return_value=(card,{},[]))
            stub('_ensure_dismounted')
            stub('same')
            raw=stub('_raw_device',side_effect=device)
            launch=stub('launch')
            stub('_lock_disk',side_effect=lambda disk:contextlib.nullcontext())
            stub('emit',side_effect=lambda kind,**kw:events.append(dict(kind=kind,**kw)))
            img=Path(stack.enter_context(tempfile.TemporaryDirectory()))/'payload.img'
            img.write_bytes(payload)
            studio=t.Studio()
            stack.callback(studio.close)
            studio.handle(dict(op='write',format='image',job='img',approved='APAGAR',
                               items=[dict(disk='disk7',cid=t.token(card))],source=str(img),
                               eraseMode=erase,verification=verification))
            studio.pool.shutdown(wait=True)
            self.assertEqual(events[-1]['kind'],'done',events[-1])
            self.assertEqual(events[-1]['phase'],'Imagem gravada e cartão ejetado' if verification=='off'
                             else 'Imagem verificada e ejetada')
            phases=[e['phase'] for e in events]
            self.assertEqual('A conferir a formatação' in phases,(erase,verification)==('full','full'))
            self.assertEqual('Formatação rápida' in phases,erase=='quick')
            self.assertEqual(any(e['phase']=='A verificar a imagem' and e['fraction']>=.79
                                 for e in events),verification!='off')
            self.assertEqual(media.getvalue(),payload+(b'X'*3072+bytes(8)+b'Y'*504 if erase=='quick' else bytes(3584)))
            self.assertEqual(raw.call_count,1 if erase=='quick' else 2)
            launch.assert_any_call('/bin/sync')
            launch.assert_called_with(t.DU,'eject','disk7')
