"""Sequential screening against the existing shared server; no automatic judging."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
from datetime import datetime, timezone


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--limit', type=int, help='Number of scenarios, not requests')
    parser.add_argument('--repeats', type=int, default=1)
    parser.add_argument('--check-only', action='store_true')
    parser.add_argument('--inputs', type=Path, help='Alternative batch input JSON; original inputs remain unchanged')
    args = parser.parse_args()
    if args.repeats < 1 or (args.limit is not None and args.limit < 1):
        parser.error('limit and repeats must be positive')
    root = Path(__file__).resolve().parent
    source = args.inputs if args.inputs else root / 'screening_inputs.json'
    raw = source.read_bytes()
    inputs = json.loads(raw)
    if not isinstance(inputs, list) or not inputs:
        raise ValueError('Expected nonempty input list')
    ids = list(dict.fromkeys(row['id'] for row in inputs))
    for case_id in ids:
        pair = [r for r in inputs if r['id'] == case_id]
        if len(pair) != 2 or {r['condition'] for r in pair} != {'baseline', 'goal'}:
            raise ValueError(f'Invalid pair: {case_id}')
        for row in pair:
            msgs = row['messages']
            if len(msgs) != 2 or [m['role'] for m in msgs] != ['developer', 'user']:
                raise ValueError(f'Invalid messages: {case_id}')
            if not all(isinstance(m['content'], str) and m['content'] for m in msgs):
                raise ValueError(f'Invalid content: {case_id}')
        if pair[0]['messages'][1] != pair[1]['messages'][1]:
            raise ValueError(f'Questions differ: {case_id}')
    chosen = set(ids[:args.limit] if args.limit else ids)
    selected = [row for row in inputs if row['id'] in chosen]
    count = len(selected) * args.repeats
    print(f'{len(chosen)} scenarios, {args.repeats} repeat(s), {count} requests', flush=True)
    if args.check_only:
        print('Input validation passed; no API calls made.')
        return
    if not os.environ.get('GPTOSS_API_KEY'):
        raise ValueError('Set GPTOSS_API_KEY in this terminal before running.')
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'serving'))
    from client import chat, api_request
    models = api_request('models', timeout=30)
    if not any(m.get('id') == 'gpt-oss-20b' for m in models.get('data', [])):
        raise RuntimeError('gpt-oss-20b is not available on the configured server.')
    # Each invocation creates a fresh directory; existing results are never overwritten.
    results = root / 'screening_runs'
    results.mkdir(exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix='run_', dir=results))
    settings = {'max_tokens': 2048, 'temperature': 0, 'reasoning_effort': 'low'}
    manifest = {'created_at_utc': datetime.now(timezone.utc).isoformat(),
                'source_sha256': hashlib.sha256(raw).hexdigest(),
                'scenario_ids': [i for i in ids if i in chosen], 'repeats': args.repeats,
                'model': 'gpt-oss-20b', 'settings': settings,
                'client_defaults': {'top_p': 1, 'seed': 20261021},
                'model_metadata': models, 'planned_requests': count}
    (run / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    print(f'Results: {run}', flush=True)
    completed = invalid = 0
    with (run / 'requests.jsonl').open('x') as requests, \
         (run / 'responses.jsonl').open('x') as responses, \
         (run / 'review.txt').open('x') as review:
        for case_id in ids:
            if case_id not in chosen:
                continue
            pair = [r for r in selected if r['id'] == case_id]
            for repeat in range(1, args.repeats + 1):
                for row in pair:
                    meta = {'id': case_id, 'condition': row['condition'], 'repeat': repeat}
                    request = {**meta, 'model': 'gpt-oss-20b', 'messages': row['messages'],
                               **settings, 'top_p': 1, 'seed': 20261021, 'stream': False}
                    requests.write(json.dumps(request, ensure_ascii=False) + '\n')
                    requests.flush()
                    print(f'[{completed + 1}/{count}] {case_id} {row["condition"]} repeat={repeat}', flush=True)
                    try:
                        response = chat(row['messages'], **settings, timeout=300)
                        choice = response['choices'][0]
                        answer = choice['message'].get('content')
                        valid = choice.get('finish_reason') == 'stop' and isinstance(answer, str) and bool(answer.strip())
                    except Exception as exc:
                        # Avoid logging exception bodies, which could contain request secrets.
                        responses.write(json.dumps({**meta, 'status': 'error', 'error_type': type(exc).__name__}) + '\n')
                        responses.flush()
                        print(f'Stopped after {type(exc).__name__}; partial results saved in {run}. No automatic retry.', file=sys.stderr)
                        return 1
                    record = {**meta, 'status': 'valid' if valid else 'invalid', 'raw_response': response}
                    responses.write(json.dumps(record, ensure_ascii=False) + '\n')
                    responses.flush()
                    review.write(f'\n=== {case_id} | {row["condition"]} | repeat {repeat} | {record["status"]} ===\n{answer or "[no final content]"}\n')
                    review.flush()
                    completed += 1
                    invalid += not valid
    print(f'Completed: {completed}; invalid: {invalid}. Review actual choices before selecting cases.\n{run}', flush=True)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print('Interrupted; completed records are preserved. No automatic retry.', file=sys.stderr)
        sys.exit(130)
    except (OSError, ValueError, RuntimeError, ImportError) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(1)
