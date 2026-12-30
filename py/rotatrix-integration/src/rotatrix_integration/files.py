"""Small filesystem helpers shared by first-party and external managers."""
from pathlib import Path
import os
import shutil
import tempfile
import uuid


def remove_entry(path):
    path = Path(path)
    if path.is_symlink() or (hasattr(path, 'is_junction') and path.is_junction()):
        if path.is_symlink():
            path.unlink()
        else:
            os.rmdir(path)
    elif path.exists():
        shutil.rmtree(path)


def replace_directory(source, destination, *, link=False):
    """Prepare before replacing; retain a recoverable backup if restoration fails."""
    source, destination = Path(source).resolve(strict=True), Path(destination)
    if (destination.resolve() == source
            and not destination.is_symlink() and not destination.is_junction()):
        raise ValueError('Source and destination must differ')
    destination.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix='.rotatrix-stage-', dir=destination.parent))
    prepared = stage / 'component'
    backup = destination.with_name('.rotatrix-backup-' + uuid.uuid4().hex)
    moved = False
    try:
        if link:
            prepared.symlink_to(source, target_is_directory=True)
        else:
            shutil.copytree(source, prepared)
        if destination.exists() or destination.is_symlink():
            destination.rename(backup)
            moved = True
        try:
            prepared.rename(destination)
        except BaseException:
            if moved:
                backup.rename(destination)
            raise
        if moved:
            remove_entry(backup)
    finally:
        remove_entry(stage)
