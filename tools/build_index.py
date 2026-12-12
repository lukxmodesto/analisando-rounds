#!/usr/bin/env python3
"""Gera data/index.json a partir dos jogos em data/games/*.json.

Opcional: data/pendentes.json lista mapas que ainda não têm replay, para que
apareçam na página de entrada como "Sem replay ainda". Formato:
[{"id": "754737-2-lotus", "series": "754737", "order": 2, "map": "lotus",
  "mapName": "Lotus", "score": [8, 13]}]

Opcional: data/series.json com os metadados de cada série (fase, rodada, data,
times). Se faltar, os metadados saem do primeiro jogo da série.

Uso:  python tools/build_index.py [--evento "Valorant Champions 2026"]
"""
import argparse, json, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"


def load(p, default=None):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def thumb_kills(game):
    """Abates do mapa para a miniatura: [u, v, time do matador]."""
    out = []
    for r in game["rounds"]:
        for k in r["kills"]:
            # morte na explosão da spike: conta para o time adversário de quem morreu
            team = 1 - game["players"][k[4]]["team"] if k[7] == "Spike" else game["players"][k[1]]["team"]
            out.append([round(k[5], 3), round(k[6], 3), team])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--evento", default=None, help="nome do evento (padrão: o dos jogos)")
    a = ap.parse_args()

    games = [load(p) for p in sorted((DATA / "games").glob("*.json"))]
    games = [g for g in games if g]
    pend = load(DATA / "pendentes.json", [])
    meta = {s["id"]: s for s in load(DATA / "series.json", [])}

    series = {}
    for g in games:
        sid = g["series"]
        s = series.setdefault(sid, {
            "id": sid,
            "stage": meta.get(sid, {}).get("stage", "Partidas"),
            "round": meta.get(sid, {}).get("round", g.get("stage", "")),
            "date": meta.get(sid, {}).get("date", g.get("date", "")),
            "teams": meta.get(sid, {}).get("teams", g["teams"]),
            "games": [],
        })
        s["games"].append({
            "id": g["id"], "order": g["order"], "map": g["map"], "mapName": g["mapName"],
            "score": g["score"], "available": True,
            "w": "".join(str(r["win"]) for r in g["rounds"]),
            "k": thumb_kills(g),
        })
    for p in pend:
        sid = p["series"]
        if sid not in series:
            m = meta.get(sid, {})
            series[sid] = {"id": sid, "stage": m.get("stage", "Partidas"), "round": m.get("round", ""),
                           "date": m.get("date", ""), "teams": m.get("teams", []), "games": []}
        if not any(x["id"] == p["id"] or x["map"] == p["map"] for x in series[sid]["games"]):
            series[sid]["games"].append({**p, "available": False})

    out = []
    for s in series.values():
        s["games"].sort(key=lambda x: x["order"])
        s["score"] = [sum(1 for x in s["games"] if x["score"][0] > x["score"][1]),
                      sum(1 for x in s["games"] if x["score"][1] > x["score"][0])]
        out.append(s)
    stage_order = [m.get("stage") for m in meta.values()]
    def dkey(d):  # "dd/mm/aaaa" -> "aaaammdd" (mais recente primeiro)
        p = (d or "").split("/")
        return p[2] + p[1] + p[0] if len(p) == 3 else ""
    # mesma data: vale a ordem de data/series.json (a primeira é a mais recente)
    pos = {sid: n for n, sid in enumerate(meta)}
    out.sort(key=lambda s: (dkey(s.get("date", "")), -pos.get(s["id"], len(pos))), reverse=True)

    event = a.evento or (games[0]["event"] if games else "Valorant")
    (DATA / "index.json").write_text(json.dumps({"event": {"name": event}, "series": out},
                                                ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"index.json: {len(out)} séries, {sum(len(s['games']) for s in out)} mapas "
          f"({sum(1 for s in out for g in s['games'] if g['available'])} com replay)")


if __name__ == "__main__":
    main()
