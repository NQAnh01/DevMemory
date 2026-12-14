"""One on-demand CPU worker. Exiting the process releases the entire ONNX arena."""

import os
from multiprocessing import get_context
from pathlib import Path
from threading import Lock

from .download import FILES, valid


def worker(pipe, folder, idle):
    import numpy as np
    import onnxruntime as ort
    from tokenizers import Tokenizer

    ort.disable_telemetry_events()
    with pipe:
        for name, digest in FILES.items():
            if not valid(folder / Path(name).name, digest):
                return
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.inter_op_num_threads = 1
        opts.add_session_config_entry("session.intra_op.allow_spinning", "0")
        opts.enable_cpu_mem_arena = False
        session = ort.InferenceSession(
            str(folder / "model_quantized.onnx"),
            opts,
            providers=["CPUExecutionProvider"],
        )
        tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        tokenizer.enable_truncation(max_length=512)
        while pipe.poll(idle):
            try:
                texts = pipe.recv()
            except EOFError:
                break
            results = []
            for text in texts:
                item = tokenizer.encode(text)
                arrays = {
                    "input_ids": item.ids,
                    "attention_mask": item.attention_mask,
                    "token_type_ids": item.type_ids,
                }
                inputs = {
                    i.name: np.array([arrays[i.name]], dtype=np.int64)
                    for i in session.get_inputs()
                }
                # Single unpadded sequence, mean pool all token states.
                hidden = session.run(None, inputs)[0]
                vec = hidden[0].mean(axis=0) if hidden.ndim == 3 else hidden[0]
                unit = vec / np.linalg.norm(vec)
                if unit.shape != (384,) or not np.isfinite(unit).all():
                    return
                results.append(unit.astype("<f4").tobytes())
            pipe.send(results)


class Encoder:
    def __init__(self, folder=Path("models")):
        self.folder = folder
        self.proc = None
        self.lock = Lock()
        self.idle = max(1, int(os.getenv("EMBEDDING_IDLE_TIMEOUT", "120")))
        self.error = False

    @property
    def state(self):
        if not all((self.folder / Path(n).name).is_file() for n in FILES):
            return "missing"
        if self.error:
            return "error"
        return "active" if self.proc and self.proc.is_alive() else "sleeping"

    def close(self):
        if self.proc:
            self.pipe.close()
            self.proc.join(1)
            if self.proc.is_alive():
                self.proc.kill()
                self.proc.join()
            self.proc = None

    def encode(self, texts):
        with self.lock:
            if self.state == "missing":
                return []
            for _ in range(2):
                try:
                    if not self.proc or not self.proc.is_alive():
                        self.close()
                        ctx = get_context("spawn")
                        self.pipe, child = ctx.Pipe()
                        self.proc = ctx.Process(
                            target=worker,
                            args=(child, self.folder, self.idle),
                            daemon=True,
                        )
                        self.proc.start()
                        child.close()
                    self.pipe.send(texts)
                    if not self.pipe.poll(60):
                        self.close()
                        break
                    result = self.pipe.recv()
                    self.error = False
                    return result
                except (EOFError, OSError):
                    self.close()
            self.error = True
            return []
