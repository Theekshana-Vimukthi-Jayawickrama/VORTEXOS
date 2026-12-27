# shellcheck shell=sh
# Vortex: flatpak's script starts flatpak twice at every login only to find these
# two folders. The result here is the same without loading the program.
for share_path in /var/lib/flatpak/exports/share "${XDG_DATA_HOME:-$HOME/.local/share}/flatpak/exports/share"; do
    case ":${XDG_DATA_DIRS:=/usr/local/share:/usr/share}:" in
        *":$share_path:"* | *":$share_path/:"*) ;;
        *) XDG_DATA_DIRS="$share_path:$XDG_DATA_DIRS" ;;
    esac
done
unset share_path
export XDG_DATA_DIRS
