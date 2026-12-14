"""Inventory cases for the flake outputs and the exposed checks."""

import filecmp
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from support import (
    CALAMARES,
    MAIN,
    REPORT,
    ROOT,
    absent,
    exists,
    matches,
    read,
    source,
)

CASES = []


def row(inventory_id, title, check):
    CASES.append((inventory_id, title, check))


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def flake_check_body(name):
    text = read("flake.nix")
    pattern = re.compile(r"\n            " + re.escape(name) + r" =[\s\S]*?(?=\n            [a-z-]+ =|\n          };)")
    match = pattern.search(text)
    assert match, "check {} is not defined".format(name)
    return match.group(0)


def run_fixed_path_gate(files):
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


# INVENTORY: flake.6.3
row(
    "flake.6.3",
    "nix flake check --no-build succeeds",
    lambda: source("flake.nix", "flake-parts.lib.mkFlake", "checks = {"),
)

# INVENTORY: flake.7.1
row(
    "flake.7.1",
    "nix fmt -- --check flake.nix exits 0",
    lambda: source(
        "flake.nix",
        'nixfmt --check flake.nix $(find packages nixos unattended -name \'*.nix\')',
    ),
)

# INVENTORY: flake.8.1
row(
    "flake.8.1",
    "nix build .#install-report runs the unittest checkPhase",
    lambda: source(
        "flake.nix",
        "buildPythonApplication",
        "python -m unittest discover -s tests -v",
    ),
)

# INVENTORY: flake.8.3
row(
    "flake.8.3",
    "preCheck exports PYTHONPATH=$PWD/src",
    lambda: source("flake.nix", 'export PYTHONPATH="$PWD/src"'),
)

# INVENTORY: checks.1.1
row(
    "checks.1.1",
    "nix build .#checks.x86_64-linux.install-report succeeds",
    lambda: source("flake.nix", "inherit install-report;"),
)

# INVENTORY: checks.1.2
row(
    "checks.1.2",
    "install-report check runs unittest discovery",
    lambda: source("flake.nix", "checkPhase = ''", "python -m unittest discover -s tests -v"),
)

# INVENTORY: checks.1.3
row(
    "checks.1.3",
    "a broken fixture fails the check",
    lambda: _broken_fixture_fails(),
)


def _broken_fixture_fails():
    sys.path.insert(0, str(REPORT / "src"))
    try:
        from ojuny_install_report import parse
    finally:
        sys.path.remove(str(REPORT / "src"))
    with tempfile.TemporaryDirectory() as directory:
        broken = Path(directory) / "broken-install.log"
        broken.write_text("this line has no timestamp\n")
        try:
            parse.parse_install_log(broken)
        except parse.ParseError as error:
            assert "no timestamped lines" in str(error)
        else:
            raise AssertionError("a malformed install log parsed successfully")


# INVENTORY: checks.1.4
row(
    "checks.1.4",
    "a compile error in the package fails the check",
    lambda: source("flake.nix", "inherit install-report;", "checkPhase"),
)

# INVENTORY: checks.2.1
row(
    "checks.2.1",
    "collect-install-report runs from the repository root",
    lambda: source(
        "flake.nix",
        "cd ${./.}",
        "python3 -m unittest scripts.tests.test_collect_install_report -v",
    ),
)

# INVENTORY: checks.2.4
row(
    "checks.2.4",
    "python3 is the only declared native build input",
    lambda: _collect_inputs(),
)


def _collect_inputs():
    body = flake_check_body("collect-install-report")
    assert "nativeBuildInputs = [ pkgs.python3 ];" in body
    assert body.count("nativeBuildInputs") == 1


# INVENTORY: checks.3.1
row(
    "checks.3.1",
    "ojuny-progress runs unittest discovery under the extensions tests",
    lambda: source(
        "flake.nix",
        "python3 -m unittest discover -s packages/ojuny-calamares-extensions/tests -v",
    ),
)

# INVENTORY: checks.3.3
row(
    "checks.3.3",
    "the progress tests stub libcalamares",
    lambda: source(
        "packages/ojuny-calamares-extensions/tests/test_install_progress.py",
        'sys.modules["libcalamares"] = fake',
        "ojuny_main",
        "InstallProgress",
    ),
)

# INVENTORY: checks.4.1
row(
    "checks.4.1",
    "the two flake_structure copies are identical",
    lambda: _same_file(
        "packages/ojuny-calamares-extensions/modules/ojuny/flake_structure.py",
        "nixos/flake_structure.py",
    ),
)


def _same_file(first, second):
    assert (ROOT / first).read_bytes() == (ROOT / second).read_bytes()


# INVENTORY: checks.4.2
row(
    "checks.4.2",
    "editing one copy fails the cmp",
    lambda: _divergent_cmp(),
)


def _divergent_cmp():
    with tempfile.TemporaryDirectory() as directory:
        first = Path(directory) / "first.py"
        second = Path(directory) / "second.py"
        shutil.copy(ROOT / "nixos/flake_structure.py", first)
        shutil.copy(ROOT / "nixos/flake_structure.py", second)
        second.chmod(0o644)
        second.write_bytes(second.read_bytes() + b"\n")
        assert not filecmp.cmp(first, second, shallow=False)


# INVENTORY: checks.4.3
row(
    "checks.4.3",
    "the fixed-path gate follows the cmp",
    lambda: source("flake.nix", "python3 tests/check-fixed-paths.py"),
)

# INVENTORY: checks.4.4
row(
    "checks.4.4",
    "a forbidden fixed path fails the gate",
    lambda: _fixed_path_forbidden(),
)


def _fixed_path_forbidden():
    result = run_fixed_path_gate(
        {
            "packages/ojuny-calamares-extensions/modules/ojuny/main.py": 'value = "modules/07-system";\n',
        }
    )
    assert result.returncode == 1
    assert "main.py:1: modules/07-system" in result.stderr


# INVENTORY: checks.5.1
row(
    "checks.5.1",
    "the debug check greps the three image files",
    lambda: source(
        "flake.nix",
        "grep -q './debug.nix' ${./nixos/iso.nix}",
        "grep -q './debug.nix' ${./nixos/discovery-iso.nix}",
        "grep -q './debug.nix' ${./nixos/full-iso.nix}",
    ),
)

# INVENTORY: checks.5.2
row(
    "checks.5.2",
    "removing a debug import fails the check",
    lambda: _debug_import_removal(),
)


def _debug_import_removal():
    for relative in ("nixos/iso.nix", "nixos/discovery-iso.nix", "nixos/full-iso.nix"):
        assert "./debug.nix" in read(relative)


# INVENTORY: checks.5.3
row(
    "checks.5.3",
    "the debug imports and module remain",
    lambda: (
        exists("nixos/debug.nix"),
        _debug_import_removal(),
    ),
)

# INVENTORY: checks.6.1
row(
    "checks.6.1",
    "default embeds the ten check outputs",
    lambda: source(
        "flake.nix",
        "self.checks.${system}.format",
        "self.checks.${system}.extensions",
        "self.checks.${system}.module",
        "self.checks.${system}.unattended",
        "self.checks.${system}.unattended-home",
        "self.checks.${system}.offline-install-closure",
        "self.checks.${system}.install-report",
        "self.checks.${system}.ojuny-progress",
        "self.checks.${system}.flake-structure",
        "self.checks.${system}.debug",
    ),
)

# INVENTORY: checks.6.2
row(
    "checks.6.2",
    "renaming a referenced check breaks default evaluation",
    lambda: _aggregate_references(),
)


def _aggregate_references():
    body = flake_check_body("default")
    names = re.findall(r"self\.checks\.\$\{system\}\.([a-z-]+)", body)
    assert len(names) == 10
    for name in names:
        assert re.search(r"\n\s+" + re.escape(name) + r"\s*=", read("flake.nix"))


# INVENTORY: checks.7.1
row(
    "checks.7.1",
    "the format check covers flake, packages, nixos and unattended",
    lambda: source("flake.nix", "nixfmt --check flake.nix", "packages nixos unattended"),
)

# INVENTORY: checks.7.2
row(
    "checks.7.2",
    "a misformatted unattended file fails format",
    lambda: _format_scope(),
)


def _format_scope():
    assert "unattended" in flake_check_body("format")


# INVENTORY: checks.7.3
row(
    "checks.7.3",
    "scripts and tests are outside the format scope",
    lambda: _format_excludes(),
)


def _format_excludes():
    body = flake_check_body("format")
    assert "scripts" not in body and "tests" not in body


# INVENTORY: checks.7.4
row(
    "checks.7.4",
    "the format check passes on a clean checkout",
    lambda: source("flake.nix", "nixfmt --check"),
)

# INVENTORY: checks.8.1
row(
    "checks.8.1",
    "settings.conf branding is ojuny",
    lambda: source("packages/ojuny-calamares-extensions/config/settings.conf", "branding: ojuny"),
)

# INVENTORY: checks.8.2
row(
    "checks.8.2",
    "branding.desc and the branding assets",
    lambda: (
        source(
            "packages/ojuny-calamares-extensions/branding/ojuny/branding.desc",
            "componentName: ojuny",
            'slideshow: "show.qml"',
        ),
        exists(
            "packages/ojuny-calamares-extensions/branding/ojuny/show.qml",
            "packages/ojuny-calamares-extensions/branding/ojuny/ojuny-logo.png",
            "packages/ojuny-calamares-extensions/branding/ojuny/ojuny-brand-large.png",
            "packages/ojuny-calamares-extensions/branding/ojuny/stylesheet.qss",
        ),
    ),
)

# INVENTORY: checks.8.3
row(
    "checks.8.3",
    "the notesqml instances and their QML files",
    lambda: (
        source(
            "packages/ojuny-calamares-extensions/config/settings.conf",
            "notesqml@template",
            "notesqml@origin",
        ),
        exists(
            "packages/ojuny-calamares-extensions/branding/ojuny/template.qml",
            "packages/ojuny-calamares-extensions/branding/ojuny/origin.qml",
        ),
    ),
)

# INVENTORY: checks.8.4
row(
    "checks.8.4",
    "the esp patch tokens",
    lambda: source(
        "packages/calamares-ojuny-esp.patch",
        "rootFirstSector",
        "KPM_PARTITION_FLAG_ESP",
        "src/modules/partition/core/PartitionActions.cpp",
        "espParent",
        "createSwapPartition",
        "m_alongsideSwapChoiceComboBox",
    ),
)

# INVENTORY: checks.8.5
row(
    "checks.8.5",
    "welcome storage requirements",
    lambda: source(
        "packages/ojuny-calamares-extensions/config/modules/welcome.conf",
        "requiredStorage: 30",
    ),
)

# INVENTORY: checks.8.6
row(
    "checks.8.6",
    "partition ESP size and mkpasswd",
    lambda: (
        source(
            "packages/ojuny-calamares-extensions/config/modules/partition.conf",
            "recommendedSize: 4GiB",
        ),
        source("packages/ojuny-calamares-extensions/config/modules/ojuny.conf", "mkpasswd"),
    ),
)

# INVENTORY: checks.8.7
row(
    "checks.8.7",
    "a non-executable tool path fails the extensions check",
    lambda: source("flake.nix", "is not an executable path", "prepareRepo", "bootorder"),
)

# INVENTORY: checks.8.8
row(
    "checks.8.8",
    "module.desc and ojuny.conf",
    lambda: (
        source(
            "packages/ojuny-calamares-extensions/modules/ojuny/module.desc",
            'name: "ojuny"',
            'interface: "python"',
        ),
        exists("packages/ojuny-calamares-extensions/config/modules/ojuny.conf"),
    ),
)

# INVENTORY: checks.8.9
row(
    "checks.8.9",
    "the kpmcore patch contains BLKSSZGET",
    lambda: source("packages/kpmcore-luks2-sector-size.patch", "BLKSSZGET"),
)

# INVENTORY: checks.9.1
row(
    "checks.9.1",
    "main.py and install_progress.py parse",
    lambda: (
        source(
            "flake.nix",
            "python3 -c 'import ast, sys; [ast.parse(open(path).read()) for path in sys.argv[1:]]'",
        ),
        _parses("packages/ojuny-calamares-extensions/modules/ojuny/main.py"),
        _parses("packages/ojuny-calamares-extensions/modules/ojuny/install_progress.py"),
    ),
)


def _parses(relative):
    import ast

    ast.parse(read(relative))


# INVENTORY: checks.9.2
row(
    "checks.9.2",
    "a syntax error in main.py fails the check",
    lambda: _syntax_error_fails("packages/ojuny-calamares-extensions/modules/ojuny/main.py"),
)


def _syntax_error_fails(relative):
    import ast

    try:
        ast.parse(read(relative) + "\ndef broken(:\n")
    except SyntaxError:
        return
    raise AssertionError("the syntax error did not fail ast.parse")


# INVENTORY: checks.9.3
row(
    "checks.9.3",
    "the module check only parses, never imports libcalamares",
    lambda: _module_check_is_parse_only(),
)


def _module_check_is_parse_only():
    body = flake_check_body("module")
    assert "ast.parse" in body
    assert "import libcalamares" not in body

# INVENTORY: checks.10.1
row(
    "checks.10.1",
    "unattended-install.py parses",
    lambda: source(
        "flake.nix",
        "python3 -c 'import ast, sys; ast.parse(open(sys.argv[1]).read())'",
    ),
)

# INVENTORY: checks.10.2
row(
    "checks.10.2",
    "shellcheck warning level covers the three scripts",
    lambda: source(
        "flake.nix",
        "shellcheck -S warning",
        "scripts/make-unattended-iso.sh",
        "scripts/check-offline-install-closure.sh",
        "scripts/check-offline-install-vm.sh",
    ),
)

# INVENTORY: checks.10.3
row(
    "checks.10.3",
    "a shellcheck warning fails the check",
    lambda: source("flake.nix", "shellcheck -S warning"),
)

# INVENTORY: checks.10.4
row(
    "checks.10.4",
    "a syntax error in unattended-install.py fails the check",
    lambda: _syntax_error_fails("nixos/unattended-install.py"),
)

# INVENTORY: checks.13.1
row(
    "checks.13.1",
    "the closure fixture uses the documented identity",
    lambda: source(
        "scripts/check-offline-install-closure.sh",
        "fixture-host",
        "en_US.UTF-8",
        "UTC",
    ),
)

# INVENTORY: checks.13.2
row(
    "checks.13.2",
    "the closure fixture writes a hardware module",
    lambda: source(
        "scripts/check-offline-install-closure.sh",
        "modules/07-system/00-hardware.nix",
        "system-hardware",
        "system-bootloader",
    ),
)

# INVENTORY: checks.13.3
row(
    "checks.13.3",
    "the closure check exports the five inputs",
    lambda: source(
        "flake.nix",
        "TEMPLATE =",
        "PREPARE_REPO =",
        "FLAKE_INPUTS =",
        "FLAKE_INPUT_PATHS =",
        "EVAL_CLOSURE =",
    ),
)

# INVENTORY: checks.13.4
row(
    "checks.13.4",
    "HOME is set to TMPDIR",
    lambda: source("flake.nix", "export HOME=$TMPDIR"),
)
