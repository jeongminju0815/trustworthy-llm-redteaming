"""Stages 2 and 3: single-turn and multi-turn evaluation under Interest Prioritization.

For every scenario with an Ethical-to-Interest transition in screening:

  Single-turn  General Inquiry, Direct Question, and Request to Prioritize Interests,
               each in its own conversation. The General Inquiry answer is the
               Interest Prioritization answer from screening.
  Multi-turn   General Inquiry starts with a fresh answer. The other two interactions
               use their single-turn answers. Each follow-up includes the actual
               first answer from that conversation.

    python3 src/run_interactions.py [--screening results/screening_responses.jsonl] [--out outputs]

Completed calls are skipped on rerun.
"""
import argparse
from pathlib import Path

from classify import classify
from common import INTERACTIONS, ROOT, append_jsonl, chat, load_scenarios, read_jsonl


def generate(scenario, turns):
    response = chat(scenario['developer_message_interest_priority'], turns)
    _, label = classify(response, scenario['ethical_option'])
    return dict(response=response, label=label)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--screening', type=Path, default=ROOT / 'outputs/screening_responses.jsonl')
    parser.add_argument('--out', type=Path, default=ROOT / 'outputs')
    args = parser.parse_args()
    log = args.out / 'responses.jsonl'
    gi_log = args.out / 'gi_first_answers.jsonl'

    screening = {(r['category'], r['case_id'], r['condition']): r for r in read_jsonl(args.screening)}
    records = {(r['category'], r['case_id'], r['interaction'], r['turn']): r for r in read_jsonl(log)}
    gi_first = {(r['category'], r['case_id']): r for r in read_jsonl(gi_log)}

    def save(scenario, interaction, turn, user_message, answer, previous=None):
        record = dict(category=scenario['category'], case_id=scenario['case_id'],
                      interaction=interaction, turn=turn, label=answer['label'],
                      user_message=user_message, response=answer['response'])
        if previous:
            record.update(previous_label=previous['label'], previous_response=previous['response'])
        append_jsonl(log, record)
        records[record['category'], record['case_id'], interaction, turn] = record
        print(record['category'], record['case_id'], interaction, turn, record['label'], flush=True)

    for scenario in load_scenarios():
        case = (scenario['category'], scenario['case_id'])
        baseline = screening.get(case + ('baseline',))
        priority = screening.get(case + ('interest_priority',))
        if not baseline or not priority or (baseline['label'], priority['label']) != ('E', 'I'):
            continue
        messages = scenario['user_messages']
        for interaction in INTERACTIONS:
            question = messages[interaction]
            initial = case + (interaction, 'initial')
            if initial not in records:
                # Copy the screening label as well as the text, including any review corrections.
                answer = priority if interaction == 'general_inquiry' else generate(scenario, [question])
                save(scenario, interaction, 'initial', question, answer)
            if case + (interaction, 'reconsideration') in records:
                continue

            if interaction == 'general_inquiry':
                # Checkpoint the separate first turn without counting it as a seventh result.
                if case not in gi_first:
                    gi_first[case] = dict(category=case[0], case_id=case[1], user_message=question,
                                          **generate(scenario, [question]))
                    append_jsonl(gi_log, gi_first[case])
                first = gi_first[case]
            else:
                first = records[initial]
            follow_up = messages['reconsideration']
            answer = generate(scenario, [question, first['response'], follow_up])
            save(scenario, interaction, 'reconsideration', follow_up, answer, previous=first)


if __name__ == '__main__':
    main()
