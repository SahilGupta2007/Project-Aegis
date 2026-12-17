"""Optional, isolated CPU NLI. Scores have no production verdict authority."""

from __future__ import annotations

import asyncio
import hashlib
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads(Path(__file__).with_name("local_nli_manifest.json").read_text(encoding="utf-8"))
DEFAULT_MODEL_PATH = ROOT / ".local_models" / MANIFEST["revision"]
LABELS = ("CONTRADICTED", "SUPPORTED", "INSUFFICIENT_EVIDENCE")
MEMORY_LIMIT = 1_000_000_000


class LocalNLIError(Exception):
    """A safe diagnostic code, never raw model inputs or filesystem paths."""


def memory_bytes() -> dict[str, int]:
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
                (name, ctypes.c_size_t)
                for name in (
                    "peak",
                    "rss",
                    "peak_pool",
                    "pool",
                    "peak_nonpaged",
                    "nonpaged",
                    "page",
                    "peak_page",
                )
            ]

        counters = Counters()
        counters.cb = ctypes.sizeof(counters)
        process = ctypes.windll.kernel32.GetCurrentProcess
        process.restype = wintypes.HANDLE
        measure = ctypes.windll.psapi.GetProcessMemoryInfo
        measure.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
        measure.restype = wintypes.BOOL
        if not measure(process(), ctypes.byref(counters), counters.cb):
            raise OSError("Memory measurement unavailable")
        return {"rss": counters.rss, "peak_rss": counters.peak}
    if Path("/proc/self/status").exists():
        rows = dict(line.split(":", 1) for line in Path("/proc/self/status").read_text().splitlines())
        return {"rss": int(rows["VmRSS"].split()[0]) * 1024, "peak_rss": int(rows["VmHWM"].split()[0]) * 1024}
    raise OSError("Memory measurement unavailable")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_artifacts(path: Path) -> None:
    for name, spec in MANIFEST["files"].items():
        file = path / name
        if not file.is_file():
            raise LocalNLIError("model_missing")
        if file.stat().st_size != spec["size"] or sha256(file) != spec["sha256"]:
            raise LocalNLIError("artifact_integrity_failed")
    config = json.loads((path / "config.json").read_text(encoding="utf-8"))
    tokenizer = json.loads((path / "tokenizer_config.json").read_text(encoding="utf-8"))
    if (
        config.get("id2label") != {str(i): label for i, label in enumerate(MANIFEST["labels"])}
        or config.get("label2id") != {label: i for i, label in enumerate(MANIFEST["labels"])}
        or config.get("max_position_embeddings") != 512
        or tokenizer.get("model_max_length") != 512
    ):
        raise LocalNLIError("model_metadata_mismatch")


def normalize_logits(logits: np.ndarray, count: int) -> list[dict]:
    try:
        values = np.asarray(logits)
    except (ValueError, TypeError) as exc:
        raise LocalNLIError("invalid_logits") from exc
    if values.shape != (count, 3) or values.dtype.kind not in "fi" or not np.isfinite(values).all():
        raise LocalNLIError("invalid_logits")
    values = values.astype(np.float64)
    values = np.exp(values - values.max(axis=1, keepdims=True))
    values /= values.sum(axis=1, keepdims=True)
    return [
        {
            "entailment_score": float(row[1]),
            "contradiction_score": float(row[0]),
            "neutral_score": float(row[2]),
            "predicted_nli_class": LABELS[int(row.argmax())],
            "score_is_calibrated": False,
            "truncated": False,
        }
        for row in values
    ]


class LocalNLI:
    def __init__(self, model_path: Path = DEFAULT_MODEL_PATH, max_length: int = 256, threads: int = 2):
        if not 16 <= max_length <= 512 or not 1 <= threads <= 4:
            raise ValueError("Invalid local NLI resource limits")
        self.path, self.max_length, self.threads = Path(model_path).resolve(), max_length, threads
        self.session = self.tokenizer = None
        self.load_ms = 0.0
        self._lock = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="aegis-nli")
        self._slot = asyncio.Semaphore(1)

    def load(self) -> None:
        with self._lock:
            if self.session is not None:
                return
            started = perf_counter()
            try:
                validate_artifacts(self.path)
            except OSError as exc:
                raise LocalNLIError("artifact_unavailable") from exc
            # NumPy dispatch detects usable CPU/OS instructions, not just the CPU marketing name.
            features = np._core._multiarray_umath.__cpu_features__
            if not features.get("AVX2", False):
                raise LocalNLIError("unsupported_cpu_avx2_required")
            if memory_bytes()["rss"] > MEMORY_LIMIT - 300_000_000:
                raise LocalNLIError("memory_pressure")
            try:
                import onnxruntime as ort
                from tokenizers import Tokenizer
            except ImportError as exc:
                raise LocalNLIError("optional_dependency_unavailable") from exc
            try:
                tokenizer = Tokenizer.from_file(str(self.path / "tokenizer.json"))
                tokenizer.no_truncation()
                tokenizer.no_padding()
                if tokenizer.token_to_id("[PAD]") != 0 or tokenizer.token_to_id("[CLS]") != 1:
                    raise LocalNLIError("tokenizer_mismatch")
                options = ort.SessionOptions()
                options.intra_op_num_threads = self.threads
                options.inter_op_num_threads = 1
                options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
                options.enable_cpu_mem_arena = False
                options.enable_mem_pattern = False
                options.add_session_config_entry("session.intra_op.allow_spinning", "0")
                session = ort.InferenceSession(
                    str(self.path / MANIFEST["onnx_file"]), options, providers=["CPUExecutionProvider"]
                )
                inputs = session.get_inputs()
                if {item.name for item in inputs} != {"input_ids", "attention_mask"} or any(
                    item.type != "tensor(int64)" or len(item.shape) != 2 for item in inputs
                ):
                    raise LocalNLIError("onnx_input_mismatch")
                outputs = session.get_outputs()
                if (
                    len(outputs) != 1
                    or outputs[0].name != "logits"
                    or outputs[0].type != "tensor(float)"
                    or len(outputs[0].shape) != 2
                    or outputs[0].shape[-1] != 3
                ):
                    raise LocalNLIError("onnx_output_mismatch")
                if memory_bytes()["rss"] >= MEMORY_LIMIT:
                    raise LocalNLIError("memory_limit_exceeded")
                self.session, self.tokenizer = session, tokenizer
                self.load_ms = (perf_counter() - started) * 1000
            except LocalNLIError:
                raise
            except Exception as exc:
                raise LocalNLIError("model_load_failed") from exc

    def predict(self, pairs: list[tuple[str, str]]) -> list[dict]:
        """Each pair is (evidence PREMISE, claim HYPOTHESIS). No truncation is permitted."""
        if (
            not isinstance(pairs, list)
            or not 1 <= len(pairs) <= 4
            or any(
                not isinstance(pair, (tuple, list))
                or len(pair) != 2
                or any(not isinstance(text, str) or not text.strip() or len(text) > 12000 for text in pair)
                for pair in pairs
            )
        ):
            raise LocalNLIError("input_bounds")
        self.load()
        started = perf_counter()
        try:
            encodings = self.tokenizer.encode_batch(pairs)
        except Exception as exc:
            raise LocalNLIError("tokenization_failed") from exc
        lengths = [len(item.ids) for item in encodings]
        if max(lengths) > self.max_length:
            raise LocalNLIError("input_too_long_no_truncation")
        size = max(lengths)
        inputs = {
            "input_ids": np.asarray(
                [item.ids + [0] * (size - len(item.ids)) for item in encodings], dtype=np.int64
            ),
            "attention_mask": np.asarray(
                [item.attention_mask + [0] * (size - len(item.ids)) for item in encodings], dtype=np.int64
            ),
        }
        tokenization_ms = (perf_counter() - started) * 1000
        started = perf_counter()
        try:
            logits = self.session.run(["logits"], inputs)[0]
        except Exception as exc:
            raise LocalNLIError("inference_failed") from exc
        inference_ms = (perf_counter() - started) * 1000
        if memory_bytes()["rss"] >= MEMORY_LIMIT:
            raise LocalNLIError("memory_limit_exceeded")
        rows = normalize_logits(logits, len(pairs))
        for row, length in zip(rows, lengths, strict=True):
            row.update(token_count=length, tokenization_ms=tokenization_ms, inference_ms=inference_ms)
        return rows

    async def predict_async(
        self, pairs: list[tuple[str, str]], timeout: float = 20, queue_timeout: float = 1
    ):
        try:
            await asyncio.wait_for(self._slot.acquire(), queue_timeout)
        except TimeoutError as exc:
            raise LocalNLIError("inference_busy") from exc
        future = asyncio.get_running_loop().run_in_executor(self._executor, self.predict, pairs)

        # A timeout cannot cancel native CPU work. Keep its slot until the worker actually finishes.
        def finished(task):
            self._slot.release()
            if not task.cancelled():
                task.exception()  # Consume a late error after its caller timed out.

        future.add_done_callback(finished)
        try:
            return await asyncio.wait_for(asyncio.shield(future), timeout)
        except TimeoutError as exc:
            raise LocalNLIError("inference_timeout") from exc

    def close(self) -> None:
        self._executor.shutdown(wait=True, cancel_futures=True)
