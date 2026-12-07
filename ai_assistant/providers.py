"""Common bounded local-model provider contract.

Providers return raw model text plus observable runtime metadata.  They never
verify claims or alter the evidence packet; those responsibilities remain in
the shared investigation and proof layers.
"""
from dataclasses import dataclass, asdict
from hashlib import sha256
from time import monotonic
import json
import subprocess
import sys
import threading
import select

from ai_assistant.local_model import generate as ollama_generate


@dataclass(frozen=True)
class ModelIdentity:
    provider: str
    model: str
    checkpoint: str = ""
    adapter_digest: str = ""
    runtime: str = ""


@dataclass(frozen=True)
class GenerationBudget:
    timeout_seconds: int = 60
    max_tokens: int = 512
    context_tokens: int = 4096
    calls: int = 1


@dataclass
class ProviderResult:
    identity: dict
    raw: str
    latency_seconds: float
    done: object = None
    stop_reason: object = None
    generated_tokens: object = None
    error: str = ""


class ModelProvider:
    identity: ModelIdentity

    def generate(self, prompt, *, system="", budget=GenerationBudget(), schema=None):
        raise NotImplementedError


def parse_json_output(raw):
    """Parse JSON without changing its fields; fenced JSON is format-normalized only."""
    text = str(raw).strip()
    try:
        return json.loads(text), "strict"
    except json.JSONDecodeError:
        if text.startswith("```") and text.endswith("```"):
            lines = text.splitlines()
            if len(lines) >= 3 and lines[0].strip().lower() in {"```", "```json"}:
                return json.loads("\n".join(lines[1:-1])), "fenced_json"
        raise


class OllamaProvider(ModelProvider):
    def __init__(self, model, url="http://localhost:11434/api/generate"):
        self.identity = ModelIdentity("ollama", model, runtime="local-ollama")
        self.url = url

    def generate(self, prompt, *, system="", budget=GenerationBudget(), schema=None):
        payload = {"model": self.identity.model, "system": system, "prompt": prompt,
                   "stream": False, "options": {"temperature": 0, "seed": 42,
                   "num_predict": budget.max_tokens, "num_ctx": budget.context_tokens},
                   "keep_alive": "10m"}
        if schema is not None:
            payload["format"] = schema
        started = monotonic()
        try:
            raw = ollama_generate(self.url, payload, timeout=budget.timeout_seconds)
            return ProviderResult(asdict(self.identity), str(raw), monotonic()-started,
                                  getattr(raw, "done", None), getattr(raw, "done_reason", None))
        except Exception as exc:
            return ProviderResult(asdict(self.identity), "", monotonic()-started, error=str(exc))


class MLXProvider(ModelProvider):
    """Persistent bounded MLX-LM worker; one model load serves sequential calls."""
    def __init__(self, model, *, adapter=None, executable=None, model_revision=""):
        digest = ""
        if adapter:
            path = __import__("pathlib").Path(adapter)
            file = path / "adapters.safetensors"
            if file.is_file():
                digest = sha256(file.read_bytes()).hexdigest()
        self.identity = ModelIdentity("mlx-lm", model, model_revision, digest,
                                     "mlx_lm.generate")
        self.model = model
        self.adapter = adapter
        self.executable = executable or "mlx_lm.generate"
        self._worker = None
        self._lock = threading.Lock()

    def _start(self):
        root = __import__("pathlib").Path(__file__).resolve().parents[1]
        worker = root / "training" / "mlx_worker.py"
        command = [self.executable, str(worker), "--model", self.model]
        if self.adapter:
            command += ["--adapter-path", self.adapter]
        self._worker = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, text=True, bufsize=1, cwd=str(root))
        ready = self._worker.stdout.readline()
        if not ready or not json.loads(ready).get("ready"):
            raise OSError("MLX worker failed to initialize")

    def close(self):
        if self._worker is not None:
            self._worker.terminate(); self._worker = None

    def generate(self, prompt, *, system="", budget=GenerationBudget(), schema=None):
        started = monotonic()
        try:
            with self._lock:
                if self._worker is None or self._worker.poll() is not None:
                    self._start()
                self._worker.stdin.write(json.dumps({"prompt": prompt, "system": system,
                    "max_tokens": budget.max_tokens}) + "\n"); self._worker.stdin.flush()
                ready, _, _ = select.select([self._worker.stdout], [], [], budget.timeout_seconds)
                if not ready:
                    self.close(); raise TimeoutError("MLX worker request timed out")
                result = json.loads(self._worker.stdout.readline())
            if result.get("error"):
                return ProviderResult(asdict(self.identity), "", monotonic()-started, error=result["error"])
            return ProviderResult(asdict(self.identity), result.get("raw", ""), monotonic()-started,
                                  result.get("done"), result.get("stop_reason"), result.get("generated_tokens"))
        except Exception as exc:
            return ProviderResult(asdict(self.identity), "", monotonic()-started, error=str(exc))


def comparison_record(results):
    """Stable comparison envelope; raw outputs remain separate and auditable."""
    return {"models": [dict(r.identity, raw_output=r.raw, latency_seconds=round(r.latency_seconds, 3),
                             done=r.done, stop_reason=r.stop_reason, generated_tokens=r.generated_tokens,
                             error=r.error) for r in results]}
