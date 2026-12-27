# Compare Vortex OS with Windows

No comparison has been done yet. Until measured results are listed at the end of
this page, treat any "faster than Windows" statement as unproven.

## Rules for a fair result

- The same PC, both systems on the same kind of drive, laptop plugged in.
- The same game version, resolution and graphics settings, V-Sync and FPS limits off.
- The newest NVIDIA/AMD/Intel driver each system offers.
- The same scene for 60 seconds or longer. Prefer a built-in benchmark (GTA V has one).
- Play the scene once first, so both have built their shader caches. Then record
  **at least three runs** on each system.
- Let the PC cool down equally before each run.

## Record on Windows

Use [PresentMon](https://github.com/GameTechDev/PresentMon) or CapFrameX and save CSV:

```powershell
.\PresentMon.exe --process_name GTA5.exe --output_file win1.csv --timed 60 --terminate_after_timed
```

## Record on Vortex

1. Open **Streaming and AI** in the Start menu and press **Measure a game's speed**.
2. Start the game from Games or Steam (with Settings → Gaming → **Steam games: Turn
   on**) and go to the scene.
3. Tap **Left Shift + F2**; do not hold it, or the recording ends at once. Recording stops after 60 seconds. Do it three times.

The files are in Documents → Game speed (`vortex-compare` skips the `_summary` ones). This counts for one game start only, and
works for games that use Vulkan or DirectX.

## Compare

```sh
vortex-compare --a "Windows 11" win1.csv win2.csv win3.csv \
               --b "Vortex OS" vtx1.csv vtx2.csv vtx3.csv --json result.json
```

It shows average FPS, 1% and 0.1% lows, frame-time stability, processor use, RAM and
click-to-photon latency where both logs contain them. It names a winner only when the
difference is over 2% **and** larger than the difference between runs of the same system.

Input latency needs hardware both systems can use (NVIDIA LDAT, or a 240 FPS phone
camera filming mouse click and screen). PresentMon's latency numbers exist only on
Windows, so do not compare them with nothing.

## Results

| Date | PC | Game and settings | Windows | Vortex | Verdict |
|---|---|---|---|---|---|
| | | | | | none yet |
