"""Authorized completed-file monitor for local evidence directories."""
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
from time import time
import uuid


@dataclass(frozen=True)
class MonitorConfig:
    directory: str
    source_type: str
    stability_seconds: float = 1.0
    max_queue: int = 16


class FolderMonitor:
    def __init__(self, foundation, case, config, state_path, signing_key, examiner="Examiner 1"):
        self.foundation, self.case, self.config = foundation, case, config
        self.root = Path(config.directory).expanduser().resolve()
        if not self.root.is_dir():
            raise ValueError("Approved monitoring directory must exist")
        self.state_path = Path(state_path)
        self.signing_key, self.examiner = signing_key, examiner
        self.state = self._load()
        self.running = False
        self.paused = False

    def _load(self):
        if not self.state_path.exists():
            return {"files": {}, "processed": {}, "errors": []}
        data = json.loads(self.state_path.read_text())
        if not isinstance(data, dict) or not all(k in data for k in ("files", "processed", "errors")):
            raise ValueError("Invalid monitor state")
        return data

    def _save(self):
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        temp = self.state_path.with_suffix(".tmp")
        temp.write_text(json.dumps(self.state, sort_keys=True, indent=2))
        os.replace(temp, self.state_path)

    def _safe_files(self):
        result = []
        state_resolved = self.state_path.resolve()
        for path in self.root.iterdir():
            if not path.is_file() or path.is_symlink():
                continue
            resolved = path.resolve()
            if self.root not in resolved.parents:
                continue
            if resolved == state_resolved or resolved.name.endswith(".tmp"):
                continue
            result.append(resolved)
        return sorted(result)

    def poll(self):
        """Process at most one stable completed file; suitable for Streamlit polling."""
        if not self.running or self.paused:
            return {"status": "PAUSED" if self.paused else "STOPPED", "processed": []}
        now = time(); candidates = []
        for path in self._safe_files():
            stat = path.stat(); key = str(path)
            old = self.state["files"].get(key)
            digest = sha256(path.read_bytes()).hexdigest()
            current = {"size": stat.st_size, "mtime_ns": stat.st_mtime_ns, "sha256": digest, "seen": now}
            self.state["files"][key] = current
            if digest in self.state["processed"] or (old and old["size"] == stat.st_size
                    and old["mtime_ns"] == stat.st_mtime_ns and now - old["seen"] >= self.config.stability_seconds):
                candidates.append((path, digest))
        processed = []
        for path, digest in candidates[:self.config.max_queue]:
            if digest in self.state["processed"]:
                continue
            try:
                identity = self.foundation.register(self.case, path.name, path.read_bytes(), self.examiner,
                    "Authorized completed-folder acquisition", self.signing_key, str(uuid.uuid4()))
                count = self.foundation.ingest(self.case, identity, self.config.source_type)
                self.state["processed"][digest] = {"evidence_id": identity, "records": count, "processed_at": time()}
                processed.append({"path": str(path), "evidence_id": identity, "records": count})
            except Exception as exc:
                self.state["errors"].append({"path": str(path), "error": str(exc), "at": time()})
        self._save()
        return {"status": "RUNNING", "processed": processed, "queue": len(candidates), "errors": self.state["errors"][-5:]}

    def start(self):
        self.running, self.paused = True, False; self._save(); return self.status()
    def pause(self):
        self.paused = True; self._save(); return self.status()
    def stop(self):
        self.running, self.paused = False, False; self._save(); return self.status()
    def status(self):
        return {"running": self.running, "paused": self.paused,
                "processed": len(self.state["processed"]), "errors": len(self.state["errors"]),
                "directory": str(self.root), "source_type": self.config.source_type}
