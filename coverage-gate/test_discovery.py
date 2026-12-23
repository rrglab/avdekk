"""Unit tests for the discovery step. Run: python3 test_discovery.py"""

from discovery import DiscoveryEnumerator, DiscoveryGate, DiscoveryReport
from gate import Claim, CoverageSpace, ExplorationLog, State, Waiver

DECLARED = ["v1", "v2", "v3"]
AUTHORITY = "mission owner"


def make_gate(environment, explored=(), waivers=()):
    space = CoverageSpace(DECLARED, threshold=1.0)
    log = ExplorationLog()
    for el in explored:
        log.record(el, "executor", "examined during execution")
    env = {"elements": set(environment)}
    enumerator = DiscoveryEnumerator(lambda: set(env["elements"]))
    gate = DiscoveryGate(space, log, enumerator, waivers=waivers)
    return gate, env


def test_no_undeclared_behaves_like_base_gate():
    gate, _ = make_gate(DECLARED, explored=DECLARED)
    claim = gate.submit(Claim("d1", "executor", result_passed=True))
    gate.evaluate(claim)
    assert claim.state is State.VERIFIED, claim.reasons
    assert claim.discovery_report.undeclared == frozenset()


def test_undeclared_unexamined_blocks_and_is_named():
    gate, _ = make_gate(DECLARED + ["shadow_copy"], explored=DECLARED)
    claim = gate.submit(Claim("d2", "executor", result_passed=True))
    gate.evaluate(claim)
    assert claim.state is State.RETURNED, claim.state
    joined = " ".join(claim.reasons)
    assert "shadow_copy" in joined, claim.reasons
    assert "undeclared" in joined, claim.reasons


def test_undeclared_examined_verifies():
    gate, _ = make_gate(
        DECLARED + ["shadow_copy"], explored=DECLARED + ["shadow_copy"]
    )
    claim = gate.submit(Claim("d3", "executor", result_passed=True))
    gate.evaluate(claim)
    assert claim.state is State.VERIFIED, claim.reasons


def test_undeclared_waived_verifies():
    waivers = [Waiver("shadow_copy", AUTHORITY, "retention copy, out of scope")]
    gate, _ = make_gate(DECLARED + ["shadow_copy"], explored=DECLARED, waivers=waivers)
    claim = gate.submit(Claim("d4", "executor", result_passed=True))
    gate.evaluate(claim)
    assert claim.state is State.VERIFIED, claim.reasons


def test_enumeration_is_snapshotted_at_submission():
    gate, env = make_gate(DECLARED, explored=DECLARED)
    claim = gate.submit(Claim("d5", "executor", result_passed=True))
    env["elements"].add("late_arrival")
    gate.evaluate(claim)
    # The environment changed after the claim; the snapshot governs.
    assert claim.state is State.VERIFIED, claim.reasons
    assert claim.discovery_report.undeclared == frozenset()


def test_undeclared_element_cannot_be_covered_by_claim_text():
    gate, _ = make_gate(DECLARED + ["shadow_copy"], explored=DECLARED)
    claim = gate.submit(Claim("d6", "executor", result_passed=True))
    gate.evaluate(claim)
    assert claim.state is State.RETURNED
    assert claim.discovery_report.undeclared == frozenset({"shadow_copy"})


def test_declared_absent_is_reported_not_silent():
    report = DiscoveryReport(
        enumerated=frozenset({"v1", "v2"}), declared=frozenset(DECLARED)
    )
    assert report.declared_absent == frozenset({"v3"})
    assert report.undeclared == frozenset()


def test_discovery_does_not_rescue_a_failed_result():
    gate, _ = make_gate(DECLARED, explored=DECLARED)
    claim = gate.submit(Claim("d8", "executor", result_passed=False))
    gate.evaluate(claim)
    assert claim.state is State.RETURNED, claim.state


def test_enumerator_requires_callable_probe():
    try:
        DiscoveryEnumerator("not a probe")
    except ValueError:
        return
    raise AssertionError("expected ValueError for a non-callable probe")


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("PASS", t.__name__)
    print("%d tests passed" % len(tests))
