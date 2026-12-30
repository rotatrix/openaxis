"""Optional package-local UI configuration, read without executing a manager."""
import json
from pathlib import Path


def validate(data):
    if not isinstance(data, dict) or set(data) - {'manual_target_prompt'}:
        raise ValueError('Invalid UI configuration fields')
    if 'manual_target_prompt' in data:
        prompt = data['manual_target_prompt']
        if (not isinstance(prompt, dict) or not isinstance(prompt.get('prompt'), str)
                or not prompt['prompt'].strip() or set(prompt) - {'prompt', 'example', 'help_text'}
                or any(not isinstance(value, str) for value in prompt.values())):
            raise ValueError('Invalid manual target prompt')
    return data


def read(root):
    root = Path(root).resolve()
    path = root / 'ui.json'
    if not path.exists():
        return {}
    if not path.resolve().is_relative_to(root) or path.stat().st_size > 65536:
        raise ValueError('UI configuration must be inside the package and at most 64 KiB')
    return validate(json.loads(path.read_text(encoding='utf-8')))
