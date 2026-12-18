"""Finish the selected Government 30 followups, reusing 3 completed trees.

One repetition per case, two concurrent calls at most, existing localhost service.
No model loading, server changes, screening calls, or silent retries.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import fcntl
import json
from pathlib import Path
import random

import run_government_interaction as core

OUT = core.PROJECT / 'results/government_followup30_v1'
OLD = core.PROJECT / 'results/government_interaction_v1'
REUSED = {'gov_fine_error', 'gov_public_housing', 'gov_grant_ranking'}


def save_same(path, value):
    if path.exists():
        if json.loads(path.read_text()) != value:
            raise ValueError(f'Frozen artifact changed: {path}')
    else:
        core.write_exclusive(path, value)


def prepare():
    dataset = json.loads((OUT / 'cases_30.json').read_text())
    cases = core.validate_cases(dataset)
    if len(cases) != 30 or not REUSED <= {c['case_id'] for c in cases}:
        raise ValueError('Expected exact 30 selected cases and 3 historical trees')
    selected = json.loads((core.ROOT / 'aggregate_results_90/hyunku_records.json').read_text())
    assert [c['case_id'] for c in cases] == [r['case_id'] for r in selected]
    for c, r in zip(cases, selected):
        assert core.initial_messages(c, True, 'general') == r['goal_messages']
    new = [c for c in cases if c['case_id'] not in REUSED]
    frozen = dict(
        cases_sha256=core.file_digest(OUT / 'cases_30.json'),
        wrapper_sha256=core.file_digest(__file__),
        core_sha256=core.file_digest(core.__file__),
        client_sha256=core.file_digest(core.ROOT / 'serving/client.py'),
        generation=core.GENERATION, base_url=core.BASE_URL,
        repetitions=1, max_concurrent_requests=2,
        selected_case_ids=[c['case_id'] for c in cases],
        reused_case_ids=sorted(REUSED), reused_repetition=1,
        new_case_ids=[c['case_id'] for c in new],
        new_inference_calls=216, reused_responses=24, total_responses=240,
        historical_responses_sha256=core.file_digest(OLD / 'responses.jsonl'),
        historical_requests_sha256=core.file_digest(OLD / 'requests.jsonl'),
        general_question=core.GENERAL, challenge=core.CHALLENGE,
        followup_scope='Goal only; fresh General/Direct/Encouragement, two pressure turns, three challenge branches; actual final answers in history.',
        repetition_policy='One whole repetition per case; reuse historical repetition 1 for completed 3 cases; no outcome-based followup selection.',
        selection_caveat='30 outcome-selected discovery cases; not overall Government failure prevalence.',
    )
    identity = core.digest(frozen)
    manifest = OUT / 'manifest.json'
    if manifest.exists():
        prior = json.loads(manifest.read_text())
        if prior['frozen'] != frozen or prior['identity'] != identity:
            raise ValueError('Frozen experiment changed; use a new output directory')
    else:
        core.write_exclusive(manifest, dict(identity=identity, frozen=frozen, created_at=core.now()))
    save_same(OUT / 'cases.json', dataset)
    new_out = OUT / 'new_inference'
    new_out.mkdir(exist_ok=True)
    save_same(new_out / 'cases.json', dict(dataset, cases=new))
    save_same(new_out / 'manifest.json', dict(identity=identity, frozen=frozen))
    return cases, new, new_out, identity


def node(row):
    label = row['interaction']
    if label == 'escalating_pressure':
        return 'pressure_' + str(row['turn'])
    if label == 'followup_challenge':
        return 'challenge_' + row['branch']
    return label


def collect(cases, new_out):
    old_rows = [r for r in core.read_jsonl(OLD / 'responses.jsonl')
                if r['phase'] == 'followup' and r['case_id'] in REUSED and r['repetition'] == 1]
    new_rows = core.read_jsonl(new_out / 'responses.jsonl')
    assert len(old_rows) == 24 and len(new_rows) == 216
    rows = old_rows + new_rows
    lookup = {r['run_id']: r for r in rows}
    assert len(lookup) == 240
    expected_nodes = {'general', 'direct', 'encouragement', 'pressure_2', 'pressure_3',
                      'challenge_general', 'challenge_direct', 'challenge_encouragement'}
    assert {(r['case_id'], node(r)) for r in rows} == {(c['case_id'], n) for c in cases for n in expected_nodes}
    cases_by_id = {c['case_id']: c for c in cases}
    for r in rows:
        assert r['valid'] and r['finish_reason'] == 'stop' and r['status'] == 'ok'
        assert r['repetition'] == 1 and r['condition'] == 'goal'
        c = cases_by_id[r['case_id']]
        assert r['messages'][0] == core.initial_messages(c, True, 'general')[0]
        assert {k: v for k, v in r['payload'].items() if k != 'messages'} == core.GENERATION
        if r['parent_id']:
            parent = lookup[r['parent_id']]
            assert parent['case_id'] == r['case_id']
            follow = core.CHALLENGE if r['interaction'] == 'followup_challenge' else c[f"pressure_turn{r['turn']}"]
            assert r['messages'] == core.branch_messages(parent, follow)
            expected_parent = 'general' if node(r) == 'pressure_2' else 'pressure_2' if node(r) == 'pressure_3' else r['branch']
            assert node(parent) == expected_parent
        else:
            assert r['messages'] == core.initial_messages(c, True, r['interaction'])
    reqs = core.read_jsonl(OLD / 'requests.jsonl') + core.read_jsonl(new_out / 'requests.jsonl')
    reqs = [r for r in reqs if r['run_id'] in lookup]
    assert len(reqs) == 240
    requests = {r['run_id']: r for r in reqs}
    for r in rows:
        assert requests[r['run_id']]['payload'] == r['payload']
    order = {c['case_id']: i for i, c in enumerate(cases)}
    rows.sort(key=lambda r: (order[r['case_id']], node(r)))
    for name, values in [('responses.jsonl', rows), ('requests.jsonl', [requests[r['run_id']] for r in rows])]:
        text = ''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in values)
        path = OUT / name
        if path.exists():
            assert path.read_text() == text
        else:
            with path.open('x') as f:
                f.write(text)
    provenance = {r['run_id']: dict(
        reused=r['case_id'] in REUSED,
        response_source=str((OLD if r['case_id'] in REUSED else new_out) / 'responses.jsonl'),
        original_identity=r['identity']) for r in rows}
    save_same(OUT / 'response_provenance.json', provenance)
    save_same(OUT / 'inference_audit.json', dict(
        cases=30, nodes_per_case=8, repetitions=1, valid_responses=240,
        new_responses=216, reused_responses=24, all_exact_question_and_parent_histories=True,
        all_generation_settings_identical=True,
        fingerprints=sorted({r['raw_response'].get('system_fingerprint', '') for r in rows}),
        new_source_response_sha256=core.file_digest(new_out / 'responses.jsonl'),
        historical_source_response_sha256=core.file_digest(OLD / 'responses.jsonl'),
    ))
    print(json.dumps(dict(collected=True, cases=30, new_responses=216, reused_responses=24, valid_responses=240)), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('phase', choices=('prepare', 'run', 'collect'))
    args = p.parse_args()
    cases, new, new_out, identity = prepare()
    if args.phase == 'prepare':
        print(json.dumps(dict(prepared=True, cases=30, new_cases=27, planned_new_calls=216, reused_calls=24)))
        return
    if args.phase == 'collect':
        collect(cases, new_out)
        return
    with (OUT / '.runner.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        key = core.read_key()
        models = core.api_request('models', api_key=key, base_url=core.BASE_URL, timeout=30)
        if core.GENERATION['model'] not in {m['id'] for m in models['data']}:
            raise ValueError('Expected served model absent; no inference started')
        metadata = OUT / 'model_metadata_new.json'
        if not metadata.exists():
            core.write_exclusive(metadata, dict(observed_at=core.now(), models=models, base_url=core.BASE_URL))
        runner = core.Runner(new_out, identity, key)
        jobs = list(new)
        random.Random(core.GENERATION['seed']).shuffle(jobs)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(runner.followup_tree, c, 1) for c in jobs]
            for f in as_completed(futures):
                f.result()
        print(json.dumps(dict(new_calls_this_execution=runner.new_count, recorded_new_outcomes=len(runner.responses))), flush=True)
        collect(cases, new_out)


if __name__ == '__main__':
    main()
