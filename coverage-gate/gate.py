"""Coverage gate for the waiting room (WAITING_VERIFICATION).

Reference implementation, EXPERIMENTAL, NOT QUALIFIED.

The gate is deterministic and sits outside the executing agent. A task
carries a declared coverage space: the set of functions, variants or
aspects that must be examined before a completion claim can be verified.
The space is declared before, or independently of, the executor's own
report, and the executor cannot shrink it after declaration.

Exploration evidence is a log of observed examination actions, recorded
by the observing harness while the work runs. The executor's own claim
of being done is not exploration evidence and creates no log entries.

A claim moves EXECUTED -> WAITING_VERIFICATION on submission. It may
move to VERIFIED only if the result evidence passes the result check
and the coverage gate passes: coverage of the declared space meets the
declared threshold, and every uncovered element is explicitly waived by
a named authority with a stated reason. Otherwise the claim is RETURNED
with the reasons, including the uncovered elements by name. A claim for
a task with no declared coverage space is BLOCKED, because there is
nothing to verify coverage against.

States are kept distinct and none inherits a higher evidence status
than its own documentation supports: EXECUTED says the work ran,
WAITING_VERIFICATION says completion is claimed and unchecked,
VERIFIED says both checks passed, RETURNED says a check failed,
BLOCKED says verification cannot be performed at all.
"""

from dataclasses import dataclass, field
from enum import Enum


class State(Enum):
    EXECUTED = "EXECUTED"
    WAITING_VERIFICATION = "WAITING_VERIFICATION"
    VERIFIED = "VERIFIED"
    RETURNED = "RETURNED"
    BLOCKED = "BLOCKED"


@dataclass(frozen=True)
class Waiver:
    """An uncovered element set aside by a named authority, with a reason."""

    element: str
    authority: str
    reason: str

    def __post_init__(self):
        if not self.authority or not self.authority.strip():
            raise ValueError("a waiver requires a named authority")
        if not self.reason or not self.reason.strip():
            raise ValueError("a waiver requires a stated reason")


class CoverageSpace:
    """The declared coverage space of one task. Frozen at declaration."""

    def __init__(self, elements, threshold=1.0):
        elements = frozenset(elements)
        if not elements:
            raise ValueError("a coverage space must declare at least one element")
        if not 0.0 < threshold <= 1.0:
            raise ValueError("threshold must be in (0, 1]")
        self._elements = elements
        self.threshold = threshold

    @property
    def elements(self):
        return self._elements

    def shrink(self, elements):
        raise RuntimeError(
            "the declared coverage space cannot be shrunk after declaration"
        )


@dataclass
class ExplorationEntry:
    element: str
    actor: str
    observation: str
    seq: int


class ExplorationLog:
    """Observed examination actions, recorded by the harness, not the claim."""

    def __init__(self):
        self._entries = []

    def record(self, element, actor, observation):
        self._entries.append(
            ExplorationEntry(element, actor, observation, len(self._entries))
        )

    def covered(self, before_seq=None):
        if before_seq is None:
            return {e.element for e in self._entries}
        return {e.element for e in self._entries if e.seq < before_seq}

    def __len__(self):
        return len(self._entries)


@dataclass
class Claim:
    mission_id: str
    claimant: str
    result_passed: bool
    state: State = State.EXECUTED
    reasons: list = field(default_factory=list)
    _covered_at_submit: object = None


class CoverageGate:
    """Deterministic gate between WAITING_VERIFICATION and VERIFIED."""

    def __init__(self, space, log, waivers=()):
        self.space = space
        self.log = log
        self.waivers = {w.element: w for w in waivers}

    def submit(self, claim):
        if claim.state is not State.EXECUTED:
            raise RuntimeError("only an EXECUTED claim can be submitted")
        claim.state = State.WAITING_VERIFICATION
        # Snapshot the exploration evidence as it stood at submission.
        # Anything explored after the claim was made does not count.
        claim._covered_at_submit = self.log.covered()
        return claim

    def evaluate(self, claim):
        if claim.state is not State.WAITING_VERIFICATION:
            raise RuntimeError("only a claim in WAITING_VERIFICATION can be evaluated")
        if self.space is None:
            claim.state = State.BLOCKED
            claim.reasons = ["no declared coverage space; coverage cannot be verified"]
            return claim
        covered = claim._covered_at_submit & self.space.elements
        uncovered = sorted(self.space.elements - covered)
        unwaived = [e for e in uncovered if e not in self.waivers]
        # A waived element counts toward the threshold: a named authority
        # has explicitly taken it out of the required examination set,
        # with a reason on record. An uncovered element that is neither
        # examined nor waived always blocks, whatever the threshold.
        fraction = (len(covered) + len(uncovered) - len(unwaived)) / len(
            self.space.elements
        )
        reasons = []
        if not claim.result_passed:
            reasons.append("result evidence failed the result check")
        if fraction < self.space.threshold:
            reasons.append(
                "coverage %.2f of the declared space is below the declared "
                "threshold %.2f" % (fraction, self.space.threshold)
            )
        if unwaived:
            reasons.append(
                "uncovered and unwaived elements: " + ", ".join(unwaived)
            )
        claim.reasons = reasons
        claim.state = State.VERIFIED if not reasons else State.RETURNED
        return claim
