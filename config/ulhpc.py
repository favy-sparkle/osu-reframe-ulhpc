"""ReFrame site configuration for the ULHPC clusters Aion and Iris.

Select the cluster explicitly with ``--system aion`` or ``--system iris``
(the access nodes of both clusters are called ``access1``/``access2``,
so hostname auto-detection cannot tell them apart).
"""

site_configuration = {
    'systems': [
        {
            'name': 'aion',
            'descr': 'ULHPC Aion: 2x AMD EPYC 7H12 (64 cores, 4 NUMA/socket), IB HDR100',
            'hostnames': [r'aion-\d+'],
            'modules_system': 'lmod',
            'partitions': [
                {
                    'name': 'batch',
                    'descr': 'Aion regular compute nodes',
                    'scheduler': 'slurm',
                    'launcher': 'srun',
                    'access': ['--partition=batch', '--qos=normal'],
                    'environs': ['foss-2025a'],
                    'max_jobs': 20,
                },
            ],
        },
        {
            'name': 'iris',
            'descr': 'ULHPC Iris: 2x Intel Xeon Gold 6132 Skylake (14 cores/socket), IB EDR',
            'hostnames': [r'iris-\d+'],
            'modules_system': 'lmod',
            'partitions': [
                {
                    'name': 'batch',
                    'descr': 'Iris regular CPU nodes',
                    'scheduler': 'slurm',
                    'launcher': 'srun',
                    # Iris batch mixes Broadwell and Skylake nodes; pin one
                    # CPU generation so references are comparable.
                    'access': ['--partition=batch', '--qos=normal',
                               '--constraint=skylake'],
                    'env_vars': [['PMIX_MCA_gds', 'hash']],
                    'environs': ['foss-2025a'],
                    'max_jobs': 20,
                },
            ],
        },
    ],
    'environments': [
        {
            # env/testing/2025a must be listed first: it provides the 2025a
            # software set in which toolchain/foss/2025a lives.
            'name': 'foss-2025a',
            'modules': ['env/testing/2025a', 'toolchain/foss/2025a'],
            'cc': 'mpicc',
            'cxx': 'mpicxx',
            'ftn': 'mpif90',
            'target_systems': ['aion', 'iris'],
        },
    ],
    'logging': [
        {
            'handlers': [
                {
                    'type': 'stream',
                    'name': 'stdout',
                    'level': 'info',
                    'format': '%(message)s',
                },
                {
                    'type': 'file',
                    'name': 'reframe.log',
                    'level': 'debug',
                    'format': '[%(asctime)s] %(levelname)s: %(check_info)s: %(message)s',
                    'append': False,
                },
            ],
            'handlers_perflog': [
                {
                    # One '|'-separated line per measurement, used by
                    # scripts/plot_results.py
                    'type': 'filelog',
                    'prefix': '%(check_system)s/%(check_partition)s',
                    'level': 'info',
                    'format': (
                        '%(check_job_completion_time)s|%(check_system)s|'
                        '%(check_partition)s|%(check_source)s|'
                        '%(check_benchmark)s|%(check_placement)s|'
                        '%(check_job_nodelist)s|%(check_perfvalues)s'
                    ),
                    'format_perfvars': (
                        '%(check_perf_value)s|%(check_perf_unit)s|'
                        '%(check_perf_ref)s|%(check_perf_lower_thres)s|'
                        '%(check_perf_upper_thres)s|'
                    ),
                    'append': True,
                },
            ],
        },
    ],
}
