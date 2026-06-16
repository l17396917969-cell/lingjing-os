"""
工艺持久化存储 — Process Store (Git-backed)

每次写操作 = 一次 git commit（原子性）。
并发安全通过 filelock 保证同一时刻只有一个写入者。
历史追溯通过 git log 实现。

数据文件:
  data/process_routes.json      — 工艺路线
  data/alternative_parts.json   — 替代零件
  data/mo_assignments.json      — 工序分配

Usage:
    store = ProcessStore()           # 使用默认 data/ 目录
    store = ProcessStore("/path")    # 指定数据目录
"""

import json
import os
import shutil
import subprocess
import time
from contextlib import contextmanager
from typing import Optional

try:
    import fcntl  # type: ignore[attr-defined]
except ImportError:
    fcntl = None  # type: ignore[assignment]
    import msvcrt

_DEFAULT_DATA_DIR = os.path.join(os.path.dirname(__file__), "data")


class ProcessStore:
    def __init__(self, data_dir: str = _DEFAULT_DATA_DIR):
        self.data_dir = data_dir
        os.makedirs(self.data_dir, exist_ok=True)
        self._routes_file = os.path.join(self.data_dir, "process_routes.json")
        self._alts_file = os.path.join(self.data_dir, "alternative_parts.json")
        self._assigns_file = os.path.join(self.data_dir, "mo_assignments.json")
        self._lock_file = os.path.join(self.data_dir, ".store.lock")
        self.git_enabled = False
        self.git_error: Optional[str] = None
        self._ensure_files()
        self._ensure_git()

    # ── Git 层 ───────────────────────────────────────────────────────

    def _git(self, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["git"] + list(args),
            cwd=self.data_dir,
            capture_output=True, text=True,
            check=check,
        )

    def _ensure_files(self):
        for f in [self._routes_file, self._alts_file, self._assigns_file]:
            if not os.path.exists(f):
                with open(f, "w", encoding="utf-8") as fh:
                    json.dump({}, fh, ensure_ascii=False)

    def _ensure_git(self):
        git_dir = os.path.join(self.data_dir, ".git")
        if shutil.which("git") is None:
            self.git_error = "git executable not found"
            return
        try:
            if not os.path.isdir(git_dir):
                self._git("init")
                self._git("config", "user.email", "process-store@factory-os")
                self._git("config", "user.name", "ProcessStore")
                self._git("add", "-A")
                self._git("commit", "-m", "init: empty process store", check=False)
            self.git_enabled = True
            self.git_error = None
        except Exception as exc:
            self.git_enabled = False
            self.git_error = str(exc)

    @contextmanager
    def _write_lock(self):
        """文件锁，同一时刻只有一个写操作"""
        fd = open(self._lock_file, "a+", encoding="utf-8")
        fd.seek(0, os.SEEK_END)
        if fd.tell() == 0:
            fd.write("0")
            fd.flush()
        fd.seek(0)
        try:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_EX)
            else:
                msvcrt.locking(fd.fileno(), msvcrt.LK_LOCK, 1)
            yield
        finally:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_UN)
            else:
                fd.seek(0)
                msvcrt.locking(fd.fileno(), msvcrt.LK_UNLCK, 1)
            fd.close()

    def _commit(self, message: str, author: str = "system"):
        if not self.git_enabled:
            return
        try:
            self._git("add", "-A")
            diff = self._git("diff", "--cached", "--stat", check=False)
            if diff.stdout.strip():
                self._git("commit", "-m", f"[{author}] {message}")
        except Exception as exc:
            self.git_enabled = False
            self.git_error = str(exc)

    def get_history(self, path: Optional[str] = None, limit: int = 20) -> list[dict]:
        """查询 git commit 历史"""
        if not self.git_enabled:
            return []
        cmd = ["log", f"--max-count={limit}", "--format=%H|%ai|%s"]
        if path:
            cmd += ["--", path]
        try:
            result = self._git(*cmd, check=False)
        except Exception as exc:
            self.git_enabled = False
            self.git_error = str(exc)
            return []
        entries = []
        for line in result.stdout.strip().split("\n"):
            if "|" in line:
                parts = line.split("|", 2)
                entries.append({"commit": parts[0], "date": parts[1], "message": parts[2]})
        return entries

    def get_diff(self, commit: str) -> str:
        if not self.git_enabled:
            return "Git history unavailable in current environment."
        try:
            result = self._git("show", "--stat", "--format=%s", commit, check=False)
            return result.stdout
        except Exception as exc:
            self.git_enabled = False
            self.git_error = str(exc)
            return f"Git history unavailable: {exc}"

    # ── IO 层 ────────────────────────────────────────────────────────

    def _load(self, path: str) -> dict:
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        return {}

    def _save(self, path: str, data: dict):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    # ── 工艺路线 ─────────────────────────────────────────────────────

    def list_routes(self) -> list[dict]:
        routes = self._load(self._routes_file)
        return [{"product_ref": k, **v} for k, v in routes.items()]

    def get_route(self, product_ref: str) -> Optional[dict]:
        routes = self._load(self._routes_file)
        r = routes.get(product_ref)
        return {"product_ref": product_ref, **r} if r else None

    def set_route(self, product_ref: str, operations: list[dict],
                  author: str = "engineer") -> dict:
        with self._write_lock():
            routes = self._load(self._routes_file)
            version = routes.get(product_ref, {}).get("version", 0) + 1
            routes[product_ref] = {
                "operations": operations,
                "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "updated_by": author,
                "version": version,
            }
            self._save(self._routes_file, routes)
            self._commit(f"route: {product_ref} v{version} ({len(operations)} ops)", author)
        return {"product_ref": product_ref, "operation_count": len(operations),
                "version": version, "status": "saved"}

    def add_operation(self, product_ref: str, operation: dict,
                      author: str = "engineer") -> dict:
        with self._write_lock():
            routes = self._load(self._routes_file)
            entry = routes.get(product_ref, {"operations": [], "version": 0})
            existing_seqs = [op.get("seq", 0) for op in entry["operations"]]
            if "seq" not in operation:
                operation["seq"] = (max(existing_seqs) + 10) if existing_seqs else 10
            entry["operations"].append(operation)
            entry["operations"].sort(key=lambda x: x.get("seq", 0))
            entry["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ")
            entry["updated_by"] = author
            entry["version"] = entry.get("version", 0) + 1
            routes[product_ref] = entry
            self._save(self._routes_file, routes)
            self._commit(f"route: {product_ref} +op seq{operation['seq']} {operation.get('name','')}", author)
        return {"product_ref": product_ref, "operation": operation, "status": "added"}

    def remove_operation(self, product_ref: str, seq: int,
                         author: str = "engineer") -> dict:
        with self._write_lock():
            routes = self._load(self._routes_file)
            entry = routes.get(product_ref)
            if not entry:
                return {"error": f"No route for {product_ref}"}
            removed = [op for op in entry["operations"] if op.get("seq") == seq]
            entry["operations"] = [op for op in entry["operations"] if op.get("seq") != seq]
            entry["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ")
            entry["updated_by"] = author
            entry["version"] = entry.get("version", 0) + 1
            routes[product_ref] = entry
            self._save(self._routes_file, routes)
            name = removed[0].get("name", "") if removed else ""
            self._commit(f"route: {product_ref} -op seq{seq} {name}", author)
        return {"product_ref": product_ref, "removed_seq": seq, "status": "removed"}

    # ── 替代零件 ─────────────────────────────────────────────────────

    def list_alternatives(self) -> list[dict]:
        alts = self._load(self._alts_file)
        return [{"original_part": k, "alternatives": v} for k, v in alts.items()]

    def set_alternative(self, original_part: str, alternative_part: str,
                        ratio: float = 1.0, notes: str = "",
                        author: str = "engineer") -> dict:
        with self._write_lock():
            alts = self._load(self._alts_file)
            if original_part not in alts:
                alts[original_part] = []
            existing = [a for a in alts[original_part] if a["part"] == alternative_part]
            if existing:
                existing[0].update({
                    "ratio": ratio, "notes": notes,
                    "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "updated_by": author,
                })
            else:
                alts[original_part].append({
                    "part": alternative_part, "ratio": ratio, "notes": notes,
                    "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "created_by": author,
                })
            self._save(self._alts_file, alts)
            self._commit(f"alt: {original_part} → {alternative_part}", author)
        return {"original_part": original_part, "alternative_part": alternative_part, "status": "saved"}

    def remove_alternative(self, original_part: str, alternative_part: str,
                           author: str = "engineer") -> dict:
        with self._write_lock():
            alts = self._load(self._alts_file)
            if original_part in alts:
                alts[original_part] = [a for a in alts[original_part] if a["part"] != alternative_part]
                self._save(self._alts_file, alts)
                self._commit(f"alt: remove {original_part} → {alternative_part}", author)
        return {"original_part": original_part, "alternative_part": alternative_part, "status": "removed"}

    # ── 工单工序分配 ─────────────────────────────────────────────────

    def list_assignments(self, mo_ref: Optional[str] = None) -> list[dict]:
        assigns = self._load(self._assigns_file)
        if mo_ref:
            return assigns.get(mo_ref, [])
        return [{"mo_ref": ref, "assignments": ops} for ref, ops in assigns.items()]

    def assign_operation(self, mo_ref: str, seq: int, worker_name: str,
                         notes: str = "", author: str = "planner") -> dict:
        with self._write_lock():
            assigns = self._load(self._assigns_file)
            if mo_ref not in assigns:
                assigns[mo_ref] = []
            existing = [a for a in assigns[mo_ref] if a.get("seq") == seq]
            if existing:
                existing[0].update({
                    "worker": worker_name, "notes": notes,
                    "assigned_at": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "assigned_by": author,
                    "status": "assigned",
                })
            else:
                assigns[mo_ref].append({
                    "seq": seq, "worker": worker_name, "notes": notes,
                    "assigned_at": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "assigned_by": author,
                    "status": "assigned",
                })
            assigns[mo_ref].sort(key=lambda x: x.get("seq", 0))
            self._save(self._assigns_file, assigns)
            self._commit(f"assign: {mo_ref} seq{seq} → {worker_name}", author)
        return {"mo_ref": mo_ref, "seq": seq, "worker": worker_name, "status": "assigned"}

    def complete_operation(self, mo_ref: str, seq: int,
                           result: str = "OK", notes: str = "",
                           author: str = "worker") -> dict:
        with self._write_lock():
            assigns = self._load(self._assigns_file)
            ops = assigns.get(mo_ref, [])
            target = next((a for a in ops if a.get("seq") == seq), None)
            if not target:
                return {"error": f"No assignment for {mo_ref} seq {seq}"}
            target["status"] = "completed"
            target["result"] = result
            target["completed_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ")
            target["completed_by"] = author
            target["completion_notes"] = notes
            self._save(self._assigns_file, assigns)
            self._commit(f"complete: {mo_ref} seq{seq} result={result}", author)
        return {"mo_ref": mo_ref, "seq": seq, "status": "completed", "result": result}
