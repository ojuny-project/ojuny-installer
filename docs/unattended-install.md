# Unattended install ISO

Build an unattended installer ISO from an `ojuny-template` fork. The ISO
partitions the target disk, copies the flake to
`/home/<user>/repos/nix-flake`, regenerates the hardware data, writes a disko
module into the installed flake, runs `nixos-install --flake`, and leaves the
modified flake in the installed system.

There are three variants:

- Online: minimal live environment, downloads flake inputs.
- Offline: full target closure, installs without network access.
- Discovery: minimal live environment with `nix-cache-discovery`, so the flake
  closure can be pulled from other Ojuny devices on the same network.

## Build

The build script is a flake app, so it does not need a checkout:

```sh
nix run github:ojuny-project/ojuny-installer#make-unattended-iso
```

The script shows a variant menu and prompts for the template, disk, firmware,
account, password and SSH keys. Pressing Enter through the prompts uses the base
template with a generic `user` account on host `ojuny`. Those defaults are the
publishable images.

The template is passed through `--override-input ojuny-template`, so a fork URL
or local path is used directly. No clone or repository modification is needed
before building. `--template` and `--flake` accept the same value.

The target system defaults to the host. Pass `--system x86_64-linux` or `--system aarch64-linux` to select the per-system ISO. On an `x86_64-linux` host, build the aarch64 ISO with `--system aarch64-linux`; the build uses QEMU binfmt or a remote aarch64 builder. The interactive menu offers both systems and omits BIOS when the aarch64 system is selected.

Use `--branch` to build from a branch of a git template:

```sh
nix run github:ojuny-project/ojuny-installer#make-unattended-iso -- \
  --branch main
```

For `github:` and `gitlab:` refs the branch is appended to the ref. For `git+`,
`http`, `https`, `ssh` and `git@` refs it is passed as `ref=<branch>`. An empty
branch uses the repository default. `--branch` is rejected with a local
template path. In interactive mode the script lists the branches reported by
`git ls-remote --heads` for a git URL, but any branch name may be typed.

The variant menu is skipped when one of these flags is given:

```sh
nix run github:ojuny-project/ojuny-installer#make-unattended-iso -- --online
nix run github:ojuny-project/ojuny-installer#make-unattended-iso -- --offline
nix run github:ojuny-project/ojuny-installer#make-unattended-iso -- --discovery
```

Use `--dry-run` to inspect the settings and build command without building.

The ISO is copied to `./result-unattended/`.

## Install flow

1. The live ISO boots to a console and starts `ojuny-unattended-install`.
2. The service waits for the target disk, checks that it is not mounted, and
   optionally counts down before wiping it.
3. `disko` creates a GPT layout with an ESP, an ext4 root or a LUKS2-encrypted
   ext4 root, and an optional swap partition. On `x86_64-linux` it also creates
   the 1 MiB BIOS boot partition; the aarch64 layout is EFI-only and has no
   BIOS boot partition.
4. When the home mode is `reformat` or `existing`, the selected home disk or
   partition is prepared and mounted at `/mnt/home`. Reformat destroys the
   selected whole disk and creates one GPT partition. Existing keeps the
   partition and accepts ext4, btrfs, xfs and f2fs, or LUKS with a passphrase.
   LUKS is optional for reformat. When the root is also LUKS-encrypted, the
   home LUKS key uses the root passphrase; if an existing LUKS home has a
   different passphrase, that passphrase opens it and the root passphrase is
   added as a second key. The primary user directory is normalized to
   `1000:100` before the flake is copied.
5. The flake snapshot is copied to `/mnt/home/<user>/repos/nix-flake`.
   `/etc/ojuny/flake` is the ISO's bundled template source, not the installed
   flake location. The installed location is `ojuny.repoPath`, projected to
   `/etc/ojuny/flake-path`.
6. `regenerate-hardware` writes the facter report and hardware data for the
   target.
7. The installer replaces the discovered `system-hardware` module, or `modules/00-hardware.nix`, with a generic
   hardware module that contains the disko layout and bootloader. The installed
   system keeps the layout for future redeployments. The user module is the only
   other generated file. The home disk is added to the generated disko layout
   when a home drive is selected.
8. The copy is initialized as a git repository, committed, and moved to
   `templateBranch` when it is set.
9. The installer creates `/mnt/run` and links `/mnt/run/current-system` to
   `/nix/var/nix/profiles/system`, then runs
   `nixos-install --flake /mnt/home/<user>/repos/nix-flake#<host>` with
   `/nix/var/nix/profiles/system/sw/bin` appended to `PATH`. Inside the
   `nixos-install` chroot that is the target profile, so the bootloader step
   works regardless of the template's nixpkgs revision.
10. When the template exposes a `seed-home` application, the installer runs it
    with the target home path, the runtime flake path, the username, hostname
    and shell. The flake and home are then chowned to the target user. A
    template without `seed-home` gets no installer-written settings GUI
    configuration.
11. The machine reboots or powers off.

Build parallelism is capped from `MemTotal` the same way as the attended
installer: 1 job and 1 core below 8 GiB, 1 job and up to 2 cores below 24 GiB,
1 job and up to 4 cores below 48 GiB, then up to 2 jobs and 4 cores. The same
`max-jobs` and `cores` values are passed to the target build and
`nixos-install`.

On failure the service prints the error and starts a shell on tty1. The target
is not rebooted automatically.

## Discovery variant

The discovery ISO runs `nix-cache-discovery` on port 5055 and points the install
service at the local cache. The service waits for the local cache instead of
the public cache. If no peer answers, the install continues and falls back to
the normal substituters.

## Settings

The settings are stored in a temporary flake input. They never enter the
repository. The password is hashed with `mkpasswd` before the ISO is built. If
no password and no SSH key are set, the installer sets
`users.allowNoPasswordLogin` so NixOS accepts the intentionally locked account
instead of refusing the build.

- `mode`: `custom` or `bundled`. Both write the account, hostname and hardware
  into the installed flake; `custom` prefers the template's own preparation
  applications, `bundled` uses the ISO helper.
- `disk`: `auto` or a block device, preferably `/dev/disk/by-id/...`.
- `firmware`: `auto`, `efi` or `bios`. `bios` is accepted only on
  `x86_64-linux`; aarch64 builds reject it and use UEFI.
- `host`, `username`, `fullName`, `hashedPassword`, `sshKeys`.
- `shell`: empty passes no shell. The template's pre-generate application
  decides the default; `ojuny-template` sets zsh and `ojuny-minimal-template`
  leaves it out so NixOS uses bash.
- `timezone`, `locale`, `keymap`.
- `swapSize`: `0` disables the swap partition.
- `home.mode`: `none`, `reformat` or `existing`.
- `home.disk`: whole disk for `reformat`.
- `home.partition`: existing partition for `existing`.
- `home.filesystem`: `ext4`, `btrfs`, `xfs` or `f2fs` for `reformat`.
- `home.encrypt`: encrypt a reformatted home drive with LUKS2. When root
  encryption is enabled, the home drive reuses the root passphrase.
- `home.passphrase`: LUKS passphrase for a reformatted encrypted home or an
  existing LUKS home. It may be empty when root encryption is enabled; the root
  passphrase is then used for a new home, or added as a second key to an
  existing LUKS home that opened with a different passphrase.
- `confirmSeconds`: countdown before wiping the disk.
- `finalAction`: `reboot` or `poweroff`.
- `cloneRelative`: path below the home directory, default `repos/nix-flake`.
- `stateVersion`: used by the generated configuration.
- `templateBranch`: branch selected with `--branch`, default empty for the
  template's default branch. The installed flake's initial git repository is
  moved to this branch after the first commit.

## Generic disk and firmware selection

The default settings use:

```nix
disk = "auto";
firmware = "auto";
```

At boot the installer lists whole internal disks and rejects any disk that is:

- removable or connected over USB
- read-only
- smaller than 8 GiB
- the live install medium
- mounted or containing a mounted partition

Existing partitions, including a vfat ESP and a previous system, do not make a
disk ineligible. The target is always wiped.

If exactly one eligible disk remains, it is selected after the countdown. If
several remain, the installer shows a console menu with the device path, size
and model, and requires an explicit number. If none remain, it fails to tty1.

Firmware is selected from `/sys/firmware/efi`: systemd-boot on UEFI, GRUB on
BIOS. BIOS is only valid on `x86_64-linux`; aarch64 builds and the unattended
runtime reject `bios`. The disko layout creates the ESP on both systems and
adds the BIOS boot partition only on `x86_64-linux`. The generated hardware
module writes `nixpkgs.hostPlatform` from the live installation architecture,
so the installed flake matches the ISO. The generated installed host block
does not hardcode a system; the host platform comes from `system-hardware`.

An explicit `/dev/...` value skips the candidate list but is still validated
against the same rejections before disko runs. disko is invoked with
`--yes-wipe-all-disks`, so the wipe itself needs no console confirmation.

## Install log

The unattended installer writes a timestamped log to `~/ojuny-install.log` on
the installed system. It contains the installer phases and the `nixos-install`
output. Copy it off the machine after a run.

## Hardware test checklist

No QEMU run is part of this repository. Test each image on real hardware:

1. Write the ISO to a USB key.
2. Boot the target machine and confirm the unattended service starts.
3. Confirm the target disk is wiped only after the countdown.
4. Confirm the installed system boots and the Ojuny desktop starts.
5. Confirm the discovered `system-hardware` module, or `/home/<user>/repos/nix-flake/modules/00-hardware.nix`,
   contains the disko layout.
6. Confirm the installed system still has `disko`, `deploy-rs` and
   `nixos-anywhere`.

## Limitations

- The online and discovery variants need network access.
- The offline ISO is a full-system image and is significantly larger.
- Destructive: the configured disk is wiped without an interactive installer.
- Supports `x86_64-linux` and `aarch64-linux`.
- UEFI is supported on both systems. BIOS is supported only on `x86_64-linux`.
  The firmware setting is fixed at ISO build time.
- LUKS2 root encryption is optional through `--encrypt`; the passphrase is
  stored on the live ISO with mode `0600`.
- The optional home drive is selected at build time. Reformat destroys the
  selected whole disk and creates one GPT partition. Existing keeps the
  partition and accepts ext4, btrfs, xfs and f2fs, or LUKS with a passphrase.
  LUKS is optional for reformat. When the root is LUKS-encrypted, `/home` uses
  the same passphrase so one key unlocks both. vfat and NTFS home partitions
  are rejected.
- The ISO installs the flake snapshot it was built from.
- Wi-Fi is not configured by the unattended service. Use a wired connection.
