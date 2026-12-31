"""Run: python3 telemetry_flow_cli.py < classified_fixture.json

Read only normalized, authorized metadata. Exact input schema avoids
accidentally accepting URLs, raw titles, credential values or identifiers.
Reports are deterministic and contain no raw payload. Exit codes:
0 match within scope; 1 deviation; 2 inconclusive; 3 invalid input.
This is a comparison instrument, not an observation collector.
"""
import json
import sys

from telemetry_flow import (
    DataClass, Declaration, Flow, Observation, Purpose, Surface, Verdict, compare,
)

SCHEMA = "avdekk-telemetry-flow-v1"


def _object(value, keys):
    if not isinstance(value, dict) or value.keys() != set(keys):
        raise ValueError("unexpected or missing fields")
    return value


def _array(value):
    if not isinstance(value, list):
        raise ValueError("array required")
    return value


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON field")
        result[key] = value
    return result


def _flow(value, surface=None):
    keys = {"recipient", "data_class"} | ({"surface"} if surface is None else set())
    field = _object(value, keys)
    return Flow(
        Surface(field["surface"]) if surface is None else surface,
        field["recipient"],
        DataClass(field["data_class"]),
    )


def parse_document(document):
    _object(document, {"schema", "scope", "declarations", "observations"})
    if document["schema"] != SCHEMA:
        raise ValueError("unsupported schema")
    scope = [Surface(s) for s in _array(document["scope"])]
    if len(scope) != len(set(scope)):
        raise ValueError("duplicate scope scenario")
    declarations = []
    for entry in _array(document["declarations"]):
        _object(entry, {"flow", "purpose"})
        declarations.append(Declaration(_flow(entry["flow"]), Purpose(entry["purpose"])))
    observations = []
    for entry in _array(document["observations"]):
        _object(entry, {"surface", "complete", "flows"})
        surface = Surface(entry["surface"])
        observations.append(Observation(
            surface, frozenset(_flow(f, surface) for f in _array(entry["flows"])),
            entry["complete"],
        ))
    return compare(scope, declarations, observations)


def _flow_json(flow):
    return {"surface": flow.surface.value, "recipient": flow.recipient,
            "data_class": flow.data_class.value}


def _sorted_flows(flows):
    return [_flow_json(f) for f in sorted(
        flows, key=lambda f: (f.surface.value, f.recipient or 0, f.data_class.value)
    )]


def report_document(report):
    return {
        "schema": SCHEMA,
        "qualification": "experimental_not_qualified",
        "verdict": report.verdict.value,
        "scope": sorted(s.value for s in report.scope),
        "completed": sorted(s.value for s in report.completed),
        "incomplete": sorted(s.value for s in report.incomplete),
        "out_of_scope": sorted(s.value for s in report.out_of_scope),
        "declared": [
            {**_flow_json(d.flow), "purpose": d.purpose.value}
            for d in sorted(report.declarations, key=lambda d: (
                d.flow.surface.value, d.flow.recipient, d.flow.data_class.value,
                d.purpose.value
            ))
        ],
        "observed": _sorted_flows(report.discovery.enumerated),
        "undeclared": _sorted_flows(report.undeclared),
        "unresolved": _sorted_flows(report.unresolved),
        "declared_not_observed": _sorted_flows(report.declared_not_observed),
        "purpose_verified": report.purpose_verified,
        "observation_provenance_verified": False,
    }


def main():
    try:
        report = parse_document(json.load(sys.stdin, object_pairs_hook=_unique_object))
    except (ValueError, TypeError, KeyError):
        # Never echo malformed input or exception messages containing values.
        print(json.dumps({"schema": SCHEMA, "verdict": "invalid_input"}))
        return 3
    print(json.dumps(report_document(report), indent=2, sort_keys=True))
    return {Verdict.MATCH_WITHIN_SCOPE: 0, Verdict.DEVIATION: 1,
            Verdict.INCONCLUSIVE: 2}[report.verdict]


if __name__ == "__main__":
    sys.exit(main())
