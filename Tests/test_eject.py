"""Manual ejection with synthetic disk metadata. No processes, real devices or grants."""
import contextlib
import io
import json
from pathlib import Path
import plistlib
import sys
import unittest
from unittest.mock import call, patch

import tools as t


class ManualEject(unittest.TestCase):
    def setUp(self):
        stack=contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.engine=t.Studio()
        stack.callback(self.engine.close)
        self.card=dict(disk='disk7',size=32*10**9,service=7,reader='SD',bus='USB')
        self.whole=dict(DeviceIdentifier='disk7',Content='FDisk_partition_scheme')
        self.volume=dict(DeviceIdentifier='disk7s1',VolumeName='MISTER_SD',FilesystemType='exfat',
                         ParentWholeDisk='disk7',DeviceBlockSize=512,VolumeUUID='uuid')
        self.layout=plistlib.dumps({'AllDisks':['disk7','disk7s1']})
        self.locked=False
        self.returncode=0

        def stub(obj,key,**options):
            return stack.enter_context(patch.object(obj,key,**options))

        @contextlib.contextmanager
        def lock(disk):
            self.assertEqual(disk,'disk7')
            self.locked=True
            try: yield
            finally: self.locked=False

        self.lock=stub(t,'_lock_disk',side_effect=lock)
        self.hw=stub(t,'physical',return_value=(self.card,self.whole))
        self.process=stub(t.subprocess,'run',side_effect=self.simulate)
        self.forbidden=[stub(t,k,side_effect=AssertionError(k))
                        for k in ('_mac_authorization','authorize_batch','_raw_device','_open_card_fd','_helper_run')]
        self.forbidden.append(stub(t.subprocess,'Popen',side_effect=AssertionError('unexpected process')))
        self.addCleanup(self.check_forbidden)
        self.response=stub(t,'emit')
        with lock('disk7'):
            cid=t.snapshot('disk7')[1]['id']
        self.process.reset_mock()
        self.hw.reset_mock()
        self.request=dict(op='eject',job='EF12bB1f-f826-46a8-BD53-F5Ef6c1f19Bb',cid=cid,disk='disk7',language='pt')

    def simulate(self,args,**kwargs):
        self.assertTrue(self.locked)
        if args==(t.DU,'list','-plist','disk7'):
            return t.subprocess.CompletedProcess(args,0,stdout=self.layout)
        if args==(t.DU,'info','-plist','disk7s1'):
            return t.subprocess.CompletedProcess(args,0,stdout=plistlib.dumps(self.volume))
        self.assertEqual(args,(t.DU,'eject','disk7'))
        return t.subprocess.CompletedProcess(args,self.returncode,stdout=b'',stderr=b'volume busy')

    def check_forbidden(self):
        for fn in self.forbidden: fn.assert_not_called()

    def ejects(self):
        return [c.args[0] for c in self.process.call_args_list if c.args[0][1]=='eject']

    def answer(self,state):
        self.engine.handle(self.request)
        self.response.assert_called_once()
        args=self.response.call_args
        self.assertEqual(args.args,('ejected',))
        self.assertEqual(set(args.kwargs),{'job','cid','state','detail'})
        for key in ('job','cid'): self.assertEqual(args.kwargs[key],self.request[key])
        self.assertEqual(args.kwargs['state'],state)
        self.assertTrue(args.kwargs['detail'])
        self.assertFalse(self.locked)
        self.assertFalse(self.engine.running)
        return args.kwargs['detail']

    def test_normal_diskutil_only_and_source_cache_unchanged(self):
        self.engine.source=Path(__file__)
        self.engine.variant='image'
        original=self.engine.origin
        self.engine.clone_ticket=('old',)
        with patch.object(original,'clear') as clear:
            self.assertEqual(self.answer('done'),'Cartão ejetado.')
            clear.assert_not_called()
        self.assertEqual(self.engine.source,Path(__file__))
        self.assertEqual(self.engine.variant,'image')
        self.assertIs(self.engine.origin,original)
        self.assertIsNone(self.engine.clone_ticket)
        self.lock.assert_called_once_with('disk7')
        self.assertEqual(self.ejects(),[(t.DU,'eject','disk7')])
        self.assertEqual(self.hw.call_args_list,[call('disk7'),call('disk7')])

    def test_changed_layout_rejected(self):
        self.volume['VolumeUUID']='replaced'
        self.assertIn('trocado',self.answer('error'))
        self.assertFalse(self.ejects())

    def test_same_identifier_in_replaced_reader_rejected(self):
        self.hw.side_effect=[(self.card,self.whole),(dict(self.card,service=8),self.whole)]
        self.assertIn('mudou',self.answer('error'))
        self.assertFalse(self.ejects())

    def test_protected_volume_rejected(self):
        self.volume['VolumeName']='Backup'
        self.assertIn('protegido',self.answer('error'))
        self.assertFalse(self.ejects())

    def test_live_source_on_target_rejected(self):
        self.volume['MountPoint']=str(Path(__file__).parent)
        self.engine.source=Path(__file__)
        self.assertIn('mesmo cartão',self.answer('error'))
        self.assertFalse(self.ejects())

    def test_no_force_or_retry_on_diskutil_failure(self):
        self.returncode=1
        detail=self.answer('error')
        self.assertIn('Ejeção não confirmada.',detail)
        self.assertIn('volume busy',detail)
        self.assertEqual(self.ejects(),[(t.DU,'eject','disk7')])

    def test_reader_in_use_by_another_window(self):
        self.lock.side_effect=ValueError('Este leitor já está ocupado noutra janela.')
        self.assertIn('ocupado',self.answer('error'))
        self.hw.assert_not_called()
        self.process.assert_not_called()

    def test_no_eject_during_scan_or_any_other_operation(self):
        self.engine.scanning=True
        with self.assertRaises(ValueError): self.engine.handle(self.request)
        self.engine.scanning=False
        self.engine.running['disk2']=t.Unit('other',dict(disk='disk2',cid='b'*64))
        with self.assertRaises(ValueError): self.engine.handle(self.request)
        self.lock.assert_not_called()
        self.process.assert_not_called()

    def test_strict_request_shape(self):
        for key,values in {'job':['bad','',None,1],'language':['de',False,[]],
                           'cid':['A'*64,'a'*63,'',None,[]],
                           'disk':['disk0','disk7s1','/dev/disk7','disk7; eject','disk01','disk١',None,[]],
                           'approved':['APAGAR'],'items':[[]],'verification':['off'],'force':[True]}.items():
            for value in values:
                with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                    self.engine.handle(dict(self.request,**{key:value}))
        for missing in self.request:
            with self.subTest(missing=missing),self.assertRaises(ValueError):
                self.engine.handle({k:v for k,v in self.request.items() if k!=missing})
        self.lock.assert_not_called()
        self.process.assert_not_called()

    def test_invalid_session_request_preserves_job_id(self):
        payload=dict(self.request,disk='disk7s1')
        with patch.object(sys,'stdin',io.StringIO(json.dumps(payload)+'\n')):
            t.studio_session()
        self.response.assert_called_once_with('rejected',job=payload['job'],detail='Identificação inválida.')
        self.process.assert_not_called()


if __name__=='__main__': unittest.main()


class DiscoveryDeadline(unittest.TestCase):
    def test_only_passive_identification_is_bounded(self):
        with patch.object(t.subprocess,'run') as run:
            run.return_value.returncode=0
            run.return_value.stdout=b'OK'
            t._streaming.discovering=True
            try:
                for op in ('list','info','eject','unmountDisk','partitionDisk'):
                    t.launch(t.DU,op,'fake')
                    self.assertEqual(run.call_args.kwargs['timeout'],12 if op in ('info','list') else None)
            finally:
                t._streaming.discovering=False
            t.launch(t.DU,'info','fake')
            self.assertIsNone(run.call_args.kwargs['timeout'])

    def test_stalled_metadata_does_not_claim_card_absent(self):
        with patch.object(t.subprocess,'run',side_effect=t.subprocess.TimeoutExpired('fake',12)):
            t._streaming.discovering=True
            try:
                with self.assertRaisesRegex(RuntimeError,'identificar os discos'):
                    t.list_cards()
            finally:
                t._streaming.discovering=False
