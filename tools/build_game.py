#!/usr/bin/env python3
"""Converte o replay de um mapa (JSON do rib.gg, chave "replayData") no formato
do visualizador: data/games/<serie>-<ordem>-<mapa>.json

O JSON de entrada é o que a página de replay do rib.gg carrega:
  {"replayData": {"map": "summit", "roster": {id: {"name", "team": "A"|"B"}},
                  "agents": {id: "Omen"}, "rounds": [{"roundNum", "winner",
                  "winType", "attackerTeam", "events": [...]}]}}
Eventos usados: kill (pos, targetPos, actorId, targetId, weapon, weaponSlot),
snapshot (pos, actorId), plant e defuse (pos). Tempo em milissegundos.

Uso:
  python tools/build_game.py replay.json --serie 754737 --ordem 1 \
      --evento "Valorant Champions 2026" --fase "Grande final" --data 18/10/2026 \
      --time0 "LOUD,LOUD,BR,A" --time1 "Team Vitality,VIT,FR,B"

--time0/--time1: "nome,sigla,país (ISO de 2 letras),letra do time no replay".
O time0 aparece em verde-água e o time1 em âmbar. Use a mesma ordem em todos
os mapas da série.
O mapa precisa existir em data/maps/<mapa>.json (gere com build_maps.py).
"""
import argparse, json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
WIN = {"bombDefused": "d", "opponentEliminated": "e", "timeExpired": "t", "bombDetonated": "b"}
GUN_SLOTS = {"Primary", "Secondary", "Melee", None}


def team_arg(s):
    p = [x.strip() for x in s.split(",")]
    if len(p) != 4:
        raise argparse.ArgumentTypeError('use "nome,sigla,país,letra"')
    return {"name": p[0], "short": p[1], "country": p[2].upper(), "letter": p[3].upper()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("replay")
    ap.add_argument("--serie", required=True)
    ap.add_argument("--ordem", type=int, required=True)
    ap.add_argument("--evento", required=True)
    ap.add_argument("--fase", default="")
    ap.add_argument("--data", default="")
    ap.add_argument("--time0", type=team_arg, required=True)
    ap.add_argument("--time1", type=team_arg, required=True)
    ap.add_argument("--fonte", default="Replay do rib.gg (dados da Riot)")
    a = ap.parse_args()

    raw = json.loads(pathlib.Path(a.replay).read_text(encoding="utf-8"))
    rd = raw.get("replayData", raw)
    map_id = rd["map"].lower()
    mp = DATA / "maps" / f"{map_id}.json"
    if not mp.exists():
        sys.exit(f"Falta data/maps/{map_id}.json. Rode tools/build_maps.py antes.")
    M = json.loads(mp.read_text(encoding="utf-8"))
    cal = M["cal"]

    def uv(p):
        # Valorant: x e y do jogo aparecem trocados no minimapa
        return round(p["y"] * cal["xM"] + cal["xA"], 4), round(p["x"] * cal["yM"] + cal["yA"], 4)

    letter_to_team = {a.time0["letter"]: 0, a.time1["letter"]: 1}
    roster = rd["roster"]
    ids = sorted(roster, key=lambda i: (letter_to_team.get(roster[i]["team"], 9), roster[i]["name"].strip().lower()))
    if any(roster[i]["team"] not in letter_to_team for i in ids):
        sys.exit("Letra de time desconhecida no roster: confira --time0/--time1.")
    ix = {pid: n for n, pid in enumerate(ids)}
    players = [{"name": roster[i]["name"].strip(), "agent": rd.get("agents", {}).get(i, "?"),
                "team": letter_to_team[roster[i]["team"]]} for i in ids]

    def site_of(u, v):
        if not M.get("sites"):
            return None
        return min(M["sites"], key=lambda s: (s["c"][0] - u) ** 2 + (s["c"][1] - v) ** 2)["name"]

    rounds = []
    for r in rd["rounds"]:
        R = {"n": r["roundNum"], "win": letter_to_team[r["winner"]], "type": WIN.get(r.get("winType"), "e"),
             "atk": letter_to_team[r["attackerTeam"]], "plant": None, "defuse": None, "kills": [], "snaps": []}
        snaps = {}
        last = {}  # última posição conhecida de cada jogador no round
        for e in sorted(r["events"], key=lambda e: e["t"]):
            t = round(e["t"] / 100)
            if e.get("pos") and e.get("actorId"):
                last[e["actorId"]] = e["pos"]
            if e["type"] == "kill":
                # algumas mortes (habilidade, queda, matador já morto) vêm sem posição
                kp = e.get("pos") or last.get(e["actorId"]) or e.get("targetPos")
                vp = e.get("targetPos") or last.get(e["targetId"]) or kp
                if not kp or not vp:
                    continue
                ku, kv = uv(kp); vu, vv = uv(vp)
                w = e.get("weapon") or ""
                R["kills"].append([t, ix[e["actorId"]], ku, kv, ix[e["targetId"]], vu, vv, w])
            elif e["type"] == "snapshot" and e.get("pos"):
                u, v = uv(e["pos"])
                lst = snaps.setdefault(t, {})
                lst[ix[e["actorId"]]] = [ix[e["actorId"]], u, v]
            elif e["type"] in ("plant", "defuse") and e.get("pos"):
                u, v = uv(e["pos"])
                ev = {"t": t, "u": u, "v": v}
                if e["type"] == "plant":
                    ev["site"] = site_of(u, v); R["plant"] = ev
                else:
                    R["defuse"] = ev
        R["kills"].sort(key=lambda k: k[0])
        R["snaps"] = [[t, list(p.values())] for t, p in sorted(snaps.items())]
        rounds.append(R)

    gid = f"{a.serie}-{a.ordem}-{map_id}"
    game = {
        "id": gid, "series": str(a.serie), "order": a.ordem, "map": map_id, "mapName": M["name"],
        "event": a.evento, "stage": a.fase, "date": a.data,
        "teams": [{k: a.time0[k] for k in ("name", "short", "country")},
                  {k: a.time1[k] for k in ("name", "short", "country")}],
        "score": [sum(r["win"] == 0 for r in rounds), sum(r["win"] == 1 for r in rounds)],
        "players": players, "rounds": rounds, "source": a.fonte,
    }
    out = DATA / "games" / f"{gid}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(game, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    nk = sum(len(r["kills"]) for r in rounds)
    print(f"{out.name}: {game['score'][0]}-{game['score'][1]}, {len(rounds)} rounds, {nk} abates")


if __name__ == "__main__":
    main()
