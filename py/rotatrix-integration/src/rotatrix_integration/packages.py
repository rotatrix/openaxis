"""Build and inspect self-contained archives without executing their manager."""
from __future__ import annotations

import json
import shutil
import stat
import tempfile
import zipfile
from importlib.metadata import distribution
from pathlib import Path, PurePosixPath

from . import __version__
from .manifest import read, validate
from . import help as help_content, ui

MAX_FILES = 20000
MAX_BYTES = 1024 * 1024 * 1024
RESERVED = {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}


def archive_entries(archive):
    entries, seen, total = [], set(), 0
    for info in archive.infolist():
        path = PurePosixPath(info.filename)
        if (path.is_absolute() or not path.parts or '\\' in info.filename or
                any(v in ('.', '..') or v.rstrip(' .') != v or ':' in v or
                    v.split('.')[0].upper() in RESERVED for v in path.parts)):
            raise ValueError('Unsafe package path')
        # Check raw spelling too: PurePath normalizes dot and empty segments.
        if any(v in ('', '.', '..') for v in info.filename.rstrip('/').split('/')):
            raise ValueError('Unsafe package path')
        key = str(path).casefold()
        if key in seen:
            raise ValueError('Duplicate package path')
        seen.add(key)
        mode = info.external_attr >> 16
        if stat.S_ISLNK(mode) or (stat.S_IFMT(mode) not in (0, stat.S_IFREG, stat.S_IFDIR)):
            raise ValueError('Package contains a link or special file')
        total += info.file_size
        if total > MAX_BYTES or len(seen) > MAX_FILES or info.flag_bits & 1:
            raise ValueError('Package exceeds limits or is encrypted')
        entries.append(info)
    files = {str(PurePosixPath(i.filename)).casefold() for i in entries if not i.is_dir()}
    for filename in files:
        if any(str(parent).casefold() in files for parent in PurePosixPath(filename).parents if str(parent) != '.'):
            raise ValueError('Conflicting package paths')
    return entries


def inspect(path):
    with zipfile.ZipFile(path) as archive:
        entries = archive_entries(archive)
        names = {i.filename: i for i in entries}
        if 'manifest.json' not in names or 'manager/main.py' not in names:
            raise ValueError('Missing package entry points')
        if names['manifest.json'].file_size > 65536:
            raise ValueError('Manifest too large')
        manifest = validate(json.loads(archive.read('manifest.json')))
        for name, limit, validate_content in (
            ('help.md', help_content.MAX_BYTES, help_content.parse),
            ('ui.json', 65536, lambda text: ui.validate(json.loads(text))),
        ):
            if name in names:
                if names[name].file_size > limit:
                    raise ValueError(f'{name} exceeds size limit')
                validate_content(archive.read(name).decode('utf-8'))
        return manifest


def extract(path, destination):
    inspect(path)
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    try:
        with zipfile.ZipFile(path) as archive:
            for info in archive_entries(archive):
                out = destination.joinpath(*PurePosixPath(info.filename).parts)
                if info.is_dir():
                    out.mkdir(parents=True, exist_ok=True)
                else:
                    out.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(info) as source, out.open('xb') as target:
                        shutil.copyfileobj(source, target)
                    # Native executables retain executable permissions on Unix.
                    out.chmod(0o755 if (info.external_attr >> 16) & 0o111 else 0o644)
    except BaseException:
        shutil.rmtree(destination)
        raise


def build(root, output, includes=(), *, version=None, prepare=None):
    root, output = Path(root).resolve(), Path(output).resolve()
    manifest = dict(read(root), kit_version=__version__)
    if version is not None:
        from .manifest import SemVer
        SemVer(version)
        manifest['version'] = version
    help_content.read(root)
    ui.read(root)
    with tempfile.TemporaryDirectory() as temporary:
        stage = Path(temporary) / 'package'
        stage.mkdir()
        names = dict.fromkeys(('manager', *(name for name in ('help.md', 'ui.json') if (root / name).is_file()), *includes))
        for name in names:
            relative = PurePosixPath(name)
            if (relative.is_absolute() or not relative.parts or '\\' in name or ':' in name or
                    any(part in ('', '.', '..') for part in name.split('/'))):
                raise ValueError('Include paths must be package-relative')
            src, dst = root / name, stage / name
            if src.is_dir():
                shutil.copytree(src, dst, ignore=shutil.ignore_patterns('__pycache__', '*.pyc', '.git'))
            else:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
        if prepare is not None:
            prepare(stage, manifest['version'])
        # Pin the worker and helpers with the package. Runtime installs need no pip.
        vendor = stage / 'manager' / '_vendor'
        vendor.mkdir(exist_ok=True)
        import packaging
        for module in (Path(__file__).parent, Path(packaging.__file__).parent):
            if (vendor / module.name).exists():
                shutil.rmtree(vendor / module.name)
            shutil.copytree(module, vendor / module.name, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        for name in ('rotatrix-integration', 'packaging'):
            dist = distribution(name)
            notices = vendor / '_licenses' / name
            notices.mkdir(parents=True, exist_ok=True)
            for entry in dist.files or ():
                if '.dist-info/licenses/' in str(entry):
                    shutil.copy2(dist.locate_file(entry), notices / entry.name)
            # Editable source checkouts may predate regenerated wheel metadata.
            if name == 'rotatrix-integration':
                for filename in ('LICENSE', 'LEGAL.md'):
                    source = Path(__file__).parents[2] / filename
                    if source.is_file():
                        shutil.copy2(source, notices / filename)
        (stage / 'manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
        output.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(output, 'x', zipfile.ZIP_DEFLATED) as archive:
            for item in sorted(stage.rglob('*')):
                if item.is_file():
                    archive.write(item, item.relative_to(stage).as_posix())
    inspect(output)
    return output


def assemble(root, payload, *, version=None, prepare=None, manifest_updates=None):
    """Package built payload with author code; atomically replace local dist output.

    prepare(stage, version) stamps application-specific metadata in the staged
    payload. Source files and build output remain unchanged. Publication and app
    bundling are separate operations.
    """
    root, payload = Path(root).resolve(), Path(payload).resolve(strict=True)
    manifest = dict(read(root), **(manifest_updates or {}))
    with tempfile.TemporaryDirectory(prefix='integration-package-') as temporary:
        stage = Path(temporary)
        (stage / 'manifest.json').write_text(json.dumps(manifest), encoding='utf-8')
        for name in ('manager', 'help.md', 'ui.json'):
            if (root / name).is_dir():
                shutil.copytree(root / name, stage / name)
            elif (root / name).is_file():
                shutil.copy2(root / name, stage / name)
        read(stage)
        shutil.copytree(payload, stage / 'payload')
        selected = version or manifest['version']
        from .manifest import SemVer
        SemVer(selected)
        filename = f"{manifest['id'].rsplit('.', 1)[-1]}-{selected}-{manifest['variant']}.rotatrix.zip"
        output = root / 'dist' / filename
        output.parent.mkdir(parents=True, exist_ok=True)
        # Keep the existing artifact until its replacement passes validation.
        with tempfile.TemporaryDirectory(dir=output.parent) as pending:
            built = build(stage, Path(pending) / filename, ['payload'], version=selected, prepare=prepare)
            built.replace(output)
    return output
