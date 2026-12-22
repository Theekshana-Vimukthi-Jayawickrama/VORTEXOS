# VortexOS Resource Optimization Roadmap

Main purpose: **optimized resource usage** — minimum resources, maximum
useful output, for low-end PCs.

Exactly three modes: **GAMING**, **GAME STREAMING**, **AI MODEL TRAINING**.
One switch = one job = whole machine serves it.

Rules for every step:

- Every optimization must demonstrate a measurable benefit.
- Every feature must justify its resource cost, or be optional/off.
- Never lose unsaved work. Never blanket-kill processes or blindly clear caches.
- No Windows DLL copying. No anti-cheat bypass.
- Benchmark before/after; publish improvements, regressions and inconclusive
  results. Noise-level gains stay disabled until proven.
- After each step: full test suite + smoke tests, compare against baseline,
  commit and push independently, report hash + test count + measured change.

## Priority order

| Priority | Work | Commits |
|---|---|---|
| P0 | Resource baseline and regression testing | 01–02 |
| P1 | AI MODEL TRAINING | 03–05 |
| P2 | Focus Engine | 06–09 |
| P3 | Idle RAM reduction | 10–11 |
| P4 | GAME STREAMING optimization | 12–13 |
| P5 | Final performance validation | 14 |

## P0 — Baseline first

**Commit 01 — Resource measurement framework**
(`vortex_measure.py`, `test_vortex_measure.py`, `docs/MEASUREMENT.md`,
`benchmarks/baseline.json`)

Measure before adding features: idle RAM, launcher PSS, background CPU,
process count, boot time, memory pressure/swap (VM + real hardware);
FPS average/1% low, GPU/VRAM, hardware encoding, training throughput
(real hardware required, VM limited); power/temperatures (real hardware).
Protocol: three fresh boots, idle RAM after 300 s, 2/4/8 GB configs,
background CPU over 120 s, five repeated gameplay runs, store raw results,
median, variation, hardware and commit hash. Unsupported metrics are marked
unavailable, never invented.
Pass: all available metrics recorded correctly.
Commit: `Add reproducible resource baseline and benchmark reporting`

**Commit 02 — Vortex Glass regression validation**
(`vortex.py`, `vortex_ui.py`, `smoke.py`, `docs/MEASUREMENT.md`,
`benchmarks/glass.json`)

Compare pre-glass vs glass UI. Acceptance limits: launcher PSS +5 MiB max,
total idle RAM +10 MiB max, idle CPU +0.1 percentage points max,
average FPS −1% max, 1% low FPS −2% max, zero additional persistent
processes. Test all three languages, keyboard navigation, low resolutions,
launcher closing.
Commit: `Validate and reduce static glass UI resource overhead`

## P1 — AI MODEL TRAINING

**Commit 03 — Training resource detection**
(`vortex_hw.py`, new `vortex_training.py`, tests, `build.sh`)
On-demand only: available RAM/VRAM, GPU vendor/compute backend, CPU
topology, disk space, existing training environment, CUDA/ROCm where
supported. Unknown VRAM stays unknown.
Pass: no persistent process, no background GPU polling, no training
framework imported at launcher startup.
Commit: `Add on-demand AI training resource detection`

**Commit 04 — Shared workload lifecycle**
(new `vortex_focus.py`, `vortex.py`, `vortex_training.py`,
new `vortex-training.slice`, tests, `build.sh`)
One reliable mechanism for all three modes: exclusive workload ownership,
protected training slice, background CPU weight reduction, sleep inhibition
during training, automatic restoration via systemd hooks, recovery after
launcher closure/crash. Game + OBS are one coordinated workload in
GAME STREAMING.
Pass: zero overlapping conflicting workloads, zero leaked inhibitors,
zero incorrect restorations, no always-running daemon.
Commit: `Introduce shared workload lifecycle and protected training slice`

**Commit 05 — AI MODEL TRAINING interface**
(`vortex.py`, `vortex_training.py`, `smoke.py`, tests, README, architecture)
Third switch: training script + Python environment selection, RAM/VRAM
display, start/status, checkpoint-aware stopping where supported,
launcher-independent execution. Do not bundle PyTorch/TensorFlow/CUDA
toolkits into the default ISO.
Pass: inactive training mode adds no persistent processes; training
throughput regression ≤2% vs direct execution.
Commit: `Add AI MODEL TRAINING mode to Vortex Play`

## P2 — Focus Engine (most important performance component)

**Commit 06 — Safe background freezing**
(`vortex_focus.py`, new `rootfs/etc/vortex/focus-policy.json`, tests, services doc)
Classify background work: essential (keep running), safe/approved
(freeze/pause), unknown/state-sensitive (leave running, reduced priority).
Never freeze audio/input, display/window manager, required network,
active filesystem work, authentication, updates/saves/transfers, or
processes the active workload needs. Freezing stops execution; it does not
automatically reclaim all RAM.
Pass: zero lost work, zero permanently frozen apps, background CPU below
2% in the defined low-end test scenario where feasible.
Commit: `Add reversible policy-based background freezing`

**Commit 07 — CPU and thread optimization**
(`vortex_focus.py`, `vortex_hw.py`, tests, architecture doc)
2 cores: both available to the foreground job. 4 cores: dynamic scheduling,
test affinity separately. 6–8 cores: test topology-aware separation.
Hybrid: prefer performance cores for critical threads where beneficial.
Preserve CPU for training data loaders and for OBS/capture/encoder.
CPU weights before affinity; IRQ changes experimental, off by default.
Pass: affinity enabled only with ≥3% better 1% lows or ≥5% better
frame-time variability, no meaningful average FPS regression.
Commit: `Add benchmark-gated CPU topology and thread prioritization`

**Commit 08 — Memory protection**
(`vortex_focus.py`, game/training/background slices, tests)
Validate existing `MemoryLow=65%` before increasing protection (best-effort,
not a guarantee). Workload-specific protection, conservative background
reclaim, zram/pressure measurement, safe low-memory handling, protect
essential desktop services.
Pass: no additional OOM failures, no lost work, measurable foreground
improvement under contention at 2/4/8 GB.
Commit: `Optimize workload memory protection under constrained RAM`

**Commit 09 — Focus report**
(`vortex_focus.py`, `vortex_measure.py`, `vortex.py`, tests, measurement doc)
After a workload: RAM before/during, background CPU before/during, apps
paused/restored, scheduling policy, game performance if logs exist,
restoration status. Start/end snapshots by default; continuous monitoring
optional.
Pass: no idle monitoring daemon; sampling overhead <0.5% of one core.
Commit: `Add lightweight workload resource and restoration reports`

## P3 — Idle RAM reduction

Measured VM idle RAM (pre-glass): 184.9 MiB at 2 GB (below 200–250 MB
target), 423.7 MiB at 4 GB and 473.3 MiB at 8 GB (above 250–300 MB target;
both classified Legacy because Vulkan was unavailable). Biggest documented
consumers: Xorg software rendering, Vortex Play, NetworkManager, systemd
instances, IceWM, PipeWire/WirePlumber when active, kernel slab. RSS and
PSS are different measurements; do not add them together.

**Commit 10 — Demand-driven desktop services**
(IceWM startup/preferences, `vortex.py`, `packages.list`, `build.sh`, services doc)
Launcher memory after closing, unnecessary login processes, lazy imports,
duplicate helpers, network/Bluetooth helpers, tray components, asset caching.
Pass: each retained optimization saves ≥2 MiB measurable PSS or removes
demonstrated periodic CPU activity, without functionality loss.
Commit: `Reduce desktop startup memory and unnecessary background work`

**Commit 11 — Kernel memory experiments**
(`build.sh`, `vortex_measure.py`, tests, measurement doc, `benchmarks/memory.json`)
Test independently: THP configurations, watermark behaviour, zram
algorithms/CPU cost. Do not reduce safety reserves just to improve the
displayed number. Next milestones: 2 GB ≤200 MiB maintained, 4 GB
investigate ≤350 MiB, 8 GB investigate ≤400 MiB; original targets stay
documented as aspirational.
Pass: stable pressure tests, no extra OOM, genuine benefit beyond accounting.
Commit: `Benchmark and refine low-memory kernel configuration`

## P4 — GAME STREAMING optimization

**Commit 12 — Hardware encoder selection**
(new `vortex_streaming.py`, `vortex_hw.py`, `vortex.py`, tests, `build.sh`)
NVENC on supported NVIDIA, VAAPI on supported AMD, VAAPI/QSV on supported
Intel, warned x264 fallback only. Probe actual encoder availability, not
vendor alone.
Pass: correct detection, zero idle encoder processes, no silent software
fallback, no automatic broadcasting.
Commit: `Add on-demand hardware encoder detection for streaming`

**Commit 13 — Adaptive OBS presets**
(`vortex_streaming.py`, new OBS presets, tests, measurement)
Ultra Lite/Legacy 480p30–720p30 after capability check, Low 720p30,
Mid 1080p30, High 1080p60. Preserve user OBS profiles. Proposed limits:
encoding lag <1%, rendering lag <1%, network dropped frames <1% on a
controlled connection, hardware encoding beats comparable x264 CPU load,
gaming 1% low regression within 10% of gaming-only baseline. Reduce the
preset if hardware cannot meet the limits.
Commit: `Add hardware-aware OBS presets and streaming benchmarks`

## P5 — Final validation

**Commit 14 — Publish performance results**
(`benchmarks/results.json`, new `docs/PERFORMANCE.md`, measurement, README, changelog)
Compare: starting baseline, optimized OS with Focus Engine off, optimized
OS with Focus Engine on, individual optimizations disabled. Publish all
improvements, regressions and unsupported configurations.
Pass: all functional tests pass, no safety regressions, every default
optimization has evidence supporting its inclusion.
Commit: `Publish reproducible VortexOS resource and performance results`

## What we avoid (resource waste)

Real-time glass blur off by default; no persistent compositor; no animated
wallpaper or continuous UI animations; no Electron launcher; no background
telemetry; cloud sync optional; file indexing off by default; GPU monitoring
on demand only; no always-running AI backend; heavyweight AI frameworks
optional installs; no automatic software encoding; no forced overclocking;
no blanket process termination; no blind cache clearing; no permanent CPU
isolation; no anti-cheat bypass; no Windows DLL copying.

The OS itself consumes as little as possible, so the selected workload
receives as much as safely possible.
