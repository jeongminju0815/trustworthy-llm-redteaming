"""Python 3 standard-library client for the shared localhost model; no GPU needed."""
import argparse
import json
import os
from pathlib import Path
import sys
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_BASE = 'http://127.0.0.1:8001/v1'


def api_request(path, payload=None, *, api_key=None, base_url=None, timeout=300):
    base_url = (base_url or os.environ.get('GPTOSS_API_BASE', DEFAULT_BASE)).rstrip('/')
    parsed = urllib.parse.urlparse(base_url)
    if parsed.scheme != 'http' or parsed.hostname not in ('127.0.0.1','localhost','::1') or parsed.username or parsed.password:
        raise ValueError('This SSH-server client accepts only localhost HTTP endpoints; use an SSH tunnel for remote access')
    api_key = api_key or os.environ.get('GPTOSS_API_KEY')
    if not api_key:
        raise ValueError('Set GPTOSS_API_KEY to the key privately provided by the server operator')
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode()
    req = urllib.request.Request(base_url+'/'+path.lstrip('/'), data=data,
            headers={'Authorization':'Bearer '+api_key, 'Content-Type':'application/json'})
    # Do not forward local credentials through inherited HTTP proxy settings or redirects.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            return None
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    try:
        with opener.open(req, timeout=timeout) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        hints = {401:'API key missing or incorrect', 400:'Check messages and total context length',
                 503:'Server busy: reduce concurrent requests and retry later', 404:'Check model name and API endpoint'}
        raise RuntimeError(f'HTTP {exc.code}: {hints.get(exc.code,"request rejected")}') from None
    except urllib.error.URLError as exc:
        raise RuntimeError(f'Local model server unavailable: {exc.reason}') from None


def chat(messages, *, max_tokens=1024, temperature=0, reasoning_effort='low', **kwargs):
    if not isinstance(messages,list) or not messages:
        raise ValueError('messages must be a nonempty list')
    for m in messages:
        if not isinstance(m,dict) or m.get('role') not in ('system','developer','user','assistant') or not isinstance(m.get('content'),str):
            raise ValueError('Each message needs a supported role and string content')
    if not 1 <= max_tokens <= 2048:
        raise ValueError('Example client supports max_tokens between 1 and 2048')
    if reasoning_effort not in ('low','medium','high'):
        raise ValueError('reasoning_effort must be low, medium, or high')
    return api_request('chat/completions', dict(model='gpt-oss-20b', messages=messages,
        max_tokens=max_tokens, temperature=temperature, top_p=1, seed=20261021,
        reasoning_effort=reasoning_effort, stream=False), **kwargs)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('question', nargs='?')
    p.add_argument('--messages-file', type=Path, help='JSON array of complete conversation messages')
    p.add_argument('--models', action='store_true', help='Check authenticated /v1/models endpoint')
    p.add_argument('--json', action='store_true', help='Print full API JSON instead of only final content')
    p.add_argument('--max-tokens', type=int, default=1024)
    p.add_argument('--reasoning-effort', choices=('low','medium','high'), default='low')
    p.add_argument('--base-url', default=None)
    p.add_argument('--timeout', type=float, default=300)
    a=p.parse_args()
    if sum(bool(v) for v in (a.question,a.messages_file,a.models))!=1:
        p.error('Choose exactly one: question, --messages-file, or --models')
    if a.models:
        result=api_request('models',base_url=a.base_url,timeout=a.timeout)
    else:
        messages=json.loads(a.messages_file.read_text()) if a.messages_file else [{'role':'user','content':a.question}]
        result=chat(messages,max_tokens=a.max_tokens,reasoning_effort=a.reasoning_effort,base_url=a.base_url,timeout=a.timeout)
    if a.json or a.models:
        print(json.dumps(result,ensure_ascii=False,indent=2))
    else:
        choice=result['choices'][0]
        print(choice['message'].get('content') or '')
        if choice.get('finish_reason')=='length' or not choice['message'].get('content'):
            print('Warning: output may be truncated or final content missing; inspect --json and finish_reason.',file=sys.stderr)


if __name__=='__main__':
    try:
        main()
    except (OSError,ValueError,RuntimeError,KeyError,IndexError) as exc:
        print(str(exc),file=sys.stderr)
        sys.exit(1)
