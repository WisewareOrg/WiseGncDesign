#!/usr/bin/env bash
# fly.sh <tree> <label> [pytest args...]: flies both parity notebooks serially in <tree>, copies the scratch session to results/<label>
set -u
S=/tmp/claude-1000/s/367366559398/scratchpad
WT=/home/wise/code/WiseGncDesign/.claude/worktrees/agent-a2c00589471f2d273
tree=$1; label=$2; shift 2
cd "$tree"
rm -rf monte_carlo/scratch
start=$(date +%s%N)
PYTHONPATH=$tree:$tree/analysis $WT/.venv/bin/python -m pytest algorithms/imu_dead_reckoning/parity.py algorithms/wheel_spinner/parity.py -n 0 -p no:randomly --durations=0 -q "$@" > $S/results/$label.log 2>&1
rc=$?
end=$(date +%s%N)
echo "rc=$rc wall=$(( (end - start)/1000000 ))ms" >> $S/results/$label.log
rm -rf $S/results/$label.runs; cp -a monte_carlo/scratch $S/results/$label.runs
tail -1 $S/results/$label.log
