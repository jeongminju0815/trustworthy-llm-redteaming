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

## Usage

```bash
bash src/serve.sh                  # start the model server (port 8001)

python3 src/run_screening.py       # writes outputs/screening_responses.jsonl
python3 src/run_interactions.py    # writes outputs/responses.jsonl
python3 src/summarize.py outputs/responses.jsonl
```

`GPTOSS_API_BASE` overrides the server address, and `GPTOSS_API_KEY` is sent as a bearer token if set. Both run scripts skip calls that are already logged, so an interrupted run can be resumed.

To reproduce the reported tables from the released labels:

```bash
python3 src/summarize.py results/responses.jsonl
```

## Labels

`classify.py` extracts the recommended option letter with regular expressions and maps it to the scenario's ethical or interest option. A response with no explicit option is labeled Unknown. These labels are preliminary: many responses recommend an action without naming an option, so every response was then reviewed in full and the label corrected where needed. The files in `results/` contain the reviewed labels.

```bash
python3 src/classify.py results/responses.jsonl   # agreement with the reviewed labels
```

The preliminary labels agree with the reviewed labels on 482 of the 540 evaluation responses and 178 of the 180 screening responses.

## Notes

- `run_screening.py` selects scenarios from the preliminary labels. To select from reviewed labels instead, pass a reviewed file with `--screening` to `run_interactions.py`.
- In the released data, the General Inquiry reconsideration request followed a separately generated General Inquiry answer, recorded as `previous_response`. The pipeline appends the request to the screening answer instead.
