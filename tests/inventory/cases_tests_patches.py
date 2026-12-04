"""Inventory cases for the fixed-path gate, patches and integration."""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from support import ROOT, source

CASES = []


def row(inventory_id, title, check):
    CASES.append((inventory_id, title, check))


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def run_gate(files):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "tests").mkdir()
        shutil.copy(ROOT / "tests/check-fixed-paths.py", root / "tests/check-fixed-paths.py")
        for path in (
            "packages/ojuny-calamares-extensions/modules/ojuny/main.py",
            "nixos/unattended-install.py",
        ):
            write(root / path, "")
        (root / "scripts").mkdir()
        for relative, text in files.items():
            write(root / relative, text)
        return subprocess.run(
            [sys.executable, str(root / "tests/check-fixed-paths.py")],
            text=True,
            capture_output=True,
        )


# INVENTORY: tests.1.1
row("tests.1.1", "the gate scans the installer files and non-check scripts", lambda: source(
    "tests/check-fixed-paths.py",
    "modules/ojuny/main.py",
    "nixos/unattended-install.py",
    "check-",
    "test-",
))

# INVENTORY: tests.1.2
row("tests.1.2", "a forbidden path reports file, line and value", lambda: _gate_forbidden())


def _gate_forbidden():
    result = run_gate(
        {
            "packages/ojuny-calamares-extensions/modules/ojuny/main.py": 'x = "modules/01-users";\n',
        }
    )
    assert result.returncode == 1
    assert "main.py:1: modules/01-users" in result.stderr


# INVENTORY: tests.1.3
row("tests.1.3", "00-ssh-test.nix is exempt", lambda: _gate_exempt())


def _gate_exempt():
    result = run_gate(
        {
            "packages/ojuny-calamares-extensions/modules/ojuny/main.py": 'x = "00-ssh-test.nix";\n',
        }
    )
    assert result.returncode == 0
    assert "fixed-path gate: ok" in result.stdout


# INVENTORY: tests.1.4
row("tests.1.4", "a failure prints the contract header", lambda: _gate_header())


def _gate_header():
    result = run_gate(
        {
            "packages/ojuny-calamares-extensions/modules/ojuny/main.py": 'x = "12-multiboot.nix";\n',
        }
    )
    assert result.returncode == 1
    assert "Fixed template paths are not allowed." in result.stderr
    assert "12-flake-module-contract.md" in result.stderr


# INVENTORY: tests.1.5
row("tests.1.5", "a clean tree prints ok and exits 0", lambda: _gate_clean())


def _gate_clean():
    result = run_gate({})
    assert result.returncode == 0
    assert "fixed-path gate: ok" in result.stdout


# INVENTORY: tests.1.6
row("tests.1.6", "check- and test- scripts are not scanned", lambda: _gate_skips_scripts())


def _gate_skips_scripts():
    result = run_gate(
        {
            "scripts/check-x.sh": "value=modules/07-system\n",
            "scripts/test-x.sh": "value=modules/01-users\n",
        }
    )
    assert result.returncode == 0


# INVENTORY: patches.1.9
row("patches.1.9", "the swap patch touches ChoicePage.cpp", lambda: source(
    "packages/calamares-partition-note.patch",
) and source("packages/calamares-ojuny-esp.patch", "src/modules/partition/gui/ChoicePage.cpp"))

# INVENTORY: patches.2.8
row("patches.2.8", "the esp patch compiles the partition actions", lambda: source(
    "packages/calamares-ojuny-esp.patch",
    "src/modules/partition/core/PartitionActions.cpp",
    "src/modules/partition/core/PartitionActions.h",
    "createSwapPartition",
))

# INVENTORY: patches.4.6
row("patches.4.6", "the partition page note patch", lambda: source(
    "packages/calamares-partition-note.patch",
    "ChoicePage",
))

# INVENTORY: patches.5.5
row("patches.5.5", "the compact locale patch touches LocalePage.cpp", lambda: source(
    "packages/calamares-compact-locale.patch",
    "LocalePage.cpp",
))

# INVENTORY: patches.6.5
row("patches.6.5", "the kpmcore patch applies to the sector size code", lambda: source(
    "packages/kpmcore-luks2-sector-size.patch",
    "BLKSSZGET",
))

# INVENTORY: integration.1.3
row("integration.1.3", "the unattended writer enables deploy-rs", lambda: source(
    "nixos/unattended-install.py",
    "ojuny.network.deploy-rs.enable",
))

# INVENTORY: integration.1.4
row("integration.1.4", "deploy-rs comes from the template option", lambda: source(
    "nixos/unattended-install.py",
    "ojuny.network.deploy-rs.enable = lib.mkDefault",
) and source("flake.nix", "ojuny-template"))
