# Architecture

The design of the flight software and of what flies it: the parts, what each is responsible for, how they connect, and
where each interface is defined. A decision that shaped the design, with the alternatives it rejected, is an ADR
under [`decisions/`](decisions/README.md); this document states the design that stands.

## Context

WiseGncDesign holds one flight software in two builds, flown in a simulation from
[WiseDynamics](https://github.com/WisewareOrg/WiseDynamics), which `pyproject.toml` pins under
`[tool.uv.sources]`. A build is a WiseDynamics `FswHost` build: the host gives it Basilisk messages by role, takes
actuator commands back by role, and steps it every `period_s` through `boot()` and `tick()`. The flight software runs
at 1 Hz, and the simulation steps its dynamics and samples the IMU at the flight software's period.

A build meets the world at two edges, the ground and the simulation.

```mermaid
flowchart LR
    Ground["Ground<br/>ground.procedures.Ground"]
    Radio["RadioEdge<br/>ground/radio_edge.py"]
    subgraph Build["A build: Python (fsw/python) or F´ (fsw/fprime, flown through lab)"]
        direction LR
        RIO --> CDH_in["CDH"] --> GNC --> CDH_out["CDH"] --> RIO_out["RIO"]
        Platform["platform: clock, tick, tasks"]
    end
    Sim["WiseDynamics FswHost<br/>Basilisk messages by role"]
    Ground <--> Radio <--> Build
    Sim <--> Build
```

- **The ground edge** is `ground.radio_edge.RadioEdge`, the flight software as the ground sees it, in F´'s names and
  values on either build, so one ground procedure and one set of analyzers fly either build. The Python build presents
  it through its CDH. The F´ build presents it through `ground.fprime_station.FprimeStation`, which encodes commands and
  decodes telemetry and events as F´'s ground data system does, against the build's F´ comm stack. Commands, telemetry
  and events cross it; [`fsw/README.md`](../fsw/README.md#radioedge) says what each does.
- **The simulation edge** for the Python build is `fsw.python.FrameRunner`, which `FswHost` hosts. For the F´ build it
  is the lab adapter, `lab.Adapter`, which hosts the F´ deployment inside the simulation's process as the extension
  `_wise_fsw_<configuration>`. The lab is a hardware-in-the-loop rig: bus structs as bytes in and out of the deployment,
  through the lab's bus emulator and `LabBusDriver`. Why the F´ build flies inside the simulation's process is in
  [ADR 0003 rev 4](decisions/0003-fly-the-fprime-flight-software-inside-the-basilisk-process.md), and why the lab meets
  the simulation on bus bytes is in
  [ADR 0006 rev 1](decisions/0006-meet-the-sim-as-a-hardware-in-the-loop-rig-on-bus-bytes.md).

## The partitions

Each build has the same four partitions, and each tick is one frame through them: RIO in, CDH in, GNC, CDH out, RIO
out ([ADR 0005 rev 2](decisions/0005-partition-each-build-into-rio-cdh-gnc-and-platform-one-frame-per-tick.md)).

| Partition | Responsible for | Python build | F´ build |
|---|---|---|---|
| RIO | Bus I/O: reads each sensor role's message as its bus struct, returns each actuator role's command | `fsw/python/rio/` | `fsw/fprime/rio/` (`LabBusDriver`) and the lab's bus emulator |
| CDH | Converts bus structs to GNC structs and back, dispatches commands, logs telemetry, loads the case's parameters | `fsw/python/cdh/` | `Cdh.BusConverter` and `CdhCore` in the deployment; `fsw/fprime/cdh/` (`GroundLink`) |
| GNC | Runs the algorithms of a configuration's GNC sub-topology, in its rate groups' order | `fsw/python/gnc/` | the same sub-topology, in F´ |
| platform | The clock, the tick and the tasks | `fsw/python/platform/` | `fsw/fprime/platform/` (`Cooperative`, `SimTask`, `SimTime`) |

GNC touches neither edge. RIO, CDH and platform name no algorithm, and neither does the lab. An algorithm's code is in
`algorithms/<name>/`, and a configuration reaches its algorithms only through its GNC sub-topology. Each build has its
own CDH.

A configuration is one GNC sub-topology in `fsw/fpp/gnc/`, flown by both builds: `ImuDeadReckoning` and
`WheelSpinning`. A mission names a configuration and a build (`Mission(gnc=…, build=…)`); see the
[README](../README.md#requirements-and-missions).

## The two builds

- **The Python build** runs the algorithms' Python classes through the partitions in `fsw/python/`. It needs no F´ build
  and no compiler. Its dictionary is generated from the FPP model alone, by
  `Dictionary.from_sub_topology(configuration)`, in a temporary directory. It raises no events.
- **The F´ build** is a deployment per configuration, rendered from `fsw/fprime/deployment/Fsw.fpp.in` and built by
  `just fsw` into `lab` as the extension `_wise_fsw_<configuration>`, with the JSON dictionary F´ generates beside it.
  Each case flies a fresh copy of the extension. The deployment holds the F´ framework's components and the
  repository's stand-ins for what a real deployment would have from hardware: `LabBusDriver` for the bus driver,
  `GroundLink` for the radio driver, and `SimTime` for the clock; `fsw/fprime/platform/` runs the deployment's tasks on
  the caller's thread.

The F´ framework is cloned at the tag in `fsw/fprime/fprime-tag`; `docs/development-plan.md` says what the flight C++ is
written to.

## Where each interface is defined

The interfaces between the parts are defined in the repository's FPP model, and both builds are built or checked from it
([ADR 0004 rev 3](decisions/0004-hold-both-builds-to-one-fpp-contract-spoken-in-fprime-s-names.md)). `fsw.codegen.fpp_model`
reads the model in Python by the native `fpp to-json`; `fsw.codegen.deployment.CONTRACT` names its variable parts: the
algorithms' `.fpp` files and the directory of GNC sub-topologies.

| Interface | Defined in |
|---|---|
| The GNC structs and ports between algorithms (`Gnc.ImuReading`, `Gnc.WheelCommand`, vectors, quaternions) | `fsw/fpp/interfaces/Interfaces.fpp` |
| The bus structs and ports between RIO and CDH, each mirroring a Basilisk message | `fsw/fpp/interfaces/Bus.fpp`; held to the message by `fsw/fpp/interfaces/bus_test.py` |
| The pairing of each role's bus struct with its GNC struct | `Cdh.BusConverter`, in `fsw/fpp/interfaces/Cdh.fpp` |
| A role's shared commands, telemetry and parameters (the instance name is the role, such as `nav`) | `.fppi` groups under `fsw/fpp/interfaces/<Role>/` |
| An algorithm's ports, commands, telemetry, parameters and `@ provides: SYS...` claims | `algorithms/<name>/<Name>.fpp` |
| A configuration: its instances, rate groups, connections, `tickPeriod` and the ports it exposes to the partitions | `fsw/fpp/gnc/<Configuration>.fpp` |
| The F´ deployment's shared instances and its rendered topology | `fsw/fprime/deployment/instances.fpp` and `Fsw.fpp.in` |
| The ground's view of a build: commands in, telemetry and events out, by F´'s names | `ground/radio_edge.py` (`RadioEdge`), over each build's generated dictionary |
| The case's parameters | the record `ground/parameters.py` writes, read at boot by each build's CDH |
| The F´ build's Python surface | `lab.Adapter` in `lab/adapter.py`, with the extension stubs `just fsw` writes |

`fsw/mock/` holds a mock contract of the same form, which tests fly through the `contract` argument.

## Where the rest is written

How each part works is in [`fsw/README.md`](../fsw/README.md) and in the docstrings of each module; the requirements are
in [`requirements/`](requirements/); the build environment and the flight C++ rules are in
[`development-plan.md`](development-plan.md).
