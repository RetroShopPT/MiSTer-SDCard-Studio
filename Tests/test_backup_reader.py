"""Leitura do cartão em memória e por canais UNIX locais. Sem discos nem privilégios."""
import contextlib
import hashlib
import io
import os
import plistlib
import socket
import stat
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import tools as t


class BackupHardware(unittest.TestCase):
    def setUp(self):
        self.disk = 'disk7'
        self.size = 128 * 10**9
        self.whole = dict(DeviceIdentifier='disk7', DeviceNode='/dev/disk7', WholeDisk=True,
                          RemovableMedia=True, Writable=False, DeviceBlockSize=512, Internal=False,
                          VirtualOrPhysical='Physical', DeviceTreePath='/test', Size=self.size,
                          BusProtocol='USB', Content='FDisk_partition_scheme')
        self.part = dict(DeviceIdentifier='disk7s1', ParentWholeDisk='disk7', WholeDisk=False,
                         DeviceBlockSize=512, VolumeName='MiSTer', FilesystemType='exfat',
                         VolumeUUID='simulated', MountPoint='/Volumes/MiSTer')
        self.service = (100, self.size, 'USB SD Reader', 101)

        def list_data(*args):
            self.assertEqual(args[:3], (t.DU, 'list', '-plist'))
            if args[-1] == 'physical':
                return plistlib.dumps({'AllDisksAndPartitions': [{'DeviceIdentifier': self.disk}]})
            self.assertEqual(args[-1], self.disk)
            return plistlib.dumps({'AllDisks': [self.disk, self.disk+'s1']})

        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(t, 'launch', side_effect=list_data))
        stack.enter_context(patch.object(t, 'info', side_effect=lambda d: {self.disk:self.whole, self.disk+'s1':self.part}[d]))
        stack.enter_context(patch.object(t, 'services', side_effect=lambda usb: {self.disk:self.service}))

    def test_write_protected_mister_card_and_independent_tokens(self):
        rows = t.list_backups()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['bytes'], self.size)
        self.assertEqual(t.list_backups([self.disk]), [])
        card, row, volumes = t.select_backup(self.disk, rows[0]['id'])
        self.assertEqual(row['label'], 'MiSTer')
        self.assertEqual(volumes, [self.whole, self.part])
        self.assertEqual(t.list_cards(), [])
        self.whole['Writable'] = True
        self.assertEqual(t.list_cards(), [])  # A proteção pelo nome mantém-se.
        self.part['VolumeName'] = 'MiSTer_Data'
        self.assertNotEqual(t.list_cards()[0]['id'], t.list_backups()[0]['id'])
        with self.assertRaises(ValueError):
            t.select(self.disk, t.list_backups()[0]['id'])
        with self.assertRaises(ValueError):
            t.select_backup(self.disk, t.list_cards()[0]['id'])
        with self.assertRaises(ValueError):
            t.select_backup(self.disk, row['id'])
        self.part.pop('MountPoint')
        self.part.pop('VolumeName')
        t.backup_same(card)
        self.service = (102, self.size, self.service[2], 101)
        with self.assertRaises(ValueError):
            t.backup_same(card)

    def test_reject_system_disks_virtual_drives_and_protected_volumes(self):
        for attr, value in [('Internal', True), ('RemovableMedia', False), ('DeviceBlockSize', 4096),
                            ('VirtualOrPhysical', 'Virtual'), ('BusProtocol', 'PCI'), ('OSInternal', True),
                            ('Content', 'GUID_partition_scheme'), ('DeviceNode', '/dev/disk0')]:
            with self.subTest(attr=attr), patch.dict(self.whole, {attr:value}):
                self.assertEqual(t.list_backups(), [])
        for attr, value in [('VolumeName', 'Time Machine'), ('Content', 'Apple_APFS'), ('MountPoint', '/'),
                            ('FilesystemType', 'hfs'), ('SystemImage', True), ('MountPoint', '/System/Volumes/Data')]:
            with self.subTest(attr=attr), patch.dict(self.part, {attr:value}):
                self.assertEqual(t.list_backups(), [])
        with patch.object(t, 'DENIED_HASHES', [hashlib.sha256(b'SIMULATED').hexdigest()]):
            self.assertEqual(t.list_backups(), [])
        self.service = (100, self.size, 'External SSD', 101)
        self.assertEqual(t.list_backups(), [])
        self.whole.update(BusProtocol='Secure Digital', Internal=True)
        self.assertEqual(len(t.list_backups()), 1)

    def test_descriptor_read_only_and_mounted_source_rejected(self):
        card = t.physical(self.disk, reading=True)[0]
        with patch.object(t, '_mounted', return_value=True), patch.object(os, 'open') as opener:
            with self.assertRaises(ValueError), t._backup_device(card):
                self.fail('Montagem ativa.')
            opener.assert_not_called()
        with patch.object(t, '_mounted', return_value=False), patch.object(os, 'open', return_value=175) as opener, \
                patch.object(os, 'fdopen', return_value=io.BytesIO()) as stream, patch.object(os, 'close') as close, \
                patch.object(os, 'fstat', return_value=SimpleNamespace(st_mode=stat.S_IFCHR)):
            with t._backup_device(card):
                pass
            opener.assert_called_once_with('/dev/rdisk7', os.O_RDONLY | os.O_NOFOLLOW)
            stream.assert_called_once_with(175, 'rb', buffering=0, closefd=False)
            close.assert_called_once_with(175)


class BackupStream(unittest.TestCase):
    def setUp(self):
        self.source = bytes(range(256)) * (t.MIB//256 + 2)
        self.card = {'disk': 'disk7', 'size': len(self.source), 'readOnly': True}
        self.messages = []
        self.output = io.BytesIO()

    def transfer(self, truncated=False, cancel=False, replaced=False):
        a, b = socket.socketpair()
        for end in (a, b):
            end.settimeout(3)
        errors = []

        def helper():
            with b, b.makefile('rb') as stream:
                try:
                    t.backup_helper(b, stream, t.token(self.card), self.card['disk'])
                except Exception as error:
                    errors.append(error)
                    with contextlib.suppress(OSError):
                        t._send(b, error=str(error))

        def stop():
            if cancel and self.output.tell() > 0:
                raise t.Cancelled()

        def check(card):
            if replaced:
                raise ValueError('O leitor ou o cartão mudou.')

        payload = self.source[:-1] if truncated else self.source
        with a, a.makefile('rb') as stream, patch.object(t, 'checkpoint', side_effect=stop), \
                patch.object(t, 'physical', return_value=(self.card, {})), \
                patch.object(t, '_backup_device', return_value=io.BytesIO(payload)), \
                patch.object(t, '_backup_guard', side_effect=check), \
                patch.object(t, 'report', side_effect=lambda *m: self.messages.append(m)), \
                patch.object(t, 'launch', side_effect=AssertionError('Processo externo')):
            worker = threading.Thread(target=helper)
            worker.start()
            try:
                result = t.backup_receive(a, stream, self.card, self.output)
            finally:
                worker.join(4)
                self.assertFalse(worker.is_alive())
                self.assertFalse(any(isinstance(e, socket.timeout) for e in errors))
        self.assertEqual(errors, [])
        return result

    def test_sector_exact_digest_and_progress(self):
        self.assertEqual(self.transfer(), hashlib.sha256(self.source).hexdigest())
        self.assertEqual(self.output.getvalue(), self.source)
        self.assertTrue(all(row[0] == 'A ler o cartão' for row in self.messages))
        self.assertAlmostEqual(self.messages[0][1], .03)
        self.assertAlmostEqual(self.messages[-1][1], .69)

    def test_cancel_and_close_helper_channel(self):
        with self.assertRaises(t.Cancelled):
            self.transfer(cancel=True)
        self.assertEqual(self.output.tell(), t.MIB)

    def test_reject_source_truncation_changed_identity_and_short_output(self):
        with self.assertRaisesRegex(ValueError, 'Leitura incompleta'):
            self.transfer(truncated=True)
        with self.assertRaisesRegex(ValueError, 'mudou'):
            self.transfer(replaced=True)
        self.output = Mock()
        self.output.write.return_value = 100
        with self.assertRaisesRegex(ValueError, 'Escrita incompleta'):
            self.transfer()

    def test_never_open_for_write_command_or_different_identity(self):
        with patch.object(t, '_backup_device') as opened, patch.object(t, 'physical', return_value=(self.card, {})):
            for command in (b'{"task":"full"}', b'{"task":"image"}', b'{"task":"probe"}', b'{"task":"backup"}'):
                with self.assertRaises(ValueError):
                    t.backup_helper(None, io.BytesIO(command+b'\n'), '0'*64, 'disk7')
            opened.assert_not_called()

    def test_corrupt_digest_and_bad_offsets_fail_closed(self):
        for data in [b'{"read":512}\n',
                     b'{"read":0}\n' + b'X'*512 + b'{"ok":"backup","length":512,"sha256":"bad"}\n']:
            wire = Mock()
            with patch.object(t, 'report'), self.assertRaises(ValueError):
                t.backup_receive(wire, io.BytesIO(data), {'size':512}, self.output)
            wire.shutdown.assert_called_once_with(socket.SHUT_RDWR)


if __name__ == '__main__':
    unittest.main()
