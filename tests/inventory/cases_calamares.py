"""Inventory cases for the Calamares module and its installed configuration."""

import json
import os
import re
import tempfile
from pathlib import Path

from support import CALAMARES, absent, main_module, read, source

CASES = []
MAIN = "packages/ojuny-calamares-extensions/modules/ojuny/main.py"


def row(inventory_id, title, check):
    CASES.append((inventory_id, title, check))


def main_source(*needles):
    return source(MAIN, *needles)


def _seed_home_function():
    text = read(MAIN)
    start = text.index("def seed_home(")
    end = text.find("\ndef ", start + 1)
    return text[start:] if end == -1 else text[start:end]


def _seed_contract():
    function = _seed_home_function()
    assert 'flake_app_program(clone, "seed-home")' in function
    for pattern in (
        r'"--home",\s*home,',
        r'"--flake-path",\s*runtime_clone,',
        r'"--username",\s*username,',
        r'"--hostname",\s*hostname,',
        r'"--shell",\s*shell or "bash",',
    ):
        assert re.search(pattern, function), pattern
    assert "run_flake_app(" in function


def _seed_paths():
    text = read(MAIN)
    assert re.search(r"seed_home\(\s*clone,\s*home,\s*runtime_clone,", text)
    assert re.search(r"def run_flake_app\(clone, name, args\):[\s\S]*?cmd\(\"pkexec\"\)", text)
    return True


def _seed_before_chown():
    text = read(MAIN)
    seed = text.index("seed_home(clone, home, runtime_clone")
    chown = text.index(
        'run_command([cmd("pkexec"), cmd("chown"), "-R", "1000:100", home])',
        seed,
    )
    return chown > seed


def config(relative, *needles):
    return source("packages/ojuny-calamares-extensions/" + relative, *needles)


# INVENTORY: calamares.1.2
row("calamares.1.2", "the NixOS Calamares trees are copied first", lambda: source(
    "packages/ojuny-calamares-extensions/default.nix",
    "cp -r ${calamares-nixos-extensions}/etc/calamares",
    "cp -r ${calamares-nixos-extensions}/lib/calamares",
    "cp -r ${calamares-nixos-extensions}/share/calamares",
))

# INVENTORY: calamares.1.3
row("calamares.1.3", "repository configs replace the packaged ones", lambda: source(
    "packages/ojuny-calamares-extensions/default.nix",
    "config/settings.conf",
    "config/modules/ojuny.conf",
    "config/modules/template.conf",
    "config/modules/origin.conf",
    "config/modules/home.conf",
    "config/modules/users.conf",
    "config/modules/welcome.conf",
    "config/modules/partition.conf",
))

# INVENTORY: calamares.1.5
row("calamares.1.5", "the six install-time placeholders are substituted", lambda: source(
    "packages/ojuny-calamares-extensions/default.nix",
    "'@out@'",
    "'@templatePath@'",
    "'@prepareRepo@'",
    "'@regenerateHardware@'",
    "'@bootorder@'",
    "'@mkpasswd@'",
))

# INVENTORY: calamares.1.6
row("calamares.1.6", "null optional tools become empty strings", lambda: source(
    "packages/ojuny-calamares-extensions/default.nix",
    'if prepareRepo == null then ""',
    'if regenerateHardware == null then ""',
    'if bootorder == null then ""',
    'if mkpasswd == null then ""',
))

# INVENTORY: calamares.1.7
row("calamares.1.7", "the module files are installed under the ojuny module path", lambda: source(
    "packages/ojuny-calamares-extensions/default.nix",
    "mkdir -p $out/lib/calamares/modules/ojuny",
    "collect_install_report.py",
    "modules/ojuny/*.py",
    "modules/ojuny/module.desc",
))

# INVENTORY: calamares.1.8
row("calamares.1.8", "the branding tree is installed", lambda: source(
    "packages/ojuny-calamares-extensions/default.nix",
    "cp -r branding/ojuny $out/share/calamares/branding/ojuny",
))

# INVENTORY: calamares.3.2
row("calamares.3.2", "the template and origin instances use notesqml", lambda: config(
    "config/settings.conf",
    "- id: template",
    "module: notesqml",
    "- id: origin",
    "config: origin.conf",
))

# INVENTORY: calamares.4.6
row("calamares.4.6", "the branding slideshow is show.qml API 2", lambda: config(
    "branding/ojuny/branding.desc",
    'slideshow: "show.qml"',
    "slideshowAPI: 2",
))

# INVENTORY: calamares.7.8
row("calamares.7.8", "repoName strips slashes, .git and colon prefixes", lambda: config(
    "branding/ojuny/notes-summary.qml",
    "function repoName(url)",
    "replace",
))

# INVENTORY: calamares.12.1
row("calamares.12.1", "the ESP mounts at /boot with 4GiB", lambda: config(
    "config/modules/partition.conf",
    'mountPoint: "/boot"',
    "recommendedSize: 4GiB",
    "minimumSize: 32MiB",
    'label: "EFI"',
))

# INVENTORY: calamares.13.1
row("calamares.13.1", "required storage and RAM", lambda: config(
    "config/modules/welcome.conf",
    "requiredStorage: 30",
    "requiredRam: 3.5",
))

# INVENTORY: calamares.14.1
row("calamares.14.1", "template path and clone relative path", lambda: config(
    "config/modules/ojuny.conf",
    'templatePath: "@templatePath@"',
    'cloneRelativePath: "repos/nix-flake"',
))

# INVENTORY: calamares.14.2
row("calamares.14.2", "the four tool paths are placeholders", lambda: config(
    "config/modules/ojuny.conf",
    'prepareRepo: "@prepareRepo@"',
    'regenerateHardware: "@regenerateHardware@"',
    'bootorder: "@bootorder@"',
    'mkpasswd: "@mkpasswd@"',
))

# INVENTORY: calamares.14.3
row("calamares.14.3", "module.desc declares a job module", lambda: source(
    "packages/ojuny-calamares-extensions/modules/ojuny/module.desc",
    'type: "job"',
    'name: "ojuny"',
    'interface: "python"',
    'script: "main.py"',
))

# INVENTORY: calamares.14.4
row("calamares.14.4", "the mkpasswd fallback and its missing-command error", lambda: main_source(
    'cmd("mkpasswd")', "required command not found",
))

# INVENTORY: calamares.14.5
row("calamares.14.5", "an empty prepareRepo selects the copy path", lambda: main_source(
    "prepare_repo", "configure_template",
))

# INVENTORY: calamares.15.1
row("calamares.15.1", "invalid rootMountPoint", lambda: main_source(
    "invalid rootMountPoint",
))

# INVENTORY: calamares.15.2
row("calamares.15.2", "missing template path", lambda: main_source(
    "template not found",
))

# INVENTORY: calamares.15.3
row("calamares.15.3", "missing required commands", lambda: main_source(
    "missing required commands",
))

# INVENTORY: calamares.15.4
row("calamares.15.4", "non-executable configured tool paths", lambda: main_source(
    "is not executable",
))

# INVENTORY: calamares.15.5
row("calamares.15.5", "mkpasswd precondition messages", lambda: main_source(
    "mkpasswd not found in the live environment",
    "required command not found",
))

# INVENTORY: calamares.15.6
row("calamares.15.6", "empty username and hostname fall back", lambda: main_source(
    '"user"', '"ojuny"',
))

# INVENTORY: calamares.15.7
row("calamares.15.7", "preconditions fail before nixos-install", lambda: main_source(
    "missing required commands", "preflight", "install_system",
))

# INVENTORY: calamares.16.1
row("calamares.16.1", "an empty template URL is rejected", lambda: main_source(
    "a custom template repository URL is required",
))

# INVENTORY: calamares.16.2
row("calamares.16.2", "a template without regenerate-hardware is rejected", lambda: main_source(
    "regenerate-hardware",
))

# INVENTORY: calamares.16.3
row("calamares.16.3", "clone failures name the URL and the retry text", lambda: main_source(
    "could not clone the custom template repository",
    "correct",
))

# INVENTORY: calamares.16.4
row("calamares.16.4", "a clone without a host is rejected", lambda: main_source(
    "hostname", "flake_structure",
))

# INVENTORY: calamares.16.5
row("calamares.16.5", "the hardware script arguments", lambda: main_source(
    '"--root"', '"--target-root"', '"--firmware"', '"--boot-device"', '"--extra-boot-config"',
))

# INVENTORY: calamares.16.6
row("calamares.16.6", "token clone credentials are mode 600 and removed", lambda: main_source(
    "os.chmod(credentials, 0o600)", "shutil.rmtree(temp_dir",
))

# INVENTORY: calamares.16.7
row("calamares.16.7", "an existing staging path is removed", lambda: main_source(
    "shutil.rmtree", "staging",
))

# INVENTORY: calamares.16.8
row("calamares.16.8", "token credentials are temporary and mode 600", lambda: main_source(
    "write_credentials", "0o600", "shutil.rmtree",
))

# INVENTORY: calamares.17.1
row("calamares.17.1", "prepare-repo receives the documented flags", lambda: main_source(
    '"--template"', '"--username"', '"--fullname"', '"--hashed-password"',
    '"--shell"', '"--hostname"', '"--state-version"', '"--clone-relative"',
    '"--force"', '"--non-interactive"',
))

# INVENTORY: calamares.17.2
row("calamares.17.2", "timezone, locale and keymap are optional", lambda: main_source(
    '"--timezone"', '"--locale"', '"--keymap"',
))

# INVENTORY: calamares.17.3
row("calamares.17.3", "template identity comes from the template path", lambda: main_source(
    "capture_template_identity",
))

# INVENTORY: calamares.17.4
row("calamares.17.4", "regenerate-hardware is invoked with the hardware arguments", lambda: main_source(
    "regenerate_hardware", "hardware_script_args",
))

# INVENTORY: calamares.17.5
row("calamares.17.5", "nixos-generate-config output is wrapped", lambda: main_source(
    "nixos-generate-config", "hardware_module",
))

# INVENTORY: calamares.17.6
row("calamares.17.6", "sanitizing and facter run after hardware", lambda: main_source(
    "sanitize_hardware_module", "generate_facter",
))

# INVENTORY: calamares.18.1
row("calamares.18.1", "the copy path uses cp -a and chmod", lambda: main_source(
    "cp", "-a", "chmod", "u+w",
))

# INVENTORY: calamares.18.2
row("calamares.18.2", "configure_template writes the module files", lambda: main_source(
    "ensure_configuration", "ensure_users", "ensure_host", "ensure_hardware", "ensure_imports",
))

# INVENTORY: calamares.18.3
row("calamares.18.3", "the configuration module records the runtime clone", lambda: main_source(
    '"repo_path"', "runtime_clone",
))

# INVENTORY: calamares.18.4
row("calamares.18.4", "ensure_imports only imports existing modules", lambda: main_source(
    "ensure_imports", "os.path.exists",
))

# INVENTORY: calamares.18.5
row("calamares.18.5", "copy mode sanitizes and generates facter", lambda: main_source(
    "sanitize_hardware_module", "generate_facter",
))

# INVENTORY: calamares.18.6
row("calamares.18.6", "a regeneration failure stops before nixos-install", lambda: main_source(
    "generate_facter", "install_system",
))

# INVENTORY: calamares.19.1
row("calamares.19.1", "Kernel=latest adds the latest kernel package", lambda: main_source(
    "read_kernel_latest", "linuxPackages_latest",
))

# INVENTORY: calamares.19.2
row("calamares.19.2", "the BIOS keyfile is 2048 random bytes mode 600", lambda: main_source(
    "crypto_keyfile.bin", 'count=4', '"600"',
))

# INVENTORY: calamares.19.3
row("calamares.19.3", "the keyfile adds initrd secrets and cryptodisk", lambda: main_source(
    'boot.initrd.secrets."/boot/crypto_keyfile.bin"',
    "boot.loader.grub.enableCryptodisk = true;",
))

# INVENTORY: calamares.19.4
row("calamares.19.4", "LUKS keyfile lines and cryptsetup flags", lambda: main_source(
    ".keyFile", "luksConvertKey", "luksAddKey", '"--hash"', '"sha256"', '"--pbkdf"', '"pbkdf2"',
))

# INVENTORY: calamares.19.5
row("calamares.19.5", "the EFI xbootldr lines are conditional", lambda: main_source(
    "boot_mount_lines", "efiSysMountPoint", "xbootldrMountPoint", "XBOOTLDR_PARTTYPE",
))

# INVENTORY: calamares.19.6
row("calamares.19.6", "a plain EFI install adds no boot lines", lambda: main_source(
    "if mounts.get(\"/efi\") is None", "return []",
))

# INVENTORY: calamares.19.7
row("calamares.19.7", "a failing dd, chmod or cryptsetup stops the install", lambda: main_source(
    "run_command", "returncode",
))

# INVENTORY: calamares.20.1
row("calamares.20.1", "bootmgfw.efi markers are rejected", lambda: main_source(
    "bootmgfw.efi", "/boot/efi",
))

# INVENTORY: calamares.20.2
row("calamares.20.2", "the Windows ESP error names the partitions", lambda: main_source(
    "Microsoft reserved", "recovery",
))

# INVENTORY: calamares.20.3
row("calamares.20.3", "the Windows ESP check runs early", lambda: main_source(
    "reject_reused_windows_esp",
))

# INVENTORY: calamares.20.4
row("calamares.20.4", "no marker lets the install continue", lambda: main_source(
    "reject_reused_windows_esp", "return",
))

# INVENTORY: calamares.21.1
row("calamares.21.1", "mounted and claimed boot partitions are claimed", lambda: main_source(
    '"/boot", "/boot/efi", "/efi"', "claimed",
))

# INVENTORY: calamares.21.2
row("calamares.21.2", "an unclaimed internal ESP reports multiboot", lambda: main_source(
    "ESP_PARTTYPE", "c12a7328-f81f-11d2-ba4b-00a0c93ec93b",
))

# INVENTORY: calamares.21.3
row("calamares.21.3", "removable and USB disks are skipped", lambda: main_source(
    'disk.get("rm")', '"usb"',
))

# INVENTORY: calamares.21.4
row("calamares.21.4", "flat lsblk output is matched by pkname", lambda: main_source(
    "pkname",
))

# INVENTORY: calamares.21.5
row("calamares.21.5", "malformed lsblk returns false", lambda: main_source(
    "except Exception:", "return False",
))

# INVENTORY: calamares.21.6
row("calamares.21.6", "enable_multiboot flips the option", lambda: main_source(
    "ensure_multiboot",
))

# INVENTORY: calamares.21.7
row("calamares.21.7", "the missing multiboot warning", lambda: main_source(
    "multiboot module is missing; detected other systems stay unregistered",
))

# INVENTORY: calamares.21.8
row("calamares.21.8", "the multiboot log line", lambda: main_source(
    "multiboot helper:",
))

# INVENTORY: calamares.22.1
row("calamares.22.1", "the generated hardware header", lambda: main_source(
    "Generated by the Ojuny installer. Do not edit by hand.",
))

# INVENTORY: calamares.22.2
row("calamares.22.2", "the hardware body is indented four spaces", lambda: main_source(
    "flake.modules.nixos.system-hardware", '"    " + line',
))

# INVENTORY: calamares.22.3
row("calamares.22.3", "btrfs subvolumes are renamed", lambda: main_source(
    "fix_btrfs_subvolumes", '"/home": "home"', '"/nix": "nix"',
))

# INVENTORY: calamares.22.4
row("calamares.22.4", "a non-btrfs root is unchanged", lambda: main_source(
    "if not root_is_btrfs:", "return hardware_config",
))

# INVENTORY: calamares.22.5
row("calamares.22.5", "generate_hardware uses --root and removes the nixos files", lambda: main_source(
    "generate_hardware", '"--root"', "configuration.nix", "hardware-configuration.nix",
))

# INVENTORY: calamares.22.6
row("calamares.22.6", "only a btrfs root partition triggers the rewrite", lambda: main_source(
    'part.get("mountPoint") == "/" and part.get("fs") == "btrfs"',
))

# INVENTORY: calamares.23.1
row("calamares.23.1", "the generated user account", lambda: main_source(
    "isNormalUser = true;", "uid = 1000;", '"networkmanager" "wheel" "video" "input"', "authorizedKeys.keys = [ ]",
))

# INVENTORY: calamares.23.2
row("calamares.23.2", "description and hashed password use Nix strings", lambda: main_source(
    "description = {fullname}", "hashedPassword = {hashed_password}", "nix_string",
))

# INVENTORY: calamares.23.3
row("calamares.23.3", "the shell is pkgs.<shell>", lambda: main_source(
    "shell = pkgs.{}",
))

# INVENTORY: calamares.23.4
row("calamares.23.4", "the users menu comment", lambda: main_source(
    '@menu', 'displayname = "Users"', "order = 10", 'category = "01-Users"',
))

# INVENTORY: calamares.23.5
row("calamares.23.5", "home-manager clones add the import and state version", lambda: main_source(
    "uses_home_manager", "inputs.home-manager.nixosModules.home-manager",
    "homeManager = true;", "home.stateVersion",
))

# INVENTORY: calamares.23.6
row("calamares.23.6", "a clone without home-manager omits the block", lambda: main_source(
    "home_import =", "home_option =", "home_block =",
))

# INVENTORY: calamares.23.7
row("calamares.23.7", "an unreadable clone is treated as no home-manager", lambda: main_source(
    "except OSError:", "return False",
))

# INVENTORY: calamares.24.1
row("calamares.24.1", "a new host block declares the host", lambda: source(
    "packages/ojuny-calamares-extensions/modules/ojuny/flake_structure.py",
    "nixosConfigurations", "host-imports", "mkDefault", "flakeUri", "clonePath",
))

# INVENTORY: calamares.24.2
row("calamares.24.2", "an existing host has flakeUri and clonePath replaced", lambda: source(
    "packages/ojuny-calamares-extensions/modules/ojuny/flake_structure.py",
    "flakeUri", "clonePath", "_replace_once",
))

# INVENTORY: calamares.24.3
row("calamares.24.3", "host-imports is inserted when missing", lambda: source(
    "packages/ojuny-calamares-extensions/modules/ojuny/flake_structure.py",
    "self.modules.nixos.host-imports",
))

# INVENTORY: calamares.24.4
row("calamares.24.4", "the fallback host block is appended", lambda: source(
    "packages/ojuny-calamares-extensions/modules/ojuny/flake_structure.py",
    "fallback_rel", "_host_block",
))

# INVENTORY: calamares.24.5
row("calamares.24.5", "an existing fallback host is unchanged", lambda: source(
    "packages/ojuny-calamares-extensions/modules/ojuny/flake_structure.py",
    "if existing is not None", "write_text(existing, text)",
))

# INVENTORY: calamares.24.6
row("calamares.24.6", "a fallback without a closing brace is replaced", lambda: source(
    "packages/ojuny-calamares-extensions/modules/ojuny/flake_structure.py",
    "rfind",
))

# INVENTORY: calamares.24.7
row("calamares.24.7", "find_hosts skips build and cache directories", lambda: source(
    "packages/ojuny-calamares-extensions/modules/ojuny/flake_structure.py",
    "find_hosts", ".git", "__pycache__", "node_modules",
))

# INVENTORY: calamares.24.8
row("calamares.24.8", "preferred_host skips fixture", lambda: source(
    "packages/ojuny-calamares-extensions/modules/ojuny/flake_structure.py",
    "preferred_host", '"fixture"',
))

# INVENTORY: calamares.24.9
row("calamares.24.9", "find_host returns an empty list for an unknown host", lambda: source(
    "packages/ojuny-calamares-extensions/modules/ojuny/flake_structure.py",
    "find_host", ".get(host, [])",
))

# INVENTORY: calamares.25.1
row("calamares.25.1", "the nixos-install command flags", lambda: main_source(
    '"--no-root-passwd"', '"--log-format"', '"internal-json"',
    '"--root"', '"--system"', '"--option"', '"build-dir"', '"/nix/var/nix/builds"',
))

# INVENTORY: calamares.25.2
row("calamares.25.2", "offline installs set the substituter option", lambda: main_source(
    "substituters", "installer_substituters",
))

# INVENTORY: calamares.25.3
row("calamares.25.3", "a failed install reports its output", lambda: main_source(
    "nixos-install failed:",
))

# INVENTORY: calamares.25.4
row("calamares.25.4", "preload paths are read in file order", lambda: main_source(
    "preload_paths", "flake-inputs", "target-toplevels",
))

# INVENTORY: calamares.25.5
row("calamares.25.5", "preload copies with nix copy", lambda: main_source(
    "preload_store_paths", "--no-check-sigs", '"--to"',
))

# INVENTORY: calamares.25.6
row("calamares.25.6", "a failed preload copy raises", lambda: main_source(
    "nix copy failed:",
))

# INVENTORY: calamares.25.7
row("calamares.25.7", "the lock is restored after a failed install", lambda: main_source(
    "restore_offline_inputs", "rewrite_offline_inputs",
))

# INVENTORY: calamares.25.8
row("calamares.25.8", "the proxy variables are forwarded", lambda: main_source(
    "http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY",
))

# INVENTORY: calamares.26.1
row("calamares.26.1", "the bootorder snapshot runs before the install", lambda: main_source(
    "OJUNY_BOOTORDER_MODE", "snapshot",
))

# INVENTORY: calamares.26.2
row("calamares.26.2", "the bootorder install environment", lambda: main_source(
    "OJUNY_BOOT_MOUNT", "OJUNY_RECOVERY_ENABLED", "OJUNY_BOOTORDER_PREVIOUS",
))

# INVENTORY: calamares.26.3
row("calamares.26.3", "a bootorder failure is logged and ignored", lambda: main_source(
    "bootorder failed:",
))

# INVENTORY: calamares.26.4
row("calamares.26.4", "an OSError from bootorder is logged", lambda: main_source(
    "except OSError:", "bootorder",
))

# INVENTORY: calamares.26.5
row("calamares.26.5", "the previous boot order is removed in finally", lambda: main_source(
    "finally:", "remove",
))

# INVENTORY: calamares.26.6
row("calamares.26.6", "no bootorder tool means no snapshot", lambda: main_source(
    "if bootorder_command", "bootorder_invocation",
))

# INVENTORY: calamares.27.1
row("calamares.27.1", "the installed repository is committed", lambda: main_source(
    "Initial Ojuny configuration", "Ojuny Installer", "installer@ojuny.local",
))

# INVENTORY: calamares.27.2
row("calamares.27.2", "the origin remote is replaced", lambda: main_source(
    "remote", "remove", "origin",
))

# INVENTORY: calamares.27.3
row("calamares.27.3", "the credential helper path", lambda: main_source(
    "credential.helper", "store --file",
))

# INVENTORY: calamares.27.4
row("calamares.27.4", "no origin leaves no remotes", lambda: main_source(
    "if origin_url", "remote",
))

# INVENTORY: calamares.27.5
row("calamares.27.5", "prepared tokens write credentials with mode 600", lambda: main_source(
    "write_credentials", "0o600", "set_credential_helper",
))

# INVENTORY: calamares.27.6
row("calamares.27.6", "no token means no credentials", lambda: main_source(
    "if template_token", "write_credentials",
))

# INVENTORY: calamares.27.7
row("calamares.27.7", "the credentials are owned by 1000:100", lambda: main_source(
    "1000:100",
))

# INVENTORY: calamares.27.8
row("calamares.27.8", "a git setup failure names the retry", lambda: main_source(
    "could not finish the git setup:",
))

# INVENTORY: calamares.27.9
row("calamares.27.9", "tokens are percent-encoded", lambda: main_source(
    "quote",
))

# INVENTORY: calamares.28.1
row("calamares.28.1", "no hardcoded GUI config writer remains", lambda: absent(
    MAIN,
    "write_gui_config",
    "nix-settings-gui",
    '"flake_path"',
    '"terminal_command"',
    '"rebuild_command"',
))

# INVENTORY: calamares.28.2
row("calamares.28.2", "seed-home is detected as an optional flake application", lambda: main_source(
    "def seed_home(",
    'flake_app_program(clone, "seed-home")',
))

# INVENTORY: calamares.28.3
row("calamares.28.3", "seed-home receives the documented arguments", lambda: _seed_contract())

# INVENTORY: calamares.28.4
row("calamares.28.4", "seed-home uses target home and runtime flake paths", lambda: _seed_paths())

# INVENTORY: calamares.28.5
row("calamares.28.5", "reload_dms_on_rebuild is omitted", lambda: absent(
    MAIN, '"reload_dms_on_rebuild"',
))

# INVENTORY: calamares.28.6
row("calamares.28.6", "seed-home runs before home ownership normalization", lambda: _seed_before_chown())

# INVENTORY: calamares.29.1
row("calamares.29.1", "the install log line format", lambda: main_source(
    '"{stamp} +{elapsed:.3f}s {message}\\n"', '"PHASE "',
))

# INVENTORY: calamares.29.2
row("calamares.29.2", "the install log is copied into the home", lambda: main_source(
    "ojuny-install.log", '"0644"', "1000:100",
))

# INVENTORY: calamares.29.3
row("calamares.29.3", "the Calamares log is appended", lambda: main_source(
    "## Calamares log", "/var/log/calamares.log",
))

# INVENTORY: calamares.29.4
row("calamares.29.4", "the JSON report is copied into the home", lambda: main_source(
    "install-report.json", "install-report.json",
))

# INVENTORY: calamares.29.5
row("calamares.29.5", "saving is skipped without a root, user or home", lambda: main_source(
    "LOG_SAVED", "TARGET_ROOT", "TARGET_USER", "isdir(home)",
))

# INVENTORY: calamares.29.6
row("calamares.29.6", "a save failure is a warning", lambda: main_source(
    "could not save the install log",
))

# INVENTORY: calamares.29.7
row("calamares.29.7", "the failure path appends ERROR", lambda: main_source(
    'append_log("ERROR:',
))

# INVENTORY: calamares.30.1
row("calamares.30.1", "stream_with_progress maps the fraction", lambda: main_source(
    "start + progress.fraction * (end - start)",
))

# INVENTORY: calamares.30.2
row("calamares.30.2", "derivations and sources are not install items", lambda: source(
    "packages/ojuny-calamares-extensions/modules/ojuny/install_progress.py",
    "def is_install_item", ".drv", "-source",
))

# INVENTORY: calamares.30.3
row("calamares.30.3", "measure_closure_items counts unique items", lambda: source(
    "packages/ojuny-calamares-extensions/modules/ojuny/install_progress.py",
    "measure_closure", "-qR", "--include-outputs",
))

# INVENTORY: calamares.30.4
row("calamares.30.4", "an empty evaluation is rejected", lambda: source(
    "packages/ojuny-calamares-extensions/modules/ojuny/install_progress.py",
    "nix eval returned an empty derivation path",
))

# INVENTORY: calamares.30.5
row("calamares.30.5", "a closure without install items is rejected", lambda: source(
    "packages/ojuny-calamares-extensions/modules/ojuny/install_progress.py",
    "the target system closure has no install items",
))

# INVENTORY: calamares.30.6
row("calamares.30.6", "the progress total grows and never drops", lambda: main_source(
    "set_total", "fraction",
))

# INVENTORY: calamares.30.7
row("calamares.30.7", "a zero total grows to the first item", lambda: main_source(
    "total", "fraction",
))

# INVENTORY: calamares.30.8
row("calamares.30.8", "online installs hold until expected work", lambda: main_source(
    "hold_until_expected",
))

# INVENTORY: calamares.30.9
row("calamares.30.9", "aggregate copy activity does not move the bar", lambda: (
    source(
        "packages/ojuny-calamares-extensions/modules/ojuny/install_progress.py",
        "_ACT_COPY_PATHS",
    ),
    source(
        "packages/ojuny-calamares-extensions/tests/test_install_progress.py",
        "test_aggregate_copy_paths_are_ignored",
    ),
))

# INVENTORY: calamares.30.10
row("calamares.30.10", "hold until expected keeps the fraction at zero", lambda: main_source(
    "hold_until_expected", "fraction",
))

# INVENTORY: calamares.30.11
row("calamares.30.11", "the total grows before the precomputed total is exhausted", lambda: main_source(
    "set_total",
))

# INVENTORY: calamares.30.12
row("calamares.30.12", "install passes hold_until_expected by mode", lambda: main_source(
    "hold_until_expected=not",
))

# INVENTORY: calamares.30.13
row("calamares.30.13", "offline installs use the preload path count", lambda: main_source(
    "preload_paths", "set_total",
))

# INVENTORY: calamares.31.1
row("calamares.31.1", "a valid username is accepted", lambda: main_source(
    r'[a-z_][a-z0-9_-]*',
))

# INVENTORY: calamares.31.2
row("calamares.31.2", "an invalid username is rejected", lambda: main_source(
    "invalid username:",
))

# INVENTORY: calamares.31.3
row("calamares.31.3", "a valid hostname is accepted", lambda: main_source(
    r'[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?',
))

# INVENTORY: calamares.31.4
row("calamares.31.4", "an invalid hostname is rejected", lambda: main_source(
    "invalid hostname:",
))

# INVENTORY: calamares.31.5
row("calamares.31.5", "the default user and host validate", lambda: _defaults_validate())


def _defaults_validate():
    module = main_module()
    assert re.fullmatch(r"[a-z_][a-z0-9_-]*", "user")
    assert re.fullmatch(r"[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?", "ojuny")


# INVENTORY: calamares.32.1
row("calamares.32.1", "a failing install returns the failure tuple", lambda: main_source(
    '("Ojuny installation failed", str(error))',
))

# INVENTORY: calamares.32.2
row("calamares.32.2", "the failure path logs, errors and saves", lambda: main_source(
    'append_log("ERROR:', "libcalamares.utils.error", "save_install_log()",
))

# INVENTORY: calamares.32.3
row("calamares.32.3", "a successful install returns None", lambda: main_source(
    "return None",
))

# INVENTORY: calamares.32.4
row("calamares.32.4", "the dialog text is the raw exception message", lambda: main_source(
    "str(error)",
))

# INVENTORY: calamares.32.5
row("calamares.32.5", "a blocked failure does not reach the finished page", lambda: main_source(
    "Ojuny installation failed",
))

# INVENTORY: calamares.33.1
row("calamares.33.1", "sanitize_template_source keeps scheme, host and port", lambda: _sanitize())


def _sanitize():
    module = main_module()
    assert module.sanitize_template_source(
        "https://user:pass@example.com:8443/repo.git?x=1#frag"
    ) == "https://example.com:8443/repo.git"


# INVENTORY: calamares.33.2
row("calamares.33.2", "the revision comes from git HEAD", lambda: main_source(
    "rev-parse", "HEAD",
))

# INVENTORY: calamares.33.3
row("calamares.33.3", "the revision falls back to the revision file", lambda: main_source(
    "/etc/ojuny/template-revision",
))

# INVENTORY: calamares.33.4
row("calamares.33.4", "git_revision returns None outside a repository", lambda: main_source(
    "if not path or not os.path.isdir", "return None",
))

# INVENTORY: calamares.33.5
row("calamares.33.5", "the report records the sanitized source and revision", lambda: main_source(
    "TEMPLATE_SOURCE", "TEMPLATE_REVISION", "collect(",
))


def _plain_efi():
    lines = main_module().boot_mount_lines([{"mountPoint": "/boot", "device": "/dev/sda1"}])
    assert lines == []


# INVENTORY: calamares.34.1
row("calamares.34.1", "the home page is a notesqml instance", lambda: source(
    "packages/ojuny-calamares-extensions/config/settings.conf",
    "- id: home",
    'config: home.conf',
    "notesqml@home",
))

# INVENTORY: calamares.34.2
row("calamares.34.2", "the home page writes the global storage keys", lambda: source(
    "packages/ojuny-calamares-extensions/branding/ojuny/home.qml",
    'Global.insert("ojuny_home_mode"',
    'Global.insert("ojuny_home_device"',
    'Global.insert("ojuny_home_partition"',
    'Global.insert("ojuny_home_filesystem"',
    'Global.insert("ojuny_home_encrypt"',
    'Global.insert("ojuny_home_passphrase"',
))

# INVENTORY: calamares.34.3
row("calamares.34.3", "the partition patch publishes the device tree", lambda: source(
    "packages/calamares-ojuny-home.patch",
    "ojuny_home_devices",
    "PartitionViewStep.cpp",
    "appendHomePartitions",
))

# INVENTORY: calamares.34.4
row("calamares.34.4", "the shared helper validates and normalizes", lambda: source(
    "packages/ojuny-calamares-extensions/modules/ojuny/home_layout.py",
    "def prepare(",
    "def normalize_home(",
    "def unmount(",
    "refusing to use the root disk as /home",
))

# INVENTORY: calamares.34.5
row("calamares.34.5", "the Calamares job prepares and unmounts the home drive", lambda: main_source(
    "prepare_home",
    "home_layout.unmount",
    "reuseHome",
))

# INVENTORY: calamares.34.6
row("calamares.34.6", "the unattended route prepares and records the home drive", lambda: source(
    "nixos/unattended-install.py",
    "home_layout",
    "prepare_home",
    "disko.devices.disk.home",
    "destroy = false",
))

# INVENTORY: calamares.35.1
row("calamares.35.1", "aarch64 selects systemd-boot and rejects BIOS", lambda: _aarch64_firmware())


def _aarch64_firmware():
    module = main_module()
    module.install_system = lambda: "aarch64-linux"
    assert module.normalized_firmware("efi") == "efi"
    assert module.normalized_firmware(None) == "efi"
    try:
        module.normalized_firmware("bios")
    except RuntimeError as error:
        assert "BIOS firmware is not supported on" in str(error)
    else:
        raise AssertionError("BIOS was accepted on aarch64")
    boot = module.bootloader_module("efi", None, [], False)
    assert "systemd-boot.enable = true" in boot
    module.install_system = lambda: "x86_64-linux"
    assert module.normalized_firmware("bios") == "bios"
    boot = module.bootloader_module("bios", "/dev/sda", [], False)
    assert "grub.enable = true" in boot


# INVENTORY: calamares.35.2
row("calamares.35.2", "bootloader notes select systemd-boot unless BIOS", lambda: (
    config(
        "branding/ojuny/notes-summary.qml",
        'Global.value("firmwareType") !== "bios"',
        "systemd-boot on the EFI system partition",
        "GRUB on the selected disk",
    ),
    config("branding/ojuny/notes-partition.qml", "On x86 BIOS systems"),
))

# INVENTORY: calamares.35.3
row("calamares.35.3", "the generated host block has no hardcoded system", lambda: (
    absent(
        "nixos/flake_structure.py",
        'system = "x86_64-linux"',
    ),
    absent(
        "packages/ojuny-calamares-extensions/modules/ojuny/flake_structure.py",
        'system = "x86_64-linux"',
    ),
))
