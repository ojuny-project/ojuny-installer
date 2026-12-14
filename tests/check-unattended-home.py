#!/usr/bin/env python3
"""Check the unattended generated hardware module for the home disk."""

import argparse
import importlib.util
import os
import pathlib
import subprocess
import sys
import tempfile

PARSER = argparse.ArgumentParser()
PARSER.add_argument("--root", default=str(pathlib.Path(__file__).resolve().parents[1]))
ARGS = PARSER.parse_args()
ROOT = pathlib.Path(ARGS.root).resolve()
sys.path.insert(0, str(ROOT / "nixos"))
sys.path.insert(0, str(ROOT / "packages/ojuny-calamares-extensions/modules/ojuny"))

SPEC = importlib.util.spec_from_file_location(
    "unattended_install", ROOT / "nixos" / "unattended-install.py"
)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def settings():
    return {
        "disk": "/dev/vda",
        "firmware": "bios",
        "swapSize": "0",
        "encryption": {"enable": False},
    }


def generate(home):
    with tempfile.TemporaryDirectory() as directory:
        root = pathlib.Path(directory)
        MODULE.write_hardware(root, settings(), home)
        path = root / "modules" / "00-hardware.nix"
        text = path.read_text(encoding="utf-8")
        environment = dict(os.environ)
        environment["NIX_STATE_DIR"] = str(root / "nix-state")
        environment["NIX_LOG_DIR"] = str(root / "nix-log")
        environment["NIX_DATA_DIR"] = str(root / "nix-data")
        subprocess.run(
            ["nix-instantiate", "--parse", str(path)],
            check=True,
            env=environment,
        )
        return text


def main():
    reformat = generate(
        {
            "mode": "reformat",
            "device": "/dev/disk/by-id/home-disk",
            "filesystem": "ext4",
        }
    )
    if "disko.devices.disk.home" not in reformat:
        print("FAIL: reformat home disk is missing")
        return 1
    if 'type = "gpt"' not in reformat or 'format = "ext4"' not in reformat:
        print("FAIL: reformat home layout is incomplete")
        return 1

    existing = generate(
        {
            "mode": "existing",
            "device": "/dev/disk/by-id/home-partition",
            "filesystem": "btrfs",
        }
    )
    if "destroy = false" not in existing:
        print("FAIL: existing home disk can be destroyed")
        return 1
    if 'format = "btrfs"' not in existing:
        print("FAIL: existing home filesystem is missing")
        return 1

    encrypted = generate(
        {
            "mode": "reformat",
            "device": "/dev/mapper/crypthome",
            "filesystem": "ext4",
            "encrypted": True,
            "mapper": "crypthome",
            "parent_uuid": "luks-parent-uuid",
        }
    )
    if 'fileSystems."/home"' not in encrypted:
        print("FAIL: encrypted home filesystem is missing")
        return 1
    if 'boot.initrd.luks.devices."crypthome"' not in encrypted:
        print("FAIL: encrypted home initrd entry is missing")
        return 1
    if "crypthome" not in encrypted or "luks-parent-uuid" not in encrypted:
        print("FAIL: encrypted home mapper or parent UUID is missing")
        return 1
    if "disko.devices.disk.home" in encrypted:
        print("FAIL: encrypted home must not use the disko home disk")
        return 1

    none = generate(None)
    if "disko.devices.disk.home" in none:
        print("FAIL: home disk was generated for mode none")
        return 1

    print("ok: unattended home hardware modules parse")
    return 0


if __name__ == "__main__":
    sys.exit(main())
