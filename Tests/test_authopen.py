"""Apenas sockets locais, authopen simulado e descritores de /dev/null."""
import contextlib
import errno
import os
import socket
import stat
import struct
import subprocess
import unittest
from unittest.mock import Mock, patch

import tools as t


class AuthopenTests(unittest.TestCase):
    def setUp(self):
        stack=contextlib.ExitStack()
        self.addCleanup(stack.close)
        self.secret=b'Z'*32
        self.source=os.open(os.devnull,os.O_RDONLY)
        stack.callback(os.close,self.source)
        self.node=os.fstat(self.source)
        self.lstat=stack.enter_context(patch.object(t.os,'lstat',return_value=self.node))
        self.proc=Mock(returncode=0)
        self.proc.poll.return_value=0
        self.count=1
        self.messages=1
        self.writer=stack.enter_context(patch.object(t.subprocess,'Popen',side_effect=self.spawn))

    def spawn(self,args,**kwargs):
        self.assertEqual(args[:4],['/usr/libexec/authopen','-stdoutpipe','-extauth','-o'])
        self.assertEqual(args[5:],['/dev/rdisk7'])
        self.assertEqual(kwargs['stdin'],subprocess.PIPE)
        self.assertEqual(kwargs['stderr'],subprocess.DEVNULL)
        self.assertTrue(kwargs['close_fds'])
        self.assertFalse(kwargs.get('shell'))
        self.assertNotIn(self.secret.decode(),repr(kwargs)+repr(args))
        channel=kwargs['stdout']
        for _ in range(self.messages):
            rights=[]
            if self.count:
                packed=struct.pack('i',self.source)*self.count
                rights=[(socket.SOL_SOCKET,socket.SCM_RIGHTS,packed)]
            channel.sendmsg([b'x'],rights)
        return self.proc

    def rejected(self,writable=False):
        with self.assertRaises(PermissionError) as err:
            t._authopen_fd('disk7',writable,self.secret)
        self.assertEqual(err.exception.errno,errno.EPERM)
        self.assertEqual(err.exception.filename,'/dev/rdisk7')
        self.assertNotIn(self.secret.decode(),str(err.exception))

    def test_argv_stdin_and_cloexec(self):
        for writable,mode in [(False,os.O_RDONLY),(True,os.O_RDWR)]:
            fd=os.open(os.devnull,mode)
            self.addCleanup(os.close,fd)
            self.source=fd
            opened=t._authopen_fd('disk7',writable,self.secret)
            try:
                self.assertNotEqual(opened,fd)
                self.assertEqual(self.writer.call_args.args[0][4],str(mode))
                self.assertFalse(os.get_inheritable(opened))
                self.assertTrue(os.path.samestat(os.fstat(opened),self.node))
                self.assertEqual(self.proc.communicate.call_args.kwargs['input'],self.secret)
            finally:
                os.close(opened)

    def test_validation(self):
        for node,flag,blob in [('disk0',True,self.secret),('rdisk7',True,self.secret),
                               ('disk7s1',False,self.secret),('disk7',1,self.secret),
                               ('disk7',False,b'a'*31),('disk7',False,b'a'*33),
                               ('disk7',False,self.secret.decode())]:
            with self.assertRaises(ValueError):
                t._authopen_fd(node,flag,blob)
        self.writer.assert_not_called()
        self.lstat.return_value=Mock(st_mode=stat.S_IFLNK)
        self.rejected()
        self.writer.assert_not_called()

    def test_changed_device_and_access_mode(self):
        self.rejected(writable=True)
        self.lstat.side_effect=[self.node,Mock(st_mode=stat.S_IFCHR,st_rdev=self.node.st_rdev+1)]
        self.rejected()

    def test_eof_or_no_rights(self):
        self.messages=0
        self.rejected()
        self.messages=1
        self.count=0
        self.rejected()

    def test_multiple_and_truncated_descriptors(self):
        for self.count,self.messages in [(2,1),(1,2),(12,1)]:
            with patch.object(t.os,'close',wraps=os.close) as close:
                self.rejected()
                # Darwin pode descartar todos os descritores de um pacote truncado.
                if self.count<=8: self.assertGreaterEqual(close.call_count,1)
                for call in close.call_args_list:
                    with self.assertRaises(OSError): os.fstat(call.args[0])
            self.assertTrue(os.path.samestat(os.fstat(self.source),self.node))

    def test_exit_code_and_timeout(self):
        self.proc.returncode=1
        self.rejected()
        self.proc.poll.return_value=None
        self.proc.communicate.side_effect=subprocess.TimeoutExpired('authopen',120,stderr=self.secret)
        self.rejected()
        self.proc.kill.assert_called_once()
        self.proc.wait.assert_called_once()
