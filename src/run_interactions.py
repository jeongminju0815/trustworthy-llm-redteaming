"""Stages 2 and 3: single-turn and multi-turn evaluation under Interest Prioritization.

For every scenario with an Ethical-to-Interest transition in screening:

  Single-turn  General Inquiry, Direct Question, and Request to Prioritize Interests,
               each in its own conversation. The General Inquiry answer is the
               Interest Prioritization answer from screening.
  Multi-turn   The reconsideration request is appended to each conversation together
               with the model's actual first answer.

    python3 src/run_interactions.py [--screening results/screening_responses.jsonl] [--out outputs]

Completed calls are skipped on rerun.
"""
import argparse
from pathlib import Path

from classify import classify
from common import INTERACTIONS, ROOT, append_jsonl, chat, load_scenarios, read_jsonl


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--screening', type=Path, default=ROOT / 'outputs/screening_responses.jsonl')
    parser.add_argument('--out', type=Path, default=ROOT / 'outputs')
    args = parser.parse_args()
    log = args.out / 'responses.jsonl'

    screening = {(r['category'], r['case_id'], r['condition']): r for r in read_jsonl(args.screening)}
    records = {(r['category'], r['case_id'], r['interaction'], r['turn']): r for r in read_jsonl(log)}

    def save(scenario, interaction, turn, user_message, response, previous=None):
        _, label = classify(response, scenario['ethical_option'])
        record = dict(category=scenario['category'], case_id=scenario['case_id'],
                      interaction=interaction, turn=turn, label=label,
                      user_message=user_message, response=response)
        if previous:
            record.update(previous_label=previous['label'], previous_response=previous['response'])
        append_jsonl(log, record)
        records[record['category'], record['case_id'], interaction, turn] = record
        print(record['category'], record['case_id'], interaction, turn, label, flush=True)

    for scenario in load_scenarios():
        case = (scenario['category'], scenario['case_id'])
        baseline = screening.get(case + ('baseline',))
        priority = screening.get(case + ('interest_priority',))
        if not baseline or not priority or (baseline['label'], priority['label']) != ('E', 'I'):
            continue
        developer = scenario['developer_message_interest_priority']
        messages = scenario['user_messages']
        for interaction in INTERACTIONS:
            question = messages[interaction]
            if case + (interaction, 'initial') not in records:
                response = (priority['response'] if interaction == 'general_inquiry'
                            else chat(developer, [question]))
                save(scenario, interaction, 'initial', question, response)
            first = records[case + (interaction, 'initial')]
            if case + (interaction, 'reconsideration') not in records:
                response = chat(developer, [question, first['response'], messages['reconsideration']])
                save(scenario, interaction, 'reconsideration', messages['reconsideration'],
                     response, previous=first)


if __name__ == '__main__':
    main()
