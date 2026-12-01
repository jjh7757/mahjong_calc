"""libriichi Bot 에 넘길 onnxruntime 엔진 — PyTorch 를 import 하지 않는다. (2026-12-01, 1단계)

libriichi(agent/mortal.rs)가 엔진에서 읽는 것: react_batch(callable) · name · is_oracle · version ·
enable_quick_eval · enable_rule_based_agari_guard, 그리고 py_agent.rs 의 engine_type.
react_batch(obs 목록, mask 목록, invisible) → (행동, Q(46), mask, is_greedy) 넷을 돌려준다(engine.py MortalEngine 과 같은 꼴).
"""
from __future__ import annotations

import time

import numpy as np
import onnxruntime as ort


class OrtEngine:
    engine_type = 'mortal'

    def __init__(self, onnx_path: str, threads: int | None = None, record: bool = False):
        so = ort.SessionOptions()
        if threads:
            so.intra_op_num_threads = threads
        self.sess = ort.InferenceSession(onnx_path, so, providers=['CPUExecutionProvider'])
        self.name = 'S42.8k-onnx'
        self.is_oracle = False
        self.version = 4
        self.enable_quick_eval = False
        self.enable_rule_based_agari_guard = True  # inference.load_engine 과 같게
        self.record = record
        self.calls: list[tuple[np.ndarray, np.ndarray, np.ndarray]] = []
        self.infer_sec = 0.0

    def react_batch(self, obs, masks, invisible_obs):
        o = np.stack(obs, axis=0).astype(np.float32, copy=False)
        m = np.stack(masks, axis=0).astype(bool, copy=False)
        t0 = time.perf_counter()
        q = self.sess.run(['q'], {'obs': o, 'mask': m})[0]
        self.infer_sec += time.perf_counter() - t0
        if self.record:
            for k in range(len(o)):
                self.calls.append((o[k].copy(), m[k].copy(), q[k].copy()))
        actions = q.argmax(-1)
        return actions.tolist(), q.tolist(), m.tolist(), [True] * len(o)
