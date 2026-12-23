"""Boot the dev image, load the repository into it and photograph windows.
Args: name mem effects(on|auto) window..."""
import sys
import time
from vm import VM

name, mem, effects, windows = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4:]
vm = VM(name, mem=mem, iso="/work/out/dev.iso", kernel="/work/out/vmlinuz", initrd="/work/out/initrd")
print("shell", vm.wait_shell(), "desktop", vm.desktop())
print("push", vm.push("/work/src5"))
vm.user(f"mkdir -p ~/.config/vortex; echo '{{\"effects\": \"{effects}\"}}' > ~/.config/vortex/settings.json; touch ~/.config/vortex/welcomed; pkill -f vortex.shell; icesh -a restart 2>/dev/null; true")
vm.shell("systemctl restart lightdm", 20)
time.sleep(2)
print("desktop", vm.desktop())
time.sleep(4)
for number, window in enumerate(windows, 1):
    if window == "keys":
        vm.key("meta_l")
        time.sleep(4)
        print("super", vm.shell("pgrep -fa vortex-shell")[1])
    else:
        print(window, vm.user(f"setsid vortex-shell {window} >/tmp/{number}.log 2>&1 & sleep 5; grep -v AT-SPI /tmp/{number}.log", 20)[1][-600:])
    vm.shot(f"{number}-{window.split()[0]}")
    if window != "welcome":
        vm.user("pkill -f vortex-shell; true")
        time.sleep(0.4)
print(vm.shell("ps -eo rss,comm --sort=-rss | head -6")[1])
vm.off(clean=False)
