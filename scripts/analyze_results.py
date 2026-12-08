#!/usr/bin/env python3
"""Summarise the ReFrame performance logs and plot the results.

Reads every   perflogs/<system>/<partition>/*.log   written by the tests,
and produces in results/:

* summary.csv                 n, mean, std, CV, min, max per
                              system / benchmark / placement / source
* <system>_<benchmark>.png    bar chart: placements x binary sources,
                              error bars = standard deviation
* <system>_stability.png      every measurement in time order, per
                              placement (shows run-to-run variability)
* suggested_references.txt    REFERENCES block (value, tolerance) to paste
                              into tests/osu_pt2pt.py

Usage (from the repository root):
    python3 scripts/analyze_results.py
Only needs Python 3 and matplotlib.
"""

import csv
import glob
import math
import os
import sys
import statistics
from collections import defaultdict

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt   # noqa: E402

PLACEMENTS = ['same_l3', 'same_numa', 'cross_numa', 'cross_socket',
              'inter_node']
SOURCES = ['module', 'generic', 'easybuild']
UNITS = {'latency': 'us', 'bw': 'MB/s'}
TITLES = {'latency': 'osu_latency, 8192 B (lower is better)',
          'bw': 'osu_bw, 1 MiB (higher is better)'}
COLORS = {'module': '#1f77b4', 'generic': '#ff7f0e', 'easybuild': '#2ca02c'}
MIN_TOLERANCE = 0.05     # never tighter than +/-5 %
# Inter-node latency crosses the shared InfiniBand network: other jobs'
# traffic and the node pair (same or different leaf switch) change it by
# up to ~16 %, which a user job cannot control. Floor its tolerance at 20 %;
# real regressions (e.g. TCP fallback, 3-5x slower) are still caught.
INTER_NODE_LAT_MIN_TOL = 0.20
OUTDIR = 'results'


def read_perflogs(pattern='perflogs/*/*/*.log'):
    """Return a list of dicts, one per measurement."""
    rows = []
    for path in sorted(glob.glob(pattern)):
        with open(path) as f:
            for line in f:
                fields = line.rstrip('\n').rstrip('|').split('|')
                if len(fields) < 9 or fields[0] == 'job_completion_time':
                    continue
                try:
                    value = float(fields[7])
                except ValueError:
                    continue
                rows.append({
                    'time': fields[0], 'system': fields[1],
                    'partition': fields[2], 'source': fields[3],
                    'benchmark': fields[4], 'placement': fields[5],
                    'nodes': fields[6], 'value': value, 'unit': fields[8],
                })
    rows.sort(key=lambda r: r['time'])
    return rows


def stats(values):
    n = len(values)
    mean = statistics.fmean(values)
    std = statistics.stdev(values) if n > 1 else 0.0
    return {'n': n, 'mean': mean, 'std': std,
            'cv': 100 * std / mean if mean else 0.0,
            'min': min(values), 'max': max(values)}


def summarise(rows):
    groups = defaultdict(list)
    for r in rows:
        groups[(r['system'], r['benchmark'], r['placement'],
                r['source'])].append(r['value'])
    summary = {k: stats(v) for k, v in groups.items()}

    with open(os.path.join(OUTDIR, 'summary.csv'), 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['system', 'benchmark', 'placement', 'source', 'unit',
                    'n', 'mean', 'std', 'cv_percent', 'min', 'max'])
        for (sysname, bench, place, src), s in sorted(
                summary.items(),
                key=lambda kv: (kv[0][0], kv[0][1],
                                PLACEMENTS.index(kv[0][2]),
                                SOURCES.index(kv[0][3]))):
            w.writerow([sysname, bench, place, src, UNITS[bench], s['n'],
                        f"{s['mean']:.3f}", f"{s['std']:.3f}",
                        f"{s['cv']:.2f}", s['min'], s['max']])
    return summary


def plot_bars(summary, system, bench):
    places = [p for p in PLACEMENTS
              if any((system, bench, p, s) in summary for s in SOURCES)]
    if not places:
        return
    width = 0.25
    fig, ax = plt.subplots(figsize=(9, 4.5))
    for i, src in enumerate(SOURCES):
        means, errs, xs = [], [], []
        for j, p in enumerate(places):
            s = summary.get((system, bench, p, src))
            if s:
                xs.append(j + (i - 1) * width)
                means.append(s['mean'])
                errs.append(s['std'])
        ax.bar(xs, means, width, yerr=errs, capsize=3, label=src,
               color=COLORS[src])
    ax.set_xticks(range(len(places)))
    ax.set_xticklabels([p.replace('_', ' ') for p in places])
    ax.set_ylabel(UNITS[bench])
    ax.set_title(f'{system.capitalize()}: {TITLES[bench]}')
    ax.legend(title='binary source')
    ax.grid(axis='y', alpha=0.3)
    fig.tight_layout()
    fig.savefig(os.path.join(OUTDIR, f'{system}_{bench}.png'), dpi=150)
    plt.close(fig)


def plot_stability(rows, system):
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    for ax, bench in zip(axes, ['latency', 'bw']):
        for p in PLACEMENTS:
            vals = [r['value'] for r in rows
                    if r['system'] == system and r['benchmark'] == bench
                    and r['placement'] == p]
            if vals:
                ax.plot(range(1, len(vals) + 1), vals, marker='o', ms=3,
                        label=p.replace('_', ' '))
        ax.set_xlabel('measurement (time order, all sources)')
        ax.set_ylabel(UNITS[bench])
        ax.set_title(f'{system.capitalize()}: {bench} run-to-run')
        ax.grid(alpha=0.3)
    axes[0].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(OUTDIR, f'{system}_stability.png'), dpi=150)
    plt.close(fig)


def suggest_references(rows):
    """One (reference, tolerance) per system / binary source / benchmark /
    placement, as the brief asks ("for each cluster, test, and binary source").

    reference = mean of that source's runs.
    tolerance = max(5 %, 3 x CV), rounded up to 1 %, where the CV is pooled
    over the three sources of the same case: the sources give the same
    results, so pooling estimates the run-to-run spread from 3x more runs."""
    pooled, per_source = defaultdict(list), defaultdict(list)
    for r in rows:
        pooled[(r['system'], r['benchmark'], r['placement'])].append(r['value'])
        per_source[(r['system'], r['source'], r['benchmark'],
                    r['placement'])].append(r['value'])
    refs = defaultdict(lambda: defaultdict(lambda: defaultdict(dict)))
    lines = ['# Generated by scripts/analyze_results.py',
             '# value = mean of the runs of that binary source;',
             '# tolerance = max(5 %, 3 x CV), CV pooled over the 3 sources', '']
    for (sysname, src, bench, place), vals in sorted(
            per_source.items(),
            key=lambda kv: (kv[0][0], SOURCES.index(kv[0][1]), kv[0][2],
                            PLACEMENTS.index(kv[0][3]))):
        s, p = stats(vals), stats(pooled[(sysname, bench, place)])
        tol = math.ceil(max(MIN_TOLERANCE, 3 * p['cv'] / 100) * 100) / 100
        if bench == 'latency' and place == 'inter_node':
            tol = max(tol, INTER_NODE_LAT_MIN_TOL)
        mean = round(s['mean'], 2) if bench == 'latency' else round(s['mean'])
        refs[sysname][src][bench][place] = (mean, tol)
        lines.append(f'# {sysname:5} {src:9} {bench:8} {place:13} '
                     f'n={s["n"]:3} mean={s["mean"]:10.2f} '
                     f'pooled cv={p["cv"]:5.2f}%  -> +/-{tol:.0%}')
    # replay check: would each past measurement pass the new references?
    # (one-sided, as in the test: only higher latency / lower bw fails)
    bad = []
    for r in rows:
        mean, tol = refs[r['system']][r['source']][r['benchmark']][r['placement']]
        if r['benchmark'] == 'latency':
            worse = r['value'] > mean * (1 + tol)
        else:
            worse = r['value'] < mean * (1 - tol)
        if worse:
            bad.append(r)
    lines += ['', f'# replay check: {len(rows) - len(bad)} of {len(rows)} '
              'past measurements pass these references (one-sided)']
    lines += [f"#   would fail: {r['system']} {r['source']} {r['benchmark']} "
              f"{r['placement']} {r['value']} on {r['nodes']}" for r in bad]
    lines += ['', 'REFERENCES = {']
    for sysname in sorted(refs):
        lines.append(f"    '{sysname}': {{")
        for src in SOURCES:
            if src not in refs[sysname]:
                continue
            lines.append(f"        '{src}': {{")
            for bench in ('latency', 'bw'):
                lines.append(f"            '{bench}': {{")
                for place, (mean, tol) in refs[sysname][src][bench].items():
                    lines.append(f"                '{place}': ({mean}, {tol}),")
                lines.append('            },')
            lines.append('        },')
        lines.append('    },')
    lines += ['}', '']
    text = '\n'.join(lines)
    with open(os.path.join(OUTDIR, 'suggested_references.txt'), 'w') as f:
        f.write(text)
    return text


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    rows = read_perflogs()
    # Optional: only use measurements taken from this time on, e.g.
    #   python3 scripts/analyze_results.py --since 2026-12-07T16:45
    # so that all sources are compared under the same final test setup.
    if '--since' in sys.argv:
        since = sys.argv[sys.argv.index('--since') + 1]
        rows = [r for r in rows if r['time'] >= since]
        print(f'# using only measurements since {since}')
    if not rows:
        raise SystemExit('No measurements found under perflogs/')
    summary = summarise(rows)
    for system in sorted({r['system'] for r in rows}):
        for bench in ('latency', 'bw'):
            plot_bars(summary, system, bench)
        plot_stability(rows, system)
    print(suggest_references(rows))
    print(f'{len(rows)} measurements -> {OUTDIR}/')


if __name__ == '__main__':
    main()
