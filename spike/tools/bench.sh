#!/usr/bin/env bash
# bench.sh <tree> <label> [env...]: one bench run in <tree>
S=/tmp/claude-1000/s/367366559398/scratchpad
WT=/home/wise/code/WiseGncDesign/.claude/worktrees/agent-a2c00589471f2d273
tree=$1; label=$2
cd "$tree"
PYTHONPATH=$tree:$tree/analysis timeout 600 $WT/.venv/bin/python -m pytest spike/bench_step_test.py -n 0 -q -s 2>&1 | grep BENCH | sed "s/^/$label /"
