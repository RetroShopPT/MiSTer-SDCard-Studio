"""Optional readback exercise in a private temp folder. No external software or cards."""
import hashlib
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import tools as t


def run():
    with tempfile.TemporaryDirectory() as tmp, patch.object(t, 'emit'), \
         patch.object(t,'launch',side_effect=AssertionError('Unexpected external command')):
        source=Path(tmp)/'source'
        dest=Path(tmp)/'target'
        source.mkdir()
        dest.mkdir()
        dirs=['d%04d'%i for i in range(2077)]
        for d in dirs:
            (source/d).mkdir()
        manifest={}
        total=0
        for i in range(27541):
            rel=f'{dirs[i%len(dirs)]}/entry-{i:05d}'
            data=hashlib.sha256(rel.encode()).digest()*(i%65)
            total+=len(data)
            (source/rel).write_bytes(data)
            manifest[rel]=hashlib.sha256(data).hexdigest()
        def transfer(verify):
            if t.transfer(source,dest,manifest,dirs,total,verify,lambda:None) is not True:
                raise RuntimeError('Incomplete pass')
        transfer(False)
        transfer(True)
        print(f'OK · {len(manifest)} files · {len(dirs)} directories · {total} bytes · SHA-256')
        target=dest/rel
        target.write_bytes(bytes([data[0]^1])+data[1:])
        try:
            transfer(True)
        except ValueError as err:
            if 'SHA-256' not in str(err) or rel not in str(err):
                raise
            print('OK · rejected a single flipped bit in the final file')
        else:
            raise AssertionError('Corruption not detected')


if __name__=='__main__':
    run()
