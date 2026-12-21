"""Repeat an explicitly approved local check against frozen inputs."""
from pathlib import Path
from hashlib import sha256
import argparse
import json
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from proof import snapshot


def replay(root, inputs, command, expected=None, timeout=120):
    if not command or not inputs or timeout <= 0:
        raise ValueError('provide inputs, command and positive timeout')
    contract = {'check': {'files': inputs, 'check': json.dumps(command)}}
    digest = snapshot(root, contract)
    if expected is not None and digest != expected:
        raise ValueError('stale inputs or different command')
    result = subprocess.run(command, cwd=root, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            timeout=timeout, shell=False)
    if digest != snapshot(root, contract):
        raise ValueError('inputs changed during check')
    record = dict(digest=digest, passed=result.returncode == 0, exit=result.returncode,
                  output_sha256=sha256(result.stdout).hexdigest())
    return record


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', action='append', required=True)
    parser.add_argument('--expected')
    parser.add_argument('--timeout', type=int, default=120)
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    if args.command[:1] != ['--']:
        parser.error('provide -- then an explicitly approved, bounded check')
    try:
        receipt = replay(Path.cwd(), args.input, args.command[1:], args.expected, args.timeout)
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        sys.exit('check rejected: '+str(exc))
    print(json.dumps(receipt))
    sys.exit(0 if receipt['passed'] else 1)
