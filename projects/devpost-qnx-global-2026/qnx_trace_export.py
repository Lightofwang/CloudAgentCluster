#!/usr/bin/env python3
"""qnx-trace-export: convert QNX traceprinter text output to TraceLens JSONL.

Reads the text produced by `traceprinter -f <file>.kev` (QNX SDP 8.0) and
emits TraceLens JSON Lines events (thread-state / kernel-call / interrupt)
that the TraceLens upload endpoint accepts directly.

Usage:
    traceprinter -f test.kev > test.txt
    python qnx_trace_export.py --input test.txt --format jsonl > qnx-target.trace.jsonl
    # or pipe it:
    traceprinter -f test.kev | python qnx_trace_export.py --format jsonl > qnx-target.trace.jsonl

Input is traceprinter *text* (the .kev binary is decoded by traceprinter,
which ships with the SDP). Capture with `tracelogger -w` (wide mode) so
THREAD lines carry priority/policy; without -w the converter still works,
events just have no priority field.

Mapping (traceprinter -> TraceLens):
    THREAD THRUNNING                -> thread-state RUNNING
    THREAD THREADY / THCREATE       -> thread-state READY
    THREAD THDEAD / THDESTROY       -> thread-state DEAD
    THREAD (all other states)       -> thread-state BLOCKED
    INT_ENTR / INT_EXIT             -> interrupt (entry/exit, duration paired)
    KER_CALL / KER_EXIT             -> kernel-call (entry/exit)
    PROCESS PROCCREATE_NAME etc.    -> name tables only (no event emitted)
    CONTROL TIME                    -> timestamp msb tracking (no event)

Timestamps: traceprinter prints CPU cycle counts. They are converted with
TRACE_CYCLES_PER_SEC from the file header and normalized so the first
emitted event is at 0 ns. (pid, tid) pairs are mapped to sequential
TraceLens thread ids; process/thread names come from PROCCREATE_NAME /
PROCTHREAD_NAME records when present.

Consecutive duplicate states for the same thread are collapsed (the trace
starts with a full state dump that repeats states). Unrecognized lines are
skipped and counted in the stderr summary.
"""

import argparse
import json
import re
import sys
from typing import Any, Dict, Iterator, List, Optional, Tuple

EVENT_LINE_RE = re.compile(
    r"^t:0x(?P<cycles>[0-9a-fA-F]+)\s+CPU:(?P<cpu>\d+)\s+"
    r"(?P<cls>[A-Z_]+)\s*:\s*(?P<rest>.*)$"
)
HEADER_RE = re.compile(r"^\s*(?P<key>TRACE_[A-Z_]+)::\s*(?P<val>.*?)\s*$")
PARAM_RE = re.compile(r"(?P<key>[A-Za-z_][A-Za-z0-9_]*):(?P<val>[^\s]+)")
NAME_PARAM_RE = re.compile(r"^\s*name:(?P<name>.+?)\s*$", re.MULTILINE)
MSB_RE = re.compile(r"msb:0x(?P<msb>[0-9a-fA-F]+)")
IRQ_HEX_RE = re.compile(r"0x(?P<irq>[0-9a-fA-F]+)")

READY_EVENTS = {"THREADY", "THCREATE"}
RUNNING_EVENTS = {"THRUNNING"}
DEAD_EVENTS = {"THDEAD", "THDESTROY"}


class RawEvent:
    __slots__ = ("cycles_hex", "cpu", "cls", "text")

    def __init__(self, cycles_hex: str, cpu: int, cls: str, text: str):
        self.cycles_hex = cycles_hex
        self.cpu = cpu
        self.cls = cls
        self.text = text  # event name + params, incl. continuation lines


def parse_traceprinter(lines: Iterator[str]) -> Tuple[Dict[str, str], List[RawEvent]]:
    """Split traceprinter output into header fields and raw event records."""
    header: Dict[str, str] = {}
    events: List[RawEvent] = []
    current: Optional[RawEvent] = None

    for raw in lines:
        line = raw.rstrip("\n")
        m = EVENT_LINE_RE.match(line)
        if m:
            if current is not None:
                events.append(current)
            current = RawEvent(
                m.group("cycles"), int(m.group("cpu")), m.group("cls"), m.group("rest")
            )
            continue
        hm = HEADER_RE.match(line)
        if hm and current is None:
            header[hm.group("key")] = hm.group("val")
            continue
        if current is not None and line.strip():
            # Continuation line: extra params for the previous event
            # (e.g. ppid/pid/name under PROCCREATE_NAME).
            current.text += "\n" + line.strip()
    if current is not None:
        events.append(current)
    return header, events


def params_of(text: str) -> Dict[str, str]:
    """Extract key:value params from an event's text (first value wins)."""
    out: Dict[str, str] = {}
    for m in PARAM_RE.finditer(text):
        out.setdefault(m.group("key"), m.group("val"))
    return out


def basename(path: str) -> str:
    return path.rstrip("/").rsplit("/", 1)[-1] or path


def convert(header: Dict[str, str], raw_events: List[RawEvent]) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    cps_raw = header.get("TRACE_CYCLES_PER_SEC", "")
    try:
        cycles_per_sec = int(cps_raw)
        if cycles_per_sec <= 0:
            raise ValueError
    except ValueError:
        raise SystemExit(
            "error: TRACE_CYCLES_PER_SEC missing or invalid in traceprinter header; "
            "cannot convert cycle timestamps to nanoseconds."
        )

    # --- pass 1: name tables -------------------------------------------------
    proc_names: Dict[int, str] = {}
    thread_names: Dict[Tuple[int, int], str] = {}
    for ev in raw_events:
        if ev.cls != "PROCESS":
            continue
        p = params_of(ev.text)
        name_m = NAME_PARAM_RE.search(ev.text)
        if "pid" not in p or not name_m:
            continue
        try:
            pid = int(p["pid"])
        except ValueError:
            continue
        name = basename(name_m.group("name"))
        if ev.text.startswith("PROCTHREAD_NAME") and "tid" in p:
            try:
                thread_names[(pid, int(p["tid"]))] = name
            except ValueError:
                pass
        elif ev.text.startswith("PROCCREATE"):
            proc_names[pid] = name

    # --- pass 2: events ------------------------------------------------------
    stats = {"thread-state": 0, "kernel-call": 0, "interrupt": 0, "skipped": 0}
    out: List[Dict[str, Any]] = []

    msb = 0
    last_lsb: Optional[int] = None
    t0_ns: Optional[int] = None

    thread_ids: Dict[Tuple[int, int], int] = {}
    last_state: Dict[Tuple[int, int], str] = {}
    int_open: Dict[Tuple[int, int], List[int]] = {}  # (cpu, irq) -> stack of entry ns

    def cycles_to_ns(hexval: str) -> int:
        nonlocal msb, last_lsb
        value = int(hexval, 16)
        if len(hexval) > 8:
            full = value
            msb = value >> 32
            last_lsb = value & 0xFFFFFFFF
        else:
            if last_lsb is not None and value < last_lsb:
                msb += 1  # lsb rollover without an intervening CONTROL TIME
            last_lsb = value
            full = (msb << 32) | value
        return full * 1_000_000_000 // cycles_per_sec

    def rel_ns(hexval: str) -> int:
        nonlocal t0_ns
        ns = cycles_to_ns(hexval)
        if t0_ns is None:
            t0_ns = ns
        return ns - t0_ns

    def thread_ref(pid: int, tid: int) -> Tuple[int, str, str]:
        key = (pid, tid)
        if key not in thread_ids:
            thread_ids[key] = len(thread_ids) + 1
        proc = proc_names.get(pid, f"pid-{pid}")
        tname = thread_names.get(key, f"{proc}-{tid}")
        return thread_ids[key], tname, proc

    for ev in raw_events:
        text = ev.text
        first_token = text.split(None, 1)[0] if text.split() else ""

        if ev.cls == "CONTROL":
            m = MSB_RE.search(text)
            if m:
                msb = int(m.group("msb"), 16)
            continue

        if ev.cls == "PROCESS":
            continue  # names only, handled in pass 1

        if ev.cls == "THREAD":
            state_event = first_token
            p = params_of(text)
            try:
                pid = int(p["pid"])
                tid = int(p["tid"])
            except (KeyError, ValueError):
                stats["skipped"] += 1
                continue
            if state_event in RUNNING_EVENTS:
                new_state = "RUNNING"
            elif state_event in READY_EVENTS:
                new_state = "READY"
            elif state_event in DEAD_EVENTS:
                new_state = "DEAD"
            else:
                new_state = "BLOCKED"
            key = (pid, tid)
            if last_state.get(key) == new_state and state_event != "THCREATE":
                continue  # collapse consecutive duplicate states
            if state_event == "THCREATE":
                old_state = "DEAD"
            else:
                old_state = last_state.get(key, "READY")
            last_state[key] = new_state
            seq_id, tname, proc = thread_ref(pid, tid)
            event: Dict[str, Any] = {
                "timestamp_ns": rel_ns(ev.cycles_hex),
                "event_class": "thread-state",
                "thread_id": seq_id,
                "thread_name": tname,
                "process": proc,
                "old_state": old_state,
                "new_state": new_state,
                "cpu": ev.cpu,
            }
            if "priority" in p:
                try:
                    event["priority"] = int(p["priority"])
                except ValueError:
                    pass
            out.append(event)
            stats["thread-state"] += 1
            continue

        if ev.cls in ("INT_ENTR", "INT_EXIT"):
            m = IRQ_HEX_RE.search(text)
            if m:
                irq = int(m.group("irq"), 16)
            else:
                digits = re.search(r"\b(\d+)\b", text)
                if not digits:
                    stats["skipped"] += 1
                    continue
                irq = int(digits.group(1))
            entry = ev.cls == "INT_ENTR"
            ts = rel_ns(ev.cycles_hex)
            event = {
                "timestamp_ns": ts,
                "event_class": "interrupt",
                "irq": irq,
                "entry_exit": "entry" if entry else "exit",
                "cpu": ev.cpu,
            }
            stack_key = (ev.cpu, irq)
            if entry:
                int_open.setdefault(stack_key, []).append(ts)
            else:
                stack = int_open.get(stack_key)
                if stack:
                    event["duration_ns"] = ts - stack.pop()
            out.append(event)
            stats["interrupt"] += 1
            continue

        if ev.cls in ("KER_CALL", "KER_EXIT"):
            call_name = first_token
            if not call_name:
                stats["skipped"] += 1
                continue
            p = params_of(text)
            event = {
                "timestamp_ns": rel_ns(ev.cycles_hex),
                "event_class": "kernel-call",
                "call_name": call_name,
                "entry_exit": "entry" if ev.cls == "KER_CALL" else "exit",
                "cpu": ev.cpu,
            }
            try:
                pid = int(p["pid"])
                tid = int(p["tid"])
                seq_id, tname, proc = thread_ref(pid, tid)
                event["thread_id"] = seq_id
                event["thread_name"] = tname
                event["process"] = proc
            except (KeyError, ValueError):
                event["thread_id"] = 0
                event["thread_name"] = "tid-0"
                event["process"] = "unknown-proc"
            out.append(event)
            stats["kernel-call"] += 1
            continue

        stats["skipped"] += 1

    return out, stats


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        prog="qnx-trace-export",
        description="Convert QNX traceprinter text output to TraceLens JSONL.",
    )
    ap.add_argument("--input", "-i", help="traceprinter text file (default: stdin)")
    ap.add_argument("--output", "-o", help="output JSONL file (default: stdout)")
    ap.add_argument("--format", default="jsonl", choices=["jsonl"],
                    help="output format (only jsonl is supported)")
    ap.add_argument("input_pos", nargs="?", help="input file (positional alternative to --input)")
    args = ap.parse_args(argv)

    in_path = args.input or args.input_pos
    if in_path:
        with open(in_path, "r", encoding="utf-8", errors="replace") as fh:
            header, raw_events = parse_traceprinter(fh)
    else:
        header, raw_events = parse_traceprinter(sys.stdin)

    events, stats = convert(header, raw_events)

    out_fh = open(args.output, "w", encoding="utf-8") if args.output else sys.stdout
    try:
        for event in events:
            out_fh.write(json.dumps(event, ensure_ascii=False) + "\n")
    finally:
        if args.output:
            out_fh.close()

    print(
        "qnx-trace-export: {total} events "
        "(thread-state={ts}, kernel-call={kc}, interrupt={it}), "
        "{sk} lines skipped".format(
            total=len(events),
            ts=stats["thread-state"],
            kc=stats["kernel-call"],
            it=stats["interrupt"],
            sk=stats["skipped"],
        ),
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
