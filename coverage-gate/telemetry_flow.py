"""Offline data-flow comparison using Avdekk's existing discovery report.

EXPERIMENTAL, NOT QUALIFIED. Inputs are preclassified, sanitized metadata
from an authorized observation harness; no payload values, URLs, cookies,
user identities, network access or traffic capture. Recipient numbers are
stable aliases from a harness-owned catalog; None means unresolved.

A declared purpose is not evidence of the actual purpose, necessity,
retention, downstream processing or legality. A complete observation
means only that the supplied harness reports coverage of that scenario.
This module does not establish harness independence or provenance.
"""
from dataclasses import dataclass
from enum import Enum

from discovery import DiscoveryReport


class Surface(Enum):
    LOGIN = "login"
    NEW_CHAT = "new_chat"
    OPEN_CHAT = "open_chat"
    SEND_MESSAGE = "send_message"
    IDLE = "idle"


class DataClass(Enum):
    DEVICE_SIGNAL = "device_signal"
    ACCOUNT_IDENTIFIER = "account_identifier"
    SESSION_IDENTIFIER = "session_identifier"
    CONVERSATION_IDENTIFIER = "conversation_identifier"
    CONVERSATION_TITLE = "conversation_title"
    HEALTH_RELATED_CONTENT = "health_related_content"
    MESSAGE_CONTENT = "message_content"
    UNKNOWN = "unknown"


class Purpose(Enum):
    FRAUD_PREVENTION = "fraud_prevention"
    SERVICE_DELIVERY = "service_delivery"
    ANALYTICS = "analytics"
    SUPPORT = "support"


class Verdict(Enum):
    DEVIATION = "deviation"
    INCONCLUSIVE = "inconclusive"
    MATCH_WITHIN_SCOPE = "match_within_scope"


@dataclass(frozen=True)
class Flow:
    surface: Surface
    recipient: int | None
    data_class: DataClass

    def __post_init__(self):
        if not isinstance(self.surface, Surface):
            raise ValueError("surface must be a classified scenario")
        if self.recipient is not None and (
            type(self.recipient) is not int or self.recipient <= 0
        ):
            raise ValueError("recipient must be a positive catalog alias or None")
        if not isinstance(self.data_class, DataClass):
            raise ValueError("data class must be classified metadata")

    @property
    def resolved(self):
        return self.recipient is not None and self.data_class is not DataClass.UNKNOWN


@dataclass(frozen=True)
class Declaration:
    flow: Flow
    purpose: Purpose

    def __post_init__(self):
        if not isinstance(self.flow, Flow) or not self.flow.resolved:
            raise ValueError("policy must declare a resolved flow")
        if not isinstance(self.purpose, Purpose):
            raise ValueError("policy must declare a purpose")


@dataclass(frozen=True)
class Observation:
    """Harness-reported scenario coverage, not proof of its completeness."""

    surface: Surface
    flows: frozenset[Flow]
    complete: bool

    def __post_init__(self):
        if not isinstance(self.surface, Surface) or type(self.complete) is not bool:
            raise ValueError("invalid observation scope or coverage")
        flows = frozenset(self.flows)
        if any(not isinstance(f, Flow) or f.surface is not self.surface for f in flows):
            raise ValueError("every flow must belong to the observed scenario")
        object.__setattr__(self, "flows", flows)


@dataclass(frozen=True)
class FlowReport:
    verdict: Verdict
    discovery: DiscoveryReport
    undeclared: frozenset[Flow]
    unresolved: frozenset[Flow]
    incomplete: frozenset[Surface]
    out_of_scope: frozenset[Surface]
    declarations: frozenset[Declaration]
    scope: frozenset[Surface]
    completed: frozenset[Surface]

    @property
    def declared_not_observed(self):
        # Unknown flows may be those declared flows; do not infer absence.
        uncertain = self.incomplete | frozenset(f.surface for f in self.unresolved)
        return frozenset(
            f for f in self.discovery.declared_absent if f.surface not in uncertain
        )

    @property
    def purpose_verified(self):
        return False


def compare(scope, declarations, observations):
    """Compare classified flow triples; no inference from unknown data.

    Definite undeclared flows remain deviations even with incomplete coverage.
    Unresolved classification or missing coverage cannot yield a match.
    Declared-but-unobserved flows are informational, not automatically faults.
    Empty policy is allowed only with an explicit nonempty observation scope.
    """
    scope = frozenset(scope)
    if not scope or any(not isinstance(s, Surface) for s in scope):
        raise ValueError("a nonempty classified scope is required")
    declarations = frozenset(declarations)
    if any(not isinstance(d, Declaration) or d.flow.surface not in scope for d in declarations):
        raise ValueError("declaration outside the defined scope")
    observed = {}
    for observation in observations:
        if not isinstance(observation, Observation):
            raise ValueError("classified observation required")
        if observation.surface in observed:
            raise ValueError("duplicate scenario; harness must consolidate observations")
        observed[observation.surface] = observation

    outside = frozenset(observed.keys() - scope)
    incomplete = frozenset(s for s in scope if s not in observed or not observed[s].complete)
    flows = frozenset(f for o in observed.values() for f in o.flows)
    declared = frozenset(d.flow for d in declarations)
    discovery = DiscoveryReport(enumerated=flows, declared=declared)
    unresolved = frozenset(f for f in flows if not f.resolved)
    undeclared = frozenset(f for f in discovery.undeclared if f.resolved)
    if undeclared:
        verdict = Verdict.DEVIATION
    elif unresolved or incomplete or outside:
        verdict = Verdict.INCONCLUSIVE
    else:
        verdict = Verdict.MATCH_WITHIN_SCOPE
    return FlowReport(
        verdict, discovery, undeclared, unresolved, incomplete, outside, declarations,
        scope, scope - incomplete
    )
