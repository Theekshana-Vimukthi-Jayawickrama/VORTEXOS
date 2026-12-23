"""Restore points against a real Btrfs file system. Run as root in a
disposable container or VM: python3 btrfs_recovery.py REPO_DIR"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import vortex_recovery as r

sh = lambda c: subprocess.run(c, shell=True, check=True, capture_output=True, text=True).stdout.strip()
tmp = tempfile.mkdtemp()
sh(f"truncate -s 400M {tmp}/d && mkfs.btrfs -q {tmp}/d")
dev = sh(f"losetup -f --show {tmp}/d")
try:
    root = Path(tmp) / "m"
    root.mkdir()
    sh(f"mount {dev} {root} && btrfs subvolume create {root}/@ && btrfs subvolume create {root}/@home")
    system = root / "@"
    (system / "etc").mkdir()
    (system / "boot").mkdir()
    (system / "etc/fstab").write_text("UUID=x / btrfs defaults,subvol=/@ 0 0\nUUID=x /home btrfs subvol=/@home 0 0\n")
    (system / "boot/vmlinuz-6.1-amd64").write_text("k")
    (system / "boot/initrd.img-6.1-amd64").write_text("i")
    (system / "driver").write_text("good")
    (root / "@home/save").write_text("level 1")
    volume = lambda: r.Volume(dev, Path(tmp) / "top")
    with volume() as v:
        point = r.create(v, "good driver", now=(2026, 12, 23, 10, 0, 0, 0, 0, 0))
    (system / "driver").write_text("broken")
    (root / "@home/save").write_text("level 9")
    with volume() as v:
        assert "Restore point 2026-12-23 10:00 good driver" in r.grub_entries(v, "x")
        assert f"subvol=/@snapshots/{point}" in (v.path(point) / "etc/fstab").read_text()
        r.restore(v, point)
        for n in range(7):
            r.create(v, "auto", auto=True, now=(2026, 12, 24, 10, n, 0, 0, 0, 0))
        points = r.listing(v)
        assert sum(p["auto"] for p in points) == r.KEEP_AUTO, points
        assert any(p["name"] == point for p in points)       # user's own point is kept
        try:
            r.delete(v, point, "@snapshots/" + point)
            raise SystemExit("running restore point was deleted")
        except r.RecoveryError:
            pass
        r.restore(v, point)                                   # a second restore also works
    assert (system / "driver").read_text() == "good"
    assert (root / "@home/save").read_text() == "level 9"     # personal files untouched
    assert "subvol=/@ " in (system / "etc/fstab").read_text().replace("\t", " ")
    assert not (system / r.INFO).exists()
    assert len(list(root.glob("@replaced-*"))) == 1
    print("btrfs restore points: all checks passed")
finally:
    sh(f"umount -R {tmp}/m || true; umount {tmp}/top 2>/dev/null || true; losetup -d {dev}")
