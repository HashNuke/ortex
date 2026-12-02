"""Run six alternating pairs of fresh Silero containers and compare their outputs."""
import argparse
import base64
import hashlib
import json
import math
import os
import platform
import statistics
import struct
import subprocess
from pathlib import Path


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for measurements")
    parser.add_argument("--cpuset", help="four logical CPU IDs on the Docker host")
    args = parser.parse_args()
    cpus = args.cpuset
    if cpus is None:
        available = sorted(os.sched_getaffinity(0))
        if len(available) < 4:
            parser.error("four logical CPUs are required")
        cpus = ",".join(map(str, available[:4]))
    image = docker("image", "inspect", "-f", "{{.Id}}", "ortex-intra-op-bench")
    flags = "+S 4:4 +SDcpu 4 +SDio 10 +A 2"
    args.output.mkdir()
    metadata = dict(image=image, cpuset=cpus, memory="2g", erl_flags=flags,
                    kernel=platform.release(), docker=docker("version", "-f", "{{.Server.Version}}"))
    (args.output / "environment.json").write_text(json.dumps(metadata, indent=2) + "\n")
    reference = None
    rows = []
    with (args.output / "trials.jsonl").open("w") as log:
        for pair in range(1, 7):
            for mode in (("auto", "one") if pair % 2 else ("one", "auto")):
                output = docker("run", "--rm", "--platform=linux/amd64", "--network=none",
                                "--cpuset-cpus=" + cpus, "--memory=2g", "--memory-swap=2g",
                                "-e", "ERL_FLAGS=" + flags, image, mode)
                row = json.loads(output.splitlines()[-1])
                raw = base64.b64decode(row.pop("scores"), validate=True)
                scores = [p for (p,) in struct.iter_unpack("<f", raw)]
                if (row["mode"], row["streams"], row["rounds"], len(scores)) != (mode, 25, 104, 2600):
                    raise ValueError("unexpected workload or output length")
                if not all(math.isfinite(p) and 0 <= p <= 1 for p in scores) or max(scores) <= 0.5:
                    raise ValueError("invalid probabilities or no speech detected")
                if reference is None:
                    reference = scores
                difference = max(abs(a - b) for a, b in zip(reference, scores))
                if difference > 1e-5:
                    raise ValueError(f"VAD output changed by {difference}")
                row.update(pair=pair, max_abs_difference=difference,
                           trace_sha256=hashlib.sha256(raw).hexdigest())
                print(json.dumps(row), file=log, flush=True)
                rows.append(row)
                print(f"{pair} {mode}: {row['cpu_us']/1e6:.3f} CPU s, "
                      f"{row['p95_us']/1000:.2f} ms p95, {row['late_rounds']} late", flush=True)
    for mode in ("auto", "one"):
        trials = [r for r in rows if r["mode"] == mode]
        for metric in ("cpu_us", "p95_us", "new_threads", "late_rounds"):
            print(mode, metric, "median", statistics.median(r[metric] for r in trials))


if __name__ == "__main__":
    main()
