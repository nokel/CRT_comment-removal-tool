#!/usr/bin/env python3
"""crt: verified, reversible Rust, C and C++ comment removal."""
import argparse
import json
from pathlib import Path
import sys
sys.dont_write_bytecode = True
from policy import OPTIONS, generation_policy

EXT = {'.rs': 'rust', '.c': 'c', '.h': 'c', '.C': 'cpp', '.cc': 'cpp', '.cpp': 'cpp',
       '.cxx': 'cpp', '.hpp': 'cpp', '.hh': 'cpp', '.hxx': 'cpp'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    subs = p.add_subparsers(dest='command', required=True)
    subs.add_parser('mcp', help='Run the stdio MCP server')
    pre = subs.add_parser('policy', help='Get instructions before drafting code')
    pre.add_argument('--allow', action='append', choices=OPTIONS, default=[])
    web = subs.add_parser('web', help='Launch the local browser editor')
    web.add_argument('--port', type=int, default=0, help='Optional loopback port')
    web.add_argument('--no-browser', action='store_true')
    for action in ('detect', 'remove', 'restore'):
        sub = subs.add_parser(action)
        sub.add_argument('input', nargs='?', default='-', help='Source file, or - for stdin')
        if action != 'restore':
            sub.add_argument('-l', '--language', choices=('c', 'cpp', 'rust'))
            sub.add_argument('--allow', action='append', choices=OPTIONS, default=[])
            sub.add_argument('--keep-docs', action='store_false', dest='remove_docs', help='Preserve Rust doc comments')
        if action != 'detect':
            sub.add_argument('-o', '--output', type=Path, help='New output file, default stdout')
            sub.add_argument('--undo', type=Path, required=action == 'restore',
                             help='Undo JSON to create on removal or read on restore')
    args = p.parse_args()
    if args.command == 'policy':
        print(generation_policy(args.allow))
        return 0
    if args.command == 'mcp':
        from server import serve
        serve()
        return 0
    if args.command == 'web':
        from editor import serve
        serve(args.no_browser, args.port)
        return 0
    from engine import LIMIT, process, restore
    if args.input == '-':
        data = sys.stdin.buffer.read(LIMIT + 1)
    else:
        with open(args.input, 'rb') as f:
            data = f.read(LIMIT + 1)
    if len(data) > LIMIT:
        p.error('Input exceeds 2 MiB.')
    code = data.decode('utf-8')
    exit_code = 0
    if args.command == 'restore':
        output = restore(code, json.loads(args.undo.read_bytes()))
    else:
        language = args.language or EXT.get(Path(args.input).suffix)
        if not language:
            p.error('Specify -l rust, -l c or -l cpp.')
        result = process(code, language, remove_docs=args.remove_docs, allow=args.allow, detect_only=args.command == 'detect')
        exit_code = 2 if result['status'] == 'rolled_back' else 0
        if args.command == 'detect':
            print(json.dumps(result, indent=2))
            return exit_code
        output = result['code']
        print(f"{result['status']}: removed {result['removed']} of {len(result['comments'])} comments.",
              *result['warnings'], file=sys.stderr)
        if args.undo and result['undo']:
            if args.output and (args.output.exists() or args.output.resolve() == args.undo.resolve()):
                p.error('Output must be a new file, separate from the undo record.')
            with args.undo.open('x', encoding='utf-8') as f:
                json.dump(result['undo'], f)
    if args.output:
        with args.output.open('xb') as f:
            f.write(output.encode())
    else:
        sys.stdout.buffer.write(output.encode())
    return exit_code


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError) as exc:
        sys.exit(f'crt: {exc}')
