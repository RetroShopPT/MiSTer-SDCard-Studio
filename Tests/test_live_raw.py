"""Live readback over the two local image endpoints, with in-memory media."""
import contextlib
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import tools as t


class LiveRaw(unittest.TestCase):
    def image(self, initial, when, *, corrupt=False, cancel=False):
        payload = b'R' * (2 * t.MIB + 512)
        card = dict(disk='disk7', size=len(payload))
        item = dict(disk='disk7', cid=t.token(card))
        events, reads = [], []
        synced = changed = False

        def request(point):
            nonlocal changed
            if changed or point != when:
                return
            changed = True
            message = dict(job='live-img', cid=item['cid'])
            if cancel:
                studio.handle(dict(message, op='cancel'))
            else:
                studio.handle(dict(message, op='setReadback', enabled=initial == 'off'))

        class MemoryCard(io.BytesIO):
            def write(self, block):
                n = super().write(block)
                request('write')
                return n

            def read(self, length):
                block = super().read(length)
                if synced:
                    reads.append(len(block))
                    request('last' if self.tell() == len(payload) else 'read')
                    if corrupt:
                        return b'!' + block[1:]
                return block

        media = MemoryCard(bytes(len(payload)))

        def launch(*args):
            nonlocal synced
            if args == ('/bin/sync',):
                synced = True
                request('sync')

        with contextlib.ExitStack() as stack:
            def stub(name, **kw):
                return stack.enter_context(patch.object(t, name, **kw))
            stack.enter_context(patch.object(t.subprocess, 'Popen', side_effect=AssertionError('process')))
            stub('_mac_authorization', return_value=contextlib.nullcontext(bytes(32)))
            stub('physical', return_value=(card, {}))
            stub('select', return_value=(card, {}, []))
            stub('_ensure_dismounted')
            stub('same')
            stub('_raw_device', side_effect=lambda *args: contextlib.nullcontext(media))
            stub('_lock_disk', side_effect=lambda disk: contextlib.nullcontext())
            runner = stub('launch', side_effect=launch)
            stub('emit', side_effect=lambda kind, **kw: events.append(dict(kind=kind, **kw)))
            image = Path(stack.enter_context(tempfile.TemporaryDirectory())) / 'example.img'
            image.write_bytes(payload)
            studio = t.Studio()
            stack.callback(studio.close)
            studio.handle(dict(op='write', format='image', job='live-img', approved='APAGAR',
                               items=[item], source=str(image), eraseMode='quick', verification=initial))
            studio.pool.shutdown(wait=True)
            self.assertTrue(changed)
            self.assertTrue(synced)
            self.assertEqual(media.getvalue(), payload)
            if corrupt or cancel:
                self.assertFalse(any(e['kind'] == 'done' for e in events))
                self.assertEqual(events[-1]['kind'], 'cancelled' if cancel else 'error')
                if corrupt:
                    self.assertIn('SHA-256', events[-1]['detail'])
                return
            runner.assert_called_with(t.DU, 'eject', 'disk7')
            self.assertEqual(events[-1]['kind'], 'done')
            self.assertIs(events[-1]['readback'], initial == 'off')
            self.assertEqual(events[-1]['bytes'], len(payload))
            if initial == 'off':
                self.assertEqual(sum(reads), len(payload))
                self.assertIn(hashlib.sha256(payload).hexdigest(), events[-1]['detail'])
            else:
                self.assertEqual(reads, [t.MIB] if when == 'read' else [])
                self.assertIn('Sem verificação do destino.', events[-1]['detail'])
            progress = [e['fraction'] for e in events if e['kind'] == 'progress' and e['fraction'] >= .51]
            self.assertEqual(progress, sorted(progress))
            self.assertEqual([e['readbackStage'] for e in events if e['kind'] == 'readback'][-1], 'closed')

    def test_opt_in_during_write(self):
        self.image('off', 'write')

    def test_opt_out_during_write(self):
        self.image('full', 'write')

    def test_opt_in_during_sync(self):
        self.image('off', 'sync')

    def test_interrupt_readback_and_still_eject(self):
        self.image('data', 'read')

    def test_cancel_is_not_skip(self):
        self.image('full', 'read', cancel=True)

    def test_digest_error_wins_over_late_stop(self):
        self.image('full', 'last', corrupt=True)

    def test_strict_post_sync_protocol(self):
        block = b'R' * 512
        digest = hashlib.sha256(block).hexdigest()
        sync = {'task': 'sync', 'readback': 'pending'}
        def packet(p):
            return json.dumps(p).encode() + b'\n'
        for messages in [[dict(sync, length=512)], [sync, {'readback': 1}],
                         [sync, {'readback': True, 'eraseMode': 'quick'}],
                         [sync, {'readback': True}, {'stopReadback': False}],
                         [sync, {'readback': True}, {'stopReadback': 512}],
                         [sync, {'readback': True}, {'ack': 0, 'stopReadback': 0}],
                         [{'task': 'sync'}, {'stopReadback': 0}]]:
            stream = io.BytesIO(block + b''.join(map(packet, messages)))
            with self.subTest(messages=messages), patch.object(t, '_ensure_dismounted'), \
                    patch.object(t, 'launch'), self.assertRaises(ValueError):
                t.flash_receiver(Mock(), stream, {'size': len(block)}, len(block), digest,
                                 opened=io.BytesIO(bytes(len(block))))
