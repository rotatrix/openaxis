"""Exercise an installed kit without importing anything from the checkout."""
import importlib.metadata
import json
from pathlib import Path
import sys
import tempfile

import rotatrix_integration
from rotatrix_integration._cli_runner import run
from rotatrix_integration.manifest import platform_id
from rotatrix_integration.packages import build, extract, inspect


assert Path(rotatrix_integration.__file__).is_relative_to(Path(sys.prefix))
assert importlib.metadata.version('rotatrix-integration') == sys.argv[1]
assert rotatrix_integration.__version__ == sys.argv[1]

with tempfile.TemporaryDirectory() as temporary:
    root = Path(temporary)
    source = root / 'source'
    (source / 'manager').mkdir(parents=True)
    (source / 'manifest.json').write_text(json.dumps(dict(
        schema_version=1, id='example.probe', name='Probe', publisher='Example',
        version='1.0.0', variant='portable', supported_platforms=[platform_id()],
        manager_api=1, requires_rotatrix='>=1.7.0', requires_python='>=3.12',
        application_support='Packaging probe', kit_version=sys.argv[1],
    )), encoding='utf-8')
    (source / 'manager/main.py').write_text('''from rotatrix_integration.api import BaseIntegrationManager, ScanResult
class Manager(BaseIntegrationManager):
    def scan(self, references):
        return ScanResult(())
def create_manager(context):
    return Manager()
''', encoding='utf-8')
    archive = build(source, root / 'dist', [])
    assert inspect(archive)['id'] == 'example.probe'
    unpacked = root / 'unpacked'
    extract(archive, unpacked)
    assert (unpacked / 'manager/_vendor/rotatrix_integration/worker.py').is_file()
    result = run(unpacked, 'scan', app_version='1.7.0')
    assert result['ok'], result
print('Installed kit, vendored archive, and isolated worker passed')
