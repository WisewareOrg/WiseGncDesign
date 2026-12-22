"""SPIKE bench: the step's and the ground's wall clock per frame, on fixed bus bytes.

Run on a tree: `pytest spike/bench_step_test.py -n 0 -s`; prints one JSON line per configuration.
"""

import json
import time

NS = 1_000_000_000
STEPS = 5700


def test_bench(booted, station, fprime_configuration, bus, wire):
    step = wire(booted, fprime_configuration, bus)
    step(NS)
    station.telemetry()
    t_step = t_take = 0.0
    drains = []
    for tick in range(2, STEPS + 2):
        t0 = time.perf_counter()
        step(tick * NS)
        t1 = time.perf_counter()
        drains.append(station.telemetry())
        t2 = time.perf_counter()
        t_step += t1 - t0
        t_take += t2 - t1
    t0 = time.perf_counter()
    decoded = station.decode(drains)
    t_decode = time.perf_counter() - t0
    # The same downlink taken once at the end, as a drain the ground takes after its procedure returns.
    big = None
    if hasattr(booted, "spike_stats"):
        from fprime_gds.common.communication.framing import FpFramerDeframer

        for tick in range(STEPS + 2, 2 * STEPS + 2):
            step(tick * NS)
        framed, _ = booted.telemetry()
        t0 = time.perf_counter()
        packets, _, _ = FpFramerDeframer().deframe_all(framed, no_copy=True)
        big = {"frames": len(packets), "bytes": len(framed), "deframe_s": time.perf_counter() - t0}
    print("BENCH " + json.dumps({
        "configuration": fprime_configuration,
        "step_us": 1e6 * t_step / STEPS,
        "take_us": 1e6 * t_take / STEPS,
        "decode_ms": 1e3 * t_decode,
        "channels": len(decoded),
        "one_drain_of_a_flight": big,
        "times": dict(booted.spike_times()) if hasattr(booted, "spike_times") else None,
    }))
