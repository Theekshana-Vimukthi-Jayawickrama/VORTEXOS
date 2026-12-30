# Modes

Open **Modes** in the Start menu. There is nothing to switch: general use is always on, Gaming Mode comes and goes
with a game, and streaming and AI training run only when you start them.

## General use

For everything that is not a game: browser, office, pictures, music, video, chat, programming.

- **Any app.** Open **Software**, type a name or what you want to do ("video editor") and press Enter.

  | Source | What it is |
  |---|---|
  | The short list | apps we picked, such as Chrome, LibreOffice, Discord and Spotify |
  | Debian | thousands of programs checked by Debian. Searching works without the internet |
  | Flathub | more and newer apps. Searching sends your words to flathub.org, so it only happens when you press the button |

- Windows programs: open the `.exe` or `.msi`, or use **Games > Add a game**. Not every one works.
- **No waste.** Vortex starts nothing in advance. Apps bring helpers with them, for file access, sound and passwords,
  that normally stay until you log out. Vortex ends them 15 seconds after your last app closes. It never closes an
  app, and touches nothing while any program is open or a Bluetooth device is connected.
- **What it cannot do:** make a heavy app light. A browser with many tabs still needs its memory. The first app from
  Flathub also downloads a shared base of several hundred MB; a Debian app is usually smaller.
- Not in the search: programs without windows, servers, and other desktops or login screens, because they would
  replace parts of Vortex.

## What you can use in each mode

Vortex blocks no app. Games come first, then the apps you use, then AI training.

| | General use | Gaming | Gaming + Streaming | AI training |
|---|---|---|---|---|
| VLC, music, video | yes | yes; the game comes first, so video can lose frames | yes, but better on a second device | yes, stays smooth |
| Browser, files, documents, chat | yes | yes, a few tabs are best | yes, a few tabs are best | yes |
| Video editing, 3D programs | yes, if the PC is strong enough | not recommended | not recommended | not recommended; Vortex asks first |
| A game | yes, Gaming Mode turns on | yes | yes | yes, training pauses until it ends |

While AI trains, opening a video editor or 3D program from the Start menu asks whether to pause the training,
open the program anyway or cancel. Programs opened in another way, such as from Files, are not asked about.

## Streaming and recording

Vortex sets up OBS Studio once, with your screen, game sound and microphone, and the
best encoder it finds:

| Found | Used | Default |
|---|---|---|
| NVIDIA's own driver | NVENC, on the graphics card | 1080p, 60 FPS, 6 Mbit/s |
| Intel or AMD graphics with a video driver | VA-API, on the graphics chip | 1080p, 60 FPS, 6 Mbit/s |
| Neither, 16 threads or more | processor (x264) | 1080p, 60 FPS, 6 Mbit/s |
| Neither, 8 to 15 threads | processor (x264) | 720p, 60 FPS, 4.5 Mbit/s |
| Neither, fewer threads | processor (x264) | 720p, 30 FPS, 2.5 Mbit/s |

- Sign in to Twitch or YouTube inside OBS. Vortex never sees your stream key.
- Change anything in OBS: Vortex writes its profile once and never overwrites it. To
  start again, delete the profile and scene collection called "Vortex" in OBS.
- Terminal: `vortex-stream plan`, `open`, `record`.

## AI training

**Set up** downloads [PyTorch](https://pytorch.org) into a folder of its own
(`~/.local/share/vortex/ai`). **Remove PyTorch** deletes that folder's copy again.

| Graphics | Download | On the disk |
|---|---|---|
| NVIDIA with its own driver | about 3 to 3.5 GB | about 8 GB |
| AMD Radeon RX 6000 and newer | about 5.5 GB | about 19 GB |
| Others | about 0.3 GB, uses the processor | about 1 GB |

- **Test this PC** trains a small network for 20 seconds and shows its speed.
- **Train a program** starts any Python program that uses PyTorch. Its output appears in
  the window and in `training.log`. Closing the window does not stop it.
- The PC does not go to sleep while training.
- **Your apps come before training:** it uses the processor time nothing else needs, so it is slower
  while a video plays and as fast as before when it runs alone.
- **Games come first:** starting a game pauses the training, ending it continues. A
  paused training keeps its memory on the graphics card, so with a big model stop it
  before you play.
- More packages: `~/.local/share/vortex/ai/env/bin/pip install NAME`.
- Terminal: `vortex-ai status`, `setup`, `train FILE.py`, `pause`, `resume`, `stop`, `log`.

## What was tested

See [MEASUREMENT.md](MEASUREMENT.md). NVENC, VA-API, CUDA and ROCm need real graphics
cards and are **not tested yet**.
