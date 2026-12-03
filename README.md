# FS akku cellaállapot-felügyelet MQTT-n

Ipar 4.0 technológiák házi feladat (megajánlott jegy). Egy elektromos Formula Student autó akkumulátorának cellafeszültségeit és hőmérsékleteit egy szimulátor publikálja MQTT-n, egy feliratkozó (AMS feldolgozó) kiértékeli őket, és dönt az SDC (leállítóáramkör) nyitásáról és a megengedett teljesítményről. A döntés visszahat a szimulációra, így a hurok zárt.

A dokumentáció (esszé) külön PDF-ben van, itt csak a kód és a mérési eredmények vannak.

```
szimulált akku (140 cella, hőmodell, zaj) → szegmens-publikálók → MQTT broker → feldolgozó → döntés → szimulált CCU
                                                                              ↘ műszerfal (Flask) ↔ ember (nyugta)
```

## Fájlok

| Fájl | Mi ez |
|---|---|
| `config.py` | közös beállítások: topicok, határértékek, időzítések |
| `akku.py` | fizikai modell: cellák (OCV + belső ellenállás), hőmodell, NTC-késés, mérési zaj |
| `szimulator.py` | publikáló: 5 szegmens-kliens (LWT-vel) + pack-kliens, 10 Hz, hibainjektálás |
| `broker.py` | helyi MQTT broker (amqtt) |
| `felugyelet.py` | a felügyeleti logika (MQTT nélkül, így tesztelhető) |
| `feldolgozo.py` | feliratkozó: a `felugyelet.py`-t futtatja, döntést publikál, naplóz |
| `muszerfal.py`, `templates/` | műszerfal böngészőben, hiba nyugtázása |
| `hibainjektalas.py` | hiba kézi beküldése |
| `meres.py` | mérések a teljes láncon (késés, hibainjektálás, korlátozás) |
| `elemzes.py` | offline Monte Carlo: téves riasztás, csomagvesztés, R-becslés |
| `abrak.py` | ábrák a mérési eredményekből |
| `validalas.py` | a teljes rendszer végigpróbálása a valódi portokon |
| `tests/` | egység- és integrációs tesztek (pytest) |
| `eredmenyek/` | a mérések eredményei (csv, json, png) |
| `dokumentacio/kepek/` | fényképek a csapat valódi autójának AMS-adatairól (az esszéhez) |

## Telepítés

Python 3.10+ kell (3.14-gyel teszteltem, Windows 10).

```bash
python -m venv .venv
.venv\Scripts\activate          # Linux: source .venv/bin/activate
pip install -r requirements.txt
```

## Indítás

Windows alatt az `inditas.bat` mindent elindít külön ablakokban, és megnyitja a műszerfalat.

Kézzel, négy terminálban:

```bash
python broker.py
python feldolgozo.py
python szimulator.py
python muszerfal.py      # http://127.0.0.1:5000/
```

Hiba beküldése (a műszerfalon látszik):

```bash
python hibainjektalas.py tulmelegedes --seg 2 --cella 4
python hibainjektalas.py szakadas --seg 0 --cella 7
python hibainjektalas.py kieses --seg 1          # TCP bontás -> LWT
python hibainjektalas.py lefagyas --seg 3        # kapcsolat él, adat nincs
python hibainjektalas.py befagyas --seg 4        # mindig ugyanazt küldi
python hibainjektalas.py visszaallit
python hibainjektalas.py nyugta
```

Hasznos kapcsolók: `szimulator.py --gyorsitas 20 --t-korny 35 --hutes 0.5` (meleg nap, gyorsított idő), `--gyenge 2:17` (gyenge cella), `--veszteseg 0.1` (csomagvesztés). `feldolgozo.py --naiv` a kiindulási (naiv) változat.

## Topicok

| Topic | QoS | Retained | Tartalom |
|---|---|---|---|
| `fs/akku/seg/<n>/meres` | 0 | nem | `u_V` (28 cella, V), `t_C` (14 NTC, °C), `seq`, `tick`, `ts` |
| `fs/akku/seg/<n>/allapot` | 1 | igen | `online` / `offline` (LWT) |
| `fs/akku/pack` | 0 | nem | `i_A`, `u_V`, `p_kW`, `t_sim` |
| `fs/akku/dontes` | 1 | igen | `allapot`, `sdc_zart`, `p_limit_kW`, `okok` |
| `fs/akku/osszegzes` | 0 | nem | statisztikák a műszerfalnak |
| `fs/akku/nyugta` | 1 | nem | hiba nyugtázása |
| `fs/sim/parancs`, `fs/sim/esemeny` | 1 | nem | hibainjektálás, a hiba valódi kezdete (csak méréshez) |

## Mérések megismétlése

Mindegyik saját brokert indít a 18833-as porton, az eredmény az `eredmenyek/` mappába kerül.

```bash
python meres.py kesleltetes --hossz 300     # ~5 perc
python meres.py hibak --ismetles 30         # ~12 perc
python meres.py hibak --ismetles 30 --naiv  # ~12 perc
python meres.py korlatozas --seedek 3       # ~9 perc
python meres.py csomagvesztes               # ~31 perc, 10/20/30% vesztés
python elemzes.py                           # ~8 perc
python abrak.py
```

## Tesztek

```bash
python -m pytest          # 28 teszt
python validalas.py       # teljes rendszer, ~3 perc, a 1883 és 5000 portnak szabadnak kell lennie
```

## Eredmények röviden

- MQTT késés (5 perc, 15 001 üzenet): átlag 2.16 ms, p99 2.86 ms, max 3.69 ms, nincs üzenetvesztés.
- Hibainjektálás, hibatípusonként 30 ismétlés:

| Hiba | Követelmény | Naiv: észlelve | Javított: észlelve | Javított: átlag | Javított: max |
|---|---|---|---|---|---|
| mérővezeték-szakadás | 500 ms | 30/30 | 30/30 | 202 ms | 203 ms |
| befagyott mérés | 500 ms | 0/30 | 30/30 | 302 ms | 303 ms |
| csendes leállás | 500 ms | 0/30 | 30/30 | 363 ms | 372 ms |
| kapcsolatbontás | 500 ms | 0/30 | 30/30 | 6 ms | 6 ms |
| túlmelegedés | 1000 ms | 30/30 | 30/30 | 701 ms | 838 ms |

- Meleg napi futam (40 °C): teljesítménykorlátozással 3/3 futam teljesítette, nélküle 3/3 lekapcsolt túlmelegedés miatt (19–20. perc).
- Megerősítés N = 5 mintával: 59 °C-os cellánál ~6·10⁻⁵ téves riasztás / óra / érzékelő (N = 1-nél ~630).
- Elavulási korlát 450 ms (szabályzat T11.9.4: max. 500 ms): 5% csomagvesztésnél ~0,2 téves lekapcsolás / óra / szegmens.
- Csomagvesztés a teljes láncon (10 perc szintenként, 5 szegmens), téves lekapcsolások: 10%: 5 (elméleti 3), 20%: 44 (elméleti 38), 30%: 167 (elméleti 170).
- `python validalas.py`: a teljes rendszer a valódi portokon (1883, 5000), 39/39 ellenőrzés sikeres.

## Ismert korlátok

- A késést egy gépen mértem, közös órával; valódi hálózaton újra kell mérni.
- A cellák felének nincs hőmérséklet-érzékelője, egy nem mért cella túlmelegedését nem látja.
- Ha a broker vagy a feldolgozó leáll, a döntés nem jut el a CCU-hoz, és a retained utolsó döntés érvényes marad. A CCU-nak időkorláttal kellene figyelnie a döntést (FS szabályzat T11.9.4), ez nincs megcsinálva. Valódi autóban az AMS hardveresen nyitja az SDC-t.
- A mérésvesztés korlátja 450 ms, mert a szabályzat (T11.9.4) szerint az üzenet-időkorlát nem lehet több 500 ms-nál. Emiatt csomagvesztésnél több a téves lekapcsolás, mint 550 ms-nál lenne.
- Az amqtt broker néha olyan retained üzenetet is küld, ami nem illeszkedik a feliratkozásra, ezért minden kliens ellenőrzi a topicot (`topic_matches_sub`).
