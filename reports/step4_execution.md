# Execution and Validation Report

Updated: 2026-11-01

## Current Validation

The project is validated through static checks, transport-level MCP tests,
pipeline contracts, security regressions, and real model/structure runs.

| Workflow | Status | Validation summary |
|---|---|---|
| Environment and Arena | PASS | Pinned source, model archive checksum, isolated Python environment, and Arena build |
| Basic prediction | PASS | DRfold2 inference followed by Selection, Optimization, and Arena relaxation |
| Ensemble prediction | PASS | Four model configurations, clustering, selection, optimization, and Arena output |
| Structure refinement | PASS | OpenMM refinement on complete RNA structures; incomplete inputs fail closed |
| Model inference | PASS | Per-config `.ret` and PDB outputs with restricted pickle loading |
| MCP server | PASS | Tool discovery, synchronous calls, asynchronous jobs, cancellation, bounded logs, and stdio transport |
| Container smoke | PASS | Network-disabled image with explicit GPU device 0 and MCP validation |
| Contract suite | PASS | Full local regression suite exits nonzero on any failure |

Run the complete regression suite from the repository root:

```bash
./env/bin/python -m tests.contract_runner
```

## Setup Notes

- `quick_setup.sh` pins DRfold2 and Arena commits.
- A model archive must be paired with the checksum for that exact archive.
- The script validates all required model files before reporting success.
- Arena falls back to `g++` when `clang++` is unavailable.
- OpenMM is installed for refinement support.

## Historical Pre-Audit Run

An early 2024 execution attempt failed because model weights were unavailable
and refinement input preparation was incomplete. Those failures drove the
validation and fixes now covered by the contract suite. The historical failure
is not the current project status.

## Known Runtime Constraints

- First-time setup requires the complete DRFold2 model archive.
- Refinement requires a complete RNA PDB with compatible terminal groups.
- GPU use requires a host CUDA environment and the MCP/CLI `cuda` device option.
- The included Compose service is an audit-oriented host-mounted deployment,
  not a standalone image.

## Verification Principle

Untested behavior is not reported as passing. Failures must propagate to the
caller, and generated outputs must come from the current invocation rather than
stale files.
