"""Formatação sem instalação, com cartão em memória e utilitários simulados."""
import contextlib
import io
import json
import plistlib
import socket
import threading
import tempfile
from pathlib import Path
import unittest
import uuid
from unittest.mock import Mock, patch

import tools as t


class FormatChecks(unittest.TestCase):
    def setUp(self):
        self.stack=stack=contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.data=b'K'*(2*t.MIB+512)
        self.device=io.BytesIO(self.data)
        self.card=dict(disk='disk7',size=len(self.data),service=88,reader='demo',bus='SD')
        self.cid=t.token([self.card,'layout'])
        self.row=dict(disk='disk7',cid=self.cid)
        self.request=dict(op='fullFormat',items=[self.row],approved='APAGAR',job=str(uuid.uuid4()),language='en')
        self.volume=dict(DeviceIdentifier='disk7s1',PartitionMapPartitionOffset=512,Size=len(self.data)-512,VolumeName='MISTER_SD',
                         VolumeUUID='demo',MountPoint='/Volumes/MISTER_SD',FilesystemType='exfat')
        self.devices=['disk7','disk7s1']
        self.calls=[]
        self.events=[]
        self.mounted=True
        self.swap=False
        self.cancel=False
        self.corrupt=False
        self.verify_error=False
        self.busy_count=0
        self.on_busy=lambda:None
        self.after_sync=lambda:None
        self.mounted_after_partition=True
        self.mount_succeeds=True
        self.final_sync=False
        self.studio=t.Studio()

        def stub(name,**kw):
            return stack.enter_context(patch.object(t,name,**kw))

        def raw(card,mode):
            self.assertEqual(card,self.card)
            self.assertFalse(self.mounted)
            return contextlib.nullcontext(self.device)

        def launch(*args):
            if args==('/bin/sync',):
                if any(a[0]=='partitionDisk' for a in self.calls):
                    self.final_sync=True
                    self.after_sync()
                if self.corrupt:
                    self.device.seek(0)
                    self.device.write(b'x')
                return b''
            self.assertEqual(args[0],t.DU)
            self.calls.append(args[1:])
            if args[1:]==('unmountDisk','disk7'): self.mounted=False
            elif args[1:]==('mountDisk','disk7'): self.mounted=True
            elif args[1:]==('partitionDisk','disk7','MBR','ExFAT','MISTER_SD','R'):
                self.assertFalse(self.mounted)
                self.assertEqual(self.device.getvalue(),self.data if self.request.get('eraseMode')=='quick' else bytes(len(self.data)))
                self.mounted=self.mounted_after_partition
            elif args[1:]==('mount','disk7s1'):
                self.assertFalse(self.mounted)
                self.mounted=self.mount_succeeds
            elif args[1:]==('list','-plist','disk7'):
                return plistlib.dumps(dict(AllDisks=self.devices))
            elif args[1:]==('verifyVolume','disk7s1'):
                self.assertTrue(self.mounted)
                if self.busy_count:
                    self.busy_count-=1
                    self.on_busy()
                    raise t._VolumeBusy('exFAT (-69673)')
                if self.verify_error: raise ValueError('bad exfat')
            else: self.fail(args)
            return b''

        def event(kind,**kw):
            self.events.append((kind,kw))
            if self.cancel and kw.get('phase')=='A formatar o cartão completo':
                self.studio.cancel(self.request['job'],self.cid)

        self.snapshots=[]
        snapshot=t.snapshot
        def fresh(disk):
            result=snapshot(disk)
            self.snapshots.append((self.final_sync,result))
            return result
        stub('snapshot',side_effect=fresh)
        self.select=stub('select',return_value=(self.card,{},[]))
        self.physical=stub('physical',return_value=(self.card,{}))
        stub('partition',side_effect=lambda card,suffix:self.volume if self.mounted else dict(self.volume,MountPoint=''))
        stub('info',side_effect=lambda key:dict(Content='FDisk_partition_scheme') if key=='disk7'
             else dict(DeviceIdentifier='disk7s1'))
        stub('launch',side_effect=launch)
        stub('_lock_disk',side_effect=lambda d:contextlib.nullcontext())
        stub('_mounted',side_effect=lambda d:self.mounted)
        self.raw=stub('_raw_device',side_effect=raw)
        self.auth=stub('authorize_batch',side_effect=self.authorize)
        stub('emit',side_effect=event)
        stack.enter_context(patch.object(t.subprocess,'Popen',side_effect=AssertionError('real process')))
        self.banned=[stub(key,side_effect=AssertionError(key)) for key in (
            'prepare_source','install_boot','install','_raw_boot','flash_receiver','backup_helper','_access_helper')]
        stack.callback(self.studio.close)

    @contextlib.contextmanager
    def authorize(self,items,notify,abort,purpose,options):
        self.assertEqual(items,[(self.card,self.cid)])
        self.assertEqual(purpose,'format')
        if self.swap: self.select.side_effect=ValueError('changed')
        a,b=socket.socketpair()
        for s in (a,b): s.settimeout(3)
        def run():
            t._streaming.purpose='format'
            t._streaming.options=options
            t._streaming.ack=True
            with b,b.makefile('rb') as wire:
                try: t._helper_run(b,wire,t.token(self.card),'disk7')
                except (OSError,ValueError) as exc:
                    with contextlib.suppress(OSError): t._send(b,error=str(exc))
        thread=threading.Thread(target=run)
        thread.start()
        try:
            with a,a.makefile('rb') as wire:
                yield {'disk7':(a,wire)}
        finally:
            thread.join(4)
            self.assertFalse(thread.is_alive())

    def submit(self,expected):
        self.studio.handle(self.request)
        self.studio.pool.shutdown(wait=True)
        self.assertFalse(self.studio.running)
        self.assertEqual(self.events[-1][0],expected,self.events)
        for banned in self.banned: banned.assert_not_called()
        self.assertNotIn('eject',[a[0] for a in self.calls])
        self.assertNotIn('Já podes retirar o cartão.',repr(self.events))
        self.assertNotIn('A ejetar o cartão',repr(self.events))
        if expected=='done':
            self.assertTrue(self.final_sync)
            synced,(current,row,volumes)=self.snapshots[-1]
            self.assertTrue(synced)
            self.assertEqual(current,self.card)
            self.assertEqual(row['label'],'MISTER_SD')
            self.assertNotEqual(row['id'],self.cid)
            self.assertEqual(self.events[-1][1]['mountedID'],row['id'])
            self.assertTrue(volumes[1]['MountPoint'])
            self.assertTrue(self.mounted)
            self.assertEqual(self.events[-2][1]['phase'],'A confirmar a montagem')
            self.assertEqual(self.events[-1][1]['phase'],'Cartão formatado e montado')
            self.assertTrue(self.events[-1][1]['detail'].endswith('Usa Ejetar ou o Finder antes de retirar o cartão.'))
        else:
            self.assertNotIn('done',[kind for kind,kw in self.events])
            self.assertFalse(any('mountedID' in fields for _,fields in self.events))

    def test_quick_off_checks_geometry_and_stays_mounted(self):
        self.request.update(eraseMode='quick',verification='off')
        self.submit('done')
        self.assertEqual([a[0] for a in self.calls],['unmountDisk','partitionDisk','list','list'])
        self.assertIn('Sem verificação',self.events[-1][1]['detail'])

    def test_quick_full_mounts_if_needed_after_partition(self):
        self.request.update(eraseMode='quick',verification='full')
        self.mounted_after_partition=False
        self.submit('done')
        self.assertEqual(self.calls.count(('mount','disk7s1')),1)
        self.assertLess(self.calls.index(('mount','disk7s1')),self.calls.index(('verifyVolume','disk7s1')))

    def test_full_off_still_confirms_mount_after_sync(self):
        self.request.update(eraseMode='full',verification='off')
        self.submit('done')
        self.assertNotIn(('verifyVolume','disk7s1'),self.calls)
        self.assertNotIn(('mount','disk7s1'),self.calls)
        self.assertEqual(self.calls[-1],('list','-plist','disk7'))

    def test_mounted_again_after_volume_check(self):
        self.after_sync=lambda:setattr(self,'mounted',False)
        self.submit('done')
        self.assertEqual(self.calls[-2:],[('mount','disk7s1'),('list','-plist','disk7')])

    def test_mount_unconfirmed_is_not_success(self):
        self.after_sync=lambda:setattr(self,'mounted',False)
        self.mount_succeeds=False
        self.submit('error')
        self.assertEqual(self.calls.count(('mount','disk7s1')),1)

    def test_changed_volume_never_remounted(self):
        def change():
            self.mounted=False
            self.volume.update(VolumeUUID='changed')
        self.after_sync=change
        self.submit('error')
        self.assertNotIn(('mount','disk7s1'),self.calls)

    def test_renamed_volume_after_sync_is_rejected(self):
        self.after_sync=lambda:self.volume.update(VolumeName='OTHER')
        self.submit('error')

    def test_swapped_card_after_sync_is_rejected(self):
        self.request.update(eraseMode='quick',verification='off')
        self.after_sync=lambda:setattr(self.physical,'return_value',(dict(self.card,service=99),{}))
        self.submit('error')
        self.assertNotIn(('mount','disk7s1'),self.calls)

    def test_quick_refuses_bad_layout_even_when_off(self):
        self.request.update(eraseMode='quick',verification='off')
        self.devices.append('disk7s2')
        self.submit('error')

    def test_quick_data_checks_volume_after_automount(self):
        @contextlib.contextmanager
        def remount(card,mode):
            yield self.device
            self.mounted=True
        self.raw.side_effect=remount
        self.request.update(eraseMode='quick',verification='data')
        self.submit('done')
        self.assertEqual([a[0] for a in self.calls],
                         ['unmountDisk','unmountDisk','partitionDisk','list','verifyVolume','list'])

    def test_full_data_skips_zero_readback(self):
        self.request.update(verification='data')
        self.submit('done')
        self.assertNotIn('A conferir a formatação',[kw['phase'] for _,kw in self.events])
        self.assertIn(('verifyVolume','disk7s1'),self.calls)

    def test_complete(self):
        self.submit('done')
        self.assertEqual(self.events[-1][1]['bytes'],0)
        self.assertEqual([a[0] for a in self.calls],
                         ['unmountDisk','partitionDisk','list','verifyVolume','list'])
        self.assertEqual([a.args[1] for a in self.raw.call_args_list],['r+b'])
        progress=[kw['fraction'] for _,kw in self.events]
        self.assertEqual(progress,sorted(progress))

    def test_probe_never_releases_writable_device_before_zeroing(self):
        @contextlib.contextmanager
        def guarded_open(card,mode):
            self.assertFalse(self.mounted)
            yield self.device
            # A libertação com a tabela original intacta provoca automontagem.
            if self.device.getvalue()[:512]==self.data[:512]:
                self.mounted=True
        self.raw.side_effect=guarded_open
        self.submit('done')
        self.assertEqual(self.raw.call_count,1)

    def test_mounted_before_first_write_is_refused(self):
        @contextlib.contextmanager
        def remounted(card,mode):
            self.mounted=True
            yield self.device
        self.raw.side_effect=remounted
        self.submit('error')
        self.assertEqual(self.device.getvalue(),self.data)

    def test_reject_non_confirmed_packets(self):
        missing=dict(self.request)
        del missing['approved']
        illegal=[dict(approved=''),dict(approved=True),dict(source='/tmp/example'),dict(format='image'),
                 dict(items=[self.row]*2),dict(job='bad'),dict(items=[dict(self.row,disk='disk0')]),
                 dict(protectSource=None),dict(protectSource='relative'),dict(protectSource='/dev/\x00'),
                 dict(items=[dict(self.row,receipt='x')])]
        for req in [missing]+[dict(self.request,**change) for change in illegal]:
            with self.assertRaises(ValueError): self.studio.handle(req)
        self.auth.assert_not_called()
        self.raw.assert_not_called()

    def test_protect_existing_source_on_target(self):
        with tempfile.TemporaryDirectory() as root:
            image=Path(root)/'selected.img'
            image.touch()
            self.request['protectSource']=str(image)
            self.select.return_value=(self.card,{},[dict(MountPoint=root)])
            self.submit('error')
        self.assertIn('mesmo cartão',self.events[-1][1]['detail'])
        self.auth.assert_not_called()
        self.raw.assert_not_called()
        self.assertEqual(self.calls,[])

    def test_protect_source_redirected_during_prompt(self):
        with tempfile.TemporaryDirectory() as root:
            target=Path(root)/'target'
            target.mkdir()
            path=Path(root)/'external'
            self.request['protectSource']=str(path/'selected.img')
            def select(*args):
                if self.auth.called:
                    path.symlink_to(target,target_is_directory=True)
                return self.card,{},[dict(MountPoint=str(target))]
            self.select.side_effect=select
            self.submit('error')
        self.assertIn('mesmo cartão',self.events[-1][1]['detail'])
        self.auth.assert_called_once()
        self.raw.assert_not_called()
        self.assertEqual(self.calls,[])

    def test_missing_source_elsewhere_is_not_required(self):
        with tempfile.TemporaryDirectory() as root:
            self.request['protectSource']=str(Path(root)/'external'/'gone.img')
            self.select.return_value=(self.card,{},[dict(MountPoint=str(Path(root)/'target'))])
            self.submit('done')
        self.assertNotIn(self.request['protectSource'],repr(self.auth.call_args))
        self.assertEqual(next(kw['detail'] for _,kw in self.events if kw['phase']=='A criar o volume exFAT'),
                         'MISTER_SD · exFAT')

    def test_external_source_stays_local(self):
        with tempfile.TemporaryDirectory() as root:
            self.request['protectSource']=root
            with patch.object(t,'check_source_location',wraps=t.check_source_location) as check:
                self.submit('done')
                self.assertEqual(check.call_count,2)
        self.assertNotIn(root,repr(self.auth.call_args))

    def test_unsupported_helper_request(self):
        self.mounted=False
        for purpose,task in [('access','format'),('unknown','format'),('format','boot'),
                             ('format','full'),('format','image'),('image','format'),('mister','format')]:
            self.device.seek(0)
            stream=io.BytesIO(b'{"task":"probe"}\n'+json.dumps({'task':task}).encode())
            with patch.object(t._streaming,'purpose',purpose,create=True),self.assertRaises(ValueError):
                t._helper_run(Mock(),stream,t.token(self.card),'disk7')
            self.assertEqual(self.device.getvalue(),self.data)

    def test_readback_failure(self):
        self.corrupt=True
        self.submit('error')
        self.assertEqual(self.calls,[('unmountDisk','disk7')])

    def test_swap_during_prompt(self):
        self.swap=True
        self.submit('error')
        self.assertEqual(self.calls,[])
        self.raw.assert_not_called()

    def test_access_denied(self):
        self.raw.side_effect=PermissionError(1,'denied','/dev/rdisk7')
        self.submit('error')
        self.assertEqual(self.calls,[('unmountDisk','disk7'),('mountDisk','disk7')])
        self.assertEqual(self.device.getvalue(),self.data)

    def test_cancel_before_first_sector(self):
        self.cancel=True
        self.submit('cancelled')
        self.assertEqual(self.device.getvalue(),self.data)

    def test_bad_layout(self):
        self.devices.append('disk7s2')
        self.submit('error')
        self.assertNotIn(('verifyVolume','disk7s1'),self.calls)

    def test_wrong_label(self):
        self.volume['VolumeName']='wrong'
        self.submit('error')
        self.assertNotIn(('verifyVolume','disk7s1'),self.calls)

    def test_volume_check_failure(self):
        self.verify_error=True
        self.submit('error')
        self.assertEqual(self.calls.count(('verifyVolume','disk7s1')),1)

    def test_temporary_busy_rechecks_same_volume_no_second_erase(self):
        self.busy_count=1
        self.request.update(eraseMode='quick',verification='full')
        self.submit('done')
        self.assertEqual([c[0] for c in self.calls],
                         ['unmountDisk','partitionDisk','list','verifyVolume','list','verifyVolume','list'])
        self.assertEqual(self.auth.call_count,1)
        self.assertEqual(self.device.getvalue(),self.data)

    def test_busy_twice_never_reports_success(self):
        self.busy_count=2
        self.submit('error')
        self.assertEqual(self.calls.count(('verifyVolume','disk7s1')),2)
        self.assertEqual(sum(c[0]=='partitionDisk' for c in self.calls),1)
        self.assertIn('-69673',self.events[-1][1]['detail'])

    def test_busy_swap_must_not_verify_replacement(self):
        self.busy_count=1
        self.on_busy=lambda:self.volume.update(VolumeUUID='other')
        self.submit('error')
        self.assertEqual(self.calls.count(('verifyVolume','disk7s1')),1)

    def test_busy_unmounted_volume_not_forced_or_remounted(self):
        self.busy_count=1
        self.on_busy=lambda:setattr(self,'mounted',False)
        self.submit('error')
        self.assertEqual(self.calls.count(('verifyVolume','disk7s1')),1)
        self.assertNotIn(('mount','disk7s1'),self.calls)

    def test_busy_cancel_prevents_second_attempt(self):
        self.busy_count=1
        self.on_busy=lambda:self.studio.cancel(self.request['job'],self.cid)
        self.submit('cancelled')
        self.assertEqual(self.calls.count(('verifyVolume','disk7s1')),1)

    def test_prompt(self):
        for lang,notice in [('pt','Apagar'),('en','Erase'),('fr','Effacer'),('es','Borrar')]:
            with patch.object(t._streaming,'language',lang,create=True):
                prompt=t._batch_prompt([(self.card,self.cid)],'format')
                self.assertIn(notice,prompt)
                self.assertIn('MISTER_SD',prompt)
                self.assertIn('disk7',prompt)
                self.assertNotIn(self.cid,prompt)
        with self.assertRaises(ValueError):
            t._batch_prompt([(self.card,self.cid)],'invalid')
