import json
import sys

d = json.load(open(sys.argv[1]))
print("diag error:", d.get("error"), "attempts:", d.get("attempts"), "errors:", d.get("errors"))
c = d.get("checks", {})
for k in ("id", "swappiness", "page_cluster", "watermark_scale_factor", "lru_gen", "lru_gen_min_ttl", "zswap",
          "thp", "min_free_kbytes", "active", "firefox_policy_is_lowram", "apparmor", "pipewire_before_audio",
          "user_slice_memlow", "game_slice", "nm_applet_running", "launcher_running", "cmdline"):
    print(f"  {k}: {c.get(k)}")
print("  swaps:", c.get("swaps", "").splitlines()[-1:])
print("failed:", repr(d.get("failed_units")), "user failed:", repr(d.get("user_failed_units")))
print("user services running:", d.get("user_running", "").split("\n"))
print("profile:", d.get("profile", {}).get("summary", [""])[0])
n = d.get("network", {})
print("network:", n.get("nmcli", "").replace("\n", " | "), "dns:", n.get("dns"), "host:", n.get("http_host"), "https:", n.get("https_internet"))
a = d.get("audio", {})
print("audio: before", a.get("pipewire_before"), "sink ready after", a.get("sink_ready_after_s"), "s; pw-play rc",
      a.get("pw_play", {}).get("rc"), a.get("pw_play", {}).get("err", "")[:120], "; after", a.get("pipewire_after"),
      "; volume key rc", a.get("volume_key_cmd", {}).get("rc"), a.get("volume"))
print("  audio processes:", a.get("audio_processes"))
u = d.get("usb", {})
print("usb devices:", u.get("usb_devices"))
print(u.get("lsblk"))
print("udisksctl:", u.get("udisksctl", {}).get("rc"), u.get("udisksctl", {}).get("out", "")[:300], u.get("udisksctl", {}).get("err", "")[:200])
g = d.get("gaming_mode", {})
print("gaming:", {k: g.get(k) for k in ("user_manager", "handle", "running", "bg_weight_before", "bg_weight_during",
                                         "bg_weight_after", "game_unit_slice", "gamemoded", "running_after_stop")})
print("  game process:", g.get("game_process"))
ap = d.get("apps", {})
for name in ("Browser", "Music & video"):
    v = ap.get(name, {})
    procs = v.get("processes", [])
    print(f"app {name}: {len(procs)} processes, MemAvailable drop {v.get('mem_available_drop_kib', 0) // 1024} MiB")
    for p in procs[:4]:
        print("    ", p["comm"], p["rss_kib"] // 1024, "MiB rss oom", p["oom_adj"], p["cgroup"][-70:])
print("pcmanfm:", ap.get("pcmanfm"))
if "exception" in ap:
    print("apps exception:", ap["exception"])
