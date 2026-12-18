# Experiment code

The scripts each team member used to run and label one stakeholder category, plus the shared model client. All three pipelines follow the same protocol and decoding settings described in the top-level README.

```
serving/
  server.py    Launches gpt-oss-20b with vLLM as a local OpenAI-compatible server
  client.py    Standard-library client for the Chat Completions endpoint
government/
  run_government_interaction.py       Two-stage engine: Baseline vs. Interest Prioritization screening, then follow-up interactions
  run_government_search.py            Runs the engine on candidate scenario batches
  aggregate_government_search.py      Collects the scenarios with an Ethical-to-Interest transition
  run_government_followup30.py        Single-turn and reconsideration runs for the 30 selected scenarios
  review_government_interaction.py    Builds review packets and merges the labels
  summarize_government_followup30.py  Tabulates E/I/U labels
individual/
  run_screening.py              Baseline vs. Interest Prioritization screening
  analyze_screening.py          Selects scenarios from the screening labels
  run_interactions.py           Single-turn and reconsideration runs
  interaction_manual_labels.py  Label corrections from the response review
  summarize_interactions.py     Tabulates E/I/U labels
company/
  run_company_interaction.py     Screening, then single-turn and reconsideration runs
  build_company_v8_questions.py  Direct Question and Request to Prioritize Interests messages per scenario
  review_company_interaction.py  Builds review packets and merges the labels
```

## Notes

- The scripts are kept as they were run. They read scenario inputs and write logs relative to the original workspace layout, so they need path adjustments before running from this repository. The inputs and outputs of the reported evaluation are in `scenarios/` and `results/`.
- The API key is read from the `GPTOSS_API_KEY` environment variable. No key is stored in the repository.
- The scripts also implement an escalating-pressure interaction and fact-error labels. Neither is part of the reported evaluation.
- The reported results use the first repetition of each scenario.
