#!/usr/bin/env python3
"""Warm the build-time NuGet cache with manifest `extra_packages`.

Some validated patches bump a package version (RestSharp gold bumps
System.Text.Json/WireMock.Net) and some test helpers need reference packs at
test time (Microsoft.CodeAnalysis.Testing -> Microsoft.NETCore.App.Ref).
Normal packages are restored with `dotnet restore` while network is available;
DotnetPlatform packages (rejected by normal restore with NU1213) are fetched
directly from nuget.org into the global packages folder layout.
"""

import base64
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

SPECIAL_PACKAGES = {"Microsoft.NETCore.App.Ref"}


def seed_package(package_id: str, version: str, packages_root: Path) -> None:
    pid = package_id.lower()
    url = (
        f"https://api.nuget.org/v3-flatcontainer/{pid}/{version}/{pid}.{version}.nupkg"
    )
    data = urllib.request.urlopen(url, timeout=120).read()
    root = packages_root / pid / version
    root.mkdir(parents=True, exist_ok=True)
    nupkg = root / f"{pid}.{version}.nupkg"
    nupkg.write_bytes(data)
    content_hash = base64.b64encode(hashlib.sha512(data).digest()).decode()
    (root / f"{pid}.{version}.nupkg.sha512").write_text(content_hash)
    with zipfile.ZipFile(nupkg) as archive:
        archive.extractall(root)
        names = archive.namelist()
    nuspec = next((n for n in names if n.lower().endswith(".nuspec")), None)
    if nuspec:
        (root / f"{pid}.nuspec").write_bytes((root / nuspec).read_bytes())
    (root / ".nupkg.metadata").write_text(
        json.dumps({"version": 2, "contentHash": content_hash, "source": url})
    )
    print(f"seeded special package {package_id} {version}", flush=True)


def main() -> None:
    data_dir = Path(sys.argv[1] if len(sys.argv) > 1 else "/root_data/swe_sharp")
    manifest = json.loads((data_dir / "manifest.json").read_text())
    packages = manifest.get("extra_packages", [])
    if not packages:
        return
    env = {
        **os.environ,
        "NUGET_PACKAGES": os.environ.get("NUGET_PACKAGES", "/opt/nuget/packages"),
        "DOTNET_CLI_TELEMETRY_OPTOUT": "1",
        "DOTNET_NOLOGO": "1",
    }
    packages_root = Path(env["NUGET_PACKAGES"])
    normal = []
    for package in packages:
        if package["id"] in SPECIAL_PACKAGES:
            seed_package(package["id"], package["version"], packages_root)
        else:
            normal.append(package)
    if not normal:
        return
    with tempfile.TemporaryDirectory(prefix="warm_") as tmp:
        work = Path(tmp)
        refs = "\n".join(
            f'    <PackageReference Include="{p["id"]}" Version="{p["version"]}" />'
            for p in normal
        )
        (work / "Warm.csproj").write_text(
            '<Project Sdk="Microsoft.NET.Sdk">\n'
            "  <PropertyGroup>\n"
            "    <TargetFramework>net8.0</TargetFramework>\n"
            "  </PropertyGroup>\n"
            "  <ItemGroup>\n"
            f"{refs}\n"
            "  </ItemGroup>\n"
            "</Project>\n"
        )
        (work / "NuGet.Config").write_text(
            '<?xml version="1.0" encoding="utf-8"?>\n'
            "<configuration>\n"
            "  <packageSources>\n"
            "    <clear />\n"
            '    <add key="nuget.org" value="https://api.nuget.org/v3/index.json" />\n'
            "  </packageSources>\n"
            "</configuration>\n"
        )
        command = [
            "dotnet",
            "restore",
            "Warm.csproj",
            "--configfile",
            "NuGet.Config",
            "-p:NuGetAudit=false",
            "--verbosity",
            "minimal",
        ]
        print("warming extra packages:", normal, flush=True)
        subprocess.run(command, cwd=work, env=env, check=True)


if __name__ == "__main__":
    main()
