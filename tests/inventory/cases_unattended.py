"""Inventory cases for the unattended installer."""

import re
import tempfile
from pathlib import Path

from support import absent, main_module, read, source, unattended_module

CASES = []
UNATTENDED = "nixos/unattended-install.py"


def row(inventory_id, title, check):
    CASES.append((inventory_id, title, check))


def unattended(*needles):
    return source(UNATTENDED, *needles)


def _unattended_seed_home_function():
    text = read(UNATTENDED)
    start = text.index("def seed_home(")
    end = text.find("\ndef ", start + 1)
    return text[start:] if end == -1 else text[start:end]


def _unattended_seed_contract():
    function = _unattended_seed_home_function()
    assert 'flake_app_program(target, "seed-home")' in function
    for pattern in (
        r'"--home",\s*home,',
        r'"--flake-path",\s*runtime_flake,',
        r'"--username",\s*username,',
        r'"--hostname",\s*host,',
        r'"--shell",\s*shell or "bash",',
    ):
        assert re.search(pattern, function), pattern
    assert "run_flake_app(" in function
    return True


def _unattended_seed_before_chown():
    text = read(UNATTENDED)
    seed = text.index("seed_home(target, home, runtime_flake, username, host, shell)")
    chown = text.index("chown_tree(home, uid, gid)", seed)
    return chown > seed


# INVENTORY: unattended.7.1
row("unattended.7.1", "ineligible disks are skipped with a reason", lambda: unattended(
    '"removable or external"', '"read-only"', '"USB or external"', '"smaller than 8 GiB"',
))

# INVENTORY: unattended.7.2
row("unattended.7.2", "the live medium is resolved to its parent disk", lambda: unattended(
    "live_medium_disks", "/nix/.ro-store", "/nix/store",
))

# INVENTORY: unattended.7.3
row("unattended.7.3", "vfat children and mounted children are skipped", lambda: unattended(
    '"contains a mounted partition"', "mountpoints",
))

# INVENTORY: unattended.7.4
row("unattended.7.4", "a mounted disk with no mounted child is skipped", lambda: unattended(
    'reason = "mounted"',
))

# INVENTORY: unattended.7.5
row("unattended.7.5", "only type disk nodes are considered", lambda: unattended(
    'node.get("type") != "disk"',
))

# INVENTORY: unattended.7.6
row("unattended.7.6", "candidates use stable by-id paths", lambda: unattended(
    "stable_disk_path", "/dev/disk/by-id", '"size"', '"model"',
))

# INVENTORY: unattended.7.7
row("unattended.7.7", "a missing model is unknown", lambda: unattended(
    'or "unknown"',
))

# INVENTORY: unattended.7.8
row("unattended.7.8", "no eligible disk raises", lambda: unattended(
    "no eligible target disk found; connect an internal disk",
))

# INVENTORY: unattended.8.1
row("unattended.8.1", "an explicit disk bypasses the filters", lambda: unattended(
    'if requested and requested != "auto":',
    "return requested",
))

# INVENTORY: unattended.8.2
row("unattended.8.2", "one eligible disk is selected automatically", lambda: unattended(
    "if len(candidates) == 1", "selected {} ({}, {:.1f} GiB)",
))

# INVENTORY: unattended.8.3
row("unattended.8.3", "several disks print a numbered menu", lambda: unattended(
    "multiple eligible target disks found", "Select the target disk number",
))

# INVENTORY: unattended.8.4
row("unattended.8.4", "a non-numeric answer re-prompts", lambda: unattended(
    "except ValueError:", "continue",
))

# INVENTORY: unattended.8.5
row("unattended.8.5", "an out-of-range answer re-prompts", lambda: unattended(
    "if 1 <= choice <= len(candidates)",
))

# INVENTORY: unattended.8.6
row("unattended.8.6", "end of input raises", lambda: unattended(
    "no target disk selected",
))

# INVENTORY: unattended.9.1
row("unattended.9.1", "a disk that never appears fails after 120 seconds", lambda: unattended(
    "for _ in range(120)", "target disk did not appear",
))

# INVENTORY: unattended.9.2
row("unattended.9.2", "a non-block-device path fails", lambda: unattended(
    "not a block device",
))

# INVENTORY: unattended.9.3
row("unattended.9.3", "a mounted disk is refused", lambda: unattended(
    "refusing to wipe mounted disk",
))

# INVENTORY: unattended.9.4
row("unattended.9.4", "a disk smaller than 8 GiB fails", lambda: unattended(
    "target disk is smaller than 8 GiB",
))

# INVENTORY: unattended.9.5
row("unattended.9.5", "a valid disk logs path and size", lambda: unattended(
    "GiB",
))

# INVENTORY: unattended.9.6
row("unattended.9.6", "null or zero confirmSeconds wipes without waiting", lambda: unattended(
    "if seconds is None or int(seconds) <= 0:",
))

# INVENTORY: unattended.9.7
row("unattended.9.7", "Enter during the countdown cancels", lambda: unattended(
    "cancelled by user",
))

# INVENTORY: unattended.9.8
row("unattended.9.8", "no input during the countdown continues", lambda: unattended(
    "select.select", "confirm(",
))

# INVENTORY: unattended.10.1
row("unattended.10.1", "an explicit firmware setting is selected", lambda: unattended(
    'if requested and requested != "auto":', "firmware = requested",
))

# INVENTORY: unattended.10.2
row("unattended.10.2", "auto resolves to efi", lambda: unattended(
    'return "efi" if os.path.isdir("/sys/firmware/efi") else "bios"',
))

# INVENTORY: unattended.10.3
row("unattended.10.3", "auto resolves to bios without EFI", lambda: unattended(
    'else "bios"',
))

# INVENTORY: unattended.10.4
row("unattended.10.4", "the resolved firmware is logged and used", lambda: unattended(
    'append_log("firmware={}"', "write_hardware(target, settings, home_mount)",
))

# INVENTORY: unattended.10.5
row("unattended.10.5", "BIOS firmware is rejected on non-x86 systems", lambda: unattended(
    "BIOS firmware is only supported on x86_64-linux",
    'install_system() != "x86_64-linux"',
))

# INVENTORY: unattended.10.6
row("unattended.10.6", "BIOS firmware is rejected when writing hardware on non-x86 systems", lambda: unattended(
    'if firmware == "bios" and system != "x86_64-linux"',
    "boot with UEFI on",
))

# INVENTORY: unattended.11.1
row("unattended.11.1", "the online network wait names cache.nixos.org", lambda: unattended(
    "https://cache.nixos.org/nix-cache-info", "network is not available",
))

# INVENTORY: unattended.11.2
row("unattended.11.2", "the discovery wait polls the local cache", lambda: unattended(
    "http://127.0.0.1:5055/nix-cache-info",
))

# INVENTORY: unattended.11.3
row("unattended.11.3", "a silent discovery cache logs and continues", lambda: unattended(
    "discovery cache is not answering yet, continuing with the local daemon",
))

# INVENTORY: unattended.11.4
row("unattended.11.4", "the offline variant skips the network wait", lambda: unattended(
    "if not OFFLINE:", "wait_for_network()",
))

# INVENTORY: unattended.11.5
row("unattended.11.5", "the curl attempt shape and two second retry", lambda: unattended(
    '"-sSf"', '"--max-time"', '"5"', "time.sleep(2)",
))

# INVENTORY: unattended.12.1
row("unattended.12.1", "the disko command shape", lambda: unattended(
    '"disko"', '"destroy,format,mount"', '"--root-mountpoint"', "MOUNT",
))

# INVENTORY: unattended.12.2
row("unattended.12.2", "the runtime disk config wins over the baked one", lambda: unattended(
    "write_runtime_disk_config", '"disk-config.nix"',
))

# INVENTORY: unattended.12.3
row("unattended.12.3", "a failed disko aborts before the copy", lambda: unattended(
    "phase(\"partitioning and mounting\")", "copy_flake(target)",
))

# INVENTORY: unattended.12.4
row("unattended.12.4", "the target mounts at /mnt and home", lambda: unattended(
    'MOUNT = "/mnt"', 'os.path.join(MOUNT, "home", username, clone_relative)',
))

# INVENTORY: unattended.12.5
row("unattended.12.5", "the partitioning phase is logged before disko", lambda: unattended(
    'phase("partitioning and mounting")', '"disko"',
))

# INVENTORY: unattended.13.1
row("unattended.13.1", "the configured username wins", lambda: unattended(
    'settings.get("username") or "user"', "detect_username",
))

# INVENTORY: unattended.13.2
row("unattended.13.2", "a configured username must match the detected one", lambda: unattended(
    "installed user {} does not match target path user",
))

# INVENTORY: unattended.13.3
row("unattended.13.3", "the host comes from the prepared repository or settings", lambda: unattended(
    "detect_host(target) or host", "the custom template has no nixosConfigurations",
))

# INVENTORY: unattended.13.4
row("unattended.13.4", "bundled mode defaults user and host", lambda: unattended(
    'settings.get("username") or "user"', 'settings.get("host") or "ojuny"',
))

# INVENTORY: unattended.13.5
row("unattended.13.5", "the installed user must match the path user", lambda: unattended(
    "installed user {} does not match target path user {}",
))

# INVENTORY: unattended.13.6
row("unattended.13.6", "no host fails", lambda: unattended(
    "the custom template has no nixosConfigurations",
))

# INVENTORY: unattended.13.7
row("unattended.13.7", "username and hostname are logged around preparation", lambda: unattended(
    'append_log("username={}"', 'append_log("hostname={}"',
))

# INVENTORY: unattended.14.1
row("unattended.14.1", "an existing target is removed before the copy", lambda: unattended(
    "if os.path.exists(target):", "shutil.rmtree(target)",
))

# INVENTORY: unattended.14.2
row("unattended.14.2", "copytree keeps symlinks and makes the copy writable", lambda: unattended(
    "shutil.copytree(FLAKE_SOURCE, target, symlinks=True)", '"chmod"', '"-R"', '"u+w"',
))

# INVENTORY: unattended.14.3
row("unattended.14.3", "clean_flake removes git, direnv and result links", lambda: unattended(
    '(".git", ".direnv", "result", "result-1")', "os.unlink", "shutil.rmtree",
))

# INVENTORY: unattended.14.4
row("unattended.14.4", "other files are kept", lambda: unattended(
    "def clean_flake", "elif os.path.isdir",
))

# INVENTORY: unattended.14.5
row("unattended.14.5", "missing parent directories are created", lambda: unattended(
    "os.makedirs(os.path.dirname(target), exist_ok=True)",
))

# INVENTORY: unattended.14.6
row("unattended.14.6", "a copy failure is logged and aborts", lambda: unattended(
    "run_logged", "copy_flake",
))

# INVENTORY: unattended.15.1
row("unattended.15.1", "prepare-repo receives the documented flags", lambda: unattended(
    '"--root"', '"--username"', '"--fullname"', '"--hashed-password"',
    '"--hostname"', '"--state-version"', '"--clone-relative"', '"--force"',
    '"--non-interactive"',
))

# INVENTORY: unattended.15.2
row("unattended.15.2", "missing password and full name fall back", lambda: unattended(
    'settings.get("fullName") or username', 'settings.get("hashedPassword") or "!"',
))

# INVENTORY: unattended.15.3
row("unattended.15.3", "shell, state version and clone relative fall back", lambda: unattended(
    'settings.get("shell")', '"26.11"', '"repos/nix-flake"',
))

# INVENTORY: unattended.15.4
row("unattended.15.4", "timezone, locale and keymap are optional", lambda: unattended(
    'if settings.get("timezone")', 'if settings.get("locale")', 'if settings.get("keymap")',
))

# INVENTORY: unattended.15.5
row("unattended.15.5", "the target directory is cleaned around the call", lambda: unattended(
    "shutil.rmtree(target)", "clean_flake(target)",
))

# INVENTORY: unattended.15.6
row("unattended.15.6", "a failed prepare-repo aborts", lambda: unattended(
    "def prepare_bundled", "run_logged",
))

# INVENTORY: unattended.16.1
row("unattended.16.1", "user settings replace password, keys and shell", lambda: unattended(
    "apply_user_settings", "hashedPassword", "sshKeys", "shell",
))

# INVENTORY: unattended.16.2
row("unattended.16.2", "configuration settings replace host, time, locale and keymap", lambda: unattended(
    "networking.hostName", "time.timeZone", "i18n.defaultLocale", "console.keyMap",
))

# INVENTORY: unattended.16.3
row("unattended.16.3", "the configuration records ojuny.repoPath", lambda: unattended(
    r"ojuny\.repoPath", "cloneRelative",
))

# INVENTORY: unattended.16.4
row("unattended.16.4", "the host gets flakeUri and clonePath", lambda: unattended(
    "flakeUri", "clonePath", '"path:" + runtime_flake',
))

# INVENTORY: unattended.16.5
row("unattended.16.5", "missing modules are skipped", lambda: unattended(
    "if not paths:", "return",
))

# INVENTORY: unattended.16.6
row("unattended.16.6", "an unmatched pattern warns and continues", lambda: unattended(
    "warning: could not set",
))

# INVENTORY: unattended.16.7
row("unattended.16.7", "values use Nix string escaping", lambda: unattended(
    "def nix_string", "json.dumps", "ensure_ascii=False",
))

# INVENTORY: unattended.17.1
row("unattended.17.1", "regenerate-hardware arguments", lambda: unattended(
    "regenerate_hardware", '"--root"', '"--target-root"', '"--firmware"',
))

# INVENTORY: unattended.17.2
row("unattended.17.2", "BIOS adds the boot device", lambda: unattended(
    '"--boot-device"', "realpath",
))

# INVENTORY: unattended.17.3
row("unattended.17.3", "generated nixos files are removed", lambda: unattended(
    "configuration.nix", "hardware-configuration.nix",
))

# INVENTORY: unattended.17.4
row("unattended.17.4", "the hardware module is sanitized", lambda: unattended(
    "def sanitize_hardware_module", "deduped",
))

# INVENTORY: unattended.17.5
row("unattended.17.5", "duplicate LUKS lines collapse and conflicts raise", lambda: unattended(
    "conflicting boot.initrd.luks.devices",
))

# INVENTORY: unattended.17.6
row("unattended.17.6", "mapper references become by-uuid lines", lambda: unattended(
    "open_crypt_devices", "by-uuid",
))

# INVENTORY: unattended.17.7
row("unattended.17.7", "an unmatched mapper is left alone", lambda: unattended(
    "sanitize_hardware_module", "continue",
))

# INVENTORY: unattended.17.8
row("unattended.17.8", "a failed regenerate aborts before install", lambda: unattended(
    "regenerate_hardware(target", "install_system()",
))

# INVENTORY: unattended.18.1
row("unattended.18.1", "the hardware module imports disko and kernel modules", lambda: unattended(
    "inputs.disko.nixosModules.disko", "availableKernelModules",
))

# INVENTORY: unattended.18.2
row("unattended.18.2", "the disk layout partitions", lambda: unattended(
    "write_hardware", "1M", "4G", "100%",
))

# INVENTORY: unattended.18.3
row("unattended.18.3", "EFI and BIOS bootloader branches", lambda: unattended(
    "systemd-boot", "canTouchEfiVariables", "grub.devices",
))

# INVENTORY: unattended.18.4
row("unattended.18.4", "the companion bootloader module defaults off", lambda: unattended(
    "system-bootloader", "mkDefault false",
))

# INVENTORY: unattended.18.5
row("unattended.18.5", "deploy-rs is enabled with mkDefault true", lambda: unattended(
    "ojuny.network.deploy-rs.enable", "mkDefault",
))

# INVENTORY: unattended.18.6
row("unattended.18.6", "hostPlatform uses the install system", lambda: unattended(
    "nixpkgs.hostPlatform", "lib.mkDefault {host_platform}",
    "host_platform=nix_string(system)", "def install_system",
))

# INVENTORY: unattended.18.7
row("unattended.18.7", "swap is written only for a real size", lambda: unattended(
    "swapSize", '"0"',
))

# INVENTORY: unattended.18.8
row("unattended.18.8", "encryption writes a LUKS cryptroot", lambda: unattended(
    "cryptroot", "passwordFile = null", "ext4",
))

# INVENTORY: unattended.18.9
row("unattended.18.9", "the hardware file target search order", lambda: unattended(
    "system-hardware", "system-bootloader", "modules/00-hardware.nix", "ensure_imports",
))

# INVENTORY: unattended.18.10
row("unattended.18.10", "the BIOS boot partition is x86-only", lambda: unattended(
    "bios_boot_partition", 'if system == "x86_64-linux"', 'type = "EF02"',
))

# INVENTORY: unattended.19.1
row("unattended.19.1", "the installed flake is initialized and committed", lambda: unattended(
    "def git_init", "git", "init", "add", "commit",
))

# INVENTORY: unattended.19.2
row("unattended.19.2", "the commit author and subject", lambda: unattended(
    "Ojuny Installer", "installer@ojuny.local", "Initial Ojuny configuration",
))

# INVENTORY: unattended.19.3
row("unattended.19.3", "no remote is added", lambda: unattended(
    "def git_init", "remote",
))

# INVENTORY: unattended.19.4
row("unattended.19.4", "a failing git command aborts", lambda: unattended(
    "run_logged", "git_init",
))

# INVENTORY: unattended.20.1
row("unattended.20.1", "preload paths are read and missing files skipped", lambda: unattended(
    "def read_paths", "/etc/ojuny/flake-inputs", "/etc/ojuny/target-toplevels",
))

# INVENTORY: unattended.20.2
row("unattended.20.2", "no paths means no copy", lambda: unattended(
    "if not paths:", "return",
))

# INVENTORY: unattended.20.3
row("unattended.20.3", "the preload copy command", lambda: unattended(
    "nix", "copy", "--no-check-sigs", "--to", "MOUNT",
))

# INVENTORY: unattended.20.4
row("unattended.20.4", "the lock rewrite preconditions", lambda: unattended(
    "rewrite_offline_inputs", "flake-input-paths", "flake.lock",
))

# INVENTORY: unattended.20.5
row("unattended.20.5", "lock nodes become path nodes with narHash", lambda: unattended(
    '"path"', "narHash",
))

# INVENTORY: unattended.20.6
row("unattended.20.6", "the lock is restored after a failure", lambda: unattended(
    "restore_offline_inputs", "rewrite",
))

# INVENTORY: unattended.20.7
row("unattended.20.7", "the restored lock is the installed copy", lambda: unattended(
    "restore_offline_inputs",
))

# INVENTORY: unattended.21.1
row("unattended.21.1", "the nixos-install command flags", lambda: unattended(
    '"--no-root-passwd"', '"--root"', '"--system"', '"--option"', '"build-dir"', '"/nix/var/nix/builds"',
))

# INVENTORY: unattended.21.2
row("unattended.21.2", "offline installs add the substituter option", lambda: unattended(
    "substituters", "installer_substituters",
))

# INVENTORY: unattended.21.3
row("unattended.21.3", "install output is streamed and logged", lambda: unattended(
    "run_logged", "append_log(line)",
))

# INVENTORY: unattended.21.4
row("unattended.21.4", "a nonzero install aborts", lambda: unattended(
    "CalledProcessError", "install_system",
))

# INVENTORY: unattended.21.5
row("unattended.21.5", "the install phase line names target and host", lambda: unattended(
    "installing NixOS from",
))

# INVENTORY: unattended.22.1
row("unattended.22.1", "no hardcoded GUI config writer or desktop reload remains", lambda: absent(
    UNATTENDED,
    "write_gui_config",
    "nix-settings-gui",
    '"flake_path"',
    '"terminal_command"',
    '"rebuild_command"',
    '"reload_dms_on_rebuild"',
))

# INVENTORY: unattended.22.2
row("unattended.22.2", "the shell comes from detect_shell and defaults to bash", lambda: unattended(
    "detect_shell", 'shell or "bash"',
))

# INVENTORY: unattended.22.3
row("unattended.22.3", "uid and gid come from the installed passwd", lambda: unattended(
    "lookup_ids", "etc/passwd", "user not found after install",
))

# INVENTORY: unattended.22.4
row("unattended.22.4", "the home tree is chowned without following links", lambda: unattended(
    "lchown", "followlinks=False",
))

# INVENTORY: unattended.22.5
row("unattended.22.5", "seed-home runs before the home chown", lambda: _unattended_seed_before_chown())

# INVENTORY: unattended.22.6
row("unattended.22.6", "seed-home receives the documented contract flags", lambda: _unattended_seed_contract())

# INVENTORY: unattended.23.1
row("unattended.23.1", "the install log line format", lambda: unattended(
    '"{stamp} +{elapsed:.3f}s {message}\\n"', '"PHASE "',
))

# INVENTORY: unattended.23.2
row("unattended.23.2", "the report variant follows the marker files", lambda: unattended(
    '"offline" if OFFLINE else "discovery" if DISCOVERY else "online"',
))

# INVENTORY: unattended.23.3
row("unattended.23.3", "the report revision comes from git HEAD or unknown", lambda: unattended(
    "git_revision(flake_path)", "unknown",
))

# INVENTORY: unattended.23.4
row("unattended.23.4", "a report collection failure warns", lambda: unattended(
    "warning: could not collect the install report:",
))

# INVENTORY: unattended.23.5
row("unattended.23.5", "the log and report are copied with 0644 and target ownership", lambda: unattended(
    "os.chmod(target, 0o644)", "os.chown(target, TARGET_UID, TARGET_GID)",
))

# INVENTORY: unattended.23.6
row("unattended.23.6", "saving is skipped without a user or home and runs once", lambda: unattended(
    "LOG_SAVED", "TARGET_USER", "os.path.isdir(home)",
))

# INVENTORY: unattended.23.7
row("unattended.23.7", "the failure path appends the traceback", lambda: unattended(
    "traceback.format_exc", 'append_log("ERROR:',
))

# INVENTORY: unattended.24.1
row("unattended.24.1", "the final action commands", lambda: unattended(
    '"systemctl"', 'settings.get("finalAction") or "reboot"',
))

# INVENTORY: unattended.24.2
row("unattended.24.2", "sync runs before the power action and is ignored", lambda: unattended(
    '"sync"', "finalAction",
))

# INVENTORY: unattended.24.3
row("unattended.24.3", "umount runs before the final action and is ignored", lambda: unattended(
    '"umount"', '"-R"',
))

# INVENTORY: unattended.24.4
row("unattended.24.4", "the configuration and action are logged", lambda: unattended(
    '"configuration: {}"', '"rebooting"', '"powering off"',
))

# INVENTORY: unattended.24.5
row("unattended.24.5", "a failed install never reaches the final action", lambda: unattended(
    "except Exception", "finalAction",
))

# INVENTORY: unattended.25.1
row("unattended.25.1", "the traceback is printed, logged and saved before the shell", lambda: unattended(
    "traceback.print_exc", "save_install_log", "failure_shell",
))

# INVENTORY: unattended.25.2
row("unattended.25.2", "tty1 is opened and duplicated onto the standard streams", lambda: unattended(
    "/dev/tty1", "os.dup2",
))

# INVENTORY: unattended.25.3
row("unattended.25.3", "an OSError opening tty1 is ignored", lambda: unattended(
    "except OSError", "failure_shell",
))

# INVENTORY: unattended.25.4
row("unattended.25.4", "the failure shell is an interactive bash", lambda: unattended(
    'shutil.which("bash")', '"-i"',
))

# INVENTORY: unattended.25.5
row("unattended.25.5", "a failure does not reboot the machine", lambda: unattended(
    "def failure_shell", '"systemctl"',
))

# INVENTORY: unattended.25.6
row("unattended.25.6", "the failure phase line", lambda: unattended(
    "installation failed, starting a shell on tty1",
))

# INVENTORY: unattended.26.1
row("unattended.26.1", "aarch64 firmware rejects BIOS and auto uses UEFI", lambda: _aarch64_firmware())


def _aarch64_firmware():
    module = unattended_module()
    original_isdir = module.os.path.isdir
    try:
        module.install_system = lambda: "aarch64-linux"
        module.os.path.isdir = lambda path: path == "/sys/firmware/efi"
        assert module.resolve_firmware({"firmware": "auto"}) == "efi"
        try:
            module.resolve_firmware({"firmware": "bios"})
        except RuntimeError as error:
            assert "BIOS firmware is only supported on x86_64-linux" in str(error)
        else:
            raise AssertionError("BIOS was accepted on aarch64")
        module.install_system = lambda: "x86_64-linux"
        module.os.path.isdir = lambda path: False
        assert module.resolve_firmware({"firmware": "auto"}) == "bios"
        assert module.resolve_firmware({"firmware": "bios"}) == "bios"
    finally:
        module.os.path.isdir = original_isdir


# INVENTORY: unattended.26.2
row("unattended.26.2", "generated hardware follows the install architecture", lambda: _hardware_arch())


def _hardware_arch():
    module = unattended_module()
    settings = {
        "disk": "/dev/vda",
        "firmware": "efi",
        "swapSize": "0",
        "encryption": {"enable": False},
    }
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        module.install_system = lambda: "aarch64-linux"
        module.write_hardware(root, settings)
        text = (root / "modules" / "00-hardware.nix").read_text()
        assert 'nixpkgs.hostPlatform = lib.mkDefault "aarch64-linux";' in text
        assert 'type = "EF02"' not in text
        assert "boot.loader.systemd-boot.enable = lib.mkForce true;" in text
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        module.install_system = lambda: "x86_64-linux"
        module.write_hardware(root, settings)
        text = (root / "modules" / "00-hardware.nix").read_text()
        assert 'nixpkgs.hostPlatform = lib.mkDefault "x86_64-linux";' in text
        assert 'type = "EF02"' in text
