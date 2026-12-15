#!/usr/bin/env python3
"""Check the unattended generated hardware module for the home disk."""

import argparse
import importlib.util
import os
import pathlib
import subprocess
import sys
import tempfile
from unittest import mock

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


def check_prepare_home_root_key():
    calls = {}

    def fake_prepare(selection, target, runner, username, **kwargs):
        calls.update(kwargs)
        return {
            "encrypted": True,
            "key_source": kwargs.get("root_passphrase") and "root" or "home",
            "root_key_added": False,
            "mountpoint": "/mnt/home",
        }

    with mock.patch.object(MODULE.home_layout, "prepare", side_effect=fake_prepare), \
            mock.patch.object(MODULE.home_layout, "normalize_home"), \
            mock.patch.object(MODULE, "live_medium_disks", return_value=[]):
        MODULE.prepare_home(
            {
                "home": {
                    "mode": "reformat",
                    "disk": "/dev/vdb",
                    "filesystem": "ext4",
                    "encrypt": True,
                    "passphrase": None,
                },
                "encryption": {"enable": True, "passphrase": "rootsecret"},
            },
            "/dev/vda",
            "user",
        )
    if calls.get("root_passphrase") != "rootsecret":
        print("FAIL: encrypted root passphrase is not passed to the home layout")
        return 1
    if calls.get("passphrase") != "":
        print("FAIL: empty home passphrase is not preserved")
        return 1

    calls.clear()
    with mock.patch.object(MODULE.home_layout, "prepare", side_effect=fake_prepare), \
            mock.patch.object(MODULE.home_layout, "normalize_home"), \
            mock.patch.object(MODULE, "live_medium_disks", return_value=[]):
        MODULE.prepare_home(
            {
                "home": {
                    "mode": "reformat",
                    "disk": "/dev/vdb",
                    "filesystem": "ext4",
                    "encrypt": True,
                    "passphrase": "homepass",
                },
                "encryption": {"enable": False, "passphrase": "unused"},
            },
            "/dev/vda",
            "user",
        )
    if calls.get("root_passphrase") != "":
        print("FAIL: root passphrase is passed with root encryption disabled")
        return 1
    if calls.get("passphrase") != "homepass":
        print("FAIL: plain-root home passphrase is not passed")
        return 1
    return 0


def main():
    result = check_prepare_home_root_key()
    if result:
        return result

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
