"""Transmissão com cartões em memória e canais locais, sem privilégios ou discos."""
import contextlib
import hashlib
import io
import socket
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import tools as t


class FlashPipe(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.path = Path(workspace.name) / 'média de teste.img'
        self.payload = bytes(range(256)) * (t.MIB // 256 + 2)
        self.path.write_bytes(self.payload)
        self.length = len(self.payload)
        self.digest = hashlib.sha256(self.payload).hexdigest()
        self.memory = io.BytesIO(bytes(self.length) + b'K' * 512)
        self.card = {'disk': 'disk4', 'size': self.length + 512}
        self.events = []
        self.errors = []
        self.opened = []

    def run_transfer(self, corrupt=False, cancel_at=None, receiver_digest=None):
        def device(card, mode):
            self.opened.append(mode)
            return contextlib.nullcontext(self.memory)

        def synchronize(*args):
            if corrupt:
                self.memory.seek(self.length - 1)
                self.memory.write(b'!')

        def check():
            if cancel_at and self.events and self.events[-1]['phase'] == cancel_at:
                raise t.Cancelled()

        a, b = socket.socketpair()
        for s in (a, b):
            s.settimeout(3)

        def helper():
            with b, b.makefile('rb') as stream:
                try:
                    t.flash_receiver(b, stream, self.card, self.length, receiver_digest or self.digest)
                except Exception as error:
                    self.errors.append(error)
                    with contextlib.suppress(OSError):
                        t._send(b, error=str(error))

        with a, a.makefile('rb') as stream, patch.object(t, '_raw_device', side_effect=device), \
                patch.object(t, 'emit', side_effect=lambda kind, **kw: self.events.append(kw)), \
                patch.object(t, '_ensure_dismounted') as guard, patch.object(t, 'launch', side_effect=synchronize) as sync, \
                patch.object(t, 'checkpoint', side_effect=check):
            self.guard, self.sync = guard, sync
            thread = threading.Thread(target=helper)
            thread.start()
            try:
                t.flash_sender(a, stream, self.path, self.length, self.digest)
            finally:
                thread.join(4)
                self.assertFalse(thread.is_alive(), 'O auxiliar ficou à espera de dados.')
                self.assertFalse(any(isinstance(e, socket.timeout) for e in self.errors))

    def test_round_trip_exact_length_and_progress(self):
        self.run_transfer()
        self.assertEqual(self.errors, [])
        self.assertEqual(self.opened, ['r+b'])
        self.assertEqual(self.memory.getvalue(), self.payload + b'K' * 512)
        self.sync.assert_called_once_with('/bin/sync')
        self.assertGreaterEqual(self.guard.call_count, 5)
        values = [e['fraction'] for e in self.events]
        self.assertEqual(sorted(values), values)
        for v in [.51, .78, .79, .975]:
            self.assertTrue(any(abs(n - v) < .000001 for n in values))
        self.assertGreater(self.events[-1]['speed'], 0)
        self.assertEqual(self.events[-1]['eta'], 0)

    def test_stream_restore_compressed_card_and_read_back(self):
        import gzip
        self.path = self.path.with_suffix('.img.gz')
        self.path.write_bytes(gzip.compress(self.payload, compresslevel=1))
        self.run_transfer()
        self.assertFalse(self.errors)
        self.assertEqual(self.memory.getvalue(), self.payload + b'K' * 512)

    def test_size_and_digest_rejected_without_open(self):
        with patch.object(t, '_raw_device') as device:
            for size in [0, -512, 511, self.card['size'] + 512, 512.0]:
                with self.assertRaises(ValueError):
                    t.flash_receiver(None, None, self.card, size, self.digest)
            with self.assertRaises(ValueError):
                t.flash_receiver(None, None, self.card, 512, 'bad')
            device.assert_not_called()

    def test_readback_mismatch(self):
        with self.assertRaisesRegex(ValueError, 'SHA-256 do cartão'):
            self.run_transfer(corrupt=True)
        self.assertEqual(self.opened, ['r+b'])

    def test_source_changed_before_final_chunk(self):
        self.path.write_bytes(b'!' * self.length)
        with self.assertRaisesRegex(ValueError, 'origem mudou'):
            self.run_transfer()
        self.assertEqual(self.memory.getvalue()[t.MIB:self.length], bytes(512))
        self.sync.assert_not_called()

    def test_receiver_rejects_divergent_stream(self):
        with self.assertRaisesRegex(ValueError, 'transmissão diverge'):
            self.run_transfer(receiver_digest='1' * 64)
        self.assertEqual(self.memory.getvalue()[t.MIB:self.length], bytes(512))
        self.sync.assert_not_called()

    def test_abort_while_writing(self):
        with self.assertRaises(t.Cancelled):
            self.run_transfer(cancel_at='A gravar a imagem')
        self.assertEqual(self.memory.getvalue()[:self.length], bytes(self.length))
        self.sync.assert_not_called()

    def test_abort_while_verifying(self):
        with self.assertRaises(t.Cancelled):
            self.run_transfer(cancel_at='A verificar a imagem')
        self.assertEqual(self.opened, ['r+b'])
        self.assertTrue(self.errors)
        self.assertLess(self.events[-1]['fraction'], .975)

    def test_out_of_order_request_does_not_release_bytes(self):
        a, b = socket.socketpair()
        with a, b, a.makefile('rb') as stream, patch.object(t, 'emit'):
            b.settimeout(2)
            t._send(b, write=512)
            with self.assertRaisesRegex(ValueError, 'inesperada'):
                t.flash_sender(a, stream, self.path, self.length, self.digest)
            self.assertEqual(b.recv(100), b'')
