"""Seal compiled native resources into a temporary build's already verified engine."""
import hashlib
from pathlib import Path
import sys


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def seal(root):
    root = Path(root).resolve()
    runtime = root / 'NativeRuntime'
    engine = root / 'tools.py'
    swift = root / 'Seal.swift'
    prefix = 'enum EngineSeal { static let sha256 = "'
    if swift.read_text() != prefix + digest(engine) + '" }\n':
        raise ValueError('Engine seal invalid before native packaging')
    source = engine.read_text()
    for key, name in (('_NATIVE_ADAPTER_SHA', 'native_transfer.py'),
                      ('_NATIVE_LIBRARY_SHA', 'StudioNativeTransfer.dylib')):
        marker = key + ' = ""'
        asset = runtime / name
        if source.count(marker) != 1 or not asset.is_file() or asset.is_symlink():
            raise ValueError('Native resource invalid: ' + name)
        source = source.replace(marker, key + ' = "' + digest(asset) + '"')
    engine.write_text(source)
    swift.write_text(prefix + digest(engine) + '" }\n')


if __name__ == '__main__':
    if len(sys.argv) != 2 or Path(sys.argv[1]).resolve() == Path(__file__).resolve().parents[1]:
        raise SystemExit('Seal only a temporary build directory.')
    seal(sys.argv[1])
