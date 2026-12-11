"""Publication races on private, synthetic backups. No disk or authorization calls."""
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import tools as t


class PublicationIntegrity(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.data = bytes(range(256)) * 8
        self.sha = hashlib.sha256(self.data).hexdigest()
        self.card = {'size': len(self.data), 'disk': 'disk9'}
        self.volumes = [{}]
        room = t.shutil.disk_usage(self.folder)._replace(free=8*t.GIB)
        for mock in (patch.object(t.shutil, 'disk_usage', return_value=room),
                     patch.object(t, 'report')):
            mock.start()
            self.addCleanup(mock.stop)

    def writer(self, out):
        out.write(self.data)
        return self.sha

    def save(self, path, publication):
        ticket = t.backup_preflight(path, self.card, self.volumes)
        with patch.object(t, '_backup_publish', side_effect=publication):
            return t.save_backup(path, self.card, self.volumes, self.writer, ticket)

    def test_inplace_digest_corruption_during_publication(self):
        real = t._backup_publish
        for filename, index in (('raw.img',0), ('packed.img.gz',0), ('expanded.img.gz',1)):
            path = self.folder / filename
            sidecar = t.image_checksum_paths(path)[index]
            with self.subTest(digest=sidecar.name, image=filename):
                def corrupt(fd, tmp, final):
                    real(fd, tmp, final)
                    if final == path.name:
                        # Same inode, valid-looking digest and unchanged length.
                        sidecar.write_bytes(b'0' * 64 + b'\n')
                with self.assertRaisesRegex(ValueError, 'backup mudou'):
                    self.save(path, corrupt)
                self.assertEqual(list(self.folder.iterdir()), [])

    def test_truncated_image_before_success_is_refused(self):
        real = t._backup_publish
        path = self.folder / 'card.img.gz'
        def corrupt(fd, tmp, final):
            real(fd, tmp, final)
            if final == path.name:
                os.truncate(path, 8)
        with self.assertRaisesRegex(ValueError, 'backup mudou'):
            self.save(path, corrupt)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_foreign_digest_replacement_survives_rollback(self):
        real = t._backup_publish
        path = self.folder / 'card.img'
        exact = t.image_checksum_paths(path)[0]
        def replace(fd, tmp, final):
            real(fd, tmp, final)
            if final == path.name:
                exact.unlink()
                exact.write_bytes(b'not ours')
        with self.assertRaisesRegex(ValueError, 'backup mudou'):
            self.save(path, replace)
        self.assertEqual(list(self.folder.iterdir()), [exact])
        self.assertEqual(exact.read_bytes(), b'not ours')
