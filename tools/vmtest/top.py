import json
import sys

d = json.load(open(sys.argv[1]))
m = d["meminfo_at_diag_start"]
print({k: m[k] // 1024 for k in ("MemTotal", "MemFree", "MemAvailable", "Cached", "Shmem", "AnonPages",
                                 "Slab", "SUnreclaim", "KernelStack", "PageTables", "Mapped", "Unevictable")})
procs = d["processes"]
print("sum RSS MiB", sum(p["rss_kib"] for p in procs) // 1024, "processes", len(procs))
for p in procs[:int(sys.argv[2]) if len(sys.argv) > 2 else 28]:
    pss = (p["pss_kib"] or 0) // 1024
    print(f"{p['rss_kib'] // 1024:5} MiB rss {pss:5} pss uid{p['uid']:<5} oom{p['oom_adj']:<4} {p['comm']:<18} {p['cgroup'][-62:]}")
print("--- user services running\n" + d["user_running"])
print("--- system services running\n" + d["system_running"])
print("--- failed:", d["failed_units"], "| user failed:", d["user_failed_units"])
