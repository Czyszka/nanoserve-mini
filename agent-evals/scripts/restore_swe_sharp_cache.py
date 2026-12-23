#!/usr/bin/env python3
"""Build-time NuGet cache restore for all pinned SWE-Sharp-Bench snapshots.

Runs inside the image build as root with network access. For every unique
(slug, base_commit) snapshot it extracts the tarball into a temp dir and runs
`dotnet restore <solution>` with the repo's MSBuild flags. The global package
cache (`NUGET_PACKAGES=/opt/nuget/packages`) is kept in the final image; the
extracted snapshots are discarded.
"""

import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path, PurePosixPath


def extract_snapshot(tarball: Path, dest: Path) -> None:
    dest.mkdir(parents=True)
    with tarfile.open(tarball, "r:gz") as tar:
        members = tar.getmembers()
        tops: set[str] = set()
        for member in members:
            path = PurePosixPath(member.name)
            if path.is_absolute() or ".." in path.parts:
                raise ValueError(f"unsafe path in snapshot: {member.name!r}")
            if path.parts:
                tops.add(path.parts[0])
        if len(tops) != 1:
            raise ValueError(
                f"snapshot must have one top-level directory, got {sorted(tops)}"
            )
        top = next(iter(tops))
        selected = []
        for member in members:
            path = PurePosixPath(member.name)
            if not path.parts:
                continue
            if path.parts[0] != top:
                raise ValueError(f"unexpected snapshot prefix: {member.name!r}")
            rel = path.parts[1:]
            if not rel:
                continue
            member.name = "/".join(rel)
            selected.append(member)
        tar.extractall(dest, members=selected, filter="data")


def main() -> None:
    data_dir = Path(sys.argv[1] if len(sys.argv) > 1 else "/root_data/swe_sharp")
    env = {
        **os.environ,
        "NUGET_PACKAGES": os.environ.get("NUGET_PACKAGES", "/opt/nuget/packages"),
        "DOTNET_CLI_TELEMETRY_OPTOUT": "1",
        "DOTNET_NOLOGO": "1",
    }
    seen: set[tuple[str, str, tuple[str, ...]]] = set()
    for task_path in sorted((data_dir / "tasks").glob("*.json")):
        record = json.loads(task_path.read_text())
        key = f"{record['slug']}-{record['base_commit']}"
        solution = record["solution"]
        test_args = list(record.get("test_args", []))
        restore_extra = [a for a in test_args if a.startswith(("-p:", "/p:"))]
        combo = (key, solution, tuple(restore_extra))
        if combo in seen:
            continue
        seen.add(combo)
        snapshot = data_dir / "snapshots" / f"{key}.tar.gz"
        with tempfile.TemporaryDirectory(prefix="restore_") as tmp:
            repo = Path(tmp) / "repo"
            extract_snapshot(snapshot, repo)
            command = [
                "dotnet",
                "restore",
                solution,
                *restore_extra,
                "-p:NuGetAudit=false",
                "--verbosity",
                "minimal",
            ]
            print(f"restoring {key} ({solution}): {' '.join(command)}", flush=True)
            subprocess.run(command, cwd=repo, env=env, check=True)
        shutil.rmtree(repo.parent, ignore_errors=True)
    print(f"restored {len(seen)} snapshot/solution combinations", flush=True)


if __name__ == "__main__":
    main()
