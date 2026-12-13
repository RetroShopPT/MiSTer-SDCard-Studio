"""Exercise the automatically selected native backend using only synthetic folders."""
import hashlib
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

base=Path(sys.argv[1]).resolve()
sys.path.insert(0,str(base))
import tools as t
assert Path(t.__file__).resolve().parent==base
assert t._setup_native(), 'Sealed native library could not be loaded: '+t._native_problem
backend=t._native_backend
assert backend is not None
assert t._native_eligible({str(i):'' for i in range(2000)},2000)
assert not t._native_eligible({'one':''},256*1024*1024)
with tempfile.TemporaryDirectory(prefix='studio42-native-') as tmp:
    root=Path(tmp);src=root/'source';dst=root/'target';small=root/'small'
    for folder in (src,dst,small): folder.mkdir()
    manifest={}
    for i in range(2000):
        data=bytes((i%256,));name=f'file{i:05d}'
        (src/name).write_bytes(data);manifest[name]=hashlib.sha256(data).hexdigest()
    events=[]
    with patch.object(t,'emit',side_effect=lambda kind,**kw:events.append((kind,kw))), patch.object(t,'launch',side_effect=AssertionError('No device operation')):
        assert t.transfer(src,dst,manifest,[],2000,False,lambda:None) is True
        assert t.transfer(src,dst,manifest,[],2000,True,lambda:None) is True
        assert sum(kind=='progress' and 'C/POSIX ARM64' in fields.get('detail','') for kind,fields in events)==2
        assert all((dst/name).read_bytes()==(src/name).read_bytes() for name in manifest)
        last=next(reversed(manifest));(dst/last).write_bytes(b'!')
        try: t.transfer(src,dst,manifest,[],2000,True,lambda:None)
        except ValueError as exc: assert 'SHA-256 divergente' in str(exc), exc
        else: raise AssertionError('Changed bit not detected')
        events.clear()
        t.transfer(src,small,{'file00000':manifest['file00000']},[],1,False,lambda:None)
        assert any(kind=='progress' for kind,fields in events)
        assert not any('C/POSIX ARM64' in fields.get('detail','') for _,fields in events)
        assert (small/'file00000').read_bytes()==(src/'file00000').read_bytes()
    runtime=base/'NativeRuntime'
    tampered=root/'tampered';tampered.mkdir()
    (tampered/'native_transfer.py').write_bytes((runtime/'native_transfer.py').read_bytes()+b'\n# altered')
    (tampered/'StudioNativeTransfer.dylib').write_bytes((runtime/'StudioNativeTransfer.dylib').read_bytes())
    try: t._load_native(tampered,t._NATIVE_ADAPTER_SHA,t._NATIVE_LIBRARY_SHA)
    except (ValueError,OSError): pass
    else: raise AssertionError('Unsealed adapter accepted')
    (tampered/'native_transfer.py').write_bytes((runtime/'native_transfer.py').read_bytes())
    (tampered/'StudioNativeTransfer.dylib').write_bytes(b'wrong')
    try: t._load_native(tampered,t._NATIVE_ADAPTER_SHA,t._NATIVE_LIBRARY_SHA)
    except (ValueError,OSError): pass
    else: raise AssertionError('Unsealed library accepted')
print('Packaged native OK · 2,000 files · automatic C/Python selection · corruption rejected · both seals enforced')
