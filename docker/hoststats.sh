#!/bin/sh
# The Docker VM as a whole, every 5 s, into /out/host/vm.tsv, until END (epoch
# seconds) or until harness.sh touches /out/abort. A container's /proc/stat and
# /proc/meminfo are the VM kernel's; its loadavg is not (Docker Desktop shows
# zeros), so the run queue comes from /proc/stat's procs_running. CPU fields
# are cumulative jiffies: lib/host_report.py takes the differences.
set -eu
f=/out/host/vm.tsv
printf 't\tncpu\tuser\tnice\tsystem\tidle\tiowait\tirq\tsoftirq\tsteal\tprocs_running\tprocs_blocked\tmem_total_kb\tmem_avail_kb\tswap_total_kb\tswap_free_kb\n' > "$f"
n=$(nproc)
while [ "$(date +%s)" -lt "$END" ] && [ ! -e /out/abort ]; do
  awk -v t="$(date +%s)" -v n="$n" '
    FILENAME == "/proc/stat" && $1 == "cpu" { c = $2 "\t" $3 "\t" $4 "\t" $5 "\t" $6 "\t" $7 "\t" $8 "\t" $9 }
    FILENAME == "/proc/stat" && $1 == "procs_running" { r = $2 }
    FILENAME == "/proc/stat" && $1 == "procs_blocked" { b = $2 }
    FILENAME == "/proc/meminfo" { m[$1] = $2 }
    END {
      print t "\t" n "\t" c "\t" r "\t" b "\t" m["MemTotal:"] "\t" m["MemAvailable:"] "\t" m["SwapTotal:"] "\t" m["SwapFree:"]
    }' /proc/stat /proc/meminfo >> "$f"
  sleep 5
done
