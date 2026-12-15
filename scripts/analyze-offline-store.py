#!/usr/bin/env python3
"""Report duplicate package versions in an extracted offline ISO store and
which ISO roots include each copy."""

import argparse
import os
import re
import sys
from collections import defaultdict

STORE_ENTRY = re.compile(r"^[0-9a-z]{32}-")
VERSION_START = re.compile(r"-(?=(?:v?\d|unstable-))")
OUTPUT_SUFFIXES = {
    "all",
    "bin",
    "client",
    "curses",
    "data",
    "debug",
    "default",
    "demos",
    "dev",
    "devdoc",
    "doc",
    "emacs",
    "examples",
    "getent",
    "gir",
    "glib",
    "gtk3",
    "gtk4",
    "gui",
    "headers",
    "info",
    "jupyter",
    "lib",
    "libexec",
    "man",
    "misc",
    "modules",
    "ncurses",
    "nixos",
    "out",
    "perl",
    "plug",
    "plugins",
    "python",
    "qt5",
    "qt6",
    "runtime",
    "samples",
    "server",
    "share",
    "shell",
    "src",
    "static",
    "sw",
    "term",
    "test",
    "tools",
    "typelib",
    "utils",
    "vim",
    "wayland",
    "x11",
    "xz",
    "zstd",
}


def store_basename(path):
    return path.rstrip("/").split("/")[-1]


def parse_registration(path):
    with open(path) as handle:
        lines = handle.read().splitlines()
    entries = {}
    index = 0
    while index < len(lines):
        store_path = lines[index].strip()
        index += 1
        if not store_path:
            continue
        lines[index].strip()
        size = int(lines[index + 1].strip())
        index += 2
        while index < len(lines) and not lines[index].strip():
            index += 1
        count = int(lines[index].strip())
        index += 1
        refs = []
        for _ in range(count):
            refs.append(store_basename(lines[index].strip()))
            index += 1
        entries[store_basename(store_path)] = {
            "path": store_path,
            "size": size,
            "refs": refs,
        }
    return entries


def read_line_file(path):
    if not path or not os.path.exists(path):
        return []
    with open(path) as handle:
        return [line.strip() for line in handle if line.strip()]


def etc_paths(store_dir, suffix):
    paths = []
    for name in sorted(os.listdir(store_dir)):
        if STORE_ENTRY.match(name) and name.endswith(suffix):
            for line in read_line_file(os.path.join(store_dir, name)):
                store_path = store_basename(line)
                if store_path not in paths:
                    paths.append(store_path)
    return paths


def closure(roots, registration):
    seen = set()
    stack = list(roots)
    while stack:
        key = stack.pop()
        if key in seen:
            continue
        seen.add(key)
        record = registration.get(key)
        if record:
            stack.extend(record["refs"])
    return seen


def detect_live_roots(store_dir, target_roots, entries):
    parent = os.path.dirname(os.path.abspath(store_dir))
    roots = []
    for config in (
        os.path.join(parent, "isolinux", "isolinux.cfg"),
        os.path.join(parent, "boot", "grub", "grub.cfg"),
    ):
        if not os.path.exists(config):
            continue
        with open(config) as handle:
            text = handle.read()
        for match in re.finditer(r"init=/nix/store/([^/\s]+)/init", text):
            root = match.group(1)
            if root not in roots:
                roots.append(root)
    if roots:
        return roots
    return sorted(
        entry
        for entry in entries
        if "-nixos-system-" in entry and entry not in target_roots
    )


def parse_entry(entry):
    name = entry.split("-", 1)[1]
    output = "out"
    head, separator, tail = name.rpartition("-")
    if separator and tail in OUTPUT_SUFFIXES:
        name = head
        output = tail
    match = VERSION_START.search(name)
    if match:
        pname = name[: match.start()]
        version = name[match.start() + 1 :]
    else:
        pname = name
        version = None
    return pname, version, output


def human_size(size):
    value = float(size)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            if unit == "B":
                return f"{int(value)} B"
            return f"{value:.2f} {unit}"
        value /= 1024
    return f"{value:.2f} TiB"


def is_duplicate(items):
    versions = {item["version"] for item in items}
    if len(versions) > 1:
        return True
    outputs = defaultdict(list)
    for item in items:
        outputs[(item["version"], item["output"])].append(item["entry"])
    return any(len(entries) > 1 for entries in outputs.values())


def main():
    script_dir = os.path.dirname(os.path.abspath(__file__))
    repo_root = os.path.dirname(script_dir)
    default_store = os.path.join(repo_root, "result-extract", "unsquash")
    default_preload = os.path.join(repo_root, "nixos", "preload-paths.txt")

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", default=default_store, help="extracted store directory")
    parser.add_argument(
        "--preload-paths",
        default=default_preload if os.path.exists(default_preload) else None,
        help="preload roots file; defaults to nixos/preload-paths.txt when present",
    )
    parser.add_argument(
        "--preload-root",
        action="append",
        default=[],
        help="store basename or path to add as a preload root; repeatable",
    )
    parser.add_argument(
        "--match",
        default=None,
        help="regular expression matched against package names",
    )
    parser.add_argument(
        "--sort",
        choices=("size", "name"),
        default="size",
        help="duplicate group order",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="show all versioned package groups, not only duplicates",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=15,
        help="number of largest store entries to list; 0 disables",
    )
    parser.add_argument(
        "--list-roots",
        action="store_true",
        help="list the unclassified store roots separately",
    )
    args = parser.parse_args()

    store_dir = os.path.abspath(args.store)
    if not os.path.isdir(store_dir):
        parser.error(f"store directory does not exist: {store_dir}")
    registration_path = os.path.join(store_dir, "nix-path-registration")
    if not os.path.exists(registration_path):
        parser.error(f"missing nix-path-registration in {store_dir}")

    registration = parse_registration(registration_path)
    dir_entries = sorted(
        name for name in os.listdir(store_dir) if STORE_ENTRY.match(name)
    )
    entry_set = set(dir_entries)

    target_roots = etc_paths(store_dir, "-etc-ojuny-target-toplevels")
    flake_paths = etc_paths(store_dir, "-etc-ojuny-flake-inputs")
    prebuild_paths = etc_paths(store_dir, "-etc-ojuny-prebuild-paths")
    live_roots = detect_live_roots(store_dir, set(target_roots), entry_set)

    preload_roots = []
    for line in read_line_file(args.preload_paths):
        preload_roots.append(store_basename(line))
    for root in args.preload_root:
        preload_roots.append(store_basename(root))
    preload_roots = list(dict.fromkeys(preload_roots))

    source_sets = {
        "live": closure(live_roots, registration),
        "target": closure(target_roots, registration),
        "flake-input": closure(flake_paths, registration),
        "preload-file": closure(preload_roots, registration),
    }
    prebuild_direct = set(prebuild_paths)

    known_sources = set()
    for members in source_sets.values():
        known_sources.update(members)

    incoming = defaultdict(set)
    for entry, record in registration.items():
        for ref in record["refs"]:
            if ref != entry:
                incoming[ref].add(entry)

    outside = entry_set - known_sources
    extra_roots = sorted(
        entry for entry in outside if not (incoming[entry] & outside)
    )
    extra_closure = closure(extra_roots, registration)
    extra_direct = set(extra_roots)

    provenance_cache = {}

    def provenance(entry):
        if entry not in provenance_cache:
            labels = [
                label
                for label, members in source_sets.items()
                if entry in members
            ]
            if entry in extra_direct:
                labels.append("extra-root")
            elif entry in extra_closure:
                labels.append("extra-dep")
            if entry in prebuild_direct:
                labels.append("prebuild")
            if not labels:
                labels.append("other")
            provenance_cache[entry] = ",".join(labels)
        return provenance_cache[entry]

    groups = defaultdict(list)
    unversioned = 0
    unregistered = 0
    for entry in dir_entries:
        record = registration.get(entry)
        if record is None:
            unregistered += 1
            size = 0
        else:
            size = record["size"]
        pname, version, output = parse_entry(entry)
        if version is None:
            unversioned += 1
            continue
        groups[pname].append(
            {
                "entry": entry,
                "version": version,
                "output": output,
                "size": size,
            }
        )

    print(f"store: {store_dir}")
    print(
        f"entries: {len(dir_entries)} (registered: {len(registration)}, "
        f"unregistered: {unregistered}, unversioned: {unversioned})"
    )
    print(f"live roots: {', '.join(live_roots) if live_roots else 'none'}")
    print(f"live closure: {len(source_sets['live'])} entries")
    print(f"target roots: {', '.join(target_roots) if target_roots else 'none'}")
    print(f"target closure: {len(source_sets['target'])} entries")
    print(f"flake-input roots: {len(flake_paths)}")
    print(f"flake-input closure: {len(source_sets['flake-input'])} entries")
    if args.preload_paths:
        print(f"preload roots file: {args.preload_paths}")
    print(
        f"preload roots: {len(preload_roots)} "
        f"(closure: {len(source_sets['preload-file'])} entries)"
    )
    print(
        f"prebuild roots: {len(prebuild_direct)} "
        f"(present: {len(prebuild_direct & entry_set)})"
    )
    print(
        f"extra roots: {len(extra_roots)} "
        f"(closure: {len(extra_closure)}, outside known closures: {len(outside)})"
    )
    if args.list_roots:
        for root in extra_roots:
            print(f"  {root}")

    nixpkgs_sources = []
    for entry in dir_entries:
        if not entry.endswith("-source"):
            continue
        source_dir = os.path.join(store_dir, entry)
        if not os.path.isfile(
            os.path.join(source_dir, "pkgs", "top-level", "all-packages.nix")
        ):
            continue
        version = ""
        version_path = os.path.join(source_dir, ".version")
        if os.path.isfile(version_path):
            with open(version_path) as handle:
                version = handle.read().strip()
        size = registration.get(entry, {}).get("size", 0)
        nixpkgs_sources.append((entry, size, version))
    print(f"nixpkgs sources: {len(nixpkgs_sources)}")
    for entry, size, version in nixpkgs_sources:
        suffix = f" version={version}" if version else ""
        print(
            f"  {entry}  {human_size(size)}{suffix}  {provenance(entry)}"
        )

    provenance_summary = defaultdict(lambda: [0, 0])
    for entry in dir_entries:
        size = registration.get(entry, {}).get("size", 0)
        counts = provenance_summary[provenance(entry)]
        counts[0] += 1
        counts[1] += size
    print("\nentries by provenance:")
    for label, (count, size) in sorted(
        provenance_summary.items(),
        key=lambda pair: (-pair[1][1], pair[0]),
    ):
        print(f"  {count:5d}  {human_size(size):>10}  {label}")

    selected = []
    for pname, items in groups.items():
        if not args.all and not is_duplicate(items):
            continue
        if args.match and not re.search(args.match, pname, re.IGNORECASE):
            continue
        selected.append((pname, items))

    if args.sort == "size":
        selected.sort(
            key=lambda pair: (
                -sum(item["size"] for item in pair[1]),
                pair[0],
            )
        )
    else:
        selected.sort(key=lambda pair: pair[0])

    heading = "package groups" if args.all else "duplicate groups"
    print(f"\n{heading}: {len(selected)}")
    for pname, items in selected:
        versions = sorted({item["version"] for item in items})
        total_size = sum(item["size"] for item in items)
        print(
            f"\n{pname}  paths={len(items)} versions={len(versions)} "
            f"size={human_size(total_size)}"
        )
        for item in sorted(
            items,
            key=lambda candidate: (
                candidate["version"],
                candidate["output"],
                candidate["entry"],
            ),
        ):
            print(
                f"  {item['version']}  {item['output']}  {item['entry']}  "
                f"{human_size(item['size'])}  {provenance(item['entry'])}"
            )

    if args.top > 0:
        sized = [
            (registration[entry]["size"], entry)
            for entry in dir_entries
            if entry in registration
        ]
        sized.sort(reverse=True)
        print(f"\nlargest store entries: {min(args.top, len(sized))}")
        for size, entry in sized[: args.top]:
            print(
                f"  {human_size(size)}  {entry}  {provenance(entry)}"
            )


if __name__ == "__main__":
    main()
