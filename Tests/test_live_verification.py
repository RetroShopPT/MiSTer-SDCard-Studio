"""Interrupt only the optional destination pass using simulated cards and local files."""
import contextlib
import hashlib
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import tools as t


class LiveReadback(unittest.TestCase):
    def setUp(self):
        stack=contextlib.ExitStack()
        self.addCleanup(stack.close)
        temp=Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.source=temp/'source'
        self.target=temp/'target'
        self.source.mkdir()
        self.target.mkdir()
        self.data=b'0123456789abcdef'*4096
        (self.source/'MiSTer').write_bytes(self.data)
        self.manifest={'MiSTer':hashlib.sha256(self.data).hexdigest()}
        self.service=t.Studio()
        stack.callback(self.service.close)
        self.unit=t.Unit('batch',dict(disk='disk2',cid='a'*64),('quick','full'))
        self.service.running[self.unit.disk]=self.unit
        self.card=dict(disk=self.unit.disk)
        self.events=[]
        self.on_event=lambda event:None
        self.on_call=lambda args:None

        def event(kind,**fields):
            row=dict(kind=kind,**fields)
            self.events.append(row)
            self.on_event(row)

        def stub(obj,name,**kw):
            return stack.enter_context(patch.object(obj,name,**kw))
        stub(t._streaming,'job',new=self.unit,create=True)
        stub(t.subprocess,'Popen',side_effect=AssertionError('external command'))
        stub(t,'_raw_device',side_effect=AssertionError('physical device'))
        stub(t,'_mac_authorization',side_effect=AssertionError('authorization'))
        stub(t,'emit',side_effect=event)
        stub(t,'mount_data',return_value=self.target)
        stub(t,'same')
        self.launch=stub(t,'launch',side_effect=lambda *args:self.on_call(args))

    def control(self,enabled,**extra):
        req=dict(op='setReadback',job=self.unit.key,cid=self.unit.cid,enabled=enabled)
        req.update(extra)
        self.service.handle(req)

    def run_install(self):
        t.install(self.card,'uuid',self.source,self.manifest,[],len(self.data))

    def check_result(self,verified):
        end=self.events[-1]
        self.assertEqual(end['kind'],'done')
        self.assertIs(end['readback'],verified)
        self.assertEqual('Sem verificação do destino.' in end['detail'],not verified)
        self.assertIn('Limpeza concluída',[e['phase'] for e in self.events])
        self.assertEqual((self.target/'MiSTer').read_bytes(),self.data)
        self.launch.assert_any_call('/bin/sync')
        self.launch.assert_called_with(t.DU,'eject',self.unit.disk)
        control=[e for e in self.events if e['kind']=='readback']
        self.assertEqual(control[0]['readbackStage'],'copy')
        self.assertEqual(control[-1]['readbackStage'],'closed')
        self.assertIs(control[-1]['readback'],verified)
        self.assertEqual(sum(e['readbackStage']=='closed' for e in control),1)
        self.assertTrue(all((e['job'],e['cid'])==(self.unit.key,self.unit.cid) for e in control))
        progress=[e['fraction'] for e in self.events if e['kind']=='progress']
        self.assertEqual(progress,sorted(progress))
        self.assertTrue(all(e['fraction']<=.78 for e in self.events if e['phase']=='A copiar a MiSTer'))

    def test_skip_during_copy(self):
        self.on_event=lambda row: self.control(False) if row['phase']=='A copiar a MiSTer' else None
        self.run_install()
        self.check_result(False)
        self.assertEqual(self.unit.options,('quick','full'))
        self.assertFalse(any(c.args[0]==t.DU and c.args[1]=='unmount' for c in self.launch.call_args_list))

    def test_toggle_during_copy_then_enable_at_sync(self):
        self.unit.options=('full','off')
        def changing(row):
            if row['phase']=='A copiar a MiSTer':
                self.control(True)
                self.control(False)
        self.on_event=changing
        self.on_call=lambda args:self.control(True) if args==('/bin/sync',) else None
        self.run_install()
        self.check_result(True)
        self.assertEqual(self.unit.options,('full','off'))
        self.launch.assert_any_call(t.DU,'mount','disk2s1')
        self.assertIn('A verificar o cartão',[e['phase'] for e in self.events])

    def test_stop_during_verification_of_large_file(self):
        real=t._file_at
        blocks=[]
        @contextlib.contextmanager
        def observe(root,name,write=False):
            with real(root,name,write) as stream:
                if write or self.unit.readback_stage!='verify':
                    yield stream
                else:
                    class Reader:
                        def fileno(_): return stream.fileno()
                        def read(_,size):
                            blocks.append(size)
                            if len(blocks)==2: self.control(False)
                            return stream.read(size)
                    yield Reader()
        with patch.object(t,'_file_at',side_effect=observe),patch.object(t,'_ms_chunk',1024):
            self.run_install()
        self.check_result(False)
        self.assertEqual(blocks,[1024,1024])
        self.assertFalse(self.unit.stop.is_set())

    def test_stop_at_transition_is_final(self):
        def stop(row):
            if row.get('readbackStage')=='verify':
                self.control(False)
                self.control(True)
        self.on_event=stop
        self.run_install()
        self.check_result(False)

    def test_invalid_stale_or_wrong_lane_controls_ignored(self):
        neighbor=t.Unit('batch',dict(disk='disk3',cid='b'*64))
        self.service.running[neighbor.disk]=neighbor
        self.control(False)
        self.assertFalse(self.events)
        with patch.object(t._streaming,'job',neighbor):
            t._readback_begin()
        t._readback_begin()
        for value in (0,1,'false',[],None,{}):
            self.control(value)
        for extra in (dict(cid='d'*64),dict(job='old'),dict(approved='APAGAR'),
                      dict(verification='off'),dict(language='pt'),dict(job=None)):
            self.control(False,**extra)
        self.assertTrue(self.unit.readback)
        self.assertEqual(len(self.events),2)
        worker=threading.Thread(target=self.control,args=(False,))
        worker.start()
        worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertFalse(t._readback_enter())
        self.assertTrue(neighbor.readback)
        self.control(True)
        self.assertFalse(t._readback_close(True))
        self.assertFalse(self.unit.readback)

    def test_late_stop_does_not_override_completed_read(self):
        t._readback_begin()
        self.assertTrue(t._readback_enter())
        self.assertTrue(t._readback_close(True))
        self.control(False)
        self.assertTrue(t._readback_close(False))
        self.assertTrue(self.unit.readback)
        self.assertEqual(len(self.events),3)

    def test_missing_or_changed_source_never_accepted(self):
        self.manifest['MiSTer']='0'*64
        self.on_event=lambda e:self.control(False) if e['phase']=='A copiar a MiSTer' else None
        with self.assertRaisesRegex(ValueError,'SHA-256 divergente'):
            self.run_install()
        self.assertNotIn('done',[e['kind'] for e in self.events])
        self.launch.assert_not_called()

    def test_corruption_is_not_a_successful_skip(self):
        def damage(args):
            if args==('/bin/sync',):
                (self.target/'MiSTer').write_bytes(b'changed')
        self.on_call=damage
        with self.assertRaisesRegex(ValueError,'SHA-256 divergente'):
            self.run_install()
        self.assertNotIn('done',[e['kind'] for e in self.events])
        self.assertNotIn('A ejetar o cartão',[e['phase'] for e in self.events])

    def test_full_cancel_still_wins(self):
        def cancel(row):
            if row['phase']=='A verificar o cartão':
                self.control(False)
                self.service.handle(dict(op='cancel',job=self.unit.key,cid=self.unit.cid))
        self.on_event=cancel
        with self.assertRaises(t.Cancelled):
            self.run_install()
        self.assertNotIn('done',[e['kind'] for e in self.events])
        self.assertNotIn('A ejetar o cartão',[e['phase'] for e in self.events])

    def test_ejection_failure_not_masked_when_skipped(self):
        def reject(args):
            if args==(t.DU,'eject','disk2'): raise OSError('eject failed')
        self.on_event=lambda row:self.control(False) if row['phase']=='A copiar a MiSTer' else None
        self.on_call=reject
        with self.assertRaisesRegex(OSError,'eject failed'):
            self.run_install()
        self.assertNotIn('done',[e['kind'] for e in self.events])


if __name__=='__main__': unittest.main()
