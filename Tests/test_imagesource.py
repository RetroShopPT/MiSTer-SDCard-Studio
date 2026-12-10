"""Imagens sintéticas em ficheiros temporários, sem leitores ou pedidos de autorização."""
import gzip
import hashlib
import lzma
import os
from pathlib import Path
import shutil
import stat
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import tools as t


class ImageSourceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.work = self.base / 'session'
        self.payload = (bytes(range(256)) * 2) * 65
        self.events = []

    def load(self, name, contents=None):
        src = self.base / name
        if contents is not None:
            src.write_bytes(contents)
        return t.prepare_image(src, self.work, lambda *args: self.events.append(args))

    def make_zip(self, entries, method=zipfile.ZIP_DEFLATED):
        src = self.base / 'demo.zip'
        with zipfile.ZipFile(src, 'w', compression=method) as z:
            for member, payload in entries:
                z.writestr(member, payload)
        return src

    def assert_empty(self):
        self.assertFalse(self.work.exists() and list(self.work.iterdir()))

    def test_raw_formats_are_read_in_place(self):
        for ext in ('.img', '.RAW', '.iso'):
            src = self.base / ('demo' + ext)
            self.assertEqual(self.load(src, self.payload),
                             (src, len(self.payload), hashlib.sha256(self.payload).hexdigest()))
        self.assert_empty()

    def test_private_output_compressed_and_zip64_member(self):
        raw = self.payload * 150
        for suffix, encoder in (('xz', lzma.compress), ('gz', gzip.compress)):
            self.events.clear()
            data = encoder(raw)
            p, n, digest = self.load('demo.img.' + suffix, data)
            self.assertEqual((n, digest, p.read_bytes()), (len(raw), hashlib.sha256(raw).hexdigest(), raw))
            self.assertEqual(p.parent.parent, self.work)
            self.assertEqual(p.parent.stat().st_mode & 0o077, 0)
            self.assertEqual(self.events[-1][1], 1.0)
            self.assertTrue(all(0 <= fraction <= 1 for _, fraction, _ in self.events))
        for method in (zipfile.ZIP_DEFLATED, zipfile.ZIP_STORED):
            z = self.make_zip([('images/', b''), ('images/System.ISO', raw)], method)
            self.assertEqual(self.load(z)[0].read_bytes(), raw)
        with zipfile.ZipFile(z, 'w', compression=zipfile.ZIP_DEFLATED) as f:
            with f.open('System.img', 'w', force_zip64=True) as member:
                member.write(raw)
        self.assertEqual(self.load(z)[0].read_bytes(), raw)

    def test_raw_checksum_and_compressed_sidecars_are_distinct(self):
        src = self.base / 'demo.img.gz'
        contents = gzip.compress(self.payload)
        archive_sum = hashlib.sha256(contents).hexdigest()
        raw_sum = hashlib.sha256(self.payload).hexdigest()
        exact, short = t.image_checksum_paths(src)
        self.assertEqual((exact.name, short.name), ('demo.img.gz.sha256', 'demo.img.sha256'))
        exact.write_text(archive_sum + ' *demo.img.gz')
        short.write_text(raw_sum + '  demo.img')
        self.assertEqual(self.load(src, contents)[2], raw_sum)
        short.write_text(archive_sum + ' *demo.img.gz')
        self.assertEqual(self.load(src)[2], raw_sum)
        short.write_text('0' * 64)
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            self.load(src)
        short.write_text(raw_sum)
        exact.write_text(raw_sum)
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            self.load(src)
        self.assertEqual(self.load('demo.img', self.payload)[2], raw_sum)
        short.write_text('0' * 64)
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            self.load('demo.img')

    def test_invalid_length_short_files_and_memory_bound(self):
        for name, data in [('bad.img', b''), ('bad.img', b'x' * 511), ('demo.img.xz', lzma.compress(b'x' * 513)),
                           ('demo.img.gz', gzip.compress(self.payload)[:-2]),
                           ('demo.img.gz', gzip.compress(self.payload) + b'garbage'),
                           ('demo.img.xz', lzma.compress(self.payload)[:-5]),
                           ('demo.img.xz', lzma.compress(self.payload) + b'trailing'),
                           ('bad.dmg', self.payload)]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.load(name, data)
            self.assert_empty()
        with patch.object(t, '_IMAGE_MAX_SIZE', 1024):
            for name, data in [('demo.img', self.payload), ('demo.img.xz', lzma.compress(self.payload))]:
                with self.assertRaises(ValueError):
                    self.load(name, data)
                self.assert_empty()
        with self.assertRaises(ValueError):
            t._image_size(2**41 + 512)

    def test_reject_unsafe_ambiguous_or_corrupt_zip(self):
        link = zipfile.ZipInfo('alias.img')
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        entries = [[('a.img', self.payload), ('b.iso', self.payload)],
                   [('a.img', self.payload), ('folders/pass.txt', b'no')],
                   [('a.img', self.payload), ('other/', b'')],
                   [('a.img.xz', self.payload)], [('a.img', b'x')], [(link, self.payload)]]
        entries += [[(name, self.payload)] for name in ('../evil.img', '/x.img', 'c:/x.img', 'a\\b.img', '._foo.img')]
        for items in entries:
            with self.subTest(member=str(items[0][0])), self.assertRaises(ValueError):
                self.load(self.make_zip(items))
            self.assert_empty()
        z = self.make_zip([('a.img', self.payload)], zipfile.ZIP_STORED)
        data = bytearray(z.read_bytes())
        data[data.index(self.payload)] ^= 1
        with self.assertRaisesRegex(ValueError, 'CRC'):
            self.load(z, data)
        self.assert_empty()

    def test_initial_and_dynamic_space_checks_and_symlink(self):
        data = gzip.compress(self.payload * 80)
        space = shutil.disk_usage(self.base)
        enough = space._replace(free=2**38)
        full = space._replace(free=2**30)
        for sequence in ([full], [enough, enough, full]):
            with patch.object(t.shutil, 'disk_usage', side_effect=sequence), self.assertRaisesRegex(ValueError, 'Espaço'):
                self.load('demo.img.gz', data)
            self.assert_empty()
        (self.base / 'link.img').symlink_to('demo.img.gz')
        with self.assertRaises(ValueError):
            self.load('link.img')

    def test_cancellation_cleans_partial_image(self):
        src = self.base / 'demo.img.gz'
        src.write_bytes(gzip.compress(self.payload))
        def interrupt(phase, fraction, detail):
            if fraction >= 1: raise InterruptedError('cancelado')
        with self.assertRaises(InterruptedError):
            t.prepare_image(src, self.work, interrupt)
        self.assert_empty()


if __name__ == '__main__':
    unittest.main()
