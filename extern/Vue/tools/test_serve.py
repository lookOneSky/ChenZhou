"""Verify port cleanup without touching running processes."""

import json
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import serve


class PortCleanupTests(unittest.TestCase):
    def test_windows_query_only_selects_target_tcp_listeners(self):
        with patch.object(serve.sys, "platform", "win32"), patch.object(
            serve, "powershell", return_value="[1234,5678]"
        ) as command:
            self.assertEqual(serve.listener_pids(18090), {1234, 5678})
        script = command.call_args.args[0]
        self.assertIn("Get-NetTCPConnection -State Listen", script)
        self.assertIn("$_.LocalPort -eq 18090", script)

    def test_free_port_does_not_stop_any_process(self):
        with patch.object(serve, "listener_pids", return_value=set()), patch.object(
            serve, "powershell"
        ) as command, patch.object(serve.os, "kill") as kill:
            serve.release_port(18090)
        command.assert_not_called()
        kill.assert_not_called()

    def test_protected_pid_aborts_before_stopping_other_listeners(self):
        with patch.object(serve, "listener_pids", return_value={serve.os.getpid(), 9876}), patch.object(
            serve, "powershell"
        ) as command, patch.object(serve.os, "kill") as kill:
            with self.assertRaisesRegex(OSError, "受保护进程"):
                serve.release_port(18090)
        command.assert_not_called()
        kill.assert_not_called()

    def test_stops_only_listener_and_confirms_port_release(self):
        with patch.object(serve.sys, "platform", "win32"), patch.object(
            serve, "listener_pids", side_effect=[{9876}, set()]
        ) as listeners, patch.object(serve, "powershell") as command:
            serve.release_port(18090)
        self.assertEqual(listeners.call_count, 2)
        script = command.call_args.args[0]
        self.assertIn("$_.LocalPort -eq 18090 -and $_.OwningProcess -eq 9876", script)
        self.assertIn("Stop-Process -Id 9876", script)

    def test_unreleased_port_fails_instead_of_selecting_another_port(self):
        with patch.object(serve.sys, "platform", "win32"), patch.object(
            serve, "listener_pids", return_value={9876}
        ), patch.object(serve, "powershell"), patch.object(
            serve.time, "monotonic", side_effect=[0, 6]
        ):
            with self.assertRaisesRegex(OSError, "端口 18090 仍被占用"):
                serve.release_port(18090)

    def test_cleanup_failure_prevents_starting_vite(self):
        with patch.object(serve.shutil, "which", return_value="node"), patch.object(
            Path, "is_file", return_value=True
        ), patch.object(serve, "release_port", side_effect=OSError("access denied")), patch.object(
            serve.subprocess, "Popen"
        ) as start:
            with self.assertRaisesRegex(OSError, "access denied"):
                serve.run_vite(Path("."), "dev", "0.0.0.0", 18090)
        start.assert_not_called()

    def test_vite_receives_the_selected_fixed_port(self):
        process = Mock()
        process.wait.return_value = 0
        with patch.object(serve.shutil, "which", return_value="node"), patch.object(
            Path, "is_file", return_value=True
        ), patch.object(serve, "release_port") as cleanup, patch.object(
            serve.subprocess, "Popen", return_value=process
        ) as start:
            self.assertEqual(serve.run_vite(Path("."), "preview", "0.0.0.0", 4173), 0)
        cleanup.assert_called_once_with(4173)
        self.assertEqual(
            start.call_args.args[0][-5:],
            ["--host", "0.0.0.0", "--port", "4173", "--strictPort"],
        )

    def test_invalid_config_port_does_not_close_processes(self):
        with patch.object(serve.sys, "argv", ["serve.py"]), patch.object(
            Path, "read_text", return_value=json.dumps({"host": "0.0.0.0", "port": True})
        ), patch.object(serve, "release_port") as cleanup:
            with self.assertRaises(SystemExit) as result:
                serve.main()
        self.assertEqual(result.exception.code, 1)
        cleanup.assert_not_called()


if __name__ == "__main__":
    unittest.main()
