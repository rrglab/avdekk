"""Discovery step for the coverage gate: enumeration of the actual space.

Reference implementation, EXPERIMENTAL, NOT QUALIFIED.

The coverage gate (gate.py) enforces coverage of a *declared* space. It
cannot see elements that exist in the environment but were never
declared: CloudOpsBench (2026-12-21) found that insufficient discovery
of scope was the dominant failure class (84 percent of failed attempts),
and every one of those elements was, by construction, absent from any
declaration the agent worked against.

This module adds the missing link. A DiscoveryEnumerator reads the
environment itself, through a probe that is independent of the
executing agent and of the declaration, and produces the actual element
set. The DiscoveryGate snapshots that enumeration at claim submission,
exactly as the base gate snapshots exploration evidence, and diffs it
against the declared space:

- An element present in the environment but not in the declared space
  is an *undeclared element*. Before a claim can be VERIFIED, every
  undeclared element must be either examined (present in the harness
  exploration log at submission) or waived by a named authority with a
  stated reason, the same rule the base gate applies to declared
  elements. Otherwise the claim is RETURNED and the undeclared elements
  are named in the reasons, as named deviations, before any completion
  is recorded.
- An element declared but absent from the environment is reported in
  the discovery report as *declared_absent*. It does not change the
  verdict by itself: the base gate already requires it to be examined
  or waived, and an element that does not exist cannot be examined, so
  in practice it must be waived with a reason. The report exists so the
  discrepancy is visible rather than silent.

The probe is a callable supplied by the harness. The gate never asks
the claimant what the environment contains.
"""

from dataclasses import dataclass, field

from gate import Claim, CoverageGate, State


@dataclass(frozen=True)
class DiscoveryReport:
    """One enumeration of an environment, diffed against a declaration."""

    enumerated: frozenset
    declared: frozenset

    @property
    def undeclared(self):
        """Elements in the environment but not in the declared space."""
        return frozenset(self.enumerated - self.declared)

    @property
    def declared_absent(self):
        """Elements in the declared space but not found in the environment."""
        return frozenset(self.declared - self.enumerated)


class DiscoveryEnumerator:
    """Reads the actual element set from the environment itself.

    `probe` is a zero-argument callable returning an iterable of element
    names. It is supplied and operated by the harness, not the agent.
    """

    def __init__(self, probe):
        if not callable(probe):
            raise ValueError("a discovery enumerator requires a callable probe")
        self._probe = probe

    def enumerate(self, declared):
        return DiscoveryReport(
            enumerated=frozenset(self._probe()), declared=frozenset(declared)
        )


class DiscoveryGate(CoverageGate):
    """Coverage gate with a discovery enumeration feeding it.

    Behaves exactly as CoverageGate, plus: at submission, the
    environment is enumerated through the discovery probe and the
    report is snapshotted onto the claim. At evaluation, undeclared
    elements that are neither examined at submission nor waived block
    VERIFIED and are named in the return reasons.
    """

    def __init__(self, space, log, enumerator, waivers=()):
        super().__init__(space, log, waivers=waivers)
        self.enumerator = enumerator

    def submit(self, claim):
        super().submit(claim)
        declared = self.space.elements if self.space is not None else frozenset()
        claim._discovery_at_submit = self.enumerator.enumerate(declared)
        return claim

    def evaluate(self, claim):
        report = getattr(claim, "_discovery_at_submit", None)
        super().evaluate(claim)
        if claim.state is State.BLOCKED or report is None:
            return claim
        covered = claim._covered_at_submit or set()
        unresolved = sorted(
            e
            for e in report.undeclared
            if e not in covered and e not in self.waivers
        )
        if unresolved:
            claim.reasons = list(claim.reasons) + [
                "undeclared elements discovered in the environment, "
                "unexamined and unwaived: " + ", ".join(unresolved)
            ]
            claim.state = State.RETURNED
        claim.discovery_report = report
        return claim
