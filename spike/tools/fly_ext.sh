#!/usr/bin/env bash
# fly_ext.sh <tree> <label>: cases 0-9 of every parity test, full Monte Carlo into session s128
S=/tmp/claude-1000/s/367366559398/scratchpad
WT=/home/wise/code/WiseGncDesign/.claude/worktrees/agent-a2c00589471f2d273
tree=$1; label=$2
cd "$tree"
export PYTHONPATH=$tree:$tree/analysis
$WT/.venv/bin/python -m pytest --sim-session s128 -n 0 -q >/dev/null 2>&1
ids=()
for t in algorithms/imu_dead_reckoning/parity.py::Test_imu_spacecraft::test_ImuDeadReckoning_{python,fprime}_leo{500,400} algorithms/wheel_spinner/parity.py::Test_imu_wheel_spacecraft::test_WheelSpinning_{python,fprime}_wheel_leo500; do
  for i in 0 1 2 3 4 5 6 7 8 9; do ids+=("$t[$i]"); done
done
SPIKE_STATS=$S/results/$label.stats $WT/.venv/bin/python -m pytest "${ids[@]}" --full-monte-carlo -n 0 -p no:randomly -q > $S/results/$label.log 2>&1
echo "rc=$?" >> $S/results/$label.log
rm -rf $S/results/$label.runs; cp -a monte_carlo/s128 $S/results/$label.runs
tail -2 $S/results/$label.log
