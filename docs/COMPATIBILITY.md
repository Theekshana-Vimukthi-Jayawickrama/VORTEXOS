# Which games work

Checked 23 Dec 2026. Vortex runs Windows games with Wine, Proton, DXVK and
VKD3D-Proton. Most games work this way, but nobody can promise a certain game: check
[ProtonDB](https://www.protondb.com) for single games and
[Are We Anti-Cheat Yet](https://areweanticheatyet.com) for online games before you buy.

## What we tested ourselves

In a virtual machine without a graphics card. This shows that the parts work together. It
says nothing about speed, and no commercial game was tested.

| Test | Runs with | Result |
|---|---|---|
| Small DirectX 9 and 10 programs, 32-bit | Wine 10 and Proton 11 | draw the right picture |
| Small DirectX 11 program, 64-bit | Wine 10 | draws the right picture |
| Small DirectX 11 programs, 64-bit and 32-bit | Proton 11 | draw the right picture |
| Small DirectX 12 program, 64-bit | Proton 11 (VKD3D-Proton 3.0) | draws the right picture |
| A launcher that starts the game and closes | Wine and Proton | game keeps running, time is counted |
| Warzone 2100 4.7.0, the Windows version with its Windows installer | Wine 10, Vulkan | installs through Games, found by itself, runs to the main menu, quits cleanly |
| A small game in an MSI installer | Wine 10 and Proton 11 | installs; Games finds the program |
| Adding a missing part (cnc-ddraw) with winetricks | Wine and Proton | added to that game's folder only |

Not tested: real graphics cards, playing for longer, Steam, Epic and GOG games,
and games with anti-cheat or copy protection.

## Games that do not work, and why

These lists come from the web pages below, not from our own tests, and they change often.

**The maker's anti-cheat needs Windows or refuses Linux.** Vortex does not and will not work around
this: it would get your account banned.

| Game | Reason |
|---|---|
| Valorant, League of Legends | Riot Vanguard |
| Call of Duty: Warzone, Black Ops 6, Black Ops 7 | Ricochet |
| Battlefield 6, Battlefield 2042, EA Sports FC 25 to 27, Apex Legends | EA Javelin |
| Rainbow Six Siege, Destiny 2, PUBG, Escape from Tarkov | BattlEye, Linux not allowed |
| For Honor | blocked since 10 Sep 2026 |
| GTA Online | BattlEye. **GTA V's single-player story is a separate matter and is listed as working** |
| Fortnite | sources disagree; expect it not to work |

If you mainly play one of these, keep Windows next to Vortex. The installer can do that.

**Listed as working online:** Counter-Strike 2 (made for Linux), Marvel Rivals, ARC Raiders,
Helldivers 2, Halo Infinite, Elden Ring, Fall Guys, Dead by Daylight, Genshin Impact.

**Technical limits**

- DirectX 9 to 11 games need a graphics card with Vulkan for good speed, and DirectX 12 games do not
  start without one. That means roughly: NVIDIA GTX 900 or newer, AMD Radeon HD 7000 or newer,
  Intel graphics from 2015 or newer. Older cards fall back to the slower OpenGL way.
- Old copy protection that installs its own Windows driver (SafeDisc, SecuROM on discs, some
  StarForce) does not work. The same game from GOG usually does.
- Games from the Microsoft Store and the Xbox app (Game Pass) cannot be installed. Their Steam
  version can.
- Some games install a launcher that breaks after an update. Changing **Runs with** in Games often helps.

## What Vortex does by itself

When you add a program, Games reads the file without running it and finds out:

- 32 or 64 bits, the DirectX, OpenGL or Vulkan version, and the engine
- parts from Microsoft and others that the game expects but does not bring (Visual C++, DirectX 9
  helpers, PhysX, .NET)
- known anti-cheat systems, with a warning before you play

It then picks Proton or Wine, offers the missing parts, and gives each game its own Windows folder, so
one game cannot break another.

## Sources

- [GamingOnLinux: anti-cheat list](https://www.gamingonlinux.com/anticheat)
- [GamingOnLinux: which competitive games work](https://www.gamingonlinux.com/guides/view/anticheat-check-which-competitive-games-actually-work-on-linux-steamos/)
- [Are We Anti-Cheat Yet](https://areweanticheatyet.com)
