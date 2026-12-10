"""Imagem em memória, com os dois lados do protocolo num socket UNIX local."""
import contextlib
import hashlib
import io
import socket
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import tools as t


class ImageFlow(unittest.TestCase):
    def test_full_surface_image_readback_and_eject(self):
        payload = bytes(range(256)) * (t.MIB // 256 + 2)
        digest = hashlib.sha256(payload).hexdigest()
        card = {'disk': 'disk9', 'size': 2 * t.MIB + 1024}
        storage = io.BytesIO(b'x' * card['size'])
        openings = []

        @contextlib.contextmanager
        def device(target, mode):
            self.assertEqual(target, card)
            openings.append(mode)
            if len(openings) == 4:
                self.assertEqual(storage.getvalue(), bytes(card['size']))
            storage.seek(0)
            yield storage

        def helper(sock):
            t._streaming.ack = True
            t._streaming.purpose = 'image'
            with sock, sock.makefile('rb') as stream:
                t._helper_run(sock, stream, t.token(card), card['disk'])

        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack:
            path = Path(tmp) / 'MiSTer.img'
            path.write_bytes(payload)
            for name in ('same', 'select', '_ensure_dismounted', '_raw_boot', 'launch', 'emit'):
                stack.enter_context(patch.object(t, name))
            stack.enter_context(patch.object(t, 'physical', return_value=(card, {})))
            stack.enter_context(patch.object(t, '_raw_device', device))
            stack.enter_context(patch.object(t, '_streaming', threading.local()))
            t._streaming.ack = True
            peer, remote = socket.socketpair()
            peer.settimeout(5)
            remote.settimeout(5)
            with ThreadPoolExecutor(max_workers=1) as pool, peer, peer.makefile('rb') as stream:
                worker = pool.submit(helper, remote)
                t.install_boot(card, 'cid', None, (peer, stream), raw=(path, len(payload), digest))
                worker.result(timeout=5)
            self.assertEqual(openings, ['r+b', 'r+b', 'rb', 'r+b', 'rb'])
            self.assertEqual(storage.getvalue(), payload + bytes(card['size'] - len(payload)))
            self.assertEqual([c.args[1:] for c in t.launch.call_args_list if c.args[0] == t.DU],
                             [('unmountDisk', 'disk9'), ('eject', 'disk9')])
            t._raw_boot.assert_not_called()
            done = t.emit.call_args
            self.assertEqual((done.args, done.kwargs['bytes']), (('done',), len(payload)))
            self.assertIn(digest, done.kwargs['detail'])

    def test_oversized_image_refused_before_unmount(self):
        with patch.object(t, 'launch') as launch, patch.object(t, 'select') as select, \
                patch.object(t, '_raw_device') as device, self.assertRaisesRegex(ValueError, 'caber'):
            t.install_boot({'disk': 'disk9', 'size': t.MIB}, 'cid', None, (None, None),
                           raw=(Path('large.img'), t.MIB + 512, 'a' * 64))
        launch.assert_not_called()
        select.assert_not_called()
        device.assert_not_called()
