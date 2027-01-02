# Test Vortex OS on a real PC

Everything so far was tested in virtual machines. These steps answer what a virtual
machine cannot: real graphics, Wi-Fi, Bluetooth, sound and game speed.

You need a USB stick of 8 GB or more. **Writing the ISO erases the stick.**

## Part 1: try it without installing (about 20 minutes)

Nothing on the PC's disks changes in this part.

1. In Windows, turn off **Fast Startup** and shut the PC down fully
   ([how](INSTALL.md#before-you-start)).
2. Check the download: the ISO's SHA-256 must be the one in `SHA256SUMS`.
3. Write the ISO with [Rufus](https://rufus.ie). If it asks, choose **DD image**.
4. Start from the stick. On most PCs the start menu opens with F11, F12, F10 or Esc.
5. Choose **Start Vortex OS**. If the screen stays black for two minutes, restart and
   choose **safe graphics**.
6. Connect to Wi-Fi, then open **Drivers** and press **Test this PC**. You should hear
   two notes. Save the report it shows: files on the stick are gone after a restart,
   so send it to yourself or photograph it.
7. Pair a Bluetooth device, plug in a controller, change the volume and brightness with
   the keys, close and open the lid.

8. Look: with a graphics driver, windows are see-through with blur behind them. Open two programs: the
   taskbar must show both at once. If it does not, turn off Glass effects in quick settings and note it.

Without NVIDIA's own driver, an NVIDIA card runs slowly here. That is expected.

## Part 2: install and test games

1. Back up your files. Install as in [INSTALL.md](INSTALL.md). A second disk or a
   separate SSD is safer than sharing the Windows disk.
2. NVIDIA: Drivers → **Install NVIDIA driver**, restart, then **Test this PC** again.
3. Sign in to Steam, Epic or GOG yourself. Vortex never asks for these passwords.
4. For each game, note: does it start, picture, sound, controller, saving, 30 minutes
   without a crash.

GTA V: story mode only. GTA Online needs an anti-cheat that does not allow Linux.

## Part 3: compare the speed with Windows

Follow [BENCHMARK.md](BENCHMARK.md). Until this is done, nobody can say which is faster.

## Part 4: Streaming and AI

- **Record** a game for five minutes (Mode Switcher > Tools and details). The text there must name your
  graphics card or chip, not the processor. Check picture and sound of the video.
- **Set up** AI training, press **Test this PC** there, and start a game while it runs:
  the training must pause and continue after the game.
- Install an app you use through Software, once from Debian and once from Flathub. Open it, close it, and note
  if sound, USB sticks or a Bluetooth headset behave oddly a minute later.
- Play a film in VLC and a video in Firefox during a game, and again during training. Note stutter.

## Part 5: backup, encryption and accessibility

- Back up to a USB drive you really use, remove it safely and open the files on another PC.
- Press Windows key + Alt + S with speakers on: is the voice clear, and does it follow you through Settings?
- Encrypted installation, only on a PC without files you need: is the passphrase accepted with your keyboard, and how
  many seconds does opening the disk take?

## Results

| Date | PC | Version | Part | Result |
|---|---|---|---|---|
| | | | | none yet |
