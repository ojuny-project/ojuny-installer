#!/usr/bin/env bash
set -euo pipefail

repo="$(cd "$(dirname "$0")/.." && pwd)"
iso="${1:-$repo/result}"
dest="${2:-$repo/result-extract}"

if [ ! -f "$iso" ]; then
  echo "usage: $0 [ISO] [DEST]" >&2
  echo "defaults: $repo/result $repo/result-extract" >&2
  exit 2
fi

if [ -e "$dest" ]; then
  if [ ! -d "$dest" ] || [ -n "$(ls -A "$dest" 2>/dev/null)" ]; then
    echo "error: $dest exists and is not empty; remove it or pass another DEST" >&2
    exit 1
  fi
fi

mkdir -p "$dest"

nix --extra-experimental-features "nix-command flakes" shell nixpkgs#libarchive -c \
  bsdtar -xf "$iso" -C "$dest"

if [ ! -f "$dest/nix-store.squashfs" ]; then
  echo "error: $dest/nix-store.squashfs was not extracted" >&2
  exit 1
fi

nix --extra-experimental-features "nix-command flakes" shell nixpkgs#squashfsTools -c \
  unsquashfs -no-progress -d "$dest/unsquash" "$dest/nix-store.squashfs"

echo "extracted $iso to $dest"
echo "store: $dest/unsquash"
