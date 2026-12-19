# Vortex OS v0.2 measurement protocol

Targets are not results. A number goes in the results tables below only after
it has been measured with this protocol, and the table says on what.

## 1. Idle RAM

Definition: `MemTotal - MemAvailable` from `/proc/meminfo`, read after five
minutes without keyboard or mouse input, on three fresh boots under identical
conditions.

Identical conditions means the same machine or VM settings, the same ISO
(check `SHA256SUMS`), the same boot entry, the network in the same state
(connected or not), no USB devices added or removed, and the launcher in its
default state after login.

Steps, for each of three boots:

1. Boot the ISO and wait for the desktop.
2. Plug in a USB stick for the results file, open **Menu → Terminal
   (advanced)** and run, with the path of the stick:

   ```sh
   vortex-measure idle --after 300 --label boot1 --out /media/user/STICK/idle.csv
   ```

3. Close the terminal. Do not touch the PC for six minutes. A systemd user
   timer takes the reading 300 s later. The reading includes the measuring
   tool itself; its own PSS is recorded in the `tool_pss_mib` column.
4. Also record, for reference: `free -m`, `zramctl`, and `systemd-cgtop -1`
   (process memory per cgroup). These need a terminal, so take them after the
   timed reading.
5. Reboot (fresh boot) and repeat with `--label boot2`, then `boot3`.

Then summarise:

```sh
vortex-measure summary /media/user/STICK/idle.csv
```

It prints the mean, minimum and maximum per profile, the number of distinct
boots (from the kernel boot ID), and the target for that profile. It warns if
there are fewer than three boots or a reading was taken less than 300 s after
boot.

## 2. Gaming benchmark

Use MangoHud logging. Same game, same level or replay, same settings and
resolution, same duration, three runs. Example for Neverball:

```sh
MANGOHUD_CONFIG=output_folder=/media/user/STICK,log_duration=120,autostart_log=10,fps,frametime,cpu_stats,ram,procmem \
  mangohud /usr/games/neverball
```

Then:

```sh
vortex-measure bench /media/user/STICK/neverball_*.csv
```

For each log it prints:

- average FPS (frames divided by total frame time);
- 1% low and 0.1% low FPS (1000 / 99th and 99.9th percentile frame time,
  nearest-rank);
- frame-time stability: median, 99th percentile, standard deviation and the
  p99/p50 ratio (1.0 is perfectly even);
- average CPU load, system RAM used (average and maximum) and the game's
  resident memory, if MangoHud logged them.

Compare with the same game on the same PC under another OS, and between
Non-Stream and Stream mode. Record the driver and kernel from the log header.

## 3. VirtualBox reference setup

2 CPU cores, 4096 MB RAM, VMSVGA graphics with 128 MB video memory, no 3D
acceleration, ISO as optical drive, no shared folders, network initially
disconnected. VirtualBox numbers are useful for regressions between builds,
not as hardware results.

## Results

### Idle RAM

| Date | Build (SHA-256, first 12) | Machine | Profile | Boots | Mean | Min | Max | Target |
|---|---|---|---|---|---|---|---|---|
| — | — | — | — | — | not yet measured | | | |

### Gaming

| Date | Build | Machine | Game / scene | Runs | Avg FPS | 1% low | 0.1% low | p99 frame time | CPU | RAM max |
|---|---|---|---|---|---|---|---|---|---|---|
| — | — | — | — | — | not yet measured | | | | | |

### Development measurements (Docker/Xvfb, not hardware)

| Date | What | Result |
|---|---|---|
| 19 Dec 2026 | Desktop session PSS, mean of 3 runs (ARCHITECTURE.md) | IceWM 8.5 MiB, Fluxbox 9.2 MiB, Openbox + tint2 24.2 MiB, Xfce minimal 149 MiB |
| 19 Dec 2026 | Vortex Play window, VmRSS | about 36 MiB |
