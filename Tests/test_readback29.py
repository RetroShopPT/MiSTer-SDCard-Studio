"""Readback boundary cases. No real disk, authorization or process calls."""
import contextlib
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch

import tools as t


class ReadbackBoundary(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        root = Path(stack.enter_context(TemporaryDirectory()))
        self.src, self.dst = root / 'origin', root / 'card'
        self.src.mkdir()
        self.dst.mkdir()
        self.card = dict(disk='disk8', size=t.MIB)
        self.unit = t.Unit('test', dict(disk='disk8', cid='b'*64), ('quick','full'))
        stack.enter_context(patch.object(t, '_streaming', threading.local()))
        t._streaming.job = self.unit
        for key in ('_raw_device', '_mac_authorization'):
            stack.enter_context(patch.object(t, key, side_effect=AssertionError('physical I/O')))
        stack.enter_context(patch.object(t.subprocess, 'Popen', side_effect=AssertionError('external process')))
        self.launch = stack.enter_context(patch.object(t, 'launch'))
        self.same = stack.enter_context(patch.object(t, 'same'))
        self.emit = stack.enter_context(patch.object(t, 'emit'))
        stack.enter_context(patch.object(t, 'mount_data', return_value=self.dst))
        self.data = b'X'*1024
        (self.src / 'MiSTer').write_bytes(self.data)
        (self.src / 'menu.rbf').write_bytes(b'a')
        self.manifest = {name:hashlib.sha256((self.src/name).read_bytes()).hexdigest()
                         for name in ('MiSTer','menu.rbf')}

    def install(self):
        t.install(self.card, 'uuid', self.src, self.manifest, [], len(self.data)+1)

    def assert_not_completed(self):
        self.assertFalse(any(c.args == ('done',) for c in self.emit.call_args_list))
        self.assertNotIn((t.DU,'eject','disk8'), [c.args for c in self.launch.call_args_list])

    def test_cancel_during_final_image_identity_check(self):
        # The check can block in diskutil. A stop during that window is still
        # before eject, even if the image has already been fully read back.
        self.same.side_effect = lambda card: self.unit.stop.set()
        with patch.object(t, '_prepare_surface'), patch.object(t, 'flash_sender', return_value=True):
            with self.assertRaises(t.Cancelled):
                t.install_boot(self.card, self.unit.cid, None, (None,None),
                               raw=(self.src/'MiSTer', len(self.data), self.manifest['MiSTer']))
        self.assert_not_completed()

    def test_stop_before_remount_keeps_original_mount(self):
        def stop(kind, **event):
            if kind=='progress' and event.get('detail','').startswith('A desmontar'):
                self.unit.change_readback(False)
        self.emit.side_effect = stop
        self.install()
        self.assertNotIn((t.DU,'unmount','disk8s1'), [c.args for c in self.launch.call_args_list])
        self.launch.assert_called_with(t.DU,'eject','disk8')
        self.assertIs(self.emit.call_args.kwargs['readback'], False)

    def test_late_stop_cannot_hide_corrupt_complete_file(self):
        # Force the stop to arrive during the last read of the FIRST file,
        # exactly aligned to the chunk size. A second file is still pending.
        def damage(*args):
            if args == ('/bin/sync',):
                (self.dst/'MiSTer').write_bytes(b'?' * len(self.data))
        self.launch.side_effect = damage
        original = t._file_at

        @contextlib.contextmanager
        def intercept(root, name, write=False):
            with original(root, name, write) as f:
                if write or self.unit.readback_stage != 'verify' or name != 'MiSTer':
                    yield f
                    return
                class Reader:
                    def __getattr__(_, key):
                        return getattr(f, key)

                    def read(_, size):
                        block = f.read(size)
                        if f.tell() == len(self.data):
                            self.unit.change_readback(False)
                        return block
                yield Reader()

        with patch.object(t, '_file_at', intercept), patch.object(t, '_ms_chunk', 512):
            with self.assertRaisesRegex(ValueError, 'SHA-256 divergente'):
                self.install()
        self.assert_not_completed()


if __name__ == '__main__':
    unittest.main()
