"""Metadata validation never imports integration code."""
from __future__ import annotations

import json
import platform
import re
import sys
from functools import total_ordering
from pathlib import Path, PurePosixPath

from packaging.specifiers import SpecifierSet
from packaging.version import Version

TOKEN = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]*\Z")
SEMVER = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?(?:\+([0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*))?\Z")


@total_ordering
class SemVer:
    def __init__(self, text):
        m = SEMVER.fullmatch(text)
        if not m:
            raise ValueError(f"Invalid SemVer: {text}")
        self.release = tuple(int(v) for v in m.group(1, 2, 3))
        self.pre = tuple(m[4].split('.')) if m[4] else ()
        if any(v.isdigit() and len(v) > 1 and v[0] == '0' for v in self.pre):
            raise ValueError("Leading zero in prerelease")

    def __eq__(self, other):
        return self.release == other.release and self.pre == other.pre

    def __lt__(self, other):
        if self.release != other.release:
            return self.release < other.release
        if not self.pre or not other.pre:
            return bool(self.pre) and not other.pre
        for a, b in zip(self.pre, other.pre):
            if a == b:
                continue
            if a.isdigit() and b.isdigit():
                return int(a) < int(b)
            if a.isdigit() != b.isdigit():
                return a.isdigit()
            return a < b
        return len(self.pre) < len(other.pre)


def semver_range(text, version=None):
    clauses = text.split()
    if not clauses:
        raise ValueError("Empty version range")
    for clause in clauses:
        m = re.fullmatch(r'(>=|<=|>|<|=)?(.+)', clause)
        op, bound = m[1] or '=', SemVer(m[2])
        if version is not None:
            actual = SemVer(version)
            valid = {'>=': actual >= bound, '<=': actual <= bound,
                     '>': actual > bound, '<': actual < bound, '=': actual == bound}[op]
            if not valid:
                return False
    return True


def platform_id():
    arch = platform.machine().lower()
    arch = {'amd64': 'x86_64', 'aarch64': 'arm64'}.get(arch, arch)
    system = {'win32': 'win', 'darwin': 'macos', 'linux': 'linux'}[sys.platform]
    if system == 'linux' and arch == 'arm64':
        arch = 'aarch64'
    return f'{system}-{arch}'


def package_path(value):
    if (not isinstance(value, str) or not value or PurePosixPath(value).is_absolute()
            or '\\' in value or ':' in value or any(part in ('', '.', '..') for part in value.split('/'))):
        raise ValueError('Content paths must stay inside the package')
    return value


def validate(data):
    required = {'schema_version', 'id', 'name', 'publisher', 'version', 'variant',
                'supported_platforms', 'manager_api', 'requires_rotatrix',
                'requires_python', 'application_support', 'kit_version'}
    if not isinstance(data, dict) or set(data) != required:
        raise ValueError("Manifest fields do not match schema 1")
    for field in required - {'schema_version', 'manager_api', 'supported_platforms'}:
        if not isinstance(data[field], str) or not data[field].strip():
            raise ValueError(f"Invalid manifest {field}")
    if type(data['schema_version']) is not int or data['schema_version'] != 1:
        raise ValueError("Unsupported manifest schema")
    if type(data['manager_api']) is not int or data['manager_api'] != 1:
        raise ValueError("Unsupported manager API")
    for field in ('id', 'variant'):
        if not TOKEN.fullmatch(data[field]) or data[field] in ('.', '..'):
            raise ValueError(f"Invalid {field}")
    for field in ('id', 'version', 'variant'):
        if len(data[field]) > 128:
            raise ValueError(f'Manifest {field} exceeds 128 characters')
    SemVer(data['version'])
    semver_range(data['requires_rotatrix'])
    SpecifierSet(','.join(data['requires_python'].split()))
    platforms = data['supported_platforms']
    if (not isinstance(platforms, list) or not platforms or
            any(not isinstance(v, str) or not TOKEN.fullmatch(v) for v in platforms) or
            len(set(platforms)) != len(platforms)):
        raise ValueError("Invalid supported platforms")
    return data


def read(root):
    path = Path(root) / 'manifest.json'
    if path.stat().st_size > 65536:
        raise ValueError("Manifest too large")
    data = validate(json.loads(path.read_text(encoding='utf-8')))
    if not (Path(root) / 'manager' / 'main.py').is_file():
        raise ValueError("Missing manager/main.py")
    return data


def check_compatibility(data, app_version):
    if platform_id() not in data['supported_platforms']:
        raise ValueError("Package does not support this platform")
    if not semver_range(data['requires_rotatrix'], app_version):
        raise ValueError("Package requires a different Rotatrix version")
    if Version(platform.python_version()) not in SpecifierSet(','.join(data['requires_python'].split())):
        raise ValueError("Package requires a different worker Python version")


def installed_semver(value):
    # Earlier first-party releases used the app's PEP 440 version plus Git hash.
    legacy = re.fullmatch(r'(\d+\.\d+\.\d+)(?:(a|b|rc)(\d+))?-([0-9a-f]{7,40})', value)
    if legacy:
        base, stage, number, commit = legacy.groups()
        suffix = '-' + {'a': 'alpha', 'b': 'beta', 'rc': 'rc'}[stage] + '.' + number if stage else ''
        value = base + suffix + '+' + commit
    return SemVer(value)


def install_effect(target, package_version, package_hash=None):
    if target.installation == 'absent':
        return 'install'
    if target.installation == 'development':
        return 'replace_dev_link'
    if target.installation != 'installed' or not target.installed_version:
        return 'unknown'
    try:
        old, new = installed_semver(target.installed_version), SemVer(package_version)
    except ValueError:
        return 'unknown'
    repair = target.needs_reinstall or (package_hash is not None and target.installed_package_hash != package_hash)
    return ('repair' if repair else 'reinstall') if old == new else 'upgrade' if old < new else 'downgrade'
