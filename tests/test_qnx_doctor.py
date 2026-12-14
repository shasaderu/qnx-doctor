import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from qnx_doctor.cli import scan
from qnx_doctor.makefiles import parse_common_mk

EXAMPLES = os.path.join(os.path.dirname(__file__), "..", "examples")


def rules(findings):
    return {f.rule for f in findings}


class TestGoodProject(unittest.TestCase):
    def test_no_errors_or_warnings(self):
        findings = scan(os.path.join(EXAMPLES, "good-project"))
        bad = [f for f in findings if f.severity in ("error", "warning")]
        self.assertEqual(bad, [], msg="\n".join(f.format() for f in bad))


class TestBadProject(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.findings = scan(os.path.join(EXAMPLES, "bad-project"))
        cls.rules = rules(cls.findings)

    def test_makefile_rules(self):
        for rule in ("MK001", "MK002", "MK003", "MK004", "MK005", "MK006", "MK007", "MK009"):
            self.assertIn(rule, self.rules)

    def test_ifs_rules(self):
        for rule in ("IFS001", "IFS002", "IFS004", "IFS005", "IFS008", "IFS009"):
            self.assertIn(rule, self.rules)

    def test_capi_rules(self):
        for rule in ("C001", "C002", "C004", "C005"):
            self.assertIn(rule, self.rules)

    def test_has_errors(self):
        self.assertTrue(any(f.severity == "error" for f in self.findings))


class TestParser(unittest.TestCase):
    def test_append_and_continuation(self):
        vars_ = parse_common_mk("LIBS=m\nLIBS+=socket \\\n  ssl\nNAME=app\n")
        self.assertEqual(vars_["LIBS"][0], "m socket ssl")
        self.assertEqual(vars_["NAME"][0], "app")


if __name__ == "__main__":
    unittest.main()
