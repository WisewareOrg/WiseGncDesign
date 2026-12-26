# Flight software

`fsw` is the flight software. A configuration, a GNC sub-topology of algorithms from
`algorithms`, flies in a simulator as `fsw.python`, its Python build, or as `lab`, its F´ build.

The ground, `ground.procedures.Ground`, runs the scenario's procedure against either build's
radio edge and records the flight; [RadioEdge](#radioedge) says which build presents it.

## The Python build

`fsw.python.FrameRunner(configuration, prm_path, components)` is a configuration's Python build,
the build WiseDynamics' `FswHost` hosts: the harness flies `FswHost(build, vehicle)`, which boots
it at reset and ticks it every `period_s` with each role's Basilisk message. `components` are the
algorithms' classes, each named as its FPP component. A keyword-only `contract`, a
`fsw.codegen.deployment.Contract` of algorithm `.fpp` files and a directory of GNC sub-topologies,
defaults to the repository's, `CONTRACT`; a test flies a mock contract through it, and
`fsw.codegen.fpp_types.load(contract)` generates that contract's tuples beside the repository's.
Each tick is one frame through the partitions
of [ADR 0005 rev 2](../docs/decisions/0005-partition-each-build-into-rio-cdh-gnc-and-platform-one-frame-per-tick.md),
in `fsw/python/<partition>/`, and FPP gives each its structure:

- **platform** runs the frame. Its `period_s` is the sub-topology's base tick, the FPP constant
  `tickPeriod`, which `fsw.codegen.deployment.tick_period` reads, and `platform.rates` runs each
  rate group `<stem>RateGroup` every `<stem>Divider`-th tick, counting ticks as F´'s
  `Svc.RateGroupDriver` does.
- **RIO** reads each sensor role's message as its bus struct, copying it each tick into a buffer
  bound to the message at the first tick, whose read-only arrays GNC gets: an input is valid for
  its tick, so GNC copies what it keeps. It returns the actuator commands: for each actuator role
  GNC wrote in the frame, the role's `messaging.<Name>Payload` of the message its bus struct
  mirrors, made once and written each tick; a role GNC did not write is absent, and keeps its last
  command on the vehicle. Neither direction allocates per tick.
- **CDH** dispatches each command by name to its algorithm's method of that name, with F´'s
  responses, converts each sensor role's bus struct to its GNC input and each actuator role's GNC
  output to its bus struct, passing the arrays through uncopied, logs every telemetry write tagged
  with the tick's time, and reads each
  algorithm's parameters from the case's record at boot. Its
  `GroundLink` holds what the ground uplinks and drains, and the frame runner presents the radio
  edge through it. `Cdh.BusConverter` in `fsw/fpp/interfaces/Cdh.fpp` pairs each role, as its
  annotation states, and a configuration takes the roles its sub-topology exposes
  (`fsw.codegen.roles.taken`).
- **GNC** runs the sub-topology's algorithms in its rate groups' order, routing each output to the
  input it is wired to, and returns what its members wrote on the sub-topology's output ports.

Each module's docstrings say what it refuses. An algorithm's `step(t, ...)` takes a keyword per data
input, named as the input port without its `In`, in the input's FPP type, a sensor input's arrays
read-only, and returns its `<Name>Outputs` and `<Name>Telemetry` tuples; its command methods return
its `<Name>Telemetry` or `None`, and raise `fsw.python.cdh.commands.RefusedError` to refuse the command.
Frames and mountings belong to the algorithm.

## RadioEdge

`ground.radio_edge.RadioEdge` is the flight software as the ground sees it, in F´'s names and
values on either build, so one procedure and one set of analyzers fly either build. Its docstrings
say what crosses it.

The Python build presents the radio edge itself, through its CDH. The F´ build presents it through
the F´ ground station, `ground.fprime_station.FprimeStation`, on the lab adapter's pins: the only
F´ packet codec in the repository and the part F´'s real ground data system replaces. F´ frames
exist only between it and the configuration's extension, `_wise_fsw_<configuration>`. The F´ build's
comm stack, `CdhCore`'s `tlmSend` and `events` through `ComFprime`, downlinks telemetry as
SRS007<!-- Telemetry downlink: every frame --> states and events as
SRS008<!-- Event downlink: every frame --> states, and the station deframes and decodes both; the
ground records each event as SRS009<!-- Event recording: every downlinked event --> states.
`Cdh.GroundLink` is the radio driver stand-in: it hands the ground's bytes to `ComFprime`'s com stub as
they arrive and holds each frame it downlinks until the lab's receiver takes it.

The F´ build is commanded through F´'s own uplink, as F´ v4.4.2 and fprime-gds ship it. This is a
constraint with one viable option ([ADR 0006 rev 1](../docs/decisions/0006-meet-the-sim-as-a-hardware-in-the-loop-rig-on-bus-bytes.md)'s
stand-in rule and [ADR 0004 rev 3](../docs/decisions/0004-hold-both-builds-to-one-fpp-contract-spoken-in-fprime-s-names.md)'s
station), so it has no ADR of its own. The station encodes each command with fprime-gds's `CmdEncoder` and
frames it as fprime-gds's uplinker does, as SRS011<!-- Command uplink: as sent --> states. The frames reach
`CdhCore`'s dispatcher through `ComStub`, `FrameAccumulator`, `FprimeDeframer` and `FprimeRouter`, wired as
F´'s Ref deployment wires them; the router's file and unknown-data outputs are unconnected, so there is no
file uplink. The station reads each command's end from the dispatcher's end events, each answering the oldest
pending command of its opcode, as fprime-gds pairs them. Its answers and refusals are as
SRS012<!-- Command response: by the next frame's end -->,
SRS013<!-- Command end: its response or no answer --> and
SRS014<!-- Command refusal: at the ground --> state.

The Python build raises no events: its `FrameRunner.events` returns `[]` and its run files hold no
`events/` datasets.

Each build also has `build`, its build identity, which the harness records in the flight's
`flight.json`, as
[ADR 0003 rev 4](../docs/decisions/0003-fly-the-fprime-flight-software-inside-the-basilisk-process.md)
records. How commands and telemetry travel between the ground and each build, and why every
write is pushed rather than sampled, is in
[ADR 0004 rev 3](../docs/decisions/0004-hold-both-builds-to-one-fpp-contract-spoken-in-fprime-s-names.md);
the F´ build's uplink is the constraint record above.

### Operating limits

The F´ queues are stock, so the build holds the requirements above only within these limits:

| Limit | When it is broken |
|---|---|
| Send fewer than 10 commands (`CdhCoreConfig::QueueSizes::cmdDisp`) to one copy between two of its steps (`Ground.send` sends one per frame) | the dispatcher's queue reaches its depth and the pins end the run, naming the queue (the 11th would be dropped by F´) |
| In a frame of several commands, expect the run to end if their events together fill a queue | the pins end the run, naming the queue; SRS012<!-- Command response: by the next frame's end --> excuses such a frame |
| Set at most one event ID filter (`CdhCore.events.SET_ID_FILTER`) at a time | `DUMP_FILTER_STATE` alone fills the events queue (one event per `EventManager.FilterSeverity` value, 6, and one per filter), and the pins end the run |
| Load only parameter files that hold the deployment's own parameters (such as one `PRM_SAVE_FILE` wrote) | each record past the database's free slots logs `PrmDbFull`, which can fill the events queue and end the run |
| Give `PRM_LOAD_FILE` a file name of at most 239 bytes (`FileNameStringSize`, 240, less the terminator) | a name of 240 bytes is received whole but PrmDb cannot open it: answered `EXECUTION_ERROR` with `PrmFileReadError(OPEN)` |
| Power-cycle a copy (`Adapter.boot`) only once every command sent to it is answered | a command left pending is never answered and stays first in line for its opcode, so each later command of that opcode is answered against its predecessor and is itself reported as no answer, for the rest of the run |
| Do not filter the `COMMAND` severity (`CdhCore.events.SET_EVENT_FILTER`) or the dispatcher's end events (`SET_ID_FILTER` on `OpCodeCompleted`, `OpCodeError` or `InvalidCommand`) | the station's only answer to a command is those events, so each command sent while they are filtered goes unanswered though F´ ran it, and after the filter is lifted each later command of that opcode is answered against its predecessor and is itself reported as no answer, for the rest of the run |
| Send no command through another sender to the same copy while the station waits on one of the same opcode | the station cannot tell the two apart by their events, as fprime-gds cannot: an answer is reported against the wrong command, and the one left over stays first in line for its opcode, so each later command of that opcode is answered against its predecessor and is itself reported as no answer, for the rest of the run |

## Example: fly the dead reckoner against a simulated spacecraft

This example runs in a notebook or at a prompt, with the environment `just pinned` installs. It
builds WiseDynamics' `Leo500` scenario on an IMU spacecraft at its nominal configuration,
writes the case's parameter record from the notebook's `parameters(scenario, vehicle)` under nav's qualified
instance, as the harness does beside each run file, and boots the `ImuDeadReckoning` configuration's
Python build idle with the values it reads back from the record, hosted on that vehicle by
WiseDynamics' `FswHost` as the harness hosts it. A ground procedure gives nav its state from
tracking at t = 0, and the run lasts one minute, with the dynamics, the IMU and the dead reckoner
all stepping at 1 Hz. The ground's record is then compared with the vehicle's truth:

```python
>>> import tempfile
>>> from pathlib import Path
>>> import numpy as np
>>> from wise_dynamics.basilisk import FswHost, ImuSpacecraft
>>> from wise_dynamics.basilisk.scenarios.leo500 import Leo500
>>> from algorithms.imu_dead_reckoning import ImuDeadReckoner, parameters
>>> from fsw.python import FrameRunner
>>> from ground.parameters import write
>>> from ground.procedures import Ground
>>> vehicle = ImuSpacecraft()
>>> scenario = Leo500(vehicle)
>>> scenario.vehicle is vehicle
True
>>> case = tempfile.TemporaryDirectory()
>>> path = Path(case.name) / "run_0000.prm.json"
>>> record = write({"ImuDeadReckoning.nav": parameters(scenario, vehicle)}, path)
>>> fsw = FrameRunner("ImuDeadReckoning", record, (ImuDeadReckoner,))
>>> async def procedure(ground):
...     truth = ground.truth()
...     await ground.send(
...         "nav.initNavState",
...         epoch=ground.now_s,
...         attitude=truth["q_BN"],
...         position=truth["r_N"],
...         velocity=truth["v_N"],
...     )
>>> ground = Ground(procedure, fsw, vehicle.tracking(), scenario.stop_ground)
>>> datasets = scenario.run(FswHost(fsw, vehicle), {}, duration_s=60.0, ground=ground)
>>> ground.command_log[0]["response"]
'OK'
>>> written = ground.telemetry_datasets()
>>> written["tlm/nav.navState"][0][:3].tolist()
['propagated', 'propagated', 'propagated']
>>> times = written["tlm_t/nav.bodyEciPos"][0]
>>> float(times[0]), float(times[-1]), len(times)
(1.0, 60.0, 60)
>>> truth_r_N, _ = datasets["truth/r_N"]
>>> bool(np.linalg.norm(written["tlm/nav.bodyEciPos"][0][-1] - truth_r_N[-1]) < 1.0)
True
>>> case.cleanup()

```

`fsw/readme_test.py` runs this example.

## Adding an algorithm

Write the algorithm as the package `algorithms/<folder>/`, with its `__init__.py` and its component
model, `<Name>.fpp`, beside its notebook, `<folder>.py`: the ports its GNC sub-topology wires, the
commands and telemetry it implements, its parameters, and an `@ provides: SYS...` line per
capability it claims. Its class, in the notebook, is named as the component and takes its
`<Name>Parameters`; its `step` and command methods are as [the Python build](#the-python-build)
says. Its notebook's `parameters(scenario, vehicle)` gives its `<Name>Parameters` tuple for a case, which
the ground writes as the case's record, keyed by the algorithm's instance in its GNC sub-topology;
a component without parameters needs none. A mission flies a configuration by name,
`Mission(gnc=…, build=…)`, and finds the class and `parameters` in the notebook by the
component's name, importing the notebook as `algorithms.<folder>.<folder>`.

## The dictionary

`fsw.codegen.dictionary.Dictionary` reads an F´ JSON dictionary, F´'s published form of the FPP
model, and names its entries `<instance>.<entry>` with the instance's module dropped. It holds
values to the model's types and leaves the bytes to the F´ ground station. `Dictionary.arguments`
holds a command's arguments to its parameters' types. A channel's type is a primitive, an enum or
an array, such as `nav.bodyEciPos`, a `Gnc.Vector3`. `Channel.pack_many` packs a batch a Python
algorithm wrote into the array the station decodes F´'s writes into; a written value that F´ would
not pack into the channel's type fails, naming the channel.

A role's shared entries are `.fppi` groups under `fsw/fpp/interfaces/<Role>/`, which a
component's `.fpp` includes; the instance name is the role, so nav's entries are `nav.*` in every
build. A Python build's dictionary comes from FPP alone:
`Dictionary.from_sub_topology(configuration)` generates the configuration's, a deployment
importing its GNC sub-topology, its rate groups' entries beside its algorithms', run through
`fpp-to-dict` in a temporary directory against the F´ framework clone `just pinned` or `just local`
fetches. Nothing is compiled, nothing is written in the tree, and each content of the model is
generated once per process. `Dictionary.from_component(model, instance)` generates one
component's alike, instanced alone, for mocks and tests:

```python
>>> from fsw.codegen.dictionary import Dictionary
>>> dictionary = Dictionary.from_sub_topology("ImuDeadReckoning")
>>> position = dictionary.channel("nav.bodyEciPos")
>>> position.units
'm'
>>> position.pack_many([[6871.0e3, 0.0, 0.0], [6871.0e3, 1.0, 0.0]]).shape
(2, 3)

```

`fsw/codegen/dictionary_test.py` asserts that every algorithm's GNC instance, in its configuration's
generated dictionary, has WiseFsw's entries, IDs aside, and WiseFsw's parameter IDs, so the two
builds are held to one contract. The reasoning is in
[ADR 0004 rev 3](../docs/decisions/0004-hold-both-builds-to-one-fpp-contract-spoken-in-fprime-s-names.md).

The bus structs are in `fsw/fpp/interfaces/Bus.fpp`, and `bus_test.py` beside it holds each to its
Basilisk message. The reasoning is in
[ADR 0006 rev 1](../docs/decisions/0006-meet-the-sim-as-a-hardware-in-the-loop-rig-on-bus-bytes.md).

## The FPP model

`fsw.codegen.fpp_model` is the one module that reads FPP's model in Python: `read(files)` runs
the native `fpp` binary inside the `fprime_fpp` package, `fpp to-json`, into a temporary directory,
and returns a `Model` of named tuples by qualified name: instances with their base IDs, each
topology's connections with both port numbers resolved, the instance port each topology port
exposes, numeric constants, struct, enum and array types, each component's commands, channels,
parameters and general output and input ports with the file that defines it, and annotations. It
needs no compiler, no Java and no F´ build, only the model's `.fpp` files, F´'s framework files
among them from the clone `just pinned` or `just local` fetches. `to-json`'s output is unversioned
compiler internals, so a key the module reads that is missing raises `KeyError`. The reasoning is in
[ADR 0004 rev 3](../docs/decisions/0004-hold-both-builds-to-one-fpp-contract-spoken-in-fprime-s-names.md).

## FPP types in Python

`fsw.codegen.fpp_types` is FPP's types as named tuples, generated when it is imported and never
written in the tree, with `converter` between them. Its docstrings say what each FPP type becomes,
which tuples an algorithm's component gets, and how fields are converted; RIO binds a Basilisk
payload once and reads it as its bus struct:

```python
>>> from Basilisk.architecture import messaging
>>> from fsw.codegen.fpp_types import Bus, Gnc, converter
>>> from fsw.python.rio.messages import reader
>>> payload = messaging.IMUSensorMsgPayload()
>>> payload.AngVelPlatform = [0.0, 0.0, 1.0e-3]
>>> read = reader(Bus.ImuSensorMsg)(payload)
>>> bus = read()
>>> reading = converter(Bus.ImuSensorMsg, Gnc.ImuReading)(bus)
>>> reading.angVelPlatform.tolist()
[0.0, 0.0, 0.001]
>>> Gnc.ImuDeadReckonerTelemetry(navState="initialized").bodyEciPos is None
True

```

The reasoning is in
[ADR 0004 rev 3](../docs/decisions/0004-hold-both-builds-to-one-fpp-contract-spoken-in-fprime-s-names.md).

## Warnings and flags

The flight C++ is written to the code standards in the
[development plan](../docs/development-plan.md), which also says what holds each rule. A warning
fails the build; the flags are in `fsw/fprime/CMakeLists.txt`. `lab/allocation_test.py` fails if the
flight software allocates after its first step; an algorithm's `fprime_test.py` holds the steps only
its own commands reach, with the `flight_allocations` fixture.

## The lab adapter

`lab.Adapter(configuration, prm_path, *, contract=CONTRACT)` is a configuration's WiseFsw F´
deployment as a WiseDynamics FSW build, which `FswHost` hosts in the simulation's process, with the
parameters of the case's record at `prm_path`. `just fsw` builds the deployment of each
configuration `fsw.codegen.deployment.fprime_configurations` selects, of the repository's contract
and the test mocks', into `lab` as the extension `_wise_fsw_<configuration>`, with the JSON
dictionary F´ generates for it alongside, `lab.dictionary_path(configuration)`; its CMake target
`_wise_fsw` builds them all, and the extension each C++ utility under `algorithms/utils/` has for
its tests, beside its source. The same build writes the gitignored type stubs `fsw/codegen/fpp_types.pyi`,
`lab/fsw_extension.pyi` and each utility's `_<name>.pyi`.
`just pinned` and `just local` run it as part of their sync, and `just test`, `just fly` and
`just lab` run it first; an adapter built without it says to run `just fsw`. The adapter's
`period_s` is the configuration's `tickPeriod`, the Python build's, so the two builds fly at one
rate.

The adapter is lab equipment, as a hardware-in-the-loop rig is, and each piece's docstring says how
it works:

- `lab.power_cycle` loads a fresh copy of the configuration's extension for each case, which the
  adapter's `boot` boots on the case's `.dat`, made by `ground.parameters.dat` when the adapter is
  constructed.
- `lab.bus_emulator` writes a sensor's Basilisk message as the bytes F´ serializes its bus struct
  to, and reads an actuator's bytes back, from `fsw/fpp/interfaces/Bus.fpp`: each payload type's
  copy is planned once, and each payload is bound to its buffer once, so a tick only copies.
- `LabBusDriver`, in `fsw/fprime/rio/`, takes those bytes into the deployment and out of it,
  through a fixed receive and transmit buffer per bus port that the adapter's `boot` makes: nothing
  on the bus is allocated after boot.
- `Cdh.BusConverter`, which `fsw.codegen.bus_converter` generates, converts each bus struct to its
  GNC struct and back, by the field rule the Python build's converter follows.
- `fsw.codegen.deployment.render` renders each configuration's deployment, `WiseFsw.<Cfg>Fsw`, from
  `fsw/fprime/deployment/Fsw.fpp.in` at configure time, and `fpp_files` lists its FPP files for
  `fpp_model.read`. Each GNC sub-topology exposes the port `tickIn` and a port per role it takes,
  `<role>In` for a sensor and `<role>Out` for an actuator, so an added sensor or actuator is FPP
  declarations alone; the shared instances are in `fsw/fprime/deployment/instances.fpp`.
- `ground.fprime_station.FprimeStation` is the F´ build's radio edge on the adapter, which takes
  its `period_s` from it.

The health telemetry of the rate groups, `CdhCore` and the comm stack is recorded with every other
channel; the deployment links F´'s stub `Os::RawTime`, so the rate groups' cycle times read 0. Each
case flies a fresh copy of the deployment, so every case reproduces its rate-group datasets from the
seed, as it does nav's.

The reasoning is in
[ADR 0003 rev 4](../docs/decisions/0003-fly-the-fprime-flight-software-inside-the-basilisk-process.md),
[ADR 0004 rev 3](../docs/decisions/0004-hold-both-builds-to-one-fpp-contract-spoken-in-fprime-s-names.md),
[ADR 0005 rev 2](../docs/decisions/0005-partition-each-build-into-rio-cdh-gnc-and-platform-one-frame-per-tick.md)
and [ADR 0006 rev 1](../docs/decisions/0006-meet-the-sim-as-a-hardware-in-the-loop-rig-on-bus-bytes.md).
