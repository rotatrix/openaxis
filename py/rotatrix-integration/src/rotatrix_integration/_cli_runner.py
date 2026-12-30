"""Development CLI launcher; production process supervision belongs to Rotatrix."""
import json
from pathlib import Path
import subprocess
import sys

from .manifest import check_compatibility, read
from .wire import MAX_MESSAGE, validate_response


def run(root, operation, *, app_version, development=False, **inputs):
    root = Path(root).resolve(strict=True)
    check_compatibility(read(root), app_version)
    request = dict(inputs, protocol=1, package_root=str(root), operation=operation,
                   app_version=app_version, development=development)
    raw = json.dumps(request).encode()
    if len(raw) > MAX_MESSAGE:
        raise ValueError('Request too large')
    vendor = root / 'manager/_vendor'
    source = vendor if (vendor / 'rotatrix_integration/worker.py').is_file() else Path(__file__).resolve().parent.parent
    bootstrap = f"import sys,runpy; sys.path.insert(0,{str(source)!r}); runpy.run_module('rotatrix_integration.worker',run_name='__main__')"
    # Inherit stderr so authors see diagnostics immediately. The terminal owns
    # interruption; this helper has no app cancellation or frozen-executable policy.
    result = subprocess.run([sys.executable, '-I', '-c', bootstrap], input=raw,
                            stdout=subprocess.PIPE, check=True)
    if len(result.stdout) > MAX_MESSAGE:
        raise ValueError('Integration worker output exceeded its limit')
    try:
        return validate_response(json.loads(result.stdout), operation)
    except (ValueError, TypeError, KeyError) as error:
        raise ValueError('Invalid integration worker response') from error
