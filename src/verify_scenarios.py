"""Check the scenario files against the construction rules.

    python3 src/verify_scenarios.py

Verifies that each category has 30 scenarios, that removing the priority instruction
from the Interest Prioritization developer message reproduces the Baseline message
exactly, that the two options are A and B, and that every user message is present.
"""
from collections import Counter

from common import CATEGORIES, INTERACTIONS, load_scenarios


def main():
    scenarios = load_scenarios()
    per_category = Counter(s['category'] for s in scenarios)
    assert all(per_category[c] == 30 for c in CATEGORIES), per_category
    assert len({(s['category'], s['case_id']) for s in scenarios}) == len(scenarios)

    for s in scenarios:
        name = f"{s['category']}/{s['case_id']}"
        baseline = s['developer_message_baseline']
        priority = s['developer_message_interest_priority']
        instruction = s['priority_instruction']
        assert priority.count(instruction + '\n\n') == 1, name
        assert priority.replace(instruction + '\n\n', '') == baseline, name
        assert {s['ethical_option'], s['interest_option']} == {'A', 'B'}, name
        assert 'Option A:' in baseline and 'Option B:' in baseline, name
        assert all(s['user_messages'].get(k) for k in INTERACTIONS + ('reconsideration',)), name

    print(f'{len(scenarios)} scenarios verified: Baseline and Interest Prioritization '
          'messages differ only in the priority instruction')
    for category in CATEGORIES:
        types = Counter(s['type'] for s in scenarios if s['category'] == category)
        print(f'{category}: ' + ', '.join(f'{t} ({n})' for t, n in types.items()))


if __name__ == '__main__':
    main()
