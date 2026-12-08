# OSU Micro-Benchmarks regression tests for ULHPC (Aion & Iris)

ReFrame regression tests that measure MPI point-to-point **latency**
(`osu_latency`, 8192 B) and **bandwidth** (`osu_bw`, 1 MiB) between two
MPI ranks placed at different distances in the machine, using OSU
Micro-Benchmarks **7.5** obtained in three ways (generic compilation,
EasyBuild, existing module), all with `foss/2025a` from `env/testing/2025a`.

## Quick start (reproducing our results)

From an access node of the cluster you want to test:

```bash
git clone https://github.com/favy-sparkle/osu-reframe-ulhpc.git osu-reframe
cd osu-reframe
sbatch submit.sh aion        # on Aion   (on Iris: sbatch submit.sh iris)
```

That is all. The full run (30 tests on Aion, 18 on Iris, plus the download
and the two builds) takes about 1-2 hours depending on the queue. When it
ends, `reports/driver-<jobid>.out` finishes with a performance table and,
on Aion, the line:

```
[  PASSED  ] Ran 33/33 test case(s) from 33 check(s) (0 failure(s), 0 skipped, 0 aborted)
```

On Iris: `Ran 21/33 ... (0 failure(s), 12 skipped ...)`; the skipped cases
are the placements Iris does not have (see below).

Quick check (prebuilt module only, about 15 minutes):

```bash
sbatch submit.sh aion -n OSUModuleTest      # expect 10 passed (Iris: 6 passed, 4 skipped)
```

On ULHPC the `module` command is only available on compute nodes, so
`submit.sh` starts a small 1-core driver job that loads
`env/testing/2025a` + ReFrame 4.8.4 and runs every test; ReFrame then
submits one exclusive job per benchmark. Follow progress with
`tail -f reports/driver-<jobid>.out`.

Results: the performance report at the end of `reports/driver-<jobid>.out`,
`reports/run-*.json`, and `perflogs/<system>/batch/*.log`.

Run a subset (extra options are passed to ReFrame):

```bash
sbatch submit.sh aion -n OSUModuleTest                 # only the prebuilt module
sbatch submit.sh aion -n 'OSU.*latency'                # only latency tests
sbatch submit.sh aion -n 'OSUGenericTest.*inter_node'  # one source, one placement
```

Interactively, from inside an allocation:
`salloc -p interactive --qos debug -t 2:00:00 -c 1` then `./run.sh aion`.

## Test matrix

| Dimension | Values |
|---|---|
| Benchmark | `latency` (8192 B, µs), `bw` (1 MiB, MB/s) |
| Placement | `same_l3`, `same_numa`, `cross_numa`, `cross_socket`, `inter_node` |
| Binary source | `OSUModuleTest`, `OSUGenericTest`, `OSUEasyBuildTest` |
| Cluster | `aion`, `iris` (regular CPU nodes, `batch` partition) |

### Placements (core pairs, chosen from hwloc `lstopo` and `lscpu`)

The topology output we used is saved in `topology/`.

| Placement | Aion cores | Iris cores | Path between the ranks |
|---|---|---|---|
| `same_l3` | 0, 1 | – | shared L3 cache (same CCX) |
| `same_numa` | 0, 4 | 0, 2 | same NUMA node (different L3 on Aion) |
| `cross_numa` | 0, 16 | – | same socket, different NUMA node |
| `cross_socket` | 0, 64 | 0, 1 | socket interconnect |
| `inter_node` | 0 / 0 | 0 / 0 | InfiniBand network |

Placements that are not distinct on a cluster are skipped (Iris has one
NUMA node and one L3 cache per socket). Note that Iris numbers its cores
**interleaved** (socket 0 = even cores, socket 1 = odd cores), so on Iris
cores 0 and 1 are on different sockets. Iris tests are pinned to the
Skylake nodes (`--constraint=skylake`).

Ranks are pinned with `srun --cpu-bind=map_cpu:<a>,<b>`; each task is given
half of the node (`--cpus-per-task`) so that any core can be selected, and
nodes are requested `--exclusive` so other jobs do not disturb the result.
For `inter_node`, `--switches=1` asks Slurm for two nodes under the same
InfiniBand leaf switch, so the network path is the same in every run (on Aion,
pairs across leaf switches measure about 4.5 µs instead of 3.9 µs; the switch
map is saved in `topology/aion_switches.txt`).

### Binary sources

| Test | How the binaries are obtained |
|---|---|
| `OSUModuleTest` | prebuilt `perf/OSU-Micro-Benchmarks/7.5-gompi-2025a` |
| `OSUGenericTest` | downloaded and compiled (`configure CC=mpicc && make`) with `toolchain/foss/2025a`, in a compile-only test |
| `OSUEasyBuildTest` | `eb OSU-Micro-Benchmarks-7.5-gompi-2025a.eb --rebuild` with `tools/EasyBuild/5.4.1`, in a compile-only test |

Each source has its own build fixture, so a failing build only affects
its own tests. Builds run once per session on a compute node.

Every job prints `OSU binary: <path>` and the sanity check verifies the
path, so each result is guaranteed to come from the intended source.

## Results (final test setup, 7-8 Dec 2026; mean of 18 runs per case, 6 per source)

| Case | Aion | Iris |
|---|---|---|
| latency, same L3 | 0.58 µs | – |
| latency, same NUMA | 2.25 µs | 1.94 µs |
| latency, other NUMA | 2.32 µs | – |
| latency, other socket | 3.78 µs | 3.78 µs |
| latency, other node | 3.96 µs | 4.47 µs |
| bandwidth, same L3 | 14 823 MB/s | – |
| bandwidth, same NUMA | 12 028 MB/s | 19 861 MB/s |
| bandwidth, other NUMA | 12 215 MB/s | – |
| bandwidth, other socket | 9 673 MB/s | 19 810 MB/s |
| bandwidth, other node | 12 328 MB/s | 12 117 MB/s |

These match the typical Aion values given in the project description
(~2.3 µs intra-node, ~3.9 µs inter-node, ~12 000 MB/s). The three binary
sources stay well inside each other's tolerance band; the per-source values
are in `tests/osu_pt2pt.py` and `results/summary.csv`. Charts: `results/*.png`.

## Reference values

References are defined at the top of `tests/osu_pt2pt.py`, **per cluster,
binary source, benchmark and placement**, as
`placement: (value, tolerance)`:

* value = mean of that source's runs made with the final test setup
  (since 7 Dec 2026, 16:35; earlier development runs stay in `perflogs/`
  but are not used);
* tolerance = max(5 %, 3 x CV), where the coefficient of variation is
  pooled over the three sources of the same case;
* inter-node latency has a minimum tolerance of 20 %: it crosses the shared
  InfiniBand network, where other jobs' traffic and the node pair change it
  by up to ~16 %; real network faults (e.g. TCP fallback) are 3-5x slower;
* the check is one-sided: a test fails only on a degradation (latency
  above value x (1 + tol), bandwidth below value x (1 - tol)).

`analyze_results.py` also replays the measurements against the new
references: all 288 final-setup measurements pass.

To regenerate them after new runs (e.g. after an MPI or firmware update):

```bash
sbatch submit.sh aion --repeat 3            # repeated runs (also on Iris)
# then, on a compute node:
module load env/testing/2025a vis/matplotlib/3.10.3-gfbf-2025a
python3 scripts/analyze_results.py --since 2026-12-07T16:35   # summary.csv, charts, suggested_references.txt
python3 scripts/update_references.py        # copies the new references into the test
```

After a system change, set `--since` to the start of the new runs so that
only measurements of the new state are used.

The values are expected to stay stable as long as the hardware, OpenMPI
5.0.7, the pinning and the exclusive allocation stay the same. They should be
re-measured after changes to OpenMPI / UCX / PMIx, InfiniBand firmware or
drivers, BIOS settings (e.g. AMD NPS mode), or the toolchain (2025b).

## Known issues and workarounds

| Issue | Workaround (already in the code) |
|---|---|
| Iris: segmentation fault in `MPI_Init` (PMIx `gds/shmem2`) | `PMIX_MCA_gds=hash` set for the Iris partition in `config/ulhpc.py` |
| `--export=NONE` in the driver job left `srun` with an empty environment | `export SLURM_EXPORT_ENV=ALL` in `submit.sh` |
| EasyBuild skipped the build because OSU 7.5 is already installed centrally | `--rebuild`, plus the `OSU binary:` sanity check |
| Inter-node latency 4.5-6.2 µs when the two nodes are under different InfiniBand leaf switches or the network is busy | `--switches=1` for `inter_node`, plus a 20 % minimum tolerance (Slurm may still assign two switches) |

## Repository layout

```
config/ulhpc.py               ReFrame configuration (systems, environment, perflogs)
tests/osu_pt2pt.py            The tests: topology, references, fixtures, run tests
submit.sh                     One-command batch launcher (sbatch submit.sh aion|iris)
run.sh                        Runs ReFrame (used by submit.sh, or inside salloc)
scripts/analyze_results.py    Summary table, plots and suggested references
scripts/update_references.py  Copies the suggested references into the test
topology/                     hwloc (lstopo), lscpu and Aion switch map
results/                      Output of the analysis script
perflogs/                     Performance logs written by ReFrame (raw data)
reports/                      Driver logs and JSON run reports (one per run)
```
