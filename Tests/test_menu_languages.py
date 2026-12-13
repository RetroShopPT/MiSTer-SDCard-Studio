"""Check the Swift source tables without running the application or its engine."""
import json
from pathlib import Path
import re
import unittest

PROJECT = Path(__file__).resolve().parent.parent
LANGS = 'pt en es fr de it ja hr nl fi el ko nb sv'.split()
ROW = re.compile(r'^    ("(?:[^"\\]|\\.)+"):\s*(\[.*?\])(?=,?\s*\n)', re.S|re.M)

class StoreMenu(unittest.TestCase):
    def test_all_text(self):
        seen = set()
        for name in ['Language','EngineText','HistoryText','ViewsText']:
            source = (PROJECT / (name + '.swift')).read_text()
            for row in ROW.finditer(source):
                key, texts = map(json.loads, row.groups())
                seen.add(key)
                self.assertEqual(len(texts), len(LANGS)-1, key)
                for code, entry in zip(LANGS[1:], texts):
                    label = code+' '+key
                    self.assertTrue(entry.strip(),label)
                    self.assertEqual(key.count('%@'),entry.count('%@'),label)
                    self.assertNotIn('%',entry.replace('%@',''),label)
                    if key.startswith('Início;'):
                        self.assertEqual(len(entry.split(';')),11,label)
                    if name == 'EngineText':
                        self.assertEqual(entry.startswith(' '),key.startswith(' '),label)
                        self.assertEqual(entry.endswith(' '),key.endswith(' '),label)
        self.assertEqual(len(seen),577)
        self.assertIn("Última versão",seen)
        self.assertIn("Clonar e expandir",seen)
        self.assertIn("Verificar atualizações",seen)
        self.assertIn("ZIP republicado",seen)

    def test_locale_resources_and_order(self):
        language = (PROJECT / 'Language.swift').read_text()
        self.assertEqual(json.loads(re.search('static let supported = (.*)',language)[1]), LANGS)
        pbx = (PROJECT / 'MiSTerSD.xcodeproj/project.pbxproj').read_text()
        for locale in ['pt-PT'] + LANGS[1:]:
            path = locale+'.lproj/InfoPlist.strings'
            self.assertIn(path,pbx)
            self.assertIn('NSRemovableVolumesUsageDescription', (PROJECT/path).read_text())
