# ojuny-installer CI targets

`ci/build` aggregates every derivation in `packages.x86_64-linux` plus every
`nixosConfigurations` toplevel.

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

Every target flake exposes one job: `hydraJobs.x86_64-linux.full`.

## Systems

Only `x86_64-linux` is exposed. The main flake is x86-only: `systems` is
`[ "x86_64-linux" ]`, the Calamares packages and installation ISOs are
x86_64-only, and no aarch64 package set exists to aggregate or check.

## Run locally

Build the aggregate from inside the target directory:

```sh
cd ci/build
nix build .#hydraJobs.x86_64-linux.full
```

```sh
cd ci/checks
nix build .#hydraJobs.x86_64-linux.full
```

The other targets follow the same form, for example
`ci/vmTests`, `ci/isos`, `ci/persistentImage`, `ci/reproducibility`,
`ci/acceptance` and `ci/installReport`.

## Check the target shape without building

```sh
nix eval --option allow-import-from-derivation true --option pure-eval true \
  --option flake-registry "" --no-write-lock-file \
  "git+file://$PWD?dir=ci/checks#hydraJobs" --apply builtins.attrNames
```

Replace `checks` with any target name. The result is `[ "x86_64-linux" ]`.

## Lock file

`ci/<target>/flake.lock` is generated once with `nix flake lock` inside the
target directory. It locks `target` to `path:../..` with no `narHash`, `rev` or
`lastModified`, so a parent source change stays visible without a lock update.
Do not run `nix flake update` and do not edit the lock.
