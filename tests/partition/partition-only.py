#!/usr/bin/env python3
"""Apply a test-only disk preseed through the product unattended installer."""

import os
import sys

sys.path.insert(0, "/etc/ojuny")

import install


def main():
    disk, config, mode = sys.argv[1], sys.argv[2], sys.argv[3]
    settings = install.read_settings()
    settings["disk"] = disk
    settings["firmware"] = "efi" if os.path.isdir("/sys/firmware/efi") else "bios"
    install.DISKO_CONFIG = config
    install.validate_disk(disk)
    runtime_config = install.write_runtime_disk_config(disk)
    os.makedirs(install.MOUNT, exist_ok=True)
    install.run(
        [
            "disko",
            "--mode",
            mode,
            "--yes-wipe-all-disks",
            "--root-mountpoint",
            install.MOUNT,
            runtime_config,
        ]
    )
    print("partition-only: ok")


if __name__ == "__main__":
    main()
