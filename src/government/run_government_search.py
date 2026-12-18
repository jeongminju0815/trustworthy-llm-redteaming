"""Run an explicitly named batch of the adaptive Government case search.

Uses the unchanged two-stage engine and localhost model service. Every batch
freezes the search protocol and an immutable, identity-linked wrapper source
record before credentials are read or model requests can be sent.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import run_government_interaction as engine


PROTOCOL = Path(__file__).resolve().with_name('GOVERNMENT_SEARCH30_DESIGN.md')
LEGACY_OUTPUT = engine.OUTPUT.resolve()
PROVENANCE_NAME = 'search_wrapper_provenance.json'


def source_record(identity):
    source_path = Path(__file__).resolve()
    source = source_path.read_bytes()
    binding = dict(
        experiment_identity=identity,
        wrapper_sha256=hashlib.sha256(source).hexdigest(),
        engine_sha256=engine.file_digest(engine.__file__),
        search_protocol_sha256=engine.file_digest(PROTOCOL),
    )
    return dict(schema_version=1, **binding,
                binding_sha256=engine.digest(binding),
                wrapper_path=str(source_path),
                wrapper_source=source.decode('utf-8'),
                note='Separate immutable provenance record; engine manifest and existing run identities remain unchanged.')


def freeze_with_source(original_prepare, dataset, out):
    provenance = out / PROVENANCE_NAME
    # A new wrapper may finish a prior prepare-only run, but cannot retroactively
    # claim that its code executed previously logged inference requests.
    if not provenance.exists() and any((out / name).exists()
                                       for name in ('requests.jsonl', 'responses.jsonl')):
        raise ValueError('Existing inference log lacks search-wrapper provenance; use a new output directory')
    cases, identity = original_prepare(dataset, out)
    record = source_record(identity)
    if provenance.exists():
        if json.loads(provenance.read_text()) != record:
            raise ValueError('Search wrapper source or binding changed; use a new output directory')
    else:
        engine.write_exclusive(provenance, record)
    return cases, identity


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--phase', choices=('prepare', 'screen', 'followup'), required=True)
    parser.add_argument('--dataset', type=Path, required=True,
                        help='Explicit frozen candidate batch; no implicit legacy dataset')
    parser.add_argument('--out', type=Path, required=True,
                        help='New batch output directory; never the original pilot directory')
    parser.add_argument('--selection', type=Path)
    args = parser.parse_args(argv)
    out = args.out.resolve()
    if out == LEGACY_OUTPUT or LEGACY_OUTPUT in out.parents:
        parser.error('The original pilot output is preserved; choose a separate batch directory')
    if args.phase == 'followup' and args.selection is None:
        parser.error('--selection is required for followup')

    forwarded = ['--phase', args.phase, '--dataset', str(args.dataset), '--out', str(out)]
    if args.selection is not None:
        forwarded.extend(['--selection', str(args.selection)])
    original_protocol, original_prepare = engine.PROTOCOL, engine.prepare
    engine.PROTOCOL = PROTOCOL
    engine.prepare = lambda dataset, target: freeze_with_source(original_prepare, dataset, target)
    try:
        engine.main(forwarded)
    finally:
        # Keep callers that import this wrapper from inheriting patched state.
        engine.PROTOCOL, engine.prepare = original_protocol, original_prepare


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        print(f'Search batch stopped: {exc}', file=sys.stderr)
        sys.exit(1)
