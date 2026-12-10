"""Só suportes simulados. Proíbe comandos externos e verifica os dois papéis."""
import contextlib
import os
from pathlib import Path
import plistlib
import tempfile
import unittest
from unittest.mock import patch

import tools as t


class CloneGuard(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.base = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.root = self.base / 'MiSTer_Data 1'
        self.root.mkdir()
        (self.root/'linux').mkdir()
        for rel in t._ms_required:
            (self.root/rel).write_bytes(b'boot')
        self.src, self.dst = 'disk4', 'disk8'
        self.data, self.hw, self.ids = {}, {}, {}
        for i, disk in enumerate((self.src, self.dst)):
            size = (128 + 128*i)*10**9
            self.hw[disk] = (100+i, size, 'USB SD Reader', 200)
            self.ids[disk] = [disk, disk+'s1']
            self.data[disk] = dict(DeviceIdentifier=disk, DeviceNode='/dev/'+disk, WholeDisk=True,
                                   RemovableMedia=True, Writable=bool(i), DeviceBlockSize=512,
                                   Internal=False, VirtualOrPhysical='Physical', BusProtocol='USB',
                                   Size=size, DeviceTreePath='/mock/'+disk, Content='FDisk_partition_scheme')
            self.data[disk+'s1'] = dict(DeviceIdentifier=disk+'s1', ParentWholeDisk=disk,
                                         WholeDisk=False, DeviceBlockSize=512, FilesystemType='exfat',
                                         VolumeUUID='fake-'+disk, VolumeName='MiSTer_Data' if i else 'MiSTer')
        self.part = self.data[self.src+'s1']
        self.part['MountPoint'] = str(self.root)
        self.lookup = self.part

        def launch(*args):
            self.assertEqual(args[:3], (t.DU, 'list', '-plist'))
            if args[-1] == 'physical':
                return plistlib.dumps({'AllDisksAndPartitions':[{'DeviceIdentifier':d} for d in self.ids]})
            return plistlib.dumps({'AllDisks':self.ids[args[-1]]})

        # O disco de teste está numa pasta privada, sem volumes físicos montados.
        original = t.partsafe
        def safe(v, **kwargs):
            m = v.get('MountPoint', '')
            if m.startswith(str(self.base)+'/'):
                v = dict(v, MountPoint='/Volumes/'+Path(m).name)
            return original(v, **kwargs)
        self.ismount = stack.enter_context(patch.object(t.os.path, 'ismount', return_value=True))
        stack.enter_context(patch.object(t, '_CLONE_VOLUMES', self.base))
        stack.enter_context(patch.object(t, 'partsafe', side_effect=safe))
        stack.enter_context(patch.object(t, 'info', side_effect=lambda k:self.lookup if k == self.root else self.data[k]))
        stack.enter_context(patch.object(t, 'services', return_value=self.hw))
        stack.enter_context(patch.object(t, 'launch', side_effect=launch))
        stack.enter_context(patch.object(t.subprocess, 'Popen', side_effect=AssertionError('Processo externo')))
        self.rows = t.clone_cards()
        self.ids_pair = (self.src, self.rows[0][0]['id'], self.dst, self.rows[1][0]['id'])

    def test_pair_on_one_usb_hub_and_write_protected_source(self):
        sources, targets = self.rows
        self.assertEqual([(x['disk'], x['bytes']) for x in sources], [('disk4', 128*10**9)])
        self.assertEqual([(x['disk'], x['bytes']) for x in targets], [('disk8', 256*10**9)])
        self.assertEqual(t.clone_cards(exclude=[self.src]), ([],targets))
        self.assertEqual(t.clone_cards(exclude=[self.dst]), (sources,[]))
        source, dest, root = t.clone_pair(*self.ids_pair)
        self.assertEqual(root,self.root)
        self.assertTrue(source['readOnly'])
        self.assertNotIn('readOnly',dest)
        t.clone_source_guard(source,root)
        self.assertEqual(t.clone_pair(*self.ids_pair), (source,dest,root))

    def test_same_disk_has_two_ids_but_is_not_a_pair(self):
        self.data[self.src]['Writable'] = True
        self.part['VolumeName'] = 'MiSTer_Data'
        sources, targets = t.clone_cards()
        self.assertEqual(len(targets),2)
        self.assertNotEqual(sources[0]['id'],targets[0]['id'])
        with self.assertRaises(ValueError):
            t.clone_pair(self.src, sources[0]['id'], self.src, targets[0]['id'])

    def test_reject_aliases_and_destination_mount_overlap(self):
        for alias in ('service','port','mount'):
            with self.subTest(alias=alias), patch.dict(self.hw), patch.dict(self.data[self.dst]), \
                    patch.dict(self.data[self.dst+'s1']):
                if alias == 'service':
                    self.hw[self.dst]=(self.hw[self.src][0],)+self.hw[self.dst][1:]
                elif alias=='port':
                    self.data[self.dst]['DeviceTreePath']=self.data[self.src]['DeviceTreePath']
                else:
                    self.data[self.dst+'s1']['MountPoint']=str(self.root)
                sources,targets=t.clone_cards()
                with self.assertRaisesRegex(ValueError,'mesmo cartão'):
                    t.clone_pair(self.src,sources[0]['id'],self.dst,targets[0]['id'])

    def test_invalid_fat_volume_or_missing_boot_files(self):
        for fs in ('msdos','fat32','exfat'):
            with patch.dict(self.part,FilesystemType=fs):
                self.assertTrue(t.clone_cards()[0])
        for v in (dict(FilesystemType='ntfs'),dict(MountPoint=''),dict(MountPoint='/'),
                  dict(SystemImage=True),dict(FilesystemType='apfs')):
            with patch.dict(self.part,v):
                self.assertEqual(t.clone_cards()[0],[])
        with patch.dict(self.ids,{self.src:[self.src,self.src+'s1',self.src+'s2']}):
            self.data[self.src+'s2']=dict(self.part,DeviceIdentifier=self.src+'s2')
            self.assertFalse(t.clone_cards()[0])
        self.ismount.return_value=False
        self.assertFalse(t.clone_cards()[0])
        self.ismount.return_value=True
        for rel in t._ms_required:
            p=self.root/rel
            p.unlink()
            self.assertFalse(t.clone_cards()[0])
            p.touch()
            self.assertFalse(t.clone_cards()[0])
            p.write_bytes(b'boot')
        folder=self.root/'linux'
        folder.rename(self.base/'unsafe')
        folder.symlink_to(self.base/'unsafe',target_is_directory=True)
        self.assertFalse(t.clone_cards()[0])

    def test_guard_rejects_reused_device_and_remounted_volume(self):
        source, _, root = t.clone_pair(*self.ids_pair)
        with patch.dict(self.hw,{self.src:(300,)+self.hw[self.src][1:]}):
            with self.assertRaises(ValueError):
                t.clone_source_guard(source,root)
        with patch.dict(self.part,VolumeUUID='changed'):
            with self.assertRaises(ValueError):
                t.clone_source_guard(source,root)
        self.lookup=dict(self.part,DeviceIdentifier='disk8s1')
        with self.assertRaises(ValueError):
            t.clone_source_guard(source,root)
        self.lookup=self.part
        root.rename(self.base/'old')
        import shutil
        shutil.copytree(self.base/'old',root)
        with self.assertRaisesRegex(ValueError, 'montagem'):
            t.clone_source_guard(source,root)

    def test_destination_removed_or_protected(self):
        for v in (dict(Writable=False),dict(Internal=True),dict(RemovableMedia=False)):
            with patch.dict(self.data[self.dst],v):
                self.assertFalse(t.clone_cards()[1])
                with self.assertRaises(ValueError):
                    t.clone_pair(*self.ids_pair)
        with patch.dict(self.data[self.dst+'s1'],VolumeName='MiSTer'):
            self.assertFalse(t.clone_cards()[1])
            with self.assertRaises(ValueError):
                t.clone_pair(*self.ids_pair)
