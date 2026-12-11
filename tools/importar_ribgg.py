#!/usr/bin/env python3
"""Importa para o visualizador os mapas baixados pelo puxar_vct.py.

Lê dados_ribgg/<evento>/mapas.csv e os arquivos raw/<serie>_<mapa>.json, filtra
as séries de um time (padrão: LOUD) e gera data/games/*.json com o build_game.py.
O time filtrado sempre fica como time0 (verde-água). No fim, atualiza
data/series.json (sem apagar o que você já editou) e roda o build_index.py.

Uso (de dentro da pasta vdp):
  python tools/importar_ribgg.py "..\\dados_ribgg\\151-valorant-champions-2026"
  python tools/importar_ribgg.py "..\\dados_ribgg\\151-valorant-champions-2026" --time "Team Vitality"
  python tools/importar_ribgg.py <pasta> --todos        # todas as séries do evento
"""
import argparse, csv, json, pathlib, subprocess, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
TOOLS = ROOT / "tools"

# País (ISO de 2 letras) dos times mais comuns. Edite à vontade.
PAISES = {
    "loud": "BR", "furia": "BR", "mibr": "BR", "pain": "BR", "pain gaming": "BR",
    "team vitality": "FR", "vitality": "FR", "karmine corp": "FR",
    "fnatic": "GB", "team heretics": "ES", "giantx": "ES", "team liquid": "NL",
    "natus vincere": "UA", "navi": "UA", "fut esports": "TR", "bbl esports": "TR",
    "sentinels": "US", "g2 esports": "US", "nrg": "US", "100 thieves": "US",
    "cloud9": "US", "evil geniuses": "US", "kru esports": "AR", "leviatan": "CL",
    "leviatán": "CL", "2game esports": "BR", "paper rex": "SG", "prx": "SG",
    "drx": "KR", "gen.g": "KR", "t1": "KR", "rex regum qeon": "ID", "rrq": "ID",
    "talon esports": "TH", "team secret": "PH", "global esports": "IN",
    "zeta division": "JP", "detonation focusme": "JP", "edward gaming": "CN",
    "edg": "CN", "bilibili gaming": "CN", "fpx": "CN", "funplus phoenix": "CN",
    "trace esports": "CN", "dragon ranger gaming": "CN", "xi lai gaming": "CN",
    "titan esports club": "CN", "nova esports": "CN", "jd gaming": "CN",
    "wolves esports": "CN", "all gamers": "CN", "tyloo": "CN",
}


def pais(nome):
    return PAISES.get(nome.strip().lower(), "")


SIGLAS = {
    "team vitality": "VIT", "team heretics": "TH", "team liquid": "TL", "natus vincere": "NAVI",
    "fut esports": "FUT", "bbl esports": "BBL", "g2 esports": "G2", "100 thieves": "100T",
    "cloud9": "C9", "evil geniuses": "EG", "kru esports": "KRÜ", "paper rex": "PRX",
    "rex regum qeon": "RRQ", "edward gaming": "EDG", "bilibili gaming": "BLG",
    "funplus phoenix": "FPX", "trace esports": "TE", "dragon ranger gaming": "DRG",
    "xi lai gaming": "XLG", "titan esports club": "TEC", "karmine corp": "KC",
    "zeta division": "ZETA", "detonation focusme": "DFM", "talon esports": "TLN",
    "global esports": "GE", "team secret": "TS", "sentinels": "SEN", "fnatic": "FNC",
    "giantx": "GX", "leviatán": "LEV", "leviatan": "LEV", "2game esports": "2G",
}


def sigla(nome):
    n = nome.strip()
    if n.lower() in SIGLAS:
        return SIGLAS[n.lower()]
    if len(n) <= 5:
        return n.upper()
    partes = [p for p in n.replace("-", " ").split() if p.lower() not in ("team", "esports", "gaming")]
    if len(partes) >= 2:
        return "".join(p[0] for p in partes).upper()[:4]
    return (partes[0] if partes else n)[:4].upper()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pasta", help="pasta do evento dentro de dados_ribgg")
    ap.add_argument("--time", default="LOUD", help="time a filtrar (padrão: LOUD)")
    ap.add_argument("--todos", action="store_true", help="importa todas as séries do evento")
    a = ap.parse_args()

    pasta = pathlib.Path(a.pasta)
    csv_mapas = pasta / "mapas.csv"
    if not csv_mapas.exists():
        sys.exit(f"Não achei {csv_mapas}. Rode o puxar_vct.py antes.")
    with open(csv_mapas, encoding="utf-8-sig") as f:
        linhas = list(csv.DictReader(f))

    alvo = a.time.strip().lower()
    feitos, series = 0, {}
    for L in linhas:
        ta, tb = L["time_a"].strip(), L["time_b"].strip()
        if not a.todos and alvo not in (ta.lower(), tb.lower()):
            continue
        raw = pasta / "raw" / f"{L['serie']}_{L['map_id']}.json"
        if not raw.exists():
            print(f"  ! falta {raw.name}, pulei")
            continue
        # o time filtrado vira time0; "A" no replay = time_a do mapas.csv
        if not a.todos and tb.lower() == alvo:
            t0, t1 = (tb, "B"), (ta, "A")
        else:
            t0, t1 = (ta, "A"), (tb, "B")
        arg = lambda t: f"{t[0]},{sigla(t[0])},{pais(t[0]) or '--'},{t[1]}"
        cmd = [sys.executable, str(TOOLS / "build_game.py"), str(raw),
               "--serie", L["serie"], "--ordem", L["ordem"] or "1",
               "--evento", L["evento"], "--time0", arg(t0), "--time1", arg(t1)]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        if r.returncode != 0:
            print(f"  ! erro em {L['serie']} {L['mapa']}: {(r.stderr or r.stdout).strip()[-300:]}")
            continue
        print("  " + r.stdout.strip())
        feitos += 1
        series.setdefault(L["serie"], [t0[0], t1[0]])

    if not feitos:
        sys.exit(f"Nenhum mapa importado. Confira o nome do time (--time) em {csv_mapas}.")

    # series.json: acrescenta séries novas, mantém as que você já editou
    sp = DATA / "series.json"
    meta = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else []
    ja = {m["id"] for m in meta}
    for sid, (n0, n1) in series.items():
        if sid not in ja:
            meta.append({"id": sid, "stage": "Champions", "round": "", "date": "",
                         "teams": [{"name": n, "short": sigla(n), "country": pais(n) or "--"}
                                   for n in (n0, n1)]})
    sp.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"\n{feitos} mapas importados de {len(series)} séries.")
    subprocess.run([sys.executable, str(TOOLS / "build_index.py")])


if __name__ == "__main__":
    main()
