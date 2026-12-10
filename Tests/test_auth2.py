"""Lote de autorização simulado com canais UNIX locais. Nenhum disco ou diálogo real."""
import contextlib
import hashlib
import io
import socket
import threading
import unittest
from unittest.mock import Mock, patch

import tools as t


class BatchAuthorization(unittest.TestCase):
    def setUp(self):
        self.items = [({'disk': 'disk' + str(i), 'size': i * 10**9}, str(i) * 64) for i in (4, 5)]
        self.jobs = [[c['disk'], t.token(c), str(i) * 48] for i, (c, cid) in enumerate(self.items)]
        self.external = b'x' * 32
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(t.subprocess, 'Popen', side_effect=AssertionError('real process')))
        self.select = stack.enter_context(patch.object(t, 'select', side_effect=lambda disk, cid:
            (next(c for c, k in self.items if c['disk'] == disk and k == cid), {}, [])))
        self.auth = stack.enter_context(patch.object(t, '_mac_authorization',
            return_value=contextlib.nullcontext(self.external)))
        self.openfd = stack.enter_context(patch.object(t, '_authopen_fd', return_value=77))

    def test_request_bounds_and_duplicates(self):
        t._batch_validate(self.jobs[:1])
        for n in range(2, 9):
            t._batch_validate([['disk' + str(i+1), str(i) * 64, str(i) * 48] for i in range(n)])
        for bad in [[], [self.jobs[0]] * 9, [['disk0', 'a' * 64, 'b' * 48]],
                    [['disk1;foo', 'a' * 64, 'b' * 48]], [['disk2', 'a', 'b' * 48]],
                    [['disk2', 'a' * 64, 'c' * 49]], [None]]:
            with self.assertRaises(ValueError):
                t._batch_validate(bad)
        for field in range(3):
            bad = [j[:] for j in self.jobs]
            bad[1][field] = bad[0][field]
            with self.assertRaises(ValueError):
                t._batch_validate(bad)

    def test_rights_are_scoped_to_the_selected_devices(self):
        for purpose in ('access', 'backup', 'mister', 'image', 'format'):
            disks = ['disk4'] if purpose in ('access', 'backup', 'format') else ['disk4', 'disk5']
            modes = ['readonly'] if purpose in ('access', 'backup') else ['readonly', 'readwrite']
            self.assertCountEqual(t._authorization_rights(disks, purpose), [
                ('sys.openfile.' + mode + './dev/r' + disk).encode() for disk in disks for mode in modes])

    def test_invalid_right_scope_rejected(self):
        for disks, purpose in [([], 'mister'), (['disk1', 'disk1'], 'image'), (['disk1s1'], 'mister'),
                               (['disk0'], 'format'), (['disk1'], 'invalid'), (['disk1', 'disk2'], 'access'),
                               (['disk1', 'disk2'], 'backup'), (['disk1', 'disk2'], 'format')]:
            with self.assertRaises(ValueError):
                t._authorization_rights(disks, purpose)

    def test_read_only_flag_blocks_a_write_grant(self):
        card = dict(self.items[0][0], readOnly=True)
        grant = ('disk4', t.token(card), 'format', self.external)
        with patch.object(t._streaming, 'grant', grant, create=True), self.assertRaises(ValueError):
            t._open_card_fd(card, True)
        self.openfd.assert_not_called()

    def test_grant_binds_identity_disk_and_access_level(self):
        card = self.items[0][0]
        for purpose in ('mister', 'format', 'image', 'access', 'backup'):
            current = dict(card, readOnly=True) if purpose == 'backup' else card
            grant = ('disk4', t.token(current), purpose, self.external)
            with patch.object(t._streaming, 'grant', grant, create=True):
                for writable in (False, True):
                    self.openfd.reset_mock()
                    if writable and purpose in ('access', 'backup'):
                        with self.assertRaises(ValueError):
                            t._open_card_fd(current, writable)
                        self.openfd.assert_not_called()
                    else:
                        self.assertEqual(t._open_card_fd(current, writable), 77)
                        self.openfd.assert_called_once_with('disk4', writable, self.external)

    def test_no_grant_or_changed_card_fails_closed(self):
        card = self.items[0][0]
        for grant in (None, ('disk5', t.token(card), 'format', self.external),
                      ('disk4', t.token(dict(card, service=999)), 'format', self.external)):
            with patch.object(t._streaming, 'grant', grant, create=True), self.assertRaises(ValueError):
                t._open_card_fd(card, True)
        with patch.object(t._streaming, 'grant', ('disk4', t.token(card), 'format', self.external), create=True):
            for invalid in (0, 1, 'false', None):
                with self.assertRaises(ValueError):
                    t._open_card_fd(card, invalid)
        self.openfd.assert_not_called()

    def test_prompt_displays_only_bound_targets(self):
        prompt = t._batch_prompt(self.items)
        self.assertIn('disk4 (4 GB)', prompt)
        self.assertIn('disk5 (5 GB)', prompt)
        for card, cid in self.items:
            self.assertNotIn(cid, prompt)
            self.assertNotIn(t.token(card), prompt)

    def test_early_abort_and_card_exchange(self):
        for cancel in (True, False):
            with patch.object(t, 'select', return_value=({}, {}, [])), self.assertRaises(ValueError):
                with t.authorize_batch(self.items, Mock(), lambda: cancel):
                    self.fail('Autorizações canceladas ou inválidas não podem emitir sessões.')
        self.auth.assert_not_called()
        self.openfd.assert_not_called()

    def test_card_exchange_while_authorization_is_open(self):
        card = self.items[0][0]
        self.select.side_effect = [(card, {}, []), (dict(card, service=99), {}, [])]
        with patch.object(t, '_local_member') as worker, self.assertRaises(ValueError):
            with t.authorize_batch(self.items[:1], Mock(), lambda: False):
                self.fail('unexpected grant')
        self.auth.assert_called_once()
        worker.assert_not_called()
        self.openfd.assert_not_called()

    def test_one_prompt_two_independent_channels(self):
        messages = []
        closed = {disk: threading.Event() for disk in ('disk4', 'disk5')}
        def echo(sock, disk, identity, purpose, external, options):
            with sock:
                sock.settimeout(3)
                while sock.recv(1):
                    t._send(sock, disk=disk, matched=external == self.external, purpose=purpose, identity=identity)
            closed[disk].set()
        with patch.object(t, '_local_member', side_effect=echo) as worker:
            with t.authorize_batch(self.items, lambda *m: messages.append(m), lambda: False) as sessions:
                self.assertEqual(set(sessions), {'disk4', 'disk5'})
                self.auth.assert_called_once()
                prompt = t._batch_prompt(self.items)
                self.auth.assert_called_once_with(['disk4', 'disk5'], 'mister', prompt)
                sessions['disk4'][0].shutdown(socket.SHUT_RDWR)
                self.assertTrue(closed['disk4'].wait(2))
                self.assertFalse(closed['disk5'].is_set())
                peer, stream = sessions['disk5']
                peer.settimeout(2)
                peer.sendall(b'p')
                self.assertEqual(t._receive(stream), dict(disk='disk5', matched=True, purpose='mister',
                                                          identity=t.token(self.items[1][0])))
            self.assertTrue(closed['disk5'].wait(2))
            self.assertEqual(worker.call_count, 2)
            self.assertEqual(messages[-1][0], 'Autorização confirmada')
        self.openfd.assert_not_called()

    def test_worker_requests_ack_and_keeps_scope_local(self):
        disk, identity, _ = self.jobs[0]
        seen = []
        def check(*args):
            seen.append((t._streaming.ack, args[-1], t._streaming.grant))
        with patch.object(t, '_helper_run', side_effect=check), patch.object(t, '_streaming', threading.local()):
            a, b = socket.socketpair()
            with a, b:
                t._local_member(b, disk, identity, 'mister', self.external)
            self.assertEqual(seen, [(True, disk, (disk, identity, 'mister', self.external))])
            self.assertIsNone(t._streaming.grant)
            self.assertFalse(t._streaming.ack)

    def test_localized_prompt(self):
        for code, warning in [('en','will be erased'),('pt','apagados'),('es','borrarán'),('fr','effacées')]:
            with patch.object(t,'_streaming',Mock(language=code)):
                for purpose in ('image','mister'):
                    prompt=t._batch_prompt(self.items,purpose)
                    self.assertIn(warning,prompt)
                    self.assertIn('disk4',prompt)
                    self.assertIn('disk5',prompt)

    def test_macos_cancellation(self):
        self.auth.side_effect = ValueError('Autorização cancelada.')
        with patch.object(t, '_local_member') as worker, self.assertRaisesRegex(ValueError, 'cancelada'):
            with t.authorize_batch(self.items, Mock(), lambda: False):
                self.fail('unexpected grant')
        worker.assert_not_called()
        self.openfd.assert_not_called()

    def test_shutdown_before_surface_ack_stops_writes(self):
        # Antes do primeiro bloco, uma interrupção do canal impede o apagamento.
        content = b'K' * 512
        device = io.BytesIO(content)
        card = {'disk': 'disk8', 'size': 512}
        image = b'X' * 515141
        request = io.BytesIO(b'{"task":"probe"}\n{"task":"full"}\n' + image)
        with patch.object(t, 'physical', return_value=(card, {})), \
                patch.object(t, '_streaming', Mock(ack=True)), \
                patch.object(t, '_raw_device', side_effect=lambda *a: contextlib.nullcontext(device)), \
                patch.object(t, '_ms_boot_sha', hashlib.sha256(image).hexdigest()), \
                patch.object(t, '_ensure_dismounted'), patch.object(t, '_send'), \
                patch.object(t, 'launch') as run, patch.object(t, '_raw_boot') as boot:
            with self.assertRaisesRegex(ValueError, 'interrompido'):
                t._helper_run(None, request, t.token(card), 'disk8')
            self.assertEqual(device.getvalue(), content)
            run.assert_not_called()
            boot.assert_not_called()
