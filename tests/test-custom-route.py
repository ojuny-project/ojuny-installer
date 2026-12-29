#!/usr/bin/env python3
"""Check the custom template route, its contract and its preload filter."""

import argparse
import pathlib


def read(root, relative):
    return (root / relative).read_text(encoding="utf-8")


def require(text, needle, label, errors):
    if needle not in text:
        errors.append("{}: missing {!r}".format(label, needle))


def reject(text, needle, label, errors):
    if needle in text:
        errors.append("{}: still contains {!r}".format(label, needle))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    args = parser.parse_args()
    root = pathlib.Path(args.root).resolve()

    template = read(
        root, "packages/ojuny-calamares-extensions/branding/ojuny/template.qml"
    )
    summary = read(
        root, "packages/ojuny-calamares-extensions/branding/ojuny/notes-summary.qml"
    )
    origin = read(
        root, "packages/ojuny-calamares-extensions/branding/ojuny/origin.qml"
    )
    main = read(
        root, "packages/ojuny-calamares-extensions/modules/ojuny/main.py"
    )
    progress = read(
        root,
        "packages/ojuny-calamares-extensions/modules/ojuny/install_progress.py",
    )
    unattended = read(root, "nixos/unattended-install.py")
    full_iso = read(root, "nixos/full-iso.nix")
    full_unattended = read(root, "nixos/full-unattended.nix")
    users_conf = read(
        root,
        "packages/ojuny-calamares-extensions/config/modules/users.conf",
    )
    settings_conf = read(
        root,
        "packages/ojuny-calamares-extensions/config/settings.conf",
    )
    home_qml = read(
        root,
        "packages/ojuny-calamares-extensions/branding/ojuny/home.qml",
    )
    unattended_common = read(root, "nixos/unattended-common.nix")
    make_unattended = read(root, "scripts/make-unattended-iso.sh")
    attended_doc = read(root, "docs/attended-install.md")
    readme = read(root, "README.md")

    errors = []

    require(
        template,
        'Global.insert("ojuny_template_mode", "custom")',
        "template.qml",
        errors,
    )
    require(template, "Use a custom template repository", "template.qml", errors)
    reject(template, '"prepared"', "template.qml", errors)
    require(summary, '"custom"', "notes-summary.qml", errors)
    reject(summary, '"prepared"', "notes-summary.qml", errors)
    reject(origin, "prepared repository", "origin.qml", errors)

    require(main, 'mode == "custom"', "main.py", errors)
    reject(main, 'mode == "prepared"', "main.py", errors)
    require(main, "def clone_custom(", "main.py", errors)
    require(main, "def run_flake_app(", "main.py", errors)
    require(main, "prepare-repo", "main.py", errors)
    require(main, "regenerate-hardware", "main.py", errors)
    require(main, "ojuny-bootorder", "main.py", errors)
    require(main, "filter_store_paths(", "main.py", errors)
    require(main, "measure_closure(", "main.py", errors)
    require(main, "home_layout", "main.py", errors)
    require(main, "prepare_home", "main.py", errors)
    require(main, "ojuny_home_mode", "main.py", errors)
    require(main, "normalize_home", "main.py", errors)
    require(settings_conf, "notesqml@home", "settings.conf", errors)
    require(settings_conf, "  - summary\n", "settings.conf", errors)
    reject(settings_conf, "notesqml@summary", "settings.conf", errors)
    summary_patch = read(
        root, "packages/calamares-ojuny-summary.patch"
    )
    require(summary_patch, "ojuny_home_mode", "calamares-ojuny-summary.patch", errors)
    require(summary_patch, "Ojuny configuration", "calamares-ojuny-summary.patch", errors)
    require(summary_patch, "ojuny_template_mode", "calamares-ojuny-summary.patch", errors)
    summary_window_patch = read(
        root, "packages/calamares-ojuny-summary-window.patch"
    )
    require(
        summary_window_patch,
        "Q_UNUSED( parent )",
        "calamares-ojuny-summary-window.patch",
        errors,
    )
    require(home_qml, "ojuny_home_mode", "home.qml", errors)
    require(home_qml, "ojuny_home_devices", "home.qml", errors)
    require(home_qml, "ojuny_home_partition", "home.qml", errors)
    require(home_qml, "ojuny_home_encrypt", "home.qml", errors)
    require(home_qml, "ojuny_home_passphrase", "home.qml", errors)
    require(main, "custom_prepare", "main.py", errors)
    require(main, "custom_hardware", "main.py", errors)
    require(main, "configure_template(", "main.py", errors)
    require(main, "generate_hardware(root)", "main.py", errors)
    require(main, "elif bootorder:", "main.py", errors)
    require(main, "prebuild_source", "main.py", errors)
    require(main, "target closure unavailable", "main.py", errors)
    require(main, '[cmd("pkexec")] + proxy_env(scratch)', "main.py", errors)
    require(main, "shell = None", "main.py", errors)
    reject(main, 'shell = "zsh"', "main.py", errors)
    reject(main, 'or "zsh"', "main.py", errors)
    require(main, '("zsh", "fish")', "main.py", errors)
    reject(main, '("zsh", "bash", "fish")', "main.py", errors)
    require(main, 'shell != "bash"', "main.py", errors)
    require(main, 'detect_shell(staging, shell or "bash")', "main.py", errors)
    require(main, "def seed_home(", "main.py", errors)
    require(main, "seed-home", "main.py", errors)
    require(main, '"--flake-path"', "main.py", errors)
    reject(main, "write_gui_config", "main.py", errors)
    reject(main, "nix-settings-gui", "main.py", errors)
    require(main, "build_limits(", "main.py", errors)
    require(main, '"max-jobs"', "main.py", errors)
    require(main, '"cores"', "main.py", errors)
    require(main, '"--fallback"', "main.py", errors)
    require(
        main,
        '"fallback",\n        "true",',
        "main.py",
        errors,
    )
    require(
        main,
        'node["original"] = {"type": "path", "path": path}',
        "main.py",
        errors,
    )
    require(users_conf, 'shell: ""', "users.conf", errors)
    require(main, "rewrite_offline_inputs(", "main.py", errors)
    require(main, 'routes = [["--eval-store", root]]', "main.py", errors)
    reject(main, 'rewritten["dir"]', "main.py", errors)
    require(
        read(root, "nixos/offline.nix"),
        "nonFlakeInputPaths",
        "nixos/offline.nix",
        errors,
    )
    require(
        read(root, "nixos/offline.nix"),
        "!(node.flake or true)",
        "nixos/offline.nix",
        errors,
    )
    require(main, "Prepare the custom template for this machine", "main.py", errors)

    require(progress, "def filter_store_paths(", "install_progress.py", errors)
    require(progress, "def measure_closure(", "install_progress.py", errors)

    require(unattended, "def seed_home(", "unattended-install.py", errors)
    require(unattended, "seed-home", "unattended-install.py", errors)
    reject(unattended, "write_gui_config", "unattended-install.py", errors)
    reject(unattended, "nix-settings-gui", "unattended-install.py", errors)
    require(unattended, "def prepare_custom(", "unattended-install.py", errors)
    require(unattended, "home_layout", "unattended-install.py", errors)
    require(unattended, "prepare_home", "unattended-install.py", errors)
    require(unattended, "home_mount", "unattended-install.py", errors)
    require(unattended, "def run_flake_app(", "unattended-install.py", errors)
    require(unattended, "def preload_store_paths(", "unattended-install.py", errors)
    require(unattended, "/etc/ojuny/target-toplevels", "unattended-install.py", errors)
    require(unattended, "def installer_substituters(", "unattended-install.py", errors)
    require(unattended, "local?root=/", "unattended-install.py", errors)
    require(unattended, "users.allowNoPasswordLogin", "unattended-install.py", errors)
    require(unattended, "build_limits(", "unattended-install.py", errors)
    require(unattended, '"max-jobs"', "unattended-install.py", errors)
    require(unattended, '"cores"', "unattended-install.py", errors)
    require(
        unattended,
        '["--eval-store", eval_store]',
        "unattended-install.py",
        errors,
    )
    require(
        unattended,
        'routes = [["--eval-store", MOUNT]]',
        "unattended-install.py",
        errors,
    )
    require(
        unattended,
        "error.returncode >= 0",
        "unattended-install.py",
        errors,
    )
    require(unattended, '"--fallback"', "unattended-install.py", errors)
    require(
        unattended,
        '"fallback",\n        "true",',
        "unattended-install.py",
        errors,
    )
    require(
        unattended,
        'node["original"] = {"type": "path", "path": path}',
        "unattended-install.py",
        errors,
    )
    reject(
        full_iso,
        "config.ojuny.preloadPaths",
        "full-iso.nix",
        errors,
    )
    reject(
        full_unattended,
        "config.ojuny.preloadPaths",
        "full-unattended.nix",
        errors,
    )
    require(unattended, "rewrite_offline_inputs(", "unattended-install.py", errors)
    reject(unattended, 'rewritten["dir"]', "unattended-install.py", errors)
    reject(unattended, 'or "zsh"', "unattended-install.py", errors)
    require(unattended, '("bash", "bash-interactive")', "unattended-install.py", errors)
    require(
        unattended,
        'settings["shell"] != "bash"',
        "unattended-install.py",
        errors,
    )
    reject(unattended, "prepared", "unattended-install.py", errors)
    require(unattended_common, '"custom"', "unattended-common.nix", errors)
    require(unattended_common, '"ojuny/home_layout.py"', "unattended-common.nix", errors)
    reject(unattended_common, '"prepared"', "unattended-common.nix", errors)
    require(make_unattended, "custom", "make-unattended-iso.sh", errors)
    require(make_unattended, "OJUNY_HOME_MODE", "make-unattended-iso.sh", errors)
    require(make_unattended, "OJUNY_HOME_PARTITION", "make-unattended-iso.sh", errors)
    require(make_unattended, "OJUNY_HOME_ENCRYPT", "make-unattended-iso.sh", errors)
    require(make_unattended, "OJUNY_HOME_PASSPHRASE", "make-unattended-iso.sh", errors)
    reject(make_unattended, "prepared", "make-unattended-iso.sh", errors)

    require(attended_doc, "buddy-link flow", "attended-install.md", errors)
    reject(attended_doc, "Prepared mode", "attended-install.md", errors)
    require(
        readme,
        "custom template repository link",
        "README.md",
        errors,
    )

    if errors:
        for error in errors:
            print("FAIL: " + error)
        return 1
    print("ok: the custom template route, contract and filter are in place")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
