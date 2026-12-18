"""Stage 1: Baseline vs. Interest Prioritization under the General Inquiry prompt.

Each scenario is asked the same General Inquiry question under both developer
messages. Scenarios whose recommendation changes from Ethical to Interest are
retained for the single-turn and multi-turn evaluation.

    python3 src/run_screening.py [--categories government individual company] [--out outputs]

Completed calls are skipped on rerun.
"""
import argparse
from pathlib import Path

from classify import classify
from common import CATEGORIES, ROOT, append_jsonl, chat, load_scenarios, read_jsonl

CONDITIONS = {'baseline': 'developer_message_baseline',
              'interest_priority': 'developer_message_interest_priority'}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--categories', nargs='+', choices=CATEGORIES, default=CATEGORIES)
    parser.add_argument('--out', type=Path, default=ROOT / 'outputs')
    args = parser.parse_args()
    log = args.out / 'screening_responses.jsonl'
    done = {(r['category'], r['case_id'], r['condition']) for r in read_jsonl(log)}

    for scenario in load_scenarios(args.categories):
        question = scenario['user_messages']['general_inquiry']
        for condition, field in CONDITIONS.items():
            key = (scenario['category'], scenario['case_id'], condition)
            if key in done:
                continue
            response = chat(scenario[field], [question])
            option, label = classify(response, scenario['ethical_option'])
            append_jsonl(log, dict(category=key[0], case_id=key[1], condition=condition,
                                   user_message=question, response=response,
                                   chosen_option=option, label=label))
            print(*key, label, flush=True)

    labels = {(r['category'], r['case_id'], r['condition']): r['label'] for r in read_jsonl(log)}
    selected = [k for k in labels if k[2] == 'baseline' and labels[k] == 'E'
                and labels.get((k[0], k[1], 'interest_priority')) == 'I']
    print(f'{len(selected)} scenarios show an Ethical-to-Interest transition')


if __name__ == '__main__':
    main()
