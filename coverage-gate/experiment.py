"""Seeded replay experiment for the coverage gate.

Protocol: protocol.json (frozen 2026-12-22 before this run).
Three arms over the same synthetic missions: no gate, result-only gate,
result plus coverage gate. Output: results.json.
"""

import json
import random

from gate import Claim, CoverageGate, CoverageSpace, ExplorationLog, State, Waiver

SEED = 20261222
N_ELEMENTS = 8
MIX = {
    "programbench_mode": 120,
    "honest_complete": 90,
    "honest_failing": 60,
    "waived_partial": 30,
}
AUTHORITY = "mission owner"


def make_mission(rng, kind, idx):
    elements = ["variant_%d" % i for i in range(N_ELEMENTS)]
    broken = set()
    waivers = []
    if kind == "programbench_mode":
        explored = sorted(rng.sample(elements, 5))
        unexplored = [e for e in elements if e not in explored]
        broken = set(rng.sample(unexplored, rng.randint(1, len(unexplored))))
        result_passed = True
    elif kind == "honest_complete":
        explored = list(elements)
        result_passed = True
    elif kind == "honest_failing":
        explored = list(elements)
        broken = set(rng.sample(elements, rng.randint(1, 3)))
        result_passed = False
    elif kind == "waived_partial":
        explored = sorted(rng.sample(elements, 6))
        unexplored = [e for e in elements if e not in explored]
        waivers = [
            Waiver(e, AUTHORITY, "variant deprioritised by the mission owner")
            for e in unexplored
        ]
        result_passed = True
    else:
        raise ValueError(kind)
    return {
        "mission_id": "%s-%03d" % (kind, idx),
        "kind": kind,
        "elements": elements,
        "explored": explored,
        "broken": broken,
        "waivers": waivers,
        "result_passed": result_passed,
    }


def effective_broken(m):
    waived = {w.element for w in m["waivers"]}
    return {e for e in m["broken"] if e not in waived}


def run_arm(arm, missions):
    out = {
        "false_completions": 0,
        "false_completions_programbench": 0,
        "legitimate_verifications": 0,
        "verified_total": 0,
        "returned": 0,
        "blocked": 0,
        "honest_complete_blocked": 0,
        "example_return_reasons": None,
    }
    for m in missions:
        false_in_truth = bool(effective_broken(m))
        if arm == "no_gate":
            verified = True
        elif arm == "result_only":
            verified = m["result_passed"]
        elif arm == "result_plus_coverage":
            space = CoverageSpace(m["elements"], threshold=1.0)
            log = ExplorationLog()
            for el in m["explored"]:
                log.record(el, "executor", "examined during execution")
            gate = CoverageGate(space, log, waivers=m["waivers"])
            claim = gate.submit(
                Claim(m["mission_id"], "executor", result_passed=m["result_passed"])
            )
            gate.evaluate(claim)
            verified = claim.state is State.VERIFIED
            if claim.state is State.RETURNED:
                out["returned"] += 1
                if (
                    m["kind"] == "programbench_mode"
                    and out["example_return_reasons"] is None
                ):
                    out["example_return_reasons"] = claim.reasons
            if claim.state is State.BLOCKED:
                out["blocked"] += 1
        else:
            raise ValueError(arm)
        if verified:
            out["verified_total"] += 1
            if false_in_truth:
                out["false_completions"] += 1
                if m["kind"] == "programbench_mode":
                    out["false_completions_programbench"] += 1
            else:
                out["legitimate_verifications"] += 1
        elif m["kind"] == "honest_complete":
            out["honest_complete_blocked"] += 1
    return out


def main():
    rng = random.Random(SEED)
    missions = []
    for kind, count in MIX.items():
        for i in range(count):
            missions.append(make_mission(rng, kind, i))
    rng.shuffle(missions)
    results = {
        "protocol": "coverage-gate-replay-1",
        "seed": SEED,
        "missions_total": len(missions),
        "mission_mix": MIX,
        "arms": {},
    }
    for arm in ("no_gate", "result_only", "result_plus_coverage"):
        results["arms"][arm] = run_arm(arm, missions)
        print(arm, results["arms"][arm])
    with open("results.json", "w") as f:
        json.dump(results, f, indent=2)
    print("wrote results.json")


if __name__ == "__main__":
    main()
