from pathlib import Path
from threading import BoundedSemaphore
from concurrent.futures import Future, TimeoutError
from queue import Queue, Empty, Full
from threading import Thread

import numpy as np
import onnxruntime as rt
from tokenizers import Tokenizer

from rerank_model import FILES, ROOT, valid

WINDOW = 16


class Busy(RuntimeError):
    pass


class CrossEncoder:
    def __init__(self):
        for name, digest in FILES.items():
            if not valid(ROOT / Path(name).name, digest):
                raise RuntimeError("Run python rerank_model.py to install verified assets")
        self.tokenizer = Tokenizer.from_file(str(ROOT / "tokenizer.json"))
        self.tokenizer.enable_padding(pad_id=1, pad_token="<pad>")
        self.tokenizer.enable_truncation(max_length=96)
        opts = rt.SessionOptions()
        opts.intra_op_num_threads = 2
        self.session = rt.InferenceSession(str(ROOT / "model_quint8_avx2.onnx"),
                                           opts, providers=["CPUExecutionProvider"])
        self.slot = BoundedSemaphore(1)

    def score(self, query, docs):
        if not 1 <= len(docs) <= WINDOW:
            raise ValueError("Invalid batch size")
        return self.score_pairs([(query, doc) for doc in docs])

    def score_pairs(self, items):
        if not 1 <= len(items) <= 2 * WINDOW:
            raise ValueError("Invalid batch size")
        if not self.slot.acquire(timeout=1):
            raise Busy("Reranker busy")
        try:
            pairs = self.tokenizer.encode_batch(items)
            fields = {"input_ids": "ids", "attention_mask": "attention_mask",
                      "token_type_ids": "type_ids"}
            inputs = {i.name: np.array([getattr(p, fields[i.name]) for p in pairs],
                                       dtype=np.int64) for i in self.session.get_inputs()}
            scores = self.session.run(None, inputs)[0].reshape(-1)
            if len(scores) != len(items) or not np.isfinite(scores).all():
                raise RuntimeError("Invalid reranker output")
            return scores.tolist()
        finally:
            self.slot.release()


class BatchRanker:
    """Merge up to two requests. Skip expired work before inference."""
    def __init__(self, model, metrics, wait=.006, timeout=.12):
        self.model, self.metrics = model, metrics
        self.wait, self.timeout = wait, timeout
        self.queue = Queue(maxsize=4)
        self.worker = Thread(target=self._run, daemon=True)
        self.worker.start()

    def score(self, query, docs):
        if not 1 <= len(docs) <= WINDOW:
            raise ValueError("Invalid batch size")
        future = Future()
        try:
            self.queue.put_nowait((future, [(query, doc) for doc in docs]))
            return future.result(timeout=self.timeout)
        except TimeoutError:
            # Only shed queued work. Never discard a batch already running.
            if not future.cancel():
                return future.result()
            raise Busy("Reranker busy") from None
        except Full:
            raise Busy("Reranker busy") from None

    def _run(self):
        while True:
            first = self.queue.get()
            if first is None:
                return
            jobs = [first]
            try:
                second = self.queue.get(timeout=self.wait)
                if second is None:
                    self.queue.put_nowait(None)
                else:
                    jobs.append(second)
            except Empty:
                pass
            jobs = [(f, pairs) for f, pairs in jobs if f.set_running_or_notify_cancel()]
            if not jobs:
                continue
            pairs = [pair for _, group in jobs for pair in group]
            try:
                self.metrics.batches.labels(str(len(jobs))).inc()
                scores = self.model.score_pairs(pairs)
                if len(scores) != len(pairs):
                    raise RuntimeError("Batch size mismatch")
            except Exception as exc:
                for future, _ in jobs:
                    future.set_exception(exc)
                continue
            offset = 0
            for future, group in jobs:
                future.set_result(scores[offset:offset+len(group)])
                offset += len(group)

    def close(self):
        self.queue.put(None)
        self.worker.join(timeout=5)
