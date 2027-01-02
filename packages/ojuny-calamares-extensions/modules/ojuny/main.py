import configparser
import json
import os
import re
import select
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import quote, urlparse, urlsplit, urlunsplit

import libcalamares

sys.path.insert(0, str(Path(__file__).resolve().parent))

import flake_structure
import home_layout
from install_guard import (
    GuardFailure,
    ResourceGuard,
    build_limits,
    estimate_install_bytes,
    signal_tree,
)
from install_progress import (
    InstallProgress,
    filter_store_paths,
    measure_closure,
    measure_realized_items,
)


def pretty_name():
    return "Installing Ojuny"


status = pretty_name()

INSTALL_LOG = "/tmp/ojuny-install.log"
START_TIME = time.monotonic()
TARGET_ROOT = None
TARGET_USER = None
TEMPLATE_SOURCE = None
TEMPLATE_REVISION = None
FLAKE_REVISION = None
LOG_SAVED = False
HOME_MOUNT = None

PROGRESS_COPY_START = 0.20
PROGRESS_COPY_END = 0.45
PROGRESS_ITEMS_START = 0.45
PROGRESS_BUILD_END = 0.93
PROGRESS_ITEMS_END = 0.95

ESP_PARTTYPE = "c12a7328-f81f-11d2-ba4b-00a0c93ec93b"
XBOOTLDR_PARTTYPE = "bc13c2ff-59e6-4262-a352-b275fd6f7172"



def pretty_status_message():
    return status


def append_log(message):
    elapsed = time.monotonic() - START_TIME
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S")
    try:
        with open(INSTALL_LOG, "a") as handle:
            handle.write("{stamp} +{elapsed:.3f}s {message}\n".format(
                stamp=stamp, elapsed=elapsed, message=message
            ))
    except OSError:
        pass


def phase(message):
    append_log("PHASE " + message)
    libcalamares.utils.debug("Ojuny: " + message)


def set_status(label, fraction):
    global status
    status = label
    libcalamares.job.setprogress(fraction)


def note_step(label, fraction):
    global status
    status = label
    append_log("STEP " + label)
    libcalamares.utils.debug("Ojuny: " + label)
    libcalamares.job.setprogress(fraction)


def run_step(label, fraction, action):
    note_step(label, fraction)
    started = time.monotonic()
    result = action()
    append_log("{} finished in {:.1f}s".format(label, time.monotonic() - started))
    return result


def write_install_report():
    try:
        import collect_install_report
    except ImportError:
        return
    try:
        report = collect_install_report.collect(
            Path("/"),
            TEMPLATE_SOURCE,
            TEMPLATE_REVISION,
            "calamares",
            flake_revision=FLAKE_REVISION,
        )
        with open("/tmp/ojuny-install-report.json", "w") as handle:
            json.dump(report, handle, indent=2)
    except Exception as error:
        libcalamares.utils.warning(
            "could not collect the install report: {}".format(error)
        )


def git_revision(path):
    if not path or not os.path.isdir(os.path.join(path, ".git")):
        return None
    try:
        return run_command_output(
            [
                cmd("git"),
                "-c",
                "safe.directory={}".format(path),
                "-C",
                path,
                "rev-parse",
                "HEAD",
            ]
        ).strip() or None
    except Exception:
        return None


def template_revision_file():
    try:
        return Path("/etc/ojuny/template-revision").read_text().strip() or None
    except OSError:
        return None


def capture_template_identity(source, checkout):
    global TEMPLATE_SOURCE, TEMPLATE_REVISION
    TEMPLATE_SOURCE = source
    TEMPLATE_REVISION = git_revision(checkout) or template_revision_file()


def sanitize_template_source(url):
    parts = urlsplit(url)
    host = parts.hostname or ""
    if parts.port:
        host = "{}:{}".format(host, parts.port)
    return urlunsplit((parts.scheme, host, parts.path, "", ""))


def save_install_log():
    global LOG_SAVED
    if LOG_SAVED or not TARGET_ROOT or not TARGET_USER:
        return
    home = os.path.join(TARGET_ROOT, "home", TARGET_USER)
    if not os.path.isdir(home):
        return
    target = os.path.join(home, "ojuny-install.log")
    try:
        if os.path.exists("/var/log/calamares.log"):
            with open("/var/log/calamares.log") as source, open(INSTALL_LOG, "a") as dest:
                dest.write("\n## Calamares log\n")
                shutil.copyfileobj(source, dest)
        run_command([cmd("pkexec"), cmd("install"), "-m", "0644", INSTALL_LOG, target])
        run_command([cmd("pkexec"), cmd("chown"), "1000:100", target])
        report = "/tmp/ojuny-install-report.json"
        if os.path.exists(report):
            target_report = os.path.join(home, "install-report.json")
            run_command([cmd("pkexec"), cmd("install"), "-m", "0644", report, target_report])
            run_command([cmd("pkexec"), cmd("chown"), "1000:100", target_report])
        LOG_SAVED = True
    except Exception as error:
        libcalamares.utils.warning(
            "could not save the install log to {}: {}".format(target, error)
        )


def run_command(cmd, input=None):
    result = subprocess.run(
        cmd,
        input=input,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(
            "command failed ({code}): {cmd}\n{output}".format(
                code=result.returncode,
                cmd=" ".join(cmd),
                output=result.stdout,
            )
        )
    return result.stdout


def run_command_output(cmd, input=None):
    result = subprocess.run(
        cmd,
        input=input,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(
            "command failed ({code}): {cmd}\n{output}".format(
                code=result.returncode,
                cmd=" ".join(cmd),
                output=(result.stdout or "") + (result.stderr or ""),
            )
        )
    return result.stdout


def stream_with_progress(command, progress, start, end, label, guard=None):
    global status

    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        bufsize=0,
    )
    output = []
    cursor = 0
    last_heartbeat = time.monotonic()
    fd = process.stdout.fileno()

    if guard is not None:
        guard.start(process.pid)

    def set_progress():
        libcalamares.job.setprogress(start + progress.fraction * (end - start))

    def terminate():
        for sig in (signal.SIGTERM, signal.SIGKILL):
            signal_tree(process.pid, sig)
            try:
                process.wait(timeout=20)
                return
            except subprocess.TimeoutExpired:
                continue

    def abort(reason):
        terminate()
        tail = "\n".join(output[-40:])
        append_log("{}: {}".format(label, reason))
        message = "Ojuny install stopped: {}".format(reason)
        if tail:
            message += "\n\nLast output:\n{}".format(tail)
        raise GuardFailure(message)

    def heartbeat():
        global status
        nonlocal cursor
        text, cursor = progress.status_text(cursor)
        status = text
        set_progress()
        if guard is not None:
            reason = guard.check()
            if reason:
                abort(reason)

    def handle_line(line):
        if guard is not None:
            guard.note_activity()
        was_json = progress.handle(line)
        if not was_json:
            text = line.strip()
            if text:
                output.append(text)
                progress.note_build(text)
                libcalamares.utils.debug("{}: {}".format(label, text))
                append_log("{}: {}".format(label, text))

        for log_line in progress.log_messages:
            output.append(log_line)
            libcalamares.utils.debug("{}: {}".format(label, log_line))
            append_log("{}: {}".format(label, log_line))
        progress.log_messages.clear()

        if len(output) > 400:
            del output[:-400]
        set_progress()

    buffer = b""
    while True:
        now = time.monotonic()
        if now - last_heartbeat >= 5:
            heartbeat()
            last_heartbeat = now

        timeout = max(0.0, 5 - (time.monotonic() - last_heartbeat))
        ready, _, _ = select.select([fd], [], [], timeout)
        if ready:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            buffer += chunk
            while b"\n" in buffer:
                raw, buffer = buffer.split(b"\n", 1)
                handle_line(raw.decode("utf-8", "replace"))

        now = time.monotonic()
        if now - last_heartbeat >= 5:
            heartbeat()
            last_heartbeat = now

    if buffer.strip():
        handle_line(buffer.decode("utf-8", "replace"))

    exit_code = process.wait()
    return exit_code, output


def cmd(name):
    path = shutil.which(name)
    if path is None:
        raise RuntimeError("required command not found: {name}".format(name=name))
    return path


def write_file(path, content):
    run_command([cmd("pkexec"), cmd("tee"), path], input=content)


def nix_string(value):
    text = str(value).replace("${", "''${")
    return json.dumps(text, ensure_ascii=False)


def unobscure(value):
    if not isinstance(value, str):
        return ""
    return "".join(
        chr(0x1001F - ord(char)) if ord(char) > 0x21 else char
        for char in value
    )


def installer_substituters():
    local = "local?root=/"
    if os.path.exists("/etc/ojuny/offline"):
        return local
    if os.path.exists("/etc/ojuny/discovery"):
        cache = os.environ.get("NCD_ADDR", "http://127.0.0.1:5055")
        return "{} {}".format(local, cache)
    return "{} https://cache.nixos.org/".format(local)


TARGET_PROFILE_BIN = "/nix/var/nix/profiles/system/sw/bin"


def nixos_install_path():
    """PATH with the target profile visible inside the nixos-install chroot."""
    parts = [part for part in os.environ.get("PATH", "").split(":") if part]
    if TARGET_PROFILE_BIN not in parts:
        parts.append(TARGET_PROFILE_BIN)
    return ":".join(parts)


def proxy_env(scratch=None, extra=None):
    result = []
    for name in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY"):
        value = os.environ.get(name)
        if value:
            result.append("{name}={value}".format(name=name, value=value))
    if scratch:
        result.append("TMPDIR={}".format(scratch))
        result.append("XDG_CACHE_HOME={}".format(os.path.join(scratch, "cache")))
        result.append("XDG_STATE_HOME={}".format(os.path.join(scratch, "state")))
    if extra:
        result.extend(extra)
    if result:
        result.insert(0, cmd("env"))
    return result


def hash_password(password, mkpasswd):
    if not password:
        return "!"

    if not mkpasswd:
        raise RuntimeError("mkpasswd not found in the live environment")

    for method in ("yescrypt", "sha-512"):
        result = subprocess.run(
            [mkpasswd, "-m", method, "--", password],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip()

    raise RuntimeError("mkpasswd failed: {error}".format(error=result.stderr.strip()))


def state_version():
    try:
        with open("/etc/os-release") as handle:
            for line in handle:
                if line.startswith("VERSION_ID="):
                    value = line.split("=", 1)[1].strip().strip('"')
                    match = re.match(r"(\d+\.\d+)", value)
                    if match is not None:
                        return match.group(1)
    except OSError:
        pass

    for command in ("/run/current-system/sw/bin/nixos-version", "nixos-version"):
        try:
            output = subprocess.check_output([command], text=True).strip()
        except OSError:
            continue
        match = re.match(r"(\d+\.\d+)", output)
        if match is not None:
            return match.group(1)

    raise RuntimeError("could not determine the NixOS release")


def boot_device():
    loader = libcalamares.globalstorage.value("bootLoader")
    if not loader:
        return "nodev"
    return loader.get("installPath", "nodev")


def root_disk_from_partitions(partitions):
    for partition in partitions:
        if partition.get("mountPoint") != "/":
            continue
        device = partition.get("device")
        if not device:
            continue
        try:
            parent = run_command_output(
                [cmd("lsblk"), "-ndo", "PKNAME", device]
            ).strip()
        except Exception:
            parent = ""
        if parent:
            if not parent.startswith("/dev/"):
                parent = "/dev/" + parent
            return os.path.realpath(parent)
        return os.path.realpath(device)
    device = boot_device()
    if device and device != "nodev":
        return os.path.realpath(device)
    return None


def home_selection():
    storage = libcalamares.globalstorage
    return {
        "mode": storage.value("ojuny_home_mode") or home_layout.MODE_NONE,
        "disk": storage.value("ojuny_home_device") or "",
        "partition": storage.value("ojuny_home_partition") or "",
        "filesystem": storage.value("ojuny_home_filesystem") or "ext4",
        "encrypt": bool(storage.value("ojuny_home_encrypt")),
        "passphrase": storage.value("ojuny_home_passphrase") or "",
    }


def root_luks_passphrase(partitions):
    for part in partitions:
        if part.get("mountPoint") == "/" and part.get("fsName") in ("luks", "luks2"):
            return part.get("luksPassphrase") or ""
    return ""


def home_runner(command, input_text=None):
    command = list(command)
    command[0] = cmd(command[0])
    return run_command([cmd("pkexec")] + command, input=input_text)


def prepare_home(root, username, partitions):
    selection = home_selection()
    mode = home_layout.normalize_mode(selection["mode"])
    if mode == home_layout.MODE_NONE:
        return None
    if libcalamares.globalstorage.value("reuseHome"):
        raise RuntimeError(
            "the partition page is already reusing an existing /home partition"
        )
    for partition in partitions:
        if partition.get("mountPoint") == "/home":
            raise RuntimeError(
                "the partition page already mounts a /home filesystem; "
                "turn off the separate home drive or remove that mount"
            )
    root_disk = root_disk_from_partitions(partitions)
    append_log(
        "home layout: {}".format(
            home_layout.describe(selection, encrypt=selection["encrypt"])
        )
    )
    mount = home_layout.prepare(
        selection,
        root,
        home_runner,
        username,
        root_disk=root_disk,
        encrypt=selection["encrypt"],
        passphrase=selection["passphrase"],
        root_passphrase=root_luks_passphrase(partitions),
    )
    if mount and mount.get("encrypted"):
        append_log(
            "home key source: {}{}".format(
                mount.get("key_source", "none"),
                " (root key added)" if mount.get("root_key_added") else "",
            )
        )
    home_layout.normalize_home(root, username, home_runner)
    return mount


def root_is_btrfs(hardware):
    return re.search(
        r'fileSystems\."/"\s*=\s*\{[^}]*fsType\s*=\s*"btrfs"',
        hardware,
        re.DOTALL,
    ) is not None


def normalized_firmware(firmware_type):
    if install_system() == "x86_64-linux":
        return firmware_type
    if firmware_type not in (None, "", "efi"):
        raise RuntimeError(
            "BIOS firmware is not supported on {}; boot the installer with UEFI firmware".format(
                install_system()
            )
        )
    return "efi"


def bootloader_module(firmware_type, device, extra_lines, btrfs_root):
    firmware_type = normalized_firmware(firmware_type)
    lines = []
    if firmware_type == "efi":
        lines += [
            "boot.loader.systemd-boot.enable = true;",
            "boot.loader.efi.canTouchEfiVariables = true;",
        ]
    elif device and device != "nodev":
        lines += [
            "boot.loader.grub.enable = true;",
            "boot.loader.grub.device = {device};".format(device=nix_string(device)),
            "boot.loader.grub.useOSProber = true;",
        ]
        if btrfs_root:
            lines.append('boot.loader.grub.fsIdentifier = "provided";')
    else:
        lines.append("boot.loader.grub.enable = false;")

    lines += extra_lines
    return "\n".join("    " + line if line else line for line in lines)


def hardware_module(hardware, firmware_type, device, extra_lines):
    indented = "\n".join(
        "    " + line if line else line for line in hardware.splitlines()
    )
    return """# Generated by the Ojuny installer. Do not edit by hand.
{{ self, inputs, ... }}: {{

  flake.modules.nixos.system-hardware =
{hardware}
  ;

  flake.modules.nixos.system-bootloader = {{ pkgs, ... }}: {{
{bootloader}
  }};

}}
""".format(
        hardware=indented,
        bootloader=bootloader_module(
            firmware_type, device, extra_lines, root_is_btrfs(hardware)
        ),
    )


def uses_home_manager(clone):
    try:
        with open(os.path.join(clone, "flake.nix")) as handle:
            return "home-manager" in handle.read()
    except OSError:
        return False


def detect_shell(clone, fallback="bash"):
    paths = flake_structure.find_modules(clone, "users")
    if not paths:
        return fallback
    try:
        with open(paths[0]) as handle:
            text = handle.read()
    except OSError:
        return fallback
    match = re.search(r"shell\s*=\s*pkgs\.([A-Za-z0-9_-]+)\s*;", text)
    if not match:
        return "bash"
    shell = match.group(1)
    if shell in ("bash", "bash-interactive"):
        return "bash"
    return shell


def user_module(username, fullname, hashed_password, shell, version, home_manager):
    home_import = (
        " inputs.home-manager.nixosModules.home-manager" if home_manager else ""
    )
    ssh_test_import = (
        " self.modules.nixos.system-ssh-test" if username == "den" else ""
    )
    home_option = " homeManager = true;" if home_manager else ""
    shell_line = (
        "          shell = pkgs.{};".format(shell)
        if shell and shell != "bash"
        else ""
    )
    home_block = (
        """
      home-manager.users = {{
        {username} = {{
          home.stateVersion = "{version}";
        }};
      }};""".format(username=username, version=version)
        if home_manager
        else ""
    )
    return """/* @menu
   displayname = "Users";
   icon = "avatar-default-symbolic";
   order = 10;
   description = "User Accounts";
   category = "01-Users";
*/

{{ self, inputs, ... }}: {{

  flake.modules.nixos.users = {{ pkgs, ... }}: {{

    imports = [{home_import}{ssh_test_import} ];

    config = {{
      /* @option widget = "users"; label = "Accounts";{home_option} */
      users.users = {{
        {username} = {{
          isNormalUser = true;
          uid = 1000;
          description = {fullname};
          extraGroups = [ "networkmanager" "wheel" "video" "input" ];
          hashedPassword = {hashed_password};
          openssh.authorizedKeys.keys = [ ];
{shell_line}
        }};
      }};
      ojuny.primaryUser = "{username}";
{home_block}
    }};

  }};

}}
""".format(
        username=username,
        fullname=nix_string(fullname),
        hashed_password=nix_string(hashed_password),
        shell_line=shell_line,
        version=version,
        home_import=home_import,
        ssh_test_import=ssh_test_import,
        home_option=home_option,
        home_block=home_block,
    )


def filesystem_device(hardware_config, mount_point):
    match = re.search(
        r'fileSystems\."{}"[^}}]*device\s*=\s*"([^"]+)"'.format(
            re.escape(mount_point)
        ),
        hardware_config,
        re.DOTALL,
    )
    return match.group(1) if match else None


def fix_btrfs_subvolumes(hardware_config, partitions):
    root_is_btrfs = any(
        part.get("mountPoint") == "/" and part.get("fs") == "btrfs"
        for part in partitions
    )
    if not root_is_btrfs:
        return hardware_config

    root_device = filesystem_device(hardware_config, "/")
    home_device = filesystem_device(hardware_config, "/home")
    for mount_point, subvolume in {"/home": "home", "/nix": "nix"}.items():
        if (
            mount_point == "/home"
            and root_device
            and home_device
            and root_device != home_device
        ):
            continue
        pattern = r'(fileSystems\."{}"[^}}]*"subvol=)[^"]*"'.format(
            re.escape(mount_point)
        )
        hardware_config = re.sub(
            pattern,
            '\\g<1>{subvolume}"'.format(subvolume=subvolume),
            hardware_config,
            flags=re.DOTALL,
        )
    return hardware_config


def read_kernel_latest():
    try:
        parser = configparser.ConfigParser()
        parser.read("/etc/nixos-generate-config.conf")
        return parser["Defaults"]["Kernel"] == "latest"
    except Exception:
        return False


def partition_type(device):
    if not device:
        return ""
    try:
        return run_command_output([cmd("lsblk"), "-no", "PARTTYPE", device]).strip()
    except Exception:
        return ""


def boot_mount_lines(partitions):
    mounts = {
        part.get("mountPoint"): part
        for part in partitions
        if part.get("mountPoint")
    }
    if mounts.get("/efi") is None or mounts.get("/boot") is None:
        return []
    if partition_type(mounts["/boot"].get("device")) != XBOOTLDR_PARTTYPE:
        return []
    return [
        'boot.loader.efi.efiSysMountPoint = "/efi";',
        'boot.loader.systemd-boot.xbootldrMountPoint = "/boot";',
    ]


def multiboot_needed(partitions):
    claimed = set()
    for part in partitions:
        device = part.get("device")
        if not device:
            continue
        if part.get("mountPoint") in ("/boot", "/boot/efi", "/efi"):
            claimed.add(os.path.realpath(device))
            continue
        if part.get("claimed") is True and part.get("fsName") in (
            "fat16",
            "fat32",
            "vfat",
        ):
            claimed.add(os.path.realpath(device))

    try:
        report = json.loads(
            run_command_output(
                [
                    cmd("lsblk"),
                    "--tree",
                    "-J",
                    "-o",
                    "NAME,PATH,TYPE,RM,TRAN,PARTTYPE,MOUNTPOINT,PKNAME",
                ]
            )
        )
    except Exception:
        return False

    nodes = report.get("blockdevices") or []
    disks = [node for node in nodes if node.get("type") == "disk"]

    def scan(node):
        yield node
        for child in node.get("children") or []:
            yield from scan(child)

    def is_esp(node):
        return (node.get("parttype") or "").lower() == ESP_PARTTYPE

    def unclaimed_esp(node):
        child_path = os.path.realpath(node.get("path") or "")
        return bool(child_path) and child_path not in claimed

    for disk in disks:
        if disk.get("rm") or (disk.get("tran") or "").lower() == "usb":
            continue
        disk_path = disk.get("path") or ""
        disk_name = disk_path.rsplit("/", 1)[-1]
        for node in scan(disk):
            if node.get("type") == "part" and is_esp(node) and unclaimed_esp(node):
                return True
        for node in nodes:
            if node.get("type") != "part" or not is_esp(node):
                continue
            if (node.get("pkname") or "") != disk_name:
                continue
            if unclaimed_esp(node):
                return True
    return False


def enable_multiboot(clone):
    if flake_structure.ensure_multiboot(clone, interactive=False):
        return True
    libcalamares.utils.warning(
        "multiboot module is missing; detected other systems stay unregistered"
    )
    return False


def extra_boot_lines(root, partitions, firmware):
    lines = []
    if read_kernel_latest():
        lines.append("boot.kernelPackages = pkgs.linuxPackages_latest;")

    root_is_encrypted = any(
        part.get("mountPoint") == "/" and part.get("fsName") in ("luks", "luks2")
        for part in partitions
    )
    boot_part = next(
        (part for part in partitions if part.get("mountPoint") == "/boot"), None
    )
    boot_is_partition = boot_part is not None
    boot_is_encrypted = (
        boot_is_partition and boot_part.get("fsName") in ("luks", "luks2")
    )

    if firmware != "efi" and (
        (boot_is_partition and boot_is_encrypted)
        or (root_is_encrypted and not boot_is_partition)
    ):
        keyfile = os.path.join(root, "boot", "crypto_keyfile.bin")
        run_command([cmd("pkexec"), cmd("mkdir"), "-p", os.path.dirname(keyfile)])
        run_command(
            [
                cmd("pkexec"),
                cmd("dd"),
                "bs=512",
                "count=4",
                "if=/dev/random",
                "of=" + keyfile,
                "iflag=fullblock",
            ]
        )
        run_command([cmd("pkexec"), cmd("chmod"), "600", keyfile])
        lines.append('boot.initrd.secrets."/boot/crypto_keyfile.bin" = null;')
        lines.append("boot.loader.grub.enableCryptodisk = true;")

        for part in partitions:
            if (
                part.get("luksMapperName")
                and part.get("device") is not None
                and (
                    part.get("claimed") is True
                    or part.get("fs") in ("linuxswap", "swap")
                )
            ):
                mapper = part.get("luksMapperName")
                lines.append(
                    'boot.initrd.luks.devices."{}".keyFile = "/boot/crypto_keyfile.bin";'.format(
                        mapper
                    )
                )
                passphrase = part.get("luksPassphrase")
                run_command(
                    [
                        cmd("pkexec"),
                        cmd("cryptsetup"),
                        "luksConvertKey",
                        "--hash",
                        "sha256",
                        "--pbkdf",
                        "pbkdf2",
                        part["device"],
                    ],
                    input=passphrase,
                )
                run_command(
                    [
                        cmd("pkexec"),
                        cmd("cryptsetup"),
                        "luksAddKey",
                        "--hash",
                        "sha256",
                        "--pbkdf",
                        "pbkdf2",
                        part["device"],
                        keyfile,
                    ],
                    input=passphrase,
                )

    if firmware == "efi":
        lines += boot_mount_lines(partitions)

    return lines


def write_extra_file(lines):
    handle = tempfile.NamedTemporaryFile(
        mode="w", delete=False, prefix="ojuny-boot-"
    )
    try:
        handle.write("\n".join(lines) + "\n")
        handle.close()
        return handle.name
    except Exception:
        handle.close()
        raise


def configure_template(
    clone,
    runtime_clone,
    hostname,
    username,
    fullname,
    hashed_password,
    shell,
    version,
    hardware,
    firmware_type,
    device,
    extra_lines,
):
    global_storage = libcalamares.globalstorage

    region = global_storage.value("locationRegion")
    zone = global_storage.value("locationZone")
    locale_conf = global_storage.value("localeConf") or {}
    locale = (locale_conf.get("LANG") or "").split("/")[0]
    keymap = global_storage.value("keyboardVConsoleKeymap") or global_storage.value(
        "keyboardLayout"
    )

    flake_structure.ensure_configuration(
        clone,
        {
            "hostname": hostname,
            "state_version": version,
            "timezone": region + "/" + zone if region and zone else None,
            "locale": locale or None,
            "keymap": keymap.strip() if keymap else None,
            "repo_path": runtime_clone,
        },
        interactive=False,
        fallback_rel="modules/00-configuration.nix",
    )
    flake_structure.ensure_users(
        clone,
        user_module(
            username,
            fullname,
            hashed_password,
            shell,
            version,
            uses_home_manager(clone),
        ),
        interactive=False,
        fallback_rel="modules/00-user.nix",
    )
    if username == "den":
        source = os.path.join(clone, "modules/07-system", "_00-ssh-test.nix")
        target = os.path.join(clone, "modules/07-system", "00-ssh-test.nix")
        if os.path.exists(source) and not os.path.exists(target):
            os.rename(source, target)
    flake_structure.ensure_host(
        clone,
        hostname,
        runtime_clone,
        interactive=False,
        fallback_rel="modules/00-host.nix",
    )
    flake_structure.ensure_hardware(
        clone,
        hardware_module(hardware, firmware_type, device, extra_lines),
        interactive=False,
        fallback_rel="modules/00-hardware.nix",
    )
    imports = [
        name
        for name in (
            "system-configuration",
            "users",
            "system-hardware",
            "system-bootloader",
            "system-hardware-quirks",
        )
        if flake_structure.find_modules(clone, name)
    ]
    flake_structure.ensure_imports(
        clone,
        imports,
        interactive=False,
        fallback_rel="modules/00-imports.nix",
    )


def run_script(path, args):
    run_command([cmd("pkexec"), path] + args)


def clone_custom(url, token, branch, clone):
    git = cmd("git")
    if os.path.exists(clone):
        run_command([cmd("pkexec"), cmd("rm"), "-rf", clone])

    clone_args = ["clone"]
    if branch:
        clone_args += ["--branch", branch]
    clone_args += [url, clone]

    if token and url.startswith(("http://", "https://")):
        parsed = urlparse(url)
        host = parsed.hostname
        user = parsed.username or "x-access-token"
        if not host:
            raise RuntimeError("invalid repository URL: {url}".format(url=url))

        temp_dir = tempfile.mkdtemp(prefix="ojuny-git-")
        try:
            os.chmod(temp_dir, 0o700)
            credentials = os.path.join(temp_dir, "credentials")
            with open(credentials, "w") as handle:
                handle.write(
                    "https://{user}:{token}@{host}\n".format(
                        user=user, token=quote(token, safe=""), host=host
                    )
                )
            os.chmod(credentials, 0o600)
            run_command(
                [
                    cmd("pkexec"),
                    git,
                    "-c",
                    "credential.helper=store --file={path}".format(path=credentials),
                ]
                + clone_args
            )
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)
    else:
        run_command([cmd("pkexec"), git] + clone_args)


def chown_tree(path):
    run_command(
        [
            cmd("pkexec"),
            cmd("chown"),
            "-R",
            "{}:{}".format(os.getuid(), os.getgid()),
            path,
        ]
    )


def install_system():
    return "{}-linux".format(os.uname().machine)


def flake_app_program(clone, name):
    try:
        return run_command_output(
            [
                cmd("nix"),
                "--extra-experimental-features",
                "nix-command flakes",
                "eval",
                "--raw",
                "{}#apps.{}.{}.program".format(clone, install_system(), name),
            ]
        ).strip()
    except RuntimeError:
        return ""


def run_flake_app(clone, name, args):
    run_command(
        [
            cmd("pkexec"),
            cmd("nix"),
            "--extra-experimental-features",
            "nix-command flakes",
            "run",
            "{}#{}".format(clone, name),
            "--",
        ]
        + args
    )


def write_credentials(cred_path, url, token):
    parsed = urlparse(url)
    host = parsed.hostname
    if not host:
        raise RuntimeError("invalid git URL: {url}".format(url=url))
    user = parsed.username or "x-access-token"
    write_file(
        cred_path,
        "https://{user}:{token}@{host}\n".format(
            user=user, token=quote(token, safe=""), host=host
        ),
    )
    run_command([cmd("pkexec"), cmd("chmod"), "600", cred_path])


def chroot_git(root, runtime_clone, username, origin_url, token):
    repo = shlex.quote(runtime_clone)
    commands = [
        "git -C {repo} init -q".format(repo=repo),
        "git -C {repo} add -A".format(repo=repo),
        "git -C {repo} -c user.name='Ojuny Installer' -c user.email='installer@ojuny.local' commit -qm 'Initial Ojuny configuration'".format(
            repo=repo
        ),
    ]

    if origin_url:
        commands.append(
            "git -C {repo} remote remove origin 2>/dev/null || true".format(repo=repo)
        )
        commands.append(
            "git -C {repo} remote add origin {url}".format(
                repo=repo, url=shlex.quote(origin_url)
            )
        )

    if token and origin_url and origin_url.startswith(("http://", "https://")):
        commands.append(
            "git -C {repo} config credential.helper {helper}".format(
                repo=repo,
                helper=shlex.quote(
                    "store --file=/home/{username}/.git-credentials".format(
                        username=username
                    )
                ),
            )
        )

    run_command(
        [
            cmd("pkexec"),
            cmd("nixos-enter"),
            "--root",
            root,
            "-c",
            " && ".join(commands),
        ]
    )


def set_credential_helper(root, runtime_clone, username):
    run_command(
        [
            cmd("pkexec"),
            cmd("nixos-enter"),
            "--root",
            root,
            "-c",
            "git -C {repo} config credential.helper {helper}".format(
                repo=shlex.quote(runtime_clone),
                helper=shlex.quote(
                    "store --file=/home/{username}/.git-credentials".format(
                        username=username
                    )
                ),
            ),
        ]
    )


def hardware_command_output(command, privileged=False):
    argv = ([cmd("pkexec")] if privileged else []) + list(command)
    result = subprocess.run(
        argv,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    if result.returncode != 0:
        return ""
    return result.stdout.strip()


def hardware_device_uuid(device):
    if not device or device.startswith("none"):
        return ""
    source = device.split("[", 1)[0]
    return hardware_command_output(
        [cmd("blkid"), "-c", "/dev/null", "-s", "UUID", "-o", "value", source],
        privileged=True,
    )


def normalize_hardware(hardware, target_root):
    if not target_root or os.path.abspath(target_root) == "/":
        return hardware
    for mount in re.findall(r'fileSystems\."([^"]+)"\s*=\s*\{', hardware):
        mount_path = target_root if mount == "/" else os.path.join(target_root, mount.lstrip("/"))
        source = hardware_command_output(
            [cmd("findmnt"), "-n", "-o", "SOURCE", "--target", mount_path]
        )
        uuid = hardware_device_uuid(source)
        if not uuid:
            continue
        pattern = r'(fileSystems\."' + re.escape(mount) + r'"\s*=\s*\{[^}]*?device\s*=\s*")[^"]+(")'
        hardware = re.sub(
            pattern,
            lambda match: match.group(1) + "/dev/disk/by-uuid/" + uuid + match.group(2),
            hardware,
            count=1,
            flags=re.DOTALL,
        )

    swaps = []
    try:
        with open("/proc/swaps", encoding="utf-8") as handle:
            next(handle, None)
            for line in handle:
                device = line.split()[0]
                if not device.startswith("/dev/") or device.startswith("/dev/zram"):
                    continue
                uuid = hardware_device_uuid(device)
                if uuid and uuid not in swaps:
                    swaps.append(uuid)
    except OSError:
        pass
    if swaps:
        swap_block = "  swapDevices = [\n" + "\n".join(
            '    {{ device = "/dev/disk/by-uuid/{}"; }}'.format(uuid) for uuid in swaps
        ) + "\n  ];"
        hardware = re.sub(
            r"  swapDevices\s*=\s*\[.*?\];",
            swap_block,
            hardware,
            count=1,
            flags=re.DOTALL,
        )
    return hardware


def generate_hardware(root):
    run_command([cmd("pkexec"), cmd("nixos-generate-config"), "--root", root])
    hardware_path = os.path.join(root, "etc/nixos/hardware-configuration.nix")
    with open(hardware_path) as handle:
        hardware = normalize_hardware(
            fix_btrfs_subvolumes(
                handle.read(), libcalamares.globalstorage.value("partitions") or []
            ),
            root,
        )
    run_command(
        [cmd("pkexec"), cmd("rm"), "-f", os.path.join(root, "etc/nixos/configuration.nix")]
    )
    run_command([cmd("pkexec"), cmd("rm"), "-f", hardware_path])
    return hardware


def generate_facter(staging):
    report = run_command([cmd("nixos-facter")])
    flake_structure.ensure_facter(
        staging,
        report,
        interactive=False,
        fallback_rel="modules/facter.json",
    )


LUKS_DEVICE_LINE = re.compile(r'boot\.initrd\.luks\.devices\."([^"]+)"\.device\s*=')


def open_crypt_devices():
    report = json.loads(run_command_output([cmd("lsblk"), "-J", "-o", "NAME,TYPE,UUID,PKNAME"]))
    devices = {}

    def walk(node, parent_uuid=None):
        if node.get("type") == "crypt":
            name = node.get("name")
            pkname = node.get("pkname") or ""
            direct = (
                hardware_command_output(
                    [cmd("blkid"), "-c", "/dev/null", "-s", "UUID", "-o", "value", "/dev/" + pkname],
                    privileged=True,
                )
                if pkname
                else ""
            )
            uuid = direct or parent_uuid or node.get("uuid")
            if name and uuid:
                devices[name] = uuid
        for child in node.get("children") or []:
            walk(child, node.get("uuid") or parent_uuid)

    for node in report.get("blockdevices", []):
        walk(node)
    return devices


def sanitize_hardware_module(staging):
    candidates = flake_structure.find_modules(staging, "system-hardware") or flake_structure.find_modules(
        staging, "system-bootloader"
    )
    path = str(candidates[0]) if candidates else os.path.join(
        staging, "modules/00-hardware.nix"
    )
    if not os.path.exists(path):
        return
    with open(path) as handle:
        lines = [
            line
            for line in handle.read().splitlines()
            if "hardware.facter.reportPath" not in line
        ]

    crypt = open_crypt_devices()

    existing = {}
    kept = []
    for line in lines:
        match = LUKS_DEVICE_LINE.search(line)
        if match:
            existing.setdefault(match.group(1), line.strip())
            continue
        kept.append(line)

    referenced = set(re.findall(r"/dev/mapper/([A-Za-z0-9_.+-]+)", "\n".join(kept)))
    for part in libcalamares.globalstorage.value("partitions") or []:
        if (
            part.get("fs") == "linuxswap"
            and part.get("claimed")
            and part.get("luksMapperName")
        ):
            referenced.add(part["luksMapperName"])

    insert_at = len(kept)
    for index in range(len(kept) - 1, -1, -1):
        if kept[index].strip() == "};":
            insert_at = index
            break

    for name in sorted(referenced):
        if name in crypt:
            line = '    boot.initrd.luks.devices."{}".device = "/dev/disk/by-uuid/{}";'.format(
                name, crypt[name]
            )
        elif name in existing:
            line = existing[name]
        else:
            continue
        kept.insert(insert_at, line)
        insert_at += 1

    write_file(path, "\n".join(kept) + "\n")


def ensure_hardware_imports(staging):
    imports = [
        name
        for name in (
            "system-configuration",
            "users",
            "system-hardware",
            "system-bootloader",
            "system-hardware-quirks",
        )
        if flake_structure.find_modules(staging, name)
    ]
    flake_structure.ensure_imports(
        staging,
        imports,
        interactive=False,
        fallback_rel="modules/00-imports.nix",
    )


def hardware_script_args(clone, root, firmware, device, extra_file):
    args = ["--root", clone, "--target-root", root]
    if firmware:
        args += ["--firmware", firmware]
    if device and device != "nodev":
        args += ["--boot-device", device]
    if extra_file:
        args += ["--extra-boot-config", extra_file]
    return args


def seed_home(clone, home, runtime_clone, username, hostname, shell):
    if not flake_app_program(clone, "seed-home"):
        return False
    append_log("running the template seed-home application")
    run_flake_app(
        clone,
        "seed-home",
        [
            "--home",
            home,
            "--flake-path",
            runtime_clone,
            "--username",
            username,
            "--hostname",
            hostname,
            "--shell",
            shell or "bash",
        ],
    )
    return True


def prebuild_paths():
    name = "/etc/ojuny/prebuild-paths"
    if not os.path.exists(name):
        return []
    with open(name) as handle:
        return [line.strip() for line in handle if line.strip()]


def read_paths(name):
    if not os.path.exists(name):
        return []
    with open(name) as handle:
        return [line.strip() for line in handle if line.strip()]


def preload_paths():
    return read_paths("/etc/ojuny/flake-inputs") + read_paths(
        "/etc/ojuny/target-toplevels"
    )


def bootorder_invocation(command, env_vars, custom):
    if not custom:
        return command
    return (
        [command[0], cmd("env")]
        + ["{}={}".format(key, value) for key, value in env_vars.items()]
        + command[1:]
    )


def target_closure_paths(path):
    return [
        line.strip()
        for line in run_command_output([cmd("nix-store"), "-qR", path]).splitlines()
        if line.strip()
    ]


def preload_store_paths(root, paths, progress, start, end):
    if not paths:
        return

    libcalamares.utils.debug(
        "Ojuny: copying {} store paths to the target store".format(len(paths))
    )
    command = [
        cmd("pkexec"),
        cmd("nix"),
        "--extra-experimental-features",
        "nix-command",
        "--log-format",
        "internal-json",
        "copy",
        "--no-check-sigs",
        "--to",
        root,
    ] + paths
    exit_code, output = stream_with_progress(
        command, progress, start, end, "nix copy"
    )
    if exit_code != 0:
        raise RuntimeError("nix copy failed:\n{}".format("\n".join(output)))


def rewrite_offline_inputs(staging):
    mapping_path = "/etc/ojuny/flake-input-paths"
    lock_path = os.path.join(staging, "flake.lock")
    flake_path = os.path.join(staging, "flake.nix")
    if not os.path.exists(mapping_path) or not os.path.exists(lock_path):
        return None
    with open(mapping_path) as handle:
        mapping = json.load(handle)
    if not mapping:
        return None
    with open(lock_path) as handle:
        original_lock = handle.read()
    lock = json.loads(original_lock)
    original_flake = None
    flake_text = None
    if os.path.exists(flake_path):
        with open(flake_path) as handle:
            flake_text = handle.read()
        original_flake = flake_text
    for name, path in mapping.items():
        node = lock.get("nodes", {}).get(name)
        if node is None or "locked" not in node:
            continue
        nar_hash = run_command_output(
            [
                cmd("nix"),
                "--extra-experimental-features",
                "nix-command",
                "hash",
                "path",
                "--sri",
                path,
            ]
        ).strip()
        node["locked"] = {"type": "path", "path": path, "narHash": nar_hash}
        node["original"] = {"type": "path", "path": path}
        if flake_text is not None:
            pattern = (
                r"(?s)(\b"
                + re.escape(name)
                + r"\s*=\s*\{.*?url\s*=\s*\")[^\"]*(\")"
            )
            flake_text = re.sub(
                pattern,
                r"\1path:{}\2".format(path),
                flake_text,
                count=1,
            )
    write_file(lock_path, json.dumps(lock, indent=2) + "\n")
    if flake_text is not None:
        write_file(flake_path, flake_text)
    libcalamares.utils.debug(
        "Ojuny: rewrote {} flake inputs for offline evaluation".format(len(mapping))
    )
    return lock_path, original_lock, flake_path, original_flake


def restore_offline_inputs(rewrite):
    if rewrite is None:
        return
    lock_path, original_lock, flake_path, original_flake = rewrite
    write_file(lock_path, original_lock)
    if flake_path is not None and original_flake is not None:
        write_file(flake_path, original_flake)


def reject_reused_windows_esp(root):
    for mount in ("boot", "efi", "boot/efi"):
        marker = os.path.join(root, mount, "EFI/Microsoft/Boot/bootmgfw.efi")
        if os.path.exists(marker):
            raise RuntimeError(
                "The install is using the Windows EFI system partition as the Ojuny "
                "boot partition. Create a separate 4 GiB Ojuny ESP in the replaced "
                "partition or free space and leave the Windows ESP, Microsoft reserved "
                "partition and recovery partition unassigned. This keeps the Ojuny "
                "bootloader and recovery entry independent of Windows updates."
            )


def install():
    global TARGET_ROOT, TARGET_USER, START_TIME, LOG_SAVED, status, HOME_MOUNT
    HOME_MOUNT = None
    global_storage = libcalamares.globalstorage
    job_configuration = libcalamares.job.configuration

    START_TIME = time.monotonic()
    LOG_SAVED = False
    try:
        open(INSTALL_LOG, "w").close()
    except OSError:
        pass
    append_log("Ojuny installer")
    append_log("started={}".format(time.strftime("%Y-%m-%d %H:%M:%S")))

    root = global_storage.value("rootMountPoint")
    if not root or not os.path.isdir(root):
        raise RuntimeError("invalid rootMountPoint: {root}".format(root=root))

    efi_mount = global_storage.value("efiSystemPartition") or "/boot"
    boot_mount = os.path.join(root, efi_mount.lstrip("/"))

    template_path = job_configuration.get("templatePath")
    if not template_path or not os.path.isdir(template_path):
        raise RuntimeError("template not found: {path}".format(path=template_path))

    prepare_repo = job_configuration.get("prepareRepo") or None
    regenerate_hardware = job_configuration.get("regenerateHardware") or None
    bootorder = job_configuration.get("bootorder") or None

    required = [
        "pkexec",
        "tee",
        "install",
        "rm",
        "cp",
        "chmod",
        "chown",
        "mkdir",
        "dd",
        "cryptsetup",
        "nixos-generate-config",
        "nixos-install",
        "nixos-enter",
        "nix",
        "nix-store",
        "git",
        "env",
        "blkid",
        "findmnt",
        "lsblk",
        "mount",
        "umount",
        "mv",
        "sgdisk",
        "partprobe",
        "udevadm",
        "mkfs.ext4",
        "mkfs.btrfs",
        "mkfs.xfs",
        "mkfs.f2fs",
    ]
    missing = [name for name in required if shutil.which(name) is None]
    if missing:
        raise RuntimeError(
            "missing required commands: {commands}".format(commands=", ".join(missing))
        )

    for label, path in (
        ("prepare-repo", prepare_repo),
        ("regenerate-hardware", regenerate_hardware),
        ("bootorder", bootorder),
    ):
        if path and (not os.path.isfile(path) or not os.access(path, os.X_OK)):
            raise RuntimeError("{label} is not executable: {path}".format(label=label, path=path))

    mkpasswd_path = job_configuration.get("mkpasswd") or cmd("mkpasswd")
    if not os.path.exists(mkpasswd_path):
        raise RuntimeError("mkpasswd not found in the live environment")

    username = global_storage.value("username") or "user"
    fullname = global_storage.value("fullname") or username
    hostname = global_storage.value("hostname") or "ojuny"

    if not re.fullmatch(r"[a-z_][a-z0-9_-]*", username):
        raise RuntimeError("invalid username: {username}".format(username=username))
    if not re.fullmatch(r"[A-Za-z0-9]([A-Za-z0-9-]*[A-Za-z0-9])?", hostname):
        raise RuntimeError("invalid hostname: {hostname}".format(hostname=hostname))

    TARGET_ROOT = root
    TARGET_USER = username
    append_log("root={}".format(root))
    append_log("username={}".format(username))
    append_log("hostname={}".format(hostname))

    clone_relative = job_configuration.get("cloneRelativePath", "repos/nix-flake")
    home = os.path.join(root, "home", username)
    clone = os.path.join(home, clone_relative)
    runtime_clone = os.path.join("/home", username, clone_relative)
    scratch = os.path.join(root, "var/tmp/ojuny-install")
    run_command(
        [
            cmd("pkexec"),
            cmd("install"),
            "-d",
            "-m",
            "0700",
            "-o",
            str(os.getuid()),
            "-g",
            str(os.getgid()),
            scratch,
        ]
    )
    staging = tempfile.mkdtemp(prefix="ojuny-flake-", dir=scratch)

    shell = None
    runtime_shell = global_storage.value("userShell") or ""
    for candidate in ("zsh", "fish"):
        if candidate in runtime_shell:
            shell = candidate
            break

    password = unobscure(global_storage.value("password"))
    hashed_password = hash_password(password, mkpasswd_path)
    version = state_version()

    mode = global_storage.value("ojuny_template_mode") or "bundled"
    append_log("mode={}".format(mode))
    append_log("state_version={}".format(version))
    append_log("offline={}".format(os.path.exists("/etc/ojuny/offline")))
    append_log("discovery={}".format(os.path.exists("/etc/ojuny/discovery")))
    template_url = (global_storage.value("ojuny_template_url") or "").strip()
    template_token = (global_storage.value("ojuny_template_token") or "").strip()
    template_branch = (global_storage.value("ojuny_template_branch") or "").strip()
    origin_url = (global_storage.value("ojuny_origin_url") or "").strip()
    origin_token = (global_storage.value("ojuny_origin_token") or "").strip()

    region = global_storage.value("locationRegion")
    zone = global_storage.value("locationZone")
    timezone = region + "/" + zone if region and zone else None

    locale_conf = global_storage.value("localeConf") or {}
    locale = (locale_conf.get("LANG") or "").split("/")[0] or None

    keymap = global_storage.value("keyboardVConsoleKeymap") or global_storage.value(
        "keyboardLayout"
    )
    keymap = keymap.strip() if keymap else None

    firmware = normalized_firmware(global_storage.value("firmwareType"))
    device = boot_device()
    partitions = global_storage.value("partitions") or []
    reject_reused_windows_esp(root)

    libcalamares.job.setprogress(0.01)
    phase("preparing boot configuration")
    extra_lines = extra_boot_lines(root, partitions, firmware)
    extra_file = write_extra_file(extra_lines) if extra_lines else None
    phase("creating target home")
    run_command([cmd("pkexec"), cmd("install"), "-d", "-m", "0755", home])
    if os.path.exists(clone):
        run_command([cmd("pkexec"), cmd("rm"), "-rf", clone])

    phase("preparing the home drive")
    HOME_MOUNT = prepare_home(root, username, partitions)
    if HOME_MOUNT:
        append_log("home mount: {}".format(HOME_MOUNT.get("mountpoint")))

    phase("preparing template and hardware")
    set_status("preparing template", 0.02)
    custom = mode == "custom"

    if custom:
        if not template_url:
            raise RuntimeError("a custom template repository URL is required")
        try:
            run_step(
                "cloning the custom template",
                0.02,
                lambda: clone_custom(
                    template_url, template_token, template_branch, staging
                ),
            )
        except Exception as error:
            raise RuntimeError(
                "could not clone the custom template repository {url}: {error}\n"
                "The install stopped. Close and reopen the installer from the "
                "Install Ojuny entry, return to the Ojuny template page, correct "
                "the URL, token or branch, and retry.".format(
                    url=template_url, error=error
                )
            )
        capture_template_identity(sanitize_template_source(template_url), staging)
        chown_tree(staging)
    elif prepare_repo:
        prepare_args = [
            "--root",
            staging,
            "--template",
            template_path,
            "--username",
            username,
            "--fullname",
            fullname,
            "--hashed-password",
            hashed_password,
            "--hostname",
            hostname,
            "--state-version",
            version,
            "--clone-relative",
            clone_relative,
            "--force",
            "--non-interactive",
        ]
        if shell:
            prepare_args += ["--shell", shell]
        if timezone:
            prepare_args += ["--timezone", timezone]
        if locale:
            prepare_args += ["--locale", locale]
        if keymap:
            prepare_args += ["--keymap", keymap]
        run_step(
            "preparing template user",
            0.02,
            lambda: run_script(prepare_repo, prepare_args),
        )
        capture_template_identity(template_path, template_path)
        chown_tree(staging)
    else:
        note_step("preparing template source", 0.02)
        run_command([cmd("pkexec"), cmd("cp"), "-a", template_path, staging])
        run_command([cmd("pkexec"), cmd("chmod"), "-R", "u+w", staging])
        chown_tree(staging)
        capture_template_identity(template_path, template_path)

    if custom:
        custom_prepare = flake_app_program(staging, "prepare-repo")
        custom_hardware = flake_app_program(staging, "regenerate-hardware")
        if custom_prepare:
            prepare_args = [
                "--root",
                staging,
                "--username",
                username,
                "--fullname",
                fullname,
                "--hashed-password",
                hashed_password,
                "--hostname",
                hostname,
                "--state-version",
                version,
                "--clone-relative",
                clone_relative,
                "--force",
                "--non-interactive",
            ]
            if shell:
                prepare_args += ["--shell", shell]
            if timezone:
                prepare_args += ["--timezone", timezone]
            if locale:
                prepare_args += ["--locale", locale]
            if keymap:
                prepare_args += ["--keymap", keymap]
            run_step(
                "preparing custom template user",
                0.04,
                lambda: run_flake_app(staging, "prepare-repo", prepare_args),
            )
            chown_tree(staging)
            if custom_hardware:
                run_step(
                    "preparing custom template hardware",
                    0.08,
                    lambda: run_flake_app(
                        staging,
                        "regenerate-hardware",
                        hardware_script_args(
                            staging, root, firmware, device, extra_file
                        ),
                    ),
                )
                chown_tree(staging)
            else:
                hardware = run_step(
                    "preparing custom template hardware",
                    0.08,
                    lambda: generate_hardware(root),
                )
                note_step("preparing custom template host", 0.12)
                flake_structure.ensure_hardware(
                    staging,
                    hardware_module(hardware, firmware, device, extra_lines),
                    interactive=False,
                    fallback_rel="modules/00-hardware.nix",
                )
        else:
            hardware = run_step(
                "preparing custom template hardware",
                0.06,
                lambda: generate_hardware(root),
            )
            run_step(
                "preparing custom template user",
                0.10,
                lambda: configure_template(
                    staging,
                    runtime_clone,
                    hostname,
                    username,
                    fullname,
                    hashed_password,
                    shell,
                    version,
                    hardware,
                    firmware,
                    device,
                    extra_lines,
                ),
            )
            note_step("preparing custom template host", 0.14)
    else:
        if prepare_repo:
            if regenerate_hardware:
                run_step(
                    "preparing template hardware",
                    0.08,
                    lambda: run_script(
                        regenerate_hardware,
                        hardware_script_args(
                            staging, root, firmware, device, extra_file
                        ),
                    ),
                )
            else:
                hardware = run_step(
                    "preparing template hardware",
                    0.08,
                    lambda: generate_hardware(root),
                )
                note_step("preparing template host", 0.12)
                flake_structure.ensure_hardware(
                    staging,
                    hardware_module(hardware, firmware, device, extra_lines),
                    interactive=False,
                    fallback_rel="modules/00-hardware.nix",
                )
            chown_tree(staging)
        else:
            hardware = run_step(
                "preparing template hardware",
                0.06,
                lambda: generate_hardware(root),
            )
            run_step(
                "preparing template user",
                0.10,
                lambda: configure_template(
                    staging,
                    runtime_clone,
                    hostname,
                    username,
                    fullname,
                    hashed_password,
                    shell,
                    version,
                    hardware,
                    firmware,
                    device,
                    extra_lines,
                ),
            )
            note_step("preparing template host", 0.14)

    gui_shell = detect_shell(staging, shell or "bash")
    ensure_hardware_imports(staging)
    sanitize_hardware_module(staging)
    run_step(
        "collecting hardware facts",
        0.16,
        lambda: generate_facter(staging),
    )

    if custom:
        git = cmd("git")
        run_command([cmd("pkexec"), git, "-C", staging, "add", "-A"])
        run_command(
            [
                cmd("pkexec"),
                git,
                "-C",
                staging,
                "-c",
                "user.name=Ojuny Installer",
                "-c",
                "user.email=installer@ojuny.local",
                "commit",
                "-qm",
                "Prepare the custom template for this machine",
                "--allow-empty",
            ]
        )

    custom_bootorder = False
    bootorder_command = None
    if custom and flake_app_program(staging, "ojuny-bootorder"):
        custom_bootorder = True
        bootorder_command = [
            cmd("pkexec"),
            cmd("nix"),
            "--extra-experimental-features",
            "nix-command flakes",
            "run",
            "{}#ojuny-bootorder".format(staging),
            "--",
        ]
    elif bootorder:
        bootorder_command = [bootorder]

    multiboot = multiboot_needed(partitions)
    append_log(
        "multiboot helper: {}".format("enabled" if multiboot else "not needed")
    )
    if multiboot and not enable_multiboot(staging):
        append_log("multiboot helper could not be enabled in the staged template")

    if extra_file:
        os.unlink(extra_file)

    libcalamares.job.setprogress(PROGRESS_COPY_START)
    offline_mode = os.path.exists("/etc/ojuny/offline")
    phase("counting install items")
    set_status(
        "counting install items (this can take a few minutes)", PROGRESS_COPY_START
    )
    required = set()
    total_items = 0
    preload = []
    if offline_mode:
        # The target-toplevels list carries the system toplevels, not the build
        # frontier. The frontier stays in the live store and is substituted on
        # demand, so the target is not filled with every path the ISO can seed.
        preload = read_paths("/etc/ojuny/flake-inputs") + read_paths(
            "/etc/ojuny/target-toplevels"
        )
        total_items = len(set(preload))
    else:
        try:
            total_items, required = measure_closure(
                run_command_output,
                root,
                staging,
                hostname,
                env=[cmd("pkexec")] + proxy_env(scratch),
            )
        except Exception as error:
            append_log("could not evaluate the target closure: {}".format(error))
    append_log("install items={}".format(total_items))
    guard = ResourceGuard(root)
    try:
        guard.preflight(estimate_install_bytes(total_items))
    except GuardFailure as error:
        append_log("resource preflight failed: {}".format(error))
        raise RuntimeError("Ojuny cannot start the install: {}".format(error))
    append_log("resource preflight: {}".format(guard.describe()))
    build_jobs, build_cores = build_limits()
    append_log(
        "build limits: max-jobs={} cores={}".format(build_jobs, build_cores)
    )

    copy_progress = InstallProgress(0, hold_until_expected=True)
    copy_progress.start()

    if offline_mode:
        phase("preloading offline store")
        preload_store_paths(
            root, preload, copy_progress, PROGRESS_COPY_START, PROGRESS_COPY_END
        )
    else:
        prebuild_source = prebuild_paths()
        prebuild = (
            filter_store_paths(
                prebuild_source, required, closure=target_closure_paths
            )
            if required
            else []
        )
        if prebuild_source and not required:
            append_log(
                "target closure unavailable; the live store remains the substituter"
            )
        if prebuild:
            phase("preloading source-built packages")
            preload_store_paths(
                root, prebuild, copy_progress, PROGRESS_COPY_START, PROGRESS_COPY_END
            )

    progress = InstallProgress(total_items, hold_until_expected=not offline_mode)
    progress.start()
    status = "installing NixOS"
    libcalamares.job.setprogress(PROGRESS_ITEMS_START)

    previous_boot = None
    if bootorder_command:
        handle, previous_boot = tempfile.mkstemp(prefix="ojuny-bootorder-", suffix=".txt")
        os.close(handle)
        snapshot_env = {"OJUNY_BOOTORDER_MODE": "snapshot"}
        snapshot = subprocess.run(
            bootorder_invocation(bootorder_command, snapshot_env, custom_bootorder),
            env=dict(os.environ, **snapshot_env),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        with open(previous_boot, "w") as handle:
            handle.write(snapshot.stdout)
        append_log("boot order before install:")
        for line in snapshot.stdout.splitlines():
            append_log("  " + line)

    status = "building the target system"
    phase("starting nix build")
    libcalamares.job.setprogress(PROGRESS_ITEMS_START)
    run_command([cmd("pkexec"), cmd("chmod"), "755", root])
    build_dir = "/nix/var/nix/builds"
    target_build_dir = os.path.join(root, "nix/var/nix/builds")
    run_command([cmd("pkexec"), cmd("install"), "-d", "-m", "0755", build_dir])
    run_command([cmd("pkexec"), cmd("install"), "-d", "-m", "0755", target_build_dir])
    run_command([cmd("pkexec"), cmd("mount"), "--bind", target_build_dir, build_dir])
    out_link = os.path.join(scratch, "toplevel")
    installable = (
        '{staging}#nixosConfigurations."{hostname}".config.system.build.toplevel'
    ).format(staging=staging, hostname=hostname)
    eval_store = os.path.join(scratch, "eval-store")
    routes = [
        ["--eval-store", root],
        ["--eval-store", eval_store],
        [],
    ]
    if offline_mode:
        routes = [["--eval-store", root]]

    offline_rewrite = None
    if offline_mode:
        offline_rewrite = rewrite_offline_inputs(staging)

    try:
        for index, eval_args in enumerate(routes):
            if eval_args and eval_args[1] == eval_store:
                os.makedirs(eval_store, exist_ok=True)
            build_command = [cmd("pkexec")] + proxy_env(scratch) + [
                cmd("nix"),
                "--extra-experimental-features",
                "nix-command flakes",
                "build",
                "--log-format",
                "internal-json",
                "--fallback",
                "--store",
                root,
            ] + eval_args + [
                "--option",
                "substitute",
                "true",
                "--option",
                "substituters",
                installer_substituters(),
                "--option",
                "require-sigs",
                "false",
                "--option",
                "build-dir",
                build_dir,
                "--option",
                "max-jobs",
                str(build_jobs),
                "--option",
                "cores",
                str(build_cores),
                "--out-link",
                out_link,
                installable,
            ]
            exit_code, output = stream_with_progress(
                build_command,
                progress,
                PROGRESS_ITEMS_START,
                PROGRESS_BUILD_END,
                "nix build",
                guard=guard,
            )
            if exit_code == 0:
                break
            if exit_code >= 0 or index == len(routes) - 1:
                raise RuntimeError(
                    "building the target system failed:\n{}".format("\n".join(output))
                )
    finally:
        try:
            run_command([cmd("pkexec"), cmd("umount"), build_dir])
        except Exception as error:
            append_log("could not unmount {}: {}".format(build_dir, error))
        restore_offline_inputs(offline_rewrite)

    system_path = os.readlink(out_link)
    if not os.path.isabs(system_path):
        raise RuntimeError("unexpected out-link target: {}".format(system_path))
    append_log("system={}".format(system_path))

    try:
        progress.set_total(
            measure_realized_items(run_command_output, root, system_path)
        )
    except Exception as error:
        append_log("could not recount the realized closure: {}".format(error))

    status = "installing NixOS"
    phase("starting nixos-install")
    run_dir = os.path.join(root, "run")
    run_command([cmd("pkexec"), cmd("install"), "-d", "-m", "0755", run_dir])
    run_command(
        [
            cmd("pkexec"),
            cmd("ln"),
            "-sfn",
            "/nix/var/nix/profiles/system",
            os.path.join(run_dir, "current-system"),
        ]
    )
    command = [cmd("pkexec")] + proxy_env(
        extra=["PATH={}".format(nixos_install_path())]
    ) + [
        cmd("nixos-install"),
        "--no-root-passwd",
        "--root",
        root,
        "--system",
        system_path,
        "--option",
        "fallback",
        "true",
        "--option",
        "substitute",
        "true",
        "--option",
        "substituters",
        installer_substituters(),
        "--option",
        "require-sigs",
        "false",
        "--option",
        "build-dir",
        "/nix/var/nix/builds",
        "--option",
        "max-jobs",
        str(build_jobs),
        "--option",
        "cores",
        str(build_cores),
    ]

    exit_code, output = stream_with_progress(
        command,
        progress,
        PROGRESS_BUILD_END,
        PROGRESS_ITEMS_END,
        "nixos-install",
        guard=guard,
    )
    if exit_code != 0:
        raise RuntimeError("nixos-install failed:\n{}".format("\n".join(output)))

    phase("nixos-install finished")

    if bootorder_command and previous_boot and os.path.exists(previous_boot):
        try:
            install_env = {
                "OJUNY_BOOTORDER_MODE": "install",
                "OJUNY_BOOT_MOUNT": boot_mount,
                "OJUNY_RECOVERY_ENABLED": "true",
                "OJUNY_BOOTORDER_PREVIOUS": previous_boot,
            }
            result = subprocess.run(
                bootorder_invocation(
                    bootorder_command, install_env, custom_bootorder
                ),
                env=dict(os.environ, **install_env),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            append_log("boot order after install:")
            for line in (result.stdout or "").splitlines():
                append_log("  " + line)
            if result.returncode != 0:
                append_log("bootorder exited with {}".format(result.returncode))
        except OSError as error:
            append_log("bootorder failed: {}".format(error))
        finally:
            os.unlink(previous_boot)

    # home-manager activation runs as root during nixos-install and creates
    # ~/.config entries owned by root. Hand the whole home tree back to the
    # user before any later step can fail on a root-owned configuration.
    phase("fixing home ownership")
    run_command([cmd("pkexec"), cmd("chown"), "-R", "1000:100", home])

    libcalamares.job.setprogress(PROGRESS_ITEMS_END)
    phase("copying generated configuration")
    repos_dir = os.path.dirname(clone)
    run_command([cmd("pkexec"), cmd("rm"), "-rf", clone])
    run_command([cmd("pkexec"), cmd("install"), "-d", "-m", "0755", repos_dir])
    run_command([cmd("pkexec"), cmd("install"), "-d", "-m", "0755", clone])
    run_command([cmd("pkexec"), cmd("cp"), "-a", staging + "/.", clone])
    run_command([cmd("pkexec"), cmd("rm"), "-rf", staging])

    try:
        run_command([cmd("pkexec"), cmd("rm"), "-rf", scratch])
    except Exception as error:
        append_log("could not remove {}: {}".format(scratch, error))

    libcalamares.job.setprogress(0.99)
    phase("setting up git")

    credential_path = os.path.join(root, "home", username, ".git-credentials")
    try:
        if mode == "custom":
            if template_token and template_url.startswith(("http://", "https://")):
                write_credentials(credential_path, template_url, template_token)
                set_credential_helper(root, runtime_clone, username)
        else:
            chroot_git(
                root,
                runtime_clone,
                username,
                origin_url,
                origin_token,
            )
            if origin_token and origin_url.startswith(("http://", "https://")):
                write_credentials(credential_path, origin_url, origin_token)
    except Exception as error:
        raise RuntimeError(
            "could not finish the git setup: {error}\n"
            "The install stopped. Close and reopen the installer from the "
            "Install Ojuny entry, return to the Git origin page, or to the "
            "Ojuny template page for a custom template, correct the remote "
            "or token, and retry.".format(error=error)
        )

    run_command([cmd("pkexec"), cmd("chown"), "1000:100", repos_dir])
    run_command([cmd("pkexec"), cmd("chown"), "-R", "1000:100", clone])
    run_command([cmd("pkexec"), cmd("chown"), "1000:100", home])
    seed_home(clone, home, runtime_clone, username, hostname, gui_shell)
    if os.path.exists(credential_path):
        run_command([cmd("pkexec"), cmd("chown"), "1000:100", credential_path])
        run_command([cmd("pkexec"), cmd("chmod"), "600", credential_path])

    # seed-home runs as root; hand the home tree back before the session.
    run_command([cmd("pkexec"), cmd("chown"), "-R", "1000:100", home])

    phase("collecting install report")
    global FLAKE_REVISION
    FLAKE_REVISION = git_revision(clone)
    write_install_report()

    phase("saving install log")
    save_install_log()

    libcalamares.job.setprogress(1.0)
    phase("installation finished")
    return None


def run():
    libcalamares.utils.debug("Ojuny installer starting")
    try:
        return install()
    except Exception as error:
        append_log("ERROR: {}".format(error))
        libcalamares.utils.error(str(error))
        save_install_log()
        return ("Ojuny installation failed", str(error))
    finally:
        if HOME_MOUNT and TARGET_ROOT:
            try:
                home_layout.unmount(
                    TARGET_ROOT,
                    home_runner,
                    encrypted=HOME_MOUNT.get("encrypted", False),
                    mapper=HOME_MOUNT.get("mapper"),
                )
            except Exception as error:
                append_log("could not unmount the home drive: {}".format(error))
