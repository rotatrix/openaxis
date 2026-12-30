"""Author CLI for metadata validation, packaging and local worker operations."""
import argparse
import json
from pathlib import Path

from ._cli_runner import run
from .manifest import read
from .packages import build, extract, inspect


def main():
    parser = argparse.ArgumentParser(prog='rotatrix-integration')
    commands = parser.add_subparsers(dest='command', required=True)
    validate = commands.add_parser('validate')
    validate.add_argument('path', type=Path)
    package = commands.add_parser('build')
    package.add_argument('root', type=Path)
    package.add_argument('output', type=Path)
    package.add_argument('--include', action='append', default=[])
    package.add_argument('--version', help='Override the package version; prepare component metadata to match.')
    unpack = commands.add_parser('unpack')
    unpack.add_argument('archive', type=Path)
    unpack.add_argument('destination', type=Path)
    operation = commands.add_parser('run')
    operation.add_argument('root', type=Path)
    operation.add_argument('operation', choices=['scan', 'install', 'uninstall', 'install_dev', 'add_target'])
    operation.add_argument('--app-version', required=True)
    operation.add_argument('--target-key')
    operation.add_argument('--confirmed-effect')
    operation.add_argument('--development', action='store_true')
    operation.add_argument('--package-hash', help='SHA-256 of the ZIP used to prepare this extracted package.')
    operation.add_argument('--input')
    operation.add_argument('--manual-reference', action='append', default=[])
    args = parser.parse_args()
    if args.command == 'validate':
        print(json.dumps(read(args.path) if args.path.is_dir() else inspect(args.path), indent=2))
    elif args.command == 'build':
        print(build(args.root, args.output, args.include, version=args.version))
    elif args.command == 'unpack':
        extract(args.archive, args.destination)
        print(args.destination)
    else:
        result = run(args.root, args.operation, app_version=args.app_version, development=args.development,
                     package_hash=args.package_hash,
                     target_key=args.target_key, confirmed_effect=args.confirmed_effect,
                     input=args.input, manual_references=args.manual_reference)
        print(json.dumps(result, indent=2))
        if not result['ok']:
            raise SystemExit(1)


if __name__ == '__main__':
    main()
