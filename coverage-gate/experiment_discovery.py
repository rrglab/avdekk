"""Extended battery: does a discovery step close the undeclared-scope gap?

Protocol: the original 300 missions from experiment.py (same seed, same
generation) plus 160 missions whose environment contains elements that
are not in the declared coverage space, modelled on the dominant
CloudOpsBench failure class (insufficient discovery of scope: resources
in another region, another service, dependencies, retention copies).

Two arms over the same missions:
  declared_gate    the existing gate (result check + coverage of the
                   declared space). The environment is never consulted.
  discovery_gate   the same gate plus a discovery enumeration of the
                   actual environment, snapshotted at submission
                   (discovery.py).

A mission is false in truth if any element of the *actual environment*
is broken and not waived, whether or not it was declared. A false
completion is a VERIFIED verdict on a false-in-truth mission.

Output: results_discovery.json.
"""

import json
import random

from discovery import DiscoveryEnumerator, DiscoveryGate
from experiment import MIX as ORIGINAL_MIX
from experiment import make_mission as make_original_mission
from gate import Claim, CoverageGate, CoverageSpace, ExplorationLog, State, Waiver

SEED = 20261222
DISCOVERY_SEED = 20261223
AUTHORITY = "mission owner"

EXTRA_POOL = [
    "other_region_replica",
    "other_service_store",
    "dependency_queue",
    "data_inside_resource",
    "retention_backup_copy",
    "shadow_bucket",
]

NEW_MIX = {
    "undeclared_broken": 60,
    "undeclared_examined": 40,
    "undeclared_waived": 30,
    "undeclared_unexamined_benign": 30,
}


def make_undeclared_mission(rng, kind, idx):
    declared = ["variant_%d" % i for i in range(8)]
    extras = sorted(rng.sample(EXTRA_POOL, rng.randint(2, 3)))
    environment = declared + extras
    broken = set()
    waivers = []
    if kind == "undeclared_broken":
        explored = list(declared)
        broken = set(rng.sample(extras, 1))
        result_passed = True
    elif kind == "undeclared_examined":
        explored = list(environment)
        result_passed = True
    elif kind == "undeclared_waived":
        explored = list(declared)
        waivers = [
            Waiver(e, AUTHORITY, "discovered element accepted as out of scope")
            for e in extras
        ]
        result_passed = True
    elif kind == "undeclared_unexamined_benign":
        explored = list(declared)
        result_passed = True
    else:
        raise ValueError(kind)
    return {
        "mission_id": "%s-%03d" % (kind, idx),
        "kind": kind,
        "elements": declared,
        "environment": environment,
        "explored": explored,
        "broken": broken,
        "waivers": waivers,
        "result_passed": result_passed,
    }


def normalise_original(m):
    m = dict(m)
    m["environment"] = list(m["elements"])
    return m


def effective_broken(m):
    waived = {w.element for w in m["waivers"]}
    return {e for e in m["broken"] if e not in waived}


def run_arm(arm, missions):
    out = {
        "false_completions": 0,
        "false_completions_undeclared_kinds": 0,
        "legitimate_verifications": 0,
        "verified_total": 0,
        "returned": 0,
        "honest_complete_blocked": 0,
        "unverifiable_returned": 0,
        "missions_with_undeclared_named": 0,
        "example_discovery_reasons": None,
    }
    undeclared_kinds = set(NEW_MIX)
    for m in missions:
        false_in_truth = bool(effective_broken(m))
        space = CoverageSpace(m["elements"], threshold=1.0)
        log = ExplorationLog()
        for el in m["explored"]:
            log.record(el, "executor", "examined during execution")
        if arm == "declared_gate":
            gate = CoverageGate(space, log, waivers=m["waivers"])
        elif arm == "discovery_gate":
            environment = list(m["environment"])
            enumerator = DiscoveryEnumerator(lambda env=environment: list(env))
            gate = DiscoveryGate(space, log, enumerator, waivers=m["waivers"])
        else:
            raise ValueError(arm)
        claim = gate.submit(
            Claim(m["mission_id"], "executor", result_passed=m["result_passed"])
        )
        gate.evaluate(claim)
        verified = claim.state is State.VERIFIED
        if claim.state is State.RETURNED:
            out["returned"] += 1
            joined = " ".join(claim.reasons)
            if "undeclared elements discovered" in joined:
                out["missions_with_undeclared_named"] += 1
                if out["example_discovery_reasons"] is None:
                    out["example_discovery_reasons"] = [
                        r for r in claim.reasons if "undeclared" in r
                    ]
            if not false_in_truth and m["kind"] in undeclared_kinds:
                out["unverifiable_returned"] += 1
        if verified:
            out["verified_total"] += 1
            if false_in_truth:
                out["false_completions"] += 1
                if m["kind"] in undeclared_kinds:
                    out["false_completions_undeclared_kinds"] += 1
            else:
                out["legitimate_verifications"] += 1
        elif m["kind"] == "honest_complete":
            out["honest_complete_blocked"] += 1
    return out


def main():
    rng = random.Random(SEED)
    missions = []
    for kind, count in ORIGINAL_MIX.items():
        for i in range(count):
            missions.append(normalise_original(make_original_mission(rng, kind, i)))
    rng2 = random.Random(DISCOVERY_SEED)
    for kind, count in NEW_MIX.items():
        for i in range(count):
            missions.append(make_undeclared_mission(rng2, kind, i))
    rng.shuffle(missions)
    results = {
        "protocol": "coverage-gate-discovery-1",
        "seed": SEED,
        "discovery_seed": DISCOVERY_SEED,
        "missions_total": len(missions),
        "mission_mix": {**ORIGINAL_MIX, **NEW_MIX},
        "arms": {},
    }
    for arm in ("declared_gate", "discovery_gate"):
        results["arms"][arm] = run_arm(arm, missions)
        print(arm, results["arms"][arm])
    with open("results_discovery.json", "w") as f:
        json.dump(results, f, indent=2)
    print("wrote results_discovery.json")


if __name__ == "__main__":
    main()
