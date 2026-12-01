"""마블리(mavely.isugame.com) 공개 API 에서 시즌별 대국 기록을 읽기만(GET) 해서 JSON 으로 저장한다.

python -X utf8 experiments/mavely/fetch_mavely.py 717 684 651
→ experiments/mavely/results/mavely_games.json
"""
import json, sys, time, urllib.request, pathlib

API = "https://mavely-da8c3a6d88f9.herokuapp.com/api/"
OUT = pathlib.Path(__file__).parent / "results" / "mavely_games.json"


def get(path):
    req = urllib.request.Request(API + path, headers={"User-Agent": "mahjong-calc-import/1.0", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def main(season_ids):
    seasons = {s["id"]: s for s in get("seasons/")}
    games = []
    for sid in season_ids:
        page = 1
        while True:
            d = get(f"new_games/?page={page}&page_size=100&season_id={sid}")
            for g in d["results"]:
                g["_season"] = f"{seasons[sid]['year']}-S{seasons[sid]['season']}"
                games.append(g)
            if not d.get("next"):
                break
            page += 1
            time.sleep(0.3)
        print(f"season {sid}: total {d['count']}, got so far {len(games)}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"fetched_at": time.strftime("%Y-%m-%d %H:%M"), "seasons": season_ids, "games": games}, ensure_ascii=False), encoding="utf-8")
    print("saved", OUT, len(games))


if __name__ == "__main__":
    main([int(x) for x in sys.argv[1:]])
