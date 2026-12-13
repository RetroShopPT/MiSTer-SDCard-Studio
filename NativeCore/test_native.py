"""Safety and equivalence tests for the isolated native transfer experiment."""
import concurrent.futures
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import tools as engine
from native_transfer import load_library, transfer

NATIVE = load_library(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].endswith(".dylib") else None


class NativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if NATIVE is None:
            raise RuntimeError("Pass the temporary native .dylib as argv[1]")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="Studio2Native-test.")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src, self.dst = (self.root / x for x in ("source", "target"))
        self.src.mkdir()
        self.dst.mkdir()
        for name in ("emit", "report", "checkpoint"):
            patcher = patch.object(engine, name)
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)
        self.stopped = patch.object(engine, "_readback_stopped", return_value=False)
        self.stopped.start()
        self.addCleanup(self.stopped.stop)

    def call(self, manifest, dirs=(), verify=False, source=None, target=None, guard=lambda: None, expected_total=None):
        src = source or self.src
        dst = target or self.dst
        if expected_total is None:
            root = dst if verify else src
            expected_total = sum((root / n).stat().st_size for n in manifest)
        return transfer(engine, NATIVE, src, dst,
                        manifest, list(dirs), expected_total, verify, guard)

    def make_file(self, name, data):
        file = self.src / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
        return hashlib.sha256(data).hexdigest()

    def test_roundtrip_small_and_empty_files(self):
        entries = {"linux/A": self.make_file("linux/A", b"alpha"),
                   "linux/B": self.make_file("linux/B", b""),
                   "MiSTer": self.make_file("MiSTer", b"MiSTer" * 25)}
        self.assertTrue(self.call(entries, dirs=("linux",)))
        self.assertTrue(self.call(entries, dirs=("linux",), verify=True))
        for name in entries:
            self.assertEqual((self.src / name).read_bytes(), (self.dst / name).read_bytes())

    def test_large_file_and_multi_block_copy(self):
        content = bytes(range(256)) * (1100000 // 256 + 1)
        entries = {"large.bin": self.make_file("large.bin", content)}
        self.assertTrue(self.call(entries))
        self.assertTrue(self.call(entries, verify=True))
        self.assertEqual((self.dst / "large.bin").read_bytes(), content)

    def test_sha_mismatch_in_copy_rejected(self):
        entries = {"MiSTer": self.make_file("MiSTer", b"correct")}
        with self.assertRaisesRegex(ValueError, "SHA-256 divergente"):
            self.call({"MiSTer": hashlib.sha256(b"wrong").hexdigest()})
        self.assertTrue((self.dst / "MiSTer").exists())

    def test_one_bit_corruption_not_suppressed_by_stop_on_last_block(self):
        entries = {"last": self.make_file("last", b"correct" * 128)}
        self.assertTrue(self.call(entries))
        with (self.dst / "last").open("r+b") as f:
            f.seek(0)
            f.write(b"x")
        # Stop would be requested at the end of the last block.
        checks = [False, True]
        with patch.object(engine, "_readback_stopped",
                          side_effect=lambda: checks.pop(0) if checks else True):
            with self.assertRaisesRegex(ValueError, "SHA-256 divergente"):
                self.call(entries, verify=True)

    def test_cancel_during_copy_preserves_partial_target(self):
        data = bytes([27]) * (3 * 1024 * 1024)
        entries = {"large": self.make_file("large", data)}
        calls = 0
        def stop():
            nonlocal calls
            calls += 1
            if calls == 3:
                raise InterruptedError("cancelled")
        self.checkpoint.side_effect = stop
        with self.assertRaises(InterruptedError):
            self.call(entries)
        self.assertLess((self.dst / "large").stat().st_size, len(data))

    def test_cancel_readback_returns_false(self):
        entries = {"MiSTer": self.make_file("MiSTer", b"a")}
        self.assertTrue(self.call(entries))
        with patch.object(engine, "_readback_stopped", return_value=True):
            self.assertFalse(self.call(entries, verify=True))

    def test_no_absolute_or_parent_escape(self):
        outside = self.root / "escape"
        for path in ["../escape", "/tmp/escape", "./escape", "x//file", "x/../escape"]:
            with self.subTest(path=path):
                data = b"example"
                digest = hashlib.sha256(data).hexdigest()
                with self.assertRaises((OSError, ValueError)):
                    self.call({path: digest}, expected_total=len(data))
                self.assertFalse(outside.exists())

    def test_no_symlinks_in_any_component(self):
        (self.src / "alias").symlink_to(self.root, target_is_directory=True)
        (self.dst / "alias").symlink_to(self.root, target_is_directory=True)
        data = b"something"
        (self.root / "file").write_bytes(data)
        with self.assertRaises((OSError, ValueError)):
            self.call({"alias/file": hashlib.sha256(data).hexdigest()})
        self.assertFalse((self.root / "file").is_symlink())

    def test_destination_existing_file_and_symlink_not_overwritten(self):
        digest = self.make_file("MiSTer", b"new")
        existing = self.dst / "MiSTer"
        existing.write_bytes(b"old")
        with self.assertRaises((OSError, ValueError)):
            self.call({"MiSTer": digest})
        self.assertEqual(existing.read_bytes(), b"old")
        existing.unlink()
        existing.symlink_to(self.src / "MiSTer")
        with self.assertRaises((OSError, ValueError)):
            self.call({"MiSTer": digest})
        self.assertEqual((self.src / "MiSTer").read_bytes(), b"new")

    def test_mount_swap_before_write_rejected(self):
        entries = {"MiSTer": self.make_file("MiSTer", b"master")}
        replacement = self.root / "old"
        def guard():
            self.dst.rename(replacement)
            self.dst.mkdir()
        with self.assertRaisesRegex(ValueError, "montagem"):
            self.call(entries, guard=guard)
        self.assertFalse(list(self.dst.iterdir()))
        self.assertFalse(list(replacement.iterdir()))

    def test_unexpected_content_blocks_copy(self):
        entries = {"MiSTer": self.make_file("MiSTer", b"master")}
        (self.dst / "unexpected.txt").write_bytes(b"keep")
        with self.assertRaisesRegex(ValueError, "inesperados"):
            self.call(entries)
        self.assertFalse((self.dst / "MiSTer").exists())

    def test_empty_manifest(self):
        self.assertTrue(self.call({}))
        self.assertTrue(self.call({}, verify=True))

    def test_parallel_eight_targets(self):
        values = {f"dir/f{i:04d}": bytes([i % 256]) * (i % 167)
                  for i in range(120)}
        for path, data in values.items():
            f = self.src / path
            f.parent.mkdir(exist_ok=True, parents=True)
            f.write_bytes(data)
        manifest = {n: hashlib.sha256(v).hexdigest() for n, v in values.items()}
        total = sum(len(v) for v in values.values())
        barrier = threading.Barrier(8, timeout=15)
        def one(ix):
            target = self.root / f"target-{ix}"
            target.mkdir()
            barrier.wait()
            assert transfer(engine, NATIVE, self.src, target, manifest, ["dir"],
                            total, False, lambda: None)
            assert transfer(engine, NATIVE, self.src, target, manifest, ["dir"],
                            total, True, lambda: None)
            for path, data in values.items():
                assert (target / path).read_bytes() == data
        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
            list(executor.map(one, range(8)))


if __name__ == "__main__":
    # Do not let unittest mistake the library path for a test name.
    sys.argv[:] = [sys.argv[0]]
    unittest.main(verbosity=2)
