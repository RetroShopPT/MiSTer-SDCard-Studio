"""Private build preparation must preserve volume exclusions and protect the original."""
import ast
import hashlib
from pathlib import Path
import plistlib
import re
import shutil
import tempfile
import unittest
import xml.etree.ElementTree as ET
from prepare_rc import prepare


class PrivateBuild(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.prod = self.home/'Developer'/'MiSTerSD-Production'/'tools.py'
        self.installed = self.home/'Applications'/'MiSTer SDCard Studio.app'/'Contents'/'Resources'/'tools.py'
        self.project = self.home/'test'
        self.project.mkdir()
        for f in ('tools.py','Seal.swift'):
            shutil.copyfile(f,self.project/f)
        self.engine = self.project/'tools.py'
        self.before = self.engine.read_bytes()

    def exclusions(self,path,items):
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text('raise Exception("do not execute installed code")\nDENIED_HASHES = '+repr(items)+'\n')
        return path.read_bytes()

    def test_build_preserves_guards_without_changing_sources(self):
        a,b='a'*64,'b'*64
        left=self.exclusions(self.prod,[b,a])
        right=self.exclusions(self.installed,['c'*64,b])
        prepare(self.project,self.home)
        self.assertEqual(self.prod.read_bytes(),left)
        self.assertEqual(self.installed.read_bytes(),right)
        self.assertEqual(Path('tools.py').read_bytes(),self.before)
        data=self.engine.read_bytes()
        self.assertIn(hashlib.sha256(data).hexdigest(), (self.project/'Seal.swift').read_text())
        assignment=next(n for n in ast.parse(data).body if isinstance(n,ast.Assign) and
                        isinstance(n.targets[0],ast.Name) and n.targets[0].id=='DENIED_HASHES')
        self.assertTrue({a,b,'c'*64}.issubset(ast.literal_eval(assignment.value)))

    def test_renamed_v2_retains_local_exclusions(self):
        v2 = self.home/'Applications'/'MiSTer SDCard Studio V2.app'/'Contents'/'Resources'/'tools.py'
        original = self.exclusions(v2,['e'*64])
        prepare(self.project,self.home)
        assignment=next(n for n in ast.parse(self.engine.read_bytes()).body if isinstance(n,ast.Assign) and
                        isinstance(n.targets[0],ast.Name) and n.targets[0].id=='DENIED_HASHES')
        self.assertIn('e'*64,ast.literal_eval(assignment.value))
        self.assertEqual(v2.read_bytes(),original)

    def test_clean_mac_keeps_original_seal(self):
        prepare(self.project,self.home)
        self.assertEqual(self.engine.read_bytes(),self.before)
        self.assertEqual(Path('Seal.swift').read_bytes(),(self.project/'Seal.swift').read_bytes())

    def test_malformed_local_exclusions_stop_build(self):
        self.exclusions(self.prod,['invalid'])
        with self.assertRaises(ValueError):
            prepare(self.project,self.home)
        self.assertEqual(self.engine.read_bytes(),self.before)

    def test_tampered_engine_is_not_resealed(self):
        self.engine.write_bytes(self.before+b'\n')
        with self.assertRaises(ValueError):
            prepare(self.project,self.home)

    def test_separate_product_but_same_reader_locks(self):
        app='MiSTer SDCard Studio V3'
        project=Path('MiSTerSD.xcodeproj')
        pbx=(project/'project.pbxproj').read_text()
        for key,value in [('PRODUCT_NAME',app),('MARKETING_VERSION','3.2.1'),
                          ('CURRENT_PROJECT_VERSION','25'),('PRODUCT_BUNDLE_IDENTIFIER','pt.ultimatemister.MiSTerSDStudio.V3IntegrationPreview')]:
            self.assertEqual(re.findall(r'\b'+key+r' = "([^"]+)";',pbx),[value,value])
        self.assertEqual(plistlib.loads(Path('Info.plist').read_bytes())['CFBundleDisplayName'],app)
        scheme=ET.parse(project/'xcshareddata/xcschemes/MiSTerSD.xcscheme')
        self.assertEqual({n.get('BuildableName') for n in scheme.iter('BuildableReference')},{app+'.app'})
        for source in ('History.swift','Model.swift','Fusion.swift'):
            self.assertIn(app,Path(source).read_text())
        self.assertIn(b"'MiSTer SDCard Studio Production'/'Locks'", self.before)
