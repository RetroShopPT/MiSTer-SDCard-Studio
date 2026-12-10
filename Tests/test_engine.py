"""Só usa bytes em memória e ficheiros temporários. Não solicita autorização."""
import hashlib
import io
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import call, patch
import tools as t

def layout():
    size = 127999672320
    offset = size - 8*t.MIB
    p = dict(PartitionMapPartitionOffset=t.MIB, Size=offset-t.MIB,TotalSize=offset-t.MIB-4096)
    q = dict(PartitionMapPartitionOffset=offset, Size=8*t.MIB,TotalSize=8*t.MIB-4096)
    mbr = bytearray(512)
    for i,part in enumerate([p,q]):
        mbr[450+16*i]=7
        struct.pack_into('<II',mbr,454+16*i,part['PartitionMapPartitionOffset']//512,part['Size']//512)
    mbr[-2:]=b'\x55\xaa'
    return bytes(mbr),p,q,size

class Tests(unittest.TestCase):
    def test_mbr_geometry_not_usable_space(self):
        old,p,q,size=layout()
        new=t.change_mbr(old,p,q,size)
        self.assertEqual([i for i in range(512) if old[i]!=new[i]],[466])
        self.assertEqual(new[466],162)

    def test_mbr_mismatch_rejected(self):
        old,p,q,size=layout()
        for pos in [450,454,458,466,470,474,478,510,511]:
            data=bytearray(old)
            data[pos]^=1
            with self.assertRaises(ValueError): t.change_mbr(bytes(data),p,q,size)
        with self.assertRaises(ValueError): t.change_mbr(old,p,q,size-512)

    def test_block_write_readback_in_memory_only(self):
        class Memory(io.BytesIO):
            def close(self): self.seek(0)
            def fileno(self): return -1
        old,p,q,size=layout()
        size=16*t.MIB
        p['Size']=7*t.MIB
        q['PartitionMapPartitionOffset']=8*t.MIB
        m=bytearray(old)
        struct.pack_into('<I',m,458,p['Size']//512)
        struct.pack_into('<I',m,470,q['PartitionMapPartitionOffset']//512)
        simulated=Memory(bytes(m)+b'?'*(size-len(m)))
        u=b'data'*1025
        with patch.object(t,'_raw_device',return_value=simulated) as opened,patch.object(t,'_ensure_dismounted'),patch.object(t,'same'),patch.object(t,'launch'), \
                patch.object(t,'_ms_boot_sha',hashlib.sha256(u).hexdigest()):
            card=dict(disk='FAKE',size=size)
            t._raw_boot(card,p,q,u)
            self.assertEqual(opened.call_args_list,[call(card,'r+b')])
            self.assertEqual(simulated.getvalue()[466],162)
            self.assertEqual(simulated.getvalue()[512:1024],bytes(512))
            self.assertEqual(simulated.getvalue()[t.MIB:q['PartitionMapPartitionOffset']],b'?'*(7*t.MIB))
            self.assertEqual(simulated.getvalue()[8*t.MIB:8*t.MIB+len(u)],u)

    def test_eligibility_and_protected_volumes(self):
        size=128*10**9
        a=dict(DeviceIdentifier='disk9',DeviceNode='/dev/disk9',WholeDisk=True,
               RemovableMedia=True,Writable=True,DeviceBlockSize=512,VirtualOrPhysical='Physical',
               DeviceTreePath='dummy',Size=size,BusProtocol='USB',Internal=False)
        hw=(22,size,'USB3.0 Card Reader',38)
        self.assertTrue(t.hardware('disk9',a,hw))
        for key,val in [('Internal',True),('WholeDisk',False),('RemovableMedia',False),
                        ('DeviceBlockSize',4096),('Writable',False),('VirtualOrPhysical','Virtual')]:
            self.assertFalse(t.hardware('disk9',dict(a,**{key:val}),hw))
        self.assertFalse(t.hardware('disk9',a,(22,size,'External SSD',4)))
        self.assertFalse(t.hardware('disk0',a,hw))
        with patch.object(t,'DENIED_HASHES',[hashlib.sha256(b'PRIVATE').hexdigest()]):
            self.assertFalse(t.partsafe({'VolumeUUID':'private'}))
        for item in [{'Content':'Apple_APFS'},{'VolumeName':'MiSTer'},{'VolumeName':'Backup'},
                     {'MountPoint':'/'}]:
            self.assertFalse(t.partsafe(item))

    def test_changed_card(self):
        with patch.object(t,'snapshot',return_value=({},dict(id='new'),[])):
            with self.assertRaises(ValueError):t.select('disk8','old')
        with patch.object(t,'physical',return_value=({'disk':'disk8','service':22},{})):
            with self.assertRaises(ValueError): t.same(dict(disk='disk8',service=21))

    def test_end_to_end_temporary_copy_verify_corrupt(self):
        with tempfile.TemporaryDirectory() as s,tempfile.TemporaryDirectory() as d:
            src,dst=Path(s),Path(d)
            files={'MiSTer':b'elf','linux/f':bytes(3*t.MIB),'.MiSTer.old':b'old','games/Óla':b'game'}
            dirs=['linux','games','games/empty']
            for p in dirs:(src/p).mkdir()
            for p,v in files.items():(src/p).write_bytes(v)
            manifest={k:hashlib.sha256(v).hexdigest() for k,v in files.items()}
            def copy(verify):
                with patch.object(t,'report'):
                    t.transfer(src,dst,manifest,dirs,sum(map(len,files.values())),verify,lambda:None)
            copy(False)
            copy(True)
            self.assertTrue((dst/'games/empty').is_dir())
            (dst/'MiSTer').write_bytes(b'bad')
            with self.assertRaisesRegex(ValueError,'SHA-256'): copy(True)
            with self.assertRaisesRegex(ValueError,'inesperados'):copy(False)

    def test_wrong_receipt_no_authorization(self):
        with tempfile.TemporaryDirectory() as s,patch.object(t,'select',return_value=({'size':128*10**9},{'label':'card','capacity':'128 GB'},[])), \
                patch.object(t,'prepare_source',return_value=(Path(s),{},[],0,'new')),patch.object(t,'authorize') as admin:
            with self.assertRaisesRegex(ValueError,'mudou'): t.perform('write','disk9','key',s,'stale')
            admin.assert_not_called()

if __name__=='__main__':unittest.main()
