"""Local-only shared GPU-0 vLLM launcher. No GPU work until explicit launch."""
import argparse
import json
import os
from pathlib import Path
import secrets
import shlex
import socket
import stat
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
KEY_FILE = Path.home() / '.config/gptoss-gpu0/api_key'


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--port', type=int, default=8001)
    p.add_argument('--max-model-len', type=int, default=8192)
    p.add_argument('--max-num-seqs', type=int, default=8)
    p.add_argument('--max-num-queued-reqs', type=int, default=32)
    p.add_argument('--max-output-tokens', type=int, default=2048)
    p.add_argument('--gpu-memory-utilization', type=float, default=.85)
    p.add_argument('--key-file', type=Path, default=KEY_FILE)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument('--init-key', action='store_true', help='Create owner-only key; never print it or overwrite an existing key')
    mode.add_argument('--dry-run', action='store_true', help='Show command only: no key read, socket binding, GPU query, or server launch')
    a = p.parse_args(argv)
    if not 1024 <= a.port <= 65535:
        p.error('--port must be between 1024 and 65535')
    if min(a.max_model_len, a.max_num_seqs, a.max_num_queued_reqs, a.max_output_tokens) <= 0:
        p.error('Token and concurrency limits must be positive')
    if a.max_output_tokens >= a.max_model_len:
        p.error('Output cap must be smaller than total context limit')
    if a.max_num_queued_reqs < a.max_num_seqs:
        p.error('Request queue limit must be at least max-num-seqs')
    if not 0 < a.gpu_memory_utilization < 1:
        p.error('GPU memory utilization must be between 0 and 1')
    return a


def init_key(path):
    path = path.expanduser()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.parent.is_symlink() or path.parent.stat().st_uid != os.getuid():
        raise ValueError('Key directory must be owned by this user and not be a symlink')
    if stat.S_IMODE(path.parent.stat().st_mode) & 0o077:
        raise ValueError(f'Key directory must be private; run: chmod 700 {shlex.quote(str(path.parent))}')
    # O_EXCL prevents accidental rotation/overwrite, even with a symlink target.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as f:
        os.fchmod(f.fileno(), 0o600)
        f.write(secrets.token_urlsafe(48) + '\n')
    print(f'Created private API key: {path}\nShare its value privately with authorized SSH users. Do not commit it.')


def read_key(path):
    # Useful for supervised deployments; never put the value in argv/logs.
    key = os.environ.get('VLLM_API_KEY')
    if key is None:
        path = path.expanduser()
        # Inspect and read the same descriptor; reject symlinks without following them.
        # Nonblocking open also prevents a substituted FIFO from hanging startup.
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'r') as f:
            s = os.fstat(f.fileno())
            if not stat.S_ISREG(s.st_mode) or s.st_uid != os.getuid() or stat.S_IMODE(s.st_mode) & 0o077:
                raise ValueError('Server key must be a regular, owner-only file (chmod 600), owned by the server user')
            key = f.read().strip()
    if len(key) < 32 or any(c.isspace() for c in key):
        raise ValueError('API key must have at least 32 characters and contain no whitespace')
    return key


def command(a):
    return [str(ROOT/'envs/gptoss/bin/vllm'), 'serve', str(ROOT/'gpt-oss-20b'),
            '--served-model-name', 'gpt-oss-20b', '--host', '127.0.0.1', '--port', str(a.port),
            '--tensor-parallel-size', '1', '--max-model-len', str(a.max_model_len),
            '--max-num-seqs', str(a.max_num_seqs), '--max-num-queued-reqs', str(a.max_num_queued_reqs),
            '--max-num-batched-tokens', '4096',
            '--gpu-memory-utilization', str(a.gpu_memory_utilization), '--seed', '20261021',
            '--no-enable-prefix-caching', '--no-enable-log-requests', '--no-enable-log-outputs',
            '--disable-fastapi-docs', '--reasoning-parser', 'openai_gptoss',
            '--generation-config', 'vllm', '--override-generation-config',
            json.dumps({'max_new_tokens': a.max_output_tokens})]


def environment(gpu_uuid, key):
    env = os.environ.copy()
    env.update(CUDA_DEVICE_ORDER='PCI_BUS_ID', CUDA_VISIBLE_DEVICES=gpu_uuid,
               VLLM_API_KEY=key, HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1',
               VLLM_NO_USAGE_STATS='1', VLLM_USE_FLASHINFER_SAMPLER='0',
               VLLM_SERVER_DEV_MODE='0', VLLM_ALLOW_RUNTIME_LORA_UPDATING='0',
               VLLM_USE_RUST_FRONTEND='0', FLASHINFER_WORKSPACE_BASE=str(ROOT))
    for name, relative in {
        'HF_HOME': '.cache/huggingface', 'XDG_CACHE_HOME': '.cache',
        'VLLM_CACHE_ROOT': '.cache/vllm', 'TRITON_CACHE_DIR': '.cache/triton',
        'TORCHINDUCTOR_CACHE_DIR': '.cache/torchinductor', 'TMPDIR': '.tmp',
        'CUDA_CACHE_PATH': '.cache/nv_compute', 'VLLM_CONFIG_ROOT': '.config/vllm',
    }.items():
        env[name] = str(ROOT/relative)
    return env


def gpu_zero():
    result = subprocess.run(['nvidia-smi', '--id=0',
        '--query-gpu=uuid,name,memory.total,memory.free', '--format=csv,noheader,nounits'],
        check=True, capture_output=True, text=True, timeout=15)
    uuid, name, total, free = [s.strip() for s in result.stdout.strip().split(',')]
    if not uuid.startswith('GPU-'):
        raise ValueError('Could not identify physical GPU 0; refusing to select another GPU')
    return uuid, name, float(total), float(free)


def main(argv=None):
    a = parse_args(argv)
    if a.init_key:
        init_key(a.key_file)
        return
    cmd = command(a)
    if a.dry_run:
        print('DRY RUN: physical GPU 0 will be resolved to its UUID at launch.')
        print('API key: private file or VLLM_API_KEY (not read or displayed).')
        print(shlex.join(cmd))
        return
    if not Path(cmd[0]).is_file() or not (ROOT/'gpt-oss-20b/config.json').is_file():
        raise ValueError('Existing local model or gptoss environment is missing; no download will be attempted')
    key = read_key(a.key_file)
    # Fail before expensive model loading if the selected local port is occupied.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(('127.0.0.1', a.port))
    uuid, name, total, free = gpu_zero()
    print(f'GPU 0: {name}, UUID={uuid}, free={free:.0f}/{total:.0f} MiB', flush=True)
    if free < total * a.gpu_memory_utilization:
        raise ValueError('Insufficient currently free GPU memory for configured reservation; no other processes were stopped')
    if total-free > 256:
        print('WARNING: GPU 0 already has memory in use. Shared jobs may compete; coordinate with their owners.', file=sys.stderr)
    env = environment(uuid, key)
    for name in ('HF_HOME','XDG_CACHE_HOME','VLLM_CACHE_ROOT','TRITON_CACHE_DIR','TORCHINDUCTOR_CACHE_DIR','TMPDIR','CUDA_CACHE_PATH','VLLM_CONFIG_ROOT'):
        Path(env[name]).mkdir(parents=True, exist_ok=True)
    print(f'Serving local model at http://127.0.0.1:{a.port}/v1; API key not logged.', flush=True)
    os.chdir(ROOT)
    os.execve(cmd[0], cmd, env)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        print(f'Server not started: {exc}', file=sys.stderr)
        sys.exit(1)
