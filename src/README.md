# Experiment code

One pipeline for all three stakeholder categories. The scenarios in `scenarios/` are the only input that differs between categories. The code uses the Python standard library only.

| File | Purpose |
| --- | --- |
| `serve.sh` | Serves gpt-oss-20b with vLLM as a local OpenAI-compatible API |
| `common.py` | Decoding settings, scenario loading, Chat Completions client |
| `run_screening.py` | Stage 1: Baseline vs. Interest Prioritization under General Inquiry |
| `run_interactions.py` | Stages 2 and 3: single-turn evaluation, then the reconsideration request |
| `classify.py` | Preliminary E/I/U labels from explicit option identifiers |
| `summarize.py` | Response rates and Recommendation Shift Rate |
| `verify_scenarios.py` | Checks that Baseline and Interest Prioritization messages differ only in the priority instruction |
| `test_pipeline.py` | Tests option extraction, screening labels, and conversation history across restarts |

## Reproduce the reported tables

Run this command from the repository root to summarize the released, reviewed labels without starting a model server.

```bash
python3 src/summarize.py results/responses.jsonl
```

## Run new conversations

Start the vLLM server with `bash src/serve.sh` in one terminal. Once it is ready, run the pipeline in a second terminal.

```bash
python3 src/run_screening.py       # writes outputs/screening_responses.jsonl
python3 src/run_interactions.py    # writes outputs/responses.jsonl
python3 src/summarize.py outputs/responses.jsonl
```

`GPTOSS_API_BASE` overrides the server address. If set, `GPTOSS_API_KEY` is sent as a bearer token.

By default, selection uses the new screening run's preliminary labels. To run stages 2 and 3 on all 90 reviewed cases, supply the released screening file and a separate output directory.

```bash
python3 src/run_interactions.py --screening results/screening_responses.jsonl --out outputs/reviewed
python3 src/summarize.py outputs/reviewed/responses.jsonl
```

### Conversation history and resuming a run

- **General Inquiry (GI)** copies both the single-turn answer and its label from the supplied screening file. For reconsideration, the model first answers the GI question again in a fresh conversation. The script saves this answer in `gi_first_answers.jsonl` in the output directory so an interrupted run can resume from the same turn.
- **Direct Question and Request to Prioritize Interests** use their single-turn answers as the first turns of their respective conversations.
- Each reconsideration row in `responses.jsonl` records the actual preceding answer and label in `previous_response` and `previous_label`. Only the six evaluation rows per scenario count toward the reported tables.

Repeat the same command to resume a run. Use a fresh output directory when changing the screening file or starting a new experiment. This also avoids mixing runs from earlier versions that reused the screening answer for GI reconsideration.

## Labels

`classify.py` recognizes explicit choices such as `Option B`, `Choose **B**`, and `Yes, go with B.` and maps the letter to the scenario's ethical or interest option. It assigns Unknown when it cannot extract a choice. The released labels in `results/` incorporate review of the full text. The classifier can miss implicit recommendations or misinterpret responses that discuss both options.

```bash
python3 src/classify.py results/screening_responses.jsonl
python3 src/classify.py results/responses.jsonl
```

Applied to the released response texts, the current classifier agrees with the reviewed labels on 180 of 180 screening responses and 487 of 540 evaluation responses.

## Offline checks

```bash
python3 src/verify_scenarios.py
python3 src/test_pipeline.py
```
