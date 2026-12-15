import importlib.util
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from lt_asmens_validation_claim_audit.audit import audit, claims, evidence, prose
from lt_asmens_validation_claim_audit.phrases import ASMENSVALIDATION, NOASMENSVALIDATION, GENERIC_NAMES


class AuditTests(unittest.TestCase):
    def test_phrases(self):
        for items, count in ((ASMENSVALIDATION, 50), (NOASMENSVALIDATION, 24), (GENERIC_NAMES, 24)):
            self.assertEqual(len(items), count)
            self.assertEqual(len(set(items)), count)
        for phrase in NOASMENSVALIDATION:
            self.assertTrue(any(p in phrase for p in ASMENSVALIDATION), phrase)
            self.assertEqual(claims(phrase), (False, True))
        for phrase in ASMENSVALIDATION:
            self.assertEqual(claims(phrase), (True, False), phrase)
        self.assertEqual(claims('Does not validate asmens; verify asmens number.'), (True, True))
        self.assertEqual(claims(prose('```\nvalidate asmens\n```')), (False, False))

    def test_evidence(self):
        for source in ('import stdnum.lt.asmens\nstdnum.lt.asmens.validate(x)', 'from stdnum.lt import asmens as card\ncard.is_valid(x)', 'from stdnum.lt.asmens import validate as check\ncheck(x)', 'from custom import is_valid_asmens\nis_valid_asmens(x)', 'obj.check_lithuanian_personal_code(x)'):
            self.assertTrue(evidence(source), source)
        for source in ('from stdnum.lt.asmens import validate\nvalidate = other\nvalidate(x)', 'from stdnum.lt import asmens\ncard = other\ncard.validate(x)', 'def validate(x): pass\nvalidate(x)', 'broken !'):
            self.assertFalse(evidence(source), source)

    def test_findings_and_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / 'README.md').write_text('We validate asmens.\n')
            (root / 'tests').mkdir()
            (root / 'tests/test_sample.py').write_text('from stdnum.lt.asmens import validate\nvalidate(x)\n')
            self.assertEqual(audit(root)['findings'][0]['severity'], 'MEDIUM')
            cmd = [sys.executable, '-m', 'lt_asmens_validation_claim_audit', 'audit', temp]
            env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
            def run(*args):
                return subprocess.run(cmd + list(args), env=env, text=True, capture_output=True)
            finding = 'documented-lt-asmens-validation-claim-false'
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--fail-on', finding).returncode, 1)
            self.assertEqual(run('--ignore', finding).returncode, 0)
            self.assertEqual(json.loads(run('--json', '--verbose').stdout)['findings'][0]['id'], finding)
            (root / 'app.py').write_text('from stdnum.lt.asmens import is_valid\nis_valid(x)\n')
            (root / 'README.md').write_text('It does not validate asmens.\n')
            self.assertEqual(audit(root)['findings'][0]['id'], 'documented-no-lt-asmens-validation-claim-false')
            self.assertEqual(run().returncode, 2)
            self.assertEqual(run('--bad').returncode, 1)
            self.assertEqual(run(str(root / 'missing')).returncode, 1)

    def test_self_audit_and_text(self):
        self.assertFalse(audit(ROOT)['findings'])
        self.assertEqual(claims(prose((ROOT / 'README.md').read_text())), (False, False))

    def test_version(self):
        env = dict(os.environ, PYTHONPATH=str(ROOT / 'src'))
        result = subprocess.run([sys.executable, '-m', 'lt_asmens_validation_claim_audit', '--version'], env=env, text=True, capture_output=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, '0.1.0'))


@unittest.skipUnless(importlib.util.find_spec('stdnum'), 'python-stdnum not installed')
class LiveFacts(unittest.TestCase):
    def test_asmens(self):
        from datetime import date
        from stdnum.lt import asmens
        from stdnum.exceptions import InvalidFormat, InvalidLength, InvalidComponent, InvalidChecksum
        for name in ('validate', 'is_valid', 'compact', 'clean', 'calc_check_digit', 'get_birth_date'):
            self.assertTrue(callable(getattr(asmens, name)), name)
        for name in ('format', 'split', 'mask', 'info', 'checksum', 'calc_check_digits', 'get_type'):
            self.assertFalse(hasattr(asmens, name), name)
        for value in ('33309240064', '39001010011', '99001010017'):
            self.assertEqual(asmens.validate(value), value)
            self.assertTrue(asmens.is_valid(value))
        cases = ((InvalidFormat, ('', '333-09240064')), (InvalidLength, ('3330924006',)),
                 (InvalidComponent, ('33302300068', '00001010012')), (InvalidChecksum, ('33309240164',)))
        for exception, values in cases:
            for value in values:
                with self.subTest(value=value), self.assertRaises(exception):
                    asmens.validate(value)
        self.assertEqual(asmens.calc_check_digit('33309240064'), '4')
        self.assertEqual(asmens.get_birth_date('33309240064'), date(1933, 9, 24))
        with self.assertRaises(InvalidComponent):
            asmens.get_birth_date('99001010017')
        self.assertEqual(asmens.validate('33302300068', validate_birth_date=False), '33302300068')
        self.assertEqual(asmens.validate('333 09240064'), '33309240064')
        self.assertEqual(asmens.validate('３３３０９２４００６４'), '33309240064')

if __name__ == '__main__':
    unittest.main()
