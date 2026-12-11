"""Exercise the diskutil error classifier without touching real volumes."""
import subprocess
import unittest
from unittest.mock import patch
import tools as t


class VolumeVerificationErrors(unittest.TestCase):
    def call(self, op='verifyVolume', stdout=b'', stderr=b'', code=1):
        args=(t.DU,op,'disk42s1')
        with patch.object(t.subprocess, 'run', return_value=subprocess.CompletedProcess(args,code,stdout,stderr)):
            return t.launch(*args)

    def test_busy_on_either_stream(self):
        for stdout, stderr in ((b'Error -69673: unable to unmount',b'other'),(b'',b'Error (-69673)')):
            with self.subTest(stdout=stdout), self.assertRaises(t._VolumeBusy):
                self.call(stdout=stdout,stderr=stderr)

    def test_not_busy_for_other_commands_or_codes(self):
        for op,msg in (('verifyVolume',b'-696730'),('verifyVolume',b'69673'),
                       ('verifyVolume',b'-69842'),('partitionDisk',b'-69673'),('eject',b'-69673')):
            with self.subTest(op=op,msg=msg), self.assertRaises(ValueError) as err:
                self.call(op, stderr=msg)
            self.assertNotIsInstance(err.exception,t._VolumeBusy)

    def test_exit_zero_wins_over_warning(self):
        self.assertEqual(self.call(stdout=b'OK',stderr=b'-69673',code=0),b'OK')
