#!/usr/bin/env bash
# macstats.sh <tsv> <end-epoch> <abort-file>
#
# The macOS host under the Docker VM, every 30 s, until <end-epoch> or until
# <abort-file> exists: CPU from a 1 s top sample (the first top sample counts
# since boot, so the second one is taken), the 1-min load, physical memory,
# swap, and the kernel's free-memory percentage (memory_pressure -Q).
# Memory is in MiB. Does nothing on another OS.
set -uo pipefail
[ "$(uname)" = Darwin ] || exit 0
f=$1 end=$2 abort=$3
printf 't\tload1\tcpu_user\tcpu_sys\tcpu_idle\tmem_used_mib\tmem_wired_mib\tmem_compressor_mib\tmem_unused_mib\tswap_used_mib\tfree_pct\n' > "$f"
while [ "$(date +%s)" -lt "$end" ] && [ ! -e "$abort" ]; do
  t=$(date +%s)
  top=$(top -l 2 -n 0 -s 1 | grep -E '^(CPU usage|PhysMem):' | tail -2)
  load=$(sysctl -n vm.loadavg | awk '{print $2}')
  swap=$(sysctl -n vm.swapusage | sed -E 's/.*used = ([0-9.]+)M.*/\1/')
  free=$(memory_pressure -Q | sed -nE 's/.*percentage: ([0-9]+)%.*/\1/p')
  printf '%s\n' "$top" | awk -v t="$t" -v load="$load" -v swap="$swap" -v free="$free" '
    function mib(s) { u = substr(s, length(s)); v = substr(s, 1, length(s) - 1)
                      return u == "G" ? v * 1024 : u == "K" ? v / 1024 : v }
    /^CPU usage:/ { gsub(/%,?/, ""); us = $3; sy = $5; id = $7 }
    /^PhysMem:/ { gsub(/[(),.]/, " "); used = mib($2); wired = mib($4); comp = mib($6); unused = mib($8) }
    END { printf "%s\t%s\t%s\t%s\t%s\t%.0f\t%.0f\t%.0f\t%.0f\t%s\t%s\n", t, load, us, sy, id, used, wired, comp, unused, swap, free }' >> "$f"
  sleep 29
done
