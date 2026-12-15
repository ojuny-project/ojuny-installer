# ojuny-installer

`ojuny-installer` builds the Calamares live ISO and the unattended installer ISO for [ojuny-template](https://github.com/ojuny-project/ojuny-template) on NixOS. The attended image runs a rebranded Calamares, partitions the target with optional LUKS2 root encryption, copies the pinned template to `/home/<user>/repos/nix-flake`, and runs `nixos-install --flake`. The unattended image does the same install without interaction, using disko for the disk layout.

> Status: untested. The ISOs build and the attended image boots in QEMU, but no install has been completed. Applies to commit `7680158`. Last verified 2026-11-03.

## Requirements

- `x86_64-linux` or `aarch64-linux` with Nix and flakes enabled. An `x86_64-linux` host builds the `aarch64-linux` outputs through QEMU binfmt or a remote aarch64 builder.
- 4 GB RAM and a 30 GB target disk.
- An 8 GB USB key. The offline images are checked against 8,000,000,000 bytes.
- Network access is needed to build and for online installs. The offline images carry the target closure and the template's locked flake inputs, so the default full-system install runs without network. Non-default hardware modules, out-of-tree drivers and optional patches can still need it.

## Build

The six ISO targets in `flake.nix` are built per system. Build for the host system with the short package name, or explicitly for either supported system:

```sh
# x86_64-linux
nix build .#packages.x86_64-linux.ojuny-iso               # attended, online
nix build .#packages.x86_64-linux.ojuny-iso-discovery     # attended, discovery cache
nix build .#packages.x86_64-linux.unattended-iso          # unattended, online
nix build .#packages.x86_64-linux.unattended-iso-discovery
nix build .#packages.x86_64-linux.ojuny-iso-offline       # attended, full system
nix build .#packages.x86_64-linux.unattended-iso-offline  # unattended, full system

# aarch64-linux
nix build .#packages.aarch64-linux.ojuny-iso
nix build .#packages.aarch64-linux.ojuny-iso-discovery
nix build .#packages.aarch64-linux.unattended-iso
nix build .#packages.aarch64-linux.unattended-iso-discovery
nix build .#packages.aarch64-linux.ojuny-iso-offline
nix build .#packages.aarch64-linux.unattended-iso-offline
```

The `x86_64-linux` configuration names keep their existing names; the aarch64 counterparts add the `-aarch64` suffix, for example `ojuny-iso-aarch64` and `ojuny-unattended-offline-aarch64`. Aarch64 artifact base names include `-aarch64-linux` and the output file names include `-aarch64`, while the x86 output names stay unchanged. The six ISOs are separate per-architecture images, not a combined multi-architecture image. The deprecated `ojuny-image-persistent` target stays `x86_64-linux` only.

Images land in `result/iso/*.iso`; offline images carry the full system runtime closure. Build the unattended image with the settings wrapper. The target system defaults to the host; pass `--system aarch64-linux` to build an aarch64 ISO from an `x86_64-linux` host:

```sh
nix run github:ojuny-project/ojuny-installer#make-unattended-iso
nix run github:ojuny-project/ojuny-installer#make-unattended-iso -- --system aarch64-linux --online
```

Build the persistent image (deprecated, use `ojuny-liveimg` for image creation):

```sh
nix run .#make-persistent-image
```

## Run in QEMU

Create a 20 GB qcow2 disk and boot the attended ISO:

```sh
qemu-img create -f qcow2 /tmp/ojuny-test.qcow2 20G
firmware="$(nix build --no-link --print-out-paths nixpkgs#OVMF.fd)/FV/OVMF.fd"
iso="$(echo result/iso/*.iso)"

qemu-system-x86_64 \
  -enable-kvm -m 4096 -smp 4 -cpu host \
  -bios "$firmware" \
  -device virtio-vga-gl \
  -device virtio-keyboard-pci -device virtio-tablet-pci \
  -drive file="$iso",media=cdrom,readonly=on \
  -drive file=/tmp/ojuny-test.qcow2,if=virtio \
  -netdev user,id=net0 -device virtio-net-pci,netdev=net0 \
  -display gtk,gl=on
```

The VM needs `virtio-vga-gl` with `gl=on`; plain VGA, QXL and 2D `virtio-vga` render the Wayland session incorrectly. The attended ISO has been booted with 4 GB RAM and two threads; install time is not measured. Use `-nic none` to test an offline image.

On `aarch64-linux` the ISO is UEFI-only. On an `x86_64-linux` host, build the aarch64 ISO and boot it with `qemu-system-aarch64` and the AAVMF firmware from the aarch64 nixpkgs:

```sh
nix build .#packages.aarch64-linux.ojuny-iso
qemu-img create -f qcow2 /tmp/ojuny-aarch64-test.qcow2 20G
firmware="$(nix build --no-link --print-out-paths nixpkgs#legacyPackages.aarch64-linux.OVMF.fd)"
cp "$firmware/FV/AAVMF_VARS.fd" /tmp/ojuny-aarch64-vars.fd
chmod u+w /tmp/ojuny-aarch64-vars.fd
iso="$(echo result/iso/*aarch64*.iso)"

qemu-system-aarch64 \
  -machine virt -cpu max -m 4096 -smp 4 \
  -drive if=pflash,format=raw,unit=0,readonly=on,file="$firmware/FV/AAVMF_CODE.fd" \
  -drive if=pflash,format=raw,unit=1,format=raw,file=/tmp/ojuny-aarch64-vars.fd \
  -device virtio-gpu-gl-pci \
  -device virtio-keyboard-pci -device virtio-tablet-pci \
  -drive file="$iso",media=cdrom,readonly=on \
  -drive file=/tmp/ojuny-aarch64-test.qcow2,if=virtio \
  -netdev user,id=net0 -device virtio-net-pci,netdev=net0 \
  -display gtk,gl=on
```

Use `-enable-kvm -cpu host` instead of `-cpu max` on a native `aarch64-linux` host.

## Write to USB

Write the ISO with Etcher or Rufus. For the raw persistent image, [docs/persistent-image.md](docs/persistent-image.md) gives the DD command and the Ventoy steps.

## Install paths

- Attended: boot the ISO and complete the Calamares pages. See [docs/attended-install.md](docs/attended-install.md). Choose the bundled template or paste a custom template repository link. A custom install keeps that setup and writes your user, hostname and hardware into the clone. The home page optionally uses a second drive as `/home`, either reformatted or reused without formatting.
- Unattended: build with `make-unattended-iso`; the service wipes the configured disk. See [docs/unattended-install.md](docs/unattended-install.md).
- Offline: use an attended or unattended full-system image. See [docs/offline-install.md](docs/offline-install.md).
- Remote: use [nix-connect](https://github.com/ojuny-project/nix-connect). The template's `remote-setup.sh`, `remote-install.sh` and `prepare-remote-repository.sh` scripts, and their `remote-setup`, `remote-install` and `prepare-remote-repository` apps, are deprecated. See [docs/remote-deployment.md](docs/remote-deployment.md).

The attended and unattended installers copy the template to
`/home/<user>/repos/nix-flake` and write the discovered `system-hardware`,
`users`, configuration and host modules from the target mounts and the account
page. A custom template keeps the sender's setup and receives the new user,
hostname and hardware. Shell setup stays with the template: the installer
passes no shell unless you select one, `ojuny-template` sets zsh, and
`ojuny-minimal-template` leaves the shell out so NixOS uses bash. The prebuilt Ojuny packages are filtered against the
custom target closure: shared packages such as Dux, Mango and the settings GUI
are copied from the ISO, and only paths the custom system does not use are
dropped. The offline preload copies the flake inputs and the target system
toplevels, not the build frontier. The ISO store keeps the frontier and the
live store remains the substituter, so build-time paths are copied on demand
instead of being pushed to the target up front. A custom template that needs
paths absent from the live store still needs network or a cache. When a module does not exist, the fallback is
`modules/00-hardware.nix`, `modules/00-user.nix` and `modules/00-host.nix`.
The attended installer also registers `nixosConfigurations.<hostname>`. The
unattended installer updates the discovered host module when the template
ships one.

## Limits

- `x86_64-linux` and `aarch64-linux`. UEFI uses systemd-boot. BIOS uses GRUB with a generated keyfile for encrypted boot and is available only on `x86_64-linux`; aarch64 is EFI-only.
- The unattended ISO wipes the configured disk and does not configure Wi-Fi.
- The attended installer can shrink XFS, EXT4, BTRFS, f2fs and vfat partitions,
  and install alongside an existing system. It does not resize NTFS; shrink the
  Windows partition in Windows Disk Management first and export the BitLocker
  recovery key.
- Every install mode offers the same swap choice: none, swap without hibernate,
  or swap with hibernate.
- Every attended and unattended install can use a second drive as `/home`. The
  reformat mode destroys the selected drive. The existing mode keeps the
  partition and accepts ext4, btrfs, xfs and f2fs. LUKS is optional for a
  reformatted home drive and supported for an existing LUKS home with its
  passphrase. When the root is also LUKS-encrypted, `/home` uses the same root
  passphrase so one key unlocks both; an existing LUKS home with a different
  passphrase gets the root passphrase added as a second key. The boot
  passphrase is prompted by initrd. vfat and NTFS home partitions are rejected.
  The installer renames the single existing user directory to the primary
  account and sets its ownership to `1000:100`.
- Windows must be installed first; Windows recreates the ESP and removes a
  Linux bootloader installed before it. The 200 MiB Windows ESP is not resized.
  The installer creates a 4 GiB ojuny ESP in the replaced partition and leaves
  the Windows ESP unassigned. systemd-boot, rEFInd, the kernels, the initrds and
  the recovery UKI live on the ojuny ESP.
- On UEFI, the installer restores the firmware boot order it captured before
  `nixos-install`, then inserts `Linux Boot Manager` above the first internal
  entry. This cancels the one-time move to the top done by `bootctl install`, so
  external entries keep their positions.
- The attended installer enables the optional rEFInd "Other systems" helper
  when another internal ESP or operating system would not be visible to
  systemd-boot.
- The live, discovery and offline ISOs import `nixos/debug.nix`, a temporary
  SSH and troubleshooting probe. Remove that module and its three imports
  before release.
- Offline images cover the default full system; unusual hardware, out-of-tree drivers and optional patches still need network.
- Ten prebuilt applications dominate build time.
- `remote-setup.sh`, `remote-install.sh`, `prepare-remote-repository.sh` and
  `make-persistent-image` are deprecated, together with the matching flake
  apps. Use nix-connect for remote deployment and `ojuny-liveimg` for image
  creation.

## Documentation

- [Attended install tests](docs/attended-install.md): the attended flow and pending runs.
- [Unattended install ISO](docs/unattended-install.md): each variant and the install flow.
- [Offline install ISOs](docs/offline-install.md): store contents and size limit.
- [Persistent image](docs/persistent-image.md): deprecated; use `ojuny-liveimg`.
- [Remote deployment](docs/remote-deployment.md): deprecated; use nix-connect.

## Contributing

Report issues on GitHub. A patch includes the change, a passing `nix flake check`, and a matching documentation update.

## License

GPL-3.0. See [LICENSE](LICENSE). Built on NixOS, nixpkgs and Calamares, and installs [ojuny-template](https://github.com/ojuny-project/ojuny-template).
