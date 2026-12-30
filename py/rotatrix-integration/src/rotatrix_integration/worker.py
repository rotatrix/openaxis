"""One request, one manager instance, one process. stdout is reserved for JSON."""
from __future__ import annotations

import contextlib
import importlib.util
import json
import logging
import re
import sys
import uuid
from dataclasses import replace
from pathlib import Path

from .api import AddedTarget, IntegrationError, ManagerContext, OperationResult, ScanResult
from .manifest import check_compatibility, install_effect, read
from .wire import MAX_MESSAGE, convert


def installation_identity(target):
    # A live source link has no immutable installed artifact identity.
    return replace(target, installed_version=None, installed_package_hash=None) if target.installation == 'development' else target


def scan(manager, references):
    result = manager.scan(references)
    result = replace(result, targets=tuple(installation_identity(target) for target in result.targets))
    public = convert(result, ScanResult)
    keys = [target.key for target in result.targets]
    if len(keys) != len(set(keys)) or any(not key for key in keys):
        raise IntegrationError("Scan returned duplicate or empty target keys.")
    return result, public


def invoke(request):
    if not isinstance(request, dict) or request.get('protocol') != 1:
        raise ValueError("Unsupported worker protocol")
    root = Path(request['package_root']).resolve(strict=True)
    manifest = read(root)
    check_compatibility(manifest, request['app_version'])
    references = request.get('manual_references', [])
    if not isinstance(references, list) or any(not isinstance(v, str) for v in references):
        raise ValueError("Manual references must be strings")
    development = request.get('development', False)
    if type(development) is not bool:
        raise ValueError("Invalid development flag")
    operation = request['operation']
    if operation not in {'scan', 'add_target', 'install', 'uninstall', 'install_dev'}:
        raise ValueError("Unknown manager operation")
    package_hash = request.get('package_hash')
    if package_hash is not None and (not isinstance(package_hash, str) or not re.fullmatch(r'[0-9a-f]{64}', package_hash)):
        raise ValueError('Invalid package hash')
    if development:
        package_hash = None
    context = ManagerContext(root, development, logging.getLogger(manifest['id']), package_hash)
    if development:
        # Fresh processes must also bypass timestamp-based caches for rapid edits
        # to the manager and its relative helper modules.
        sys.dont_write_bytecode = True
        sys.pycache_prefix = str(root / ('.unused-bytecode-' + uuid.uuid4().hex))
    spec = importlib.util.spec_from_file_location(
        '_integration_manager', root / 'manager' / 'main.py',
        submodule_search_locations=[str(root / 'manager')],
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    manager = module.create_manager(context)
    references = tuple(references)
    if operation == 'scan':
        return {'ok': True, 'result': scan(manager, references)[1]}
    if operation == 'add_target':
        value = request['input']
        if not isinstance(value, str):
            raise ValueError("Target input must be text")
        added = manager.add_target(value)
        return {'ok': True, 'result': convert(replace(added, target=installation_identity(added.target)), AddedTarget)}
    target = None
    key = request.get('target_key')
    if key is not None:
        result, _ = scan(manager, references)
        target = next((t for t in result.targets if t.key == key), None)
        if target is None:
            raise IntegrationError("Target is no longer available. Rescan and try again.")
    if target is None:
        raise IntegrationError("Choose a target.")
    action = getattr(target, operation)
    if not action.enabled:
        raise IntegrationError(action.reason or "This action is unavailable.")
    if operation == 'install_dev' and not development:
        raise IntegrationError("Development links require an unpacked development integration.")
    if operation == 'install' and request.get('confirmed_effect') != install_effect(target, manifest['version'], package_hash):
        raise IntegrationError("Installation state changed. Rescan and confirm the action again.")
    try:
        outcome = {'ok': True, 'result': convert(getattr(manager, operation)(target), OperationResult)}
    except Exception as error:
        logging.exception("Manager action failed")
        outcome = {'ok': False, 'error': {'message': str(error) or type(error).__name__}}
    try:
        outcome['refresh'] = {'ok': True, 'result': scan(manager, references)[1]}
    except Exception as error:
        logging.exception("Manager refresh failed")
        outcome['refresh'] = {'ok': False, 'error': {'message': str(error) or type(error).__name__}}
    return outcome


def main():
    logging.basicConfig(stream=sys.stderr, level=logging.INFO)
    try:
        raw = sys.stdin.buffer.read(MAX_MESSAGE + 1)
        if len(raw) > MAX_MESSAGE:
            raise ValueError("Request too large")
        with contextlib.redirect_stdout(sys.stderr):
            response = invoke(json.loads(raw))
        response['protocol'] = 1
        output = json.dumps(response, ensure_ascii=True)
        if len(output.encode()) > MAX_MESSAGE:
            raise ValueError("Response too large")
    except Exception as error:
        logging.exception("Worker failed")
        output = json.dumps({'protocol': 1, 'ok': False, 'error': {'message': str(error)[:4096]}})
    sys.stdout.write(output)
    sys.stdout.flush()


if __name__ == '__main__':
    main()
