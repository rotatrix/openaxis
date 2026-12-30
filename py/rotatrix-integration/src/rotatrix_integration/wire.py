"""Strict, public-field-only JSON projection; never deserialize package classes."""
from __future__ import annotations

import types
from dataclasses import MISSING, fields, is_dataclass
from pathlib import Path
from typing import Literal, get_args, get_origin, get_type_hints

MAX_MESSAGE = 1024 * 1024


def convert(value, schema, *, reading=False):
    origin, args = get_origin(schema), get_args(schema)
    if origin is types.UnionType:
        for option in args:
            try:
                return convert(value, option, reading=reading)
            except (TypeError, ValueError):
                pass
        raise ValueError("Invalid optional/union value")
    if schema is type(None):
        if value is not None:
            raise ValueError("Expected null")
        return None
    if origin is Literal:
        if value not in args:
            raise ValueError("Invalid enum value")
        return value
    if origin is tuple:
        if not isinstance(value, (list, tuple)) or len(value) > 4096:
            raise ValueError("Expected bounded array")
        items = [convert(item, args[0], reading=reading) for item in value]
        return tuple(items) if reading else items
    if schema is Path:
        if reading:
            if not isinstance(value, str):
                raise ValueError("Expected path string")
            return Path(value)
        if not isinstance(value, (str, Path)):
            raise ValueError("Expected path")
        return str(value)
    if schema in (str, bool, int):
        if type(value) is not schema:
            raise ValueError(f"Expected {schema.__name__}")
        return value
    if is_dataclass(schema):
        if not reading and not isinstance(value, schema):
            raise TypeError(f"Expected {schema.__name__}")
        hints = get_type_hints(schema)
        required = {field.name for field in fields(schema)
                    if field.default is MISSING and field.default_factory is MISSING}
        if reading and (not isinstance(value, dict) or not required <= set(value) or set(value) - set(hints)):
            raise ValueError("Invalid object fields")
        result = {}
        for field in fields(schema):
            if reading and field.name not in value:
                continue
            item = value[field.name] if reading else getattr(value, field.name)
            result[field.name] = convert(item, hints[field.name], reading=reading)
        return schema(**result) if reading else result
    raise TypeError(f"Unsupported wire type: {schema}")


def validate_response(data, operation):
    from .api import AddedTarget, OperationResult, ScanResult

    if not isinstance(data, dict) or data.get('protocol') != 1 or type(data.get('ok')) is not bool:
        raise ValueError("Invalid worker response")
    schema = {'scan': ScanResult,
              'add_target': AddedTarget}.get(operation, OperationResult)
    def outcome(record, expected):
        if not isinstance(record, dict) or type(record.get('ok')) is not bool:
            raise ValueError("Invalid outcome")
        if record['ok']:
            convert(record['result'], expected, reading=True)
        elif not isinstance(record.get('error'), dict) or not isinstance(record['error'].get('message'), str):
            raise ValueError("Invalid error")
    outcome(data, schema)
    if 'refresh' in data:
        outcome(data['refresh'], ScanResult)
    return data
