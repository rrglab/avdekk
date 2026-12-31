import copy
import json
from pathlib import Path
import subprocess
import sys
import unittest

from telemetry_flow_cli import SCHEMA

CLI = Path(__file__).with_name("telemetry_flow_cli.py")
BASE = {
    "schema": SCHEMA,
    "scope": ["open_chat"],
    "declarations": [{
        "flow": {"surface": "open_chat", "recipient": 1,
                 "data_class": "device_signal"},
        "purpose": "fraud_prevention",
    }],
    "observations": [{
        "surface": "open_chat", "complete": True,
        "flows": [{"recipient": 1, "data_class": "device_signal"}],
    }],
}


def run(document):
    result = subprocess.run([sys.executable, str(CLI)],
                            input=json.dumps(document), text=True,
                            capture_output=True, check=False)
    return result.returncode, json.loads(result.stdout), result.stderr


class CliTests(unittest.TestCase):
    def test_scoped_match(self):
        code, report, error = run(BASE)
        self.assertEqual((code, error), (0, ""))
        self.assertEqual(report["verdict"], "match_within_scope")
        self.assertFalse(report["purpose_verified"])
        self.assertFalse(report["observation_provenance_verified"])

    def test_synthetic_undeclared_title(self):
        case = copy.deepcopy(BASE)
        case["observations"][0]["flows"].append(
            {"recipient": 1, "data_class": "conversation_title"})
        code, report, _ = run(case)
        self.assertEqual(code, 1)
        self.assertEqual(report["undeclared"], [
            {"surface": "open_chat", "recipient": 1,
             "data_class": "conversation_title"}
        ])

    def test_missing_observation(self):
        case = copy.deepcopy(BASE)
        case["observations"] = []
        code, report, _ = run(case)
        self.assertEqual((code, report["verdict"]), (2, "inconclusive"))

    def test_reject_unknown_raw_field_without_echo(self):
        case = copy.deepcopy(BASE)
        case["observations"][0]["flows"][0]["raw"] = "do-not-echo"
        code, report, error = run(case)
        self.assertEqual((code, report["verdict"], error), (3, "invalid_input", ""))
        self.assertNotIn("do-not-echo", json.dumps(report))

    def test_reject_raw_recipient_without_echo(self):
        case = copy.deepcopy(BASE)
        case["observations"][0]["flows"][0]["recipient"] = "do-not-echo"
        code, report, error = run(case)
        self.assertEqual((code, report["verdict"], error), (3, "invalid_input", ""))

    def test_duplicate_json_keys_rejected(self):
        result = subprocess.run([sys.executable, str(CLI)], text=True,
                                input='{"schema":"x","schema":"y"}',
                                capture_output=True, check=False)
        self.assertEqual(result.returncode, 3)
        self.assertEqual(json.loads(result.stdout)["verdict"], "invalid_input")

    def test_deterministic_report(self):
        self.assertEqual(run(BASE), run(BASE))


if __name__ == "__main__":
    unittest.main()
