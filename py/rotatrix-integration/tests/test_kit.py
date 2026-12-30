import json
import os
import sys
import zipfile
from dataclasses import replace
from pathlib import Path

import pytest

from rotatrix_integration._cli_runner import run
from rotatrix_integration.manifest import SemVer, platform_id
from rotatrix_integration.packages import assemble, build, extract, inspect


def test_assemble_overrides_staged_payload_and_preserves_existing_artifacts(package, tmp_path):
    payload = tmp_path / 'built'
    payload.mkdir()
    (payload / 'VERSION').write_text('2.0.0')
    original_manifest = (package / 'manifest.json').read_bytes()
    def stamp(stage, version):
        (stage / 'payload/VERSION').write_text(version)
    alpha = assemble(package, payload, version='2.0.0-alpha.1', prepare=stamp)
    original_alpha = alpha.read_bytes()
    beta = assemble(package, payload, version='2.0.0-beta.1', prepare=stamp)
    assert inspect(beta)['version'] == '2.0.0-beta.1'
    with zipfile.ZipFile(beta) as archive:
        assert archive.read('payload/VERSION') == b'2.0.0-beta.1'
    assert alpha.read_bytes() == original_alpha
    assert (payload / 'VERSION').read_text() == '2.0.0'
    assert (package / 'manifest.json').read_bytes() == original_manifest
    def fail(stage, version):
        raise ValueError('stamp failed')
    with pytest.raises(ValueError, match='stamp failed'):
        assemble(package, payload, version='2.0.0-alpha.1', prepare=fail)
    assert alpha.read_bytes() == original_alpha
    with pytest.raises(ValueError):
        assemble(package, payload, version='../bad', prepare=stamp)


def test_development_link_has_no_installed_artifact_identity():
    from rotatrix_integration.api import Action, Target
    from rotatrix_integration.worker import installation_identity
    target = Target('dev', 'Dev', 'development', '2.0.0', Action(True), Action(True), Action(True),
                    installed_package_hash='a' * 64)
    result = installation_identity(target)
    assert result.installed_version is None
    assert result.installed_package_hash is None
    assert result.key == target.key
    regular = replace(target, installation='installed')
    assert installation_identity(regular) is regular


def test_legacy_versions_and_same_version_repairs():
    from rotatrix_integration.api import Action, Target
    from rotatrix_integration.manifest import install_effect, installed_semver
    from rotatrix_integration.wire import convert
    target = Target('one', 'One', 'installed', '1.6.0b3-a3b3e4f', Action(True), Action(True), Action(False))
    assert install_effect(target, '2.0.0') == 'upgrade'
    assert installed_semver('1.6.0b3-a3b3e4f') == SemVer('1.6.0-beta.3+different')
    repair = replace(target, installed_version='2.0.0', needs_reinstall=True)
    assert install_effect(repair, '2.0.0') == 'repair'
    assert install_effect(repair, '2.0.1') == 'upgrade'
    assert install_effect(repair, '1.9.0') == 'downgrade'
    assert install_effect(replace(repair, installation='development'), '2.0.0') == 'replace_dev_link'
    old_wire = convert(target, Target)
    old_wire.pop('needs_reinstall')
    assert not convert(old_wire, Target, reading=True).needs_reinstall
    same = replace(target, installed_version='2.0.0')
    assert install_effect(same, '2.0.0', 'a' * 64) == 'repair'
    stamped = replace(same, installed_package_hash='a' * 64)
    assert install_effect(stamped, '2.0.0', 'a' * 64) == 'reinstall'
    assert install_effect(stamped, '2.0.0', 'b' * 64) == 'repair'
    assert install_effect(stamped, '2.0.0') == 'reinstall'
    assert install_effect(stamped, '1.0.0', 'b' * 64) == 'downgrade'
    assert install_effect(replace(stamped, installation='development'), '2.0.0', 'b' * 64) == 'replace_dev_link'


MANAGER = """
from dataclasses import dataclass
from pathlib import Path
from rotatrix_integration.api import *

@dataclass(frozen=True, kw_only=True)
class PrivateTarget(Target):
    secret: object

class Manager(BaseIntegrationManager):
    def __init__(self, context):
        self.root = context.package_root
        self.scans = 0
    def scan(self, references):
        self.scans += 1
        if (self.root / 'fail-refresh').exists() and self.scans > 1:
            raise IntegrationError('refresh unavailable')
        installed = (self.root / 'installed').exists()
        target = PrivateTarget(key='one', label='One', installation='installed' if installed else 'absent',
            installed_version='2.0.0' if installed else None,
            install=Action(True), uninstall=Action(True), install_dev=Action(False), secret=object())
        return ScanResult((target,))
    def install(self, target):
        assert self.scans == 1
        assert target.secret is not None
        (self.root / 'installed').write_text('yes')
        print('diagnostics stay off stdout')
        return OperationResult(('done',))
    def uninstall(self, target):
        (self.root / 'installed').unlink(missing_ok=True)
        return OperationResult()

def create_manager(context):
    return Manager(context)
"""


@pytest.fixture
def package(tmp_path):
    root = tmp_path / 'integration'
    (root / 'manager').mkdir(parents=True)
    (root / 'manager/main.py').write_text(MANAGER)
    manifest = dict(schema_version=1, id='example.test', name='Example', publisher='Example',
                    version='2.0.0', variant='test', supported_platforms=[platform_id()],
                    manager_api=1, requires_rotatrix='>=1.0.0 <3.0.0', requires_python='>=3.12',
                    application_support='Test', kit_version='0.1.0')
    (root / 'manifest.json').write_text(json.dumps(manifest))
    return root


def call(root, operation, **kwargs):
    return run(root, operation, app_version='1.7.0-beta.1', **kwargs)


def test_static_metadata_roundtrip_without_manager_import(package, tmp_path):
    from rotatrix_integration.help import read as read_help
    from rotatrix_integration.ui import read as read_ui
    config = {'manual_target_prompt': {'prompt': 'Choose an application folder'}}
    (package / 'ui.json').write_text(json.dumps(config), encoding='utf-8')
    (package / 'help.md').write_text('# Usage\n\nEnable the integration.\n# Troubleshooting\n\nCheck logs.', encoding='utf-8')
    (package / 'manager/main.py').write_text("raise RuntimeError('Must not import')")
    archive = build(package, tmp_path / 'static.rotatrix.zip')
    unpacked = tmp_path / 'unpacked'
    extract(archive, unpacked)
    assert 'manual_target_prompt' not in inspect(archive)
    assert read_ui(unpacked) == config
    assert [s['id'] for s in read_help(unpacked)['sections']] == ['usage', 'troubleshooting']
    assert not call(unpacked, 'setup')['ok']


def test_help_sections_preserve_subheadings_and_fenced_examples():
    from rotatrix_integration.help import parse
    result = parse('# Usage\n## Step one\n```md\n# Example\n```\n# Troubleshooting\nCheck logs')
    assert [s['id'] for s in result['sections']] == ['usage', 'troubleshooting']
    assert '# Example' in result['sections'][0]['markdown']
    assert '## Step one' in result['sections'][0]['markdown']
    with pytest.raises(ValueError, match='unique'):
        parse('# Usage\nA\n# Usage\nB')
    with pytest.raises(ValueError, match='start'):
        parse('Preamble\n# Usage')


def test_help_sections_preserve_platform_containers():
    from rotatrix_integration.help import parse
    source = ('# Usage\n::::platform{os="mac"}\n# Mac instructions\n'
              ':::platform{os="mac linux"}\n# Nested heading\n:::\n'
              '```md\n::::\n# Fenced heading\n```\n::::\n'
              '# Troubleshooting\nCheck logs')
    result = parse(source)
    assert [s['id'] for s in result['sections']] == ['usage', 'troubleshooting']
    assert '# Mac instructions' in result['sections'][0]['markdown']
    assert '# Nested heading' in result['sections'][0]['markdown']
    assert '# Fenced heading' in result['sections'][0]['markdown']
    assert parse('# Usage\n```md\n:::platform{os="mac"}\n```\n# Logs\nText')['sections'][1]['id'] == 'logs'


@pytest.mark.parametrize('config', [{'unknown': 1}, {'manual_target_prompt': {'prompt': ''}}])
def test_invalid_ui_rejected_before_packaging(package, tmp_path, config):
    (package / 'ui.json').write_text(json.dumps(config), encoding='utf-8')
    with pytest.raises(ValueError):
        build(package, tmp_path / 'invalid.rotatrix.zip')


def test_target_is_worker_local_and_postscan_uses_same_instance(package):
    before = set(sys.modules)
    result = call(package, 'install', target_key='one', confirmed_effect='install')
    assert result['ok']
    assert result['result']['messages'] == ['done']
    assert result['refresh']['result']['targets'][0]['installation'] == 'installed'
    assert 'secret' not in result['refresh']['result']['targets'][0]
    assert '_integration_manager' not in set(sys.modules) - before
    assert call(package, 'uninstall', target_key='one')['refresh']['result']['targets'][0]['installation'] == 'absent'


def test_refresh_failure_does_not_change_operation_success(package):
    (package / 'fail-refresh').touch()
    result = call(package, 'install', target_key='one', confirmed_effect='install')
    assert result['ok'] and not result['refresh']['ok']
    assert (package / 'installed').exists()


def test_stale_consent_does_not_mutate(package):
    result = call(package, 'install', target_key='one', confirmed_effect='upgrade')
    assert not result['ok']
    assert not (package / 'installed').exists()


def test_unknown_target_rejected(package):
    assert not call(package, 'uninstall', target_key='missing')['ok']


def test_compatibility_checked_before_import(package):
    (package / 'manager/main.py').write_text("raise RuntimeError('MUST NOT IMPORT')")
    manifest = json.loads((package / 'manifest.json').read_text())
    manifest['manager_api'] = 99
    (package / 'manifest.json').write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match='manager API'):
        call(package, 'scan')


def test_archive_build_and_offline_worker(package, tmp_path):
    (package / 'payload/_vendor').mkdir(parents=True)
    (package / 'payload/_vendor/dependency.py').write_text('VALUE = 42')
    archive = build(package, tmp_path / 'test.rotatrix.zip', ['payload'])
    assert inspect(archive)['id'] == 'example.test'
    extracted = tmp_path / 'extracted'
    extract(archive, extracted)
    assert (extracted / 'payload/_vendor/dependency.py').is_file()
    assert (extracted / 'manager/_vendor/rotatrix_integration/worker.py').is_file()
    assert call(extracted, 'scan')['ok']


@pytest.mark.parametrize('name', ['../outside', '/absolute', 'a/../escape', 'CON/file', 'a\\escape', 'a:stream'])
def test_unsafe_archives_rejected(tmp_path, name):
    archive = tmp_path / 'bad.zip'
    with zipfile.ZipFile(archive, 'w') as output:
        output.writestr(name, 'bad')
    with pytest.raises(ValueError):
        inspect(archive)


def test_native_stdout_corruption_rejected(package):
    (package / 'manager/main.py').write_text("import os\nos.write(1,b'not json')\n" + MANAGER)
    with pytest.raises(ValueError, match='Invalid integration worker response'):
        call(package, 'scan')


def test_development_bypasses_existing_timestamp_bytecode(package):
    helper = package / 'manager/helper.py'
    helper.write_text("LABEL = 'Before'\n")
    main = package / 'manager/main.py'
    main.write_text('from .helper import LABEL\n' + MANAGER.replace("label='One'", 'label=LABEL'))
    assert call(package, 'scan')['result']['targets'][0]['label'] == 'Before'
    timestamp = helper.stat().st_mtime_ns
    helper.write_text("LABEL = 'After!'\n")
    os.utime(helper, ns=(timestamp, timestamp))
    assert call(package, 'scan', development=True)['result']['targets'][0]['label'] == 'After!'


def test_semver_precedence():
    assert SemVer('2.0.0-beta.2') < SemVer('2.0.0-beta.10') < SemVer('2.0.0')
    assert SemVer('2.0.0+one') == SemVer('2.0.0+two')
    with pytest.raises(ValueError):
        SemVer('2.0.0-beta.01')
