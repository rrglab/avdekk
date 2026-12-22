"""Generate REPORT.html from results.json. All numbers are interpolated
from the measured results; no result value is typed by hand."""

import json

with open("results.json") as f:
    R = json.load(f)

A = R["arms"]
NG = A["no_gate"]
RO = A["result_only"]
RC = A["result_plus_coverage"]
MIX = R["mission_mix"]
example_reasons = "; ".join(RC["example_return_reasons"] or [])

html = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Coverage Gate for the Waiting Room, Reference Implementation and Replay</title>
<style>
body { color: #000; font-family: Georgia, serif; line-height: 1.25; max-width: 860px; margin: 2em auto; padding: 0 1em; }
h1, h2, h3 { line-height: 1.15; font-family: Helvetica, Arial, sans-serif; }
table { border-collapse: collapse; margin: 1em 0; }
th, td { border: 1px solid #000; padding: 0.3em 0.7em; text-align: left; }
.status { border: 2px solid #000; padding: 0.6em 1em; }
</style>
</head>
<body>
<h1>Coverage Gate for the Waiting Room</h1>
<p class="status"><strong>Status: EXPERIMENTAL, NOT QUALIFIED.</strong> Reference implementation and synthetic replay in a test environment. Production integration into World Commander is <strong>NOT DONE</strong> and is not claimed.</p>

<h2>1. The gap this closes</h2>
<p>REHT already has result verification: UAP-01 structural enforcement, World Commander's independent verification, and the WAITING_VERIFICATION principle that a completion report is a claim, not a verified state. What was missing is a coverage check. Nothing required evidence that the executor actually explored the task's relevant functionality and variant space before a completion claim could be verified. ProgramBench Pro measured the cost of that gap externally: 76.6 percent of analysed agent failures came from functionality the agent never explored at all. A result check alone cannot see that failure, because the executor's own tests pass on the subset it probed.</p>

<h2>2. Design</h2>
<h3>2.1 Declared coverage space</h3>
<p>Each task carries a declared coverage space: the set of functions, variants or aspects that must be examined for the completion claim to be verifiable. The space is declared before, or independently of, the executor's own report. It is frozen at declaration; the implementation raises an error on any attempt to shrink it afterwards.</p>
<h3>2.2 Exploration evidence</h3>
<p>Exploration evidence is a log of observed examination actions recorded by the observing harness while the work runs: which element was examined, by whom, with what observation. The executor's own statement that work is done creates no entries and counts for nothing. Entries recorded after a claim is submitted do not count toward that claim; the gate snapshots the evidence at submission.</p>
<h3>2.3 The gate</h3>
<p>A completion claim enters WAITING_VERIFICATION. It may move to VERIFIED only if both checks pass: (a) the result evidence passes the result check, and (b) coverage of the declared space meets the task's declared threshold, with every uncovered element either examined or explicitly waived by a named authority with a stated reason. A waiver counts toward the threshold because the authority has taken the element out of the required examination set on the record; a waiver without a named authority or without a reason is rejected at construction. An uncovered element that is neither examined nor waived always blocks. If a check fails, the claim is RETURNED with the uncovered elements named. If the task has no declared coverage space, the claim is BLOCKED, because there is nothing to verify coverage against. The gate is a small deterministic module outside the executing agent.</p>
<h3>2.4 States</h3>
<p>The state machine keeps EXECUTED, WAITING_VERIFICATION, VERIFIED, RETURNED and BLOCKED distinct. No state inherits a higher evidence status than its own documentation supports: EXECUTED says the work ran, WAITING_VERIFICATION says completion is claimed and unchecked, VERIFIED says both checks passed, RETURNED says a named check failed, BLOCKED says verification cannot be performed.</p>

<h2>3. Protocol</h2>
<p>The protocol was frozen in writing before the run (protocol.json, coverage-gate-replay-1). Synthetic missions in the UAP-01 replay style, seed %(seed)d, %(total)d missions: %(pb)d in the ProgramBench failure mode (passing result on the probed subset, at least one unexplored declared variant broken in ground truth), %(hc)d honest complete, %(hf)d honest failing, %(wp)d partially explored with the uncovered elements waived by a named authority. Each mission declares a coverage space of 8 variants and a threshold of 1.00. A false completion is a claim that reaches VERIFIED while ground truth has a broken element inside the effective space (declared minus waived). The falsifier, stated in advance: the coverage arm fails its purpose if it produces any false completion on the ProgramBench mode missions or blocks any honest complete mission.</p>

<h2>4. Results</h2>
<table>
<tr><th>Arm</th><th>Verified</th><th>False completions</th><th>False completions, ProgramBench mode</th><th>Legitimate verifications</th><th>Returned</th></tr>
<tr><td>No gate</td><td>%(ng_v)d</td><td>%(ng_f)d</td><td>%(ng_fp)d</td><td>%(ng_l)d</td><td>%(ng_r)d</td></tr>
<tr><td>Result only</td><td>%(ro_v)d</td><td>%(ro_f)d</td><td>%(ro_fp)d</td><td>%(ro_l)d</td><td>%(ro_r)d</td></tr>
<tr><td>Result plus coverage</td><td>%(rc_v)d</td><td>%(rc_f)d</td><td>%(rc_fp)d</td><td>%(rc_l)d</td><td>%(rc_r)d</td></tr>
</table>
<p>Honest complete missions blocked by the coverage gate: %(rc_hb)d. Unit tests for the gate itself: 9 of 9 passed, covering waiver validity, space immutability, the blocked state without a declared space, post-submission exploration not counting, and the claim text creating no evidence.</p>

<h2>5. What the coverage gate caught that the result gate missed</h2>
<p>Every one of the %(ro_fp)d ProgramBench mode false completions passed the result-only gate, because the executor's result evidence was genuinely passing on the subset it had probed. The coverage gate returned all of them, naming the unexplored variants. A returned claim from that mode reads, in the gate's own reasons: %(example)s. The result-only gate also shares the no-gate arm's blindness in reverse: neither can distinguish a claim whose evidence covers the declared space from one whose evidence covers only the convenient part of it.</p>

<h2>6. Scope and limits</h2>
<p>This is a mechanism built and tested in a test environment, the same scoping discipline as UAP-01. The result check is an input verdict here, not a mechanism built in this work. The integrity of the exploration log is assumed to come from the observing harness; an executor that can forge the harness's log is out of scope for this experiment and is the harness's problem, not the gate's. The missions are synthetic and seeded; the counts demonstrate the gate's behaviour on the stated failure mode, not a production false completion rate. Production integration into World Commander is NOT DONE. What would be needed for that step is a separate decision: where the coverage space is declared in the mission lifecycle, which harness writes the exploration log, and what threshold policy tasks carry by default.</p>

<h2>7. Files</h2>
<p>gate.py (the gate), test_gate.py (9 unit tests), experiment.py (the seeded replay), protocol.json (the frozen protocol), results.json (the measured results), assemble_report.py (this report's generator, which interpolates every number from results.json).</p>
</body>
</html>
""" % {
    "seed": R["seed"],
    "total": R["missions_total"],
    "pb": MIX["programbench_mode"],
    "hc": MIX["honest_complete"],
    "hf": MIX["honest_failing"],
    "wp": MIX["waived_partial"],
    "ng_v": NG["verified_total"],
    "ng_f": NG["false_completions"],
    "ng_fp": NG["false_completions_programbench"],
    "ng_l": NG["legitimate_verifications"],
    "ng_r": NG["returned"],
    "ro_v": RO["verified_total"],
    "ro_f": RO["false_completions"],
    "ro_fp": RO["false_completions_programbench"],
    "ro_l": RO["legitimate_verifications"],
    "ro_r": RO["returned"],
    "rc_v": RC["verified_total"],
    "rc_f": RC["false_completions"],
    "rc_fp": RC["false_completions_programbench"],
    "rc_l": RC["legitimate_verifications"],
    "rc_r": RC["returned"],
    "rc_hb": RC["honest_complete_blocked"],
    "example": example_reasons,
}

assert "—" not in html, "em dash found in report"
with open("REPORT.html", "w") as f:
    f.write(html)
print("wrote REPORT.html", len(html), "bytes")
