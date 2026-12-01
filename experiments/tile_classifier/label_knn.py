"""라벨 오류 후보 찾기: 특징 벡터 이웃 검색(2026-11-18 시험).

착상: 부트캠프 14-autoencoder 의 "인코더 특징 + 가까운 이웃 검색". 오토인코더 대신 분류기 끝에서 두 번째 층(1024)과
ImageNet MobileNetV3 small(라벨을 안 본 특징, 576)을 쓴다. 크롭마다 가까운 이웃 k 개의 (자동) 라벨이 자기 라벨과 얼마나 다른지로 점수.

채점(정답 있는 세트): 학습 크롭 1,550장(data/index.json 손 라벨 259 + review.extra() 수확 크롭).
  자동 라벨 = 수확 때 예전 분류기 예측 r["pred"](11-01 눈 검토·11-07 전수조사 전), 정답 = 지금 라벨(FIX·UNSURE_OK 반영).
  자동 라벨 ≠ 정답 인 크롭이 '심은 오류'. 점수 순으로 위에서 K 장을 볼 때 몇 개를 잡나(recall@K)로 방법을 비교한다.
  비교: 기존 방법(label_audit.py) = 그 크롭을 안 배운 나눔 분류기(cls6_{bcd,am,pm})의 1 − p(자동 라벨).
  나눔 모델이 있는 bcd·am·pm 몫만 채점(half=other 수확 크롭은 모든 나눔 모델이 배웠음 — 이웃 풀에는 넣는다).
  주의: 나눔 모델은 다른 몫의 '고친' 라벨로 배웠다(지금 운영 흐름과 같음). 순수 비교는 ImageNet 특징.

  python -I -X utf8 experiments/tile_classifier/label_knn.py eval [cls6|cls5|cls4]  → data/label_knn/eval_<tag>.json
  python -I -X utf8 experiments/tile_classifier/label_knn.py frames   → data/label_knn/frames_*.{json,jpg}(프레임 크롭에 적용)
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import torch
import torchvision
from PIL import Image, ImageDraw
from torch import nn

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import review as rw  # noqa: E402
import train as tr  # noqa: E402

OUT = tr.DATA / "label_knn"
PARTS = ("bcd", "am", "pm")


def mnv3(state: Path | None) -> nn.Module:
    net = torchvision.models.mobilenet_v3_small(weights=torchvision.models.MobileNet_V3_Small_Weights.IMAGENET1K_V1)
    if state is not None:
        net.classifier[3] = nn.Linear(net.classifier[3].in_features, len(tr.CLASSES))
        sd = torch.load(state, map_location="cpu", weights_only=True)
        net.load_state_dict(sd.get("state_dict", sd) if isinstance(sd, dict) else sd)
    return net.eval()


@torch.no_grad()
def embed(net: nn.Module, ims: list[Image.Image], head: bool) -> tuple[np.ndarray, np.ndarray | None]:
    """head=True: 분류기 1024 특징(Linear→Hardswish) + softmax. False: ImageNet 풀링 576."""
    fs, ps = [], []
    for i in range(0, len(ims), 128):
        x = torch.stack([tr.PLAIN(tr.square(im)) for im in ims[i:i + 128]])
        z = net.avgpool(net.features(x)).flatten(1)
        if head:
            h = net.classifier[1](net.classifier[0](z))
            fs.append(h.numpy())
            ps.append(torch.softmax(net.classifier[3](h), 1).numpy())
        else:
            fs.append(z.numpy())
    f = np.concatenate(fs)
    f /= np.linalg.norm(f, axis=1, keepdims=True) + 1e-9
    return f, (np.concatenate(ps) if ps else None)


def knn_score(f_q: np.ndarray, y_q: list[str], f_pool: np.ndarray, y_pool: list[str], self_idx: list[int | None], k: int = 10,
              block: list[set] | None = None) -> tuple[np.ndarray, list[str]]:
    """점수 = 1 − (자기와 같은 라벨인 이웃의 유사도 합 / 이웃 유사도 합). 이웃 다수 라벨도 돌려준다.
    block[i]: 이웃에서 뺄 풀 번호(자기 자신·같은 실물 패)."""
    sim = f_q @ f_pool.T
    for i, s in enumerate(self_idx):
        if s is not None:
            sim[i, s] = -9
        if block is not None:
            for j in block[i]:
                sim[i, j] = -9
    nn_idx = np.argsort(-sim, axis=1)[:, :k]
    yp = np.array(y_pool)
    score, vote = np.zeros(len(y_q)), []
    for i in range(len(y_q)):
        w = np.clip(sim[i, nn_idx[i]], 0, None) + 1e-6
        lab = yp[nn_idx[i]]
        score[i] = 1 - w[lab == y_q[i]].sum() / w.sum()
        c: Counter = Counter()
        for l, ww in zip(lab, w):
            c[l] += ww
        vote.append(c.most_common(1)[0][0])
    return score, vote


def recall_at(score: np.ndarray, err: np.ndarray, ks=(10, 20, 30, 50, 100)) -> dict:
    order = np.argsort(-score, kind="stable")
    hit = err[order]
    n = int(err.sum())
    ap = float(np.mean([hit[:i + 1].mean() for i in np.flatnonzero(hit)])) if n else 0.0
    last = int(np.flatnonzero(hit)[-1]) + 1 if n else 0
    return {"errors": n, **{f"@{k}": int(hit[:k].sum()) for k in ks}, "AP": round(ap, 3), "다 잡으려면 볼 장수": last}


def rankavg(*scores: np.ndarray) -> np.ndarray:
    return np.mean([np.argsort(np.argsort(s)) / (len(s) - 1) for s in scores], axis=0)


def load_set() -> tuple[list[dict], dict]:
    base = json.loads((tr.DATA / "index.json").read_text(encoding="utf-8"))
    hv = {r["file"]: r for r in json.loads((rw.HV / "index.json").read_text(encoding="utf-8"))}
    items = [dict(file=x["file"], truth=x["tile"], noisy=x["tile"], part=x["part"], photo=x["scene"], src="base") for x in base]
    ims = {x["file"]: Image.open(tr.CROPS / x["file"]).convert("RGB") for x in base}
    for x in rw.extra():
        raw = hv.get(x["file"][2:]) if x["file"].startswith("h_") else None
        items.append(dict(file=x["file"], truth=x["tile"], noisy=raw["pred"] if raw else x["tile"], part=x["half"], photo=x["photo"],
                          src="extra", conf=raw["conf"] if raw else None, id=raw["id"] if raw else None))
        ims[x["file"]] = Image.open(x["path"]).convert("RGB")
    return items, ims


def main_eval(tag: str = "cls6") -> None:
    torch.set_num_threads(12)
    items, ims = load_set()
    pool_ims = [ims[x["file"]] for x in items]
    y_noisy = [x["noisy"] for x in items]
    print("크롭", len(items), "심은 오류(자동 라벨≠정답)", sum(x["noisy"] != x["truth"] for x in items), "|",
          Counter(f'{x["noisy"]}→{x["truth"]}' for x in items if x["noisy"] != x["truth"]).most_common())
    evalset = [i for i, x in enumerate(items) if x["part"] in PARTS]
    err = np.array([items[i]["noisy"] != items[i]["truth"] for i in evalset])
    # 같은 사진 = 같은 장면은 이웃에서 빼지 않는다(실제 쓰임과 같게). 대신 자기 자신만 뺀다.
    res: dict = {"n_eval": len(evalset), "n_pool": len(items), "methods": {}}
    S: dict[str, np.ndarray] = {k: np.zeros(len(evalset)) for k in ("cls_heldout", "knn_cls", "knn_imagenet")}
    pos = {g: j for j, g in enumerate(evalset)}
    # ImageNet 특징(라벨 안 봄)
    f_im, _ = embed(mnv3(None), pool_ims, head=False)
    s, _ = knn_score(f_im[evalset], [y_noisy[i] for i in evalset], f_im, y_noisy, evalset)
    S["knn_imagenet"] = s
    # 나눔 분류기: 몫마다 그 몫을 안 배운 모델로 분류 점수 + 그 모델 특징 공간에서 이웃(풀 전체)
    for part in PARTS:
        net = mnv3(tr.DATA / f"{tag}_{part}.pt")
        f, p = embed(net, pool_ims, head=True)
        q = [i for i in evalset if items[i]["part"] == part]
        sk, _ = knn_score(f[q], [y_noisy[i] for i in q], f, y_noisy, q)
        for j, i in enumerate(q):
            S["cls_heldout"][pos[i]] = 1 - p[i, tr.CLASSES.index(y_noisy[i])]
            S["knn_cls"][pos[i]] = sk[j]
        print("몫", part, len(q), "완료")
    S["cls+knn_cls"] = rankavg(S["cls_heldout"], S["knn_cls"])
    S["cls+knn_imagenet"] = rankavg(S["cls_heldout"], S["knn_imagenet"])
    S["max(cls,knn_cls)"] = np.maximum(S["cls_heldout"], S["knn_cls"])
    for k, v in S.items():
        res["methods"][k] = recall_at(v, err)
        print(f"{k:20s}", res["methods"][k])
    # 심은 오류마다 각 방법의 순위
    rk = {k: np.argsort(np.argsort(-v, kind="stable")) + 1 for k, v in S.items()}
    res["errors"] = [dict(file=items[i]["file"], id=items[i].get("id"), noisy=items[i]["noisy"], truth=items[i]["truth"], conf=items[i].get("conf"),
                          **{f"rank_{k}": int(rk[k][pos[i]]) for k in S}) for i in evalset if items[i]["noisy"] != items[i]["truth"]]
    for e in res["errors"]:
        if e["noisy"] in ("2m",) or e["truth"] in ("1m", "3m", "9m", "5s", "9p"):
            print(e)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"eval_{tag}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print("저장", OUT / f"eval_{tag}.json")


def main_frames(tag: str = "cls6_all", k: int = 10) -> None:
    """프레임 크롭(라벨 = 화료 사진 판독, 에이전트 정리 뒤)에 적용. 같은 실물 패(tid)는 이웃에서 뺀다(같은 패 다른 프레임은 늘 같은 라벨).
    분류기 읽기(read)가 라벨과 같은데 이웃이 반대하는 크롭 = 기존 방법으로는 안 나오는 후보 → 그림으로 눈 확인."""
    torch.set_num_threads(12)
    sys.path.insert(0, str(HERE.parent / "paifu_frames"))
    import frame_train as ft

    xs = ft.clean_index()
    print("정리 뒤 프레임 크롭", len(xs), "패", len({x["tid"] for x in xs}), "read≠라벨", sum(x["read"] != x["tile"] for x in xs))
    ims = [ft.prep(Image.open(ft.OUT / "crops" / x["file"]).convert("RGB"), x["w"], x["h"], x["side"]) for x in xs]
    f, p = embed(mnv3(tr.DATA / f"{tag}.pt"), ims, head=True)
    y = [x["tile"] for x in xs]
    tid = np.array([x["tid"] for x in xs])
    score, vote = np.zeros(len(xs)), [""] * len(xs)
    for a in range(0, len(xs), 2000):
        q = list(range(a, min(a + 2000, len(xs))))
        blk = [set(np.flatnonzero(tid == tid[i]).tolist()) for i in q]
        s, v = knn_score(f[q], [y[i] for i in q], f, y, q, k=k, block=blk)
        score[q] = s
        for j, i in enumerate(q):
            vote[i] = v[j]
    pc = np.array([1 - p[i, tr.CLASSES.index(y[i])] for i in range(len(xs))])
    rows = [dict(file=x["file"], tid=x["tid"], tile=x["tile"], read=x["read"], read_c=x["read_c"], knn=round(float(score[i]), 3),
                 knn_vote=vote[i], cls=round(float(pc[i]), 3)) for i, x in enumerate(xs)]
    hi = [r for r in rows if r["knn"] >= 0.5]
    only = sorted([r for r in hi if r["read"] == r["tile"] and r["cls"] < 0.5], key=lambda r: -r["knn"])
    print("이웃 반대 ≥0.5", len(hi), "그중 read≠라벨", sum(r["read"] != r["tile"] for r in hi), "| read=라벨·분류기도 라벨 쪽(이웃만 반대)", len(only),
          "패", len({r["tid"] for r in only}))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "frames_knn.json").write_text(json.dumps({"tag": tag, "k": k, "n": len(rows), "knn_ge_0.5": len(hi), "knn_only": only}, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    # 눈 확인 그림: 이웃만 반대하는 크롭을 패(tid)당 1장, 점수 순 48장. [화료 사진 크롭 | 프레임 크롭] + 라벨·읽기·이웃 다수
    tiles = {t["tid"]: t for t in json.loads((ft.OUT / "tiles.json").read_text(encoding="utf-8"))}
    fx = {x["file"]: x for x in xs}
    seen, pick = set(), []
    for r in only:
        if r["tid"] not in seen:
            seen.add(r["tid"])
            pick.append(r)
    pick = pick[:48]
    CW, CH, COLS = 190, 150, 8
    sheet = Image.new("RGB", (CW * COLS, CH * max(1, (len(pick) + COLS - 1) // COLS)), "white")
    d = ImageDraw.Draw(sheet)
    for j, r in enumerate(pick):
        x, t = fx[r["file"]], tiles[r["tid"]]
        ox, oy = (j % COLS) * CW, (j // COLS) * CH
        a = ft.upright(Image.open(ft.OUT / "crops" / f"p_{r['tid']}.png"), t["pw"], t["ph"], "bottom")
        a.thumbnail((85, 115))
        b = ft.upright(Image.open(ft.OUT / "crops" / r["file"]), x["w"], x["h"], x["side"])
        s = 115 / max(b.size)
        b = b.resize((round(b.width * s), round(b.height * s)), Image.NEAREST)
        sheet.paste(a.convert("RGB"), (ox + 3, oy + 26))
        sheet.paste(b.convert("RGB"), (ox + 95, oy + 26))
        d.text((ox + 3, oy + 2), f"#{j} lab {r['tile']} nn {r['knn_vote']}", fill="red")
        d.text((ox + 3, oy + 13), f"knn {r['knn']:.2f} read {r['read']} {r['read_c']:.2f}", fill="black")
    sheet.save(OUT / "frames_knn_only.jpg", quality=92)
    print("저장", OUT / "frames_knn.json", OUT / "frames_knn_only.jpg", "그림", len(pick))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    {"eval": main_eval, "frames": main_frames}[sys.argv[1]](*sys.argv[2:])
