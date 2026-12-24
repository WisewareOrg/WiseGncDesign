#!/usr/bin/env bash
# Queues test runs so one runs at a time on the machine, and none starts while memory is short.
#
# As a PreToolUse hook on Bash|Monitor it never allows; it denies only when the lock directory is not the user's own.
# A command that calls pytest, executes a notebook (jupytext/nbconvert --execute, papermill), or names a just recipe
# whose body does either, is rewritten through updatedInput to run inside
#
#     { guard-tests.sh wait 9 || exit $?
#     <original command>
#     } 9>|/tmp/claude-$UID/test-run.lock
#
# so the calling shell holds an flock on the lock file for as long as the command keeps the descriptor open.
# `guard-tests.sh wait FD [SECONDS]` takes the lock, then waits while a test process started outside the lock runs or
# MemAvailable is under the floor. Both waits share one budget (default 1800 s); past it the command does not run and
# exits 75 with the reason. A command already carrying the wrapper's first line passes untouched, so it is never
# wrapped twice. Every other command passes untouched.
set -u
floor_kib=$((6 * 1024 * 1024))
running='/bin/pytest|-m pytest|py\.test|papermill|nbconvert.*--execute|jupytext.*--execute'
calls_tests='(^|[^[:alnum:]_-])(pytest|py\.test|papermill)([^[:alnum:]_-]|$)|(jupytext|nbconvert).*--execute'
state="/tmp/claude-$(id -u)"
lock="$state/test-run.lock"
self=$(cd "${0%/*}" && pwd)/${0##*/}

# Test processes outside the lock: what pgrep finds, less this shell's ancestry and shells carrying a command's text.
foreign() {
  local ancestors=" " pid=$$ p rest comm procs
  while ((pid > 1)); do
    ancestors+="$pid "
    pid=$(ps -o ppid= -p "$pid")
    pid=${pid// /}
  done
  procs=$(pgrep -af -- "$running")
  while read -r p rest; do
    [[ -z $p || $ancestors == *" $p "* ]] && continue
    comm=$(ps -o comm= -p "$p")
    [[ $comm =~ ^(ba|z|da)?sh$ ]] && continue
    printf '%s %s\n' "$p" "${rest:0:150}"
  done <<<"$procs"
}

if [[ ${1-} == wait ]]; then
  fd=$2 budget=${3:-1800}
  give_up() {
    echo "test lock: $1 after ${budget} s; this command did not run. Retry it; nothing needs cleaning up." >&2
    exit 75
  }
  if ! flock -n "$fd"; then
    echo "test lock: another test run holds $lock; queued for up to ${budget} s" >&2
    flock -w "$budget" "$fd" || give_up "still held"
  fi
  while :; do
    others=$(foreign)
    available=$(awk '/MemAvailable/ {print $2}' /proc/meminfo)
    [[ -z $others ]] && ((available >= floor_kib)) && exit 0
    if ((SECONDS >= budget)); then
      [[ -n $others ]] && give_up "a test process outside the lock is still running: ${others//$'\n'/ | }"
      give_up "only $((available / 1024)) MiB still available, under the $((floor_kib / 1024)) MiB floor"
    fi
    ((${told-0})) || echo "test lock: waiting for ${others:-$((available / 1024)) MiB free memory to hit the floor}" >&2
    told=1
    sleep 5
  done
fi
payload=$(cat)
cmd=$(jq -r '.tool_input.command // ""' <<<"$payload")
cwd=$(jq -r '.cwd // ""' <<<"$payload")
is_test_run() {
  [[ $cmd =~ $calls_tests ]] && return 0
  local -a words pre
  local w shown in_just=0
  read -ra words <<<"${cmd//[;&|()]/ ; }"
  for w in "${words[@]}"; do
    if [[ $w == just || $w == */just ]]; then
      in_just=1
      pre=()
    elif [[ $w == ";" ]]; then
      in_just=0
    elif ((in_just)); then
      if [[ $w != -* ]]; then
        shown=$(cd "${cwd:-.}" 2>/dev/null && just "${pre[@]}" --show "$w" 2>/dev/null)
        command grep -Eq "$calls_tests" <<<"$shown" && return 0
      fi
      pre+=("$w")
    fi
  done
  return 1
}
prefix=$(printf '{ %q wait 9 || exit $?' "$self")
[[ $cmd == "$prefix"$'\n'* ]] && exit 0
is_test_run || exit 0
[[ -d $state ]] || mkdir -m 700 "$state"
if [[ ! -O $state || -L $state ]]; then
  jq -cn --arg r "$state is not a directory this user owns, so the test lock cannot live there." \
    '{hookSpecificOutput: {hookEventName: "PreToolUse", permissionDecision: "deny", permissionDecisionReason: $r}}'
  exit 0
fi
wrapped=$(printf '%s\n%s\n} 9>|%q' "$prefix" "$cmd" "$lock")
printf '%s' "$payload" | jq -c --arg c "$wrapped" \
  '{hookSpecificOutput: {hookEventName: "PreToolUse", updatedInput: (.tool_input | .command = $c)}}'
