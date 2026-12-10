"""Ensaio ponta a ponta do coordenador, sem processos externos nem dispositivos."""
from concurrent.futures import ThreadPoolExecutor
import contextlib, io, hashlib, json, lzma, socket, threading
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import tempfile
import time
import tools as t

class MultiImage(TestCase):
    def test_validate_then_write_four_with_one_image_and_one_failure(self):
        payload = bytes(range(256))*4098
        cards = [dict(disk='disk'+str(i+4),size=t.MIB*2+512,service=i) for i in range(4)]
        media = {c['disk']:io.BytesIO(b'm'*c['size']) for c in cards}
        rows = [dict(disk=c['disk'],cid=t.token(c)) for c in cards]
        calls = []
        all_four=threading.Barrier(4,timeout=8)
        @contextlib.contextmanager
        def device(c,mode):
            fd=media[c['disk']]
            fd.seek(0)
            t._streaming.test_device=c
            yield fd
        def synchronize(*args):
            if args!=('/bin/sync',): return
            c=t._streaming.test_device
            fd=media[c['disk']]
            if fd.getvalue()[:512]==payload[:512]:
                all_four.wait()
                if c==cards[1]:
                    fd.seek(0)
                    fd.write(b'!')
        def helper(s,c):
            t._streaming.purpose='image'
            t._streaming.ack=True
            with s,s.makefile('rb') as stream:
                try: t._helper_run(s,stream,t.token(c),c['disk'])
                except Exception as exc: t._send(s,error=str(exc))
        @contextlib.contextmanager
        def auth(items,notify,abort,purpose,options):
            calls.append(purpose)
            self.assertEqual(purpose,'image')
            with ThreadPoolExecutor(4) as pool,contextlib.ExitStack() as stack:
                sessions={}
                for c,cid in items:
                    self.assertEqual(cid,t.token(c))
                    a,b=socket.socketpair()
                    a.settimeout(10); b.settimeout(10)
                    stack.enter_context(a)
                    pool.submit(helper,b,c)
                    sessions[c['disk']]=(a,stack.enter_context(a.makefile('rb')))
                yield sessions
        def identify(disk):
            return next(c for c in cards if c['disk']==disk)
        with contextlib.ExitStack() as stack:
            tmp=Path(stack.enter_context(tempfile.TemporaryDirectory()))
            src=tmp/'master.img.xz'
            src.write_bytes(lzma.compress(payload))
            capture=io.StringIO()
            stack.enter_context(contextlib.redirect_stdout(capture))
            def mock(name,*a,**kw):
                return stack.enter_context(patch.object(t,name,*a,**kw))
            mock('select',side_effect=lambda disk,cid:(identify(disk),{},[]))
            mock('physical',side_effect=lambda disk:(identify(disk),{}))
            mock('_lock_disk',side_effect=lambda disk:contextlib.nullcontext())
            mock('_ensure_dismounted')
            mock('_raw_device',device)
            mock('authorize_batch',auth)
            mock('install',side_effect=AssertionError('Não instalar ficheiros em imagens'))
            stack.enter_context(patch.object(t.subprocess,'Popen',side_effect=AssertionError('Processo externo')))
            command=mock('launch',side_effect=synchronize)
            extract=mock('prepare_image',wraps=t.prepare_image)
            service=t.Studio()
            stack.callback(service.close)
            def submit(op):
                service.handle(dict(op=op,format='image',items=rows,source=str(src),job=op,approved='APAGAR'))
                end=time.monotonic()+20
                while service.running and time.monotonic()<end: time.sleep(.01)
                self.assertFalse(service.running)
                return [m for m in map(json.loads,capture.getvalue().splitlines())
                        if m.get('job')==op and m.get('kind')!='progress']
            checks=submit('validate')
            self.assertEqual([m['kind'] for m in checks],['verified']*4,checks)
            self.assertEqual(calls,[])
            for r in rows:
                r['receipt']=next(m['receipt'] for m in checks if m['cid']==r['cid'])
            events=submit('write')
            outcomes=[m for m in events if m['kind']!='readback']
            for index,row in enumerate(rows):
                updates=[m for m in events if m['kind']=='readback' and m['cid']==row['cid']]
                expected=['copy','verify'] if index==1 else ['copy','verify','closed']
                self.assertEqual([m['readbackStage'] for m in updates],expected)
                self.assertTrue(all(m['readback'] is True for m in updates))
            self.assertTrue(all(m['readback'] is True for m in outcomes if m['kind']=='done'))
            self.assertEqual(extract.call_count,1)
            self.assertEqual(calls,['image'])
            self.assertEqual(sorted(m['kind'] for m in outcomes),['done']*3+['error'],outcomes)
            self.assertEqual(next(m['cid'] for m in outcomes if m['kind']=='error'),rows[1]['cid'])
            eject={x.args[-1] for x in command.call_args_list if 'eject' in x.args}
            self.assertEqual(eject,{'disk4','disk6','disk7'})
            self.assertFalse(any('partitionDisk' in a.args for a in command.call_args_list))
            for disk in eject:
                self.assertEqual(media[disk].getvalue(),payload+bytes(t.MIB))
                self.assertIn(hashlib.sha256(payload).hexdigest(),capture.getvalue())
