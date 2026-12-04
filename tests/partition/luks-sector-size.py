#!/usr/bin/env python3
"""Create a LUKS2 container with the logical sector size of the block device.

This mirrors the kpmcore patch: BLKSSZGET on the opened node, 512 on failure,
and --sector-size with the value read from the device.
"""

import fcntl
import os
import subprocess
import sys

BLKSSZGET = 0x1268


def logical_sector_size(path):
    try:
        descriptor = os.open(path, os.O_RDONLY)
    except OSError:
        return 512
    try:
        return fcntl.ioctl(descriptor, BLKSSZGET)
    except OSError:
        return 512
    finally:
        os.close(descriptor)


def main():
    device = sys.argv[1]
    sector_size = logical_sector_size(device)
    if sector_size == 0:
        sector_size = 512
    subprocess.run(
        [
            "cryptsetup",
            "luksFormat",
            "--batch-mode",
            "--type",
            "luks2",
            "--sector-size",
            str(sector_size),
            "--key-file",
            "/etc/ojuny/luks.key",
            device,
        ],
        check=True,
    )
    print("luks-sector-size: {}".format(sector_size))


if __name__ == "__main__":
    main()
