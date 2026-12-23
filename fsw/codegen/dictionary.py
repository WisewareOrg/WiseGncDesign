"""An F´ JSON dictionary as the hosts and the ground use it: names and types.

Entries are named `<instance>.<entry>` with the instance's module dropped, so
`<configuration>.<instance>.<entry>` is `<instance>.<entry>`. A type's numpy dtype is big-endian,
as F´ serializes it, so `Type.serialized` gives a value's F´ bytes; `ground.fprime_station` frames
them into packets.
"""

import functools
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np

from fsw.codegen.deployment import (
    CLONE,
    CONTRACT,
    REPOSITORY,
    Contract,
    contract_files,
    framework_files,
)
from fsw.codegen.fpp_model import Instance

__all__ = [
    "Channel",
    "ChannelWrites",
    "Command",
    "Dictionary",
    "EventRecord",
    "Parameter",
    "StringArgument",
    "StringChannel",
    "Type",
    "unqualified",
]

_INTERFACES = REPOSITORY / "fsw" / "fpp" / "interfaces"

_PRIMITIVES = {
    "F32": ">f4",
    "F64": ">f8",
    "I8": "i1",
    "I16": ">i2",
    "I32": ">i4",
    "I64": ">i8",
    "U8": "u1",
    "U16": ">u2",
    "U32": ">u4",
    "U64": ">u8",
    "bool": "u1",
}
"""Each primitive F´ type to its big-endian numpy dtype; a bool is one byte,
`FW_SERIALIZE_TRUE_VALUE` or `FW_SERIALIZE_FALSE_VALUE`."""

_generated: dict[str, "Dictionary"] = {}
"""The dictionaries `from_component` and `from_sub_topology` generated in this process, by the hash
of their inputs."""


@functools.cache
def _generated_files() -> tempfile.TemporaryDirectory[str]:
    """The directory the generated dictionaries' files are written in.

    Returns:
        The directory, created on first use and removed when the interpreter exits.
    """
    return tempfile.TemporaryDirectory()


@functools.cache
def _tag() -> str:
    """The F´ release the framework clone is at.

    Returns:
        Its tag, such as `v4.4.2`.
    """
    command = ["git", "-C", str(CLONE), "describe", "--tags", "--exact-match"]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()


@dataclass(frozen=True)
class Type:
    """How a dictionary type serializes.

    A primitive, an enum, or an array of primitives or of such arrays.

    Attributes:
        name: the type's qualified name.
        dtype: its big-endian numpy dtype, an array's shape in it.
        constants: an enum's constants by name, else `None`.
        bools: `(FW_SERIALIZE_FALSE_VALUE, FW_SERIALIZE_TRUE_VALUE)` for a bool, else `None`.
    """

    name: str
    dtype: np.dtype
    constants: Mapping[str, int] | None
    bools: tuple[int, int] | None

    def serialized(self, values: Sequence[Any]) -> np.ndarray:
        """Values as written in Python, held to the type and in its dtype, as F´ would pack them.

        Args:
            values: numbers of the type's kind (an integer for an integer type) and shape, bools,
                or an enum's constant names.

        Returns:
            (N, *shape) in the type's element dtype, whose bytes are the values serialized.

        Raises:
            ValueError: a value is not of the type's kind or shape, is an integer outside its range,
                or names no constant.
        """
        if not len(values):
            return np.empty((0, *self.dtype.shape), self.dtype.base)
        if self.constants is not None:
            try:
                return np.array([self.constants[value] for value in values], self.dtype)
            except (KeyError, TypeError) as error:
                raise ValueError(f"{error!r} is not a constant of {self.name}") from error
        raw = np.array(values)
        kinds = "b" if self.bools else "iuf" if self.dtype.base.kind == "f" else "iu"
        if raw.dtype.kind not in kinds or raw.shape != (len(values), *self.dtype.shape):
            raise ValueError(f"{raw.dtype} of shape {raw.shape[1:]} is not a {self.name}")
        if raw.dtype.kind in "iu" and self.dtype.base.kind in "iu":
            limits = np.iinfo(self.dtype.base)
            if raw.min() < limits.min or raw.max() > limits.max:
                raise ValueError(f"{raw.min()} to {raw.max()} is outside {self.name}")
        if self.bools:
            return np.where(raw, self.bools[1], self.bools[0]).astype(self.dtype)
        return raw.astype(self.dtype.base)


@dataclass(frozen=True)
class StringArgument:
    """A command parameter of F´'s `string` kind.

    Attributes:
        size: the most bytes of text the parameter holds, as the dictionary declares it.
    """

    size: int


@dataclass(frozen=True)
class Command:
    """One command of an instance.

    Attributes:
        name: `<instance>.<command>`.
        opcode: the command's opcode.
        params: the parameter names, in order.
        types: each parameter's type, in order, or `None` when one is of a type not coded; a text
            parameter's is a `StringArgument`.
        kind: the dictionary's `commandKind`, such as `sync`, or `set` and `save` for the commands
            F´ generates for a parameter.
    """

    name: str
    opcode: int
    params: tuple[str, ...]
    types: tuple[Type | StringArgument, ...] | None
    kind: str


@dataclass(frozen=True)
class Parameter:
    """One parameter of an instance.

    Attributes:
        id: the parameter's ID.
        name: `<instance>.<parameter>`.
    """

    id: int
    name: str


class ChannelWrites(NamedTuple):
    """One channel's decoded writes, oldest first.

    Attributes:
        times: the flight software time tags in ns, as int64.
        values: the values, one row per write, as `Channel.from_raw` or `Channel.pack_many` give them.
    """

    times: np.ndarray
    values: np.ndarray


class EventRecord(NamedTuple):
    """One downlinked event, as the ground decoded it.

    Attributes:
        t_ns: the flight software time tag in ns.
        name: `<instance>.<event>`.
        severity: the name of fprime-gds's `EventSeverity` of the event, such as `WARNING_LO`.
        text: the event's display text, its format filled with its arguments.
    """

    t_ns: int
    name: str
    severity: str
    text: str


@dataclass(frozen=True)
class Channel:
    """One telemetry channel.

    Attributes:
        id: the channel's ID.
        name: `<instance>.<channel>`.
        units: the units after the value's placeholder in the channel's FPP `format`, `"{.3f} m"`
            giving `m`, else `""`.
        type: the channel's type.
    """

    id: int
    name: str
    units: str
    type: Type

    def pack_many(self, written: Sequence[Any]) -> np.ndarray:
        """Every write's value in one array, from the values a Python algorithm wrote.

        Each value is packed into the channel's type as F´ would serialize it: a float rounds
        to the nearest value of its type, one beyond an F32's range becoming inf, and a value of
        another kind or shape, an integer outside the type's range, or an enum name that is no
        constant fails.

        Args:
            written: each write's value.

        Returns:
            (N, *shape) float64, a bool as 1.0 or 0.0, or (N,) strings for an enum channel.

        Raises:
            ValueError: naming the channel, when a value does not fit its type.
        """
        try:
            raw = self.type.serialized(written)
        except ValueError as error:
            raise ValueError(f"channel {self.name} cannot take its writes: {error}") from error
        return self.from_raw(raw)

    def from_raw(self, raw: np.ndarray) -> np.ndarray:
        """The values of writes held in the channel's dtype, as `pack_many` returns them.

        Args:
            raw: (N, *shape) in the channel's dtype.

        Returns:
            (N, *shape) float64, a bool as 1.0 or 0.0, or (N,) strings for an enum channel.

        Raises:
            ValueError: naming the channel, for an enum value that is no constant.
        """
        ftype = self.type
        if ftype.constants is None:
            return (raw == ftype.bools[1] if ftype.bools else raw).astype(np.float64)
        names = {value: name for name, value in ftype.constants.items()}
        try:
            return np.array([names[value] for value in raw.tolist()], dtype=str)
        except KeyError as error:
            raise ValueError(f"channel {self.name} has no constant {error}") from error


def _units(text: str) -> str:
    """The units after the value's placeholder in a channel's FPP `format`.

    Args:
        text: the channel's `format`, such as `"{.3f} m"`.

    Returns:
        The text after the placeholder, `m` for that one, else `""`.
    """
    match = re.fullmatch(r"\{[^}]*\}\s*(.*)", text)
    return match[1] if match else ""


class StringChannel(NamedTuple):
    """One telemetry channel of F´'s `string` kind.

    A string has no fixed wire dtype, so it has no `Type`.

    Attributes:
        id: the channel's ID.
        name: `<instance>.<channel>`.
        units: the units after the value's placeholder in the channel's FPP `format`.
    """

    id: int
    name: str
    units: str

    def pack_many(self, written: Sequence[str]) -> np.ndarray:
        """Every write's text in one array.

        Args:
            written: each write's text.

        Returns:
            (N,) strings.
        """
        return np.array(list(written), dtype=str)

    def from_raw(self, raw: Sequence[bytes]) -> np.ndarray:
        """The texts of writes held as UTF-8 bytes, as `pack_many` returns them.

        Args:
            raw: each write's bytes, without its length prefix.

        Returns:
            (N,) strings.
        """
        return self.pack_many([text.decode() for text in raw])


def unqualified(name: str) -> str:
    """An entry's name without its instance's module.

    `<module>.<instance>.<entry>` becomes `<instance>.<entry>`.

    Args:
        name: the entry's qualified name.

    Returns:
        The name with its first dot-separated part dropped.
    """
    return name.split(".", 1)[1]


class Dictionary:
    """One deployment's F´ JSON dictionary, its names without their instances' modules.

    Attributes:
        path: the JSON file the dictionary was read from, resolved; a generated dictionary's file lasts the
            process.
        metadata: the dictionary's `metadata` object.
        responses: `Fw.CmdResponse`'s constants by name.
        channels_by_id: every coded channel by its ID.
        strings: every channel of F´'s `string` kind by its name.
        uncoded: the name of every struct channel of an F´ subtopology's instance by its ID.
        parameters_by_id: every parameter by its ID.
    """

    path: Path
    metadata: Mapping[str, Any]
    responses: Mapping[str, int]
    channels_by_id: Mapping[int, Channel]
    strings: Mapping[str, StringChannel]
    uncoded: Mapping[int, str]
    parameters_by_id: Mapping[int, Parameter]

    def __init__(self, path: Path) -> None:
        """Parses the dictionary.

        A command with a parameter of a type the module does not code (a struct; none of the built
        dictionaries declares one) loads, and is refused when its arguments are typed.

        Args:
            path: the JSON file F´ generated.

        Raises:
            ValueError: naming a channel whose type is not a string, a primitive, an enum, or an array of
                primitives or of such arrays, unless the channel is an F´ subtopology's instance's, which
                is held in `uncoded`.
        """
        self.path = Path(path).resolve()
        document = json.loads(self.path.read_text())
        self.metadata = document["metadata"]
        self._document = document
        self._definitions = {t["qualifiedName"]: t for t in document["typeDefinitions"]}
        constants = {c["qualifiedName"]: c["value"] for c in document["constants"]}
        self._bools = (constants["FW_SERIALIZE_FALSE_VALUE"], constants["FW_SERIALIZE_TRUE_VALUE"])
        responses = self.type("Fw.CmdResponse").constants
        assert responses is not None, "`Fw.CmdResponse` is an enum"
        self.responses = responses
        self._commands: dict[str, Command] = {}
        for entry in document["commands"]:
            name = unqualified(entry["name"])
            params = tuple(p["name"] for p in entry["formalParams"])
            try:
                types = tuple(
                    StringArgument(p["type"]["size"])
                    if p["type"].get("kind") == "string"
                    else self.type(p["type"]["name"])
                    for p in entry["formalParams"]
                )
            except ValueError:
                types = None
            self._commands[name] = Command(name, entry["opcode"], params, types, entry["commandKind"])
        self._channels: dict[str, Channel] = {}
        self.strings = {}
        self.uncoded = {}
        subtopologies = {path.name for path in (CLONE / "Svc" / "Subtopologies").iterdir() if path.is_dir()}
        for entry in document["telemetryChannels"]:
            name = unqualified(entry["name"])
            if entry["type"].get("kind") == "string":
                self.strings[name] = StringChannel(entry["id"], name, _units(entry.get("format", "")))
                continue
            try:
                ftype = self.type(entry["type"]["name"])
            except ValueError as error:
                if entry["name"].split(".", 1)[0] in subtopologies:
                    self.uncoded[entry["id"]] = name
                    continue
                raise ValueError(f"channel {name} has {error}") from error
            self._channels[name] = Channel(entry["id"], name, _units(entry.get("format", "")), ftype)
        self.channels_by_id = {c.id: c for c in self._channels.values()}
        self.parameters_by_id = {
            entry["id"]: Parameter(entry["id"], unqualified(entry["name"])) for entry in document["parameters"]
        }

    @classmethod
    def from_component(cls, model: Sequence[Path], instance: Instance) -> "Dictionary":
        """The dictionary of one component instanced alone, generated from FPP with `fpp-to-dict`.

        The deployment, `Py<Component>`, holds the one instance, under its unqualified name and at
        its base ID, so its entries are named and numbered as in WiseFsw. It is written only into
        a temporary directory, so nothing is written in the tree; `path` says how long the file lasts. The
        model is `fsw/fpp/interfaces/Interfaces.fpp` and `model`, against the F´ framework files in
        the clone under `fsw/fprime/lib`; `fpp-to-dict` follows the `.fppi` includes. A dictionary
        is generated once per process for each content of its inputs, which the key hashes: the
        deployment, the model, every `.fpp` and `.fppi` under `fsw/fpp/interfaces`, every `.fppi`
        beside a file of `model`, the framework files and the clone's tag.
        A generated dictionary with a channel of a type neither coded nor `string` fails its load with the
        `ValueError` `Dictionary` raises, unless the channel is an F´ subtopology's, and a model
        `fpp-to-dict` rejects raises `RuntimeError` with the tool's stderr.

        Args:
            model: the component's `.fpp` files.
            instance: the instance, such as one of `fsw.codegen.deployment.gnc_instances`; its
                unqualified name, `<instance>`, prefixes the dictionary's entries.

        Returns:
            The dictionary, as `_generate` gives it.
        """
        component = instance.component
        name = f"Py{component.rsplit('.', 1)[-1]}"
        short = instance.name.rsplit(".", 1)[-1]
        deployment = (
            f"module {name} {{\n"
            f"  instance {short}: {component} base id {instance.base_id:#x}\n"
            f"  deployment topology {name} {{\n    instance {short}\n  }}\n}}\n"
        )
        sources = [Path(p).resolve() for p in model]
        files = [_INTERFACES / "Interfaces.fpp", *sources]
        includes = sorted(_INTERFACES.rglob("*.fpp*"))
        includes += sorted({f for p in sources for f in p.parent.glob("*.fppi")})
        return cls._generate(name, deployment, files, includes, component)

    @classmethod
    def from_sub_topology(cls, configuration: str, *, contract: Contract = CONTRACT) -> "Dictionary":
        """A configuration's GNC sub-topology's dictionary, generated from FPP with `fpp-to-dict`.

        The deployment, `Py<configuration>`, imports the sub-topology `<configuration>.Gnc` of the
        contract's `<configuration>.fpp`, `fsw/fpp/gnc/<configuration>.fpp` for the repository's,
        and is written only into a temporary directory, as `from_component`'s is. The model is the
        contract's files, `fsw.codegen.deployment.contract_files`, and the sub-topology. Its rate
        groups' entries are in it beside the algorithms'. As with `from_component`, a dictionary is
        generated once per process for each content of its inputs: the deployment, every file of the
        model, every `.fppi` under `fsw/fpp/interfaces` and beside an algorithm, and the clone's
        tag; a model `fpp-to-dict` rejects raises `RuntimeError` with the tool's stderr.

        Args:
            configuration: the configuration, the name of its GNC sub-topology in the contract's
                directory of them.
            contract: the contract, the repository's by default, whose algorithms' `.fppi` are
                the includes beside the interfaces'.

        Returns:
            The dictionary, as `_generate` gives it.
        """
        name = f"Py{configuration}"
        deployment = f"module {name} {{\n  deployment topology {name} {{\n    import {configuration}.Gnc\n  }}\n}}\n"
        framework = set(framework_files())
        files = [p for p in contract_files(contract=contract) if p not in framework]
        files.append(contract.gnc / f"{configuration}.fpp")
        includes = sorted(_INTERFACES.rglob("*.fppi"))
        includes += sorted({f for p in contract.algorithms for f in p.parent.glob("*.fppi")})
        return cls._generate(name, deployment, files, includes, configuration)

    @classmethod
    def _generate(
        cls,
        name: str,
        deployment: str,
        files: Sequence[Path],
        includes: Sequence[Path],
        subject: str,
    ) -> "Dictionary":
        """Runs `fpp-to-dict` on a deployment, once per its inputs.

        The dictionary's file is written in a directory of its own under `_generated_files`.

        Args:
            name: the deployment's name, which names the generated dictionary.
            deployment: the deployment's FPP.
            files: the model's files, the framework's aside.
            includes: the files the model may include, whose content keys the dictionary with the
                model's and the framework's.
            subject: what the deployment holds, named when the tool rejects it.

        Returns:
            The dictionary.

        Raises:
            RuntimeError: `fpp-to-dict` rejected the model, with its stderr.
        """
        imports = list(framework_files())
        tag = _tag()
        digest = hashlib.sha256(tag.encode() + b"\0" + deployment.encode())
        for path in [*files, *includes, *imports]:
            digest.update(b"\0" + path.read_bytes())
        key = digest.hexdigest()
        if key not in _generated:
            tool = Path(sys.executable).parent / "fpp-to-dict"
            out = Path(_generated_files().name) / key
            out.mkdir(exist_ok=True)
            written = out / "deployment.fpp"
            written.write_text(deployment)
            command = [str(tool), "-d", str(out), "-f", tag, "-i", ",".join(map(str, imports))]
            command += [*map(str, files), str(written)]
            result = subprocess.run(command, capture_output=True, text=True)
            if result.returncode:
                raise RuntimeError(f"fpp-to-dict rejected {subject}:\n{result.stderr}")
            _generated[key] = cls(out / f"{name}TopologyDictionary.json")
        return _generated[key]

    def entries(self, instance: str) -> dict[str, Any]:
        """An instance's commands and channels as the contract states them.

        The module prefix, IDs and opcodes are dropped, and each type is replaced by its full
        definition without annotations, so two dictionaries compare equal when the contract is.

        Args:
            instance: the instance's unqualified name.

        Returns:
            `commands`: name to its `[parameter name, type]` pairs; `channels`: name to
            `[type, format]`.
        """
        prefix = f"{instance}."
        commands, channels = {}, {}
        for entry in self._document["commands"]:
            name = unqualified(entry["name"])
            if name.startswith(prefix):
                params = [[p["name"], self._resolved(p["type"])] for p in entry["formalParams"]]
                commands[name.removeprefix(prefix)] = params
        for entry in self._document["telemetryChannels"]:
            name = unqualified(entry["name"])
            if name.startswith(prefix):
                channels[name.removeprefix(prefix)] = [
                    self._resolved(entry["type"]),
                    entry.get("format"),
                ]
        return {"commands": commands, "channels": channels}

    def channel(self, name: str) -> Channel:
        """One channel by its name.

        Args:
            name: `<instance>.<channel>`.

        Returns:
            The channel.

        Raises:
            KeyError: when the dictionary has no such channel.
        """
        if name not in self._channels:
            raise KeyError(f"no channel {name!r}; the dictionary has {sorted(self._channels)}")
        return self._channels[name]

    def telemetry_channel(self, name: str) -> Channel | StringChannel:
        """One channel of either kind by its name.

        Args:
            name: `<instance>.<channel>`.

        Returns:
            The channel, a string channel or a coded one.

        Raises:
            KeyError: when the dictionary has no such channel.
        """
        if name in self.strings:
            return self.strings[name]
        if name not in self._channels:
            raise KeyError(
                f"no telemetry channel {name!r}; the dictionary has {sorted([*self._channels, *self.strings])}"
            )
        return self._channels[name]

    def command(self, name: str) -> Command:
        """One command by its name.

        Args:
            name: `<instance>.<command>`.

        Returns:
            The command.

        Raises:
            KeyError: when the dictionary has no such command.
        """
        if name not in self._commands:
            raise KeyError(f"no command {name!r}; the dictionary has {sorted(self._commands)}")
        return self._commands[name]

    def commands(self, instance: str) -> tuple[Command, ...]:
        """One instance's commands, in the dictionary's order.

        Args:
            instance: the instance's unqualified name.

        Returns:
            The commands named `<instance>.<command>`.
        """
        prefix = f"{instance}."
        return tuple(c for name, c in self._commands.items() if name.startswith(prefix))

    def arguments(self, name: str, args: Mapping[str, Any]) -> dict[str, Any]:
        """A command's arguments held to its parameters' types, as F´'s handler gets them.

        A name the dictionary lacks raises `KeyError`, as `Dictionary.command` does.

        Args:
            name: `<instance>.<command>`.
            args: the arguments by parameter name.

        Returns:
            Each argument by parameter name, in the parameters' order: an F32 as F32 holds it, a
            bool, an enum constant's name, an integer, text, or an array of the type's shape.

        Raises:
            ValueError: when the arguments are not exactly the parameters, or one does not fit its
                type: text that is not a `str`, is longer than its size in UTF-8 bytes or holds a NUL,
                or an F32 that rounds to an infinity.
        """
        command = self.command(name)
        if command.types is None:
            raise ValueError(f"{name} has a parameter type the dictionary module does not code")
        if set(args) != set(command.params):
            raise ValueError(f"{name} takes {list(command.params)}, not {sorted(args)}")
        typed = {}
        for param, ftype in zip(command.params, command.types, strict=True):
            if isinstance(ftype, StringArgument):
                text = args[param]
                if not isinstance(text, str) or len(text.encode()) > ftype.size or "\0" in text:
                    raise ValueError(f"{name} parameter {param} cannot take {text!r}")
                typed[param] = text
                continue
            try:
                with np.errstate(over="ignore"):
                    raw = ftype.serialized([args[param]])[0]
                if ftype.dtype.base.kind == "f" and np.isfinite(args[param]).all() and not np.isfinite(raw).all():
                    raise ValueError("rounds to an infinity")
            except ValueError as error:
                raise ValueError(f"{name} parameter {param} cannot take {args[param]!r}") from error
            value = np.array(raw.tolist()) if ftype.dtype.shape else raw.item()
            if ftype.bools:
                value = value == ftype.bools[1]
            elif ftype.constants is not None:
                assert not isinstance(value, np.ndarray), "`Dictionary.type` codes no array of enums"
                value = {v: k for k, v in ftype.constants.items()}[value]
            typed[param] = value
        return typed

    def type(self, name: str) -> Type:
        """How a type serializes.

        Args:
            name: the type's qualified name.

        Returns:
            Its `Type`.

        Raises:
            ValueError: naming the type, when it is not a primitive, an alias of one, an enum, or
                an array of primitives or of such arrays.
        """
        if name in _PRIMITIVES:
            bools = self._bools if name == "bool" else None
            return Type(name, np.dtype(_PRIMITIVES[name]), None, bools)
        definition = self._definitions.get(name, {"kind": None})
        if definition["kind"] == "alias":
            return self.type(definition["underlyingType"]["name"])
        if definition["kind"] == "enum":
            representation = self.type(definition["representationType"]["name"])
            constants = {c["name"]: c["value"] for c in definition["enumeratedConstants"]}
            return Type(name, representation.dtype, constants, None)
        if definition["kind"] == "array":
            element = self.type(definition["elementType"]["name"])
            if element.constants is None and element.bools is None:
                shape = (definition["size"], *element.dtype.shape)
                return Type(name, np.dtype((element.dtype.base, shape)), None, None)
        raise ValueError(f"type {name}, which is not coded")

    def _resolved(self, type_json: Mapping[str, Any]) -> Any:
        """A type's name, or its definition without annotations, the types it names resolved alike.

        Args:
            type_json: a `type` object of the dictionary.

        Returns:
            The name of a primitive, or the definition.
        """
        definition = self._definitions.get(type_json["name"])
        if definition is None:
            return type_json["name"]
        shown = {k: v for k, v in definition.items() if k != "annotation"}
        for field in ("elementType", "type", "underlyingType"):
            if field in shown:
                shown[field] = self._resolved(shown[field])
        return shown
