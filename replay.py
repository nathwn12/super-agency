"""Repeat an explicitly approved local check against frozen inputs."""
from pathlib import Path
from hashlib import sha256
from contextlib import ExitStack
import os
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
    paths = [root / name for name in inputs]
    with ExitStack() as stack:
        if os.name == 'nt':
            # Permit readers but deny writes and replacement for the entire check.
            import _winapi
            for path in paths:
                handle = _winapi.CreateFile(str(path), 0x80000000, 1, 0, 3, 0x80, 0)
                stack.callback(_winapi.CloseHandle, handle)

        def stamps():
            return [(st.st_dev, st.st_ino, st.st_ctime_ns, st.st_mtime_ns)
                    for st in (p.stat() for p in paths)]

        before = stamps()
        if snapshot(root, contract) != digest:
            raise ValueError('inputs changed before check')
        try:
            result = subprocess.run(command, cwd=root, stdin=subprocess.DEVNULL,
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    timeout=timeout, shell=False)
            output, exit_code = result.stdout, result.returncode
        except subprocess.TimeoutExpired as error:
            output, exit_code = error.output or b'', None
        if before != stamps() or digest != snapshot(root, contract):
            raise ValueError('inputs changed during check')
    record = dict(digest=digest, passed=exit_code == 0, exit=exit_code,
                  timed_out=exit_code is None, output_sha256=sha256(output).hexdigest())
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
