# Offline install ISOs

The offline ISOs are separate full-system targets. The live environment contains
the full Ojuny system instead of the cut-down installer system, so the target
closure and the live closure overlap heavily. The images also carry the build
inputs needed by `nixos-install`. See the README's
[Requirements](../README.md#requirements) for the build and install network
boundaries.

## Build

Attended offline ISO:

```sh
nix build .#packages.x86_64-linux.ojuny-iso-offline
nix build .#packages.aarch64-linux.ojuny-iso-offline
```

The image is written to `result/iso/*.iso`.

Unattended offline ISO:

```sh
nix run .#make-unattended-iso -- --offline \
  --system aarch64-linux \
  --flake "$HOME/repos/my-template" \
  --disk /dev/disk/by-id/...
```

The target system defaults to the host. The image is copied to
`result-unattended/`.

## Outputs

- `packages.<system>.ojuny-iso-offline`
- `packages.<system>.unattended-iso-offline`
- `nixosConfigurations.ojuny-iso-offline` (`x86_64-linux`) and
  `nixosConfigurations.ojuny-iso-offline-aarch64` (`aarch64-linux`)
- `nixosConfigurations.ojuny-unattended-offline` (`x86_64-linux`) and
  `nixosConfigurations.ojuny-unattended-offline-aarch64` (`aarch64-linux`)

The online outputs are unchanged. The aarch64 artifact base names include
`-aarch64-linux` and the output file names include `-aarch64`.

## Size

An 8 GB USB has about 7.4 GiB usable. The hard flake check is 8,000,000,000
bytes and the warning threshold is 7,400,000,000 bytes. Check a built image
with:

```sh
scripts/check-iso-size.sh path/to/image.iso
```

If an image is too large, remove the latest-kernel target first, then the extra
bootloader packages, then the non-default shell and locale extras. Do not remove
the full system or the main target closure.

## What the offline store contains

- The full live system closure from the full-system target.
- The installed target toplevel and its `.drvPath`.
- The latest-kernel target toplevel and its `.drvPath`.
- GRUB, `grub2_efi` and `efibootmgr` for the x86 boot paths; aarch64 carries
  `efibootmgr` and uses the systemd-boot EFI path.
- x86 microcode packages on `x86_64-linux` only.
- `fish` and `glibcLocales` for the install-time choices.
- The offline target closure matches the image architecture.

The image does not include the full build-dependency closure. Including it pulls
in sources, `-dev` and `-man` outputs and can add tens of GiB. Add a specific
path only when a manual offline test reports it missing.

The target hardware is generated at install time. The prebuilt target uses a
generic hardware module with the target architecture's `nixpkgs.hostPlatform`.
The package closure matches; the final toplevel and initrd are built locally
from the offline store. Squashfs compression uses the x86 BCJ filter only on
`x86_64-linux`; aarch64 uses the architecture-neutral xz settings. The generated
preload path list is selected per system and the aarch64 image does not include
the x86 preload list.

## Manual hardware matrix

- Attended, EFI, ext4, network disconnected.
- Attended, EFI, LUKS, network disconnected.
- Attended, BIOS, ext4, network disconnected.
- Attended, BIOS, LUKS, network disconnected.
- Unattended, EFI, ext4, custom and bundled, network disconnected.
- Unattended, EFI, LUKS, custom and bundled, network disconnected.
- Unattended, BIOS, ext4, custom and bundled, network disconnected (x86_64 only).
- Unattended, BIOS, LUKS, custom and bundled, network disconnected (x86_64 only).
- Attended and unattended, EFI, `aarch64-linux`.

For each case verify that the install completes, the installed system boots, the
desktop starts, and `nixos-rebuild switch` works without network access.

## Limits

- The offline store covers the default full system and common install choices.
  Unusual hardware modules, out-of-tree drivers and optional patches still need
  network access.
- The offline ISO is significantly larger than the online ISO.
- The offline preload frontier is kept intact. On `aarch64-linux`, target
  derivations that are built locally copy build-time paths from that frontier,
  including source trees and build-time outputs, into the target store, so the
  target disk must have room for them in addition to the installed system
  closure.
- The unattended offline ISO still needs a wired connection for the online
  variant only. The offline variant does not configure Wi-Fi either.
