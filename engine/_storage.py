"""JSON file publication shared by replays, save slots and player preferences."""

import json
from math import isfinite
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

type JSONValue = None | bool | int | float | str | list[JSONValue] | dict[str, JSONValue]


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: Path | None = None
    try:
        with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.",
                                suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(value, stream, allow_nan=False, ensure_ascii=False, separators=(",", ":"))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _invalid_constant(value: str) -> None:
    raise ValueError(f"Non-finite JSON constant {value}")


def read_json(path: Path) -> dict[str, JSONValue]:
    with path.open(encoding="utf-8") as stream:
        value: JSONValue = json.load(stream, parse_constant=_invalid_constant)
    return mapping(value)


def mapping(value: JSONValue) -> dict[str, JSONValue]:
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object")
    return value


def items(value: JSONValue) -> list[JSONValue]:
    if not isinstance(value, list):
        raise ValueError("Expected a JSON array")
    return value


def number(value: JSONValue) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        raise ValueError("Expected a finite number")
    return value


def boolean(value: JSONValue) -> bool:
    if not isinstance(value, bool):
        raise ValueError("Expected a boolean")
    return value


def version(document: dict[str, JSONValue]) -> int:
    value = document.get("version")
    if type(value) is not int or value < 1:
        raise ValueError("Expected a positive integer version")
    return value

