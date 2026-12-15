import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "modules" / "ojuny"))

import home_layout


class FakeRun:
    def __init__(self, kind="disk", filesystem="ext4", parttype="", parent="sda", blkid_types=None):
        self.kind = kind
        self.filesystem = filesystem
        self.parttype = parttype
        self.parent = parent
        self.blkid_types = blkid_types or {}
        self.commands = []
        self.inputs = []
        self.on_run = None

    def __call__(self, command, input_text=None):
        self.commands.append(command)
        self.inputs.append(input_text)
        if self.on_run is not None:
            self.on_run(command, input_text)
        if command[0] == "lsblk":
            if command[1] == "-nd":
                return self.kind + "\n"
            if command[1] == "-ndo" and "PKNAME" in command:
                return self.parent + "\n"
            if command[1] == "-ndo" and "PARTTYPE" in command:
                return self.parttype + "\n"
            if command[1] == "-ln":
                return ""
        if command[0] == "blkid":
            if "TYPE" in command:
                return self.blkid_types.get(command[-1], self.filesystem) + "\n"
            if "UUID" in command:
                return "home-uuid\n"
        if command[0] == "install" and "-d" in command:
            os.makedirs(command[-1], exist_ok=True)
        if command[0] == "mv":
            os.rename(command[1], command[2])
        return ""


class HomeLayoutTest(unittest.TestCase):
    def test_partition_device(self):
        self.assertEqual(home_layout.partition_device("/dev/sda", 1), "/dev/sda1")
        self.assertEqual(
            home_layout.partition_device("/dev/nvme0n1", 1), "/dev/nvme0n1p1"
        )

    def test_mode_and_filesystem_validation(self):
        self.assertEqual(home_layout.normalize_mode("none"), "none")
        self.assertEqual(home_layout.normalize_mode("REFORMAT"), "reformat")
        self.assertEqual(home_layout.normalize_filesystem("BTRFS"), "btrfs")
        with self.assertRaises(home_layout.HomeLayoutError):
            home_layout.normalize_mode("replace")
        with self.assertRaises(home_layout.HomeLayoutError):
            home_layout.normalize_filesystem("vfat")

    def test_format_command(self):
        self.assertEqual(
            home_layout.format_command("ext4", "/dev/sda1"),
            ["mkfs.ext4", "-F", "-L", "home", "/dev/sda1"],
        )
        self.assertEqual(
            home_layout.format_command("f2fs", "/dev/sda1"),
            ["mkfs.f2fs", "-f", "-l", "home", "/dev/sda1"],
        )

    def test_reformat_rejects_root_disk_and_mounted_device(self):
        run = FakeRun()
        with self.assertRaises(home_layout.HomeLayoutError):
            home_layout.validate(
                {"mode": "reformat", "disk": "/dev/null", "filesystem": "ext4"},
                run,
                root_disk="/dev/null",
            )
        with mock.patch.object(home_layout, "mounted_sources", return_value={"/dev/null"}):
            with self.assertRaises(home_layout.HomeLayoutError):
                home_layout.validate(
                    {"mode": "reformat", "disk": "/dev/null", "filesystem": "ext4"},
                    run,
                )

    def test_existing_rejects_esp_and_unsupported_filesystem(self):
        esp = FakeRun(kind="part", filesystem="vfat", parttype=home_layout.ESP_PARTTYPE)
        with self.assertRaises(home_layout.HomeLayoutError):
            home_layout.validate(
                {"mode": "existing", "partition": "/dev/null"}, esp
            )
        unsupported = FakeRun(kind="part", filesystem="vfat")
        with self.assertRaises(home_layout.HomeLayoutError):
            home_layout.validate(
                {"mode": "existing", "partition": "/dev/null"}, unsupported
            )
        luks = FakeRun(kind="part", filesystem="crypto_LUKS")
        with self.assertRaises(home_layout.HomeLayoutError):
            home_layout.validate(
                {"mode": "existing", "partition": "/dev/null"}, luks
            )

    @mock.patch.object(home_layout, "wait_for_device")
    def test_prepare_reformat_runs_partition_format_and_mount(self, _wait):
        run = FakeRun()
        with tempfile.TemporaryDirectory() as root:
            result = home_layout.prepare(
                {"mode": "reformat", "disk": "/dev/null", "filesystem": "ext4"},
                root,
                run,
                "user",
            )
        commands = [" ".join(command) for command in run.commands]
        self.assertTrue(any("sgdisk --zap-all /dev/null" in item for item in commands))
        self.assertTrue(any("mkfs.ext4" in item for item in commands))
        self.assertTrue(any("mount -t ext4" in item for item in commands))
        self.assertEqual(result["filesystem"], "ext4")
        self.assertEqual(result["uuid"], "home-uuid")

    def test_prepare_existing_does_not_format(self):
        run = FakeRun(kind="part", filesystem="btrfs")
        with tempfile.TemporaryDirectory() as root:
            home_layout.prepare(
                {"mode": "existing", "partition": "/dev/null"}, root, run, "user"
            )
        commands = [" ".join(command) for command in run.commands]
        self.assertFalse(any(item.startswith("mkfs.") for item in commands))
        self.assertTrue(any("mount -t btrfs" in item for item in commands))

    @mock.patch.object(home_layout, "wait_for_device")
    def test_prepare_reformat_with_luks(self, _wait):
        run = FakeRun()
        with tempfile.TemporaryDirectory() as root:
            result = home_layout.prepare(
                {"mode": "reformat", "disk": "/dev/null", "filesystem": "ext4"},
                root,
                run,
                "user",
                encrypt=True,
                passphrase="secret",
            )
        commands = [" ".join(command) for command in run.commands]
        self.assertTrue(any("cryptsetup luksFormat" in item for item in commands))
        self.assertTrue(any("cryptsetup open" in item for item in commands))
        self.assertTrue(result["encrypted"])
        self.assertEqual(result["mapper"], "crypthome")
        self.assertEqual(result["mount_device"], "/dev/mapper/crypthome")

    @mock.patch.object(home_layout, "wait_for_device")
    def test_prepare_reformat_with_luks_uses_root_passphrase(self, _wait):
        run = FakeRun()
        with tempfile.TemporaryDirectory() as root:
            result = home_layout.prepare(
                {"mode": "reformat", "disk": "/dev/null", "filesystem": "ext4"},
                root,
                run,
                "user",
                encrypt=True,
                passphrase="otherpass",
                root_passphrase="rootsecret",
            )
        commands = [" ".join(command) for command in run.commands]
        luks_format = next(
            index
            for index, item in enumerate(commands)
            if item.startswith("cryptsetup luksFormat")
        )
        luks_open = next(
            index
            for index, item in enumerate(commands)
            if item.startswith("cryptsetup open")
        )
        self.assertEqual(run.inputs[luks_format], "rootsecret")
        self.assertEqual(run.inputs[luks_open], "rootsecret")
        self.assertEqual(result["key_source"], "root")
        self.assertFalse(result["root_key_added"])

    @mock.patch.object(home_layout, "wait_for_device")
    def test_prepare_existing_luks(self, _wait):
        run = FakeRun(
            kind="part",
            filesystem="crypto_LUKS",
            blkid_types={
                "/dev/null": "crypto_LUKS",
                "/dev/mapper/crypthome": "ext4",
            },
        )
        with tempfile.TemporaryDirectory() as root:
            result = home_layout.prepare(
                {"mode": "existing", "partition": "/dev/null"},
                root,
                run,
                "user",
                passphrase="secret",
            )
        commands = [" ".join(command) for command in run.commands]
        self.assertTrue(any("cryptsetup open" in item for item in commands))
        self.assertFalse(any(item.startswith("cryptsetup luksFormat") for item in commands))
        self.assertTrue(result["encrypted"])
        self.assertEqual(result["filesystem"], "ext4")
        self.assertEqual(result["key_source"], "home")
        self.assertFalse(result["root_key_added"])

    @mock.patch.object(home_layout, "wait_for_device")
    def test_prepare_existing_luks_uses_root_passphrase_when_empty(self, _wait):
        for home_passphrase in ("", "rootsecret"):
            run = FakeRun(
                kind="part",
                filesystem="crypto_LUKS",
                blkid_types={
                    "/dev/null": "crypto_LUKS",
                    "/dev/mapper/crypthome": "ext4",
                },
            )
            with tempfile.TemporaryDirectory() as root:
                result = home_layout.prepare(
                    {"mode": "existing", "partition": "/dev/null"},
                    root,
                    run,
                    "user",
                    passphrase=home_passphrase,
                    root_passphrase="rootsecret",
                )
            self.assertFalse(
                any(command[1] == "luksAddKey" for command in run.commands if len(command) > 1)
            )
            open_index = next(
                index
                for index, command in enumerate(run.commands)
                if command[:2] == ["cryptsetup", "open"]
            )
            self.assertEqual(run.inputs[open_index], "rootsecret")
            self.assertEqual(result["key_source"], "root")
            self.assertFalse(result["root_key_added"])

    @mock.patch.object(home_layout, "wait_for_device")
    def test_prepare_existing_luks_adds_root_key_when_passphrases_differ(self, _wait):
        observed = {}

        def inspect(command, _input_text):
            if command[:2] == ["cryptsetup", "luksAddKey"]:
                key_path = command[-1]
                observed["path"] = key_path
                observed["exists"] = os.path.exists(key_path)
                observed["mode"] = os.stat(key_path).st_mode & 0o777
                with open(key_path, encoding="utf-8") as handle:
                    observed["content"] = handle.read()

        run = FakeRun(
            kind="part",
            filesystem="crypto_LUKS",
            blkid_types={
                "/dev/null": "crypto_LUKS",
                "/dev/mapper/crypthome": "ext4",
            },
        )
        run.on_run = inspect
        with tempfile.TemporaryDirectory() as root:
            result = home_layout.prepare(
                {"mode": "existing", "partition": "/dev/null"},
                root,
                run,
                "user",
                passphrase="homepass",
                root_passphrase="rootsecret",
            )
        add_key_index = next(
            index
            for index, command in enumerate(run.commands)
            if command[:2] == ["cryptsetup", "luksAddKey"]
        )
        self.assertEqual(run.commands[add_key_index][0:6], [
            "cryptsetup",
            "luksAddKey",
            "--batch-mode",
            "--key-file",
            "-",
            "/dev/null",
        ])
        open_index = next(
            index
            for index, command in enumerate(run.commands)
            if command[:2] == ["cryptsetup", "open"]
        )
        self.assertEqual(run.inputs[open_index], "homepass")
        self.assertEqual(run.inputs[add_key_index], "homepass")
        self.assertTrue(observed.get("exists"))
        self.assertEqual(observed.get("mode"), 0o600)
        self.assertEqual(observed.get("content"), "rootsecret")
        self.assertFalse(os.path.exists(observed["path"]))
        mount_index = next(
            index
            for index, command in enumerate(run.commands)
            if command[:2] == ["mount", "-t"]
        )
        self.assertGreater(mount_index, add_key_index)
        self.assertEqual(
            run.commands[mount_index],
            ["mount", "-t", "ext4", "/dev/mapper/crypthome", os.path.join(root, "home")],
        )
        self.assertEqual(result["key_source"], "home")
        self.assertTrue(result["root_key_added"])

    def test_luks_requires_a_passphrase(self):
        with self.assertRaises(home_layout.HomeLayoutError):
            home_layout.validate(
                {"mode": "reformat", "disk": "/dev/null", "filesystem": "ext4"},
                FakeRun(),
                encrypt=True,
            )
        with self.assertRaises(home_layout.HomeLayoutError):
            home_layout.validate(
                {"mode": "existing", "partition": "/dev/null"},
                FakeRun(kind="part", filesystem="crypto_LUKS"),
            )
        self.assertEqual(
            home_layout.validate(
                {"mode": "reformat", "disk": "/dev/null", "filesystem": "ext4"},
                FakeRun(),
                encrypt=True,
                root_passphrase="rootsecret",
            ),
            "reformat",
        )
        self.assertEqual(
            home_layout.validate(
                {"mode": "existing", "partition": "/dev/null"},
                FakeRun(kind="part", filesystem="crypto_LUKS"),
                root_passphrase="rootsecret",
            ),
            "existing",
        )

    def test_unmount_closes_luks_mapper(self):
        run = FakeRun()
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "home"))
            with mock.patch.object(home_layout, "is_mounted", return_value=True):
                home_layout.unmount(
                    root, run, encrypted=True, mapper="crypthome"
                )
        self.assertEqual(run.commands[-1], ["cryptsetup", "close", "crypthome"])

    def test_normalize_renames_single_directory(self):
        run = FakeRun()
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "home", "olduser"))
            target = home_layout.normalize_home(root, "newuser", run)
            self.assertTrue(target.endswith("/home/newuser"))
            self.assertTrue(os.path.isdir(target))
            self.assertFalse(os.path.exists(os.path.join(root, "home", "olduser")))

    def test_normalize_keeps_matching_directory(self):
        run = FakeRun()
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "home", "user"))
            target = home_layout.normalize_home(root, "user", run)
            self.assertTrue(os.path.isdir(target))

    def test_normalize_creates_empty_home(self):
        run = FakeRun()
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "home"))
            target = home_layout.normalize_home(root, "user", run)
            self.assertTrue(os.path.isdir(target))

    def test_normalize_rejects_multiple_directories(self):
        run = FakeRun()
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "home", "one"))
            os.makedirs(os.path.join(root, "home", "two"))
            with self.assertRaises(home_layout.HomeLayoutError):
                home_layout.normalize_home(root, "user", run)

    def test_normalize_ignores_lost_and_hidden_directories(self):
        run = FakeRun()
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "home", "lost+found"))
            os.makedirs(os.path.join(root, "home", ".cache"))
            os.makedirs(os.path.join(root, "home", "olduser"))
            target = home_layout.normalize_home(root, "user", run)
            self.assertTrue(target.endswith("/home/user"))

    def test_unmount_uses_the_home_mountpoint(self):
        run = FakeRun()
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "home"))
            with mock.patch.object(
                home_layout,
                "is_mounted",
                return_value=True,
            ):
                home_layout.unmount(root, run)
        self.assertEqual(run.commands[-1], ["umount", os.path.join(root, "home")])


if __name__ == "__main__":
    unittest.main()
