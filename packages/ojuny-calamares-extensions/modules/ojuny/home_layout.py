"""Prepare and normalize an optional second-drive /home layout.

The module is shared by the Calamares job and the unattended installer. It does
not import libcalamares and does not run anything by itself: every command goes
through the ``run`` callback supplied by the caller.
"""

import os
import re
import tempfile
import time

MODE_NONE = "none"
MODE_REFORMAT = "reformat"
MODE_EXISTING = "existing"
MODES = (MODE_NONE, MODE_REFORMAT, MODE_EXISTING)

FILESYSTEMS = ("ext4", "btrfs", "xfs", "f2fs")

ESP_PARTTYPE = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
HOME_MAPPER = "crypthome"
LUKS_FILESYSTEM = "crypto_luks"
USERNAME_RE = re.compile(r"[a-z_][a-z0-9_-]*")


class HomeLayoutError(Exception):
    pass


def normalize_mode(value):
    mode = str(value or MODE_NONE).strip().lower()
    if mode not in MODES:
        raise HomeLayoutError(
            "home mode must be one of {}".format(", ".join(MODES))
        )
    return mode


def normalize_filesystem(value):
    filesystem = str(value or "ext4").strip().lower()
    if filesystem not in FILESYSTEMS:
        raise HomeLayoutError(
            "home filesystem must be one of {}".format(", ".join(FILESYSTEMS))
        )
    return filesystem


def partition_device(disk, index):
    path = os.path.realpath(disk).rstrip("/")
    if path and path[-1].isdigit():
        return "{}p{}".format(path, index)
    return "{}{}".format(path, index)


def format_command(filesystem, device):
    if filesystem == "ext4":
        return ["mkfs.ext4", "-F", "-L", "home", device]
    if filesystem == "btrfs":
        return ["mkfs.btrfs", "-f", "-L", "home", device]
    if filesystem == "xfs":
        return ["mkfs.xfs", "-f", "-L", "home", device]
    if filesystem == "f2fs":
        return ["mkfs.f2fs", "-f", "-l", "home", device]
    raise HomeLayoutError("unsupported home filesystem: {}".format(filesystem))


def mounted_sources():
    sources = set()
    try:
        with open("/proc/mounts", encoding="utf-8") as handle:
            for line in handle:
                fields = line.split()
                if fields:
                    sources.add(os.path.realpath(fields[0]))
    except OSError:
        pass
    return sources


def is_mounted(device):
    return os.path.realpath(device) in mounted_sources()


def blkid(device, run, field):
    try:
        return run(["blkid", "-s", field, "-o", "value", device]).strip()
    except Exception:
        return ""


def luks_add_key(device, existing_passphrase, new_passphrase, run):
    descriptor, key_path = tempfile.mkstemp(prefix="ojuny-home-key-")
    try:
        os.close(descriptor)
        os.chmod(key_path, 0o600)
        with open(key_path, "w", encoding="utf-8") as handle:
            handle.write(new_passphrase)
        run(
            [
                "cryptsetup",
                "luksAddKey",
                "--batch-mode",
                "--key-file",
                "-",
                device,
                key_path,
            ],
            input_text=existing_passphrase,
        )
    finally:
        try:
            os.unlink(key_path)
        except OSError:
            pass


def is_whole_disk(device, run):
    try:
        return run(["lsblk", "-nd", "-o", "TYPE", device]).strip() == "disk"
    except Exception:
        return False


def parent_disk(device, run):
    try:
        output = run(["lsblk", "-ndo", "PKNAME", device]).strip()
    except Exception:
        return None
    if not output:
        return None
    if not output.startswith("/dev/"):
        output = "/dev/" + output
    return os.path.realpath(output)


def partition_type(device, run):
    try:
        return run(["lsblk", "-ndo", "PARTTYPE", device]).strip().lower()
    except Exception:
        return ""


def disk_has_mounted_partition(disk, run):
    real = os.path.realpath(disk)
    if is_mounted(real):
        return True
    try:
        output = run(["lsblk", "-ln", "-o", "PATH,TYPE", real])
    except Exception:
        return False
    for line in output.splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[1] == "part" and is_mounted(fields[0]):
            return True
    return False


def validate(
    selection,
    run,
    root_disk=None,
    live_disks=(),
    encrypt=False,
    passphrase=None,
    root_passphrase=None,
):
    mode = normalize_mode(selection.get("mode"))
    if mode == MODE_NONE:
        return mode

    root_secret = root_passphrase or ""
    home_secret = passphrase or ""
    live = {os.path.realpath(path) for path in live_disks if path}
    root = os.path.realpath(root_disk) if root_disk else None

    if mode == MODE_REFORMAT:
        disk = selection.get("disk")
        if not disk:
            raise HomeLayoutError("reformat requires a whole disk")
        real = os.path.realpath(disk)
        if not os.path.exists(real):
            raise HomeLayoutError("home disk does not exist: {}".format(disk))
        if not is_whole_disk(real, run):
            raise HomeLayoutError("reformat requires a whole disk: {}".format(disk))
        if root and real == root:
            raise HomeLayoutError("refusing to use the root disk as /home")
        if real in live:
            raise HomeLayoutError(
                "refusing to use the live install medium as /home"
            )
        if disk_has_mounted_partition(real, run):
            raise HomeLayoutError("refusing to use a mounted device as /home")
        normalize_filesystem(selection.get("filesystem"))
        if encrypt and not root_secret and not home_secret:
            raise HomeLayoutError("an encryption passphrase is required for /home")
        return mode

    partition = selection.get("partition")
    if not partition:
        raise HomeLayoutError("existing home requires a partition")
    real = os.path.realpath(partition)
    if not os.path.exists(real):
        raise HomeLayoutError("home partition does not exist: {}".format(partition))
    if is_whole_disk(real, run):
        raise HomeLayoutError("existing home requires a partition")
    if root and os.path.realpath(parent_disk(real, run) or "") == root:
        raise HomeLayoutError("refusing to use a partition on the root disk as /home")
    if real in live:
        raise HomeLayoutError("refusing to use the live install medium as /home")
    if is_mounted(real):
        raise HomeLayoutError("refusing to use a mounted device as /home")
    if partition_type(real, run) == ESP_PARTTYPE:
        raise HomeLayoutError("refusing to use the EFI system partition as /home")
    filesystem = blkid(real, run, "TYPE").lower()
    if filesystem == LUKS_FILESYSTEM and not root_secret and not home_secret:
        raise HomeLayoutError("a passphrase is required for the LUKS /home partition")
    if filesystem not in FILESYSTEMS and filesystem != LUKS_FILESYSTEM:
        raise HomeLayoutError(
            "existing /home must be {}, LUKS, found {}".format(
                ", ".join(FILESYSTEMS), filesystem or "no filesystem"
            )
        )
    return mode


def wait_for_device(device, attempts=50):
    for _ in range(attempts):
        if os.path.exists(device):
            return
        time.sleep(0.2)
    raise HomeLayoutError("device did not appear: {}".format(device))


def prepare(
    selection,
    target_root,
    run,
    username,
    uid=1000,
    gid=100,
    root_disk=None,
    live_disks=(),
    encrypt=False,
    passphrase=None,
    root_passphrase=None,
):
    mode = validate(
        selection,
        run,
        root_disk=root_disk,
        live_disks=live_disks,
        encrypt=encrypt,
        passphrase=passphrase,
        root_passphrase=root_passphrase,
    )
    if mode == MODE_NONE:
        return None
    if not username or not USERNAME_RE.fullmatch(username):
        raise HomeLayoutError("invalid primary user name: {}".format(username))

    target_root = os.path.abspath(target_root)
    home = os.path.join(target_root, "home")
    run(["install", "-d", "-m", "0755", home])

    source = selection.get("disk") if mode == MODE_REFORMAT else selection.get("partition")
    encrypted = False
    mapper = None
    parent_uuid = None
    key_source = "none"
    root_key_added = False
    root_secret = root_passphrase or ""
    home_secret = passphrase or ""

    if mode == MODE_REFORMAT:
        disk = os.path.realpath(selection["disk"])
        filesystem = normalize_filesystem(selection.get("filesystem"))
        partition = partition_device(disk, 1)
        run(["sgdisk", "--zap-all", disk])
        run(["sgdisk", "--new=1:0:0", "--typecode=1:8300", disk])
        run(["partprobe", disk])
        run(["udevadm", "settle"])
        wait_for_device(partition)
        if encrypt:
            passphrase_to_use = root_secret or home_secret
            key_source = "root" if root_secret else "home"
            run(
                [
                    "cryptsetup",
                    "luksFormat",
                    "--type",
                    "luks2",
                    "--batch-mode",
                    "--key-file",
                    "-",
                    partition,
                ],
                input_text=passphrase_to_use,
            )
            run(
                ["cryptsetup", "open", "--key-file", "-", partition, HOME_MAPPER],
                input_text=passphrase_to_use,
            )
            wait_for_device("/dev/mapper/" + HOME_MAPPER)
            encrypted = True
            mapper = HOME_MAPPER
            parent_uuid = blkid(partition, run, "UUID")
            mount_device = "/dev/mapper/" + HOME_MAPPER
            hardware_device = mount_device
        else:
            mount_device = partition
            hardware_device = source or partition
        try:
            run(format_command(filesystem, mount_device))
            run(["mount", "-t", filesystem, mount_device, home])
        except Exception:
            if encrypted and mapper:
                run(["cryptsetup", "close", mapper])
            raise
    else:
        partition = os.path.realpath(selection["partition"])
        filesystem = blkid(partition, run, "TYPE").lower()
        if filesystem == LUKS_FILESYSTEM:
            if root_secret:
                if home_secret and home_secret != root_secret:
                    open_passphrase = home_secret
                    key_source = "home"
                    root_key_added = True
                else:
                    open_passphrase = home_secret or root_secret
                    key_source = "root"
            else:
                open_passphrase = home_secret
                key_source = "home"
            run(
                ["cryptsetup", "open", "--key-file", "-", partition, HOME_MAPPER],
                input_text=open_passphrase,
            )
            wait_for_device("/dev/mapper/" + HOME_MAPPER)
            encrypted = True
            mapper = HOME_MAPPER
            parent_uuid = blkid(partition, run, "UUID")
            mount_device = "/dev/mapper/" + HOME_MAPPER
            filesystem = blkid(mount_device, run, "TYPE").lower()
            if filesystem not in FILESYSTEMS:
                run(["cryptsetup", "close", HOME_MAPPER])
                raise HomeLayoutError(
                    "existing LUKS /home must contain {}".format(", ".join(FILESYSTEMS))
                )
            if root_key_added:
                try:
                    luks_add_key(partition, open_passphrase, root_secret, run)
                except Exception:
                    run(["cryptsetup", "close", HOME_MAPPER])
                    raise
        else:
            if filesystem not in FILESYSTEMS:
                raise HomeLayoutError(
                    "existing /home must be {}, found {}".format(
                        ", ".join(FILESYSTEMS), filesystem or "no filesystem"
                    )
                )
            mount_device = partition
        hardware_device = mount_device
        try:
            run(["mount", "-t", filesystem, mount_device, home])
        except Exception:
            if encrypted and mapper:
                run(["cryptsetup", "close", mapper])
            raise

    uuid = blkid(mount_device, run, "UUID")
    return {
        "mode": mode,
        "device": hardware_device,
        "mount_device": mount_device,
        "partition": partition,
        "filesystem": filesystem,
        "uuid": uuid,
        "encrypted": encrypted,
        "mapper": mapper,
        "parent_uuid": parent_uuid,
        "key_source": key_source,
        "root_key_added": root_key_added,
        "mountpoint": home,
    }


def normalize_home(target_root, username, run, uid=1000, gid=100):
    if not username or not USERNAME_RE.fullmatch(username):
        raise HomeLayoutError("invalid primary user name: {}".format(username))
    home_root = os.path.join(os.path.abspath(target_root), "home")
    if not os.path.isdir(home_root):
        raise HomeLayoutError("target /home does not exist: {}".format(home_root))

    entries = []
    for name in sorted(os.listdir(home_root)):
        if name == "lost+found" or name.startswith("."):
            continue
        path = os.path.join(home_root, name)
        if os.path.isdir(path) and not os.path.islink(path):
            entries.append(name)

    target = os.path.join(home_root, username)
    if username in entries:
        pass
    elif len(entries) == 1:
        run(["mv", os.path.join(home_root, entries[0]), target])
    elif not entries:
        run(["install", "-d", "-m", "0700", target])
    else:
        raise HomeLayoutError(
            "existing /home has multiple user directories and none matches {}: {}".format(
                username, ", ".join(entries)
            )
        )

    run(["chown", "-R", "{}:{}".format(uid, gid), target])
    run(["chmod", "0700", target])
    return target


def unmount(target_root, run, encrypted=False, mapper=None):
    home = os.path.join(os.path.abspath(target_root), "home")
    if is_mounted(home):
        run(["umount", home])
    if encrypted and mapper:
        run(["cryptsetup", "close", mapper])


def describe(selection, encrypt=False):
    mode = normalize_mode(selection.get("mode"))
    if mode == MODE_NONE:
        return "no separate /home"
    if mode == MODE_REFORMAT:
        suffix = " with LUKS" if encrypt else ""
        return "reformat {} as {} at /home{}".format(
            selection.get("disk") or "a disk",
            normalize_filesystem(selection.get("filesystem")),
            suffix,
        )
    filesystem = str(selection.get("filesystem") or "").lower()
    return "use {} as /home{}".format(
        selection.get("partition") or "a partition",
        " with LUKS"
        if encrypt or filesystem in (LUKS_FILESYSTEM, "luks", "luks2")
        else "",
    )
