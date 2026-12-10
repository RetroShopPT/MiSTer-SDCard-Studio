"""Só volumes simulados, sem privilégios e sem invocar diskutil."""
import concurrent.futures as futures
import hashlib
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import tools as t


class Volumes(unittest.TestCase):
    def setUp(self):
        workspace=tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.tmp=Path(workspace.name)
        self.src=self.tmp/'master'
        self.dst=self.tmp/'MiSTer_Data'
        self.src.mkdir()
        self.dst.mkdir()
        self.data=b'12345678'
        (self.src/'MiSTer').write_bytes(self.data)
        self.manifest={'MiSTer':hashlib.sha256(self.data).hexdigest()}
        self.total=len(self.data)
        for name in ('emit','report','checkpoint'):
            mock=patch.object(t,name,create=True)
            setattr(self,name,mock.start())
            self.addCleanup(mock.stop)

    def copy(self,verify=False,guard=lambda:None):
        t.transfer(self.src,self.dst,self.manifest,[],self.total,verify,guard)

    def test_eight_pinned_targets_in_parallel(self):
        before=Path.cwd()
        barrier=threading.Barrier(8,timeout=6)
        def run(i):
            src=self.tmp/('local'+str(i))
            dst=self.tmp/('MiSTer_Data '+str(i))
            src.mkdir()
            dst.mkdir()
            values={'linux/sub/file':bytes([i])*8192,'MiSTer':str(i).encode()}
            (src/'linux/sub').mkdir(parents=True)
            for rel,b in values.items(): (src/rel).write_bytes(b)
            manifest={rel:hashlib.sha256(b).hexdigest() for rel,b in values.items()}
            def guard():
                barrier.wait()
                self.assertEqual(Path.cwd(),before)
            for verify in (False,True):
                t.transfer(src,dst,manifest,['linux','linux/sub'],sum(map(len,values.values())),verify,guard)
            for rel,b in values.items(): self.assertEqual((dst/rel).read_bytes(),b)
            (dst/'._data').write_bytes(b'junk')
            self.assertEqual(t.clean_card(dst,set(values),guard,lambda *a:None),1)
        with patch.object(os,'chdir',side_effect=AssertionError('chdir')),futures.ThreadPoolExecutor(8) as pool:
            list(pool.map(run,range(8)))
        self.assertEqual(Path.cwd(),before)

    def test_guard_swap_before_write_rejected(self):
        def swap():
            self.dst.rename(self.tmp/'original')
            self.dst.mkdir()
        with self.assertRaisesRegex(ValueError,'montagem'):
            self.copy(guard=swap)
        self.assertFalse(list(self.dst.iterdir()))
        self.assertFalse(list((self.tmp/'original').iterdir()))

    def test_guard_rejects_switch_before_cleanup(self):
        def swap():
            self.dst.rename(self.tmp/'original')
            self.dst.mkdir()
            (self.dst/'._other').write_bytes(b'data')
        with self.assertRaisesRegex(ValueError,'montagem'):
            t.clean_card(self.dst,set(),swap,lambda *args:None)
        self.assertTrue((self.dst/'._other').is_file())

    def test_no_escape_or_symlinks(self):
        (self.dst/'alias').symlink_to(self.src)
        os_fd=os.open(self.dst,os.O_RDONLY|os.O_DIRECTORY)
        self.addCleanup(os.close,os_fd)
        for rel in ['alias/test','../test','x//file',str(self.tmp/'escape'),'./test']:
            with self.assertRaises((OSError,ValueError)):
                with t._file_at(os_fd,rel,True) as file:
                    file.write(b'x')
        self.assertFalse((self.src/'test').exists())
        self.assertFalse((self.tmp/'test').exists())
        self.assertFalse((self.tmp/'escape').exists())

    def test_cancellation_inside_file(self):
        self.checkpoint.side_effect=[None,None,None,InterruptedError('cancelado')]
        with patch.object(t,'_ms_chunk',2),self.assertRaises(InterruptedError):
            self.copy()
        self.assertEqual((self.dst/'MiSTer').read_bytes(),self.data[:2])

    def test_mount_suffix_can_change_between_passes(self):
        current=self.dst
        other=self.tmp/'MiSTer_Data 2'
        ejected=False
        def launch(*args):
            nonlocal current,ejected
            if args[0]!=t.DU: return
            if args[1]=='mount':
                current.rename(other)
                self.dst.mkdir()
                (self.dst/'._other').touch()
                current=other
                (current/'._junk').touch()
            elif args[1]=='eject':
                self.assertEqual(args[-1],'disk8')
                ejected=True
        self.checkpoint.side_effect=lambda: self.assertFalse(ejected)
        with patch.object(t,'launch',side_effect=launch),patch.object(t,'same'), \
                patch.object(t,'mount_data',side_effect=lambda *a:current):
            t.install({'disk':'disk8'},'uuid',self.src,self.manifest,[],self.total)
        self.assertTrue(ejected)
        self.assertTrue((self.dst/'._other').exists())
        self.assertFalse((other/'._junk').exists())
        self.assertEqual((other/'MiSTer').read_bytes(),self.data)
        self.assertEqual(self.emit.call_args.kwargs['bytes'],self.total)
        rates=[c.kwargs for c in self.emit.call_args_list if c.args==('progress',)]
        self.assertEqual(len(rates),2)
        for rate in rates:
            self.assertGreater(rate['speed'],0)
            self.assertEqual(rate['eta'],0)

    def test_cancel_before_ejection(self):
        calls=[]
        def reject(stage,*args):
            if stage=='A ejetar o cartão':
                self.checkpoint.side_effect=InterruptedError('cancelado')
        self.report.side_effect=reject
        with patch.object(t,'launch',side_effect=lambda *a:calls.append(a)),patch.object(t,'same'), \
                patch.object(t,'mount_data',return_value=self.dst),self.assertRaises(InterruptedError):
            t.install({'disk':'disk8'},'uuid',self.src,self.manifest,[],self.total)
        self.assertNotIn((t.DU,'eject','disk8'),calls)
        self.assertFalse(any(c.args==('done',) for c in self.emit.call_args_list))


if __name__=='__main__': unittest.main()
