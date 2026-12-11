# Analisando Rounds

Retratos de dados em 3D de partidas profissionais de Valorant. A página de
entrada lista as séries por fase; cada mapa abre um visualizador de análise com
a maquete do mapa, território, jogadores, kill feed e linha do tempo.

## Estrutura

```
index.html                  página de entrada + visualizador (rota #j-<id>)
data/index.json             lista de séries e mapas (gerado)
data/series.json            fase, rodada, data e times de cada série (você edita)
data/pendentes.json         mapas sem replay ainda (opcional)
data/maps/<mapa>.json       geometria de cada mapa (gerado)
data/games/<id>.json        um arquivo por mapa jogado (gerado)
tools/build_maps.py         Valorant-API -> data/maps
tools/build_game.py         replay do rib.gg -> data/games
tools/build_index.py        data/games -> data/index.json
```

O id de cada mapa jogado é `<série>-<ordem>-<mapa>`, por exemplo
`754737-1-summit`, e a página dele fica em `index.html#j-754737-1-summit`.

## Passo a passo

```bash
pip install requests pillow

# 1. Geometria dos mapas (uma vez por patch)
python tools/build_maps.py

# 2. Um arquivo por mapa jogado, a partir do JSON do replay
python tools/build_game.py dados_ribgg/1119-loud-vs-team-vitality/replay_1_summit.json \
  --serie 754737 --ordem 1 --evento "Valorant Champions 2026" \
  --fase "Grande final" --data 18/10/2026 \
  --time0 "LOUD,LOUD,BR,A" --time1 "Team Vitality,VIT,FR,B"

# 3. Índice da página de entrada
python tools/build_index.py

# 4. Ver localmente (o fetch dos JSON não funciona abrindo o arquivo direto)
python -m http.server 8000   # e abra http://localhost:8000
```

## De onde vem o JSON do replay

`build_game.py` lê o mesmo JSON que a aba Replay do rib.gg carrega
(`{"replayData": {...}}`, com `map`, `roster`, `agents` e `rounds`). Se o seu
`puxar_vct.py` hoje salva só os CSVs, acrescente nele o dump do JSON bruto de
cada mapa (por exemplo `replay_<ordem>_<mapa>.json` na pasta da série) e aponte
o `build_game.py` para esses arquivos. Mantenha as regras do script: a pausa
entre chamadas e nada em paralelo.

Em `--time0/--time1`, a letra (A ou B) é a do time no `roster` do replay. O
`time0` aparece em verde-água e o `time1` em âmbar; mantenha a mesma ordem em
todos os mapas de uma série.

## Para um evento inteiro

1. Rode o `puxar_vct.py` para o evento.
2. Preencha `data/series.json` com fase, rodada, data e times de cada série.
   A ordem das fases nesse arquivo é a ordem em que aparecem na página.
3. Rode `build_game.py` para cada mapa (dá para fazer um laço em shell ou
   Python lendo as pastas de `dados_ribgg/`).
4. Rode `build_index.py`.

## Limitações conhecidas

- As posições do replay são fotos tiradas a cada abate; entre elas o
  visualizador interpola em linha reta, então não mostra o caminho real.
- Os sites saem das zonas amareladas do minimapa; se um mapa novo usar outra
  cor, ajuste a função `yellow` em `build_maps.py`.
- Bandeiras desenhadas: BR, FR, IT, DE, JP, ID, UA, RU, ES, CN e TR. Os outros
  países aparecem com a sigla.

## Importar partidas baixadas com o puxar_vct.py

```
python tools/importar_ribgg.py "..\dados_ribgg\<id>-<evento>" --time LOUD
```

Gera os jogos do time escolhido em `data/games/`, completa `data/series.json`
e refaz `data/index.json`.

## Créditos

Dados de partida: replays do rib.gg (dados da Riot Games). Mapas e callouts:
Valorant-API. Formato inspirado nos Football Data Portraits de Alexander
Bogachev. Projeto de fã, sem vínculo com a Riot Games.
