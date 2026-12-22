"""SPIKE probe: the flight software's allocations by phase, and what each drain carried.

Run on a tree: `pytest spike/probe_alloc_test.py -n 0 -s`; prints one JSON line per configuration.
"""

import json
from collections import Counter

NS = 1_000_000_000
STEPS = 200


def test_probe(fsw, prm, parameter_ids, station, fprime_configuration, bus, wire, flight_allocations):
    boot = flight_allocations(lambda: fsw.boot(prm, parameter_ids))
    step = wire(fsw, fprime_configuration, bus)
    first_drain = []
    first = flight_allocations(lambda: (step(NS), first_drain.append(station.telemetry())))
    drains = []

    def later():
        for tick in range(2, STEPS + 2):
            station.uplink("cmdDisp.CMD_NO_OP", {}, tick)
            step(tick * NS)
            station.responses()
            drains.append(station.telemetry())

    after = flight_allocations(later)
    packets = [len(sizes) // 4 for _, sizes in drains]
    nbytes = [len(data) for data, _ in drains]
    out = {
        "configuration": fprime_configuration,
        "boot_flight_allocations": len(boot),
        "boot_by_frame": Counter(a.split(" < ")[0].split(" by ", 1)[1] for a in boot).most_common(),
        "first_step_flight_allocations": first,
        "later_flight_allocations": after,
        "first_drain_packets": len(first_drain[0][1]) // 4,
        "packets_per_drain_max": max(packets),
        "packets_per_drain_min": min(packets),
        "packet_bytes_per_drain_max": max(nbytes),
        "packet_bytes_per_drain_mean": sum(nbytes) / len(nbytes),
    }
    if hasattr(fsw, "spike_stats"):
        out["spike_stats_max_rounds_any_pump_max_post_rounds_frames_hw_bytes_hw"] = fsw.spike_stats()
    print("PROBE " + json.dumps(out))
