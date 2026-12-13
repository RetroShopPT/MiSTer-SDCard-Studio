"""Experimental C/POSIX transfer adapter for the MiSTer SDCard Studio 2.x engine.

The signed private Build 42 loads this verified adapter and library before
starting jobs. Only eligible file transfers select C. The Python path remains
available; a partial native write is never silently retried.
"""
from __future__ import annotations

import contextlib
import ctypes
import os
import time
from pathlib import Path


class Entry(ctypes.Structure):
    _fields_ = [
        ("path", ctypes.c_char_p),
        ("sha256", ctypes.c_ubyte * 32),
    ]


POLL = ctypes.CFUNCTYPE(
    ctypes.c_int,
    ctypes.c_void_p,
    ctypes.c_uint64,
    ctypes.c_uint32,
    ctypes.c_uint64,
)


def load_library(path):
    dll = ctypes.CDLL(str(Path(path).resolve()))
    fn = dll.studio_native_transfer
    fn.argtypes = [
        ctypes.c_int, ctypes.c_int, ctypes.POINTER(Entry),
        ctypes.c_size_t, ctypes.c_uint64, ctypes.c_int, POLL,
        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
        ctypes.POINTER(ctypes.c_uint64),
    ]
    fn.restype = ctypes.c_int
    return fn


def transfer(engine, native_function, source, dest, manifest, dirs,
             total, verify, guard):
    """Match the current transfer() preflight, path and mount rules.

    Each pass holds both directory descriptors while C operates strictly
    beneath them. Any error fails closed; no Python retry follows a
    potentially partial native write.
    """
    import stat

    if total < 0:
        raise ValueError("Tamanho inválido.")
    if not isinstance(manifest, dict):
        raise TypeError("Expected a manifest mapping")
    if len(manifest) > 0xFFFFFFFF:
        raise ValueError("Too many files")

    encoded = []
    entries = (Entry * len(manifest))()
    for i, (name, digest) in enumerate(manifest.items()):
        if not isinstance(name, str) or not isinstance(digest, str):
            raise ValueError("Invalid manifest entry")
        path = os.fsencode(name)
        if b"\x00" in path:
            raise ValueError("Invalid path")
        try:
            expected = bytes.fromhex(digest)
        except ValueError as exc:
            raise ValueError("Invalid SHA-256") from exc
        if len(expected) != 32:
            raise ValueError("Invalid SHA-256 length")
        encoded.append(path)
        entries[i].path = encoded[-1]
        entries[i].sha256 = (ctypes.c_ubyte * 32).from_buffer_copy(expected)

    started = last = time.monotonic()
    stage = "A verificar o cartão" if verify else "A copiar a MiSTer"
    low, scale = (.79, .185) if verify else (.51, .27)
    engine.checkpoint()
    origin = contextlib.nullcontext() if verify else engine.anchor(source, lambda: None)
    with origin as src, engine.anchor(dest, guard) as dst:
        if not verify:
            if os.path.samestat(os.fstat(src), os.fstat(dst)):
                raise ValueError("A origem coincide com o destino.")
            if not all(name.casefold() in engine._ms_ignore or name.startswith("._")
                       for name in os.listdir(dst)):
                raise ValueError("A nova partição contém ficheiros inesperados.")
            space = os.fstatvfs(dst) if hasattr(os, "fstatvfs") else os.statvfs(dest)
            if space.f_bavail * (space.f_frsize or space.f_bsize) <= total:
                raise ValueError("Espaço insuficiente na nova partição.")
        for ix, sub in enumerate(dirs, 1):
            engine.checkpoint()
            if verify and engine._readback_stopped():
                return False
            if ix % 50 == 1 and time.monotonic() - last >= 1:
                engine.report(
                    "A verificar pastas" if verify else "A criar pastas",
                    low,
                    engine.number(ix) + " de " + engine.number(len(dirs)) + " pastas",
                )
                last = time.monotonic()
            with engine._parent_at(dst, sub) as (parent, name, device):
                if not verify:
                    os.mkdir(name, dir_fd=parent)
                st = os.stat(name, dir_fd=parent, follow_symlinks=False)
                if not stat.S_ISDIR(st.st_mode) or st.st_dev != device:
                    raise ValueError("Pasta inválida — " + sub)

        engine.report(stage, low, engine.number(len(manifest)) + " ficheiros · C/POSIX ARM64")
        exception = []
        last_progress = last
        # The callback keeps cancellation and its error in Python.
        # ctypes callbacks cannot safely throw into a C frame.
        def poll(_, done, index, checked_total):
            nonlocal last_progress
            try:
                engine.checkpoint()
                if verify and engine._readback_stopped():
                    return 1
                now = time.monotonic()
                if now - last_progress >= 1:
                    elapsed = max(.001, now - started)
                    speed = done / elapsed
                    eta = (checked_total - done) / speed if speed else 0
                    engine.emit(
                        "progress", phase=stage,
                        fraction=low + scale * min(1, done / max(1, total)),
                        detail=(f"{engine.number(index)} de "
                                f"{engine.number(len(manifest))} ficheiros · "
                                f"{engine._throughput(done, total, elapsed)}"),
                        speed=speed, eta=max(0, eta),
                    )
                    last_progress = now
            except BaseException as exc:
                exception.append(exc)
                return 1
            return 0

        callback = POLL(poll)
        error = ctypes.create_string_buffer(512)
        copied = ctypes.c_uint64()
        src_fd = dst if verify else src
        state = native_function(
            src_fd, dst, entries, len(manifest), total, int(verify),
            callback, None, error, ctypes.sizeof(error), ctypes.byref(copied),
        )
        if exception:
            raise exception[0]
        if state == 1:
            if verify:
                return False
            raise InterruptedError("Cópia interrompida.")
        if state != 0:
            message = error.value.decode("utf-8", "replace")
            raise ValueError(message or "Erro no motor nativo.")
        if copied.value != total:
            raise ValueError("O tamanho total não coincide com a cópia verificada.")
        engine.checkpoint()
        elapsed = max(.001, time.monotonic() - started)
        speed = total / elapsed
        engine.emit(
            "progress", phase=stage, fraction=low + scale,
            detail=(f"{engine.number(len(manifest))} de "
                    f"{engine.number(len(manifest))} ficheiros · "
                    f"{engine._throughput(total, total, elapsed)}"),
            speed=speed, eta=0.0,
        )
        return True
