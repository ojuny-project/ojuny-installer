#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="${OJUNY_INSTALLER_SOURCE:-$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"

flake="${OJUNY_FLAKE:-}"
target_system="${OJUNY_TARGET_SYSTEM:-$(uname -m)-linux}"
branch=""
disk="auto"
firmware="auto"
mode="bundled"
host="ojuny"
username="user"
full_name="Primary account"
password=""
shell=""
timezone="UTC"
locale="en_US.UTF-8"
keymap="us"
swap_size="0"
home_mode="none"
home_disk=""
home_partition=""
home_filesystem="ext4"
home_encrypt=0
home_passphrase=""
encryption_enable=0
encryption_passphrase=""
confirm_seconds="10"
final_action="reboot"
clone_relative="repos/nix-flake"
state_version="26.11"
output_dir="$PWD/result-unattended"
dry_run=0
offline=0
discovery=0
variant_set=0
interactive=0
password_prompted=0
ssh_prompted=0
ssh_keys=()

usage() {
  cat <<'EOF'
Usage: make-unattended-iso.sh [options]

Build an unattended Ojuny ISO from the base template or your own fork. The
template is passed to --override-input, so no clone is needed. The ISO installs
the flake and leaves the modified copy at /home/<user>/repos/nix-flake.

Options:
  --template URL|PATH    Template fork used through --override-input
  --flake URL|PATH       Alias for --template
  --system SYSTEM        Target system: x86_64-linux or aarch64-linux
                        (default: this host)
  --branch NAME         Git branch of the template (empty uses its default,
                        not supported with a local template path)
  --disk DEVICE         Target disk, or auto to select at boot (default: auto)
  --firmware auto|efi|bios
                        Target firmware (default: auto)
  --mode custom|bundled
                        Use the fork as a custom template or the base template (default: bundled)
  --host NAME           Installer host name (default: ojuny)
  --username NAME       Account name (default: user)
  --full-name NAME      Account description (default: Primary account)
  --shell SHELL         zsh, bash or fish (empty uses the template default)
  --timezone ZONE       Time zone (default: UTC)
  --locale LOCALE       Locale (default: en_US.UTF-8)
  --keymap KEYMAP       Console keymap (default: us)
  --swap-size SIZE      Swap partition size, 0 to disable (default: 0)
  --home-mode MODE      none, reformat or existing (default: none)
  --home-disk DEVICE    Whole disk for home-mode reformat
  --home-partition DEV  Existing partition for home-mode existing
  --home-filesystem FS  ext4, btrfs, xfs or f2fs for home-mode reformat (default: ext4)
  --home-encrypt        Encrypt a reformatted home drive with LUKS2
  --home-passphrase PASS
                        LUKS passphrase for the home drive or an existing LUKS home;
                        empty reuses the root passphrase when root is encrypted
  --encrypt             Enable LUKS2 root encryption
  --encryption-passphrase PASS
                        LUKS passphrase (prompted when --encrypt is used)
  --ssh-key KEY         SSH public key, repeatable
  --confirm-seconds N   Countdown before wiping (default: 10)
  --final-action ACTION reboot or poweroff (default: reboot)
  --clone-relative PATH Path under the home directory (default: repos/nix-flake)
  --state-version VER   stateVersion for the generated configuration (default: 26.11)
  --output DIR          Copy the ISO here (default: ./result-unattended)
  --interactive         Show the interactive menu even when flags are given
  --online              Build the online ISO
  --offline             Build the full-system offline ISO
  --discovery           Build the local cache discovery ISO
  --dry-run             Print the settings and build command
  -h, --help            Show this help
EOF
}

is_git_template_ref() {
  case "$1" in
    github:* | gitlab:* | git+* | http://* | https://* | ssh://* | git@*) return 0 ;;
    *) return 1 ;;
  esac
}

ls_remote_ref() {
  local ref="$1"
  case "$ref" in
    github:*) ref="https://github.com/${ref#github:}" ;;
    gitlab:*) ref="https://gitlab.com/${ref#gitlab:}" ;;
    git+*) ref="${ref#git+}" ;;
  esac
  printf '%s\n' "$ref"
}

list_template_branches() {
  local ref
  ref="$(ls_remote_ref "$1")"
  git ls-remote --heads -- "$ref" 2>/dev/null
}

apply_branch_to_ref() {
  local ref="$1"
  local branch="$2"
  if [ -z "$branch" ]; then
    printf '%s\n' "$ref"
    return
  fi
  case "$ref" in
    github:* | gitlab:*)
      printf '%s/%s\n' "$ref" "$branch"
      ;;
    git+* | http://* | https://* | ssh://* | git@*)
      case "$ref" in
        *\?*) printf '%s&ref=%s\n' "$ref" "$branch" ;;
        *) printf '%s?ref=%s\n' "$ref" "$branch" ;;
      esac
      ;;
    *)
      echo "make-unattended-iso: cannot apply a branch to $ref" >&2
      return 1
      ;;
  esac
}

if [ "$#" -eq 0 ] && [ -t 0 ]; then
  interactive=1
fi

while [ "$#" -gt 0 ]; do
  case "$1" in
    --template | --flake)
      flake="${2:-}"
      shift 2
      ;;
    --system)
      target_system="${2:-}"
      shift 2
      ;;
    --branch)
      branch="${2:-}"
      shift 2
      ;;
    --disk)
      disk="${2:-}"
      shift 2
      ;;
    --firmware)
      firmware="${2:-}"
      shift 2
      ;;
    --mode)
      mode="${2:-}"
      shift 2
      ;;
    --host)
      host="${2:-}"
      shift 2
      ;;
    --username)
      username="${2:-}"
      shift 2
      ;;
    --full-name)
      full_name="${2:-}"
      shift 2
      ;;
    --shell)
      shell="${2:-}"
      shift 2
      ;;
    --timezone)
      timezone="${2:-}"
      shift 2
      ;;
    --locale)
      locale="${2:-}"
      shift 2
      ;;
    --keymap)
      keymap="${2:-}"
      shift 2
      ;;
    --swap-size)
      swap_size="${2:-}"
      shift 2
      ;;
    --home-mode)
      home_mode="${2:-}"
      shift 2
      ;;
    --home-disk)
      home_disk="${2:-}"
      shift 2
      ;;
    --home-partition)
      home_partition="${2:-}"
      shift 2
      ;;
    --home-filesystem)
      home_filesystem="${2:-}"
      shift 2
      ;;
    --home-encrypt)
      home_encrypt=1
      shift
      ;;
    --home-passphrase)
      home_encrypt=1
      home_passphrase="${2:-}"
      shift 2
      ;;
    --encrypt)
      encryption_enable=1
      shift
      ;;
    --encryption-passphrase)
      encryption_enable=1
      encryption_passphrase="${2:-}"
      shift 2
      ;;
    --ssh-key)
      ssh_keys+=("${2:-}")
      shift 2
      ;;
    --confirm-seconds)
      confirm_seconds="${2:-}"
      shift 2
      ;;
    --final-action)
      final_action="${2:-}"
      shift 2
      ;;
    --clone-relative)
      clone_relative="${2:-}"
      shift 2
      ;;
    --state-version)
      state_version="${2:-}"
      shift 2
      ;;
    --output)
      output_dir="${2:-}"
      shift 2
      ;;
    --interactive)
      interactive=1
      shift
      ;;
    --online)
      variant_set=1
      shift
      ;;
    --offline)
      offline=1
      variant_set=1
      shift
      ;;
    --discovery)
      discovery=1
      variant_set=1
      shift
      ;;
    --dry-run)
      dry_run=1
      shift
      ;;
    -h | --help)
      usage
      exit 0
      ;;
    *)
      echo "make-unattended-iso: unknown argument: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

case "$target_system" in
  x86_64-linux | aarch64-linux) ;;
  *)
    echo "make-unattended-iso: system must be x86_64-linux or aarch64-linux" >&2
    exit 2
    ;;
esac

if [ "$interactive" -eq 1 ]; then
  cat <<'EOF'
============================================================
  Ojuny unattended ISO
============================================================

Build an unattended installer from the base template or your own fork.
Press Enter to accept a default.

EOF

  read -r -p "Target system [${target_system}]: " answer
  target_system="${answer:-$target_system}"
  case "$target_system" in
    x86_64-linux | aarch64-linux) ;;
    *)
      echo "make-unattended-iso: system must be x86_64-linux or aarch64-linux" >&2
      exit 2
      ;;
  esac

  PS3="ISO variant: "
  select variant in "online" "offline" "discovery"; do
    case "$variant" in
      online) break ;;
      offline)
        offline=1
        break
        ;;
      discovery)
        discovery=1
        break
        ;;
    esac
  done
  variant_set=1

  read -r -p "Template URL or path [github:ojuny-project/ojuny-template]: " answer
  flake="${answer:-github:ojuny-project/ojuny-template}"

  if is_git_template_ref "$flake"; then
    if branch_list="$(list_template_branches "$flake")"; then
      if [ -n "$branch_list" ]; then
        echo "Available branches:"
        while IFS=$'\t' read -r _ ref; do
          printf '  %s\n' "${ref#refs/heads/}"
        done <<<"$branch_list"
      fi
    else
      echo "make-unattended-iso: could not list branches from $flake" >&2
    fi
    read -r -p "Branch (empty uses the repository default): " answer
    branch="$answer"
  fi

  read -r -p "Target disk [auto]: " answer
  disk="${answer:-auto}"

  if [ "$target_system" = "x86_64-linux" ]; then
    firmware_options=("auto" "efi" "bios")
  else
    firmware_options=("auto" "efi")
  fi
  PS3="Firmware: "
  select choice in "${firmware_options[@]}"; do
    case "$choice" in
      auto | efi | bios)
        firmware="$choice"
        break
        ;;
    esac
  done

  PS3="Mode: "
  select choice in "bundled (generic account)" "custom (uses the fork's setup)"; do
    case "$choice" in
      bundled*) mode="bundled"; break ;;
      custom*) mode="custom"; break ;;
    esac
  done

  read -r -p "Username [user]: " answer
  username="${answer:-user}"
  read -r -p "Hostname [ojuny]: " answer
  host="${answer:-ojuny}"
  read -r -p "Account description [Primary account]: " answer
  full_name="${answer:-Primary account}"
  read -r -p "Login shell (empty uses the template default): " answer
  shell="${answer}"
  read -r -p "Time zone [UTC]: " answer
  timezone="${answer:-UTC}"
  read -r -p "Locale [en_US.UTF-8]: " answer
  locale="${answer:-en_US.UTF-8}"
  read -r -p "Console keymap [us]: " answer
  keymap="${answer:-us}"

  PS3="Home drive: "
  select choice in "none" "reformat" "existing"; do
    case "$choice" in
      none | reformat | existing)
        home_mode="$choice"
        break
        ;;
    esac
  done
  if [ "$home_mode" = "reformat" ]; then
    read -r -p "Home disk (prefer /dev/disk/by-id/...): " home_disk
    PS3="Home filesystem: "
    select choice in "ext4" "btrfs" "xfs" "f2fs"; do
      case "$choice" in
        ext4 | btrfs | xfs | f2fs)
          home_filesystem="$choice"
          break
          ;;
      esac
    done
    read -r -p "Encrypt the home drive with LUKS2? [y/N]: " answer
    case "$answer" in
      [yY]*) home_encrypt=1 ;;
      *) home_encrypt=0 ;;
    esac
  elif [ "$home_mode" = "existing" ]; then
    read -r -p "Existing home partition: " home_partition
  fi

  read -r -p "Swap size, 0 to disable [0]: " answer
  swap_size="${answer:-0}"

  read -r -p "Encrypt the root with LUKS2? [y/N]: " answer
  case "$answer" in
    [yY]*) encryption_enable=1 ;;
    *) encryption_enable=0 ;;
  esac
  if [ "$encryption_enable" -eq 1 ]; then
    read -r -s -p "LUKS passphrase: " encryption_passphrase
    echo
  fi

  if [ "$home_mode" = "reformat" ] && [ "$home_encrypt" -eq 1 ]; then
    if [ "$encryption_enable" -eq 0 ]; then
      read -r -s -p "Home LUKS passphrase: " home_passphrase
      echo
    fi
  elif [ "$home_mode" = "existing" ]; then
    if [ "$encryption_enable" -eq 1 ]; then
      read -r -s -p "Existing home LUKS passphrase (empty reuses the root passphrase): " home_passphrase
      echo
    else
      read -r -s -p "Home LUKS passphrase (empty for a plain filesystem): " home_passphrase
      echo
    fi
  fi

  read -r -s -p "Password (empty locks the account): " password
  echo
  password_prompted=1

  while true; do
    read -r -p "SSH public key (empty to finish): " key
    [ -z "$key" ] && break
    ssh_keys+=("$key")
  done
  ssh_prompted=1

  PS3="After install: "
  select choice in "reboot" "poweroff"; do
    case "$choice" in
      reboot | poweroff)
        final_action="$choice"
        break
        ;;
    esac
  done

  read -r -p "Output directory [./result-unattended]: " answer
  output_dir="${answer:-$PWD/result-unattended}"
fi

if [ "$offline" -eq 1 ] && [ "$discovery" -eq 1 ]; then
  echo "make-unattended-iso: --offline and --discovery are mutually exclusive" >&2
  exit 2
fi

if [ "$variant_set" -eq 0 ] && [ -t 0 ]; then
  PS3="Unattended ISO variant: "
  select variant in "online" "offline" "discovery"; do
    case "$variant" in
      online) break ;;
      offline)
        offline=1
        break
        ;;
      discovery)
        discovery=1
        break
        ;;
    esac
  done
fi

if [ -z "$flake" ]; then
  if [ -t 0 ]; then
    read -r -p "Template URL or path [github:ojuny-project/ojuny-template]: " flake
  fi
  flake="${flake:-github:ojuny-project/ojuny-template}"
fi

work_dir="$(mktemp -d)"
trap 'rm -rf "$work_dir"' EXIT

template_local=0
flake_ref="$flake"
case "$flake" in
  http://* | https://* | git+* | ssh://* | git@* | github:* | gitlab:*)
    ;;
  path:*)
    template_local=1
    ;;
  *)
    template_local=1
    if [ ! -f "$flake/flake.nix" ] || [ ! -d "$flake/modules" ]; then
      echo "make-unattended-iso: $flake is not an ojuny-template repository" >&2
      exit 1
    fi
    flake_ref="path:$(cd "$flake" && pwd)"
    ;;
esac

if [ -n "$branch" ] && [ "$template_local" -eq 1 ]; then
  echo "make-unattended-iso: --branch cannot be used with a local template path" >&2
  exit 2
fi

if [ -n "$branch" ]; then
  flake_ref="$(apply_branch_to_ref "$flake" "$branch")"
fi

case "$mode" in
  custom | bundled) ;;
  *)
    echo "make-unattended-iso: mode must be custom or bundled" >&2
    exit 2
    ;;
esac

case "$firmware" in
  auto | efi | bios) ;;
  *)
    echo "make-unattended-iso: firmware must be auto, efi or bios" >&2
    exit 2
    ;;
esac

if [ "$firmware" = "bios" ] && [ "$target_system" != "x86_64-linux" ]; then
  echo "make-unattended-iso: firmware bios is only supported on x86_64-linux" >&2
  exit 2
fi

case "$final_action" in
  reboot | poweroff) ;;
  *)
    echo "make-unattended-iso: final action must be reboot or poweroff" >&2
    exit 2
    ;;
esac

case "$home_mode" in
  none | reformat | existing) ;;
  *)
    echo "make-unattended-iso: home mode must be none, reformat or existing" >&2
    exit 2
    ;;
esac

case "$home_filesystem" in
  ext4 | btrfs | xfs | f2fs) ;;
  *)
    echo "make-unattended-iso: home filesystem must be ext4, btrfs, xfs or f2fs" >&2
    exit 2
    ;;
esac

if [ "$home_mode" = "reformat" ] && [ -z "$home_disk" ]; then
  echo "make-unattended-iso: --home-disk is required with --home-mode reformat" >&2
  exit 2
fi

if [ "$home_mode" = "existing" ] && [ -z "$home_partition" ]; then
  echo "make-unattended-iso: --home-partition is required with --home-mode existing" >&2
  exit 2
fi

if [ "$home_mode" = "reformat" ]; then
  case "$home_disk" in
    /dev/*) ;;
    *)
      echo "make-unattended-iso: home disk must start with /dev/" >&2
      exit 2
      ;;
  esac
fi

if [ "$home_mode" = "existing" ]; then
  case "$home_partition" in
    /dev/*) ;;
    *)
      echo "make-unattended-iso: home partition must start with /dev/" >&2
      exit 2
      ;;
  esac
fi

if [ "$home_encrypt" -eq 1 ] && [ -z "$home_passphrase" ] && [ "$encryption_enable" -ne 1 ]; then
  echo "make-unattended-iso: home encryption requires a passphrase unless root encryption reuses its passphrase" >&2
  exit 2
fi

if [ -z "$disk" ]; then
  read -r -p "Target disk (prefer /dev/disk/by-id/...): " disk
fi

case "$disk" in
  auto | /dev/*) ;;
  *)
    echo "make-unattended-iso: disk must be auto or start with /dev/" >&2
    exit 2
    ;;
esac

if [ "$encryption_enable" -eq 1 ] && [ -z "$encryption_passphrase" ]; then
  read -r -s -p "LUKS passphrase: " encryption_passphrase
  echo
fi

if [ "$encryption_enable" -eq 1 ] && [ -z "$encryption_passphrase" ]; then
  echo "make-unattended-iso: encryption passphrase must not be empty" >&2
  exit 2
fi

if [ "$disk" != "auto" ] && [ ! -b "$disk" ]; then
  echo "make-unattended-iso: warning: $disk is not attached to this machine" >&2
fi

if [ -z "$username" ]; then
  read -r -p "Username [user]: " username
  username="${username:-user}"
fi
if [ -z "$host" ]; then
  read -r -p "Hostname [ojuny]: " host
  host="${host:-ojuny}"
fi
if [ -z "$full_name" ]; then
  read -r -p "Description [Primary account]: " full_name
  full_name="${full_name:-Primary account}"
fi
if [ -z "$shell" ]; then
  read -r -p "Login shell (empty uses the template default): " shell
fi
if [ -z "$timezone" ]; then
  read -r -p "Time zone [Europe/Amsterdam]: " timezone
  timezone="${timezone:-Europe/Amsterdam}"
fi
if [ -z "$locale" ]; then
  read -r -p "Locale [en_US.UTF-8]: " locale
  locale="${locale:-en_US.UTF-8}"
fi
if [ -z "$keymap" ]; then
  read -r -p "Console keymap [us]: " keymap
  keymap="${keymap:-us}"
fi

if [ "$password_prompted" -eq 0 ]; then
  read -r -s -p "Password (empty keeps the flake value or locks the account): " password
  echo
  password_prompted=1
fi

hashed_password=""
if [ -n "$password" ]; then
  if ! command -v mkpasswd ; then
    echo "make-unattended-iso: mkpasswd not found, run inside nix develop" >&2
    exit 1
  fi
  hashed_password="$(mkpasswd -m yescrypt -- "$password"  || mkpasswd -m sha-512 -- "$password")"
fi

if [ "${#ssh_keys[@]}" -eq 0 ] && [ "$ssh_prompted" -eq 0 ]; then
  while true; do
    read -r -p "SSH public key (empty to finish): " key
    [ -z "$key" ] && break
    ssh_keys+=("$key")
  done
fi

tmp="$work_dir/settings"
mkdir -p "$tmp"

export OJUNY_DISK="$disk"
export OJUNY_FIRMWARE="$firmware"
export OJUNY_MODE="$mode"
export OJUNY_HOST="$host"
export OJUNY_USERNAME="$username"
export OJUNY_FULL_NAME="$full_name"
export OJUNY_HASHED_PASSWORD="$hashed_password"
ssh_keys_text="$(printf '%s\n' "${ssh_keys[@]}")"
export OJUNY_SSH_KEYS="$ssh_keys_text"
export OJUNY_SHELL="$shell"
export OJUNY_TIMEZONE="$timezone"
export OJUNY_LOCALE="$locale"
export OJUNY_KEYMAP="$keymap"
export OJUNY_SWAP_SIZE="$swap_size"
export OJUNY_HOME_MODE="$home_mode"
export OJUNY_HOME_DISK="$home_disk"
export OJUNY_HOME_PARTITION="$home_partition"
export OJUNY_HOME_FILESYSTEM="$home_filesystem"
export OJUNY_HOME_ENCRYPT="$home_encrypt"
export OJUNY_HOME_PASSPHRASE="$home_passphrase"
export OJUNY_ENCRYPTION_ENABLE="$encryption_enable"
export OJUNY_ENCRYPTION_PASSPHRASE="$encryption_passphrase"
export OJUNY_CONFIRM_SECONDS="$confirm_seconds"
export OJUNY_FINAL_ACTION="$final_action"
export OJUNY_CLONE_RELATIVE="$clone_relative"
export OJUNY_STATE_VERSION="$state_version"
export OJUNY_TEMPLATE_BRANCH="$branch"
export OJUNY_SETTINGS_JSON="$tmp/settings.json"

python3 <<'PY'
import json
import os


def optional(name):
    value = os.environ.get(name, "")
    return value if value else None


keys = [line for line in os.environ.get("OJUNY_SSH_KEYS", "").splitlines() if line]
mode = os.environ["OJUNY_MODE"]
hashed = optional("OJUNY_HASHED_PASSWORD")
if mode == "bundled" and hashed is None:
    hashed = "!"

settings = {
    "mode": mode,
    "disk": os.environ["OJUNY_DISK"],
    "firmware": os.environ["OJUNY_FIRMWARE"],
    "host": optional("OJUNY_HOST"),
    "username": optional("OJUNY_USERNAME"),
    "fullName": optional("OJUNY_FULL_NAME"),
    "hashedPassword": hashed,
    "sshKeys": keys,
    "shell": optional("OJUNY_SHELL"),
    "timezone": optional("OJUNY_TIMEZONE"),
    "locale": optional("OJUNY_LOCALE"),
    "keymap": optional("OJUNY_KEYMAP"),
    "swapSize": os.environ["OJUNY_SWAP_SIZE"],
    "home": {
        "mode": os.environ["OJUNY_HOME_MODE"],
        "disk": optional("OJUNY_HOME_DISK"),
        "partition": optional("OJUNY_HOME_PARTITION"),
        "filesystem": os.environ["OJUNY_HOME_FILESYSTEM"],
        "encrypt": os.environ["OJUNY_HOME_ENCRYPT"] == "1",
        "passphrase": optional("OJUNY_HOME_PASSPHRASE"),
    },
    "encryption": {
        "enable": os.environ["OJUNY_ENCRYPTION_ENABLE"] == "1",
        "passphrase": optional("OJUNY_ENCRYPTION_PASSPHRASE"),
    },
    "cloneRelative": os.environ["OJUNY_CLONE_RELATIVE"],
    "stateVersion": os.environ["OJUNY_STATE_VERSION"],
    "templateBranch": optional("OJUNY_TEMPLATE_BRANCH"),
    "confirmSeconds": int(os.environ["OJUNY_CONFIRM_SECONDS"]),
    "finalAction": os.environ["OJUNY_FINAL_ACTION"],
}

with open(os.environ["OJUNY_SETTINGS_JSON"], "w") as handle:
    json.dump(settings, handle, indent=2)
    handle.write("\n")
PY

cat >"$tmp/flake.nix" <<'EOF'
{
  outputs = _: {
    settings = builtins.fromJSON (builtins.readFile ./settings.json);
  };
}
EOF

if [ "$discovery" -eq 1 ]; then
  iso_output="unattended-iso-discovery"
elif [ "$offline" -eq 1 ]; then
  iso_output="unattended-iso-offline"
else
  iso_output="unattended-iso"
fi

build_args=(
  "path:$REPO_ROOT#packages.$target_system.$iso_output"
  --override-input ojuny-template "$flake_ref"
  --override-input settings "path:$tmp"
  --no-write-lock-file
  --no-link
  --print-out-paths
)

if [ "$dry_run" -eq 1 ]; then
  echo "settings:"
  cat "$OJUNY_SETTINGS_JSON"
  printf 'nix build'
  printf ' %q' "${build_args[@]}"
  printf '\n'
  exit 0
fi

echo "building $target_system ISO from $flake"
out="$(nix build "${build_args[@]}")"

iso="$(find "$out" -type f -name '*.iso' -print -quit)"
if [ -z "$iso" ]; then
  echo "make-unattended-iso: no ISO found in $out" >&2
  exit 1
fi

mkdir -p "$output_dir"
cp "$iso" "$output_dir/"
iso_name="$(basename "$iso")"

size="$(stat -c %s "$output_dir/$iso_name")"

echo
echo "ISO: $output_dir/$iso_name"
echo "size: $size bytes"
if [ "$size" -gt 7400000000 ]; then
  echo "warning: ISO exceeds 7.4 GB; an 8 GB USB may not fit it" >&2
fi
sha256sum "$output_dir/$iso_name"
