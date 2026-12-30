#!/usr/bin/python3
"""Streaming Mode: OBS Studio, ready to use, with the best encoder this PC has.

  vortex-stream open        set OBS up on the first use and open it
  vortex-stream record      the same, and start recording to the Videos folder
  vortex-stream plan        show what would be used

Creates its own OBS profile and scene called "Vortex" once and never changes
them again, so your own settings stay. It never handles stream keys: you sign
in to Twitch or YouTube inside OBS, and only you press Start streaming.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vortex_boost as boost  # noqa: E402
import vortex_system as system  # noqa: E402

NAME = "Vortex"
LIB = Path("/usr/lib/x86_64-linux-gnu")
VA_DRIVERS = {"i915": ("iHD_drv_video.so", "i965_drv_video.so"), "xe": ("iHD_drv_video.so",),
              "amdgpu": ("radeonsi_drv_video.so",), "radeon": ("radeonsi_drv_video.so", "r600_drv_video.so")}


def encoder(cards, lib=LIB, dri="/dev/dri"):
    """(OBS encoder id, words for people). Hardware encoders leave the processor to the game."""
    drivers = [driver for _, driver, _ in cards]
    if "nvidia" in drivers and any(lib.glob("**/libnvidia-encode.so.1")):
        return "ffmpeg_nvenc", "NVIDIA graphics card (NVENC)"
    for driver in drivers:
        if any((lib / "dri" / name).exists() for name in VA_DRIVERS.get(driver, ())) and render_node(driver, dri):
            return "ffmpeg_vaapi", "graphics chip (VA-API)"
    return "obs_x264", "processor (x264)"


def render_node(driver, dri="/dev/dri", sys_class="/sys/class/drm"):
    """/dev/dri/renderD… of the graphics chip that uses this driver."""
    for node in sorted(Path(sys_class).glob("renderD*")):
        link = node / "device" / "driver"
        if link.exists() and link.resolve().name == driver:
            return str(Path(dri) / node.name)
    return ""


def quality(encoder_id, threads, screen=(1920, 1080)):
    """(height, fps, kbit/s) that this PC should manage while a game runs."""
    if encoder_id != "obs_x264":
        height, fps, rate = 1080, 60, 6000
    elif threads >= 16:
        height, fps, rate = 1080, 60, 6000
    elif threads >= 8:
        height, fps, rate = 720, 60, 4500
    else:
        height, fps, rate = 720, 30, 2500
    return min(height, screen[1]), fps, rate


def plan(home=None):
    cards = boost.gpus()
    encoder_id, words = encoder(cards)
    outputs = system.parse_xrandr(system.run(["/usr/bin/xrandr", "--query"])[1])
    size = next((o["current"][0] for o in outputs if o.get("current")), "") or "1920x1080"
    try:
        screen = tuple(int(n) for n in size.split("x")[:2])
    except ValueError:
        screen = (1920, 1080)
    height, fps, rate = quality(encoder_id, os.cpu_count() or 2, screen)
    width = round(screen[0] * height / screen[1] / 2) * 2
    node = next((render_node(d) for _, d, _ in cards if d in VA_DRIVERS and render_node(d)), "")
    return {"encoder": encoder_id, "words": words, "screen": screen, "output": (width, height), "fps": fps,
            "rate": rate, "node": node, "videos": str(videos(home))}


def videos(home=None):
    home = Path(home or Path.home())
    found = system.run(["/usr/bin/xdg-user-dir", "VIDEOS"])[1].strip()
    return Path(found) if found.startswith("/") and Path(found) != home else home / "Videos"


def ini(sections):
    return "\n".join(f"[{name}]\n" + "".join(f"{k}={v}\n" for k, v in keys.items()) for name, keys in sections.items())


def files(p):
    """{path below obs-studio: text} for a first start of OBS."""
    video = {"BaseCX": p["screen"][0], "BaseCY": p["screen"][1], "OutputCX": p["output"][0],
             "OutputCY": p["output"][1], "FPSType": 0, "FPSCommon": p["fps"], "ScaleType": "bilinear"}
    settings = {"rate_control": "CBR", "bitrate": p["rate"], "keyint_sec": 2}
    if p["encoder"] == "obs_x264":
        settings.update(preset="veryfast", profile="high")
    elif p["encoder"] == "ffmpeg_nvenc":
        settings.update(preset2="p4", profile="high", bf=2)
    else:
        settings.update(vaapi_device=p["node"], profile=100, bf=0)
    source = lambda name, kind, **s: {"name": name, "id": kind, "versioned_id": kind, "settings": s, "enabled": True}
    scene = {"name": "Vortex", "id": "scene", "settings": {"id_counter": 1, "custom_size": False, "items": [
        {"name": "Screen", "id": 1, "visible": True, "pos": {"x": 0.0, "y": 0.0}, "scale": {"x": 1.0, "y": 1.0},
         "bounds_type": 2, "bounds": {"x": float(p["screen"][0]), "y": float(p["screen"][1])}, "align": 5}]}}
    collection = {"name": NAME, "current_scene": "Vortex", "current_program_scene": "Vortex",
                  "scene_order": [{"name": "Vortex"}],
                  "sources": [source("Screen", "xshm_input", show_cursor=True), scene],
                  "DesktopAudioDevice1": source("Game sound", "pulse_output_capture", device_id="default"),
                  "AuxAudioDevice1": source("Microphone", "pulse_input_capture", device_id="default")}
    return {
        f"basic/profiles/{NAME}/basic.ini": ini({
            "General": {"Name": NAME}, "Video": video, "Output": {"Mode": "Advanced", "FilenameFormatting":
                                                                  "%CCYY-%MM-%DD %hh-%mm-%ss"},
            "AdvOut": {"Encoder": p["encoder"], "RecType": "Standard", "RecEncoder": "none", "RecFormat2": "mkv",
                       "RecFilePath": p["videos"], "TrackIndex": 1, "RecTracks": 1, "ApplyServiceSettings": "true"},
            "Audio": {"SampleRate": 48000, "ChannelSetup": "Stereo"}}),
        f"basic/profiles/{NAME}/streamEncoder.json": json.dumps(settings),
        f"basic/scenes/{NAME}.json": json.dumps(collection)}


def prepare(home=None, p=None):
    """Write the Vortex profile and scene if they are not there yet. Returns True if it did."""
    home = Path(home or Path.home())
    folder = home / ".config/obs-studio"
    if (folder / f"basic/profiles/{NAME}/basic.ini").exists():
        return False
    p = p or plan(home)
    Path(p["videos"]).mkdir(parents=True, exist_ok=True)
    for name, text in files(p).items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    start = folder / "global.ini"
    if not start.exists():                    # skip OBS's own first-start questions
        start.write_text(ini({"General": {"FirstRun": "true"}, "Basic": {
            "Profile": NAME, "ProfileDir": NAME, "SceneCollection": NAME, "SceneCollectionFile": NAME}}),
            encoding="utf-8")
    return True


def command(record=False):
    """OBS in the protected game slice, so frames are not dropped when the processor is busy."""
    return ["/usr/bin/systemd-run", "--user", "--quiet", "--collect", "--scope", "--slice=vortex-game.slice",
            "-p", "OnSuccess=vortex-tidy.service", "--",
            "/usr/bin/obs", "--profile", NAME, "--collection", NAME, *(["--startrecording"] if record else [])]


def open_obs(record=False):
    if boost.own_pids("obs"):
        raise ValueError("OBS is already open.")
    prepare()
    subprocess.Popen(command(record), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)


def describe(p):
    return f"{p['output'][1]}p, {p['fps']} FPS, {p['rate'] / 1000:g} Mbit/s, encoded by the {p['words']}"


def main(argv):
    if argv[1:] == ["plan"]:
        print(describe(plan()))
    elif argv[1:] in (["open"], ["record"]):
        open_obs(argv[1] == "record")
    else:
        print(__doc__.strip())
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except (ValueError, OSError) as error:
        sys.exit(str(error))
