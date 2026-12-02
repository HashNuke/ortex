# Silero VAD with 25 concurrent streams

How much CPU does a shared ONNX session use when 25 streams deliver audio every 32 ms? The benchmark compares automatic intra-op threading with a limit of one. Both use the CPU execution provider, graph optimization level 3 and the same `Ortex.run/2` call.

```elixir
Ortex.load("silero.onnx", [:cpu], 3)     # automatic
Ortex.load("silero.onnx", [:cpu], 3, 1)  # one thread per operator
```

## Reproduce

On Linux x86-64 with Docker BuildKit, cgroup v2, Python 3 and four available logical CPUs, run:

```sh
git clone --branch benchmark-onnx-intra-op-threads --single-branch https://github.com/HashNuke/ortex.git
cd ortex/benchmark
docker build --platform linux/amd64 -t ortex-intra-op-bench .
python3 run.py my-results
```

The build pulls Ortex from the [feature branch](https://github.com/HashNuke/ortex/tree/feat/onnx-intra-op-threads) and checks the downloaded Silero v6.2.3 model's checksum. The runner alternates the order across six pairs of fresh offline containers with 2 GiB RAM each. By default it uses the first four CPUs available to the runner. Use e.g. `--cpuset 0,1,2,3` to select four CPUs on the Docker host. Choose a new output directory for each run.

## What is measured

Each stream processes the same 3.3-second recording of “The quick brown fox jumped over the lazy dog,” with its own Silero recurrent state. The image resamples the included 24 kHz mono WAV to 16 kHz. Each trial warms the session, resets the streams and sends 104 frames of 512 new samples to each stream (2,600 inferences). Input preparation and warm-up are outside the timing interval.

- **CPU seconds** count CPU time consumed by the container during the timed replay.
- **p95 round latency** measures from a frame's scheduled arrival until all 25 probabilities are available. A late round exceeds 32 ms. The next round waits for the previous one to finish, so sustained delays can accumulate.
- **Threads added at load** count new OS thread IDs present immediately after opening the shared session.

The runner checks all 2,600 probabilities against the first trial (absolute tolerance 0.00001) and saves per-trial metrics and a probability trace checksum. This workload isolates VAD inference. Full voice-call performance also depends on the surrounding pipeline.

## Recorded results

Four logical CPUs on an AMD EPYC Genoa host, 2 GiB per container. CPU and latency figures are medians across six trials per setting.

| Metric | Automatic | One intra-op thread |
|---|---:|---:|
| Container CPU seconds per replay | 7.71 | 1.34 |
| p95 round latency | 23.42 ms | 5.69 ms |
| Rounds exceeding 32 ms, all trials | 13 / 624 | 0 / 624 |
| OS threads added at model load, each trial | 3 | 0 |

One thread used less CPU and had lower p95 latency in all six pairs. All twelve trials produced bit-identical VAD probabilities. [Per-trial measurements](results/trials.jsonl) · [Environment](results/environment.json)
