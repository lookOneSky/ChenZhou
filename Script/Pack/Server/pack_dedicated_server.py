"""Build, package and verify ChenZhou's compact Win64 Dedicated Server."""

import argparse
from datetime import datetime
import json
import msvcrt
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Android"))
from pack_android import BUILD_FAILURE_DETAIL, choose_output, find_engine, run_uat


PROJECT_ROOT = Path(__file__).resolve().parents[3]
PROJECT = PROJECT_ROOT / "ChenZhou.uproject"


def read_settings(path):
    """Read the shared packaging and verification settings."""
    config = json.loads(path.read_text(encoding="utf-8-sig"))
    settings = config.get("server")
    if not isinstance(settings, dict):
        raise RuntimeError("The configuration must contain a server object.")
    return settings


def resolve_maps(settings):
    """Require an explicit list of existing maps instead of cooking all content."""
    maps = settings.get("maps", ["/Game/MAP/Map_Main"])
    if not isinstance(maps, list) or not maps:
        raise RuntimeError("server.maps must be a non-empty array.")
    for name in maps:
        if not isinstance(name, str) or not re.fullmatch(r"/Game/[A-Za-z0-9_/]+", name):
            raise RuntimeError("Invalid server map: " + str(name))
        if not (PROJECT_ROOT / "Content" / (name[6:] + ".umap")).is_file():
            raise RuntimeError("Server map does not exist: " + name)
    return maps


def packaging_environment(logs):
    """Keep local UE services outside proxies and isolate UAT's raw logs."""
    environment = os.environ.copy()
    environment["UBT_EXTRA_ARGS"] = (environment.get("UBT_EXTRA_ARGS", "") + " -WaitMutex").strip()
    bypass = environment.get("no_proxy") or environment.get("NO_PROXY", "")
    bypass = ",".join(filter(None, [bypass, "localhost", "127.0.0.1", "::1", "[::1]"]))
    environment["NO_PROXY"] = bypass
    environment["no_proxy"] = bypass
    environment["uebp_LogFolder"] = str(logs / "UAT")
    environment["uebp_FinalLogFolder"] = str(logs / "UAT")
    return environment


def failure_summary(content):
    """Include staging source conflicts in the first useful error of the last phase."""
    summary = None
    for line in content.splitlines():
        if line.startswith("********** ") and line.endswith(" COMMAND STARTED **********"):
            summary = None
        elif summary is None and (BUILD_FAILURE_DETAIL.search(line) or
                                  re.search(r"^Runtime dependency .+ is configured to be staged from ", line)):
            summary = line.strip()[:2000]
    return summary or "No detailed error was found; inspect the complete UAT log."


def build_command(engine, archive, logs, configuration, maps):
    """Use the same dedicated-server config for Build, Cook and Stage."""
    configured = engine.parent / "RunUATConfigured.bat"
    run_uat_script = configured if configured.is_file() else engine / "Build/BatchFiles/RunUAT.bat"
    editor = engine / "Binaries/Win64/UnrealEditor-Cmd.exe"
    if not editor.is_file():
        raise RuntimeError("Command-line editor is missing: " + str(editor))
    disabled = [item["Name"] for item in json.loads(PROJECT.read_text(encoding="utf-8-sig")).get("Plugins", [])
                if item.get("Enabled") and "Server" in item.get("TargetDenyList", [])]
    if any(not re.fullmatch(r"[A-Za-z0-9_]+", name) for name in disabled):
        raise RuntimeError("Invalid plugin name in Server exclusions.")
    cooker = '-CustomConfig=DedicatedServer -UserDir="' + (logs / "CookUser").as_posix() + '"'
    if disabled:
        cooker += " -DisablePlugins=" + ",".join(disabled)
    command = [
        str(run_uat_script), "-WaitForUATMutex",
        "-ScriptsForProject=" + str(PROJECT), "BuildCookRun", "-project=" + str(PROJECT),
        "-noP4", "-utf8output", "-server", "-noclient", "-serverplatform=Win64", "-platform=Win64",
        "-target=ChenZhouServer", "-serverconfig=" + configuration, "-CustomConfig=DedicatedServer",
        # Project-local plugin sources are untracked; avoid treating every CPP as a changed file.
        "-UbtArgs=-CustomConfig=DedicatedServer -NoUBTMakefiles -ForceUnity -DisableAdaptiveUnity",
        "-unrealexe=" + str(editor),
        "-build", "-cook", "-map=" + "+".join(maps), "-CookCultures=en", "-unversionedcookedcontent",
        "-pak", "-iostore", "-compressed", "-nodebuginfo", "-NoBootstrapExe", "-manifests", "-stage", "-package",
        "-archive", "-archivedirectory=" + str(archive), "-AdditionalCookerOptions=" + cooker,
    ]
    if (engine / "Build/InstalledBuild.txt").is_file():
        command.extend(["-installed", "-nocompile", "-nocompileuat"])
    return command


def server_executable(archive, configuration):
    """Locate the actual server binary rather than the root bootstrap executable."""
    suffix = "" if configuration == "Development" else "-Win64-" + configuration
    binaries = archive / "WindowsServer/ChenZhou/Binaries/Win64"
    filename = "ChenZhouServer" + suffix + ".exe"
    executables = [path for path in binaries.rglob(filename) if path.is_file() and path.stat().st_size]
    if len(executables) != 1:
        raise RuntimeError("Expected one packaged %s under %s; found %d." % (filename, binaries, len(executables)))
    return executables[0]


def write_launcher(archive, executable):
    """Keep the deployment launcher usable after moving WindowsServer elsewhere."""
    server = archive / "WindowsServer"
    relative = str(executable.relative_to(server)).replace("%", "%%")
    launcher = server / "StartServer.bat"
    content = (
        "@echo off\nsetlocal EnableExtensions DisableDelayedExpansion\n"
        'pushd "%~dp0"\nif errorlevel 1 exit /b 1\n'
        '"%~dp0' + relative + '" -nullrhi -nosound -log -stdout -unattended -NoSplash %*\n'
        'set "SERVER_RESULT=%errorlevel%"\npopd\nexit /b %SERVER_RESULT%\n'
    )
    with launcher.open("w", encoding="utf-8", newline="") as output:
        output.write(content.replace("\n", "\r\n"))


def package_files(directory):
    """Enumerate ordinary files, rejecting reparse points before descending directories."""
    if not directory.is_dir():
        raise RuntimeError("Package directory is missing or invalid: " + str(directory))
    files = []
    for current, directories, names in os.walk(directory, followlinks=False):
        for path in [Path(current)] + [Path(current) / name for name in directories + names]:
            metadata = path.lstat()
            if stat.S_ISLNK(metadata.st_mode) or getattr(metadata, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise RuntimeError("Linked paths are not allowed in the package: " + str(path))
            if stat.S_ISREG(metadata.st_mode):
                files.append(path)
    return files


def normalize_server_layout(archive):
    """Restore UE's standard runtime depth while preserving isolated build output."""
    archive = archive.absolute()
    files = package_files(archive)
    archive = archive.resolve(strict=True)
    server = archive / "WindowsServer"
    binaries = server / "ChenZhou/Binaries/Win64"
    nested = binaries / "DedicatedServer"
    share = binaries / "share"
    # Stage may retain the build-only EXE subfolder and GDAL's data beside it.
    moves = []
    for directory, destination_root in ((nested, binaries), (share, binaries.parent / "share")):
        if os.path.lexists(directory) and not directory.is_dir():
            raise RuntimeError("Expected a runtime directory: " + str(directory))
        moves.extend((path, destination_root / path.relative_to(directory))
                     for path in files if path.is_relative_to(directory))
    bootstrap = server / "ChenZhouServer.exe"
    target_prefix = "ChenZhou\\Binaries\\Win64\\DedicatedServer\\ChenZhouServer".encode("utf-16-le")
    if bootstrap.is_file() and target_prefix in bootstrap.read_bytes():
        # Only this project's bootstrap embeds the obsolete nested executable path.
        moves.append((bootstrap, archive / "BuildMetadata/ChenZhouServer.exe"))
    destinations = set()
    for source, destination in moves:
        if not destination.resolve().is_relative_to(archive) or os.path.lexists(destination) or destination in destinations:
            raise RuntimeError("Unsafe or existing runtime destination: " + str(destination))
        for parent in destination.parents:
            if parent == archive:
                break
            if os.path.lexists(parent) and not parent.is_dir():
                raise RuntimeError("Runtime destination parent is not a directory: " + str(parent))
        destinations.add(destination)
    # Check the entire move set before mutating any archived artifact.
    for source, destination in moves:
        destination.parent.mkdir(parents=True, exist_ok=True)
        source.rename(destination)
    return [{"from": source.relative_to(archive).as_posix(), "to": destination.relative_to(archive).as_posix()}
            for source, destination in moves]


def measure_package(archive, settings):
    """Move PDBs outside deployment and reject oversized runtime packages."""
    limit = settings.get("max_package_mib", 2048)
    if not isinstance(limit, (int, float)) or isinstance(limit, bool) or not 0 < limit < float("inf"):
        raise RuntimeError("server.max_package_mib must be a positive finite number.")
    metadata = archive.lstat()
    if stat.S_ISLNK(metadata.st_mode) or getattr(metadata, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise RuntimeError("The archive directory must not be a link: " + str(archive))
    archive = archive.resolve(strict=True)
    server = archive / "WindowsServer"
    if not server.is_dir():
        raise RuntimeError("The packaged WindowsServer directory is missing.")
    symbols = archive / "DebugSymbols"
    files = package_files(server)
    existing_symbols = package_files(symbols) if os.path.lexists(symbols) else []
    # Validate every source and destination before moving any build artifacts.
    moves = []
    for path in files:
        if path.suffix.casefold() == ".pdb":
            destination = symbols / path.relative_to(server)
            if not destination.resolve().is_relative_to(archive) or destination.exists():
                raise RuntimeError("Unsafe or existing symbol destination: " + str(destination))
            moves.append((path, destination))
    symbol_bytes = sum(path.stat().st_size for path in existing_symbols) + sum(source.stat().st_size for source, _ in moves)
    before_bytes = sum(path.stat().st_size for path in files) + sum(path.stat().st_size for path in existing_symbols)
    for source, destination in moves:
        destination.parent.mkdir(parents=True, exist_ok=True)
        source.rename(destination)
    entries = [{"path": path.relative_to(server).as_posix(), "bytes": path.stat().st_size}
               for path in package_files(server)]
    runtime_bytes = sum(item["bytes"] for item in entries)
    report = {
        "server_directory": str(server), "runtime_bytes_before": before_bytes,
        "runtime_bytes": runtime_bytes, "runtime_mib": round(runtime_bytes / 1024 ** 2, 2),
        "max_package_mib": limit, "within_limit": runtime_bytes <= limit * 1024 ** 2,
        "separated_symbol_bytes": symbol_bytes, "runtime_file_count": len(entries),
        "largest_files": sorted(entries, key=lambda item: item["bytes"], reverse=True)[:20],
    }
    (archive / "PackageSize.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Runtime package: %.2f MiB / %.2f MiB limit; symbols: %.2f MiB" %
          (report["runtime_mib"], limit, symbol_bytes / 1024 ** 2), flush=True)
    if not report["within_limit"]:
        raise RuntimeError("Runtime package exceeds server.max_package_mib; see " + str(archive / "PackageSize.json"))
    return report


def main():
    """Run packaging once, retaining commands and results for verification."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path(__file__).with_suffix(".json"))
    parser.add_argument("--engine-root")
    parser.add_argument("--configuration", type=str.lower, choices=["development", "shipping", "debuggame"])
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--nopause", "-nopause", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    settings = read_settings(args.config)
    configurations = {"development": "Development", "shipping": "Shipping", "debuggame": "DebugGame"}
    requested = args.configuration or settings.get("configuration", "Development")
    if not isinstance(requested, str) or requested.casefold() not in configurations:
        raise RuntimeError("server.configuration must be Development, Shipping or DebugGame.")
    configuration = configurations[requested.casefold()]
    maps = resolve_maps(settings)
    engine = find_engine(PROJECT, args.engine_root or settings.get("engine_root"))
    output_root = Path(settings.get("output_directory", "D:/UEPack/郴州水利VR/DedicatedServer")).expanduser()
    if not output_root.is_absolute():
        output_root = PROJECT_ROOT / output_root
    archive, version = choose_output(output_root.resolve())
    logs = PROJECT_ROOT / "Saved/PackagingLogs/DedicatedServer" / version
    command = build_command(engine, archive, logs, configuration, maps)
    print("Project: %s\nEngine: %s\nConfiguration: %s\nMaps: %s\nOutput: %s\nLog: %s" %
          (PROJECT, engine, configuration, ", ".join(maps), archive, logs), flush=True)
    print("Command: " + subprocess.list2cmdline(command), flush=True)
    if args.dry_run:
        return 0
    logs.parent.mkdir(parents=True, exist_ok=True)
    # Prevent two DS packers from writing the shared Server cook/build products.
    with (logs.parent / "PackDedicatedServer.lock").open("a+b") as lock:
        if lock.seek(0, os.SEEK_END) == 0:
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            raise RuntimeError("Another Dedicated Server packaging process is running.") from error
        archive.mkdir(parents=True, exist_ok=False)
        (logs / "CookUser").mkdir(parents=True, exist_ok=False)
        (logs / "UAT").mkdir()
        (logs / "Command.txt").write_text(subprocess.list2cmdline(command) + "\n", encoding="utf-8")
        result = {"success": False, "started": datetime.now().isoformat(timespec="seconds"),
                  "archive": str(archive), "logs": str(logs), "configuration": configuration, "maps": maps}
        code = 1
        try:
            code = run_uat(command, PROJECT_ROOT, logs / "BuildCookRun.log", packaging_environment(logs))
            if code:
                content = (logs / "BuildCookRun.log").read_text(encoding="utf-8", errors="replace")
                raise RuntimeError("UAT failed (%d): %s" % (code, failure_summary(content)))
            result["layout_moves"] = normalize_server_layout(archive)
            executable = server_executable(archive, configuration)
            write_launcher(archive, executable)
            result["package_size"] = measure_package(archive, settings)
            from verify_dedicated_server import verify_package
            result["verification"] = verify_package(archive, settings)
            result["package_size"] = measure_package(archive, settings)
            result["success"] = True
            code = 0
            print("Dedicated Server packaged and verified: " + str(archive / "WindowsServer"), flush=True)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            result["error"] = str(error)
            code = code or 1
            print("Error: " + str(error), file=sys.stderr, flush=True)
        finally:
            result["exit_code"] = code
            result["finished"] = datetime.now().isoformat(timespec="seconds")
            (logs / "Result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return code


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as error:
        print("Error: " + str(error), file=sys.stderr)
        sys.exit(1)
