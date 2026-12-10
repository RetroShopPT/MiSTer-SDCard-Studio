"""Integração do coordenador com ficheiros temporários e volumes simulados.

Não usa diskutil, osascript, dispositivos de blocos ou privilégios.
O programa de teste captura o protocolo de eventos real da aplicação.
"""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch
import zipfile

import tools as t


class BatchTests(unittest.TestCase):
    def setUp(self):
        workspace=tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.base=Path(workspace.name)
        self.source=self.base/'MiSTer test.zip'
        self.boot=b'x'*515141
        self.archive(b'Version A')
        self.cards={}
        self.paths={}
        self.calls=[]
        self.on_auth=lambda:None
        self.before_copy=lambda disk:None
        self.lift=threading.Event()
        self.paused=threading.Event()
        self.real_transfer=t.transfer
        self.writer=io.StringIO()
        with contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(sys,'stdout',self.writer))
            def mock(attr,**kwargs):
                return stack.enter_context(patch.object(t,attr,**kwargs))
            mock('_ms_boot_sha',new=hashlib.sha256(self.boot).hexdigest())
            mock('select',side_effect=self.select)
            mock('mount_data',side_effect=self.mount)
            mock('same',side_effect=self.same)
            mock('_lock_disk',side_effect=lambda disk:contextlib.nullcontext())
            mock('launch',side_effect=self.launch)
            mock('list_cards',side_effect=self.list_cards)
            self.prepare=mock('prepare_source',wraps=t.prepare_source)
            self.authorize=mock('authorize_batch',side_effect=self.auth)
            self.install_boot=mock('install_boot',side_effect=self.install_boot_stub)
            mock('transfer',side_effect=self.transfer)
            # Falhar cedo se uma nova via de execução tentar lançar um processo real.
            stack.enter_context(patch.object(t.subprocess,'Popen',side_effect=AssertionError('Processo externo')))
            self.addCleanup(stack.pop_all().close)
        self.service=t.Studio()
        self.addCleanup(self.service.close)
        self.addCleanup(self.lift.set)

    def archive(self,version):
        with zipfile.ZipFile(self.source,'w') as out:
            for rel,payload in {'MiSTer':version,'menu.rbf':b'menu','linux/uboot.img':self.boot,
                                'linux/linux.img':b'linux','linux/zImage_dtb':b'image',
                                'games/test':bytes(range(256))}.items():
                out.writestr('content/'+rel,payload)

    def card(self,num):
        disk='disk'+str(num)
        serial=len(self.paths)
        cid=t.token([disk,serial])
        path=self.base/('MiSTer_Data '+str(serial))
        path.mkdir()
        self.cards[disk]={'disk':disk,'service':serial,'size':(32+16*num)*10**9,'identity':cid}
        self.paths[cid]=path
        return {'disk':disk,'cid':cid}

    def select(self,disk,cid):
        card=self.cards[disk]
        if card['identity']!=cid: raise ValueError('O cartão foi trocado.')
        return card,{'id':cid,'label':'MiSTer_Data'},[]

    def list_cards(self,exclude=()):
        return [{'disk':d,'id':c['identity']} for d,c in self.cards.items() if d not in exclude]

    def same(self,card):
        self.assertEqual(card,self.cards[card['disk']])

    def mount(self,card,uuid):
        self.same(card)
        self.assertEqual(uuid,card['identity'])
        return self.paths[uuid]

    def launch(self,*args):
        unit=t._streaming.job
        allowed=[('/bin/sync',),(t.DU,'unmount',unit.disk+'s1'),
                 (t.DU,'mount',unit.disk+'s1'),(t.DU,'eject',unit.disk)]
        self.assertIn(args,allowed)
        self.calls.append((unit.cid,args))

    @contextlib.contextmanager
    def auth(self,items,notify,abort,options):
        self.assertFalse(abort())
        notify('Autorização confirmada',.01,'simulação')
        sessions={c['disk']:(Mock(),cid) for c,cid in items}
        self.on_auth()
        yield sessions

    def install_boot_stub(self,card,cid,image,session):
        self.assertEqual(image,self.boot)
        self.assertEqual(session[1],cid)
        self.assertEqual(t._streaming.job.cid,cid)
        self.assertEqual(card['identity'],cid)
        t._streaming.job.touched=True
        return cid

    def transfer(self,src,dst,manifest,dirs,total,verify,guard):
        if not verify: self.before_copy(t._streaming.job.disk)
        return self.real_transfer(src,dst,manifest,dirs,total,verify,guard)

    def pause_second(self,disk):
        if disk=='disk2':
            self.paused.set()
            self.assertTrue(self.lift.wait(12),'A segunda via não foi desbloqueada.')

    def request(self,rows,job='batch',op='write',**overrides):
        payload=dict(job=job,op=op,source=str(self.source),items=rows,approved='APAGAR')
        payload.update(overrides)
        self.service.handle(payload)

    def output(self):
        with t._event_lock:
            return [json.loads(line) for line in self.writer.getvalue().splitlines()]

    def wait(self,*disks):
        limit=time.monotonic()+10
        while time.monotonic()<limit:
            with self.service.lock:
                keys=set(self.service.running)
                if not self.service.scanning and not (keys.intersection(disks) if disks else keys):
                    return
            time.sleep(.005)
        self.fail('O pedido não terminou — '+str(keys))

    def result(self,row,kind,job='batch'):
        events=[e for e in self.output() if e.get('cid')==row['cid'] and e.get('job')==job]
        terminal=[e for e in events if e['kind'] in ('verified','done','error','cancelled')]
        self.assertEqual([e['kind'] for e in terminal],[kind],events[-3:])
        return terminal[0]

    def test_parallel_install_one_origin_and_one_prompt(self):
        rows=[self.card(n) for n in range(1,5)]
        barrier=threading.Barrier(len(rows),timeout=6)
        self.before_copy=lambda disk:barrier.wait()
        self.request(rows)
        self.wait()
        self.assertEqual(self.authorize.call_count,1)
        self.assertEqual(self.prepare.call_count,1)
        self.assertEqual(self.install_boot.call_count,len(rows))
        events=self.output()
        for e in events:
            self.assertEqual(e['job'],'batch')
            self.assertIn(e['cid'],{r['cid'] for r in rows})
        for row in rows:
            path=self.paths[row['cid']]
            done=self.result(row,'done')
            self.assertEqual(done['bytes'],sum(p.stat().st_size for p in path.rglob('*') if p.is_file()))
            self.assertEqual((path/'MiSTer').read_bytes(),b'Version A')
            self.assertIn((row['cid'],(t.DU,'eject',row['disk'])),self.calls)
            self.assertEqual({e['phase'] for e in events if e['cid']==row['cid'] and e.get('speed',0)>0},
                             {'A copiar a MiSTer','A verificar o cartão'})

    def test_separate_jobs_keep_their_options(self):
        a,b=self.card(1),self.card(2)
        self.before_copy=self.pause_second
        self.request([a,b],eraseMode='quick',verification='off')
        self.assertTrue(self.paused.wait(6))
        self.wait('disk1')
        self.result(a,'done')
        c=self.card(1)
        self.request([c],job='full')
        self.wait('disk1')
        self.result(c,'done','full')
        self.lift.set()
        self.wait()
        self.result(b,'done')
        self.assertEqual([call.kwargs['options'] for call in self.authorize.call_args_list],
                         [('quick','off'),('full','full')])
        for row in (a,b,c):
            commands=[args for cid,args in self.calls if cid==row['cid']]
            self.assertIn(('/bin/sync',),commands)
            self.assertIn((t.DU,'eject',row['disk']),commands)
            self.assertEqual((t.DU,'mount',row['disk']+'s1') in commands,row==c)
            self.assertEqual(any(e['phase']=='A verificar o cartão' for e in self.output()
                                 if e.get('cid')==row['cid']),row==c)

    def test_cancel_one_lane_without_affecting_another(self):
        a,b=self.card(1),self.card(2)
        self.before_copy=self.pause_second
        self.request([a,b])
        self.assertTrue(self.paused.wait(6))
        self.service.handle(dict(op='cancel',job='batch',cid=b['cid']))
        self.lift.set()
        self.wait()
        self.result(a,'done')
        message=self.result(b,'cancelled')
        self.assertIn('incompleto',message['detail'])
        self.assertFalse(any(cid==b['cid'] for cid,args in self.calls))

    def test_reinsert_while_another_lane_remains_active(self):
        a,b=self.card(1),self.card(2)
        self.before_copy=self.pause_second
        self.request([a,b])
        self.assertTrue(self.paused.wait(6))
        self.wait('disk1')
        self.result(a,'done')
        with self.assertRaises(ValueError): self.request([b],job='conflict')
        with self.assertRaises(ValueError): self.service.handle({'op':'release'})
        c=self.card(1)
        self.service.handle({'op':'list'})
        self.wait('disk1')
        scanned=[e['cards'] for e in self.output() if e['kind']=='cards']
        self.assertEqual(scanned,[[{'disk':'disk1','id':c['cid']}]])
        self.request([c],job='next')
        self.wait('disk1')
        self.result(c,'done','next')
        self.assertEqual(self.authorize.call_count,2)
        self.assertEqual(self.prepare.call_count,1)
        self.assertFalse(self.lift.is_set())
        self.lift.set()
        self.wait()
        self.result(b,'done')

    def test_stale_device_after_prompt_stops_only_that_lane(self):
        a,b=self.card(1),self.card(2)
        self.on_auth=lambda:self.card(2)
        self.request([a,b])
        self.wait()
        self.result(a,'done')
        self.assertIn('trocado',self.result(b,'error')['detail'])
        self.assertEqual(self.install_boot.call_count,1)
        self.assertFalse(list(self.paths[b['cid']].iterdir()))

    def test_validation_receipt_and_changed_source(self):
        a=self.card(1)
        self.request([a],op='validate',job='check')
        self.wait()
        receipt=self.result(a,'verified','check')['receipt']
        self.authorize.assert_not_called()
        self.archive(b'Version B changed')
        self.request([dict(a,receipt=receipt)],job='changed')
        self.wait()
        self.assertIn('mudou',self.result(a,'error','changed')['detail'])
        self.service.handle({'op':'release'})
        self.request([dict(a,receipt=receipt)],job='stale')
        self.wait()
        self.assertIn('mudou',self.result(a,'error','stale')['detail'])
        self.install_boot.assert_not_called()
        self.assertFalse(self.calls)
        self.assertEqual(self.prepare.call_count,2)

    def test_duplicate_targets_approval_and_upper_limit(self):
        a,b=self.card(1),self.card(2)
        for items in ([a,a],[a,dict(b,cid=a['cid'])],[a,dict(b,disk=a['disk'])],
                      [],[self.card(n) for n in range(3,12)]):
            with self.assertRaises(ValueError):
                self.request(items)
        with self.assertRaises(ValueError):
            self.request([a],approved='sim')
        self.assertFalse(self.service.running)
        self.authorize.assert_not_called()
        self.install_boot.assert_not_called()


    def test_cancel_during_preflight_releases_only_that_reader(self):
        a,b=self.card(1),self.card(2)
        self.before_copy=self.pause_second
        def early_cancel(disk,cid):
            if disk=='disk1':
                self.service.handle(dict(op='cancel',job='batch',cid=cid))
            return self.select(disk,cid)
        with patch.object(t,'select',side_effect=early_cancel):
            self.request([a,b])
            self.assertTrue(self.paused.wait(6))
            with self.service.lock:
                self.assertNotIn('disk1',self.service.running)
            self.assertIn('intacto',self.result(a,'cancelled')['detail'])
            self.lift.set()
            self.wait()
            self.result(b,'done')
            self.assertEqual(self.install_boot.call_count,1)



    def test_change_source_during_initial_hashing(self):
        origin=t.Origin()
        with zipfile.ZipFile(self.source) as z:
            z.extractall(self.base/'extracted')
        root=self.base/'extracted'/'content'
        def on_stage(phase,fraction,detail):
            if phase=='Origem verificada': (root/'MiSTer').write_bytes(b'Version B')
        with self.assertRaisesRegex(ValueError,'mudou'):
            origin.get(root,on_stage)
        self.assertIsNone(origin.source)
        self.install_boot.assert_not_called()

if __name__=='__main__': unittest.main()
