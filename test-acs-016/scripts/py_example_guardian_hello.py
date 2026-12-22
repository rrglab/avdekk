"""Program Avdekk: capture the example Guardian's ServerHello on the wire."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "adapters", "src"))
from acs.testing import harness  # noqa: E402

env = dict(os.environ)
env.update(harness.signing_env())
proc, port = harness.launch_guardian(env=env)
try:
    url = f"http://127.0.0.1:{port}/acs"
    hello = harness.make_envelope(
        "handshake/hello",
        {"acs_versions_supported": ["0.1.0"],
         "methods_implemented": ["steps/toolCallRequest"],
         "transports_supported": ["http"],
         "provenance_producer": "none"},
        session_id="avdekk-hello",
        sign_with_secret=harness.ProgrammableGuardian.DEFAULT_TEST_HMAC_SECRET)
    resp = harness.post_envelope(url, hello)
    result = resp.get("result", {})
    print("ServerHello.on_decision_failure =", result.get("on_decision_failure"))
    print("ServerHello.timeout_config =", result.get("timeout_config"))
    print("full_result =", json.dumps(result, indent=1)[:1200])
finally:
    proc.terminate()
    proc.wait(timeout=5)
