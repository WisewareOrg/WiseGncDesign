"""A case's parameters, as the ground hands them to the flight software.

The record is JSON, `{"<qualified instance>": {"<parameter>": value}}`, written beside the case's
run file; both builds fly from it. fprime-prm-write's own conversion steps, called in-process, the
dictionary parsed once per content, make the `.dat` the F´ build's PrmDb loads, so nothing here
parses or writes F´'s binary format.
Why is in ADR 0004 rev 3.
"""

import contextlib
import functools
import hashlib
import io
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
from fprime_gds.common.loaders.prm_json_loader import PrmJsonLoader
from fprime_gds.common.models.dictionaries import Dictionaries
from fprime_gds.common.templates.prm_template import PrmTemplate
from fprime_gds.common.tools.params import parse_json, parsed_json_to_dat

__all__ = ["dat", "write"]


def write(parameters: Mapping[str, Any], path: Path) -> Path:
    """Writes the algorithm instances' parameters as the case's record.

    Every field of each tuple is written under its instance, an array as nested lists.

    Args:
        parameters: each algorithm instance's `<Name>Parameters` tuple, by its qualified name,
            `<configuration>.<instance>`.
        path: the record's path.

    Returns:
        `path`.
    """
    record = {
        instance: {
            name: value.tolist() if isinstance(value, np.ndarray) else value for name, value in tuple_._asdict().items()
        }
        for instance, tuple_ in parameters.items()
    }
    path.write_text(json.dumps(record))
    return path


def dat(record: Path, dictionary: Path) -> Path:
    """Makes the record's `.dat` beside it with fprime-prm-write's conversion steps, in-process.

    The dictionary is parsed once per content per process. What the tool prints is discarded. A
    record the tool refuses, such as one naming a parameter the dictionary lacks, raises the
    tool's own exception.

    Args:
        record: the case's record, `<name>.json`.
        dictionary: the F´ deployment's dictionary.

    Returns:
        The `.dat`, `<name>.dat`.
    """
    output = record.with_suffix(".dat")
    templates = _templates(dictionary.resolve(), hashlib.sha256(dictionary.read_bytes()).digest())
    output.write_bytes(parsed_json_to_dat(parse_json(json.loads(record.read_text()), templates)))
    return output


@functools.cache
def _templates(dictionary: Path, digest: bytes) -> dict[str, PrmTemplate]:
    """The dictionary's parameter templates by name, read once per dictionary content.

    Loads the dictionary's types into fprime-gds's process-wide `ConfigManager`.

    Args:
        dictionary: the resolved path of the F´ deployment's dictionary.
        digest: the sha256 of the dictionary's bytes, the cache key beside the path, so a rebuilt
            dictionary is parsed again.

    Returns:
        The dictionary's parameter templates, by name.
    """
    with contextlib.redirect_stdout(io.StringIO()):
        Dictionaries.load_dictionaries_into_config(str(dictionary))
        _, by_name, _ = PrmJsonLoader(str(dictionary)).construct_dicts(str(dictionary))
    return by_name
