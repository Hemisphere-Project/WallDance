#!/usr/bin/env bash
# wait-and-launch.sh — opens the detector research session (walldance#t-064) on mgr-ran once the RTX 3090
# is free of the cordee work. Thomas, 26/11: « launch that batch comparison research session once 3090 is
# free (when cordee-r2 and cordee-swipe are done) ».
#
# Start it ONCE, from a terminal on mgr-ran (the door refuses to be opened from inside a Claude session):
#   tmux new-session -d -s wd-detector /data/WallDance/tmp_analysis/detector-research/wait-and-launch.sh
# Watch:   tail -f /data/WallDance/tmp_analysis/detector-research/waiter.log     (or: tmux attach -t wd-detector)
# Now:     touch /data/WallDance/tmp_analysis/detector-research/GO
# Cancel:  touch /data/WallDance/tmp_analysis/detector-research/STOP
#
# « Done », for each of the two sessions: its process has ended, or it has sat idle for IDLE_H hours (12 by
# default) while no WallDance process used the GPU. Each session is followed by the pid found at start, since
# names change mid-run. When both are done, the research session opens in this tmux window, Remote Control on,
# named by the door (« RAN :: walldance · Detector research… »).
set -u
D=/data/WallDance/tmp_analysis/detector-research
HUB=/home/mgr/Bakery/37Projects
NAMES=(cordee-r2 cordee-swipe)
IDLE_H=${IDLE_H:-12}
POLL=${POLL:-300}
LOG=$D/waiter.log
export PATH="$HOME/.local/bin:$PATH"
export SSH_AUTH_SOCK="${SSH_AUTH_SOCK:-/run/user/$(id -u)/gcr/ssh}"
# a tmux server first started from inside a Claude session would hand these down; the new session must not see them
unset CLAUDECODE CLAUDE_CODE_ENTRYPOINT CLAUDE_CODE_SSE_PORT

log() { printf '%s  %s\n' "$(date '+%F %T')" "$*" | tee -a "$LOG"; }

pid_of() {  # the newest live session record carrying this name → its pid (empty if none)
  python3 - "$1" <<'PY'
import glob, json, os, sys
best = None
for f in glob.glob(os.path.expanduser("~/.claude/sessions/*.json")):
    try:
        d = json.load(open(f))
    except Exception:
        continue
    if d.get("name") != sys.argv[1]:
        continue
    try:
        os.kill(int(d["pid"]), 0)
    except Exception:
        continue
    if best is None or d.get("startedAt", 0) > best.get("startedAt", 0):
        best = d
print(best["pid"] if best else "")
PY
}

state_of() {  # gone | busy | idle:<seconds idle>
  local pid=$1
  if [ -z "$pid" ] || ! kill -0 "$pid" 2>/dev/null; then echo gone; return; fi
  python3 - "$pid" <<'PY'
import json, os, sys, time
try:
    d = json.load(open(os.path.expanduser(f"~/.claude/sessions/{sys.argv[1]}.json")))
except Exception:
    print("busy"); sys.exit()
print("idle:%d" % (time.time() - d.get("statusUpdatedAt", 0) / 1000) if d.get("status") == "idle" else "busy")
PY
}

wd_on_gpu() {  # true when a WallDance process holds the GPU (cwd or command line under /data/WallDance)
  local p
  for p in $(nvidia-smi --query-compute-apps=pid --format=csv,noheader 2>/dev/null); do
    case "$(readlink "/proc/$p/cwd" 2>/dev/null) $(tr '\0' ' ' <"/proc/$p/cmdline" 2>/dev/null)" in
      *WallDance*) return 0 ;;
    esac
  done
  return 1
}

declare -A PID
log "waiter started (IDLE_H=$IDLE_H h, poll ${POLL}s)"
for n in "${NAMES[@]}"; do
  PID[$n]=$(pid_of "$n")
  log "following $n: pid ${PID[$n]:-none, already gone}"
done
last_gpu=$(date +%s)   # counted as busy until seen quiet
prev=""; polls=0
while :; do
  if [ -e "$D/STOP" ]; then log "STOP found: quitting without launching"; exit 0; fi
  if [ -e "$D/GO" ]; then log "GO found: launching now"; break; fi
  now=$(date +%s)
  wd_on_gpu && last_gpu=$now
  quiet=$((now - last_gpu))
  all_done=1; line=""; shape=""
  for n in "${NAMES[@]}"; do
    s=$(state_of "${PID[$n]}")
    line="$line $n=$s"; shape="$shape $n=${s%%:*}"
    case $s in
      gone) ;;
      idle:*) if [ "${s#idle:}" -lt $((IDLE_H * 3600)) ] || [ "$quiet" -lt $((IDLE_H * 3600)) ]; then all_done=0; fi ;;
      *) all_done=0 ;;
    esac
  done
  if [ "$shape" != "$prev" ] || [ $((polls % 12)) -eq 0 ]; then
    log "${line# } · no WallDance GPU job for $((quiet / 60)) min"
  fi
  prev=$shape; polls=$((polls + 1))
  if [ "$all_done" = 1 ]; then log "both sessions done: launching"; break; fi
  sleep "$POLL"
done

rm -f "$D/GO"
cd "$HUB" || { log "hub checkout missing: $HUB"; exit 1; }
log "opening the research session on walldance#t-064"
export DEV_GO_RC=1
DEV_GO_PROMPT="$(cat "$D/LAUNCH_PROMPT.txt")"
export DEV_GO_PROMPT
exec "$HUB/scripts/37" go walldance --task t-064 --yes
