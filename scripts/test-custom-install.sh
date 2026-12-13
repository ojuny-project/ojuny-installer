#!/usr/bin/env bash
set -euo pipefail

script_dir=$(cd "$(dirname "$0")" && pwd)
# shellcheck source=test-qemu-common.sh
source "$script_dir/test-qemu-common.sh"

iso_arg=""
disk="/tmp/ojuny-custom.qcow2"
user="ojuny"
host="ojuny"
template=""
template_dir="${HOME}/repos/ojuny-future-repos/ojuny-minimal-template"
branch=""
token=""
home_disk=""
home_mode="none"
home_filesystem="ext4"
check_only=0
git_daemon_pid=""

usage() {
    cat <<'EOF'
Usage: scripts/test-custom-install.sh [options]

Boot the attended ISO and install from a custom template repository, then
inspect the installed disk. The Calamares pages are completed by hand.

Options:
  --iso PATH            Attended ISO to boot. Default: result-installer/iso/*.iso
  --disk PATH           Target qcow2. Default: /tmp/ojuny-custom.qcow2
  --user NAME           Account to check. Default: ojuny
  --host NAME           Hostname to check. Default: ojuny
  --template URL        Custom repository URL. Disables the local git daemon.
  --template-dir PATH   Local repository to export over git://.
                        Default: ~/repos/ojuny-future-repos/ojuny-minimal-template
  --branch NAME         Branch to enter on the template page.
  --token TOKEN         HTTPS token to enter on the template page.
  --home-disk PATH      Second qcow2 to use as /home.
  --home-mode MODE      none, reformat or existing. Default: none
  --home-filesystem FS  ext4, btrfs, xfs or f2fs. Default: ext4
  --check-only          Inspect an existing disk and skip QEMU.
  --help                Show this help.
EOF
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        --iso) iso_arg=$2; shift 2 ;;
        --disk) disk=$2; shift 2 ;;
        --user) user=$2; shift 2 ;;
        --host) host=$2; shift 2 ;;
        --template) template=$2; shift 2 ;;
        --template-dir) template_dir=$2; shift 2 ;;
        --branch) branch=$2; shift 2 ;;
        --token) token=$2; shift 2 ;;
        --home-disk) home_disk=$2; shift 2 ;;
        --home-mode) home_mode=$2; shift 2 ;;
        --home-filesystem) home_filesystem=$2; shift 2 ;;
        --check-only) check_only=1; shift ;;
        --help) usage; exit 0 ;;
        *) fail "unknown option: $1" ;;
    esac
done

if [[ -n "$token" && "$template" != https://* ]]; then
    fail "--token requires an https:// --template URL"
fi

case "$home_mode" in
    none | reformat | existing) ;;
    *) fail "--home-mode must be none, reformat or existing" ;;
esac
case "$home_filesystem" in
    ext4 | btrfs | xfs | f2fs) ;;
    *) fail "--home-filesystem must be ext4, btrfs, xfs or f2fs" ;;
esac
if [[ "$home_mode" != "none" && -z "$home_disk" ]]; then
    fail "--home-disk is required with --home-mode $home_mode"
fi

if [[ -z "$template" ]]; then
    [[ -d "$template_dir/.git" ]] || fail "not a git repository: $template_dir"
    template_base=$(cd "$(dirname "$template_dir")" && pwd)
    template="git://10.0.2.2/$(basename "$template_dir")"
fi

expected_remote="$template"
expect_credentials=no
[[ -n "$token" ]] && expect_credentials=yes

cleanup() {
    if [[ -n "$git_daemon_pid" ]]; then
        kill "$git_daemon_pid"  || true
        git_daemon_pid=""
    fi
    cleanup_disk
}
trap cleanup EXIT

if [[ "$check_only" == 0 ]]; then
    iso=$(resolve_iso "$iso_arg")
    create_disk "$disk"
    if [[ "$home_mode" == "reformat" ]]; then
        create_home_disk "$home_disk"
    elif [[ "$home_mode" == "existing" && ! -e "$home_disk" ]]; then
        fail "--home-disk must already exist with --home-mode existing"
    fi

    if [[ -n "${template_base:-}" ]]; then
        require git
        git daemon \
            --reuseaddr --export-all \
            --base-path="$template_base" \
            --listen=0.0.0.0 --port=9418 \
            "$template_base" &
        git_daemon_pid=$!
        sleep 1
    fi

    echo "ISO: $iso"
    echo "Disk: $disk"
    echo
    echo "In Calamares:"
    echo "  Template page: choose the custom template repository."
    echo "  Repository URL: $template"
    [[ -n "$branch" ]] && echo "  Branch: $branch"
    [[ -n "$token" ]] && echo "  Git token: the token passed on the command line."
    echo "  Users page: create account '$user' with hostname '$host'."
    echo "  Partition page: use the target disk shown in QEMU."
    if [[ "$home_mode" == "none" ]]; then
        echo "  Home page: leave the second home drive disabled."
    elif [[ "$home_mode" == "reformat" ]]; then
        echo "  Home page: reformat the second home disk with $home_filesystem."
    else
        echo "  Home page: use the existing second home partition."
    fi
    echo "  Summary page: confirm the template, repository and home values."
    echo "  When the install finishes, power off the machine."
    echo

    boot_vm "$iso" "$disk" "$home_disk"
fi

mount_installed_root "$disk" 
home="$MOUNT_DIR/home/$user"
repo="$home/repos/nix-flake"

assert_file "$repo"
assert_git_repo "$repo"
assert_remote "$repo" "$expected_remote"
assert_credentials "$home" "$expect_credentials"

if [[ "$expect_credentials" == "yes" ]]; then
    assert_credential_helper "$repo"
fi

if [[ -n "$branch" ]]; then
    actual_branch=$(git -c safe.directory='*' -C "$repo" branch --show-current)
    [[ "$actual_branch" == "$branch" ]] ||
        fail "branch is '$actual_branch', expected '$branch'"
fi

git -c safe.directory='*' -C "$repo" log --format=%s |
    grep -q "Prepare the custom template for this machine" ||
    fail "missing the custom template preparation commit"

configuration="$repo/modules/00-configuration.nix"
user_module="$repo/modules/00-user.nix"
assert_file "$configuration"
assert_file "$user_module"
grep -q "networking.hostName = \"$host\";" "$configuration" ||
    fail "the installed configuration does not set hostname $host"
grep -q "$user" "$user_module" ||
    fail "the installed user module does not contain $user"

if compgen -G "$MOUNT_DIR/nix/store/*ojuny-WinMenu*" >/dev/null; then
    fail "the custom install copied the bundled ojuny-WinMenu"
fi
if compgen -G "$MOUNT_DIR/nix/store/*ojuny-osk*" >/dev/null; then
    fail "the custom install copied the on-screen keyboard packages"
fi

if [[ -e "$MOUNT_DIR/etc/systemd/user/ojuny-osk.service" ]]; then
    fail "the wvkbd user unit exists in the custom install"
fi

first_launch_unit="$MOUNT_DIR/etc/systemd/user/ojuny-config.service"
if [[ -e "$first_launch_unit" ]] && grep -q -- '--seed' "$first_launch_unit"; then
    fail "the first-launch marker service still uses --seed"
fi

if [[ "$home_mode" != "none" ]]; then
    assert_home_layout "$home_disk" "$user"
fi

echo "PASS: custom install from $template"
