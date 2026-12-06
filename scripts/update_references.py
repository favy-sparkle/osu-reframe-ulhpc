#!/usr/bin/env python3
"""Copy the REFERENCES block from results/suggested_references.txt
(written by scripts/analyze_results.py) into tests/osu_pt2pt.py.

Usage (from the repository root, after analyze_results.py):
    python3 scripts/update_references.py
"""
import ast

TEST = 'tests/osu_pt2pt.py'
SUGGESTED = 'results/suggested_references.txt'

gen = open(SUGGESTED).read()
block = gen[gen.index('REFERENCES = {'):].rstrip() + '\n'
ast.parse(block)                                   # must be valid Python
src = open(TEST).read()
start = src.index('\nREFERENCES = {') + 1
end = src.index('\n}\n', start) + 3
new = src[:start] + block + src[end:]
ast.parse(new)
open(TEST, 'w').write(new)
print(f'{TEST}: REFERENCES updated from {SUGGESTED}')
