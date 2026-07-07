import json
import os
import shutil
import subprocess
import textwrap
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from queue import Queue

import pytest


ROOT = Path(__file__).resolve().parents[1]


def test_deploy_notification_posts_utf8_json_bytes(tmp_path):
    if shutil.which("powershell") is None:
        pytest.skip("PowerShell is not available")

    captured = Queue()

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            body = self.rfile.read(length)
            captured.put(
                {
                    "content_type": self.headers.get("Content-Type", ""),
                    "body": body,
                }
            )
            response = b'{"code":0,"msg":"success"}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(response)))
            self.end_headers()
            self.wfile.write(response)

        def log_message(self, format, *args):
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        script_path = ROOT / "scripts" / "deploy-ecs-bluegreen.ps1"
        source = script_path.read_text(encoding="utf-8")
        marker = "$root = Split-Path -Parent $PSScriptRoot"
        assert marker in source
        definitions = source.split(marker, 1)[0]

        port = server.server_address[1]
        ssh_mock = tmp_path / "ssh.cmd"
        ssh_mock.write_text(
            '@echo {"version":"2.0.66","module_version":"2.0.127","min_exe_version":"2.0.66"}\n',
            encoding="utf-8",
        )
        ps_script = definitions + textwrap.dedent(
            f"""
            $SkipNotify = $false
            $NotifyWebhookUrl = "http://127.0.0.1:{port}/hook"
            $RemoteHost = Convert-NotificationText '"\\u6d4b\\u8bd5\\u4e3b\\u673a"'
            function Get-DeployCommit {{ return "abc123" }}

            $lines = @(
                "$(Convert-NotificationText '"\\u7aef\\u53e3\\uff1a"')8002 -> 8001",
                "$(Convert-NotificationText '"\\u751f\\u4ea7\\u5192\\u70df\\uff1a"')$(Get-SmokeStatusLabel -Status "passed")"
            ) + (Get-AgentVersionNotificationLines -Port 8001)
            Send-DeployNotification `
                -Status "success" `
                -Title (Convert-NotificationText '"\\u004a\\u0076\\u006c\\u0061\\u006e\\u0067\\u0020\\u84dd\\u7eff\\u53d1\\u5e03\\u5b8c\\u6210"') `
                -Lines $lines
            """
        )
        invoke_path = tmp_path / "invoke_deploy_notification.ps1"
        invoke_path.write_text(ps_script, encoding="utf-8")

        result = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(invoke_path),
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            check=False,
            env={**os.environ, "PATH": f"{tmp_path}{os.pathsep}{os.environ.get('PATH', '')}"},
        )
        assert result.returncode == 0, result.stdout + result.stderr

        request = captured.get(timeout=5)
        assert "charset=utf-8" in request["content_type"].lower()

        decoded = request["body"].decode("utf-8")
        payload = json.loads(decoded)
        text = payload["content"]["text"]

        assert "\u84dd\u7eff\u53d1\u5e03\u5b8c\u6210" in text
        assert "\u72b6\u6001\uff1a\u6210\u529f" in text
        assert "\u4e3b\u673a\uff1a\u6d4b\u8bd5\u4e3b\u673a" in text
        assert "\u751f\u4ea7\u5192\u70df\uff1a\u901a\u8fc7" in text
        assert "EXE\u7248\u672c\uff1a2.0.66" in text
        assert "\u70ed\u66f4\u65b0\u6a21\u5757\uff1a2.0.127" in text
        assert "\u6700\u4f4eEXE\uff1a2.0.66" in text
    finally:
        server.shutdown()
        server.server_close()
