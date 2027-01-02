# Attended install tests

Status: test scripts and the checklist are written, no QEMU attend run has been
completed. Date: 2026-10-31.

This file records results for the three attended Calamares ISOs: main
(`nixos/iso.nix`), discovery (`nixos/discovery-iso.nix`) and offline
(`nixos/full-iso.nix`). Unattended results belong in
`docs/unattended-install.md`; that file is owned by plan 26.

## What the attended flow covers

The attended ISOs build for `x86_64-linux` and `aarch64-linux`.
`aarch64-linux` is UEFI-only and uses systemd-boot; `x86_64-linux` keeps its
UEFI and BIOS choices. The Calamares sequence is: welcome, template, locale,
keyboard, users, git origin, partition, summary, install, finished.

- The template page owns bundled versus custom, template URL, token, branch
  and the new user, hostname and hardware explanation. A custom install is the
  buddy-link flow: paste a repository link, keep that setup, and get your own
  user, hostname and hardware. The installer writes those into the clone; the
  clone does not need to arrive pre-configured for this machine. Shell setup is
  template-owned. The installer passes no shell unless you select one. The
  template's pre-generate application decides the default: `ojuny-template`
  sets zsh, while `ojuny-minimal-template` leaves the shell out and NixOS uses
  bash.
- The git origin page owns git init, origin URL, token, the credential-helper
  note, the commit author and the no-origin choice.
- The summary page is Calamares's standard summary, extended with an Ojuny
  configuration section. It recaps the account, hostname, bootloader, home
  drive, and the selected template and repository by name, alongside the
  standard location, keyboard and partition sections. It does not edit them.
- The installer scans the internal drives during install. It enables the
  optional rEFInd multiboot helper when another internal ESP or operating
  system would not be visible to systemd-boot. The supported Windows layout
  uses a separate 4 GiB ojuny ESP, so the Windows ESP triggers the helper.
  The installer rejects using the Windows ESP as the ojuny boot partition.
- The installed system enables the recovery UKI by default. It builds a signed
  recovery image on the Ojuny ESP and adds an `Ojuny Recovery` firmware entry.
  The Recovery settings page can turn it off.
- Windows NTFS is never resized. The partition choice page shows a note telling
  the user to shrink the Windows partition in Windows Disk Management and export
  the BitLocker recovery key before starting the install. Alongside mode can
  shrink EXT4, BTRFS, f2fs and vfat partitions. The live ISO does not
  include `ntfs-3g` or `ntfsresize`, so Calamares cannot offer NTFS resizing.
- Erase disk, Replace a partition and Install alongside all offer the same swap
  choice: none, swap without hibernate, or swap with hibernate.
- The home page optionally uses a second drive for `/home`. Reformat destroys
  the selected whole disk and creates one GPT partition. Existing mounts the
  selected partition without formatting it. The existing partition must be
  ext4, btrfs, xfs or f2fs, or LUKS with a passphrase; vfat and NTFS are
  rejected. LUKS is optional for reformat. An existing LUKS home is opened with
  the entered passphrase, and the generated hardware module carries the initrd
  LUKS entry. When the root is also LUKS-encrypted, the home LUKS key uses the
  root passphrase; if an existing LUKS home has a different passphrase, that
  passphrase opens it and the root passphrase is added as a second key. The
  installer mounts the home drive before hardware generation, so the generated
  `system-hardware` module records its UUID. It renames a single existing user
  directory to the primary account and recursively sets ownership to
  `1000:100`. The page is disabled when the partition page already reuses a
  `/home` partition.
- Install Windows first. Windows recreates the ESP when it installs and removes
  a Linux bootloader installed before it. Do not resize the 200 MiB Windows ESP.
  The installer creates a 4 GiB ojuny ESP in the replaced partition and leaves
  the Windows ESP unassigned. systemd-boot, rEFInd, the kernels, the initrds and
  the recovery UKI live on the ojuny ESP.
- The template may expose a `seed-home` application. When present, the
  installer runs it after preparing and copying the flake, with the target home
  path, runtime flake path, username, hostname and shell, before handing the
  home tree to the user. The installer itself writes no
  `~/.config/nix-settings-gui/config.json`.
- A custom clone or git setup failure stops the install with a blocking error.
  The error asks the user to close and reopen the installer from the `Install
  Ojuny` entry, return to the template or origin page, correct the details and
  retry. It is not a warning that lets the install finish.
- `~/.git-credentials` is written only for an HTTPS repository URL with a
  token, with mode `0600`. SSH clones get no helper. See
  `ojuny-docs/canon/09-security.md` for the deferred secrets boundary.

## Progress reporting

A fresh target device has an empty Nix store, so every installed item in the
target system closure must be added exactly once. The installer measures that
total before the pre-copy and target build start and then reports completed
items.

- Online installs evaluate the target `system.build.toplevel` derivation and
  count the unique install items returned by
  `nix-store -qR --include-outputs <drv>`. Derivations (`.drv`) and flake input
  source trees (`-source`) are not install items.
- Offline installs count the unique install items in `/etc/ojuny/flake-inputs`
  and `/etc/ojuny/target-toplevels` because the preload seeds those paths first.
- During the install, one completed `Builds` item or one completed `CopyPath`
  activity for an install item increments the completed count. The aggregate
  `CopyPaths` activity is not used for completed items because it also counts
  derivations and flake inputs; its expected count only sizes the totals.
- The flake input loading phase does not move the bar. The online pre-copy
  section maps to `0.20-0.45` and uses its own copy-path count. The item section
  starts at 45 percent; online builds hold it at 45 percent until Nix reports
  the expected build or copy work, then the item phase counts from that total.
  Offline item work starts from its precomputed total.
- Item work maps to `0.45-0.93` of the Calamares job for the target system
  build, and `0.93-0.95` for the `nixos-install` profile and bootloader step.
  The remaining five percent are held for the generated configuration and
  cleanup.
- The total grows as soon as Nix reports expected build or copy work, and the
  precomputed closure total is kept as a lower bound. The displayed percentage
  never drops, so the bar does not run ahead on copies and then fall back.
- The Calamares status line rotates every five seconds through active copy and
  build activities and shows the elapsed time for each. The install log gets
  the same heartbeat every five seconds, so a single long build leaves visible
  activity even though the item percentage is held.
- The last build log line is not streamed. The status and heartbeat identify the
  active derivation without flooding the log with compiler output.

The percentage is item completion, not elapsed time. A single long build or a
single large store path can hold the bar at one item until that item finishes.

## Resource guard

Any template can require a build larger than the live machine. The installer
does not assume a package list or a build type; it enforces a resource contract
around whatever the template's closure needs.

Where install writes go:

- The installer evaluates and builds the target system itself with
  `nix build --store <root> --eval-store <root>`. Flake inputs, source trees,
  IFD outputs and build results all land in the target store on the target disk.
- `nixos-install` is then run with `--system <toplevel>`, so it does not
  evaluate or build anything. It only sets the system profile and runs the
  bootloader step. Before the call the installer creates `<root>/run` and links
  `<root>/run/current-system` to `/nix/var/nix/profiles/system`, and appends
  `/nix/var/nix/profiles/system/sw/bin` to the child `PATH`. Inside the
  `nixos-install` chroot that path is the target profile, so the bootloader
  step resolves `mount` and `switch-to-configuration` from the installed system
  regardless of the template's nixpkgs revision.
- The staging flake is created under `<root>/var/tmp/ojuny-install` instead of
  `/tmp`, so it is on the target disk.
- `TMPDIR`, `XDG_CACHE_HOME` and `XDG_STATE_HOME` for the Nix process point at
  that same scratch directory.

The live RAM layer therefore grows with the live session only, not with the
template. A template that pulls a large input tree or builds a large artifact
uses the target disk, not the installer's RAM.

On `aarch64-linux`, target derivations that are built locally copy their build
inputs, including source trees, `-dev` outputs and build-time toolchains, into
the target store. Those paths remain in the target store during the install, so
the target disk must have room for the build frontier in addition to the
installed system closure. This is accepted in exchange for keeping the offline
preload frontier intact.

The live ISO store is also a local substituter for the target build. Any path
already present in the live store is copied into the target store instead of
being built again. Signature checks are disabled for that local substituter.
Online mode keeps `cache.nixos.org` in the substituter list; offline mode uses
only the local store and overrides Nix `substitute` so offline detection does
not disable substitution. The custom
`nom-cache-discovery` fork is prebuilt with the other Ojuny packages, so the
base template does not rebuild it on the target. In online custom mode the
prebuild list is filtered against the evaluated target closure. Shared prebuilt
Ojuny packages are copied; only paths the custom system does not contain are
dropped. The offline preload copies the flake inputs and the target system
toplevels, not the build frontier. The ISO store keeps the frontier and the
live store remains the substituter, so build-time paths are copied on demand
instead of being pushed to the target up front. A custom template that needs
paths absent from the live store still needs network or a cache.

Before the build starts, and before the offline preload, the guard checks:

- free space on the target filesystem against a floor plus an estimate built
  from the closure item count (8 MiB per missing item, 4 GiB scratch budget),
  with 1 GiB kept in reserve,
- free space on the live filesystem (256 MiB reserve),
- `MemAvailable` (64 MiB floor),
- build parallelism from `MemTotal`: 1 job and 1 core below 8 GiB, 1 job and
  up to 2 cores below 24 GiB, 1 job and up to 4 cores below 48 GiB, then up to
  2 jobs and 4 cores. The same `max-jobs` and `cores` values are passed to
  `nix build` and `nixos-install`.

During the target build and `nixos-install`, the five second heartbeat samples
the same values and counts live descendants of the Nix process. The install
aborts with a blocking error when the target reserve is breached, the live layer
reserve is breached, or memory falls below the floor. It only aborts for a
stalled build when there has been no output and no live build process for 30
minutes, or for 30 seconds after the root Nix process has gone. A source build
can be silent for a long time; the long window lets it finish while the Nix
process is alive.

The abort terminates the process group, writes the reason and the last 40
output lines to `/tmp/ojuny-install.log`, and raises an error that Calamares
shows instead of holding at a percentage.

## Status

No attended run has been completed in this pass. QEMU was not run. Every row is
pending.

| Case | ISO | Status | Notes |
| --- | --- | --- | --- |
| Bundled template, no origin | main | Pending | Not run |
| Bundled template, no origin | discovery | Pending | Not run |
| Bundled template, no origin | offline | Pending | Not run |
| Custom template from a local git repository | main | Pending | Not run |
| Custom template over HTTPS with a token | main | Pending | Not run |
| Custom template over SSH | main | Pending | Not run |
| Git origin over HTTPS with a token | main | Pending | Not run |
| Git origin over SSH | main | Pending | Not run |
| No origin | main | Pending | Not run |

## Test scripts

Both scripts are written and are not run in this pass.

- `scripts/test-custom-install.sh` boots the attended ISO, clones a custom
  template, and checks the installed disk.
- `scripts/test-git-presetup-install.sh` boots the attended ISO, uses the
  bundled template, and checks the initial commit and the optional origin.

Both scripts accept an existing disk with `--check-only` and otherwise start
QEMU. They use a UEFI VM, an ESP plus ext4 root, and a qcow2 target disk. The
operator completes the Calamares pages and powers off. The script then connects
the disk with `qemu-nbd`, mounts the root partition read-only and runs the
assertions.

Custom-mode assertions:

- `/home/<user>/repos/nix-flake` exists and is a git repository.
- `git remote get-url origin` matches the template URL.
- The hardware regeneration commit exists on top of the cloned history.
- `~/.git-credentials` exists with mode `0600` only for an HTTPS URL with a
  token. It does not exist for a local or SSH repository.

Git pre-setup assertions:

- `/home/<user>/repos/nix-flake` exists and is a git repository.
- `git log -1 --format=%an <%ae>` is `Ojuny Installer <installer@ojuny.local>`.
- With an origin, `git remote get-url origin` matches the entered URL.
- With no origin, the repository has no remotes.
- `~/.git-credentials` exists with mode `0600` only for an HTTPS origin with a
  token.

## Install log

The installer writes a timestamped log to `~/ojuny-install.log` on the
installed system. It contains the installer phases, the `nixos-install` output
and the Calamares log. Copy it off the machine after a run.

## Failure cases to exercise by hand

- Custom mode with a bad URL stops before `nixos-install` and shows the clone
  error.
- Custom mode with a bad branch stops at the clone and names the branch.
- A custom template without host or user modules is prepared by the installer;
  a preparation application that fails stops at the preparation step.
- Custom mode with a bad HTTPS token stops at the clone.
- A git origin failure after install stops and names the git setup step.
- Non-fatal optional edits still warn and continue; they are not treated as
  install failures.

## Hand-off rows for plan 26

Plan 26 owns `notes/Ojuny Deployment Methods.md` and the offline and remote
statements. These rows are prepared for that table and are not edited into it
here.

| item | done | tested |
| --- | --- | --- |
| main ISO - custom template | yes (theoretically) | no |
| discovery ISO - custom template | yes (theoretically) | no |
| offline ISO - custom template (default system installs without network; see [README](../README.md#requirements)) | yes (theoretically) | no |
| main ISO - git origin (HTTPS token) | yes (theoretically) | no |
| main ISO - git origin (SSH) | yes (theoretically) | no |
| main ISO - no origin | yes | no |
