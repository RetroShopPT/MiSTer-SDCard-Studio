import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from tools import clean_card


class CleanTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name) / "card"
        self.root.mkdir()
        self.guard = Mock()
        self.report = Mock()

    def create(self, *paths):
        for name in paths:
            f = self.root / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b"payload")

    def run_clean(self, saved=()):
        return clean_card(self.root, set(saved), self.guard, self.report)

    def test_recursive_and_protected(self):
        remove = [".DS_Store", "games/._game", "__MACOSX/Sub/._file", "__MACOSX/.DS_Store"]
        keep = ["games/game", ".MiSTer.old", "linux/.conf", "games/.DS_Store",
                "saves/._Cafe\u0301", ".DS_Store.bak", "linux/uboot.img"]
        self.create(*(remove + keep))
        self.assertEqual(self.run_clean(["games", "games/.DS_Store", "SAVES/._Café"]), len(remove))
        self.assertEqual(self.guard.call_count, 2)
        self.assertEqual(self.report.call_args.args[1], 1.0)
        self.assertFalse((self.root / "__MACOSX").exists())
        self.assertFalse(any((self.root / p).exists() for p in remove))
        self.assertTrue(all((self.root / p).read_bytes() == b"payload" for p in keep))

    def test_hidden_directories_and_mixed_contents(self):
        keep = [f"{d}/._example" for d in (".Spotlight-V100", ".fseventsd", ".Trashes")]
        keep += ["__MACOSX/actual", "other/._folder/data", "normal/file"]
        self.create(*keep, "__MACOSX/._actual", "normal/__MACOSX/._x")
        self.assertEqual(self.run_clean(["normal/__MACOSX"]), 2)
        self.assertTrue(all((self.root / p).is_file() for p in keep))
        self.assertTrue((self.root / "normal/__MACOSX").is_dir())
        self.assertEqual(self.run_clean(["normal/__MACOSX"]), 0)

    def test_symlinks_and_foreign_device(self):
        self.create("../outside/._data", "mount/._file", "normal/.DS_Store")
        (self.root / "link").symlink_to("../outside")
        (self.root / "._link").symlink_to("../outside/._data")
        real_stat = os.stat
        def fake_stat(name, *args, **kwargs):
            result = real_stat(name, *args, **kwargs)
            if name == "mount":
                data = list(result)
                data[2] += 1
                return os.stat_result(data)
            return result
        with patch("os.stat", side_effect=fake_stat):
            self.assertEqual(self.run_clean(), 1)
        self.assertTrue((self.root / "mount/._file").is_file())
        self.assertTrue((self.root / "._link").is_symlink())
        self.assertTrue((self.root.parent / "outside/._data").is_file())
        with self.assertRaises(OSError):
            clean_card(self.root / "link", set(), self.guard, self.report)

    def test_failed_guard(self):
        self.create(".DS_Store")
        self.guard.side_effect = ValueError("Cartão trocado")
        with self.assertRaises(ValueError):
            self.run_clean()
        self.assertTrue((self.root / ".DS_Store").is_file())


if __name__ == "__main__":
    unittest.main()
