"""Lote de autorização simulado com canais UNIX locais. Nenhum disco ou diálogo real."""
import contextlib
import hashlib
import io
import json
import shlex
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import tools as t


class BatchAuthorization(unittest.TestCase):
    def setUp(self):
        self.items = [({'disk': 'disk' + str(i), 'size': i * 10**9}, str(i) * 64) for i in (4, 5)]
        self.jobs = [[c['disk'], t.token(c), str(i) * 48] for i, (c, cid) in enumerate(self.items)]
        self.path = '/private/tmp/sdcard-demo/pedido'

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

    def test_pinned_loader_rejects_changed_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            program = Path(tmp) / 'motor de teste.py'
            program.write_text('def _batch_client(*args): print("OK")\n')
            digest = hashlib.sha256(program.read_bytes()).hexdigest()
            command = [sys.executable] + t._batch_program(str(program), digest)[1:] + ['boot-batch']
            result = subprocess.run(command, capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 0)
            self.assertEqual(result.stdout, b'OK\n')
            program.write_text('print("INVALID")\n')
            result = subprocess.run(command, capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 71)
            self.assertEqual(result.stdout, b'')

    def test_prompt_displays_only_bound_targets(self):
        args = t._batch_command(self.path, self.items, self.jobs)
        self.assertEqual(args[0], '/usr/bin/osascript')
        self.assertEqual(args[2].count('with administrator privileges'), 1)
        self.assertIn('disk4 (4 GB)', args[-1])
        self.assertIn('disk5 (5 GB)', args[-1])
        command = shlex.split(args[-2])
        self.assertEqual(command[:5], ['/usr/bin/python3', '-I', '-S', '-B', '-c'])
        self.assertEqual(json.loads(command[-1]), self.jobs)
        with self.assertRaises(ValueError):
            t._batch_command(self.path, self.items, self.jobs[::-1])

    def test_early_abort_and_card_exchange(self):
        with patch.object(t.subprocess, 'Popen') as launch, patch.object(t, 'select', return_value=({}, {}, [])):
            for cancel in (False, True):
                with self.assertRaises(ValueError):
                    with t.authorize_batch(self.items, Mock(), lambda: cancel):
                        self.fail('Autorizações canceladas ou inválidas não podem emitir sessões.')
            launch.assert_not_called()

    def test_one_prompt_two_independent_channels(self):
        # Só se criam sockets locais. Um pedido terminado não pode fechar o outro.
        native_tmp = tempfile.TemporaryDirectory
        process = Mock(stderr=io.BytesIO())
        process.poll.return_value = None
        messages = []
        with contextlib.ExitStack() as stack:
            clients = {}
            connections = [[stack.enter_context(p) for p in socket.socketpair()] for _ in self.items]
            server = Mock()
            server.__enter__ = Mock(return_value=server)
            server.__exit__ = Mock(return_value=False)
            server.bind.side_effect = lambda path: Path(path).touch()
            server.accept.side_effect = [(peer, None) for peer, _ in connections]
            stack.enter_context(patch.object(t.socket, 'socket', return_value=server))
            def simulate(args, **kwargs):
                _, path, _, jobs = shlex.split(args[-2])[-4:]
                for (disk, identity, nonce), (_, c) in zip(json.loads(jobs)[::-1], connections):
                    c.settimeout(2)
                    clients[disk] = c
                    t._send(c, disk=disk, hello=nonce)
                return process
            stack.enter_context(patch.object(t, 'select', side_effect=lambda disk, cid:
                                          (next(card for card, _ in self.items if card['disk'] == disk), {}, [])))
            stack.enter_context(patch.object(t.tempfile, 'TemporaryDirectory',
                                            side_effect=lambda **kw: native_tmp(prefix='sdcard-', dir='/tmp')))
            stack.enter_context(patch.object(t, '_peer_uid', return_value=0))
            launch = stack.enter_context(patch.object(t.subprocess, 'Popen', side_effect=simulate))
            with t.authorize_batch(self.items, lambda *m: messages.append(m), lambda: False) as sessions:
                self.assertEqual(set(sessions), {'disk4', 'disk5'})
                self.assertEqual(launch.call_count, 1)
                sessions['disk4'][0].shutdown(socket.SHUT_RDWR)
                self.assertEqual(clients['disk4'].recv(8), b'')
                t._send(clients['disk5'], ok='probe')
                self.assertEqual(t._receive(sessions['disk5'][1]), {'ok': 'probe'})
            self.assertEqual(clients['disk5'].recv(8), b'')
            self.assertEqual(messages[-1][0], 'Autorização confirmada')

    def test_unauthorized_peer_or_wrong_nonce_is_rejected(self):
        process = Mock()
        process.poll.return_value = None
        for uid, hello in [(501, 'a'), (0, 'b')]:
            with contextlib.ExitStack() as stack, patch.object(t, '_peer_uid', return_value=uid):
                peer, other = [stack.enter_context(p) for p in socket.socketpair()]
                t._send(other, disk='disk4', hello=hello)
                server = Mock()
                server.accept.return_value = peer, None
                with self.assertRaises(ValueError):
                    t._batch_accept(server, process, {'disk4': 'a'}, stack, lambda: False)

    def test_worker_requests_ack(self):
        client = Mock()
        client.__enter__ = Mock(return_value=client)
        client.__exit__ = Mock(return_value=False)
        client.makefile.return_value = io.BytesIO()
        ack = []
        with patch.object(t, '_batch_owner'), patch.object(t, '_peer_uid', return_value=501), \
                patch.object(t.socket, 'socket', return_value=client), \
                patch.object(t, '_helper_run', side_effect=lambda *args: ack.append((t._streaming.ack, args[-1]))), \
                patch.object(t, '_streaming', Mock()):
            t._batch_member(self.path, '501', *self.jobs[0])
        self.assertEqual(ack, [(True, 'disk4')])

    def test_localized_prompt(self):
        for code, warning in [('en','will be erased'),('pt','apagados'),('es','borrarán'),('fr','effacées')]:
            with patch.object(t,'_streaming',Mock(language=code)):
                for purpose in ('image','mister'):
                    prompt=t._batch_command(self.path,self.items,self.jobs,purpose)[-1]
                    self.assertIn(warning,prompt)
                    self.assertIn('disk4',prompt)
                    self.assertIn('disk5',prompt)

    def test_macos_cancellation(self):
        process = Mock(stderr=io.BytesIO(b'execution error (-128)'))
        process.poll.return_value = 1
        with contextlib.ExitStack() as stack, self.assertRaisesRegex(ValueError, 'cancelada'):
            t._batch_accept(Mock(), process, {'disk4': 'a'}, stack, lambda: False)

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
