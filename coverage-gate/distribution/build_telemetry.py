"""Reproducible build of portable Avdekk Telemetry Flow distribution."""
import argparse
import hashlib
from pathlib import Path
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
VERSION = "0.1.0"
FIXTURE = "fixtures/telemetry_undeclared_title.json"
ARCHIVE_NAME = "avdekk-telemetry.pyz"


def zip_bytes(path, contents):
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED,
                         compresslevel=9) as target:
        for name, data in sorted(contents.items()):
            info = zipfile.ZipInfo(name, date_time=(2026, 12, 31, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            target.writestr(info, data, compresslevel=9)


def build(destination):
    destination.mkdir(parents=True, exist_ok=True)
    contents = {
        name: (ROOT / name).read_bytes()
        for name in ("gate.py", "discovery.py", "telemetry_flow.py",
                     "telemetry_flow_cli.py", FIXTURE)
    }
    contents["__main__.py"] = (HERE / "telemetry_entry.py").read_bytes()
    application = destination / ARCHIVE_NAME
    zip_bytes(application, contents)
    package = {
        ARCHIVE_NAME: application.read_bytes(),
        "example.json": contents[FIXTURE],
        "START-HERE.txt": (HERE / "START-HERE.txt").read_bytes(),
    }
    package["SHA256SUMS.txt"] = "".join(
        f"{hashlib.sha256(data).hexdigest()}  {name}\n"
        for name, data in sorted(package.items())
    ).encode("ascii")
    output = destination / f"avdekk-telemetry-{VERSION}.zip"
    zip_bytes(output, package)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(build(args.out))
