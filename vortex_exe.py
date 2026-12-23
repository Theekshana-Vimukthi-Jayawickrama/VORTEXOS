#!/usr/bin/python3
"""Read what a Windows game needs from its files. Nothing is ever run.

Looks at the program's own import table (which DirectX it uses, 32 or 64 bit,
.NET), at the files next to it (engine, runtimes, anti-cheat) and at its icon.
Every reader is size-bounded and treats the files as untrusted data.
"""
import mmap
import os
import re
import struct
from pathlib import Path

MAX_IMPORTS = 400
MAX_FILES = 6000
MACHINES = {0x14C: 32, 0x8664: 64}

# Strongest first: a DirectX 12 game usually also loads parts of DirectX 11.
API_DLLS = (("dx12", ("d3d12.dll",)), ("vulkan", ("vulkan-1.dll",)),
            ("dx11", ("d3d11.dll",)), ("dx10", ("d3d10.dll", "d3d10_1.dll", "d3d10core.dll")),
            ("dx9", ("d3d9.dll",)), ("dx8", ("d3d8.dll",)), ("directdraw", ("ddraw.dll",)),
            ("opengl", ("opengl32.dll",)))
API_NAMES = {"dx12": "DirectX 12", "dx11": "DirectX 11", "dx10": "DirectX 10", "dx9": "DirectX 9",
             "dx8": "DirectX 8", "directdraw": "DirectDraw", "vulkan": "Vulkan", "opengl": "OpenGL",
             "unknown": "not detected"}

# (file or folder name pattern, name, can the maker allow it on Linux?)
ANTICHEAT = (
    (r"easyanticheat(_eos)?(_setup)?(\.exe|_x64\.dll|_x86\.dll)?", "Easy Anti-Cheat", True),
    (r"(battleye|beclient(_x64)?\.dll|beservice(_x64)?\.exe)", "BattlEye", True),
    (r"(vgk\.sys|vgc\.exe|riot vanguard)", "Riot Vanguard", False),
    (r"(eaanticheat.*|eaanticheat)", "EA Javelin Anticheat", False),
    (r"(gameguard|gamemon\.des)", "nProtect GameGuard", False),
    (r"(xigncode|x3\.xem)", "XIGNCODE3", False),
    (r"(faceit.*\.(exe|sys))", "FACEIT Anti-Cheat", False),
    (r"(randgrid\.sys)", "Ricochet", False),
)
# Runtimes that Proton and Wine do not replace themselves: DLL -> winetricks verb.
RUNTIMES = (
    (r"physxloader\.dll", "physx", "NVIDIA PhysX"),
    (r"openal32\.dll", "openal", "OpenAL sound"),
    (r"(msvcp140|vcruntime140)(_1|_2)?\.dll", "vcrun2022", "Visual C++ 2015-2022"),
    (r"msvc[pr]120\.dll", "vcrun2013", "Visual C++ 2013"),
    (r"msvc[pr]110\.dll", "vcrun2012", "Visual C++ 2012"),
    (r"msvc[pr]100\.dll", "vcrun2010", "Visual C++ 2010"),
    (r"d3dx9_\d+\.dll", "d3dx9", "DirectX 9 helper files"),
    (r"d3dcompiler_47\.dll", "d3dcompiler_47", "DirectX shader compiler"),
    (r"(xinput1_[1-4]|xinput9_1_0)\.dll", "xinput", "Xbox controller support"),
    (r"xactengine\d_\d\.dll", "xact", "DirectX sound"),
)
SETUP = re.compile(r"(^|[^a-z])(setup|install(er)?)([^a-z]|$)|^setup", re.I)
NOT_A_GAME = re.compile(r"unins|redist|vc_?redist|dxsetup|dotnet|crash|report|helper|update|setup|install|"
                        r"easyanticheat|beservice|benchmark|config|settings|server|cefprocess|touchup|"
                        r"cleanup|activation|prereq|unitycrash|language|register", re.I)


class NotAGame(ValueError):
    pass


class Image:
    """A PE file's headers and data directories, bounds checked."""

    def __init__(self, data):
        self.data = data
        if len(data) < 256 or data[:2] != b"MZ":
            raise NotAGame("This is not a Windows program.")
        head = self.number(60, "I")
        if data[head:head + 4] != b"PE\0\0":
            raise NotAGame("This is not a Windows program.")
        self.bits = MACHINES.get(self.number(head + 4, "H"))
        if not self.bits:
            raise NotAGame("Only 32-bit and 64-bit Intel/AMD Windows games are supported.")
        count, optional = self.number(head + 6, "H"), self.number(head + 20, "H")
        start = head + 24
        plus = self.number(start, "H") == 0x20B
        tables = start + (112 if plus else 96)
        entries = min(self.number(tables - 4, "I"), 16)
        self.tables = [(self.number(tables + 8 * i, "I"), self.number(tables + 8 * i + 4, "I"))
                       for i in range(entries)]
        self.sections = []
        for i in range(min(count, 96)):
            at = start + optional + 40 * i
            size, address, raw_size, raw = struct.unpack("<4I", self.bytes(at + 8, 16))
            self.sections.append((address, max(size, raw_size), raw, raw_size))

    def bytes(self, at, size):
        piece = self.data[at:at + size]
        if at < 0 or len(piece) != size:
            raise NotAGame("This Windows program is damaged or incomplete.")
        return piece

    def number(self, at, kind):
        return struct.unpack("<" + kind, self.bytes(at, struct.calcsize(kind)))[0]

    def offset(self, address):
        for start, size, raw, raw_size in self.sections:
            if start <= address < start + size and address - start < raw_size:
                return raw + address - start
        return None

    def table(self, index):
        return self.tables[index] if index < len(self.tables) else (0, 0)

    def name(self, address):
        at = self.offset(address)
        if at is None:
            return ""
        return bytes(self.data[at:at + 200]).split(b"\0")[0].decode("ascii", "replace").lower()

    def imports(self):
        """Every DLL the program loads, including the ones loaded late."""
        found = []
        for index, step, field in ((1, 20, 12), (13, 32, 4)):
            address = self.table(index)[0]
            at = self.offset(address) if address else None
            for i in range(MAX_IMPORTS if at is not None else 0):
                try:
                    entry = self.bytes(at + i * step, step)
                except NotAGame:
                    break
                name = struct.unpack_from("<I", entry, field)[0]
                if not name:
                    break
                found.append(self.name(name))
        return {name for name in found if name}

    def _resource(self, base, at, depth=0):
        """Yield (path of ids, data address, size) for the resource tree."""
        if depth > 2:
            return
        named, plain = self.number(at + 12, "H"), self.number(at + 14, "H")
        for i in range(min(named + plain, 200)):
            key, target = struct.unpack("<2I", self.bytes(at + 16 + 8 * i, 8))
            if target & 0x80000000:
                for path, where, size in self._resource(base, base + (target & 0x7FFFFFFF), depth + 1):
                    yield (key, *path), where, size
            else:
                where, size = struct.unpack("<2I", self.bytes(base + target, 8))
                yield (key,), where, size

    def icon(self):
        """The program's icon as .ico file contents, or b""."""
        address = self.table(2)[0]
        base = self.offset(address) if address else None
        if base is None:
            return b""
        pictures, group = {}, None
        for path, where, size in self._resource(base, base):
            if len(path) < 2 or path[0] not in (3, 14) or not 0 < size < 2**21:
                continue
            at = self.offset(where)
            if at is None:
                continue
            if path[0] == 3:
                pictures[path[1]] = bytes(self.bytes(at, size))
            elif group is None:
                group = bytes(self.bytes(at, size))
        if not group or len(group) < 6:
            return b""
        entries = []
        for i in range(min(struct.unpack_from("<H", group, 4)[0], 32)):
            piece = group[6 + 14 * i:20 + 14 * i]
            if len(piece) == 14 and struct.unpack_from("<H", piece, 12)[0] in pictures:
                entries.append((piece[:8], pictures[struct.unpack_from("<H", piece, 12)[0]]))
        out, start = [struct.pack("<3H", 0, 1, len(entries))], 6 + 16 * len(entries)
        for head, picture in entries:
            out.append(head + struct.pack("<2I", len(picture), start))
            start += len(picture)
        return b"".join(out + [p for _h, p in entries]) if entries else b""


def open_image(path):
    """Image for a file. The caller closes nothing: the file is mapped read-only."""
    with open(path, "rb") as handle:
        if os.fstat(handle.fileno()).st_size < 256:
            raise NotAGame("This is not a Windows program.")
        return Image(mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ))


def walk(folder, limit=MAX_FILES, depth=6):
    """Files and folders below a folder, nearest first, without following links."""
    queue, seen = [(Path(folder), 0)], 0
    while queue:
        here, level = queue.pop(0)
        try:
            entries = sorted(os.scandir(here), key=lambda e: e.name.casefold())
        except OSError:
            continue
        for entry in entries:
            seen += 1
            if seen > limit:
                return
            yield entry
            if level < depth and entry.is_dir(follow_symlinks=False):
                queue.append((Path(entry.path), level + 1))


def game_root(exe):
    """The game's own folder: Unreal and others keep the program deeper down."""
    folder = Path(exe).resolve().parent
    for _ in range(3):
        if folder.name.lower() in ("win64", "win32", "binaries", "bin", "x64", "x86", "retail", "wingdk", "bin64"):
            folder = folder.parent
        elif (folder.parent / "Engine").is_dir():
            folder = folder.parent
        else:
            break
    return folder


def detect_api(imports, names):
    """Graphics system from the program's DLLs, else from the files beside it."""
    for api, dlls in API_DLLS:
        if any(dll in imports for dll in dlls):
            return api
    if "d3d12core.dll" in names:
        return "dx12"
    if "unityplayer.dll" in names:
        return "dx11"            # Unity on Windows starts in DirectX 11 unless told otherwise
    for api, dlls in API_DLLS:
        if any(dll in names for dll in dlls):
            return api
    return "unknown"


def engine(names):
    if "unityplayer.dll" in names or any(n.endswith("_data") and n[:-5] + ".exe" in names for n in names):
        return "Unity"
    if any(re.search(r"-win(64|32|gdk)-shipping\.exe$", n) for n in names) or "ue4prereqsetup_x64.exe" in names:
        return "Unreal Engine"
    if "data.win" in names:
        return "GameMaker"
    if any(n.endswith(".pck") for n in names):
        return "Godot"
    return ""


def steam_id(names_to_path):
    """Steam's own number for the game, if the folder contains it."""
    path = names_to_path.get("steam_appid.txt")
    try:
        text = Path(path).read_text(errors="replace")[:20].strip() if path else ""
    except OSError:
        text = ""
    return text if re.fullmatch(r"[1-9]\d{0,9}", text) else ""


def inspect(exe):
    """Everything Vortex can tell about one Windows program before running it."""
    exe = Path(exe)
    if exe.suffix.lower() != ".exe" or not exe.is_file():
        raise NotAGame("Choose a Windows program (.exe).")
    image = open_image(exe)
    imports = image.imports()
    names = {}
    # A program lying in Downloads says nothing about the files around it.
    installer = bool(SETUP.search(exe.stem))
    if not installer:
        for entry in walk(game_root(exe)):
            names.setdefault(entry.name.lower(), entry.path)
    # Unity's program is only a starter: the real DLL list is in UnityPlayer.dll.
    if "unityplayer.dll" in names:
        try:
            imports |= open_image(names["unityplayer.dll"]).imports() - {"d3d12.dll"}
        except (OSError, ValueError):
            pass
    anticheat = [{"name": title, "maker_can_allow": allow} for pattern, title, allow in ANTICHEAT
                 if any(re.fullmatch(pattern, n) for n in names)]
    needs = [{"verb": verb, "name": title} for pattern, verb, title in RUNTIMES
             if any(re.fullmatch(pattern, dll) and dll not in names for dll in imports)]
    return {"bits": image.bits, "api": detect_api(imports, names), "engine": engine(names),
            "dotnet": bool(image.table(14)[0]), "installer": installer, "anticheat": anticheat,
            "needs": needs, "steam_id": steam_id(names)}


def candidates(folder, limit=12):
    """Programs in a folder that look like the game itself, best guess first."""
    folder, found = Path(folder), []
    wanted = re.sub(r"[^a-z0-9]", "", folder.name.lower())
    for entry in walk(folder):
        if not entry.name.lower().endswith(".exe") or not entry.is_file(follow_symlinks=False):
            continue
        if NOT_A_GAME.search(entry.name):
            continue
        try:
            bits = open_image(entry.path).bits
            size = entry.stat().st_size
        except (OSError, ValueError):
            continue
        stem = re.sub(r"[^a-z0-9]", "", Path(entry.name).stem.lower())
        depth = len(Path(entry.path).relative_to(folder).parts)
        score = (4 if stem and (stem in wanted or wanted in stem) else 0) + (3 if "shipping" in stem else 0) \
            + (1 if bits == 64 else 0) + min(size / 2**25, 2) - depth * 0.7
        found.append((score, entry.path))
    return [path for _score, path in sorted(found, key=lambda f: (-f[0], f[1]))[:limit]]


def advice(facts):
    """Plain sentences for the user, most important first."""
    lines = []
    for item in facts.get("anticheat", []):
        if item["maker_can_allow"]:
            lines.append(f"Uses {item['name']}. Online play works only if the game's maker allows Linux; "
                         "offline modes may work.")
        else:
            lines.append(f"Uses {item['name']}, which does not run on Linux. Online play will not work.")
    if facts.get("api") == "dx12":
        lines.append("DirectX 12 game: needs Proton and a graphics card with Vulkan 1.3.")
    return lines


if __name__ == "__main__":
    import json
    import sys
    print(json.dumps(inspect(sys.argv[1]), indent=1))
