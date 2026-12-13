"""Check authorization text and language admission with no real devices or jobs."""
import unittest
from unittest.mock import patch

import tools as t


CODES = ('pt', 'en', 'es', 'fr', 'de', 'it', 'ja', 'hr', 'nl', 'fi', 'el', 'ko', 'nb', 'sv')


class Languages(unittest.TestCase):
    def test_authorization_text(self):
        self.assertEqual(t._LANGUAGES, CODES)
        card = dict(disk='disk9', size=32 * 10**9)
        seen = set()
        for code in CODES:
            with self.subTest(language=code), patch.object(t._streaming, 'language', code, create=True):
                def check(purpose, options=t._DEFAULT_OPTIONS):
                    items = [(dict(card, readOnly=purpose == 'backup'), 'private-id')]
                    text = t._batch_prompt(items, purpose, options)
                    self.assertIn('disk9 (32 GB)', text)
                    self.assertNotIn('private-id', text)
                    self.assertNotIn(text, seen, (code, purpose, text))
                    seen.add(text)
                    if purpose == 'format':
                        self.assertIn('MISTER_SD', text)
                        self.assertIn('exFAT', text)
                    return text

                check('access')
                check('backup')
                for purpose in ('format', 'mister', 'image'):
                    # Full verification with quick erase checks the target, not zeros.
                    for erase, verify in (('full', 'full'), ('full', 'data'), ('full', 'off'),
                                          ('quick', 'full'), ('quick', 'off')):
                        check(purpose, (erase, verify))

    def test_protocol_language_admission(self):
        job = 'ea16d1a7-2751-4946-9eb6-f0c22b92f08b'
        target = dict(disk='disk9', cid='a'*64)
        source = dict(disk='disk8', cid='b'*64)
        requests = [
            dict(op='write', items=[target], source='/test', approved='APAGAR'),
            dict(op='analyseClone', reader=source, items=[target]),
            dict(op='fullFormat', items=[target], approved='APAGAR'),
            dict(op='eject', **target),
            dict(op='testAccess', items=[target]),
            dict(op='probeAccess', items=[target]),
            dict(op='backup', items=[target], target='/test.img')
        ]
        for payload in requests:
            with self.subTest(op=payload['op']):
                service = t.Studio()
                try:
                    with patch.object(service.pool, 'submit') as submit, patch.object(t, '_lock_disk') as lock, \
                         patch.object(t, 'select', side_effect=ValueError('simulated')), patch.object(t, 'emit'):
                        for code in ('zz', 'auto', 'nb-NO', None, [], False, {}):
                            with self.assertRaises(ValueError):
                                service.handle(dict(payload, job=job, language=code))
                        submit.assert_not_called()
                        lock.assert_not_called()
                        for code in CODES:
                            with self.subTest(language=code):
                                service.handle(dict(payload, job=job, language=code))
                                if payload['op'] == 'eject':
                                    lock.assert_called_once_with('disk9')
                                    lock.reset_mock()
                                else:
                                    submit.assert_called_once()
                                    self.assertIn(code, submit.call_args.args)
                                    submit.reset_mock()
                                    service.running.clear()
                finally:
                    service.close()
