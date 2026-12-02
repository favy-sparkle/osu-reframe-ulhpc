# OSU Micro-Benchmarks regression tests for ULHPC (Aion & Iris)

ReFrame regression tests that measure MPI point-to-point **latency**
(`osu_latency`, 8192 B) and **bandwidth** (`osu_bw`, 1 MiB) between two
MPI ranks placed at different distances in the machine, using OSU
Micro-Benchmarks **7.5** obtained in three ways.

## Quick start

From an access node of the cluster you want to test:

```bash
git clone <this-repo-url> osu-reframe
cd osu-reframe
./run.sh aion        # or: ./run.sh iris
```

`run.sh` loads `env/testing/2025a` and ReFrame 4.8.4, then runs every test.
Results are printed as a performance report and stored in
`perflogs/<system>/batch/` and `reports/*.json`.

Run a subset:

```bash
./run.sh aion -n OSUModuleTest                 # only the prebuilt module
./run.sh aion -n 'OSU.*latency'                # only latency tests
./run.sh aion -n 'OSUGenericTest.*inter_node'  # one source, one placement
```

## Test matrix

| Dimension | Values |
|---|---|
| Benchmark | `latency` (8192 B, µs), `bw` (1 MiB, MB/s) |
| Placement | `same_l3`, `same_numa`, `cross_numa`, `cross_socket`, `inter_node` |
| Binary source | `OSUModuleTest`, `OSUGenericTest`, `OSUEasyBuildTest` |
| Cluster | `aion`, `iris` (regular CPU nodes, `batch` partition) |

### Placements (core pairs, chosen from `lstopo` / `lscpu`)

| Placement | Aion cores | Iris cores | Path between the ranks |
|---|---|---|---|
| `same_l3` | 0, 1 | – | shared L3 cache (same CCX) |
| `same_numa` | 0, 4 | 0, 1 | same NUMA node, different L3 on Aion |
| `cross_numa` | 0, 16 | – | same socket, different NUMA node |
| `cross_socket` | 0, 64 | 0, 14 | socket interconnect |
| `inter_node` | 0 / 0 | 0 / 0 | InfiniBand network |

Placements that are not distinct on a cluster are skipped (Iris has one
NUMA node and one L3 cache per socket).

Ranks are pinned with `srun --cpu-bind=map_cpu:<a>,<b>`; each task is given
half of the node (`--cpus-per-task`) so that any core can be selected, and
nodes are requested `--exclusive` so other jobs do not disturb the result.

### Binary sources

| Test | How the binaries are obtained |
|---|---|
| `OSUModuleTest` | prebuilt `perf/OSU-Micro-Benchmarks/7.5-gompi-2025a` |
| `OSUGenericTest` | downloaded and compiled (`configure CC=mpicc && make`) with `toolchain/foss/2025a` |
| `OSUEasyBuildTest` | `eb OSU-Micro-Benchmarks-7.5-gompi-2025a.eb` with `tools/EasyBuild/5.4.1` |

Each source has its own build fixture, so a failing build only affects
its own tests. Builds run once per session on a compute node.

## Repository layout

```
config/ulhpc.py        ReFrame configuration (systems, environment, perflogs)
tests/osu_pt2pt.py     The tests: topology, references, fixtures, run tests
run.sh                 One-command launcher
reports/               JSON run reports (one per run)
perflogs/              Performance logs written by ReFrame
```

## Reference values

References and tolerances are defined at the top of `tests/osu_pt2pt.py`
(`REFERENCES`, `TOLERANCE`). See the report for how they were obtained.
