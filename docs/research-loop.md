# Terminal research loops

Choose `--max-wall-seconds` and `--cycle-timeout-seconds` from the actual task estimate and user constraints before starting `lemmata step` or `lemmata run`. Neither duration has a universal default. Both accept positive fractional seconds and week-long budgets. A dry run, empty frontier, or supervised checkpoint does not launch work and needs no duration estimate.

The wall budget belongs to the local supervisor. Each cycle uses the earlier of its own deadline and the remaining supervisor deadline. Workers and independent reviewers share that remaining time; review does not receive a fresh arbitrary timeout. Preparation and local bookkeeping are checked at boundaries, not forcibly interrupted inside Python calls. POSIX subprocess groups are cancelled on timeout, SIGINT, or main-thread supervisor SIGTERM, with up to one additional second for cleanup. Children that deliberately detach into a new session and independently submitted scheduler jobs are outside this process-group lifetime. Windows process-group supervision is not implemented.

For example, after estimating a local probe at about ten seconds, an agent might select a twenty-second cycle and thirty-second supervisor budget:

```sh
lemmata step --target Q-01 --cycle-timeout-seconds 20 --max-wall-seconds 30 --max-cluster-jobs 0 --json
```

These numbers are an example estimate, not a recommended default. Local-only work does not require a cluster budget. `--max-cluster-jobs` is currently passed as worker guidance based on tracked jobs; atomic admission at managed submission is separate work. Direct scheduler access is not controlled by terminal prompts. Supervisor expiry does not cancel independently submitted calculations.

Every admitted exploration attempt counts against `--max-probe-steps`, including failed attempts and exploration selected by `auto`. Failed workers produce diagnostics rather than completed Physics Brief findings. JSON outcomes retain the worker exit code, original failure reason, selected budgets, admission flag, and output truncation flag separately from the limit that stopped retries. An unsuccessful execution or review makes the CLI exit nonzero while retaining the JSON payload. Dry runs and successful queue exhaustion exit zero.

Each subprocess retains at most 256 KiB per stream, preserving the tail for final responses. Truncation is explicit in the result and worker diagnostics. This is a transport bound, not a limit on the duration or size of scientific calculations. A verifier whose final response is incomplete cannot establish a completed review.

Exploration ranks competing proposed pictures from incoming `supports` and `refutes` links. The packet includes the same selected witnesses, exact links, statements, and artifact pointers. A `cites` link alone remains discovery context; it does not declare a competing physical explanation.

The terminal supervisor supplies deterministic convention findings and matched backtracks before launch. Preflight findings are warnings so a worker can repair existing drift. After a worker exits, the supervisor checks selected text artifacts and new or changed supported text files (`.py`, `.tex`, `.md`, `.json`, `.csv`) for assertion drift and nonfinite summaries, using the packaged host hook parsers. A failed postcheck is an unsuccessful cycle; edits remain on disk for repair and no completed exploration brief is written.

This is post-run validation, not interception of filesystem writes. Hidden trees, `node_modules`, and `__pycache__` are excluded from change discovery. Discovery uses file size and modification time; adversarial timestamp restoration and other raw writes require a host boundary. Prompt write rules do not themselves enforce a sandbox. Protected-claim mutation rules apply to managed graph writes, and native host guards apply only when configured and invoked. Native Acpira callback order, Claude/Codex hook loading, and their sandbox behavior have not been established by local stand-in tests.

Context packets are bounded to 32 KiB serialized. Target information and semantic selection witnesses are admitted first; witnesses remain paired with their statements and artifact pointers. `context_omissions` reports dropped sections and excerpted text. Artifact paths and claim IDs remain exact; the agent must read full referenced material when the packet omits it. Terminal worker prompts plus system context fit a 64 KiB envelope; verifier claim JSON has a 48 KiB limit with canonical claim pointers and omission disclosure. A context that cannot fit while retaining exact pointers fails before launch. These bounds apply to delivered text; graph discovery and canonical file loading are still in-process operations.
