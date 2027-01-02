# Install Vortex OS

**Back up your files first.** The installer resizes or erases disks. It passed
tests in virtual machines, not on many real PCs yet.

## Before you start

On a PC with Windows that you want to keep:

1. In Windows, turn off **Fast Startup**: Control Panel → Power Options → Choose
   what the power buttons do. Then use **Shut down**, not Restart.
2. If the drive is encrypted with **BitLocker** or Device encryption, save the
   recovery key and turn encryption off first. The installer cannot shrink an
   encrypted drive.
3. Leave at least 40 GB free, or much more for large games.

For an **NVIDIA** card, turn **Secure Boot** off in the PC's firmware settings.
NVIDIA's own driver cannot load with it on. AMD and Intel work either way.

## Install

1. Start from the USB stick and choose **Start Vortex OS**. Black screen? Choose
   **Start Vortex OS (safe graphics)**.
2. In Welcome, press **Install**.
3. Choose language, time zone and keyboard.
4. **Partitions**:
   - **Install alongside** keeps Windows. Click the Windows partition in the upper
     bar, then drag the divider in the lower bar.
   - **Erase disk** deletes everything on the chosen disk. Check its name and size.
   - **Encrypt system** (optional, appears with the choices above) protects everything on the
     Vortex partition if the PC is lost or stolen. See [Encryption](#encryption).
   - Nothing is changed until you confirm at the end.
5. Create your account and press **Install**. It takes about 5 minutes.
6. Restart and remove the stick.

With two systems, a menu appears at every start: **Vortex OS** or **Windows Boot
Manager**.

## Encryption

With **Encrypt system**, the PC asks for your passphrase at every start, before the boot menu.

- **Nobody can open the disk without the passphrase**, not even you. Write it down and keep
  it somewhere safe, away from the PC. Encryption does not replace a [backup](#backup).
- The question comes very early: the keyboard layout is **English (US)** there and nothing
  appears while you type. Use letters and digits that are in the same place on your keyboard.
- After a wrong passphrase the PC ends at a black screen with `grub>`. Turn it off and on and try again.
- After the passphrase the screen stands still while the disk is opened: 10 to 30 seconds in
  our tests, at every start.
- Windows on the same PC stays as it is, but you need the passphrase before you can choose
  Windows in the Vortex menu. The firmware's own boot menu (F12 or similar) starts Windows
  without it. Encryption next to Windows has not been tested yet.
- It can only be chosen while installing. The small start partition (`/boot/efi`) is not encrypted.

## First start

Welcome shows whether your graphics driver is ready.

- **NVIDIA**: Drivers → **Install NVIDIA driver**, then restart. It needs internet
  and a few minutes. Laptops with two graphics chips use the fast one for games.
- **Steam**: open Steam from the Start menu, accept Valve's agreement and sign in.
  Later, close Steam and use Settings → Gaming → **Steam games: Turn on** so every
  game uses Gaming Mode.

## Backup

Restore points protect the system, not your files. Open **Backup** in the Start menu, connect a
USB drive and press **Back up now**. Nothing on the drive is erased.

- Your files are in `Vortex backup/<your name>/files` and open on any PC. What you later change or
  delete is kept in `older`, by date; remove old dates yourself when the drive gets full.
- **Bring files back** copies what is missing on the PC and never replaces a file you have. After
  a new installation, use the same user name as before.
- App settings and saved games are only copied if you switch that on. Installed games never are.
- The backup itself is not encrypted. Drives made for Windows (FAT32, exFAT, NTFS) cannot keep
  every Linux file name or any link, and FAT32 no file over 4 GB; the window tells you what was left out.

## If something goes wrong

- **The desktop does not start after an update or driver change**: at power-on choose
  **Vortex Recovery: restore points** and pick the newest one. When it works, open
  Recovery → **Restore** to keep it. Your files are not touched.
- **The PC goes straight to Windows**: choose "debian" in the firmware's boot menu
  (F12 or similar) and move it up in the boot order. It is called that because
  Secure Boot only accepts Debian's signed boot loader.
- **Clock is wrong in Windows**: Windows and Linux store the time differently. In a
  Vortex terminal: `timedatectl set-local-rtc 1`.

## Remove Vortex again

In Windows, open Disk Management, delete the Vortex partition and extend C:. To
remove the boot menu, set **Windows Boot Manager** first in the firmware's boot order.
