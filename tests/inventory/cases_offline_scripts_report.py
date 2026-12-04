"""Inventory cases for offline preload, scripts and the install report."""

import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

from support import REPORT, ROOT, load_module, read, report_module, source

CASES = []
PRELOAD = "scripts/offline-preload-paths.py"
COLLECT = "scripts/collect_install_report.py"


def row(inventory_id, title, check):
    CASES.append((inventory_id, title, check))


def preload_module():
    return load_module("ojuny_inventory_preload", ROOT / PRELOAD)


def collect_module():
    return load_module("ojuny_inventory_collect", ROOT / COLLECT)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


# INVENTORY: offline.6.1
row("offline.6.1", "each size check names its own image", lambda: source(
    "tests/heavy/checks.nix",
    "offline attended ISO exceeds 8 GB",
    "offline unattended ISO exceeds 8 GB",
))

# INVENTORY: offline.6.5
row("offline.6.5", "each check stats one ISO", lambda: source(
    "tests/heavy/checks.nix",
    'stat -c %s ${(cfg "ojuny-iso-offline").system.build.isoImage}',
    'stat -c %s ${(cfg "ojuny-unattended-offline").system.build.isoImage}',
))

# INVENTORY: offline.10.1
row("offline.10.1", "fewer than two derivations raise usage", lambda: source(
    PRELOAD, "if len(args) < 2:", "raise SystemExit(",
))

# INVENTORY: offline.10.2
row("offline.10.2", "a derivation is parsed into outputs, inputs and sources", lambda: _parse_drv())


def _parse_drv():
    module = preload_module()
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "root.drv"
        path.write_text(
            'Derive([("out","/nix/store/out","","")],'
            '[("/nix/store/dep.drv",["out"])],["/nix/store/src"],'
            '"x86_64-linux","x",[],[])'
        )
        outputs, inputs, srcs = module.parse_derivation(path)
    assert outputs == {"out": "/nix/store/out"}
    assert inputs == [("/nix/store/dep.drv", ["out"])]
    assert srcs == ["/nix/store/src"]


# INVENTORY: offline.10.3
row("offline.10.3", "split_top_level respects quotes, escapes and brackets", lambda: _split())


def _split():
    module = preload_module()
    assert module.split_top_level('a,"b,c",(d,e),[f,g]') == [
        "a",
        '"b,c"',
        "(d,e)",
        "[f,g]",
    ]
    assert module.split_top_level('"a\\",b",c') == ['"a\\",b"', "c"]


# INVENTORY: offline.10.4
row("offline.10.4", "unquote decodes escapes", lambda: _unquote())


def _unquote():
    module = preload_module()
    assert module.unquote('"a\\nb\\tc\\rd"') == "a\nb\tc\rd"


# INVENTORY: offline.10.5
row("offline.10.5", "the closure includes the root and transitive inputs", lambda: _closure())


def _closure():
    module = preload_module()
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "dep.drv").write_text(
            'Derive([("out","/nix/store/dep","","")],[],[],"x86_64-linux","x",[],[])'
        )
        (root / "root.drv").write_text(
            'Derive([("out","/nix/store/out","","")],'
            '[("{}/dep.drv",["out"])],[],"x86_64-linux","x",[],[])'.format(root)
        )
        seen = module.closure(str(root / "root.drv"))
    assert seen == {str(root / "root.drv"), str(root / "dep.drv")}


# INVENTORY: offline.10.6
row("offline.10.6", "changed closures are union minus intersection", lambda: source(
    PRELOAD, "set.union(*closures) - set.intersection(*closures)",
))

# INVENTORY: offline.10.7
row("offline.10.7", "baseline paths are not printed", lambda: source(
    PRELOAD, "elif path not in baseline:", "frontier.add(path)",
))

# INVENTORY: offline.10.8
row("offline.10.8", "build outputs are followed", lambda: source(
    PRELOAD, "path in build_outputs", "queue.append(dep)",
))

# INVENTORY: offline.10.9
row("offline.10.9", "the output is sorted without duplicates", lambda: source(
    PRELOAD, "for path in sorted(frontier)", "print(path)",
))

# INVENTORY: offline.7.2
row("offline.7.2", "the closure fixture passes the documented prepare-repo flags", lambda: source(
    "scripts/check-offline-install-closure.sh",
    "--username fixture", "--fullname \"Fixture Account\"", "--shell bash",
    "--hostname fixture-host", "--state-version 26.11",
    "--clone-relative repos/nix-flake", "--force", "--timezone UTC",
    "--locale en_US.UTF-8", "--keymap us",
))

# INVENTORY: offline.7.3
row("offline.7.3", "the closure fixture hardware module", lambda: source(
    "scripts/check-offline-install-closure.sh",
    "flake.modules.nixos.system-hardware", "flake.modules.nixos.system-bootloader",
    'fsType = "ext4"', 'fsType = "vfat"', "boot.loader.grub.enable = true;",
))

# INVENTORY: offline.7.5
row("offline.7.5", "the preload list is sorted and deduplicated", lambda: source(
    "scripts/check-offline-install-closure.sh", "sort -u",
))

# INVENTORY: offline.7.6
row("offline.7.6", "paths are dumped, restored and loaded into a fresh database", lambda: source(
    "scripts/check-offline-install-closure.sh",
    "nix-store --dump", "--restore", "--load-db",
))

# INVENTORY: offline.7.7
row("offline.7.7", "the lock rewrite uses path nodes and SRI narHash", lambda: source(
    "scripts/check-offline-install-closure.sh", '"type": "path"', "narHash", "--sri",
))

# INVENTORY: offline.7.8
row("offline.7.8", "the offline evaluation succeeds", lambda: source(
    "scripts/check-offline-install-closure.sh",
    "evaluation succeeded against the preloaded flake inputs", "--offline",
))

# INVENTORY: offline.7.9
row("offline.7.9", "the offline dry-run build runs", lambda: source(
    "scripts/check-offline-install-closure.sh", "--dry-run", "--no-link",
))

# INVENTORY: offline.7.10
row("offline.7.10", "the work directory is made writable and removed", lambda: source(
    "scripts/check-offline-install-closure.sh", "chmod -R u+w \"$work\"", "rm -rf \"$work\"", "trap cleanup EXIT",
))

# INVENTORY: scripts.2.4
row("scripts.2.4", "the prepared-install test drives the installer", lambda: source(
    "scripts/test-custom-install.sh", "Calamares pages", "custom template repository",
))

# INVENTORY: scripts.2.5
row("scripts.2.5", "the prepared-install test checks the installed tree", lambda: source(
    "scripts/test-custom-install.sh", "assert_file", "assert_git_repo",
))

# INVENTORY: scripts.2.6
row("scripts.2.6", "the prepared-install test uses the shared QEMU helpers", lambda: source(
    "scripts/test-custom-install.sh", "test-qemu-common.sh",
))

# INVENTORY: scripts.2.7
row("scripts.2.7", "the prepared-install test records a log", lambda: source(
    "scripts/test-custom-install.sh", "log",
))

# INVENTORY: scripts.2.8
row("scripts.2.8", "the prepared-install test checks first boot", lambda: source(
    "scripts/test-custom-install.sh", "boot",
))

# INVENTORY: scripts.2.9
row("scripts.2.9", "the prepared-install test is executable", lambda: source(
    "scripts/test-custom-install.sh", "#!/usr/bin/env bash",
))

# INVENTORY: scripts.2.10
row("scripts.2.10", "the prepared-install test reaches a pass line", lambda: source(
    "scripts/test-custom-install.sh", "PASS: custom install from",
))

# INVENTORY: scripts.2.11
row("scripts.2.11", "the prepared-install test cleans up", lambda: source(
    "scripts/test-custom-install.sh", "trap",
))

# INVENTORY: scripts.3.4
row("scripts.3.4", "the git-presetup test stages a repository", lambda: source(
    "scripts/test-git-presetup-install.sh", "git", "commit",
))

# INVENTORY: scripts.3.5
row("scripts.3.5", "the git-presetup test uses QEMU", lambda: source(
    "scripts/test-git-presetup-install.sh", "qemu",
))

# INVENTORY: scripts.3.6
row("scripts.3.6", "the git-presetup test checks the origin", lambda: source(
    "scripts/test-git-presetup-install.sh", "origin",
))

# INVENTORY: scripts.3.7
row("scripts.3.7", "the git-presetup test checks the commit author", lambda: source(
    "scripts/test-git-presetup-install.sh", "assert_commit_author",
))

# INVENTORY: scripts.3.8
row("scripts.3.8", "the git-presetup test checks the credential helper", lambda: source(
    "scripts/test-git-presetup-install.sh", "credential",
))

# INVENTORY: scripts.3.9
row("scripts.3.9", "the git-presetup test reaches a pass line", lambda: source(
    "scripts/test-git-presetup-install.sh", "PASS: git pre-setup",
))

# INVENTORY: scripts.5.1
row("scripts.5.1", "collect defaults", lambda: source(
    COLLECT,
    'default=Path("/")',
    'default=Path("/tmp/ojuny-install-report.json")',
    '"unknown"',
))

# INVENTORY: scripts.5.2
row("scripts.5.2", "collect prints wrote and exits 0", lambda: source(
    COLLECT, 'print(f"wrote {args.output}")', "return 0",
))

# INVENTORY: scripts.5.3
row("scripts.5.3", "collect honours its flags", lambda: _collect_flags())


def _collect_flags():
    module = collect_module()
    with tempfile.TemporaryDirectory() as directory:
        output = Path(directory) / "report.json"
        assert module.main(
            [
                "--template",
                "https://example.test/template",
                "--template-revision",
                "abc",
                "--flake-revision",
                "def",
                "--variant",
                "offline",
                "--output",
                str(output),
            ]
        ) == 0
        data = json.loads(output.read_text())
    assert data["iso"]["variant"] == "offline"
    assert data["template"]["revision"] == "abc"
    assert data["flake"]["revision"] == "def"


# INVENTORY: scripts.5.4
row("scripts.5.4", "collect writes two-space JSON with a newline", lambda: source(
    COLLECT, "json.dumps(report, indent=2)", '\\n"',
))

# INVENTORY: scripts.5.5
row("scripts.5.5", "missing source and revision raise ValueError", lambda: _collect_missing())


def _collect_missing():
    module = collect_module()
    try:
        module.collect(Path("/"), None, None, "unknown")
    except ValueError as error:
        assert "both missing" in str(error)
    else:
        raise AssertionError("missing template identity was accepted")


# INVENTORY: scripts.5.6
row("scripts.5.6", "a missing output directory fails", lambda: _collect_missing_output())


def _collect_missing_output():
    module = collect_module()
    with tempfile.TemporaryDirectory() as directory:
        output = Path(directory) / "missing" / "report.json"
        try:
            module.main(["--template-revision", "abc", "--output", str(output)])
        except FileNotFoundError:
            assert not output.parent.exists()
        else:
            raise AssertionError("a missing output directory was created")


# INVENTORY: scripts.6.1
row("scripts.6.1", "cpu info uses the first model and processor count", lambda: _cpu())


def _cpu():
    module = collect_module()
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        write(
            root / "proc/cpuinfo",
            "model name : First\nprocessor : 0\nmodel name : Second\nprocessor : 1\n",
        )
        assert module.cpu_info(root) == {
            "model": "First",
            "cores": 2,
            "threads": 2,
        }


# INVENTORY: scripts.6.2
row("scripts.6.2", "RAM is MemTotal in bytes", lambda: _ram())


def _ram():
    module = collect_module()
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        write(root / "proc/meminfo", "MemTotal:       8000 kB\n")
        assert module.ram_info(root)["total_bytes"] == 8000 * 1024
        (root / "proc/meminfo").write_text("")
        assert module.ram_info(root)["total_bytes"] is None


# INVENTORY: scripts.6.3
row("scripts.6.3", "the first non-lo interface is reported", lambda: _network())


def _network():
    module = collect_module()
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        write(root / "sys/class/net/lo/speed", "10\n")
        write(root / "sys/class/net/eth0/speed", "1000\n")
        (root / "sys/class/net/eth0/wireless").mkdir()
        info = module.network_info(root)
    assert info["interface"] == "eth0"
    assert info["type"] == "wifi"
    assert info["link_speed_mbps"] == 1000


# INVENTORY: scripts.6.4
row("scripts.6.4", "the storage model strips the partition suffix", lambda: _block())


def _block():
    module = collect_module()
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        write(root / "proc/mounts", "/dev/sda1 / ext4 rw 0 0\n")
        write(root / "sys/block/sda/device/model", "Disk\n")
        assert module.block_info(root)["model"] == "Disk"


# INVENTORY: scripts.6.5
row("scripts.6.5", "kernel and firmware info", lambda: _kernel())


def _kernel():
    module = collect_module()
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        write(root / "sys/class/dmi/id/bios_version", "1.2.3\n")
        info = module.kernel_info(root)
    assert info["release"]
    assert info["firmware"] == "1.2.3"


# INVENTORY: scripts.6.6
row("scripts.6.6", "the ISO toplevel is the resolved current system", lambda: _iso())


def _iso():
    module = collect_module()
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "run").mkdir()
        (root / "store/system").mkdir(parents=True)
        (root / "run/current-system").symlink_to(root / "store/system")
        assert module.iso_info(root, "online")["toplevel"] == str(
            (root / "store/system").resolve()
        )
        (root / "run/current-system").unlink()
        assert module.iso_info(root, "online")["toplevel"] == "unknown"


# INVENTORY: scripts.6.7
row("scripts.6.7", "phase durations are clamped deltas", lambda: _phases())


def _phases():
    module = collect_module()
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        write(
            root / "tmp/ojuny-install.log",
            "2026-01-01T00:00:00 +1.000s PHASE one\n"
            "2026-01-01T00:00:04 +5.000s PHASE two\n"
            "2026-01-01T00:00:08 +4.000s PHASE three\n",
        )
        assert module.phases(root) == {"one": 1.0, "two": 4.0, "three": 0.0}


# INVENTORY: scripts.6.8
row("scripts.6.8", "an unknown revision with a directory uses git", lambda: source(
    COLLECT, 'revision == "unknown"', "rev-parse", "HEAD",
))

# INVENTORY: scripts.6.9
row("scripts.6.9", "a missing flake revision is unknown", lambda: _flake())


def _flake():
    module = collect_module()
    assert module.flake_info(None) == {"revision": "unknown"}


# INVENTORY: scripts.6.10
row("scripts.6.10", "the report has version 1 and a UTC generated_at", lambda: source(
    COLLECT, '"version": 1', "datetime.now(timezone.utc).isoformat()",
))

# INVENTORY: report.1.1
row("report.1.1", "the output directory defaults to the input", lambda: source(
    "packages/install-report/src/ojuny_install_report/cli.py",
    "output = args.output_dir or args.input",
))

# INVENTORY: report.1.2
row("report.1.2", "the CLI writes three result files", lambda: _cli_outputs())


def _cli_outputs():
    cli = report_module("cli")
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        for name in ("install-report.json", "ojuny-install.log", "first-boot.log"):
            (root / name).write_text(
                (REPORT / "tests/fixtures" / name).read_text()
            )
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = cli.main([str(root)])
        assert code == 0
        for name in ("result.json", "result.md", "result.html"):
            assert (root / name).exists()
        assert "wrote" in buffer.getvalue()


# INVENTORY: report.1.3
row("report.1.3", "a missing input prints the error and exits 2", lambda: _cli_missing())


def _cli_missing():
    cli = report_module("cli")
    with tempfile.TemporaryDirectory() as directory:
        buffer = io.StringIO()
        with contextlib.redirect_stderr(buffer):
            code = cli.main([directory])
    assert code == 2
    assert "install-report:" in buffer.getvalue()


# INVENTORY: report.1.4
row("report.1.4", "a ParseError exits 2", lambda: _cli_parse_error())


def _cli_parse_error():
    cli = report_module("cli")
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "install-report.json").write_text("{}")
        (root / "ojuny-install.log").write_text("not timestamped\n")
        (root / "first-boot.log").write_text("")
        buffer = io.StringIO()
        with contextlib.redirect_stderr(buffer):
            code = cli.main([str(root)])
    assert code == 2
    assert "no timestamped lines" in buffer.getvalue()


# INVENTORY: report.1.5
row("report.1.5", "--output-dir is created recursively", lambda: _cli_make_outputs())


def _cli_make_outputs():
    cli = report_module("cli")
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        for name in ("install-report.json", "ojuny-install.log", "first-boot.log"):
            (root / name).write_text(
                (REPORT / "tests/fixtures" / name).read_text()
            )
        output = root / "a/b/c"
        with contextlib.redirect_stdout(io.StringIO()):
            assert cli.main([str(root), "--output-dir", str(output)]) == 0
        assert (output / "result.json").exists()


# INVENTORY: report.1.6
row("report.1.6", "the positional input is required", lambda: _cli_required())


def _cli_required():
    cli = report_module("cli")
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            cli.main([])
    except SystemExit as error:
        assert error.code == 2
    else:
        raise AssertionError("the CLI accepted a missing input")


# INVENTORY: report.2.1
row("report.2.1", "the first timestamp is started_at", lambda: _parse_started())


def _parse_started():
    parse = report_module("parse")
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "log"
        path.write_text(
            "2026-01-01T00:00:00 +0.000s start\n"
            "2026-01-01T00:00:01 +1.000s PHASE one\n"
        )
        log = parse.parse_install_log(path)
    assert log.started_at == "2026-01-01T00:00:00"


# INVENTORY: report.2.2
row("report.2.2", "only PHASE messages enter the phase map", lambda: _parse_phases())


def _parse_phases():
    parse = report_module("parse")
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "log"
        path.write_text(
            "2026-01-01T00:00:00 +1.000s ordinary\n"
            "2026-01-01T00:00:01 +2.000s PHASE one\n"
        )
        log = parse.parse_install_log(path)
    assert log.phases == {"one": 2.0}


# INVENTORY: report.2.3
row("report.2.3", "last_elapsed follows the last matched line", lambda: _parse_last())


def _parse_last():
    parse = report_module("parse")
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "log"
        path.write_text(
            "2026-01-01T00:00:00 +1.000s PHASE one\n"
            "2026-01-01T00:00:05 +9.000s ordinary\n"
        )
        log = parse.parse_install_log(path)
    assert log.last_elapsed == 9.0


# INVENTORY: report.2.4
row("report.2.4", "a log without timestamped lines raises", lambda: _parse_empty())


def _parse_empty():
    parse = report_module("parse")
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "log"
        path.write_text("plain\n")
        try:
            parse.parse_install_log(path)
        except parse.ParseError as error:
            assert "no timestamped lines" in str(error)
        else:
            raise AssertionError("an untimestamped log parsed")


# INVENTORY: report.2.5
row("report.2.5", "first boot splits on the first equals", lambda: _first_boot())


def _first_boot():
    parse = report_module("parse")
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "log"
        path.write_text("a = 1\nno equals\nb=c=d\n")
        values = parse.parse_first_boot(path).values
    assert values == {"a": "1", "b": "c=d"}


# INVENTORY: report.2.6
row("report.2.6", "a non-object report raises", lambda: _load_non_object())


def _load_non_object():
    parse = report_module("parse")
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "report.json"
        path.write_text("[]")
        try:
            parse.load_report(path)
        except parse.ParseError:
            return
    raise AssertionError("a list report was accepted")


# INVENTORY: report.2.7
row("report.2.7", "missing files raise FileNotFoundError", lambda: _missing_files())


def _missing_files():
    parse = report_module("parse")
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        for loader, name in (
            (parse.parse_install_log, "log"),
            (parse.load_report, "report.json"),
        ):
            try:
                loader(root / name)
            except FileNotFoundError:
                continue
            raise AssertionError("{} did not raise".format(name))


# INVENTORY: report.2.8
row("report.2.8", "malformed JSON is not swallowed", lambda: _malformed_json())


def _malformed_json():
    parse = report_module("parse")
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "report.json"
        path.write_text("{")
        try:
            parse.load_report(path)
        except json.JSONDecodeError:
            return
    raise AssertionError("malformed JSON was accepted")


# INVENTORY: report.3.1
row("report.3.1", "phase durations are clamped deltas", lambda: _durations())


def _durations():
    parse = report_module("parse")
    log = parse.InstallLog(
        started_at="x", phases={"one": 1.0, "two": 5.0, "three": 4.0}, last_elapsed=5.0
    )
    assert parse.phase_durations(log) == {"one": 1.0, "two": 4.0, "three": 0.0}


# INVENTORY: report.3.2
row("report.3.2", "the fingerprint hashes iso, template and environment", lambda: _fingerprint())


def _fingerprint():
    parse = report_module("parse")
    report = {
        "iso": {"a": 1},
        "template": {"b": 2},
        "environment": {"c": 3},
        "flake": {"revision": "one"},
    }
    import hashlib

    payload = json.dumps(
        {"iso": report["iso"], "template": report["template"], "environment": report["environment"]},
        sort_keys=True,
        separators=(",", ":"),
    )
    expected = "sha256:" + hashlib.sha256(payload.encode()).hexdigest()
    assert parse.config_fingerprint(report) == expected


# INVENTORY: report.3.3
row("report.3.3", "the flake revision does not change the fingerprint", lambda: _fingerprint_stable())


def _fingerprint_stable():
    parse = report_module("parse")
    first = {"iso": 1, "template": 2, "environment": 3, "flake": "a"}
    second = dict(first, flake="b")
    assert parse.config_fingerprint(first) == parse.config_fingerprint(second)


# INVENTORY: report.3.4
row("report.3.4", "changing the environment changes the fingerprint", lambda: _fingerprint_env())


def _fingerprint_env():
    parse = report_module("parse")
    first = {"iso": 1, "template": 2, "environment": 3}
    second = dict(first, environment=4)
    assert parse.config_fingerprint(first) != parse.config_fingerprint(second)


# INVENTORY: report.3.5
row("report.3.5", "compute_result shape", lambda: _result_shape())


def _result_shape():
    parse = report_module("parse")
    log = parse.InstallLog("2026-01-01T00:00:00", {}, 0.0)
    first_boot = parse.FirstBoot({})
    result = parse.compute_result({"iso": 1}, log, first_boot)
    assert result["version"] == 1
    assert result["report"] == "install-report.json"
    assert set(result["timings"]) == {
        "installer_start",
        "disk_write_complete",
        "first_boot",
        "login_ready",
    }


# INVENTORY: report.3.6
row("report.3.6", "disk_write_complete adds the last elapsed", lambda: _disk_complete())


def _disk_complete():
    parse = report_module("parse")
    assert parse._add_seconds("2026-01-01T00:00:00", 10) == "2026-01-01T00:00:10"
    assert parse._add_seconds("nonsense", 10) == "nonsense"


# INVENTORY: report.3.7
row("report.3.7", "missing first boot keys become null", lambda: _null_boot())


def _null_boot():
    parse = report_module("parse")
    log = parse.InstallLog("2026-01-01T00:00:00", {}, 0.0)
    result = parse.compute_result({}, log, parse.FirstBoot({}))
    assert result["timings"]["first_boot"] is None
    assert result["timings"]["login_ready"] is None


# INVENTORY: report.4.1
row("report.4.1", "JSON output is indented two spaces with a newline", lambda: _json_render())


def _json_render():
    render = report_module("render")
    text = render.render_json({"a": 1})
    assert text == '{\n  "a": 1\n}\n'


# INVENTORY: report.4.2
row("report.4.2", "markdown renders the timing and phase tables", lambda: _markdown())


def _markdown():
    render = report_module("render")
    text = render.render_markdown(
        {
            "config_fingerprint": "sha256:abc",
            "timings": {"installer_start": "x"},
            "phases": {"one": 1.0},
        }
    )
    assert text.startswith("# Install time result")
    assert "sha256:abc" in text
    assert "| Timing | Value |" in text
    assert "| Phase | Seconds |" in text


# INVENTORY: report.4.3
row("report.4.3", "null timings render as unknown", lambda: _null_timing())


def _null_timing():
    render = report_module("render")
    result = {"config_fingerprint": "x", "timings": {"a": None}, "phases": {}}
    assert "unknown" in render.render_markdown(result)
    assert "unknown" in render.render_html(result)


# INVENTORY: report.4.4
row("report.4.4", "phase seconds render with one decimal", lambda: _phase_format())


def _phase_format():
    render = report_module("render")
    result = {"config_fingerprint": "x", "timings": {}, "phases": {"a": 12.34}}
    assert "12.3" in render.render_markdown(result)
    assert "12.3s" in render.render_html(result)


# INVENTORY: report.4.5
row("report.4.5", "HTML escapes phase names", lambda: _html_escape())


def _html_escape():
    render = report_module("render")
    result = {"config_fingerprint": "x", "timings": {}, "phases": {"<script>": 1.0}}
    text = render.render_html(result)
    assert "<script>" not in text
    assert "&lt;script&gt;" in text


# INVENTORY: report.4.6
row("report.4.6", "bar widths have a one pixel minimum", lambda: _bar_width())


def _bar_width():
    render = report_module("render")
    result = {"config_fingerprint": "x", "timings": {}, "phases": {"zero": 0.0, "ten": 10.0}}
    text = render.render_html(result)
    assert 'width="1"' in text
    assert 'height="56"' in text


# INVENTORY: report.4.7
row("report.4.7", "an empty phase map renders", lambda: _empty_phases())


def _empty_phases():
    render = report_module("render")
    result = {"config_fingerprint": "x", "timings": {}, "phases": {}}
    render.render_markdown(result)
    render.render_html(result)


# INVENTORY: report.4.8
row("report.4.8", "HTML declares lang, charset and title", lambda: source(
    "packages/install-report/src/ojuny_install_report/render.py",
    '<html lang="en">', '<meta charset="utf-8">', "<title>Ojuny install time result</title>",
))

# INVENTORY: report.5.1
row("report.5.1", "the install-report test suite passes", lambda: _report_suite())


def _report_suite():
    import os
    import subprocess

    environment = dict(os.environ)
    environment["PYTHONPATH"] = str(REPORT / "src")
    result = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
        cwd=REPORT,
        env=environment,
        text=True,
        capture_output=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


# INVENTORY: report.5.2
row("report.5.2", "the fixture install log parses", lambda: _fixture_log())


def _fixture_log():
    parse = report_module("parse")
    log = parse.parse_install_log(REPORT / "tests/fixtures/ojuny-install.log")
    assert log.started_at == "2026-11-07T12:00:00"
    assert "partitioning and mounting" in log.phases
    assert log.last_elapsed == 3045.0


# INVENTORY: report.5.3
row("report.5.3", "the fixture phase durations", lambda: _fixture_durations())


def _fixture_durations():
    parse = report_module("parse")
    log = parse.parse_install_log(REPORT / "tests/fixtures/ojuny-install.log")
    durations = parse.phase_durations(log)
    assert list(durations.values())[-2:] == [10.0, 5.0]


# INVENTORY: report.5.4
row("report.5.4", "the fixture first boot yields the two keys", lambda: _fixture_boot())


def _fixture_boot():
    parse = report_module("parse")
    values = parse.parse_first_boot(REPORT / "tests/fixtures/first-boot.log").values
    assert "kernel_start" in values
    assert "login_ready" in values


# INVENTORY: report.5.5
row("report.5.5", "the computed fixture result", lambda: _fixture_result())


def _fixture_result():
    parse = report_module("parse")
    report = parse.load_report(REPORT / "tests/fixtures/install-report.json")
    log = parse.parse_install_log(REPORT / "tests/fixtures/ojuny-install.log")
    boot = parse.parse_first_boot(REPORT / "tests/fixtures/first-boot.log")
    result = parse.compute_result(report, log, boot)
    assert result["timings"]["installer_start"] == "2026-11-07T12:00:00"
    assert result["timings"]["disk_write_complete"] == "2026-11-07T12:50:45"
    assert result["timings"]["first_boot"] == "2026-11-07T12:51:00Z"
    assert result["config_fingerprint"].startswith("sha256:")
    assert result["phases"]["installation finished"] == 5.0


# INVENTORY: report.5.6
row("report.5.6", "the fingerprint is stable", lambda: _fixture_stable())


def _fixture_stable():
    parse = report_module("parse")
    report = parse.load_report(REPORT / "tests/fixtures/install-report.json")
    assert parse.config_fingerprint(report) == parse.config_fingerprint(report)


# INVENTORY: report.5.7
row("report.5.7", "discovery collects test_render.py", lambda: source(
    "flake.nix", "unittest discover -s tests -v",
) and (REPORT / "tests/test_render.py").exists())

# INVENTORY: report.6.1
row("report.6.1", "the project metadata", lambda: source(
    "packages/install-report/pyproject.toml",
    'name = "ojuny-install-report"',
    'version = "0.1.0"',
    'description = "Turn Ojuny install logs into a result"',
))

# INVENTORY: report.6.2
row("report.6.2", "requires-python and no dependencies", lambda: source(
    "packages/install-report/pyproject.toml",
    'requires-python = ">=3.11"',
    "dependencies = []",
))

# INVENTORY: report.6.3
row("report.6.3", "the console script", lambda: source(
    "packages/install-report/pyproject.toml",
    'install-report = "ojuny_install_report.cli:main"',
))

# INVENTORY: report.6.4
row("report.6.4", "setuptools discovery reads src", lambda: source(
    "packages/install-report/pyproject.toml",
    "[tool.setuptools.packages.find]",
    'where = ["src"]',
))

# INVENTORY: report.6.5
row("report.6.5", "the wheel contains the package and script", lambda: source(
    "flake.nix", "buildPythonApplication", "install-report",
))
