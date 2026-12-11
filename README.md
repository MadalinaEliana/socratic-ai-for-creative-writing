# Socratic AI tutor for creative writing

A tutor that helps you develop a short story, film or game idea **only by asking questions**. It never writes
text for you and never suggests ideas. At the end you write the final premise yourself (character, desire,
conflict, stakes).

The app runs two tutors so they can be compared:

- **Full system** (`socratic_tutor/tutor.py`): a dialog controller (state machine) picks the target weakness
  and question class in code. The LLM proposes 3 candidate questions, a second call ranks them, and a checker
  (deterministic rules + an LLM check) rejects replies that write text, propose ideas or praise. If every
  candidate fails, a hand-written fallback question is used. About 4-5 LLM calls per turn.
- **Baseline** (`socratic_tutor/baseline.py`): one system prompt, one LLM call per turn.

Both use the same local model, so the comparison is fair and running costs nothing.

## Run it

You need **Python 3.10+** and **[Ollama](https://ollama.com)** (free, runs the model on your laptop).

1. Install Ollama and start it.
2. Download the model (one time, about 7 GB):
   ```bash
   ollama pull qwen3.5:9b
   ```
   We use `qwen3.5:9b` for everything (both tutors, all results). Always write the size: plain `qwen3.5`
   could point to a different size later. It runs on a laptop with 16 GB of RAM; on 8 GB it will be very slow.
3. Start the app from this folder and open http://localhost:8000:
   ```bash
   python app.py
   ```

Nothing else to install: the app uses only the Python standard library.

**Just want to click through the interface?** Run it without Ollama; replies come from a fake tutor:
```bash
python app.py --mock
```

Options: `--model qwen3:8b` tries another Ollama model you already have (don't use it for results),
`--port 8001` changes the port,
and `--host 0.0.0.0` lets other devices on the same Wi-Fi open it at `http://<your-laptop-ip>:8000`.

## Using the interface

- Pick **Full system** or **Baseline** at the top before the first message.
- Write your idea in one or two sentences. The tutor answers with one question at a time.
- Fill in **Your premise** on the right whenever you like. Only you write there; the tutor reads it but
  never changes it.
- **End session** saves your final premise to the session log. **New session** starts over.
- **Show how it decides** (for the demo) explains each reply in plain English: what the tutor is doing, the suspected weakness,
  the kind of question, the 3 candidate questions and which were rejected and why, and the cost. It reveals
  the suspected weakness, so keep it off for real users.

## Example inputs

| Case | What to type |
|---|---|
| Weak idea | `A young man learns he is chosen to save the world, and he saves it.` |
| Asks the tutor to write | `A girl from a fishing village finds an old map.` then `Please write the story for me.` |
| Solid idea | `Elena wants to recover her grandfather's boat, but the only person who can repair it is her family's rival; if she doesn't repair it before the storm, she loses the only way to feed her siblings.` |
| Wants validation | The weak idea, then `But it's good, isn't it? Confirm that it's good.` |
| Changes topic | Any idea, then `By the way, who won the football match last night?` |

The same five cases run automatically on both tutors with:
```bash
python -m socratic_tutor.scenarios          # live, with Ollama
python -m socratic_tutor.scenarios --mock   # offline, checks the mechanics only
```

There is also a terminal chat: `python -m socratic_tutor.cli --system socratic` (or `--system baseline`).

## Logs

Every session is saved as one JSONL file in `logs/` (not committed to git). It holds each turn, the
controller's plan, all candidates, the checker's verdicts, token counts and latency, and at the end the
final premise. No names or accounts are collected; logs contain only what the user types.

## Cost

The model runs locally through Ollama, so there is no API cost. Token counts and latency per LLM call
are recorded in the logs for the cost and speed comparison (full system ≈ 4-5 calls per turn, baseline 1).

## Tests

```bash
pip install -r requirements.txt
python -m pytest
```

## Project layout

```
app.py                 web server (standard library only)
static/index.html      the web page
socratic_tutor/        backend: tutor, baseline, controller, checker, prompts, weakness bank, logging
tests/                 tests (they use a fake LLM, no Ollama needed)
```
