#!/bin/bash -l
# Run the OSU point-to-point regression tests on one ULHPC cluster.
#
# Usage (from an access node, inside this repository):
#   ./run.sh aion                      # all tests on Aion
#   ./run.sh iris                      # all tests on Iris
#   ./run.sh aion -n OSUModuleTest     # only the prebuilt-module tests
#
# Extra arguments are passed to ReFrame unchanged.
set -euo pipefail

if [[ $# -lt 1 || ( "$1" != "aion" && "$1" != "iris" ) ]]; then
    echo "usage: $0 aion|iris [extra reframe options]" >&2
    exit 1
fi
SYSTEM=$1; shift

cd "$(dirname "$0")"

module load env/testing/2025a
module load devel/ReFrame/4.8.4-GCCcore-14.2.0

reframe -C config/ulhpc.py \
        --system "${SYSTEM}" \
        -c tests/osu_pt2pt.py \
        --performance-report \
        --report-file "reports/run-${SYSTEM}-$(date +%Y%m%d-%H%M%S).json" \
        -r "$@"
