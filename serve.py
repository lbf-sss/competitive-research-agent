"""Loopback-only workbench for the competitive research agent."""

import argparse
import csv
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from threading import Lock, Thread
from urllib.parse import urlparse
from uuid import uuid4

from checks import CHECKS, INTERVENTIONS
from run_research import ROOT, read_evidence

EXAMPLES = {
    "baseline": "基线报告",
    "no-change": "资料未变（示例）",
    "pricing-update": "计费资料更新（模拟）",
    "withdrawn-announcement": "发布公告撤回（模拟）",
}
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}
ARTIFACTS = {"report": "research-v3.md", "changes": "changes.md"}
MAX_BODY = 96 * 1024
RUN_ID = re.compile(r"\d{8}T\d{6}-[a-f\d]{8}")


class Workbench:
    def __init__(self, run_dir, key_file):
        self.run_dir = run_dir
        self.key_file = key_file
        self.sources = read_evidence(ROOT / "evidence.tsv")
        self.lock = Lock()
        self.job = None

    @property
    def configured(self):
        return bool(os.getenv("DEEPSEEK_API_KEY") or self.key_file.is_file())

    def directory(self, run_id):
        if run_id in EXAMPLES:
            return ROOT / "examples" / run_id
        if RUN_ID.fullmatch(run_id):
            path = self.run_dir / run_id
            if (path / "run-v3.json").is_file():
                return path
        raise ValueError("未找到所选的研究记录。")

    def runs(self):
        saved = [
            {"id": path.name, "name": "本地运行 · " + path.name[:15]} for path in sorted(
                self.run_dir.glob("*"), reverse=True
            ) if RUN_ID.fullmatch(path.name) and (path / "run-v3.json").is_file()
        ]
        return saved + [{"id": run_id, "name": name} for run_id, name in EXAMPLES.items()]

    def load(self, run_id):
        directory = self.directory(run_id)
        audit = json.loads((directory / "run-v3.json").read_text())
        return {"audit": audit, "report": (directory / ARTIFACTS["report"]).read_text(),
                "changes": (directory / ARTIFACTS["changes"]).read_text()}

    def validate_sources(self, rows):
        if not isinstance(rows, list) or not rows or len(rows) > len(self.sources):
            raise ValueError("请至少保留一条证据笔记。")
        seen = set()
        for row in rows:
            if not isinstance(row, dict) or set(row) != {"id", "href", "title", "body"}:
                raise ValueError("证据格式有误。")
            if not all(isinstance(value, str) for value in row.values()):
                raise ValueError("证据字段须为文本。")
            sid = row["id"]
            if sid not in self.sources or sid in seen:
                raise ValueError("证据编号无效或重复。")
            if any(row[field] != self.sources[sid][field] for field in ("href", "title")):
                raise ValueError("此工作台仅支持编辑已登记来源的笔记。")
            if not row["body"].strip() or len(row["body"]) > 4000:
                raise ValueError("每条证据笔记须为 1–4000 个字符。")
            seen.add(sid)
        if "S12" not in seen or "S14" not in seen:
            raise ValueError("请保留 Shop 内容政策和成片预检这两条必需证据。")
        return rows

    def start(self, payload):
        if not isinstance(payload, dict) or not isinstance(payload.get("previous"), str):
            raise ValueError("请选择对照版本。")
        previous = self.directory(payload["previous"]) / "run-v3.json"
        rows = self.validate_sources(payload.get("sources"))
        prior = json.loads(previous.read_text())["source_records"]
        has_changes = {row["id"]: row for row in rows} != prior
        if has_changes and not self.configured:
            raise ValueError("已修改资料。请在本机配置 DeepSeek API 密钥，或切换到示例记录。")
        with self.lock:
            if self.job and self.job["state"] == "running":
                raise RuntimeError("已有一次运行正在进行。")
            run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "-" + uuid4().hex[:8]
            self.job = {"id": run_id, "state": "running"}
        Thread(target=self.run, args=(run_id, rows, previous), daemon=True).start()
        return run_id

    def run(self, run_id, rows, previous):
        try:
            with tempfile.TemporaryDirectory(prefix="research-input-") as temporary:
                evidence = Path(temporary) / "evidence.tsv"
                with evidence.open("w", newline="", encoding="utf-8") as stream:
                    writer = csv.writer(stream, delimiter="\t")
                    writer.writerows([row[k] for k in ("id", "href", "title", "body")] for row in rows)
                result = subprocess.run(
                    [sys.executable, str(ROOT / "run_research.py"), "--evidence", str(evidence),
                     "--previous", str(previous), "--key-file", str(self.key_file),
                     "--output", str(self.run_dir / run_id)],
                    cwd=ROOT, capture_output=True, timeout=270,
                )
            if result.returncode:
                # Errors may include provider request details. Keep them out of the browser.
                job = {"id": run_id, "state": "error",
                       "error": "运行未生成报告。请检查服务端依赖、模型配置与证据内容，再重试。"}
            else:
                job = {"id": run_id, "state": "complete"}
        except (OSError, subprocess.TimeoutExpired):
            job = {"id": run_id, "state": "error", "error": "运行超时或进程启动失败。"}
        with self.lock:
            self.job = job


class Handler(BaseHTTPRequestHandler):
    def send_bytes(self, value, content_type, status=HTTPStatus.OK, filename=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(value)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(value)

    def send_json(self, value, status=HTTPStatus.OK):
        self.send_bytes(json.dumps(value, ensure_ascii=False).encode(), "application/json; charset=utf-8", status)

    def allowed_host(self):
        return self.headers.get("Host") in self.server.hosts

    def do_GET(self):
        if not self.allowed_host():
            return self.send_json({"error": "仅可从本机访问。"}, HTTPStatus.FORBIDDEN)
        path = urlparse(self.path).path
        app = self.server.app
        try:
            if path in ASSETS:
                name, content_type = ASSETS[path]
                return self.send_bytes((ROOT / "web" / name).read_bytes(), content_type)
            if path == "/api/bootstrap":
                return self.send_json({"runs": app.runs(), "checks": [
                    {"id": check.id, "subject": check.subject, "dimension": check.dimension,
                     "sources": check.sources} for check in CHECKS
                ], "interventions": INTERVENTIONS, "sources": app.sources, "configured": app.configured})
            if path.startswith("/api/runs/"):
                return self.send_json(app.load(path.removeprefix("/api/runs/")))
            if path.startswith("/api/jobs/"):
                job = app.job
                if job and job["id"] == path.removeprefix("/api/jobs/"):
                    return self.send_json(job)
            if path.startswith("/download/"):
                parts = path.split("/")
                if len(parts) == 4 and parts[3] in ARTIFACTS:
                    name = ARTIFACTS[parts[3]]
                    return self.send_bytes((app.directory(parts[2]) / name).read_bytes(),
                                           "text/markdown; charset=utf-8", filename=name)
        except ValueError as error:
            return self.send_json({"error": str(error)}, HTTPStatus.NOT_FOUND)
        self.send_json({"error": "未找到页面。"}, HTTPStatus.NOT_FOUND)

    def do_POST(self):
        origin = self.headers.get("Origin")
        if not self.allowed_host() or origin not in self.server.origins:
            return self.send_json({"error": "仅接受工作台页面发起的请求。"}, HTTPStatus.FORBIDDEN)
        if self.path != "/api/runs":
            return self.send_json({"error": "未找到页面。"}, HTTPStatus.NOT_FOUND)
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= MAX_BODY or self.headers.get_content_type() != "application/json":
                raise ValueError("请求格式不正确。")
            payload = json.loads(self.rfile.read(size))
            job_id = self.server.app.start(payload)
        except ValueError as error:
            return self.send_json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
        except RuntimeError as error:
            return self.send_json({"error": str(error)}, HTTPStatus.CONFLICT)
        self.send_json({"id": job_id}, HTTPStatus.ACCEPTED)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--run-dir", type=Path, default=ROOT / "local-runs")
    parser.add_argument("--key-file", type=Path, default=ROOT / "private" / "deepseek.key")
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        port = server.server_port
        server.hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        server.origins = {"http://" + host for host in server.hosts}
        server.app = Workbench(args.run_dir.resolve(), args.key_file.resolve())
        print(f"研究工作台已启动：http://127.0.0.1:{port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
