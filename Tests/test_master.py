"""Testes com dados sintéticos em diretórios temporários, sem dispositivos físicos."""
import hashlib
from pathlib import Path
import shutil
import stat
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from tools import prepare_source


class MasterTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.work = self.base / "work"
        self.data = {"MiSTer": b"app", "menu.rbf": b"rbf", "linux/linux.img": b"linux",
                     "linux/uboot.img": b"boot", "linux/zImage_dtb": b"kernel", ".MiSTer.old": b"old"}
        self.master = self.base / "v1"
        self.root = self.master / "content"
        for name, payload in self.data.items():
            p = self.root / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(payload)
        (self.root / "games/empty").mkdir(parents=True)
        (self.root / "linux/._files").write_bytes(b"metadata")
        (self.root / ".DS_Store").touch()
        self.events = []
        testing = patch.dict(prepare_source.__globals__, _ms_boot_sha=hashlib.sha256(b"boot").hexdigest())
        testing.start()
        self.addCleanup(testing.stop)

    def load(self, source):
        return prepare_source(source, self.work, lambda *v: self.events.append(v))

    def makezip(self, extras=()):
        z = self.base / "source.zip"
        with zipfile.ZipFile(z, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, payload in list(self.data.items()) + list(extras):
                archive.writestr(name, payload)
            archive.writestr("games/empty/", b"")
            archive.writestr("__MACOSX/file", b"noise")
        return z

    def test_formats(self):
        result = self.load(self.master)
        self.assertEqual(result, self.load(self.root))
        root, hashes, dirs, total, fingerprint = result
        self.assertEqual(root, self.root)
        self.assertEqual(hashes, {p: hashlib.sha256(b).hexdigest() for p, b in self.data.items()})
        self.assertEqual(dirs, ["games", "games/empty", "linux"])
        self.assertEqual(total, sum(map(len, self.data.values())))
        self.assertEqual(len(fingerprint), 64)
        self.assertEqual(self.load(self.makezip())[1:], result[1:])
        tar = self.base / "backup.tar.gz"
        with tarfile.open(tar, "w:gz") as archive:
            archive.add(self.master, arcname="./v1")
        sidecar = self.base / "backup.sha256"
        sidecar.write_text(hashlib.sha256(tar.read_bytes()).hexdigest() + "  backup.tar.gz\n")
        self.assertEqual(self.load(tar)[1:], result[1:])
        self.assertTrue(all(0 <= e[1] <= 1 for e in self.events))
        self.assertEqual(self.events[-1][1], 1.0)
        sidecar.write_text("0" * 64)
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            self.load(tar)

    def test_real_tar_gz_decrunch_phase_lifecycle(self):
        # Real archive data, but no reader access and no installed card files.
        large = bytes(range(256)) * 32768
        self.data["games/Amiga/demo.adf"] = large
        (self.root / "games/Amiga").mkdir(parents=True)
        (self.root / "games/Amiga/demo.adf").write_bytes(large)
        tar = self.base / "decrunch.tar.gz"
        with tarfile.open(tar, "w:gz") as archive:
            archive.add(self.master, arcname="v1")
        (self.base / "decrunch.sha256").write_text(hashlib.sha256(tar.read_bytes()).hexdigest() + "  decrunch.tar.gz\n")
        root, hashes, dirs, total, fingerprint = self.load(tar)
        self.assertEqual((root / "games/Amiga/demo.adf").read_bytes(), large)
        self.assertEqual(hashes["games/Amiga/demo.adf"], hashlib.sha256(large).hexdigest())
        self.assertEqual(total, sum(map(len, self.data.values())))
        phases = [event[0] for event in self.events]
        self.assertLess(phases.index("A validar o arquivo"), phases.index("A extrair a cópia"))
        self.assertLess(phases.index("A extrair a cópia"), phases.index("A analisar a origem"))
        self.assertLess(phases.index("A analisar a origem"), phases.index("A verificar os ficheiros"))
        self.assertEqual(phases[-1], "Origem verificada")
        self.assertTrue(all(0 <= event[1] <= 1 for event in self.events))

    def test_bad_zip_paths_and_collisions(self):
        for names in [("../escaped",), ("/var/file",), ("A\\B",), ("X:/file",),
                      ("LINUX/z",), ("a", "a/z"), ("f/Café", "f/Cafe\u0301"), ("README", "readme")]:
            with self.subTest(names=names), self.assertRaises(ValueError):
                self.load(self.makezip([(p, b"wrong") for p in names]))
        self.assertFalse((self.work / "escaped").exists())
        self.assertEqual(list(self.work.iterdir()), [])

    def test_symlinks(self):
        (self.root / "alias").symlink_to("MiSTer")
        with self.assertRaises(ValueError):
            self.load(self.master)
        link = zipfile.ZipInfo("link")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        with self.assertRaises(ValueError):
            self.load(self.makezip([(link, b"MiSTer")]))
        tar = self.base / "unsafe.tar.gz"
        with tarfile.open(tar, "w:gz") as archive:
            archive.add(self.master, arcname="v1")
        with self.assertRaisesRegex(ValueError, "especial"):
            self.load(tar)

    def test_missing_or_invalid_boot(self):
        p = self.root / "linux/uboot.img"
        p.write_bytes(b"wrong")
        with self.assertRaisesRegex(ValueError, "U-Boot"):
            self.load(self.root)
        p.unlink()
        with self.assertRaises(ValueError):
            self.load(self.root)

    def test_free_space(self):
        with patch("shutil.disk_usage", return_value=shutil.disk_usage(".")._replace(free=123)):
            with self.assertRaisesRegex(ValueError, "Espaço insuficiente"):
                self.load(self.makezip())
        self.assertEqual(list(self.work.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
