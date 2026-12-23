"""Package ChenZhou for Android with the project's registered Unreal Engine."""

import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import winreg


COOK_FAILURE = re.compile(
    r"Error_UnknownCookFailure|Cook(?:ing)?(?: commandlet)? failed|"
    r"CookResults:\s*(?:Error|Failed)|LogCook:\s*Error|ExitCode\s*=\s*25\b",
    re.IGNORECASE,
)


def find_engine(project):
    """Use an explicit local override before the project's engine association."""
    override = os.environ.get("UE_ENGINE_ROOT")
    candidates = []
    if override:
        candidates.append(Path(override))
    else:
        association = json.loads(project.read_text(encoding="utf-8-sig"))["EngineAssociation"]
        registry_keys = [
            (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Epic Games\Unreal Engine\Builds", association),
            (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE\\EpicGames\\Unreal Engine\\" + association, "InstalledDirectory"),
        ]
        for hive, key_name, value_name in registry_keys:
            try:
                with winreg.OpenKey(hive, key_name) as key:
                    candidates.append(Path(winreg.QueryValueEx(key, value_name)[0]))
            except OSError:
                continue
        candidates.append(Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Epic Games" / ("UE_" + association))
    for candidate in candidates:
        engine = candidate if candidate.name.casefold() == "engine" else candidate / "Engine"
        if (engine / "Build/BatchFiles/RunUAT.bat").is_file():
            return engine.resolve()
    raise RuntimeError("Unreal Engine was not found. Set UE_ENGINE_ROOT to its installation directory.")


def choose_output(output_root):
    """Keep earlier packages and logs when invoked more than once per minute."""
    version = datetime.now().strftime("%Y%m%d%H%M")
    output = output_root / version
    index = 1
    while output.exists() or (output_root / (output.name + "-BuildCookRun.log")).exists():
        output = output_root / (version + "_%02d" % index)
        index += 1
    return output, version


def ensure_local_plugins(project_root, engine, dry_run):
    """Build Android Blueprint modules from project-local vendor source."""
    for name in ("DLSS", "NIS", "StreamlineNGXCommon"):
        destination = project_root / "Plugins" / name
        source = destination if destination.exists() else engine / "Plugins/Marketplace" / name
        if not (source / (name + ".uplugin")).is_file() or not (source / "Source").is_dir():
            raise RuntimeError("Plugin descriptor or source is missing: " + str(source))
        if not any((source / "Source").rglob("*.Build.cs")):
            raise RuntimeError("Plugin source is incomplete: " + str(source))
        if destination.exists():
            continue
        print(("Would copy plugin: " if dry_run else "Copying plugin: ") + str(source) + " -> " + str(destination), flush=True)
        if not dry_run:
            shutil.copytree(source, destination, ignore=shutil.ignore_patterns("Intermediate", ".git", ".svn", "*.pdb"))


def prepare_cesium_cook_guard(project_root, dry_run):
    """Prevent Cook from streaming external tiles without changing their URLs."""
    source = project_root / "Plugins/cesium-unreal/Source/CesiumRuntime/Private/Cesium3DTileset.cpp"
    if not source.is_file():
        raise RuntimeError("Cesium source is missing: " + str(source))
    raw = source.read_bytes()
    # Latin-1 maps each non-UTF-16 byte unchanged, including an existing UTF-8 BOM.
    encoding = "utf-16-le" if raw.startswith(b"\xff\xfe") else "utf-16-be" if raw.startswith(b"\xfe\xff") else "latin-1"
    content = raw.decode(encoding)
    guard_pattern = r"\s*(?://[^\r\n]*(?:\r\n|\r|\n)\s*)*if\s*\(\s*IsRunningCookCommandlet\s*\(\s*\)\s*\)\s*\{\s*return\s*;\s*\}"
    functions = [
        ("LoadTileset", r"\s*", "Skip external 3D Tiles streaming while cooking; URLs remain serialized."),
        ("Tick", r"\s*float\s+DeltaTime\s*", "Cook does not create a streamed tileset for this actor to update."),
    ]
    changed = False
    for name, parameters, comment in functions:
        pattern = r"\bvoid\s+ACesium3DTileset::" + name + r"\s*\(" + parameters + r"\)\s*\{"
        declarations = list(re.finditer(pattern, content))
        if len(declarations) != 1:
            raise RuntimeError("Expected one Cesium ACesium3DTileset::" + name + " definition: " + str(source))
        offset = declarations[0].end()
        body = content[offset:]
        if re.match(guard_pattern, body):
            continue
        print(("Would add Cesium Cook guard: " if dry_run else "Adding Cesium Cook guard: ") + name + " in " + str(source), flush=True)
        newline_match = re.search(r"\r\n|\n|\r", body)
        newline = newline_match.group() if newline_match else os.linesep
        guard = newline.join([
            "", "  // " + comment,
            "  if (IsRunningCookCommandlet())", "  {", "    return;", "  }", "",
        ])
        content = content[:offset] + guard + body
        changed = True
    if changed and not dry_run:
        source.write_bytes(content.encode(encoding))


def run_uat(command, project_root, log_path):
    """Stream the complete UAT output to both the console and a UTF-8 log."""
    with log_path.open("w", encoding="utf-8") as log:
        with subprocess.Popen(
            command,
            cwd=project_root,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        ) as process:
            for line in process.stdout:
                print(line, end="", flush=True)
                log.write(line)
                log.flush()
            return process.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("configuration", nargs="?", default="shipping", type=str.lower, choices=["debug", "shipping"])
    parser.add_argument("cook_flavor", nargs="?", default="ASTC", type=str.upper, choices=["ASTC", "ETC2"])
    parser.add_argument("--dry-run", action="store_true", help="Print the command without changing files or packaging")
    args = parser.parse_args()
    project_root = Path(__file__).resolve().parents[2]
    project = project_root / "ChenZhou.uproject"
    if not project.is_file():
        raise RuntimeError("Project was not found: " + str(project))
    # Cook every business map and its dependencies instead of vendor samples.
    content_root = project_root / "Content"
    map_files = sorted((content_root / "MAP").rglob("*.umap"), key=lambda path: path.as_posix().casefold())
    maps = ["/Game/" + path.relative_to(content_root).with_suffix("").as_posix() for path in map_files]
    if not maps:
        raise RuntimeError("No business maps were found under Content/MAP. Restore the complete project content before packaging.")
    engine = find_engine(project)
    editor = engine / "Binaries/Win64/UnrealEditor-Cmd.exe"
    if not editor.is_file():
        raise RuntimeError("Command-line editor was not found: " + str(editor))
    output_root = project_root / "Pack"
    output, version = choose_output(output_root)
    log_path = output_root / (output.name + "-BuildCookRun.log")
    configuration = "Shipping" if args.configuration == "shipping" else "DebugGame"
    command = [
        str(engine / "Build/BatchFiles/RunUAT.bat"),
        "-ScriptsForProject=" + str(project),
        "Turnkey", "-command=VerifySdk", "-platform=Android", "-UpdateIfNeeded", "-project=" + str(project),
        "BuildCookRun", "-project=" + str(project),
        "-noP4", "-nocompile", "-utf8output", "-platform=Android",
        "-build", "-cook", "-map=" + "+".join(maps), "-CookCultures=en", "-unversionedcookedcontent", "-pak", "-compressed",
        "-manifests", "-stage", "-package", "-clientconfig=" + configuration, "-unrealexe=" + str(editor),
        "-target=" + project.stem, "-cookflavor=" + args.cook_flavor,
        "-AdditionalCookerOptions=-CustomConfig=AndroidCook",
        "-skipcookingeditorcontent", "-archive", "-archivedirectory=" + str(output),
        "-iostore", "-nodebuginfo", "-nocompileuat",
        "-createreleaseversionroot=" + str(output_root / "Releases"), "-createreleaseversion=" + version,
    ]
    if (engine / "Build/InstalledBuild.txt").is_file():
        command.append("-installed")
    print("Project: " + str(project), flush=True)
    print("Engine: " + str(engine), flush=True)
    print("Configuration: " + configuration + " / Android " + args.cook_flavor, flush=True)
    print("Business maps (%s):\n%s" % (len(maps), "\n".join(maps)), flush=True)
    print("Output: " + str(output), flush=True)
    print("Baseline: " + str(output_root / "Releases" / version), flush=True)
    print("Log: " + str(log_path), flush=True)
    print("Command: " + subprocess.list2cmdline(command), flush=True)
    prepare_cesium_cook_guard(project_root, args.dry_run)
    ensure_local_plugins(project_root, engine, args.dry_run)
    if args.dry_run:
        return 0
    output.mkdir(parents=True, exist_ok=False)
    result = run_uat(command, project_root, log_path)
    # Only a confirmed Cook failure permits one retry that skips the build.
    if result and COOK_FAILURE.search(log_path.read_text(encoding="utf-8")):
        retry_log = output_root / (output.name + "-CookRetry.log")
        print("Cook failed; retrying once with -skipbuild. Log: " + str(retry_log), flush=True)
        result = run_uat(command + ["-skipbuild"], project_root, retry_log)
    print("Packaging succeeded: " + str(output) if result == 0 else "Packaging failed (%s). See %s" % (result, output_root), flush=True)
    return result


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, RuntimeError) as error:
        print("Error: " + str(error), file=sys.stderr)
        sys.exit(1)
