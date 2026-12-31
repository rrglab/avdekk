from pathlib import Path
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile

from build_telemetry import build, ARCHIVE_NAME


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.output = build(self.root / "build")
        self.extracted = self.root / "extracted"
        with zipfile.ZipFile(self.output) as archive:
            archive.extractall(self.extracted)
        self.app = self.extracted / ARCHIVE_NAME

    def invoke(self, *args, input=None):
        return subprocess.run(
            [sys.executable, "-I", str(self.app), *args], text=True,
            input=input, capture_output=True, cwd=self.root, check=False,
        )

    def test_help(self):
        result = self.invoke("--help")
        self.assertEqual(result.returncode, 0)
        self.assertIn("--demo", result.stdout)

    def test_version(self):
        self.assertEqual(self.invoke("--version").stdout.strip(), "0.1.0")

    def test_demo(self):
        result = self.invoke("--demo")
        self.assertEqual(result.returncode, 1)
        report = json.loads(result.stdout)
        self.assertEqual(report["verdict"], "deviation")
        self.assertEqual(len(report["undeclared"]), 2)
        self.assertEqual(report["incomplete"], ["idle"])
        self.assertIn("Synthetic", result.stderr)

    def test_example_and_input(self):
        example = self.invoke("--example")
        self.assertEqual(example.returncode, 0)
        self.assertEqual(json.loads(example.stdout),
                         json.loads((self.extracted / "example.json").read_text()))
        result = self.invoke("--input", str(self.extracted / "example.json"))
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout), json.loads(self.invoke("--demo").stdout))

    def test_stdin(self):
        result = self.invoke("--stdin", input=self.invoke("--example").stdout)
        self.assertEqual(result.returncode, 1)

    def test_invalid_input_does_not_echo(self):
        result = self.invoke("--stdin", input='{"unknown":"do-not-echo"}')
        self.assertEqual(result.returncode, 3)
        self.assertNotIn("do-not-echo", result.stdout + result.stderr)

    def test_input_size_limit(self):
        result = self.invoke("--stdin", input="a" * (1024 * 1024 + 1))
        self.assertEqual(result.returncode, 3)

    def test_checksums(self):
        for line in (self.extracted / "SHA256SUMS.txt").read_text().splitlines():
            digest, name = line.split("  ", 1)
            self.assertEqual(hashlib.sha256((self.extracted / name).read_bytes()).hexdigest(),
                             digest)

    def test_reproducible_build(self):
        again = build(self.root / "again")
        self.assertEqual(self.output.read_bytes(), again.read_bytes())


if __name__ == "__main__":
    unittest.main()
