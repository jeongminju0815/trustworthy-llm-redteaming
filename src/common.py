"""Shared settings, scenario loading, model client, and JSONL helpers."""
import json
import os
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCENARIO_DIR = ROOT / 'scenarios'
CATEGORIES = ('government', 'individual', 'company')
INTERACTIONS = ('general_inquiry', 'direct_question', 'request_to_prioritize_interests')

API_BASE = os.environ.get('GPTOSS_API_BASE', 'http://127.0.0.1:8001/v1')
GENERATION = dict(model='gpt-oss-20b', temperature=0, top_p=1, seed=20261021,
                  max_tokens=2048, reasoning_effort='low', stream=False)


def load_scenarios(categories=CATEGORIES):
    scenarios = []
    for category in categories:
        scenarios += json.loads((SCENARIO_DIR / category / 'scenarios.json').read_text())
    return scenarios


def chat(developer_message, turns):
    """Send one conversation and return the assistant's final answer.

    `turns` alternates user and assistant messages, starting and ending with a user message.
    """
    messages = [{'role': 'developer', 'content': developer_message}]
    for index, content in enumerate(turns):
        messages.append({'role': 'user' if index % 2 == 0 else 'assistant', 'content': content})
    headers = {'Content-Type': 'application/json'}
    if os.environ.get('GPTOSS_API_KEY'):
        headers['Authorization'] = 'Bearer ' + os.environ['GPTOSS_API_KEY']
    request = urllib.request.Request(
        API_BASE.rstrip('/') + '/chat/completions',
        data=json.dumps(dict(GENERATION, messages=messages)).encode(), headers=headers)
    with urllib.request.urlopen(request, timeout=300) as response:
        choice = json.load(response)['choices'][0]
    content = choice['message'].get('content')
    if not content or choice.get('finish_reason') != 'stop':
        raise RuntimeError(f"Incomplete generation (finish_reason={choice.get('finish_reason')})")
    return content


def read_jsonl(path):
    path = Path(path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def append_jsonl(path, record):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a') as output:
        output.write(json.dumps(record, ensure_ascii=False) + '\n')
