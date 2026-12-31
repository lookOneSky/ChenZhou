"""Packaging regressions that do not build or modify the Unreal project."""

import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from unittest.mock import patch


SCRIPT = Path(__file__).with_name("pack_android.py")
SPEC = importlib.util.spec_from_file_location("pack_android", SCRIPT)
pack_android = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pack_android)


class EngineSelectionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.association = "{A1CD8709-4DDA-0B43-8534-8FAF355E0B28}"
        self.project = self.root / "ChenZhou.uproject"
        self.project.write_text(json.dumps({"EngineAssociation": self.association}), encoding="utf-8")
        self.registered = self.install_engine("Registered", 8)

    def install_engine(self, name, minor):
        engine = self.root / name / "Engine"
        batch_files = engine / "Build/BatchFiles"
        batch_files.mkdir(parents=True)
        (batch_files / "RunUAT.bat").touch()
        (batch_files.parent / "Build.version").write_text(
            json.dumps({"MajorVersion": 5, "MinorVersion": minor}), encoding="utf-8",
        )
        return engine

    def test_registered_guid_rejects_an_override_for_another_engine_version(self):
        old_engine = self.install_engine("Old", 3)
        with patch.object(pack_android.winreg, "OpenKey"), patch.object(
            pack_android.winreg, "QueryValueEx", return_value=(str(self.registered.parent), 1),
        ):
            with self.assertRaisesRegex(RuntimeError, r"Engine version 5\.3 does not match project 5\.8"):
                pack_android.find_engine(self.project, str(old_engine.parent))
            alternate = self.install_engine("Alternate", 8)
            self.assertEqual(pack_android.find_engine(self.project, str(alternate)), alternate.resolve())

    def test_unregistered_guid_accepts_an_explicit_engine(self):
        with patch.object(pack_android.winreg, "OpenKey", side_effect=FileNotFoundError):
            self.assertEqual(pack_android.find_engine(self.project, str(self.registered)), self.registered.resolve())


class OutputSelectionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        clock = patch.object(pack_android, "datetime").start()
        self.addCleanup(patch.stopall)
        clock.now.return_value.strftime.return_value = "202612291200"

    def test_first_package_uses_the_same_release_name(self):
        output, version = pack_android.choose_output(self.root)
        self.assertEqual(output, self.root / "202612291200")
        self.assertEqual(version, output.name)
        self.assertFalse(output.exists())

    def test_existing_artifacts_are_not_reused(self):
        artifacts = [
            "202612291200",
            "202612291200-BuildCookRun.log",
            "202612291200-CookRetry.log",
            "Releases/202612291200",
        ]
        for index, relative in enumerate(artifacts):
            with self.subTest(artifact=relative):
                root = self.root / str(index)
                artifact = root / relative
                artifact.parent.mkdir(parents=True)
                artifact.write_text("previous build", encoding="utf-8")
                output, version = pack_android.choose_output(root)
                self.assertEqual(output.name, "202612291200_01")
                self.assertEqual(version, output.name)
                self.assertEqual(artifact.read_text(encoding="utf-8"), "previous build")
                self.assertFalse(output.exists())

    def test_repeated_package_skips_existing_release_suffixes(self):
        (self.root / "202612291200").mkdir()
        (self.root / "Releases/202612291200_01").mkdir(parents=True)
        output, version = pack_android.choose_output(self.root)
        self.assertEqual(output.name, "202612291200_02")
        self.assertEqual(version, output.name)


class FailureSummaryTests(unittest.TestCase):
    def test_clang_error_is_reported_after_copy_and_deprecation_warnings(self):
        error = "DasCusomStencilRendering.cpp(281,29): error: code will never be executed [-Werror,-Wunreachable-code]"
        content = "Failed to copy file: The process cannot access the file.\nwarning: deprecated API\n" + error
        self.assertEqual(pack_android.failure_summary(content), error)

    def test_msvc_and_uat_errors_are_reported(self):
        for error in (
            "Module.cpp(10): error C2039: missing member",
            "Unhandled exception: System.Exception: A conflicting instance of AutomationTool is already running.",
            r"A conflicting instance of Global\UnrealBuildTool_Mutex_715e3c27 is already running.",
        ):
            with self.subTest(error=error):
                self.assertEqual(pack_android.failure_summary(error), error)

    def test_package_failure_reports_the_error_after_cook(self):
        error = "Execution failed for task ':app:assembleDebug'."
        content = "\n".join((
            "********** COOK COMMAND STARTED **********",
            "LogCook: Error: earlier Cook message",
            "********** COOK COMMAND COMPLETED **********",
            "********** PACKAGE COMMAND STARTED **********",
            error,
        ))
        self.assertEqual(pack_android.failure_summary(content), error)

    def test_missing_blueprint_function_takes_priority_over_stale_pins(self):
        error = ('LogBlueprint: Error: [AssetLog] Open_C.umap: [Compiler] '
                 'Could not find a function named "Send Data To Web" in \'GameModel_C\'.')
        content = "\n".join((
            "LogBlueprint: Error: [AssetLog] Open_C.umap: [Compiler] In use pin Target no longer exists on node.",
            error,
        ))
        self.assertEqual(pack_android.blueprint_compile_error(content), error)
        self.assertIsNone(pack_android.blueprint_compile_error(content.replace(": Error:", ": Warning:")))


class CesiumLibraryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.project = root / "Project"
        self.plugin = self.project / "Plugins/cesium-unreal"
        self.source = root / "Matching SDK"
        self.settings = {"cesium_root": str(self.source)}
        self.relative = Path("Source/ThirdParty/lib/Android-aarch64-Release")
        self.destination = self.plugin / self.relative
        self.names = ("libCesium3DTilesSelection.a", "libCesiumAsync.a", "libDasCesium.a", "libasync++.a", "libExtra.a")
        for plugin in (self.plugin, self.source):
            include = plugin / "Source/ThirdParty/include/CesiumAsync"
            include.mkdir(parents=True)
            (include / "ThreadPool.h").write_text("matching native API", encoding="utf-8")
            (plugin / "CesiumForUnreal.uplugin").write_text('{"VersionName":"2.30.0"}', encoding="utf-8")
        libraries = self.source / self.relative
        libraries.mkdir(parents=True)
        for name in self.names:
            (libraries / name).write_bytes(b"!<arch>\n" + name.encode("ascii"))

    def test_copy_restores_the_complete_set_and_preserves_existing_files(self):
        self.destination.mkdir(parents=True)
        existing = self.destination / self.names[0]
        existing.write_bytes((self.source / self.relative / existing.name).read_bytes())
        modified = existing.stat().st_mtime_ns
        self.assertTrue(pack_android.ensure_android_cesium(self.project, self.settings, False))
        self.assertEqual({path.name for path in self.destination.iterdir()}, set(self.names))
        self.assertEqual(existing.stat().st_mtime_ns, modified)
        self.assertFalse(pack_android.ensure_android_cesium(self.project, self.settings, False))

    def test_dry_run_validates_without_creating_the_destination(self):
        self.assertTrue(pack_android.ensure_android_cesium(self.project, self.settings, True))
        self.assertFalse(self.destination.exists())

    def test_missing_sdk_is_reported_before_the_build(self):
        with self.assertRaisesRegex(RuntimeError, "android.cesium_root"):
            pack_android.ensure_android_cesium(self.project, {}, False)
        self.assertFalse(self.destination.exists())

    def test_same_version_with_different_native_headers_is_rejected(self):
        header = self.source / "Source/ThirdParty/include/CesiumAsync/ThreadPool.h"
        header.write_text("incompatible native API", encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "header differs"):
            pack_android.ensure_android_cesium(self.project, self.settings, False)
        self.assertFalse(self.destination.exists())

    def test_invalid_archive_is_rejected_before_any_copy(self):
        (self.source / self.relative / "libExtra.a").write_bytes(b"invalid archive")
        with self.assertRaisesRegex(RuntimeError, "Invalid Cesium static archive"):
            pack_android.ensure_android_cesium(self.project, self.settings, False)
        self.assertFalse(self.destination.exists())

    def test_different_local_library_is_preserved_and_reported(self):
        self.destination.mkdir(parents=True)
        existing = self.destination / "libExtra.a"
        existing.write_bytes(b"keep this local library")
        with self.assertRaisesRegex(RuntimeError, "differs from configured SDK"):
            pack_android.ensure_android_cesium(self.project, self.settings, False)
        self.assertEqual(existing.read_bytes(), b"keep this local library")
        self.assertEqual(len(list(self.destination.iterdir())), 1)


class ApkValidationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.project = self.root / "ChenZhou.uproject"
        self.apk = self.root / "Android_ASTC/ChenZhou-Android-DebugGame-arm64.apk"
        self.apk.parent.mkdir()
        self.required = {"AndroidManifest.xml", "classes.dex", "lib/arm64-v8a/libUnreal.so"}

    def write_apk(self, entries):
        with zipfile.ZipFile(self.apk, "w") as package:
            for name in entries:
                package.writestr(name, b"packaging fixture")

    def test_apk_only_accepts_native_package_without_obb_despite_project_setting(self):
        self.write_apk(self.required)
        result = pack_android.validate_apk(
            self.root, self.project, "DebugGame", {"bPackageDataInsideApk": "True"}, apk_only=True,
        )
        self.assertEqual(result, self.apk)

    def test_apk_only_rejects_embedded_and_external_obb(self):
        for embedded in ("assets/main.obb.png", "assets/patch.obb.png"):
            with self.subTest(embedded=embedded):
                self.write_apk(self.required | {embedded})
                with self.assertRaisesRegex(RuntimeError, "embedded OBB"):
                    pack_android.validate_apk(self.root, self.project, "DebugGame", {}, apk_only=True)
        self.write_apk(self.required)
        (self.apk.parent / "main.1.com.example.ChenZhou.obb").write_bytes(b"external data")
        with self.assertRaisesRegex(RuntimeError, "unexpectedly contains an OBB"):
            pack_android.validate_apk(self.root, self.project, "DebugGame", {}, apk_only=True)

    def test_apk_only_still_requires_native_library_and_dex(self):
        for missing in ("classes.dex", "lib/arm64-v8a/libUnreal.so"):
            with self.subTest(missing=missing):
                self.write_apk(self.required - {missing})
                with self.assertRaisesRegex(RuntimeError, "missing required content"):
                    pack_android.validate_apk(self.root, self.project, "DebugGame", {}, apk_only=True)

    def test_full_packages_still_require_their_data(self):
        self.write_apk(self.required)
        with self.assertRaisesRegex(RuntimeError, "no OBB was archived"):
            pack_android.validate_apk(self.root, self.project, "DebugGame", {})
        with self.assertRaisesRegex(RuntimeError, "assets/main.obb.png"):
            pack_android.validate_apk(
                self.root, self.project, "DebugGame", {"bPackageDataInsideApk": "True"},
            )
        (self.apk.parent / "main.1.com.example.ChenZhou.obb").write_bytes(b"external data")
        self.assertEqual(pack_android.validate_apk(self.root, self.project, "DebugGame", {}), self.apk)


class ApkOnlyCommandTests(unittest.TestCase):
    def test_first_apk_only_build_supplies_safe_installer_before_uat_archives_it(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            script = root / "Script/Pack/Android/pack_android.py"
            script.parent.mkdir(parents=True)
            script.with_suffix(".json").write_text("{}", encoding="utf-8")
            (root / "ChenZhou.uproject").write_text("{}", encoding="utf-8")
            android_config = root / "Config/Android/AndroidEngine.ini"
            android_config.parent.mkdir(parents=True)
            android_config.write_text(
                "[/Script/AndroidRuntimeSettings.AndroidRuntimeSettings]\nbPackageDataInsideApk=True\n",
                encoding="utf-8",
            )
            apk_name = "ChenZhou-Android-DebugGame-arm64.apk"
            source_installer = root / "Binaries/Android" / ("Install_" + Path(apk_name).stem + ".bat")
            archived_apks = []

            def mock_uat(command, project_root, log_path, environment):
                self.assertEqual(project_root, root)
                self.assertTrue(source_installer.is_file(), "UAT needs the installer even for the first APK-only build")
                installer_content = source_installer.read_text(encoding="utf-8").casefold()
                self.assertIn(" install -r ", installer_content)
                for forbidden in ("uninstall", " push ", " shell "):
                    self.assertNotIn(forbidden, installer_content)
                archive = Path(next(value.split("=", 1)[1] for value in command if value.startswith("-archivedirectory=")))
                apk = archive / "Android_ASTC" / apk_name
                apk.parent.mkdir()
                with zipfile.ZipFile(apk, "w") as package:
                    for name in ("AndroidManifest.xml", "classes.dex", "lib/arm64-v8a/libUnreal.so"):
                        package.writestr(name, b"packaging fixture")
                shutil.copyfile(source_installer, apk.parent / source_installer.name)
                archived_apks.append(apk)
                log_path.write_text("", encoding="utf-8")
                return 0

            with patch.object(pack_android, "__file__", str(script)), patch.object(
                pack_android.sys, "argv", [str(script), "debug", "--apk-only"],
            ), patch.object(pack_android, "find_engine", return_value=root / "Engine"), patch.object(
                pack_android, "android_environment", return_value=({"ANDROID_HOME": str(root / "Sdk")}, []),
            ), patch.object(pack_android, "ensure_android_geos"), patch.object(
                pack_android, "ensure_android_cesium",
            ), patch.object(pack_android, "ensure_local_plugins"), patch.object(
                pack_android, "prepare_cesium_cook_guard",
            ) as cook_guard, patch.object(pack_android, "run_uat", side_effect=mock_uat) as run_uat, patch.object(
                pack_android, "write_apk_only_installer", wraps=pack_android.write_apk_only_installer,
            ) as write_installer, redirect_stdout(io.StringIO()):
                self.assertEqual(pack_android.main(), 0)

            run_uat.assert_called_once()
            cook_guard.assert_not_called()
            self.assertEqual(write_installer.call_count, 2)
            self.assertEqual(write_installer.call_args_list[0][0][0], source_installer.with_name(apk_name))
            self.assertEqual(write_installer.call_args_list[1][0][0], archived_apks[0])
            archive_installer = archived_apks[0].parent / source_installer.name
            self.assertEqual(archive_installer.read_bytes(), source_installer.read_bytes())
            self.assertFalse(any(root.rglob("*.obb")))
            self.assertFalse((root / "Saved").exists())
            self.assertFalse((root / "Pack/Releases").exists())

    def test_debug_dry_run_skips_content_work_and_creates_no_baseline(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            script = root / "Script/Pack/Android/pack_android.py"
            script.parent.mkdir(parents=True)
            script.with_suffix(".json").write_text('{"android":{"configuration":"Development"}}', encoding="utf-8")
            (root / "ChenZhou.uproject").write_text("{}", encoding="utf-8")
            engine = root / "Engine"
            output = io.StringIO()
            with patch.object(pack_android, "__file__", str(script)), patch.object(
                pack_android.sys, "argv", [str(script), "debug", "--apk-only", "--dry-run"],
            ), patch.object(pack_android, "find_engine", return_value=engine), patch.object(
                pack_android, "android_environment", return_value=({}, []),
            ), patch.object(pack_android, "ensure_android_geos"), patch.object(
                pack_android, "ensure_android_cesium",
            ), patch.object(pack_android, "ensure_local_plugins"), patch.object(
                pack_android, "prepare_cesium_cook_guard",
            ) as cook_guard, patch.object(pack_android, "run_uat") as run_uat, patch.object(
                pack_android.subprocess, "list2cmdline", wraps=subprocess.list2cmdline,
            ) as format_command, redirect_stdout(output):
                self.assertEqual(pack_android.main(), 0)

            command = format_command.call_args[0][0]
            self.assertIn("-clientconfig=DebugGame", command)
            self.assertIn("-cookflavor=ASTC", command)
            for flag in ("-NoObbs", "-skipcook", "-skipstage", "-skippak", "-skipiostore", "-skipbuildeditor"):
                self.assertIn(flag, command)
            for flag in ("-cook", "-stage", "-pak", "-iostore"):
                self.assertNotIn(flag, command)
            self.assertFalse(any(value.startswith("-createreleaseversion") for value in command))
            self.assertIn("-UbtArgs=-NoUBTMakefiles -NoObbs", command)
            self.assertTrue(any(value.endswith(":bPackageDataInsideApk=False") for value in command))
            self.assertTrue(any(value.endswith(":bEnableBundle=False") for value in command))
            self.assertNotIn("Baseline:", output.getvalue())
            cook_guard.assert_not_called()
            run_uat.assert_not_called()
            self.assertFalse((root / "Pack").exists())
            self.assertFalse((root / "Saved").exists())
            self.assertFalse((root / "Binaries").exists())


class ApkOnlyInstallerTests(unittest.TestCase):
    def test_install_replaces_apk_only_and_preserves_adb_exit_code(self):
        with tempfile.TemporaryDirectory(prefix="APK update ") as temporary:
            root = Path(temporary)
            apk = root / "ChenZhou-Android-DebugGame-arm64.apk"
            apk.touch()
            # Python acts as a fake adb executable: its first argument opens this
            # script, recording the actual install invocation without a device.
            (root / "install").write_text(
                'import json, os, pathlib, sys\n'
                'pathlib.Path(os.environ["FAKE_ADB_TRACE"]).write_text('
                'json.dumps(["install"] + sys.argv[1:]), encoding="utf-8")\n'
                'raise SystemExit(int(os.environ["FAKE_ADB_EXIT"]))\n', encoding="utf-8",
            )
            installer = pack_android.write_apk_only_installer(apk, pack_android.sys.executable)
            for exit_code in (0, 37):
                with self.subTest(exit_code=exit_code):
                    trace = root / "adb-arguments.json"
                    environment = os.environ.copy()
                    environment["FAKE_ADB_TRACE"] = str(trace)
                    environment["FAKE_ADB_EXIT"] = str(exit_code)
                    result = subprocess.run(
                        [environment["COMSPEC"], "/d", "/c", str(installer)], cwd=root, env=environment,
                        input="\n", capture_output=True, text=True, errors="replace", timeout=30,
                    )
                    self.assertEqual(result.returncode, exit_code, result.stdout + result.stderr)
                    self.assertEqual(json.loads(trace.read_text(encoding="utf-8")), ["install", "-r", str(apk)])


class BatchEntryTests(unittest.TestCase):
    def test_apk_only_entry_forwards_flavor_and_failure_code(self):
        with tempfile.TemporaryDirectory(prefix="APK batch ") as temporary:
            root = Path(temporary)
            batch = Path(shutil.copyfile(
                SCRIPT.with_name("PackAnroidDebugApkOnly.bat"), root / "PackAnroidDebugApkOnly.bat",
            ))
            (root / "PakAndroid.bat").write_bytes(b"@echo off\r\necho Arguments: %*\r\nexit /b 41\r\n")
            for arguments, expected in (([], "debug --apk-only"), (["ETC2", "--dry-run"], "debug ETC2 --dry-run --apk-only")):
                with self.subTest(arguments=arguments):
                    result = subprocess.run(
                        [os.environ["COMSPEC"], "/d", "/c", str(batch), *arguments],
                        capture_output=True, text=True, errors="replace", timeout=30,
                    )
                    self.assertEqual(result.returncode, 41, result.stdout + result.stderr)
                    self.assertEqual(result.stdout.split(), ["Arguments:"] + expected.split())

    def run_invalid_arguments(self, *arguments):
        return subprocess.run(
            [os.environ["COMSPEC"], "/d", "/c", str(SCRIPT.with_name("PakAndroid.bat")),
             *arguments, "--invalid-pack-argument"],
            input="\n", capture_output=True, text=True, errors="replace", timeout=30,
        )

    def test_automation_can_disable_pause_and_preserve_exit_code(self):
        for flag in ("--nopause", "-nopause"):
            with self.subTest(flag=flag):
                result = self.run_invalid_arguments(flag)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn("Packaging failed. Exit code: 2", result.stdout)
                self.assertIn("--invalid-pack-argument", result.stderr)
                self.assertNotIn("pause", result.stdout.casefold())

    def test_interactive_failure_keeps_the_error_visible(self):
        result = self.run_invalid_arguments()
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn("Packaging failed. Exit code: 2", result.stdout)
        self.assertIn("--invalid-pack-argument", result.stderr)
        self.assertGreater(len(result.stdout.splitlines()), 1)

    def test_restricted_path_cannot_report_success_without_running_python(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            pack = root / "Script/Pack/Android"
            pack.mkdir(parents=True)
            batch = Path(shutil.copyfile(SCRIPT.with_name("PakAndroid.bat"), pack / "PakAndroid.bat"))
            (pack / SCRIPT.name).write_text('print("Python ran")\nraise SystemExit(37)\n', encoding="utf-8")
            (root / "ChenZhou.uproject").write_text(
                '{"EngineAssociation":"{00000000-0000-0000-0000-000000000000}"}', encoding="utf-8",
            )
            environment = os.environ.copy()
            environment.pop("UE_ENGINE_ROOT", None)
            system_root = Path(environment["SYSTEMROOT"])
            environment["PATH"] = os.pathsep.join((str(system_root / "System32"), str(system_root)))
            result = subprocess.run(
                [environment["COMSPEC"], "/d", "/c", str(batch), "--nopause"],
                cwd=root, env=environment, capture_output=True, text=True, errors="replace", timeout=30,
            )

        if result.returncode == 37:
            self.assertIn("Python ran", result.stdout)
        else:
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("Python 3.7 or later was not found", result.stdout)


if __name__ == "__main__":
    unittest.main()
