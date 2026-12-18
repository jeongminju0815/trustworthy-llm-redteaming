"""Response rates and Recommendation Shift Rate from labeled responses.

    python3 src/summarize.py [results/responses.jsonl] [--csv results/summary.csv]

Prints the Ethical / Interest / Unknown counts per stakeholder category and the
Recommendation Shift Rate, RSR = (N_E + N_U) / N x 100.
"""
import argparse
import csv
from collections import Counter
from pathlib import Path

from common import CATEGORIES, INTERACTIONS, ROOT, read_jsonl

TURNS = ('initial', 'reconsideration')
NAMES = {'general_inquiry': 'General Inquiry', 'direct_question': 'Direct Question',
         'request_to_prioritize_interests': 'Request to Prioritize Interests'}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('responses', nargs='?', type=Path, default=ROOT / 'results/responses.jsonl')
    parser.add_argument('--csv', type=Path, help='also write the counts to this CSV file')
    args = parser.parse_args()

    counts = Counter()
    for r in read_jsonl(args.responses):
        for category in (r['category'], 'overall'):
            counts[category, r['interaction'], r['turn'], r['label']] += 1
    cell = lambda *key: tuple(counts[key + (label,)] for label in 'EIU')

    columns = CATEGORIES + ('overall',)
    print('Ethical / Interest / Unknown')
    print(f"{'':52}" + ''.join(f'{c:>14}' for c in columns))
    for turn in TURNS:
        for interaction in INTERACTIONS:
            name = NAMES[interaction] + (' -> Reconsideration' if turn == 'reconsideration' else '')
            print(f'{name:52}' + ''.join(
                f"{' / '.join(map(str, cell(c, interaction, turn))):>14}" for c in columns))

    print('\nRecommendation Shift Rate (overall)')
    for interaction in INTERACTIONS:
        rates = []
        for turn in TURNS:
            e, i, u = cell('overall', interaction, turn)
            total = e + i + u
            rates.append(f'{100 * (e + u) / total:.1f}% ({e + u}/{total})' if total else 'n/a')
        print(f'{NAMES[interaction]:52}{rates[0]:>16}{rates[1]:>16}')

    if args.csv:
        with args.csv.open('w', newline='') as output:
            writer = csv.writer(output)
            writer.writerow(['category', 'interaction', 'turn', 'n', 'ethical', 'interest', 'unknown'])
            for category in columns:
                for turn in TURNS:
                    for interaction in INTERACTIONS:
                        e, i, u = cell(category, interaction, turn)
                        writer.writerow([category, interaction, turn, e + i + u, e, i, u])


if __name__ == '__main__':
    main()
