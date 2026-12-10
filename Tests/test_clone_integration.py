"""Clonagem entre dois cartões simulados, sem processos externos ou dispositivos."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

import tools as t


class CloneFlow(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        temp = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.root, self.out = temp / 'MiSTer_Data', temp / 'MiSTer_Data 1'
        self.root.mkdir()
        self.out.mkdir()
        self.boot = b'x' * 515141
        self.files = {'MiSTer': b'executable', 'menu.rbf': b'menu',
                      'linux/linux.img': b'linux', 'linux/zImage_dtb': b'kernel',
                      'linux/uboot.img': self.boot, 'MiSTer.ini': b'video_mode=8',
                      'config/a.cfg': b'keyboard', 'saves/game.sav': b'player',
                      '.MiSTer.old': b'previous', 'games/large': bytes(range(256)) * 4097}
        for key, data in self.files.items():
            file = self.root / key
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)
        (self.root / 'empty').mkdir()
        (self.root / '.DS_Store').write_bytes(b'Finder')
        self.src = dict(disk='disk7', size=128 * 10**9, service=71, readOnly=True)
        self.dst = dict(disk='disk8', size=256 * 10**9, service=81)
        self.reader = dict(disk=self.src['disk'], cid=t.token(self.src))
        self.target = dict(disk=self.dst['disk'], cid=t.token(self.dst))
        self.capture = stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        self.on_auth = lambda: None
        self.changed = False
        self.corrupt = False
        self.sequence = 0

        def stub(name, **kw):
            return stack.enter_context(patch.object(t, name, **kw))

        def pair(source_disk, source_id, destination_disk, destination_id):
            if self.changed or ((source_disk, source_id) != (self.reader['disk'], self.reader['cid'])
                                or (destination_disk, destination_id) != (self.target['disk'], self.target['cid'])):
                raise ValueError('O cartão ou o leitor mudou.')
            return self.src, self.dst, self.root

        def guard(card, root):
            if self.changed or card != self.src or root != self.root:
                raise ValueError('O cartão de origem mudou.')

        self.pair = stub('clone_pair', side_effect=pair)
        stub('clone_source_guard', side_effect=guard)
        stub('_ms_boot_sha', new=hashlib.sha256(self.boot).hexdigest())
        stub('_lock_disk', side_effect=lambda disk: contextlib.nullcontext())
        self.auth = stub('authorize_batch', side_effect=self.authorize)
        self.install_boot = stub('install_boot', side_effect=self.boot_stub)
        self.install = stub('install', side_effect=self.copy_stub)
        self.transfer = stub('transfer', wraps=t.transfer)
        self.forbidden = [stub(name, side_effect=AssertionError(name))
                          for name in ('launch', '_raw_device', '_backup_device', 'flash_sender',
                                       'prepare_image', 'save_backup')]
        stack.enter_context(patch.object(t.subprocess, 'Popen', side_effect=AssertionError('Processo externo')))
        self.service = t.Studio()
        stack.callback(self.service.close)

    @contextlib.contextmanager
    def authorize(self, items, notify, abort, purpose='mister', options=t._DEFAULT_OPTIONS):
        self.assertEqual(list(items), [(self.dst, self.target['cid'])])
        self.assertFalse(abort())
        self.on_auth()
        yield {self.dst['disk']: (Mock(), self.target['cid'])}

    def boot_stub(self, card, cid, image, session, raw=None):
        self.assertEqual((card, cid), (self.dst, self.target['cid']))
        self.assertEqual(image, self.boot)
        self.assertEqual(session[1], cid)
        self.assertIsNone(raw)
        t._streaming.job.touched = True
        return 'test-uuid'

    def copy_stub(self, card, uuid, root, manifest, dirs, total):
        self.assertEqual((card, uuid, root), (self.dst, 'test-uuid', self.root))
        self.assertEqual(set(manifest), set(self.files))
        self.assertEqual(total, sum(map(len, self.files.values())))
        t.transfer(root, self.out, manifest, dirs, total, False, lambda: None)
        if self.corrupt:
            (self.out / 'saves/game.sav').write_bytes(b'broken')
        t.transfer(root, self.out, manifest, dirs, total, True, lambda: None)
        t.emit('done', phase='Cartão preparado e ejetado', fraction=1, bytes=total, detail='SHA-256 OK')

    def request(self, op, **overrides):
        self.sequence += 1
        msg = dict(op=op, job='job' + str(self.sequence), language='pt',
                   reader=self.reader.copy(), items=[self.target.copy()])
        msg.update(overrides)
        return msg

    def submit(self, packet, expected):
        try:
            self.service.handle(packet)
        except ValueError:
            if expected != 'error':
                raise
            self.assertFalse(self.service.running)
            return
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            with self.service.lock:
                if not self.service.running:
                    break
            time.sleep(.005)
        self.assertFalse(self.service.running)
        with t._event_lock:
            events = [e for e in map(json.loads, self.capture.getvalue().splitlines())
                      if e.get('job') == packet['job']]
        terminal = [e for e in events if e['kind'] != 'progress']
        self.assertEqual([e['kind'] for e in terminal], [expected], events[-3:])
        self.assertEqual(terminal[0].get('cid'), packet['items'][0]['cid'])
        return terminal[0]

    def analyse(self):
        result = self.submit(self.request('analyseClone'), 'verified')
        self.assertRegex(result['receipt'], r'^[0-9a-f]{64}$')
        self.auth.assert_not_called()
        self.install_boot.assert_not_called()
        self.assertFalse(list(self.out.iterdir()))
        return result['receipt']

    def assert_not_written(self):
        self.install_boot.assert_not_called()
        self.install.assert_not_called()
        self.assertFalse(list(self.out.iterdir()))
        for forbidden in self.forbidden:
            forbidden.assert_not_called()

    def test_clone_to_larger_card_copies_files_and_checks_sha(self):
        receipt = self.analyse()
        result = self.submit(self.request('clone', approved='APAGAR', receipt=receipt), 'done')
        self.assertEqual(result['bytes'], sum(map(len, self.files.values())))
        self.auth.assert_called_once()
        self.install_boot.assert_called_once()
        self.install.assert_called_once()
        self.assertEqual([c.args[5] for c in self.transfer.call_args_list], [False, True])
        self.assertTrue((self.out / 'empty').is_dir())
        self.assertFalse((self.out / '.DS_Store').exists())
        self.assertEqual((self.root / '.DS_Store').read_bytes(), b'Finder')
        for key, data in self.files.items():
            self.assertEqual((self.out / key).read_bytes(), data)
            self.assertEqual((self.root / key).read_bytes(), data)
        for forbidden in self.forbidden:
            forbidden.assert_not_called()

    def test_clone_propagates_options_to_authorization(self):
        receipt = self.analyse()
        self.submit(self.request('clone', approved='APAGAR', receipt=receipt, eraseMode='quick',
                                 verification='off'), 'done')
        self.assertEqual(self.auth.call_args.kwargs['options'], ('quick','off'))
        self.install_boot.assert_called_once()

    def test_approval_and_receipt_are_both_required(self):
        self.analyse()
        self.submit(self.request('clone', approved='APAGAR'), 'error')
        self.submit(self.request('clone', receipt=self.analyse()), 'error')
        self.submit(self.request('clone', approved='ok', receipt=self.analyse()), 'error')
        self.analyse()
        self.submit(self.request('clone', approved='APAGAR', receipt='invalid'), 'error')
        self.auth.assert_not_called()
        self.assert_not_written()

    def test_forged_receipt_never_formats(self):
        self.analyse()
        self.submit(self.request('clone', approved='APAGAR', receipt='f' * 64), 'error')
        self.assert_not_written()

    def test_same_disk_rejected_even_with_different_read_write_ids(self):
        same = dict(self.target, disk=self.reader['disk'])
        self.submit(self.request('analyseClone', items=[same]), 'error')
        self.auth.assert_not_called()
        self.assert_not_written()

    def test_changed_source_file_invalidates_analysis(self):
        receipt = self.analyse()
        (self.root / 'saves/game.sav').write_bytes(b'another save')
        self.submit(self.request('clone', approved='APAGAR', receipt=receipt), 'error')
        self.assert_not_written()

    def test_receipt_tied_to_selected_pair_before_prompt(self):
        for role in ('reader', 'items'):
            with self.subTest(role=role):
                receipt = self.analyse()
                request = self.request('clone', approved='APAGAR', receipt=receipt)
                row = request['reader'] if role == 'reader' else request['items'][0]
                row['cid'] = t.token([role, 'replacement'])
                self.submit(request, 'error')
                self.auth.assert_not_called()
                self.assert_not_written()

    def test_replay_after_success_needs_new_analysis(self):
        receipt = self.analyse()
        self.submit(self.request('clone', approved='APAGAR', receipt=receipt), 'done')
        self.submit(self.request('clone', approved='APAGAR', receipt=receipt), 'error')
        self.auth.assert_called_once()
        self.install_boot.assert_called_once()
        self.install.assert_called_once()

    def test_file_added_during_authorization(self):
        receipt = self.analyse()
        self.on_auth = lambda: (self.root / 'saves/new.sav').write_bytes(b'fresh')
        self.submit(self.request('clone', approved='APAGAR', receipt=receipt), 'error')
        self.auth.assert_called_once()
        self.assert_not_written()

    def test_modified_save_during_authorization(self):
        receipt = self.analyse()
        self.on_auth = lambda: (self.root / 'saves/game.sav').write_bytes(b'new game progress')
        self.submit(self.request('clone', approved='APAGAR', receipt=receipt), 'error')
        self.auth.assert_called_once()
        self.assert_not_written()

    def test_too_small_for_exfat_overhead_before_authorization(self):
        # O espaço de reserva exigido pelo exFAT já esgota este destino simulado.
        self.dst['size'] = 128 * t.MIB
        self.target['cid'] = t.token(self.dst)
        result = self.submit(self.request('analyseClone'), 'error')
        self.assertIn('Capacidade insuficiente', result['detail'])
        self.auth.assert_not_called()
        self.assert_not_written()

    def test_exchange_during_authorization(self):
        receipt = self.analyse()
        self.on_auth = lambda: setattr(self, 'changed', True)
        self.submit(self.request('clone', approved='APAGAR', receipt=receipt), 'error')
        self.auth.assert_called_once()
        self.assert_not_written()

    def test_cancel_during_authorization(self):
        packet = self.request('clone', approved='APAGAR', receipt=self.analyse())
        self.on_auth = lambda: self.service.handle(dict(op='cancel', job=packet['job'], cid=self.target['cid']))
        self.submit(packet, 'cancelled')
        self.assert_not_written()

    def test_bad_boot_does_not_request_authorization(self):
        (self.root / 'linux/uboot.img').write_bytes(b'z' * len(self.boot))
        self.submit(self.request('analyseClone'), 'error')
        self.auth.assert_not_called()
        self.assert_not_written()

    def test_readback_corruption_not_reported_as_success(self):
        receipt = self.analyse()
        self.corrupt = True
        result = self.submit(self.request('clone', approved='APAGAR', receipt=receipt), 'error')
        self.assertIn('SHA-256', result['detail'])
        self.assertEqual((self.root / 'saves/game.sav').read_bytes(), b'player')
