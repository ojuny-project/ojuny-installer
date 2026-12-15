#!/usr/bin/env python3
"""List every flake input consumer of each locked nixpkgs revision."""

import argparse
import datetime
import json
import os
from collections import defaultdict, deque


def locked_label(node):
    locked = node.get("locked") or {}
    owner = locked.get("owner")
    repo = locked.get("repo")
    rev = locked.get("rev", "")
    url = locked.get("url")
    if owner and repo:
        return f"{owner}/{repo}@{rev[:12]}"
    if url:
        return f"{url}@{rev[:12]}"
    return rev[:12] or "unknown"


def main():
    default_lock = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "flake.lock",
    )
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock", default=default_lock, help="flake.lock path")
    args = parser.parse_args()

    with open(args.lock) as handle:
        lock = json.load(handle)
    nodes = lock["nodes"]
    root = lock["root"]

    resolved_refs = {}

    def resolve_ref(node_name, ref):
        key = (node_name, json.dumps(ref, sort_keys=True))
        if key in resolved_refs:
            return resolved_refs[key]
        if isinstance(ref, str):
            result = ref
        else:
            current = root
            for component in ref:
                current = resolve_ref(current, nodes[current]["inputs"][component])
            result = current
        resolved_refs[key] = result
        return result

    nixpkgs_nodes = {}
    grouped = defaultdict(lambda: {"nodes": [], "locked": None})
    for name, node in nodes.items():
        locked = node.get("locked") or {}
        owner = str(locked.get("owner", "")).lower()
        if locked.get("type") != "github" or locked.get("repo") != "nixpkgs":
            continue
        if owner != "nixos":
            continue
        nixpkgs_nodes[name] = node
        group = grouped[locked["rev"]]
        group["nodes"].append(name)
        group["locked"] = locked

    paths = {root: []}
    queue = deque([root])
    while queue:
        name = queue.popleft()
        node = nodes[name]
        for input_name, ref in (node.get("inputs") or {}).items():
            target = resolve_ref(name, ref)
            if target not in paths:
                paths[target] = paths[name] + [input_name]
                queue.append(target)

    consumers = defaultdict(set)
    for name in sorted(paths):
        node = nodes[name]
        if name == root:
            prefix = "root"
        else:
            prefix = "/".join(paths[name])
        for input_name, ref in (node.get("inputs") or {}).items():
            target = resolve_ref(name, ref)
            if target not in nixpkgs_nodes:
                continue
            rev = nodes[target]["locked"]["rev"]
            input_path = f"{prefix}/{input_name}" if prefix else input_name
            label = "root" if name == root else locked_label(node)
            consumers[rev].add((input_path, label, target))

    for rev in sorted(
        grouped,
        key=lambda candidate: (
            -grouped[candidate]["locked"].get("lastModified", 0),
            candidate,
        ),
    ):
        group = grouped[rev]
        locked = group["locked"]
        modified = locked.get("lastModified")
        if modified:
            date = datetime.datetime.fromtimestamp(
                modified, datetime.timezone.utc
            ).strftime("%Y-%m-%d")
        else:
            date = "unknown"
        aliases = ", ".join(sorted(group["nodes"]))
        print(f"{rev}  {date}  locked-nodes: {aliases}")
        for input_path, label, target in sorted(consumers[rev]):
            print(
                f"  {input_path}  -> {target}  [{label}]"
            )
        if not consumers[rev]:
            print("  no reachable consumers")
        print()


if __name__ == "__main__":
    main()
