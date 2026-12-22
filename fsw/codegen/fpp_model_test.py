"""FPP's model read through the native `fpp to-json`: the real deployment's, and a mock's.

The contract test reads the WiseFsw deployment's FPP, so a `fprime-fpp` bump that moves the JSON
shape fails here. Needs the F´ framework clone `just _sync` fetches, not an F´ build.
"""

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from fsw.codegen import fpp_model
from fsw.codegen.deployment import (
    CONTRACT,
    algorithm_components,
    configuration_model,
    fpp_files,
    framework_files,
)
from fsw.codegen.fpp_model import (
    _FPP,
    Argument,
    Array,
    Channel,
    Command,
    Connection,
    Enum,
    Instance,
    Member,
    Model,
    Parameter,
    Port,
    Struct,
    TopologyPort,
    parse,
    read,
    struct_named,
)
from fsw.codegen.members import members
from fsw.mock import edited

GNC = """\
module Gnc {

  @ nav runs every tick
  constant navDivider = 1
  constant gain = 2.5
  constant label = "gnc"
  constant enabled = true

  @ One IMU reading
  struct Reading {
    rate: F64
    accel: [3] F64
    count: U32
    label: string size 8
  }

  enum Mode: U8 {
    idle = 0
    running = 3
  }

  array Vector3 = [3] F64

  array Matrix = [3] Vector3

  type Seconds = F64

  port Sched(ctx: U32)

  @ Rate group driver stand-in
  passive component RateGroup {
    sync input port CycleIn: Sched
    output port RateGroupMemberOut: [3] Sched
  }

  @ A navigation component
  @ provides: SRS010 free text, with spaces
  passive component Nav {
    sync input port schedIn: Sched
    command recv port cmdIn
    command reg port cmdRegOut
    command resp port cmdResponseOut
    telemetry port tlmOut
    time get port timeCaller
    param get port prmGetOut
    param set port prmSetOut

    sync command setMode(mode: Mode, reading: Reading) opcode 0x20
    sync command reset(after: Seconds) opcode 0x10

    telemetry rate: F64
    telemetry mode: Mode
    telemetry armed: bool
    telemetry elapsed: Seconds

    param gain: F64 default 2.0
    param startMode: Mode default Mode.running
    param mounting: Vector3
    param count: U32 default 7
    param armed: bool default true
    param tag: string default "x"
  }

  passive component Ctrl {
    sync input port schedIn: Sched
  }

  passive component Log {
    sync input port schedIn: Sched
  }

  @ pre-annotation on instance nav
  instance nav: Nav base id 0x1000 \\
    @< post-annotation on instance nav
  instance ctrl: Ctrl base id 0x2000
  instance log: Log base id 0x3000
  instance rg: RateGroup base id 0x4000

  @ GNC sub-topology
  topology Gnc {
    instance nav
    instance ctrl
    instance log
    instance rg
    connections Rates {
      rg.RateGroupMemberOut[2] -> log.schedIn
      rg.RateGroupMemberOut[0] -> nav.schedIn
      rg.RateGroupMemberOut[1] -> ctrl.schedIn
    }
    port tickIn = rg.CycleIn
  }

}
"""

TOP = """\
module Top {

  passive component Driver {
    output port tickOut: Gnc.Sched
  }

  instance drv: Driver base id 0x100

  @ The deployment
  topology Deploy {
    import Gnc.Gnc
    instance drv
    connections Tick {
      drv.tickOut -> Gnc.rg.CycleIn
    }
  }

}
"""


def _mock_files(directory: Path, gnc: str = GNC) -> list[Path]:
    """The mock model's files, its two modules written into `directory`, with the framework's.

    Args:
        directory: where `Gnc.fpp` and `Top.fpp` are written.
        gnc: the GNC module.

    Returns:
        The framework files, then `Gnc.fpp` and `Top.fpp`.
    """
    (directory / "Gnc.fpp").write_text(gnc)
    (directory / "Top.fpp").write_text(TOP)
    return [
        *framework_files(),
        directory / "Gnc.fpp",
        directory / "Top.fpp",
    ]


@pytest.fixture(scope="module")
def mock(tmp_path_factory: pytest.TempPathFactory) -> Model:
    """The mock model, read once.

    Args:
        tmp_path_factory: where the mock's model is written.

    Returns:
        The model.
    """
    return read(_mock_files(tmp_path_factory.mktemp("mock")))


def test_the_deployment_reads_back_with_every_connection_its_topology_declares(configuration: str, tmp_path: Path):
    """A configuration's deployment: every connection read, the pattern graphs' included.

    Every connection end is an instance of the model, of a component it defines. Each GNC member's
    connections show F´'s pattern graphs were read: a member with commands registers with the
    dispatcher and is sent commands by it, one with channels reaches the ground link and the clock,
    and one with parameters reads PrmDb. Every algorithm instance is a member its rate groups run,
    and the sub-topology's tick comes in at its rate group driver.

    Args:
        configuration: the configuration.
        tmp_path: where the deployment's topology is rendered.
    """
    model = read(fpp_files(configuration, tmp_path))
    connections = model.topologies[f"WiseFsw.{configuration}Fsw"]

    assert connections
    for c in connections:
        assert c.from_instance in model.instances, c
        assert c.to_instance in model.instances, c
    for instance in model.instances.values():
        assert instance.component in model.components, instance.name
    flown = [member for group in members(model, configuration).values() for member in group]
    assert flown
    for member in flown:
        component = model.components[member.component]
        targets = {(c.to_instance, c.to_port) for c in connections if c.from_instance == member.name}
        sent = {(c.from_instance, c.from_port) for c in connections if c.to_instance == member.name}
        if component.commands:
            assert ("CdhCore.cmdDisp", "compCmdReg") in targets, member.name
            assert ("CdhCore.cmdDisp", "compCmdSend") in sent, member.name
        if component.channels:
            assert ("CdhCore.tlmSend", "TlmRecv") in targets, member.name
            assert ("WiseFsw.simTime", "timeGetPort") in targets, member.name
        if component.parameters:
            assert ("WiseFsw.prmDb", "getPrm") in targets, member.name
    names = {member.name for member in flown}
    algorithms = {
        name
        for name, instance in model.instances.items()
        if name.startswith(f"{configuration}.") and instance.component in algorithm_components()
    }
    assert algorithms <= names
    tick = model.ports[f"{configuration}.Gnc.tickIn"]
    assert model.instances[tick.instance].component == "Svc.RateGroupDriver"
    assert tick.port == "CycleIn"


def test_an_imported_sub_topology_s_connections_are_the_deployment_s_in_port_order(mock: Model):
    """The deployment holds the imported group's connections, ordered by their from-numbers.

    The sub-topology's ports are read as the instance port each exposes, keyed `<topology>.<port>`;
    the framework's sub-topologies' ports are read beside it.

    Args:
        mock: the mock model.
    """
    assert mock.topologies["Top.Deploy"] == (
        Connection("Gnc.rg", "RateGroupMemberOut", 0, "Gnc.nav", "schedIn", 0),
        Connection("Gnc.rg", "RateGroupMemberOut", 1, "Gnc.ctrl", "schedIn", 0),
        Connection("Gnc.rg", "RateGroupMemberOut", 2, "Gnc.log", "schedIn", 0),
        Connection("Top.drv", "tickOut", 0, "Gnc.rg", "CycleIn", 0),
    )
    assert mock.topologies["Gnc.Gnc"] == mock.topologies["Top.Deploy"][:3]
    assert mock.instances["Gnc.rg"] == Instance("Gnc.rg", "Gnc.RateGroup", 0x4000)
    assert mock.instances["Top.drv"] == Instance("Top.drv", "Top.Driver", 0x100)
    assert mock.ports["Gnc.Gnc.tickIn"] == TopologyPort("Gnc.rg", "CycleIn")


def test_numeric_constants_are_read_by_qualified_name_and_others_are_not(mock: Model):
    """Integer and float constants are read, the framework's too; strings and bools are not.

    Args:
        mock: the mock model.
    """
    assert mock.constants["Gnc.navDivider"] == 1
    assert isinstance(mock.constants["Gnc.navDivider"], int)
    assert mock.constants["Gnc.gain"] == 2.5
    assert "Gnc.label" not in mock.constants
    assert "Gnc.enabled" not in mock.constants
    assert isinstance(mock.constants["FW_COM_BUFFER_MAX_SIZE"], int)


def test_annotations_are_read_pre_lines_then_post_lines(mock: Model):
    """A definition's `@` lines, then its `@<` lines; one with none has an empty tuple.

    Args:
        mock: the mock model.
    """
    assert mock.annotations["Gnc.nav"] == (
        "pre-annotation on instance nav",
        "post-annotation on instance nav",
    )
    assert mock.annotations["Gnc.Nav"] == (
        "A navigation component",
        "provides: SRS010 free text, with spaces",
    )
    assert mock.annotations["Gnc.navDivider"] == ("nav runs every tick",)
    assert mock.annotations["Gnc.Reading"] == ("One IMU reading",)
    assert mock.annotations["Gnc.Gnc"] == ("GNC sub-topology",)
    assert mock.annotations["Top.Deploy"] == ("The deployment",)
    assert mock.annotations["Gnc.ctrl"] == ()


def test_types_are_read_with_struct_members_in_declaration_order(mock: Model):
    """Structs keep FPP's member order; enums carry their constants, arrays their size and element.

    Args:
        mock: the mock model.
    """
    assert mock.types["Gnc.Reading"] == Struct(
        "Gnc.Reading",
        (
            Member("rate", "F64", None),
            Member("accel", "F64", 3),
            Member("count", "U32", None),
            Member("label", "string", None),
        ),
    )
    assert mock.types["Gnc.Mode"] == Enum("Gnc.Mode", "U8", {"idle": 0, "running": 3})
    assert mock.types["Gnc.Vector3"] == Array("Gnc.Vector3", 3, "F64")
    assert mock.types["Gnc.Matrix"] == Array("Gnc.Matrix", 3, "Gnc.Vector3")
    assert mock.types["Fw.CmdResponse"] == Enum(
        "Fw.CmdResponse",
        "U8",
        {
            "OK": 0,
            "INVALID_OPCODE": 1,
            "VALIDATION_ERROR": 2,
            "FORMAT_ERROR": 3,
            "EXECUTION_ERROR": 4,
            "BUSY": 5,
            "CLEARED": 6,
            "DISPATCHED_UNTRACKED": 7,
        },
    )
    assert "Gnc.Seconds" not in mock.types


def test_struct_named_gives_the_struct_the_name_names(mock: Model):
    """A struct's qualified name gives that struct.

    Args:
        mock: the mock model.
    """
    assert struct_named(mock.types, "Gnc.Reading") is mock.types["Gnc.Reading"]


def test_struct_named_refuses_an_enum_naming_it(mock: Model):
    """An enum's qualified name raises, naming the type.

    Args:
        mock: the mock model.
    """
    with pytest.raises(ValueError, match="Gnc.Mode"):
        struct_named(mock.types, "Gnc.Mode")


def test_a_component_s_commands_channels_and_parameters_are_read(mock: Model):
    """Declared commands, channels and parameters, with defaults; F´'s PRM commands are not.

    Args:
        mock: the mock model.
    """
    nav = mock.components["Gnc.Nav"]

    assert nav.name == "Gnc.Nav"
    assert nav.commands == (
        Command("setMode", (Argument("mode", "Gnc.Mode"), Argument("reading", "Gnc.Reading"))),
        Command("reset", (Argument("after", "F64"),)),
    )
    assert nav.channels == (
        Channel("rate", "F64"),
        Channel("mode", "Gnc.Mode"),
        Channel("armed", "bool"),
        Channel("elapsed", "F64"),
    )
    assert nav.parameters == (
        Parameter("gain", "F64", 2.0),
        Parameter("startMode", "Gnc.Mode", "running"),
        Parameter("mounting", "Gnc.Vector3", None),
        Parameter("count", "U32", 7),
        Parameter("armed", "bool", True),
        Parameter("tag", "string", "x"),
    )
    assert [type(p.default) for p in nav.parameters] == [float, str, type(None), int, bool, str]


def test_a_component_s_general_ports_and_its_file_are_read(mock: Model):
    """Each general port in FPP's order, with its size, arguments and type, and the defining file.

    A general port is one that is not a special port; its type is its port type's qualified name.

    Args:
        mock: the mock model.
    """
    assert mock.components["Gnc.RateGroup"].outputs == (
        Port("RateGroupMemberOut", 3, (Argument("ctx", "U32"),), "Gnc.Sched"),
    )
    assert mock.components["Gnc.Nav"].outputs == ()
    assert mock.components["Gnc.RateGroup"].inputs == (Port("CycleIn", 1, (Argument("ctx", "U32"),), "Gnc.Sched"),)
    assert mock.components["Gnc.Nav"].inputs == (Port("schedIn", 1, (Argument("ctx", "U32"),), "Gnc.Sched"),)
    assert mock.components["Gnc.Nav"].file.name == "Gnc.fpp"
    assert mock.components["Gnc.Nav"].file.is_absolute()


def test_a_serial_output_port_reads_with_no_arguments(tmp_path: Path):
    """A `serial` output port, which has no port type, is an output with no arguments or type.

    Args:
        tmp_path: where the mock's model is written.
    """
    gnc = edited(
        GNC,
        (
            "    command recv port cmdIn\n",
            "    output port anyOut: serial\n    command recv port cmdIn\n",
        ),
    )

    nav = read(_mock_files(tmp_path, gnc)).components["Gnc.Nav"]

    assert nav.outputs == (Port("anyOut", 1, (), None),)


def test_a_parameter_with_a_non_scalar_default_fails_naming_it(tmp_path: Path):
    """A default the reader does not convert raises, naming the parameter.

    Args:
        tmp_path: where the mock's model is written.
    """
    gnc = edited(GNC, ("param mounting: Vector3", "param mounting: Vector3 default [1.0, 0.0, 0.0]"))

    with pytest.raises(ValueError, match="mounting"):
        read(_mock_files(tmp_path, gnc))


def test_a_model_fpp_rejects_fails_with_its_stderr(tmp_path: Path):
    """`to-json`'s refusal raises with what it printed.

    Args:
        tmp_path: where the mock's model is written.
    """
    gnc = edited(GNC, ("instance nav: Nav", "instance nav: Navigator"))

    with pytest.raises(RuntimeError, match="Navigator"):
        read(_mock_files(tmp_path, gnc))


@pytest.mark.parametrize("key", ["componentInstanceMap", "componentMap", "topologyMap", "typeMap", "valueMap"])
def test_a_renamed_analysis_key_fails_the_read(tmp_path: Path, key: str):
    """`parse` on output with a top-level analysis key it reads renamed raises, naming the key.

    Args:
        tmp_path: where the mock's model and `to-json`'s output are written.
        key: the analysis key renamed.
    """
    out = tmp_path / "out"
    model = tmp_path / "model"
    out.mkdir()
    model.mkdir()
    command = [str(_FPP), "to-json", "-d", str(out), *map(str, _mock_files(model))]
    subprocess.run(command, check=True, capture_output=True)
    analysis = out / "fpp-analysis.json"
    document = json.loads(analysis.read_text())
    document["analysis"][f"{key}Renamed"] = document["analysis"].pop(key)
    analysis.write_text(json.dumps(document))

    with pytest.raises(KeyError, match=key):
        parse(out)


@pytest.fixture
def to_json_runs(monkeypatch: pytest.MonkeyPatch) -> list[Any]:
    """Counts the `fpp to-json` runs, which still run.

    Args:
        monkeypatch: wraps `subprocess.run`.

    Returns:
        A list that gains one entry for each `to-json` run.
    """
    runs: list[Any] = []
    run = subprocess.run

    def counting(command: Any, *args: Any, **kwargs: Any) -> Any:
        """Notes a `to-json` run, then runs it.

        Args:
            command: the command.
            *args: its other arguments.
            **kwargs: its keywords.

        Returns:
            What `subprocess.run` returns.
        """
        runs.extend(command[:1] if "to-json" in command else [])
        return run(command, *args, **kwargs)

    monkeypatch.setattr(fpp_model.subprocess, "run", counting)
    return runs


class TestReadCache:
    """`read` runs `fpp to-json` once for the same files, and again for any change that reaches the model."""

    @pytest.fixture(autouse=True)
    def _setup(self, tmp_path: Path, to_json_runs: list[Any]) -> None:
        """Holds the directory and the count of `to-json` runs.

        Args:
            tmp_path: where the case's models are written.
            to_json_runs: gains an entry for each `to-json` run.
        """
        self.directory = tmp_path
        self.runs = to_json_runs

    def write_model(self, directory: Path, value: int = 1) -> Path:
        """A model of a component, a constant and an included constant in a subdirectory.

        Args:
            directory: where the model is written.
            value: the constants' value.

        Returns:
            The model's `.fpp` file.
        """
        (directory / "sub").mkdir(parents=True, exist_ok=True)
        main = directory / "main.fpp"
        main.write_text(f'passive component Holder {{}}\nconstant Given = {value}\ninclude "sub/constants.fppi"\n')
        (directory / "sub" / "constants.fppi").write_text(f"constant Answer = {value}\n")
        return main

    def test_the_same_files_read_twice_run_to_json_once(self):
        """A second read of the same files gives the model of the first, without running `to-json`."""
        main = self.write_model(self.directory)

        first, second = read([main]), read([main])

        assert second == first
        assert len(self.runs) == 1

    @pytest.mark.parametrize(
        ("edited_file", "constant"),
        [("main.fpp", "Given"), ("sub/constants.fppi", "Answer")],
        ids=["given-file", "included-file-in-a-subdirectory"],
    )
    def test_an_edited_source_file_gives_the_new_model(self, edited_file: str, constant: str):
        """A change to a file `to-json` read, given or included, is in the next read's model.

        Args:
            edited_file: the file edited, relative to the model's directory.
            constant: the constant the file holds.
        """
        main = self.write_model(self.directory)
        assert read([main]).constants[constant] == 1
        source = self.directory / edited_file
        source.write_text(source.read_text().replace(f"{constant} = 1", f"{constant} = 2"))

        assert read([main]).constants[constant] == 2
        assert len(self.runs) == 2

    def test_the_same_content_at_another_path_is_a_separate_model(self):
        """Two directories of the same content give two models, each holding its own files' paths."""
        directories = [self.directory / "one", self.directory / "two"]
        mains = [self.write_model(directory) for directory in directories]

        models = [read([main]) for main in mains]

        assert [model.components["Holder"].file.parent for model in models] == directories
        assert len(self.runs) == 2

    def test_a_model_fpp_rejects_is_not_cached(self):
        """A model `to-json` rejects raises on each read, and once fixed in place reads."""
        main = self.write_model(self.directory)
        constants = self.directory / "sub" / "constants.fppi"
        constants.write_text("constant Answer = Missing\n")
        with pytest.raises(RuntimeError, match="Missing"):
            read([main])
        with pytest.raises(RuntimeError, match="Missing"):
            read([main])

        self.write_model(self.directory)

        assert read([main]).constants["Answer"] == 1
        assert len(self.runs) == 3


def test_a_configuration_s_model_is_read_once_whether_or_not_the_contract_is_named(
    fprime_configuration: str, to_json_runs: list[Any]
):
    """Leaving the repository's own contract unnamed gives the model already read, without running `to-json`.

    Args:
        fprime_configuration: the configuration, whose F´ build the case needs.
        to_json_runs: gains an entry for each `to-json` run.
    """
    first = configuration_model(fprime_configuration, contract=CONTRACT)
    before = len(to_json_runs)

    second = configuration_model(fprime_configuration)

    assert second == first
    assert len(to_json_runs) == before
