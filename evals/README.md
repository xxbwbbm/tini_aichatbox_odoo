# Evaluation (phase 2 – planned)

Goal: measure how often the agent picks the right tool and returns the right numbers.

Planned files:
- `questions.jsonl` – one question per line: `question`, `expected_tool`, `expected_args`, `expected_answer` (from Odoo)
- `run_eval.py` – runs every question against one or more models, saves results
- `results/` – score tables per model (accuracy, latency, tokens)
