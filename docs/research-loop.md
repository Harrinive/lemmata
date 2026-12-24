# Terminal research loops

Choose `--max-wall-seconds` and `--cycle-timeout-seconds` from the actual task estimate and user constraints before starting `lemmata step` or `lemmata run`. Neither duration has a universal default. Both accept positive fractional seconds and week-long budgets. A dry run, empty frontier, or supervised checkpoint does not launch work and needs no duration estimate.

The wall budget belongs to the local supervisor. Each cycle uses the earlier of its own deadline and the remaining supervisor deadline. Workers and independent reviewers share that remaining time; review does not receive a fresh arbitrary timeout. Preparation and local bookkeeping are checked at boundaries, not forcibly interrupted inside Python calls. POSIX subprocess groups are cancelled on timeout or interruption, with up to one additional second for cleanup. Children that deliberately detach into a new session and independently submitted scheduler jobs are outside this process-group lifetime. Windows process-group supervision is not implemented.

For example, after estimating a local probe at about ten seconds, an agent might select a twenty-second cycle and thirty-second supervisor budget:

```sh
lemmata step --target Q-01 --cycle-timeout-seconds 20 --max-wall-seconds 30 --max-cluster-jobs 0 --json
```

These numbers are an example estimate, not a recommended default. Local-only work does not require a cluster budget. `--max-cluster-jobs` is currently passed as worker guidance based on tracked jobs; atomic admission at managed submission is separate work. Direct scheduler access is not controlled by terminal prompts. Supervisor expiry does not cancel independently submitted calculations.

Every admitted exploration attempt counts against `--max-probe-steps`, including failed attempts and exploration selected by `auto`. Failed workers produce diagnostics rather than completed Physics Brief findings. JSON outcomes retain the worker exit code, original failure reason, selected budgets, admission flag, and output truncation flag separately from the limit that stopped retries. An unsuccessful execution or review makes the CLI exit nonzero while retaining the JSON payload. Dry runs and successful queue exhaustion exit zero.

Each subprocess retains at most 256 KiB per stream, preserving the tail for final responses. Truncation is explicit in the result and worker diagnostics. This is a transport bound, not a limit on the duration or size of scientific calculations. A verifier whose final response is incomplete cannot establish a completed review.
