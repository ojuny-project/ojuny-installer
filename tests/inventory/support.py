"""Helpers for the compiler-builder inventory tests."""

import ast
import importlib.util
import json
import os
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MAIN = ROOT / "packages/ojuny-calamares-extensions/modules/ojuny/main.py"
UNATTENDED = ROOT / "nixos/unattended-install.py"
CALAMARES = ROOT / "packages/ojuny-calamares-extensions"
REPORT = ROOT / "packages/install-report"


def read(relative):
    return (ROOT / relative).read_text()


def source(relative, *needles):
    text = read(relative)
    missing = [needle for needle in needles if needle not in text]
    assert not missing, "{} is missing {}".format(relative, missing)


def absent(relative, *needles):
    text = read(relative)
    present = [needle for needle in needles if needle in text]
    assert not present, "{} unexpectedly contains {}".format(relative, present)


def matches(relative, pattern, flags=0):
    text = read(relative)
    assert re.search(pattern, text, flags), "{} does not match {!r}".format(
        relative, pattern
    )


def exists(*paths):
    missing = [path for path in paths if not (ROOT / path).exists()]
    assert not missing, "missing paths: {}".format(missing)


def parses(relative):
    ast.parse(read(relative))


def load_module(name, path, stubs=None):
    for stub_name, stub in (stubs or {}).items():
        sys.modules.setdefault(stub_name, stub)
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def libcalamares_stub():
    root = types.ModuleType("libcalamares")
    utils = types.ModuleType("libcalamares.utils")
    job = types.ModuleType("libcalamares.job")
    utils.debug = lambda *args, **kwargs: None
    utils.warning = lambda *args, **kwargs: None
    utils.error = lambda *args, **kwargs: None
    job.setprogress = lambda *args, **kwargs: None
    root.utils = utils
    root.job = job
    return root


def main_module():
    stub = libcalamares_stub()
    package_dir = MAIN.parent
    sys.path.insert(0, str(package_dir))
    try:
        return load_module("ojuny_inventory_main", MAIN, {"libcalamares": stub})
    finally:
        sys.path.remove(str(package_dir))


def unattended_module():
    package_dir = UNATTENDED.parent
    sys.path.insert(0, str(package_dir))
    try:
        return load_module("ojuny_inventory_unattended", UNATTENDED)
    finally:
        sys.path.remove(str(package_dir))


def report_module(name):
    sys.path.insert(0, str(REPORT / "src"))
    try:
        import importlib

        return importlib.import_module("ojuny_install_report.{}".format(name))
    finally:
        sys.path.remove(str(REPORT / "src"))


def tempdir():
    return tempfile.TemporaryDirectory()
