"""Record the package that supplied a regular application installation."""
import json
import re
from pathlib import Path

from .manifest import read

STAMP_NAME = '.rotatrix-installation.json'


def read_package_hash(folder: Path) -> str | None:
    """Read a stamp from the installed component directory; legacy copies return None."""
    try:
        value = json.loads((folder / STAMP_NAME).read_text(encoding='utf-8'))
        value = value.get('package_hash') if isinstance(value, dict) else None
        return value if isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) else None
    except (OSError, ValueError):
        return None


def write_installation_stamp(folder: Path, context) -> None:
    """Call after copying a component successfully. Do not stamp development links."""
    manifest = read(context.package_root)
    stamp = dict(id=manifest['id'], version=manifest['version'], package_hash=context.package_hash)
    (folder / STAMP_NAME).write_text(json.dumps(stamp) + '\n', encoding='utf-8')
