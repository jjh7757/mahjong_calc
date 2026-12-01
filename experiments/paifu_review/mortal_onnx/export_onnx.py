"""Mortal-S42 추론 모델(Brain + DQN 머리, BatchNorm 정규화 버퍼 포함)을 ONNX 로 내보낸다. (2026-12-01, 1단계)

입력  obs  (batch, 1012, 34) float32 — libriichi 인코더 관측
      mask (batch, 46)       bool    — 합법 행동 마스크
출력  q    (batch, 46)       float32 — Q 값(합법 아닌 자리는 -inf, model.py DQN.forward 그대로)

가중치는 inference.load_engine 으로 읽는다(sha256 확인 포함). 런타임 AGPL · 가중치 Apache-2.0 — 로컬 실험만.

쓰기: python export_onnx.py [--out mortal_onnx/s42.onnx] [--opset 18]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import torch

MORTAL = Path(r'C:\Users\jjh7757\dev\mortal-s42')
HERE = Path(__file__).resolve().parent


class MortalQ(torch.nn.Module):
    def __init__(self, brain, dqn):
        super().__init__()
        self.brain = brain
        self.dqn = dqn

    def forward(self, obs, mask):
        return self.dqn(self.brain(obs), mask)


def build():
    sys.path.insert(0, str(MORTAL))
    from inference import load_engine
    eng = load_engine('cpu')
    return MortalQ(eng.brain, eng.dqn).eval()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(HERE / 's42.onnx'))
    ap.add_argument('--opset', type=int, default=18)  # Mish 가 opset 18 부터 한 연산
    a = ap.parse_args()
    model = build()
    obs = torch.zeros(2, 1012, 34)
    mask = torch.zeros(2, 46, dtype=torch.bool)
    mask[:, 45] = True
    mask[1, :34] = True
    with torch.inference_mode():
        torch.onnx.export(
            model, (obs, mask), a.out,
            input_names=['obs', 'mask'], output_names=['q'],
            dynamic_axes={'obs': {0: 'batch'}, 'mask': {0: 'batch'}, 'q': {0: 'batch'}},
            opset_version=a.opset, dynamo=False, do_constant_folding=True,
        )
    import onnx
    m = onnx.load(a.out)
    onnx.checker.check_model(m)
    ops = sorted({n.op_type for n in m.graph.node})
    size = Path(a.out).stat().st_size
    print(f'wrote {a.out} ({size:,} bytes, {size / 2**20:.1f} MiB), opset {a.opset}, ops {ops}')


if __name__ == '__main__':
    main()
