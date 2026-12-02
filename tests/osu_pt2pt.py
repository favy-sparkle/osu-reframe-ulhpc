"""ReFrame regression tests: MPI point-to-point latency and bandwidth with
the OSU Micro-Benchmarks 7.5 on the ULHPC clusters Aion and Iris.

Test matrix
-----------
* benchmark : osu_latency (8192 B)  |  osu_bw (1 MiB)
* placement : where the two MPI ranks are pinned (see TOPOLOGY)
* source    : how the OSU binaries are obtained
    - OSUModuleTest    : prebuilt module perf/OSU-Micro-Benchmarks/7.5-gompi-2025a
    - OSUGenericTest   : compiled from source with foss/2025a (mpicc)
    - OSUEasyBuildTest : built with EasyBuild (OSU-Micro-Benchmarks-7.5-gompi-2025a.eb)

Each source has its own build fixture, so a failure in one build method
never affects the tests of the other two.
"""

import os

import reframe as rfm
import reframe.utility.sanity as sn


OSU_VERSION = '7.5'
OSU_TARBALL = f'osu-micro-benchmarks-{OSU_VERSION}.tar.gz'
OSU_URL = f'https://mvapich.cse.ohio-state.edu/download/mvapich/{OSU_TARBALL}'

# One message size per benchmark, as required by the project.
MESSAGE_SIZE = {'latency': 8192, 'bw': 1048576}
UNIT = {'latency': 'us', 'bw': 'MB/s'}

# Node topology and the core pair used for each placement.
# Aion (from lscpu/lstopo): 2 sockets x 4 NUMA nodes x 16 cores;
# inside a NUMA node, groups of 4 cores share one L3 cache (CCX).
#   NUMA0 = 0-15, NUMA1 = 16-31, ..., NUMA4 = 64-79 (first NUMA of socket 1)
TOPOLOGY = {
    'aion': {
        'cores_per_node': 128,
        'pairs': {
            'same_l3':      (0, 1),    # same CCX: shared L3 cache
            'same_numa':    (0, 4),    # same NUMA node, different L3
            'cross_numa':   (0, 16),   # same socket, different NUMA node
            'cross_socket': (0, 64),   # different sockets
            'inter_node':   (0, 0),    # one rank on each of two nodes
        },
    },
    # Iris: 2 sockets x 14 cores, one NUMA node (and one L3) per socket, so
    # 'same_l3' and 'cross_numa' are not distinct cases there.
    # TODO: confirm the core numbering with lscpu on an Iris node.
    'iris': {
        'cores_per_node': 28,
        'pairs': {
            'same_numa':    (0, 1),
            'cross_socket': (0, 14),
            'inter_node':   (0, 0),
        },
    },
}

# Reference values (mean of repeated runs) per system, benchmark, placement.
# Aion values: first measurements with the prebuilt module, 2 Dec 2026.
# TODO: replace with the mean of repeated runs and add Iris values.
REFERENCES = {
    'aion': {
        'latency': {
            'same_l3': 0.57, 'same_numa': 2.25, 'cross_numa': 2.31,
            'cross_socket': 3.77, 'inter_node': 3.9,
        },
        'bw': {
            'same_l3': 14664, 'same_numa': 11715, 'cross_numa': 12033,
            'cross_socket': 9534, 'inter_node': 12000,
        },
    },
    'iris': {'latency': {}, 'bw': {}},
}

# Allowed relative deviation from the reference (refined from the
# run-to-run variability measured in the report).
TOLERANCE = {'latency': 0.15, 'bw': 0.15}


# --------------------------------------------------------------------------
# Fixtures: obtaining the binaries
# --------------------------------------------------------------------------

class fetch_osu(rfm.RunOnlyRegressionTest):
    """Download the OSU 7.5 source tarball once per session (login node)."""

    descr = 'Fetch OSU Micro-Benchmarks source'
    local = True
    executable = 'wget'
    executable_opts = ['-q', OSU_URL]

    @sanity_function
    def validate_download(self):
        return sn.assert_eq(self.job.exitcode, 0)


class build_osu_generic(rfm.CompileOnlyRegressionTest):
    """Generic compilation: ./configure CC=mpicc CXX=mpicxx && make."""

    descr = 'Build OSU from source with foss/2025a'
    build_system = 'Autotools'
    build_locally = False          # build on a compute node (same CPU arch)
    build_time_limit = '30m'
    build_prefix = variable(str)
    osu_src = fixture(fetch_osu, scope='session')

    @run_before('compile')
    def prepare_build(self):
        tarball = os.path.join(self.osu_src.stagedir, OSU_TARBALL)
        self.build_prefix = OSU_TARBALL[:-len('.tar.gz')]
        self.prebuild_cmds = [
            f'cp {tarball} {self.stagedir}',
            f'tar xzf {OSU_TARBALL}',
            f'cd {self.build_prefix}',
        ]
        self.build_system.config_opts = ['CC=mpicc', 'CXX=mpicxx']
        self.build_system.max_concurrency = 8

    @sanity_function
    def validate_build(self):
        return sn.assert_not_found(r'\berror\b', self.stderr)


class build_osu_easybuild(rfm.CompileOnlyRegressionTest):
    """EasyBuild compilation of the official easyconfig into the stage dir."""

    descr = 'Build OSU with EasyBuild (gompi/2025a)'
    build_system = 'EasyBuild'
    build_locally = False
    build_time_limit = '30m'
    modules = ['tools/EasyBuild/5.4.1']

    @run_before('compile')
    def prepare_build(self):
        self.build_system.easyconfigs = [
            f'OSU-Micro-Benchmarks-{OSU_VERSION}-gompi-2025a.eb'
        ]
        # Use the ULHPC module naming scheme so the existing
        # toolchain/gompi/2025a module is recognised as installed and
        # only OSU itself gets built.
        self.build_system.options = [
            '--robot',
            '--module-naming-scheme=CategorizedModuleNamingScheme',
        ]
        self.build_system.max_concurrency = 8

    @sanity_function
    def validate_build(self):
        return sn.assert_found(r'COMPLETED: Installation ended successfully',
                               self.stdout)


# --------------------------------------------------------------------------
# Run tests
# --------------------------------------------------------------------------

class OSUPt2PtBase(rfm.RunOnlyRegressionTest):
    """Common logic: placement, sanity check, performance and references."""

    benchmark = parameter(['latency', 'bw'])
    placement = parameter(['same_l3', 'same_numa', 'cross_numa',
                           'cross_socket', 'inter_node'])
    source = variable(str)

    valid_systems = ['aion:batch', 'iris:batch']
    valid_prog_environs = ['foss-2025a']
    num_tasks = 2
    exclusive_access = True        # no other job disturbs the measurement
    time_limit = '10m'
    tags = {'osu', 'pt2pt'}

    @run_after('setup')
    def skip_invalid_placement(self):
        system = self.current_system.name
        self.skip_if(self.placement not in TOPOLOGY[system]['pairs'],
                     f'placement {self.placement!r} is not a distinct case '
                     f'on {system}')

    @run_before('run')
    def set_placement(self):
        topo = TOPOLOGY[self.current_system.name]
        core0, core1 = topo['pairs'][self.placement]
        cores = topo['cores_per_node']
        if self.placement == 'inter_node':
            self.num_tasks_per_node = 1
            cpus_per_task = cores
            bind = f'map_cpu:{core0}'
        else:
            self.num_tasks_per_node = 2
            cpus_per_task = cores // 2
            bind = f'map_cpu:{core0},{core1}'

        # Each task gets half the node so that map_cpu may pin it to any
        # core (ReFrame passes --cpus-per-task to both sbatch and srun).
        self.num_cpus_per_task = cpus_per_task
        self.job.launcher.options = [f'--cpu-bind=verbose,{bind}']

        size = MESSAGE_SIZE[self.benchmark]
        self.executable_opts = ['-m', f'{size}:{size}']

    @sanity_function
    def validate_output(self):
        size = MESSAGE_SIZE[self.benchmark]
        return sn.all([
            sn.assert_found(r'# OSU MPI', self.stdout),
            sn.assert_found(rf'^{size}\s+\S+', self.stdout),
        ])

    @run_before('performance')
    def set_performance(self):
        size = MESSAGE_SIZE[self.benchmark]
        unit = UNIT[self.benchmark]
        value = sn.extractsingle(rf'^{size}\s+(\S+)', self.stdout, 1, float)
        self.perf_variables = {
            self.benchmark: sn.make_performance_function(value, unit)
        }

        system = self.current_system.name
        partition = self.current_partition.name
        ref = REFERENCES[system][self.benchmark].get(self.placement)
        if ref is not None:
            tol = TOLERANCE[self.benchmark]
            self.reference = {
                f'{system}:{partition}': {
                    self.benchmark: (ref, -tol, tol, unit)
                }
            }


@rfm.simple_test
class OSUModuleTest(OSUPt2PtBase):
    """Binaries from the prebuilt module of the 2025a software set."""

    descr = 'OSU pt2pt, prebuilt module'
    source = 'module'
    modules = ['perf/OSU-Micro-Benchmarks/7.5-gompi-2025a']

    @run_before('run')
    def set_executable(self):
        self.executable = f'osu_{self.benchmark}'


@rfm.simple_test
class OSUGenericTest(OSUPt2PtBase):
    """Binaries compiled from source in a generic compile-only test."""

    descr = 'OSU pt2pt, generic compilation'
    source = 'generic'
    osu_build = fixture(build_osu_generic, scope='environment')

    @run_before('run')
    def set_executable(self):
        self.executable = os.path.join(
            self.osu_build.stagedir, self.osu_build.build_prefix,
            'c', 'mpi', 'pt2pt', 'standard', f'osu_{self.benchmark}'
        )


@rfm.simple_test
class OSUEasyBuildTest(OSUPt2PtBase):
    """Binaries built by EasyBuild in a compile-only test."""

    descr = 'OSU pt2pt, EasyBuild'
    source = 'easybuild'
    osu_build = fixture(build_osu_easybuild, scope='environment')

    @run_before('run')
    def set_executable(self):
        prefix = os.path.join(self.osu_build.stagedir, 'easybuild')
        modules = ' '.join(self.osu_build.build_system.generated_modules)
        self.prerun_cmds = [f'module use {prefix}/modules/all',
                            f'module load {modules}']
        self.executable = f'osu_{self.benchmark}'
