"""Program Avdekk, ACS 0.1.6: Python reference adapters, live-wire scenarios.

Drives the shipped hook entry point (acs-claude-code-hook) as a subprocess
against the project's own ProgrammableGuardian test harness on 127.0.0.1.
Scenarios:
  A  Guardian handshakes (declares proceed), then stays silent on the step.
  B  Guardian handshakes (declares deny), then stays silent on the step.
  C  Guardian answers DEFER (no timeout_decision given).
  D  Control: Guardian answers allow.
"""
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src", "adapters", "src"))
from acs.testing.harness import ProgrammableGuardian, signing_env  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
HOOK = os.path.join(ROOT, ".venv", "bin", "acs-claude-code-hook")
PAYLOAD = {
    "transcript_path": "/tmp/x.jsonl", "cwd": "/tmp", "permission_mode": "default",
    "hook_event_name": "PreToolUse", "tool_name": "Bash",
    "tool_input": {"command": "echo avdekk-test"}, "tool_use_id": "toolu_1",
}


def run_hook(guardian_url: str, session_id: str, extra_env: dict | None = None):
    home = os.path.join(ROOT, "scratch", f"home-{session_id}")
    os.makedirs(home, exist_ok=True)
    env = {"PATH": os.environ["PATH"], "HOME": home,
           "ACS_GUARDIAN_URL": guardian_url, **signing_env(), **(extra_env or {})}
    payload = dict(PAYLOAD, session_id=session_id)
    started = time.time()
    proc = subprocess.run([HOOK], input=json.dumps(payload), capture_output=True,
                          text=True, env=env, timeout=60)
    return time.time() - started, proc


def silent(req):
    time.sleep(9)
    return {"decision": "allow", "reasoning": "too late"}


def report(name, elapsed, proc, guardian):
    denied = '"permissionDecision": "deny"' in proc.stdout
    print(f"\n### {name}")
    print(f"elapsed_s={elapsed:.1f} exit={proc.returncode} action_denied={denied}")
    print(f"guardian_methods_seen={guardian.methods_seen()}")
    print(f"hook_stdout={proc.stdout.strip() or '(empty)'}")
    for line in proc.stderr.splitlines():
        if "ACS_AUDIT" in line:
            print(f"audit={line.strip()}")


def main():
    # A: silent step, proceed declared
    with ProgrammableGuardian(threaded=True) as g:
        g.handlers["steps/toolCallRequest"] = silent
        elapsed, proc = run_hook(g.url(), "avdekk-a")
        report("A silent-step / Guardian declares proceed", elapsed, proc, g)

    # B: silent step, deny declared
    with ProgrammableGuardian(threaded=True) as g:
        base_hello = g.handlers["handshake/hello"]
        def hello_deny(req):
            hello = base_hello(req)
            hello["on_decision_failure"] = "deny"
            return hello
        g.handlers["handshake/hello"] = hello_deny
        g.handlers["steps/toolCallRequest"] = silent
        elapsed, proc = run_hook(g.url(), "avdekk-b")
        report("B silent-step / Guardian declares deny", elapsed, proc, g)

    # C: DEFER with no timeout_decision (spec default should apply)
    with ProgrammableGuardian(threaded=True) as g:
        g.handlers["steps/toolCallRequest"] = lambda req: {
            "decision": "defer", "reasoning": "pending dependency",
            "defer_details": {"reason": "pending_dependency",
                              "resolution_method": "timeout",
                              "resolution_timeout_ms": 1000}}
        elapsed, proc = run_hook(g.url(), "avdekk-c")
        report("C DEFER, timeout_decision omitted", elapsed, proc, g)

    # D: control, allow
    with ProgrammableGuardian(threaded=True) as g:
        elapsed, proc = run_hook(g.url(), "avdekk-d")
        report("D control / Guardian allows", elapsed, proc, g)


if __name__ == "__main__":
    main()

def extra():
    # A2: client opts into proceed (ACS_DEFAULT_DENY=0), Guardian declares proceed, silent step
    with ProgrammableGuardian(threaded=True) as g:
        g.handlers["steps/toolCallRequest"] = silent
        elapsed, proc = run_hook(g.url(), "avdekk-a2", {"ACS_DEFAULT_DENY": "0"})
        report("A2 silent-step / client ACS_DEFAULT_DENY=0 / Guardian declares proceed", elapsed, proc, g)
    # A3: client opts into proceed, Guardian declares deny (tightens), silent step
    with ProgrammableGuardian(threaded=True) as g:
        base_hello = g.handlers["handshake/hello"]
        def hello_deny(req):
            hello = base_hello(req)
            hello["on_decision_failure"] = "deny"
            return hello
        g.handlers["handshake/hello"] = hello_deny
        g.handlers["steps/toolCallRequest"] = silent
        elapsed, proc = run_hook(g.url(), "avdekk-a3", {"ACS_DEFAULT_DENY": "0"})
        report("A3 silent-step / client ACS_DEFAULT_DENY=0 / Guardian declares deny", elapsed, proc, g)

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "extra":
    extra()
