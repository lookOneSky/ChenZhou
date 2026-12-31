"""Package ChenZhou for Android with the project's registered Unreal Engine."""

import argparse
from datetime import datetime
import filecmp
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import winreg
import zipfile


COOK_FAILURE_EXIT_CODE = 25
BLUEPRINT_COMPILE_FAILURE = re.compile(
    r"^LogBlueprint:[ \t]*Error:[^\r\n]*\[Compiler\][^\r\n]*",
    re.IGNORECASE | re.MULTILINE,
)
NIAGARA_COMPILE_FAILURE = re.compile(
    r"^LogNiagara:\s*(?:Warning|Error):[^\r\n]*\berror(?:\s+[A-Za-z]+\d+)?:",
    re.IGNORECASE | re.MULTILINE,
)
BUILD_FAILURE_DETAIL = re.compile(
    r"\bfatal error\b|\berror(?:\s+[A-Za-z]+\d+)?\s*:|^FAILED:|"
    r"^Execution failed for task|\b[A-Za-z]*Exception:|^A conflicting instance of ",
    re.IGNORECASE,
)


def find_engine(project, requested=None):
    """Use an explicit local override before the project's engine association."""
    association = json.loads(project.read_text(encoding="utf-8-sig"))["EngineAssociation"]
    override = requested or os.environ.get("UE_ENGINE_ROOT")
    registered = None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"SOFTWARE\Epic Games\Unreal Engine\Builds") as key:
            registered = Path(winreg.QueryValueEx(key, association)[0])
    except OSError:
        pass

    expected = association if re.fullmatch(r"\d+\.\d+", association) else None
    if override and expected is None and registered is not None:
        # Source-built engines are registered by GUID, so the version is in the registered build.
        try:
            expected = read_engine_version(engine_directory(registered) / "Build/Build.version")
        except (OSError, ValueError, KeyError):
            pass

    candidates = [Path(override)] if override else []
    if not override:
        if registered is not None:
            candidates.append(registered)
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                    "SOFTWARE\\EpicGames\\Unreal Engine\\" + association,
                                    0, winreg.KEY_READ | view) as key:
                    candidates.append(Path(winreg.QueryValueEx(key, "InstalledDirectory")[0]))
            except OSError:
                continue
        # Launcher installs are not always registered under HKLM.
        manifest = Path(os.environ.get("PROGRAMDATA", r"C:\ProgramData")) / "Epic/UnrealEngineLauncher/LauncherInstalled.dat"
        if manifest.is_file():
            try:
                installations = json.loads(manifest.read_text(encoding="utf-8-sig"))
                for item in installations.get("InstallationList", []):
                    if item.get("AppName") == "UE_" + association and item.get("InstallLocation"):
                        candidates.append(Path(item["InstallLocation"]))
            except (OSError, ValueError):
                pass
        candidates.append(Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Epic Games" / ("UE_" + association))
    for candidate in candidates:
        engine = engine_directory(candidate)
        if (engine / "Build/BatchFiles/RunUAT.bat").is_file():
            actual = read_engine_version(engine / "Build/Build.version")
            if expected is not None and actual != expected:
                raise RuntimeError("Engine version " + actual + " does not match project " + expected + ": " + str(engine))
            return engine.resolve()
    raise RuntimeError("Unreal Engine was not found. Set android.engine_root or UE_ENGINE_ROOT to its installation directory.")


def engine_directory(installation):
    installation = installation.expanduser()
    return installation if installation.name.casefold() == "engine" else installation / "Engine"


def read_engine_version(build):
    version = json.loads(build.read_text(encoding="utf-8-sig"))
    return f"{version['MajorVersion']}.{version['MinorVersion']}"


def android_environment(engine, settings, requested_java=None):
    """Select the engine's SDK/NDK and JDK 21 only for packaging child processes."""
    environment = os.environ.copy()
    # UAT's per-target UbtArgs are too late for UBT's process-wide mutex option.
    environment["UBT_EXTRA_ARGS"] = (environment.get("UBT_EXTRA_ARGS", "") + " -WaitMutex").strip()
    # Zen uses bracketed IPv6 URLs; keep all loopback requests off inherited proxies.
    proxy_bypass = environment.get("no_proxy") or environment.get("NO_PROXY", "")
    proxy_bypass = ",".join(filter(None, [proxy_bypass, "localhost", "127.0.0.1", "::1", "[::1]"]))
    environment["NO_PROXY"] = proxy_bypass
    environment["no_proxy"] = proxy_bypass
    sdk = Path(settings.get("sdk_root") or environment.get("ANDROID_HOME") or environment.get("ANDROID_SDK_ROOT") or
               str(Path(environment["LOCALAPPDATA"]) / "Android/Sdk")).expanduser().resolve()
    sdk_settings = engine / "Config/Android/Android_SDK.json"
    # Older manifests may contain a trailing comma before the closing brace.
    versions = json.loads(re.sub(r",\s*([}\]])", r"\1", sdk_settings.read_text(encoding="utf-8-sig")))
    platform = versions["platforms"]
    build_tools = versions["build-tools"]
    ndk = sdk / "ndk" / versions["ndk"]
    if not (sdk / "platforms" / platform / "android.jar").is_file():
        raise RuntimeError("Android platform is not installed: " + str(sdk / "platforms" / platform))
    if not (sdk / "build-tools" / build_tools / "aapt2.exe").is_file():
        raise RuntimeError("Android build tools are not installed: " + str(sdk / "build-tools" / build_tools))
    if not (ndk / "source.properties").is_file() or not (ndk / "toolchains/llvm").is_dir():
        raise RuntimeError("The engine's Android NDK is not installed: " + str(ndk))
    java_value = requested_java or settings.get("java_root") or environment.get("JAVA_HOME")
    if not java_value:
        raise RuntimeError("Set android.java_root to a JDK 21 installation in pack_android.json.")
    java = Path(java_value).expanduser().resolve()
    release = java / "release"
    if not (java / "bin/java.exe").is_file() or not release.is_file():
        raise RuntimeError("Java was not found: " + str(java))
    if not re.search(r'^JAVA_VERSION="21(?:\.|\")', release.read_text(encoding="utf-8"), re.MULTILINE):
        raise RuntimeError("UE 5.8 requires JDK 21: " + str(java))
    environment["ANDROID_HOME"] = str(sdk)
    environment["ANDROID_SDK_ROOT"] = str(sdk)
    for name in ("NDKROOT", "NDK_ROOT", "ANDROID_NDK_HOME", "ANDROID_NDK_ROOT"):
        environment[name] = str(ndk)
    environment["JAVA_HOME"] = str(java)
    environment["PATH"] = str(java / "bin") + os.pathsep + environment.get("PATH", "")
    # Clear local editor paths so UAT, UBT and Cook use this process environment.
    sdk_section = "-ini:Engine:[/Script/AndroidPlatformEditor.AndroidSDKSettings]:"
    runtime_section = "-ini:Engine:[/Script/AndroidRuntimeSettings.AndroidRuntimeSettings]:"
    overrides = [sdk_section + name + "=" for name in ("SDKPath", "NDKPath", "JavaPath")]
    overrides.extend([runtime_section + "SDKAPILevelOverride=" + platform,
                      runtime_section + "BuildToolsOverride=" + build_tools])
    print("Android SDK: " + str(sdk) + " / " + platform + " / Build-tools " + build_tools, flush=True)
    print("NDK: " + str(ndk) + "\nJava: " + str(java), flush=True)
    return environment, overrides


def choose_output(output_root):
    """Reserve a distinct name for packages, logs and release baselines."""
    version = datetime.now().strftime("%Y%m%d%H%M")
    output = output_root / version
    index = 1
    while (output.exists() or (output_root / (output.name + "-BuildCookRun.log")).exists()
           or (output_root / (output.name + "-CookRetry.log")).exists()
           or (output_root / "Releases" / output.name).exists()):
        output = output_root / (version + "_%02d" % index)
        index += 1
    return output, output.name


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


def ensure_android_geos(project_root, settings, dry_run):
    """Restore missing ARM64 libraries from an explicitly configured matching SDK."""
    destination = project_root / "Plugins/DasApplication/Source/ThirdParty/geos"
    libraries = [Path("lib/Android/arm64-v8a") / name for name in ("libgeos.a", "libgeos_c.a")]
    missing = [relative for relative in libraries if not (destination / relative).is_file()]
    if not missing:
        return
    requested = settings.get("geos_root")
    if not requested:
        raise RuntimeError("Android GEOS libraries are missing. Set android.geos_root to a matching GEOS SDK directory.")
    source = Path(requested).expanduser()
    if not source.is_absolute():
        source = project_root / source
    source = source.resolve()
    versions = []
    for root in (destination, source):
        header = root / "include/geos/geos/version.h"
        match = re.search(r'^#define\s+GEOS_VERSION\s+"([^"]+)"',
                          header.read_text(encoding="utf-8-sig"), re.MULTILINE)
        if not match:
            raise RuntimeError("Cannot read GEOS version: " + str(header))
        versions.append(match.group(1))
    if versions[0] != versions[1]:
        raise RuntimeError("GEOS version mismatch: project " + versions[0] + ", source " + versions[1])
    # Check every source before copying so an incomplete SDK fails before UAT.
    for relative in missing:
        with (source / relative).open("rb") as library:
            if library.read(8) != b"!<arch>\n":
                raise RuntimeError("Invalid GEOS static archive: " + str(source / relative))
    for relative in missing:
        print(("Would copy GEOS " if dry_run else "Copying GEOS ") + versions[0] + ": " +
              str(source / relative) + " -> " + str(destination / relative), flush=True)
        if not dry_run:
            (destination / relative).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source / relative, destination / relative)


def ensure_android_cesium(project_root, settings, dry_run):
    """Restore the complete ARM64 library set only from a matching local plugin."""
    plugin = project_root / "Plugins/cesium-unreal"
    library_relative = Path("Source/ThirdParty/lib/Android-aarch64-Release")
    destination = plugin / library_relative
    required = ("libCesium3DTilesSelection.a", "libCesiumAsync.a", "libDasCesium.a", "libasync++.a")
    requested = settings.get("cesium_root")
    if not requested:
        if all((destination / name).is_file() for name in required):
            return False
        raise RuntimeError("Cesium Android libraries are missing. Set android.cesium_root to a matching Cesium plugin directory.")
    source = Path(requested).expanduser()
    if not source.is_absolute():
        source = project_root / source
    source = source.resolve()
    versions = [json.loads((root / "CesiumForUnreal.uplugin").read_text(encoding="utf-8-sig"))["VersionName"]
                for root in (plugin, source)]
    if versions[0] != versions[1]:
        raise RuntimeError("Cesium version mismatch: project " + versions[0] + ", source " + versions[1])
    # Custom Cesium builds can share a version number but expose different native APIs.
    headers = [root / "Source/ThirdParty/include" for root in (plugin, source)]
    files = [{path.relative_to(root) for path in root.rglob("*") if path.is_file()} for root in headers]
    if not files[0] or files[0] != files[1]:
        raise RuntimeError("Cesium SDK headers do not match the configured source: " + str(source))
    for relative in sorted(files[0]):
        if not filecmp.cmp(headers[0] / relative, headers[1] / relative, shallow=False):
            raise RuntimeError("Cesium SDK header differs from configured source: " + str(relative))
    source_libraries = source / library_relative
    libraries = sorted(source_libraries.glob("lib*.a"))
    if not set(required).issubset({path.name for path in libraries}):
        raise RuntimeError("Cesium ARM64 SDK is incomplete: " + str(source_libraries))
    missing = []
    # Validate the whole set before changing the project; never overwrite local libraries.
    for library in libraries:
        with library.open("rb") as stream:
            if stream.read(8) != b"!<arch>\n":
                raise RuntimeError("Invalid Cesium static archive: " + str(library))
        target = destination / library.name
        if target.exists():
            if not filecmp.cmp(library, target, shallow=False):
                raise RuntimeError("Cesium Android library differs from configured SDK: " + str(target))
        else:
            missing.append(library)
    if missing:
        print(("Would copy Cesium " if dry_run else "Copying Cesium ") + versions[0] + " Android libraries (%s): " % len(missing) +
              str(source_libraries) + " -> " + str(destination), flush=True)
        if not dry_run:
            destination.mkdir(parents=True, exist_ok=True)
            for library in missing:
                shutil.copy2(library, destination / library.name)
    return bool(missing)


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


def run_uat(command, project_root, log_path, environment):
    """Stream the complete UAT output to both the console and a UTF-8 log."""
    with log_path.open("w", encoding="utf-8") as log:
        with subprocess.Popen(
            command,
            cwd=project_root,
            env=environment,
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


def failure_summary(content):
    """Show the first concrete error from the last UAT phase that started."""
    summary = None
    for line in content.splitlines():
        if line.startswith("********** ") and line.endswith(" COMMAND STARTED **********"):
            summary = None
        elif summary is None and BUILD_FAILURE_DETAIL.search(line):
            summary = line.strip()[:2000]
    return summary or "No detailed error was found; inspect the complete UAT log."


def blueprint_compile_error(content):
    errors = BLUEPRINT_COMPILE_FAILURE.findall(content)
    # A missing function explains the stale pin errors emitted before it.
    return next((error for error in errors if "could not find a function named" in error.casefold()),
                errors[0] if errors else None)


def read_android_settings(project_root):
    """Read project Android settings in platform override order."""
    settings = {}
    for relative in ("Config/DefaultEngine.ini", "Config/Android/AndroidEngine.ini"):
        path = project_root / relative
        if not path.is_file():
            continue
        in_android_section = False
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.strip()
            if line.startswith("["):
                in_android_section = line == "[/Script/AndroidRuntimeSettings.AndroidRuntimeSettings]"
            elif in_android_section and line and not line.startswith((";", "#")) and "=" in line:
                key, value = line.split("=", 1)
                settings[key.strip()] = value.strip().strip('"')
    return settings


def android_apk_name(project, configuration):
    suffix = "" if configuration == "Development" else "-Android-" + configuration
    return project.stem + suffix + "-arm64.apk"


def validate_apk(archive, project, configuration, android_settings, apk_only=False):
    """Reject incomplete APKs even when UAT reports success."""
    expected = android_apk_name(project, configuration)
    candidates = list(archive.rglob(expected))
    if len(candidates) != 1:
        raise RuntimeError("Expected one archived APK: " + expected)
    apk = candidates[0]
    inside_apk = android_settings.get("bPackageDataInsideApk", "False").casefold() == "true"
    with zipfile.ZipFile(apk) as package:
        if apk_only and any(name.startswith("assets/") and name.endswith(".obb.png")
                            for name in package.namelist()):
            raise RuntimeError("APK-only output unexpectedly contains embedded OBB data: " + str(apk))
        required = {"AndroidManifest.xml", "classes.dex", "lib/arm64-v8a/libUnreal.so"}
        if inside_apk and not apk_only:
            required.add("assets/main.obb.png")
        missing = required - set(package.namelist())
        if missing:
            raise RuntimeError("APK is missing required content: " + ", ".join(sorted(missing)))
        damaged = package.testzip()
        if damaged:
            raise RuntimeError("APK CRC check failed: " + damaged)
    if apk_only and any(archive.rglob("*.obb")):
        raise RuntimeError("APK-only output unexpectedly contains an OBB: " + str(archive))
    if not apk_only and not inside_apk and not any(archive.rglob("*.obb")):
        raise RuntimeError("Android data is external, but no OBB was archived: " + str(archive))
    return apk


def write_apk_only_installer(apk, adb, serial=""):
    """Replace UAT's full installer so updates preserve device OBBs and app data."""
    installer = apk.with_name("Install_" + apk.stem + ".bat")
    lines = [
        "@echo off", "setlocal EnableExtensions DisableDelayedExpansion",
        "rem APK update only. Keep the matching external OBB already on the device.",
        "rem Optional first argument: ADB device serial.",
        'set "ADB=' + str(adb).replace("%", "%%") + '"',
        'if not exist "%ADB%" set "ADB=adb"',
        'set "DEVICE_SERIAL=' + serial.replace("%", "%%") + '"',
        'if not "%~1"=="" set "DEVICE_SERIAL=%~1"',
        "if defined DEVICE_SERIAL (",
        '    "%ADB%" -s "%DEVICE_SERIAL%" install -r "%~dp0' + apk.name.replace("%", "%%") + '"',
        ") else (",
        '    "%ADB%" install -r "%~dp0' + apk.name.replace("%", "%%") + '"',
        ")", 'set "INSTALL_RESULT=%errorlevel%"',
        'if not "%INSTALL_RESULT%"=="0" pause',
        "exit /b %INSTALL_RESULT%",
    ]
    installer.write_bytes(("\r\n".join(lines) + "\r\n").encode("utf-8"))
    return installer


def resolve_adb(project_root, requested):
    """Prefer JSON configuration, then PATH and the current Android SDK."""
    if requested:
        candidate = Path(requested).expanduser()
        if not candidate.is_absolute():
            candidate = project_root / candidate
        if candidate.is_file():
            return str(candidate.resolve())
        raise RuntimeError("ADB was not found: " + str(candidate))
    inherited = shutil.which("adb")
    if inherited:
        return inherited
    sdk = Path(os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT") or
               str(Path(os.environ["LOCALAPPDATA"]) / "Android/Sdk"))
    candidate = sdk / "platform-tools/adb.exe"
    if candidate.is_file():
        return str(candidate)
    raise RuntimeError("ADB was not found. Set diagnostics.adb in pack_android.json.")


def collect_logs(project_root, project, config, dry_run):
    """Read Pico logs without installing, restarting, or changing permissions."""
    settings = config.get("diagnostics", {})
    adb = resolve_adb(project_root, settings.get("adb", ""))
    android_settings = read_android_settings(project_root)
    package = settings.get("package_name", "") or android_settings.get("PackageName") or "com.YourCompany.[PROJECT]"
    package = package.replace("[PROJECT]", project.stem)
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+", package):
        raise RuntimeError("Cannot determine the Android package name. Set diagnostics.package_name.")
    output_root = Path(settings.get("output_directory", "Script/Logs")).expanduser()
    if not output_root.is_absolute():
        output_root = project_root / output_root
    output, _ = choose_output(output_root.resolve())
    serial = settings.get("device_serial", "")
    print("Package: " + package + "\nADB: " + adb + "\nLogs: " + str(output), flush=True)
    if dry_run:
        print("Would read logcat (all/crash buffers), device/permission information, /sdcard/Das, Saved/Logs and Saved/Diagnostics logs.")
        return 0
    devices = subprocess.run([adb, "devices"], capture_output=True, text=True, timeout=30,
                             encoding="utf-8", errors="replace")
    if devices.returncode:
        raise RuntimeError("adb devices failed: " + devices.stderr.strip())
    connected = [line.split()[0] for line in devices.stdout.splitlines()[1:] if line.endswith("\tdevice")]
    if serial:
        if serial not in connected:
            raise RuntimeError("The configured Pico device is not connected or authorized: " + serial)
    elif len(connected) == 1:
        serial = connected[0]
    else:
        raise RuntimeError("Connect and authorize one Pico, or set diagnostics.device_serial.")
    output.mkdir(parents=True, exist_ok=False)
    base = [adb, "-s", serial]
    results = []

    def capture(name, arguments):
        # Keep failed path and permission checks alongside successful reads.
        command = base + arguments
        try:
            result = subprocess.run(command, capture_output=True, timeout=60)
            content = result.stdout.decode("utf-8", errors="replace")
            error = result.stderr.decode("utf-8", errors="replace")
            (output / name).write_text(content + ("\n[stderr]\n" + error if error else ""), encoding="utf-8")
            results.append({"file": name, "command": command, "exit_code": result.returncode})
            return content if result.returncode == 0 else ""
        except subprocess.TimeoutExpired:
            (output / name).write_text("ADB command timed out after 60 seconds.\n", encoding="utf-8")
            results.append({"file": name, "command": command, "exit_code": "timeout"})
            return ""

    logcat = capture("Logcat.txt", ["logcat", "-d", "-v", "threadtime", "-b", "all"])
    capture("Crash.txt", ["logcat", "-d", "-v", "threadtime", "-b", "crash"])
    filtered = [line for line in logcat.splitlines()
                if re.search(r"DasTilesDiag|Cesium|LogHttp|Permission denied|EACCES|FATAL EXCEPTION", line, re.I)]
    (output / "TilesetFiltered.txt").write_text("\n".join(filtered) + "\n", encoding="utf-8")
    capture("Device.txt", ["shell", "getprop"])
    capture("PackagePermissions.txt", ["shell", "dumpsys", "package", package])
    capture("AppOps.txt", ["shell", "appops", "get", package])
    capture("DasDirectory.txt", ["shell", "ls", "-la", "/sdcard/Das"])
    capture("3DTilesConfig.json", ["shell", "cat", "/sdcard/Das/3DTilesConfig.json"])
    # UE storage modes use different Saved paths; try each without modifying the app.
    saved_roots = [
        f"/sdcard/Android/data/{package}/files/UnrealGame/{project.stem}/{project.stem}/Saved",
        f"/sdcard/UnrealGame/{project.stem}/{project.stem}/Saved",
        f"/sdcard/UE4Game/{project.stem}/{project.stem}/Saved",
    ]
    shared = capture("DiagnosticsShared.log", ["shell", "cat", "/sdcard/Das/Diagnostics/DasTilesetDiagnostics.log"])
    diagnostic_found = bool(shared.strip())
    for index, saved in enumerate(saved_roots, 1):
        capture(f"UELogsExternal{index}.txt", ["pull", f"{saved}/Logs", str(output / f"UELogsExternal{index}")])
        content = capture(f"DiagnosticsExternal{index}.log", ["shell", "cat", f"{saved}/Diagnostics/DasTilesetDiagnostics.log"])
        diagnostic_found = diagnostic_found or bool(content.strip())
    internal = f"files/UnrealGame/{project.stem}/{project.stem}/Saved/Diagnostics/DasTilesetDiagnostics.log"
    content = capture("DiagnosticsInternal.log", ["shell", "run-as", package, "cat", internal])
    diagnostic_found = diagnostic_found or bool(content.strip())
    result = {"device_serial": serial, "package_name": package, "diagnostic_found": diagnostic_found,
              "collected": datetime.now().isoformat(timespec="seconds"), "commands": results}
    (output / "Result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Pico logs collected: " + str(output), flush=True)
    if not diagnostic_found:
        print("No dedicated diagnostics log was readable; failed path checks are recorded in Result.json.")
    return 0 if logcat else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("legacy_configuration", nargs="?", type=str.lower,
                        choices=["debug", "debuggame", "development", "shipping"])
    parser.add_argument("cook_flavor", nargs="?", default="ASTC", type=str.upper, choices=["ASTC", "ETC2"])
    parser.add_argument("--configuration", type=str.lower, choices=["development", "shipping", "debuggame"],
                        help="Override the Android configuration; defaults to JSON or Development")
    parser.add_argument("--config", type=Path, default=Path(__file__).with_suffix(".json"),
                        help="Android packaging and Pico diagnostics JSON configuration")
    parser.add_argument("--engine-root", help="Override the detected engine installation for this project version")
    parser.add_argument("--java-root", type=Path, help="Override android.java_root with a JDK 21 installation")
    parser.add_argument("--collect-logs", action="store_true", help="Only collect Pico diagnostics through ADB")
    parser.add_argument("--apk-only", action="store_true",
                        help="Build only the APK; skip Cook/Stage/OBBs and reuse matching external device data")
    parser.add_argument("--dry-run", action="store_true", help="Print the command without changing files or packaging")
    parser.add_argument("--nopause", "-nopause", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    project_root = Path(__file__).resolve().parents[3]
    project = project_root / "ChenZhou.uproject"
    if not project.is_file():
        raise RuntimeError("Project was not found: " + str(project))
    config = json.loads(args.config.read_text(encoding="utf-8-sig"))
    if args.collect_logs:
        return collect_logs(project_root, project, config, args.dry_run)
    configurations = {"debug": "DebugGame", "debuggame": "DebugGame", "development": "Development", "shipping": "Shipping"}
    requested = args.configuration or args.legacy_configuration or config.get("android", {}).get("configuration", "Development")
    if not isinstance(requested, str) or requested.casefold() not in configurations:
        raise RuntimeError("android.configuration must be Development, Shipping, or DebugGame.")
    configuration = configurations[requested.casefold()]
    maps = []
    if not args.apk_only:
        # Cook every business map and its dependencies instead of vendor samples.
        content_root = project_root / "Content"
        map_files = sorted((content_root / "MAP").rglob("*.umap"), key=lambda path: path.as_posix().casefold())
        maps = ["/Game/" + path.relative_to(content_root).with_suffix("").as_posix() for path in map_files]
        if not maps:
            raise RuntimeError("No business maps were found under Content/MAP. Restore the complete project content before packaging.")
    android = config.get("android", {})
    engine = find_engine(project, args.engine_root or android.get("engine_root"))
    environment, overrides = android_environment(engine, android, args.java_root)
    editor = engine / "Binaries/Win64/UnrealEditor-Cmd.exe"
    if not args.apk_only and not editor.is_file():
        raise RuntimeError("Command-line editor was not found: " + str(editor))
    output_root = Path(android.get("output_directory", "Pack")).expanduser()
    if not output_root.is_absolute():
        output_root = project_root / output_root
    output_root = output_root.resolve()
    output, version = choose_output(output_root)
    log_path = output_root / (output.name + "-BuildCookRun.log")
    # Isolate Cook caches while retaining the project's Android-only redirects.
    cook_user = Path("Saved/PackagingLogs/Android") / output.name / "CookUser"
    command = [
        str(engine / "Build/BatchFiles/RunUAT.bat"),
        "-WaitForUATMutex",
        "-ScriptsForProject=" + str(project),
        "Turnkey", "-command=VerifySdk", "-platform=Android", "-UpdateIfNeeded", "-project=" + str(project),
        "BuildCookRun", "-project=" + str(project),
        "-noP4", "-nocompile", "-utf8output", "-platform=Android",
        # Reevaluate native SDK libraries even after an interrupted dependency restore.
        "-UbtArgs=-NoUBTMakefiles" + (" -NoObbs" if args.apk_only else ""),
        "-build", "-package", "-clientconfig=" + configuration,
        "-target=" + project.stem, "-cookflavor=" + args.cook_flavor,
        "-archive", "-archivedirectory=" + str(output),
        "-nocompileuat",
    ]
    if args.apk_only:
        # NoObbs skips both OBB creation and archiving. Native Android file IO
        # still mounts existing external OBBs using the unchanged package version.
        command.extend(["-NoObbs", "-skipcook", "-skipstage", "-skippak", "-skipiostore", "-skipbuildeditor"])
        runtime_section = "-ini:Engine:[/Script/AndroidRuntimeSettings.AndroidRuntimeSettings]:"
        overrides.extend([runtime_section + "bPackageDataInsideApk=False", runtime_section + "bEnableBundle=False"])
    else:
        command.extend([
            "-cook", "-map=" + "+".join(maps), "-CookCultures=en", "-unversionedcookedcontent", "-pak", "-compressed",
            "-manifests", "-stage", "-unrealexe=" + str(editor), "-iostore",
            "-AdditionalCookerOptions=-CustomConfig=AndroidCook -UserDir=" + cook_user.as_posix(),
            "-createreleaseversionroot=" + str(output_root / "Releases"), "-createreleaseversion=" + version,
        ])
    if configuration == "Shipping":
        command.append("-nodebuginfo")
    if (engine / "Build/InstalledBuild.txt").is_file():
        command.append("-installed")
    command.extend(overrides)
    print("Project: " + str(project), flush=True)
    print("Engine: " + str(engine), flush=True)
    print("Configuration: " + configuration + " / Android " + args.cook_flavor, flush=True)
    if args.apk_only:
        print("APK only: Cook, Stage, Pak/IoStore, OBB creation and release baseline are skipped.", flush=True)
        print("Requires matching external OBB data on the device; keep package name, store version and signing key unchanged.", flush=True)
        print("If the previous APK contained its data, deploy that data as external OBBs once before updating the APK.", flush=True)
    else:
        print("Business maps (%s):\n%s" % (len(maps), "\n".join(maps)), flush=True)
    print("Output: " + str(output), flush=True)
    if not args.apk_only:
        print("Baseline: " + str(output_root / "Releases" / version), flush=True)
    print("Log: " + str(log_path), flush=True)
    ensure_android_geos(project_root, android, args.dry_run)
    ensure_android_cesium(project_root, android, args.dry_run)
    if not args.apk_only:
        prepare_cesium_cook_guard(project_root, args.dry_run)
    ensure_local_plugins(project_root, engine, args.dry_run)
    print("Command: " + subprocess.list2cmdline(command), flush=True)
    if args.dry_run:
        return 0
    output.mkdir(parents=True, exist_ok=False)
    if args.apk_only:
        diagnostics = config.get("diagnostics", {})
        requested_adb = diagnostics.get("adb")
        apk_only_adb = (resolve_adb(project_root, requested_adb) if requested_adb else
                        str(Path(environment["ANDROID_HOME"]) / "platform-tools/adb.exe"))
        # NoObbs skips generating the installer, but UAT still archives it.
        # Supply the safe installer before UAT, including for the first build.
        source_apk = project_root / "Binaries/Android" / android_apk_name(project, configuration)
        source_apk.parent.mkdir(parents=True, exist_ok=True)
        write_apk_only_installer(source_apk, apk_only_adb, diagnostics.get("device_serial", ""))
    else:
        (project_root / cook_user).mkdir(parents=True, exist_ok=True)
    result = run_uat(command, project_root, log_path, environment)
    content = log_path.read_text(encoding="utf-8", errors="replace")
    blueprint_error = blueprint_compile_error(content)
    # Exit code 25 identifies a Cook failure. Blueprint compiler errors need an asset fix.
    if not args.apk_only and result == COOK_FAILURE_EXIT_CODE and not blueprint_error:
        retry_log = output_root / (output.name + "-CookRetry.log")
        print("First Cook error: " + failure_summary(content), file=sys.stderr, flush=True)
        print("Cook failed; retrying once with -skipbuild. Log: " + str(retry_log), flush=True)
        result = run_uat(command + ["-skipbuild"], project_root, retry_log, environment)
        log_path = retry_log
        content = log_path.read_text(encoding="utf-8", errors="replace")
        blueprint_error = blueprint_compile_error(content)
    if blueprint_error:
        result = result or COOK_FAILURE_EXIT_CODE
    # Niagara can report shader errors as warnings while UAT returns zero.
    shader_error = NIAGARA_COMPILE_FAILURE.search(content)
    if result == 0 and shader_error:
        print("Niagara shader compilation failed: " + shader_error.group(0), file=sys.stderr, flush=True)
        result = 7
    if result == 0:
        apk = validate_apk(output, project, configuration, read_android_settings(project_root), args.apk_only)
        if args.apk_only:
            installer = write_apk_only_installer(apk, apk_only_adb, diagnostics.get("device_serial", ""))
            print("APK update installer (keeps device data): " + str(installer), flush=True)
        print("Packaging succeeded: " + str(apk), flush=True)
    else:
        if blueprint_error:
            print("Blueprint compilation failed: " + blueprint_error, file=sys.stderr, flush=True)
        else:
            print("Build error: " + failure_summary(content), file=sys.stderr, flush=True)
        print("Packaging failed (%s). See %s" % (result, log_path), flush=True)
    return result


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, RuntimeError, zipfile.BadZipFile, subprocess.SubprocessError) as error:
        print("Error: " + str(error), file=sys.stderr)
        sys.exit(1)
