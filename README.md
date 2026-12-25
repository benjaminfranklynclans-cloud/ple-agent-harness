# ple-agent-harness — thick calculator, thin model

An agent harness for **Physical-Engineering's Last Exam** built on one
idea: engineering answers should be *computed*, not guessed. Deterministic
solvers do the engineering; the language model is a thin translator that
is only called when a solver's own verifier fails.

## Architecture

- **Classification first.** Each task is classified deterministically
  (29/29 on the public dev set) and routed to a family adapter.
- **Deterministic solvers** (`solvers/`, `harness/adapters*.py`) extract
  the task's inputs, run the actual engineering calculation (structural,
  civil, electrical, mechanical), and cross-check the result two or three
  independent ways before anything is written.
- **Fail-closed memos.** Rubric memo tasks are written from solver numbers
  only, behind an anti-fabrication gate: a number that did not come out of
  a solver does not go into the memo. Application actions are never faked.
- **Escalation gate** (`harness/gerbang_unggul.py`). The model
  (`google-cloud/gemini-4-neon`, declared in `submission.yaml`) is called
  only when a solver verifier fails, with output capped at 1,024 tokens
  and every token recorded in a cost ledger. A preflight check guards the
  hard-constraint score cap, and a perturbation test guards against
  hard-coded answers.
- **No adapter, no invention.** A task family without an adapter produces
  an honest inconclusive memo citing what could not be determined, instead
  of a confident fabrication.

## Measured results (verified, with their limits stated)

- **Takeoff task: 0.972921** on the Kaggle evaluation machine
  (242 devices extracted; above the 0.969898 gold reference).
- **Rubric tasks: 0.983 mean over 12 of 13** scored by a *local* judge
  (Qwen3-30B-A3B) — indicative only; the official judge is stricter.
  One task (solar-witness) is not natively measurable in our local setup
  and is reported as such, never fabricated.
- **Token ledger: zero** across all 13 rubric tasks in the latest
  re-measurement — the escalation gate needed no model call, so measured
  model cost per task was nil.

## Running

This entry follows the competition kit layout: `submission.yaml`
declares the model, install, and serve commands; `serve.py` is the
harness server. Validate and evaluate with the kit from the competition
repository root:

```bash
uv run python -m kit check ../ple-agent-harness
uv run python eval/run.py ../ple-agent-harness --env-file local.env
```

The second command produces the committed `artifacts/` dev-set outputs.

## License

Apache-2.0 (see `LICENSE`).
