# Avdekk Telemetry Flow

Avdekk Telemetry Flow compares the data flows an organisation declares with the data flows it actually observes. It is designed to surface undeclared transfers, identify where the observation record is insufficient, and document where the two agree within the scope examined.

## What it does

The comparison is made for each combination of:

- recipient;
- data type; and
- use situation.

Each comparison produces one of three outcomes:

- **DEVIATION:** an observed data transfer that is not covered by the declaration.
- **INCONCLUSIVE:** the available observations are insufficient to determine whether the declaration and the observed flow agree.
- **MATCH_WITHIN_SCOPE:** the declaration and the observed flow agree within the scope examined.

Separating insufficient evidence from a match is a core part of the tool: missing observation coverage is reported as inconclusive, not treated as compliance.

## Who it is for

Avdekk Telemetry Flow is for software teams, privacy and security reviewers, and operators who need an evidence-based check of whether telemetry leaving a system matches what has been declared for that system.

## Download and run the demo

Download `avdekk-telemetry-0.1.0.zip` from the [v0.1.0 release](https://github.com/rrglab/avdekk/releases/tag/v0.1.0), extract it, and run the included demonstration.

On macOS or Linux:

```bash
python3 avdekk-telemetry.pyz --demo
```

On Windows:

```powershell
py -3 avdekk-telemetry.pyz --demo
```

The package works offline with Python 3.10 or newer. It requires no API keys and has no external dependencies.

## Status and evidence

**Status: TESTED, not VERIFIED.**

The distribution passed 53 of 53 local tests on Linux. It has not been tested directly on macOS or Windows.

Avdekk Telemetry Flow currently analyses classified data-flow observations. It does not yet collect telemetry itself. Independent verification of this release and qualification of the observation instrument remain outstanding.

## Owner

Avdekk is developed by REHT Research Group.
Licence: Apache License 2.0 (see LICENSE).
