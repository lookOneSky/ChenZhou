"""Package ChenZhou for Win64 with a portable four-viewport nDisplay launcher."""

import argparse
from datetime import datetime
import json
import msvcrt
import os
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Android"))
from pack_android import choose_output, failure_summary, find_engine, run_uat


PROJECT_ROOT = Path(__file__).resolve().parents[3]
PROJECT = PROJECT_ROOT / "ChenZhou.uproject"
sys.path.insert(0, str(PROJECT_ROOT / "Script/ndisplay"))
from generate_config import build_config, build_launch_command, validate_settings


def read_settings(path):
    """Keep Windows packaging options separate from Android and server builds."""
    config = json.loads(path.read_text(encoding="utf-8-sig"))
    settings = config.get("windows")
    if not isinstance(settings, dict):
        raise RuntimeError("The configuration must contain a windows object.")
    for name in ("output_directory", "ndisplay_settings"):
        if not isinstance(settings.get(name), str) or not settings[name].strip():
            raise RuntimeError("windows.%s must be a non-empty path." % name)
    if not isinstance(settings.get("engine_root", ""), str):
        raise RuntimeError("windows.engine_root must be a path or an empty string.")
    return settings


def project_path(value):
    """Resolve relative paths from the project instead of the caller's directory."""
    path = Path(value).expanduser()
    return (path if path.is_absolute() else PROJECT_ROOT / path).resolve()


def read_display_config(path):
    """Generate from the shared settings without rewriting the editor config."""
    settings = json.loads(path.read_text(encoding="utf-8-sig"))
    validate_settings(settings)
    return build_config(settings)


def resolve_maps():
    """Include dynamically loaded business maps, following the Android packer."""
    content = PROJECT_ROOT / "Content"
    files = sorted((content / "MAP").rglob("*.umap"), key=lambda path: path.as_posix().casefold())
    if not files:
        raise RuntimeError("No business maps were found under Content/MAP. Restore the project content before packaging.")
    return ["/Game/" + path.relative_to(content).with_suffix("").as_posix() for path in files]


def packaging_environment(logs):
    """Keep local UE services outside proxies and isolate this run's UAT logs."""
    environment = os.environ.copy()
    environment["UBT_EXTRA_ARGS"] = (environment.get("UBT_EXTRA_ARGS", "") + " -WaitMutex").strip()
    bypass = environment.get("no_proxy") or environment.get("NO_PROXY", "")
    bypass = ",".join(filter(None, [bypass, "localhost", "127.0.0.1", "::1", "[::1]"]))
    environment["NO_PROXY"] = bypass
    environment["no_proxy"] = bypass
    environment["uebp_LogFolder"] = str(logs / "UAT")
    environment["uebp_FinalLogFolder"] = str(logs / "UAT")
    return environment


def build_command(engine, archive, logs, configuration, maps):
    """Build the Game and editor modules, then cook and archive a Windows game."""
    configured = engine.parent / "RunUATConfigured.bat"
    script = configured if configured.is_file() else engine / "Build/BatchFiles/RunUAT.bat"
    editor = engine / "Binaries/Win64/UnrealEditor-Cmd.exe"
    if not editor.is_file():
        raise RuntimeError("Command-line editor is missing: " + str(editor))
    command = [
        str(script), "-WaitForUATMutex", "-ScriptsForProject=" + str(PROJECT),
        "BuildCookRun", "-project=" + str(PROJECT), "-noP4", "-utf8output",
        "-platform=Win64", "-target=ChenZhou", "-clientconfig=" + configuration,
        # Match the server packer when project-local plugin sources are untracked.
        "-UbtArgs=-NoUBTMakefiles -ForceUnity -DisableAdaptiveUnity",
        "-build", "-cook", "-map=" + "+".join(maps), "-CookCultures=en",
        "-unrealexe=" + str(editor), "-unversionedcookedcontent",
        "-pak", "-iostore", "-compressed", "-nodebuginfo", "-manifests",
        "-stage", "-package", "-archive", "-archivedirectory=" + str(archive),
        # UAT trims trailing quotes; keep a flag after the quoted user directory.
        '-AdditionalCookerOptions=-UserDir="' + (logs / "CookUser").as_posix() + '" -unattended',
    ]
    if (engine / "Build/InstalledBuild.txt").is_file():
        command.extend(["-installed", "-nocompile", "-nocompileuat"])
    return command


def find_game_package(archive, configuration):
    """Locate the game in flat or platform-nested UAT archives."""
    suffix = "" if configuration == "Development" else "-Win64-" + configuration
    relative = Path("ChenZhou/Binaries/Win64") / ("ChenZhou" + suffix + ".exe")
    for package in (archive, archive / "Windows"):
        executable = package / relative
        if executable.is_file() and executable.stat().st_size:
            return package, executable
    raise RuntimeError("The packaged game executable is missing or empty under "
                       + str(archive) + " or its Windows subdirectory: " + str(relative))


def write_launcher(package, executable, config):
    """Quote runtime paths after serialization so moved packages support spaces."""
    config_path = package / "Config/nDisplay/FourSurface.ndisplay"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps(config, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    command = build_launch_command("WINDOW_EXECUTABLE", config, "WINDOW_CONFIG", packaged=True)
    command.extend([
        "-nohmd", "-noxrstereo", "-log",
        "-ini:Game:[/Script/EngineSettings.GeneralProjectSettings]:bStartInVR=False",
    ])
    command_line = subprocess.list2cmdline(command)
    command_line = command_line.replace("WINDOW_EXECUTABLE", '"%WINDOW_EXE%"')
    command_line = command_line.replace("WINDOW_CONFIG", '"%WINDOW_CONFIG%"')
    relative = str(executable.relative_to(package)).replace("%", "%%")
    content = (
        "@echo off\nsetlocal EnableExtensions DisableDelayedExpansion\n"
        "rem Launch this package with four nDisplay views; no editor or Python is needed.\n"
        'set "WINDOW_EXE=%~dp0' + relative + '"\n'
        'set "WINDOW_CONFIG=%~dp0Config\\nDisplay\\FourSurface.ndisplay"\n'
        'if not exist "%WINDOW_EXE%" goto missing\n'
        'if not exist "%WINDOW_CONFIG%" goto missing\n'
        'pushd "%~dp0"\nif errorlevel 1 exit /b 1\n'
        + command_line + ' %*\nset "WINDOW_RESULT=%errorlevel%"\n'
        'popd\nexit /b %WINDOW_RESULT%\n\n'
        ':missing\necho Error: Packaged executable or nDisplay config is missing.\n'
        'pause\nexit /b 1\n'
    )
    launcher = package / "StartWindow.bat"
    with launcher.open("w", encoding="utf-8", newline="") as output:
        output.write(content.replace("\n", "\r\n"))
    return launcher


def main():
    """Preview without writes, or package once and retain its commands and result."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path(__file__).with_suffix(".json"))
    parser.add_argument("--engine-root")
    parser.add_argument("--configuration", type=str.lower, choices=["development", "debuggame"])
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--nopause", "-nopause", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    settings = read_settings(args.config)
    configurations = {"development": "Development", "debuggame": "DebugGame"}
    requested = args.configuration or settings.get("configuration", "Development")
    if not isinstance(requested, str) or requested.casefold() not in configurations:
        raise RuntimeError("windows.configuration must be Development or DebugGame; Shipping ignores nDisplay ini overrides.")
    configuration = configurations[requested.casefold()]
    display = read_display_config(project_path(settings["ndisplay_settings"]))
    maps = resolve_maps()
    engine = find_engine(PROJECT, args.engine_root or settings.get("engine_root"))
    archive, version = choose_output(project_path(settings["output_directory"]))
    logs = PROJECT_ROOT / "Saved/PackagingLogs/Windows" / version
    command = build_command(engine, archive, logs, configuration, maps)
    node = display["nDisplay"]["cluster"]["nodes"]["node_0"]
    print("Project: %s\nEngine: %s\nConfiguration: %s\nBusiness maps: %d\nOutput: %s\nLog: %s" %
          (PROJECT, engine, configuration, len(maps), archive, logs), flush=True)
    print("nDisplay: %d viewports, window %dx%d; source: %s" %
          (len(node["viewports"]), node["window"]["w"], node["window"]["h"], settings["ndisplay_settings"]), flush=True)
    for name, viewport in node["viewports"].items():
        print("  %s: %dx%d at (%d, %d)" %
              (name, viewport["region"]["w"], viewport["region"]["h"],
               viewport["region"]["x"], viewport["region"]["y"]), flush=True)
    print("Command: " + subprocess.list2cmdline(command), flush=True)
    print("Launcher: StartWindow.bat beside the packaged ChenZhou and Engine directories.", flush=True)
    if args.dry_run:
        return 0
    logs.parent.mkdir(parents=True, exist_ok=True)
    # Avoid simultaneous Windows packers sharing the same Cook and Stage products.
    with (logs.parent / "PackWindow.lock").open("a+b") as lock:
        if lock.seek(0, os.SEEK_END) == 0:
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as error:
            raise RuntimeError("Another Windows packaging process is running.") from error
        archive.mkdir(parents=True, exist_ok=False)
        (logs / "CookUser").mkdir(parents=True, exist_ok=False)
        (logs / "UAT").mkdir()
        (logs / "Command.txt").write_text(subprocess.list2cmdline(command) + "\n", encoding="utf-8")
        result = {"success": False, "started": datetime.now().isoformat(timespec="seconds"),
                  "archive": str(archive), "configuration": configuration, "maps": maps}
        code = 1
        try:
            code = run_uat(command, PROJECT_ROOT, logs / "BuildCookRun.log", packaging_environment(logs))
            if code:
                content = (logs / "BuildCookRun.log").read_text(encoding="utf-8", errors="replace")
                raise RuntimeError("UAT failed (%d): %s" % (code, failure_summary(content)))
            package, executable = find_game_package(archive, configuration)
            launcher = write_launcher(package, executable, display)
            result["launcher"] = str(launcher)
            result["success"] = True
            print("Windows package ready. Start nDisplay with: " + str(launcher), flush=True)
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
