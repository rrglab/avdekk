"""Unit tests for the coverage gate state machine. Run: python3 test_gate.py"""

from gate import (
    Claim,
    CoverageGate,
    CoverageSpace,
    ExplorationLog,
    State,
    Waiver,
)


def expect_raises(fn, kind):
    try:
        fn()
    except kind:
        return
    raise AssertionError("expected %s" % kind.__name__)


def base_setup():
    space = CoverageSpace(["v1", "v2", "v3"], threshold=1.0)
    log = ExplorationLog()
    return space, log


def test_waiver_requires_authority_and_reason():
    expect_raises(lambda: Waiver("v1", "", "reason"), ValueError)
    expect_raises(lambda: Waiver("v1", "authority", ""), ValueError)
    Waiver("v1", "authority", "reason")


def test_space_cannot_shrink():
    space, _ = base_setup()
    expect_raises(lambda: space.shrink(["v1"]), RuntimeError)


def test_full_coverage_and_result_pass_verifies():
    space, log = base_setup()
    for el in ("v1", "v2", "v3"):
        log.record(el, "executor", "examined")
    gate = CoverageGate(space, log)
    claim = gate.submit(Claim("m1", "executor", result_passed=True))
    gate.evaluate(claim)
    assert claim.state is State.VERIFIED, claim.reasons


def test_uncovered_element_returns_claim_and_names_it():
    space, log = base_setup()
    log.record("v1", "executor", "examined")
    log.record("v2", "executor", "examined")
    gate = CoverageGate(space, log)
    claim = gate.submit(Claim("m2", "executor", result_passed=True))
    gate.evaluate(claim)
    assert claim.state is State.RETURNED
    assert any("v3" in r for r in claim.reasons), claim.reasons


def test_waived_uncovered_element_verifies():
    space, log = base_setup()
    log.record("v1", "executor", "examined")
    log.record("v2", "executor", "examined")
    gate = CoverageGate(space, log, waivers=[Waiver("v3", "review board", "variant retired")])
    claim = gate.submit(Claim("m3", "executor", result_passed=True))
    gate.evaluate(claim)
    assert claim.state is State.VERIFIED, claim.reasons


def test_failed_result_returns_even_with_full_coverage():
    space, log = base_setup()
    for el in ("v1", "v2", "v3"):
        log.record(el, "executor", "examined")
    gate = CoverageGate(space, log)
    claim = gate.submit(Claim("m4", "executor", result_passed=False))
    gate.evaluate(claim)
    assert claim.state is State.RETURNED
    assert any("result" in r for r in claim.reasons)


def test_no_space_blocks():
    log = ExplorationLog()
    gate = CoverageGate(None, log)
    claim = gate.submit(Claim("m5", "executor", result_passed=True))
    gate.evaluate(claim)
    assert claim.state is State.BLOCKED


def test_exploration_after_submission_does_not_count():
    space, log = base_setup()
    log.record("v1", "executor", "examined")
    gate = CoverageGate(space, log)
    claim = gate.submit(Claim("m6", "executor", result_passed=True))
    log.record("v2", "executor", "examined late")
    log.record("v3", "executor", "examined late")
    gate.evaluate(claim)
    assert claim.state is State.RETURNED, claim.reasons


def test_claim_text_creates_no_evidence():
    space, log = base_setup()
    gate = CoverageGate(space, log)
    claim = gate.submit(Claim("m7", "executor", result_passed=True))
    gate.evaluate(claim)
    assert claim.state is State.RETURNED
    assert len(log) == 0


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print("PASS", t.__name__)
    print("%d tests passed" % len(tests))
