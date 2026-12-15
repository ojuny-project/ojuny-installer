# ojuny-installer CI targets

`ci/build` aggregates every derivation in `packages.<system>` plus every
`nixosConfigurations` toplevel whose host platform matches the system.

`ci/checks` runs the light product checks, the compiler and inventory checks,
and the checks in `tests/light-nix/checks.nix`. It excludes the install-report
checks and the default aggregate so it does no ISO, VM, disk-image or
acceptance work.

`ci/vmTests` runs the partition, install and VM checks from `tests/heavy`.
`ci/isos` runs the ISO size and ISO content checks. `ci/persistentImage` runs
the persistent image build and runtime checks. `ci/reproducibility` builds the
ISO twice in separate stores and compares the hashes. `ci/acceptance` runs the
graphical acceptance sessions. `ci/installReport` runs the install-report
package check and the collect-install-report check.

Every target flake exposes one job per system: `hydraJobs.<system>.full`.

## Systems

The installer flake exposes `x86_64-linux` and `aarch64-linux`. All target
flakes except `ci/persistentImage` expose both systems. `ci/persistentImage`
remains `x86_64-linux` only because the deprecated persistent image target is
kept unchanged on x86_64. BIOS boot paths and the x86 firmware/BIOS QEMU flow
are retained only for `x86_64-linux`; the aarch64 install VM uses
`qemu-system-aarch64` with the AAVMF UEFI firmware from nixpkgs. CI target lock
files are nested locks; after a target input change, update each target with
`nix flake update target` inside the target directory.

## Run locally

Build the aggregate from inside the target directory:

```sh
cd ci/build
nix build .#hydraJobs.x86_64-linux.full
nix build .#hydraJobs.aarch64-linux.full
```

```sh
cd ci/checks
nix build .#hydraJobs.x86_64-linux.full
nix build .#hydraJobs.aarch64-linux.full
```

The other targets follow the same form, for example
`ci/vmTests`, `ci/isos`, `ci/reproducibility`, `ci/acceptance` and
`ci/installReport`. `ci/persistentImage` exposes `x86_64-linux` only.

## Check the target shape without building

```sh
nix eval --option allow-import-from-derivation true --option pure-eval true \
  --option flake-registry "" --no-write-lock-file \
  "git+file://$PWD?dir=ci/checks#hydraJobs" --apply builtins.attrNames
```

Replace `checks` with any target name. The result is
`[ "aarch64-linux" "x86_64-linux" ]` for the dual-system targets and
`[ "x86_64-linux" ]` for `ci/persistentImage`.

## Lock file

`ci/<target>/flake.lock` is generated once with `nix flake lock` inside the
target directory. It locks `target` to `path:../..` with no `narHash`, `rev` or
`lastModified`, so a parent source change stays visible without a lock update.
Do not run `nix flake update` and do not edit the lock.
