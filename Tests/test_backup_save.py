"""Backups e restauro em pastas temporárias. Sem dispositivos físicos ou autorização."""
import gzip
import hashlib
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import tools as t


class BackupSaveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.raw = self.base / 'cópia de teste.img'
        self.gz = self.base / 'cópia de teste.img.gz'
        self.data = bytes(range(256)) * 8194
        self.sha = hashlib.sha256(self.data).hexdigest()
        self.card = {'size': len(self.data), 'disk': 'disk8'}
        self.volumes = [{}]
        self.usage = t.shutil.disk_usage(self.base)
        space = patch.object(t.shutil, 'disk_usage', return_value=self.usage._replace(free=8*t.GIB))
        self.space = space.start()
        self.addCleanup(space.stop)
        progress = patch.object(t, 'report')
        self.progress = progress.start()
        self.addCleanup(progress.stop)

    def writer(self, stream):
        for pos in range(0, len(self.data), 65536):
            chunk = self.data[pos:pos + 65536]
            self.assertEqual(stream.write(chunk), len(chunk))
        return self.sha

    def preflight(self, path):
        return t.backup_preflight(path, self.card, self.volumes)

    def save(self, path, writer=None):
        return t.save_backup(path, self.card, self.volumes, writer or self.writer, self.preflight(path))

    def test_raw_roundtrip(self):
        self.assertEqual(self.save(self.raw), self.sha)
        self.assertEqual(self.raw.read_bytes(), self.data)
        exact, short = t.image_checksum_paths(self.raw)
        self.assertEqual(exact.read_text().strip(), self.sha)
        self.assertFalse(short.exists())
        for item in (self.raw, exact):
            self.assertEqual(item.stat().st_mode & 0o077, 0)
        self.assertEqual(t.prepare_image(self.raw, self.base, lambda *x: None),
                         (self.raw, len(self.data), self.sha))
        amounts = [args[1] for args, _ in self.progress.call_args_list]
        self.assertEqual(amounts, sorted(amounts))
        self.assertEqual((amounts[0], amounts[-1]), (.70, .99))

    def test_gzip_roundtrip_both_checksums(self):
        self.assertEqual(self.save(self.gz), self.sha)
        archive = self.gz.read_bytes()
        self.assertEqual(archive[3:8], bytes(5))  # Sem nome, sem data.
        self.assertEqual(gzip.decompress(archive), self.data)
        exact, short = t.image_checksum_paths(self.gz)
        self.assertEqual(exact.read_text().strip(), hashlib.sha256(archive).hexdigest())
        self.assertEqual(short.read_text().strip(), self.sha)
        src, length, digest = t.prepare_image(self.gz, self.base, lambda *x: None)
        self.assertEqual((src.read_bytes(), length, digest), (self.data, len(self.data), self.sha))
        for p in (exact, short):
            old = p.read_bytes()
            p.write_bytes(b'0' * 64)
            with self.assertRaisesRegex(ValueError, 'SHA-256'):
                t.prepare_image(self.gz, self.base, lambda *x: None)
            p.write_bytes(old)

    def test_reject_names_symlinks_and_conflicting_sidecars(self):
        for bad in [Path('a.img'), self.base/'.img.gz', self.base/'test.gz', self.base/'x\n.img']:
            with self.assertRaises(ValueError):
                self.preflight(bad)
        for target in [self.raw, self.gz]:
            for bad in (target, *t.image_checksum_paths(target)):
                bad.symlink_to('broken')
                with self.assertRaisesRegex(ValueError, 'existe'):
                    self.preflight(target)
                self.assertTrue(bad.is_symlink())
                bad.unlink()
        self.raw.write_bytes(b'keep')
        with self.assertRaisesRegex(ValueError, 'existe'):
            self.preflight(self.gz)
        self.assertEqual(self.raw.read_bytes(), b'keep')

    def test_block_same_card_and_parent_swap(self):
        source = self.base / 'card'
        source.mkdir()
        alias = self.base / 'alias'
        alias.symlink_to(source)
        self.volumes = [{'MountPoint': str(source)}]
        with self.assertRaisesRegex(ValueError, 'mesmo cartão'):
            self.preflight(alias / 'new.img')
        self.volumes = [{}]
        ticket = self.preflight(alias / 'new.img')
        alias.unlink()
        alias.mkdir()
        with self.assertRaisesRegex(ValueError, 'pasta'):
            t.save_backup(alias / 'new.img', self.card, self.volumes, self.writer, ticket)
        self.assertEqual(list(alias.iterdir()) + list(source.iterdir()), [])

    def test_space_before_and_during_gzip_and_fat_limit(self):
        self.card['size'] = 4 * t.GIB
        with patch.object(t, '_backup_fat', return_value=True), self.assertRaisesRegex(ValueError, 'FAT32'):
            self.preflight(self.raw)
        self.space.return_value = self.usage._replace(free=2*t.GIB)
        with self.assertRaisesRegex(ValueError, '1 GiB'):
            self.preflight(self.raw)
        self.preflight(self.gz)
        self.card['size'] = 10*t.MIB
        def run_out(stream):
            stream.write(b'a' * (8*t.MIB))
            self.space.return_value = self.usage._replace(free=t.GIB)
            stream.write(b'b' * (2*t.MIB))
        with self.assertRaisesRegex(ValueError, '1 GiB'):
            self.save(self.gz, run_out)
        self.assertEqual(list(self.base.iterdir()), [])

    def test_exact_room_for_raw_and_compressed_fat_limit(self):
        self.space.return_value = self.usage._replace(free=t.GIB+len(self.data))
        self.assertEqual(self.save(self.raw), self.sha)
        import io
        stream = io.BytesIO()
        guarded = t._BackupFATGuard(stream)
        self.assertEqual(guarded.write(b'abc'), 3)
        stream.seek(2**32-2)
        with self.assertRaisesRegex(ValueError, 'FAT32'):
            guarded.write(b'xx')
        self.assertEqual(stream.getvalue(), b'abc')

    def test_crc_corruption_detected_during_gzip_reread(self):
        verify = t._backup_verify
        def corrupt(stream, *args):
            stream.flush()
            stream.seek(-8, os.SEEK_END)
            crc = stream.read(1)[0]
            stream.seek(-8, os.SEEK_END)
            stream.write(bytes([crc ^ 1]))
            return verify(stream, *args)
        with patch.object(t, '_backup_verify', side_effect=corrupt), self.assertRaises(ValueError):
            self.save(self.gz)
        self.assertEqual(list(self.base.iterdir()), [])

    def test_writer_errors_wrong_length_and_digest(self):
        def interrupted(stream):
            stream.write(b'0')
            raise OSError('I/O')
        def mismatch(stream):
            self.writer(stream)
            return '0' * 64
        for output in [self.raw, self.gz]:
            for writer in [lambda s: s.write(b'0'), lambda s: s.write(self.data + b'!'), mismatch, interrupted]:
                with self.assertRaises((ValueError, OSError)):
                    self.save(output, writer)
                self.assertEqual(list(self.base.iterdir()), [])

    def test_cancel_during_verification_or_publication(self):
        for output in [self.raw, self.gz]:
            for after_publish in [True, False]:
                def cancel():
                    if (t.image_checksum_paths(output)[0].exists() if after_publish else self.progress.called):
                        raise t.Cancelled()
                self.progress.reset_mock()
                with patch.object(t, 'checkpoint', side_effect=cancel), self.assertRaises(t.Cancelled):
                    self.save(output)
                self.assertEqual(list(self.base.iterdir()), [])

    def test_concurrent_publication_does_not_replace_or_delete_existing_file(self):
        publish = t._backup_publish
        for conflict in (self.gz, *t.image_checksum_paths(self.gz)):
            def race(fd, tmp, final):
                if final == conflict.name:
                    conflict.write_bytes(b'keep')
                publish(fd, tmp, final)
            with patch.object(t, '_backup_publish', side_effect=race), self.assertRaisesRegex(ValueError, 'existe'):
                self.save(self.gz)
            self.assertEqual(len(list(self.base.iterdir())), 1)
            self.assertEqual(conflict.read_bytes(), b'keep')
            conflict.unlink()
