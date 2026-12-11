#!/usr/bin/env python3
"""Gera data/maps/<mapa>.json para todos os mapas jogáveis da Valorant-API.

Para cada mapa:
  - mask:      áreas caminháveis numa grade 128x128 (faixas por linha), a partir
               da transparência do minimapa oficial (displayIcon)
  - contours:  contorno vetorizado em 512 px (paredes da maquete), 0..1
  - sites:     áreas de plant, a partir das zonas amareladas do minimapa, com o
               nome do site (A, B, C) pelo callout "Ponto"/"Site" mais próximo
  - callouts:  nomes das áreas em pt-BR, convertidos para 0..1
  - cal:       multiplicadores para converter coordenadas do jogo em 0..1

Requer: pip install requests pillow
Uso:    python tools/build_maps.py [--mapas summit lotus] [--idioma pt-BR]
"""
import argparse, io, json, math, pathlib, re, unicodedata
from collections import Counter

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "maps"
API = "https://valorant-api.com/v1/maps"


def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


# ---------- vetorização ----------
def trace(binary, n):
    """Contornos fechados das bordas entre pixels 1 e 0 (interior à esquerda)."""
    at = lambda i, j: binary[j][i] if 0 <= i < n and 0 <= j < n else 0
    out = {}
    def add(a, b): out.setdefault(a, []).append(b)
    for j in range(-1, n):
        for i in range(-1, n):
            p = at(i, j)
            q = at(i + 1, j)
            if p != q:
                add((i + 1, j + 1), (i + 1, j)) if p else add((i + 1, j), (i + 1, j + 1))
            q2 = at(i, j + 1)
            if p != q2:
                add((i, j + 1), (i + 1, j + 1)) if p else add((i + 1, j + 1), (i, j + 1))
    loops = []
    for start in list(out):
        while out[start]:
            cur = out[start].pop(); loop = [start]
            for _ in range(500000):
                loop.append(cur)
                if cur == start or not out.get(cur):
                    break
                cur = out[cur].pop()
            loops.append(loop)
    return loops


def dp(P, eps):
    if len(P) < 3:
        return P
    a, b = P[0], P[-1]
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy) or 1
    dmax, idx = 0, 0
    for i in range(1, len(P) - 1):
        d = abs(dy * P[i][0] - dx * P[i][1] + b[0] * a[1] - b[1] * a[0]) / L
        if d > dmax:
            dmax, idx = d, i
    if dmax > eps:
        return dp(P[: idx + 1], eps)[:-1] + dp(P[idx:], eps)
    return [a, b]


def area(P):
    return sum(P[i][0] * P[(i + 1) % len(P)][1] - P[(i + 1) % len(P)][0] * P[i][1] for i in range(len(P))) / 2


def simplify_loops(loops, eps, min_area):
    res = []
    for L in loops:
        h = len(L) // 2
        s = dp(L[: h + 1], eps)[:-1] + dp(L[h:], eps)[:-1]
        if len(s) >= 3 and abs(area(s)) > min_area:
            res.append(s)
    return res


def build(m, img):
    from PIL import Image
    cal = {"xM": m["xMultiplier"], "yM": m["yMultiplier"], "xA": m["xScalarToAdd"], "yA": m["yScalarToAdd"]}
    to_uv = lambda x, y: (y * cal["xM"] + cal["xA"], x * cal["yM"] + cal["yA"])

    # máscara 128
    a128 = img.resize((128, 128), Image.BILINEAR).split()[3].load()
    walk = [[1 if a128[x, y] > 60 else 0 for x in range(128)] for y in range(128)]
    rows = []
    for y in range(128):
        runs, s = [], -1
        for x in range(129):
            on = x < 128 and walk[y][x]
            if on and s < 0: s = x
            if not on and s >= 0: runs.append(f"{s}-{x-1}"); s = -1
        rows.append(",".join(runs))
    mask = ";".join(rows)

    # contornos 512
    a512 = img.resize((512, 512), Image.BILINEAR).split()[3].load()
    b512 = [[1 if a512[x, y] > 80 else 0 for x in range(512)] for y in range(512)]
    loops = simplify_loops(trace(b512, 512), 1.3, 40)
    contours = [[[round(p[0] / 512, 4), round(p[1] / 512, 4)] for p in L] for L in loops]

    # sites: pixels amarelados (R ~ G > B) em 256
    rgb = img.convert("RGBA").resize((256, 256), Image.BILINEAR).load()

    callouts_raw = m.get("callouts") or []
    sitec = {}
    for c in callouts_raw:
        if c["regionName"].lower() in ("ponto", "site"):
            sitec[c["superRegionName"]] = to_uv(c["location"]["x"], c["location"]["y"])

    def detect(rb, rg, min_area, maxd):
        def yellow(x, y):
            r, g, b, al = rgb[x, y]
            return al > 200 and r - b > rb and abs(r - g) < rg
        by = [[1 if yellow(x, y) else 0 for x in range(256)] for y in range(256)]
        found = []
        for L in simplify_loops(trace(by, 256), 1.0, min_area):
            if area(L) >= 0:
                continue
            P = [[round(p[0] / 256, 4), round(p[1] / 256, 4)] for p in L]
            cu = sum(p[0] for p in P) / len(P); cv = sum(p[1] for p in P) / len(P)
            if sitec:
                name = min(sitec, key=lambda k: (sitec[k][0] - cu) ** 2 + (sitec[k][1] - cv) ** 2)
                if math.dist(sitec[name], (cu, cv)) > maxd:
                    continue
            else:
                name = "?"
            found.append({"name": name, "poly": P, "c": [round(cu, 4), round(cv, 4)],
                          "_a": abs(area(L))})
        return found

    # 1) detecção normal; se o mesmo site vier em vários pedaços, fica o maior
    best = {}
    for s_ in detect(14, 14, 30, 0.12):
        if s_["name"] not in best or s_["_a"] > best[s_["name"]]["_a"]:
            best[s_["name"]] = s_
    # 2) site sem polígono: tenta de novo com limiares mais folgados
    missing = [k for k in sitec if k not in best]
    if missing:
        for s_ in detect(8, 22, 15, 0.18):
            if s_["name"] in missing and (s_["name"] not in best or s_["_a"] > best[s_["name"]]["_a"]):
                best[s_["name"]] = s_
    # 3) ainda faltando: círculo aproximado em volta do callout do site
    for k in sitec:
        if k not in best:
            cu, cv = sitec[k]
            P = [[round(cu + 0.05 * math.cos(t * math.pi / 8), 4),
                  round(cv + 0.05 * math.sin(t * math.pi / 8), 4)] for t in range(16)]
            best[k] = {"name": k, "poly": P, "c": [round(cu, 4), round(cv, 4)], "approx": True}
            print(f"  aviso: site {k} sem área amarela no minimapa, usei um círculo aproximado")
    sites = []
    for k in sorted(best):
        s_ = best[k]; s_.pop("_a", None); sites.append(s_)

    def inside(u, v, pad=2):
        x, y = int(u * 128), int(v * 128)
        return any(0 <= y + dy < 128 and 0 <= x + dx < 128 and walk[y + dy][x + dx]
                   for dy in range(-pad, pad + 1) for dx in range(-pad, pad + 1))
    cnt = Counter(c["regionName"] for c in callouts_raw)
    callouts = []
    for c in callouts_raw:
        reg, sup = c["regionName"], c["superRegionName"]
        if reg.lower() in ("ponto", "site"):
            continue
        u, v = to_uv(c["location"]["x"], c["location"]["y"])
        if not inside(u, v):
            continue
        if reg.lower() == "base":
            name = "Base defensora" if "efens" in sup else "Base atacante"
        elif cnt[reg] > 1:
            name = f"{reg} {sup}"
        else:
            name = reg
        callouts.append({"name": name, "super": sup, "u": round(u, 4), "v": round(v, 4)})

    return {"id": slug(m["displayName"]), "name": m["displayName"], "uuid": m["uuid"], "cal": cal,
            "mask": mask, "contours": contours, "sites": sites, "callouts": callouts}


def main():
    import requests
    from PIL import Image
    ap = argparse.ArgumentParser()
    ap.add_argument("--mapas", nargs="*", help="só estes mapas (ex.: summit lotus)")
    ap.add_argument("--idioma", default="pt-BR")
    a = ap.parse_args()
    data = requests.get(API, params={"language": a.idioma}, timeout=30).json()["data"]
    OUT.mkdir(parents=True, exist_ok=True)
    for m in data:
        if not m.get("callouts") or not m.get("displayIcon") or not m.get("xMultiplier"):
            continue  # modos sem minimapa jogável (Range, mata-mata etc.)
        sid = slug(m["displayName"])
        if a.mapas and sid not in a.mapas:
            continue
        img = Image.open(io.BytesIO(requests.get(m["displayIcon"], timeout=60).content)).convert("RGBA")
        res = build(m, img)
        (OUT / f"{sid}.json").write_text(json.dumps(res, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"{sid}: {len(res['contours'])} contornos, sites {[s['name'] for s in res['sites']]}, {len(res['callouts'])} callouts")


if __name__ == "__main__":
    main()
