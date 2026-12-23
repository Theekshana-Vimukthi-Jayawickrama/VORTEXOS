#!/bin/sh
# Build Debian's IceWM with the Vortex fix. Run as root on Debian 13 (amd64).
#   sh build.sh OUT_DIR      leaves icewm*.deb and icewm-common*.deb there
# A later Debian security update (+deb13u1) has a higher version and wins.
set -eu
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
out=$1
version=3.7.4-1
mkdir -p "$out"
out=$(CDPATH='' cd -- "$out" && pwd)
work=$(mktemp -d)
key=/usr/share/keyrings/debian-archive-keyring.gpg
[ -e "${key%gpg}pgp" ] && key=${key%gpg}pgp      # newer Debian name
# This machine's own package sources plus Debian's source code, for these commands only.
cp -r /etc/apt/sources.list.d "$work/parts"
cat > "$work/parts/vortex-src.sources" <<SRC
Types: deb-src
URIs: https://deb.debian.org/debian
Suites: trixie
Components: main
Signed-By: $key
SRC
apt="apt-get -y -qq -o Dir::Etc::sourceparts=$work/parts"
export DEBIAN_FRONTEND=noninteractive
$apt update
$apt install --no-install-recommends build-essential fakeroot >/dev/null
$apt build-dep --no-install-recommends icewm >/dev/null
cd "$work"
$apt source --download-only "icewm=$version"
dpkg-source -x "icewm_$version.dsc" tree >/dev/null
cd tree
patch -p1 < "$here/idle-wakeups.patch"
sed -i "1s/($version)/($version+0vortex1)/" debian/changelog
DEB_BUILD_OPTIONS="nocheck parallel=$(nproc)" dpkg-buildpackage -b -uc -us > "$work/build.log" 2>&1 || { tail -30 "$work/build.log"; exit 1; }
cp "$work"/icewm_*.deb "$work"/icewm-common_*.deb "$out/"
rm -rf "$work"
ls -l "$out"
