from collections import deque
from statistics import median

import config as cfg
from akku import soc_feszbol, R_NEVLEGES, KAPACITAS_AH


class Szegmens:
    def __init__(self):
        self.utolso_erk = None
        self.utolso_seq = None
        self.utolso_adat = None
        self.online = True
        self.kapott = 0
        self.elveszett = 0
        self.friss_ido = 0.0
        self.azonos = 0
        self.u = []
        self.t = []
        self.u_db = [0] * cfg.CELLA_PER_SZEGMENS
        self.t_db = [0] * cfg.NTC_PER_SZEGMENS
        self.minta = [deque(maxlen=cfg.R_ABLAK) for _ in range(cfg.CELLA_PER_SZEGMENS)]


class Felugyelet:
    def __init__(self, naiv=False, korlatozas=True, n_fesz=None, n_hom=None, meresvesztes_ms=None):
        self.naiv = naiv
        self.korlatozas = korlatozas
        self.n_fesz = n_fesz or (1 if naiv else cfg.N_FESZ)
        self.n_hom = n_hom or (1 if naiv else cfg.N_HOM)
        self.meresvesztes_ms = meresvesztes_ms or cfg.MERESVESZTES_MS
        self.seg = [Szegmens() for _ in range(cfg.SZEGMENSEK)]
        self.aktiv = {}
        self.reteszelt = {}
        self.figyelmeztet = set()
        self.elindult = False
        self.start = None
        self.utolso_ell = None
        self.aram = {}
        self.i = 0.0
        self.u_pack = 0.0
        self.soc = None
        self.utolso_pack = None
        self.kesesek = deque(maxlen=2000)
        self.r_becsles = {}
        self.gyanus = set()

    def pack(self, adat, most):
        i = adat["i_A"]
        if self.aram and adat["tick"] < max(self.aram) - 10:
            self.aram.clear()
            self.soc = None
            self.utolso_pack = None
            for sz in self.seg:
                for m in sz.minta:
                    m.clear()
        self.aram[adat["tick"]] = i
        if len(self.aram) > 50:
            del self.aram[min(self.aram)]
        if self.soc is not None and self.utolso_pack is not None:
            dt = adat["t_sim"] - self.utolso_pack
            self.soc -= i * dt / 3600.0 / KAPACITAS_AH
        self.utolso_pack = adat["t_sim"]
        self.i = i
        self.u_pack = adat["u_V"]

    def seg_allapot(self, n, online, most):
        self.seg[n].online = online
        if not online and not self.naiv:
            self.aktiv[f"seg{n} offline (LWT)"] = most
            self._retesz(most)

    def meres(self, adat, most):
        n = adat["seg"]
        sz = self.seg[n]
        if self.start is None:
            self.start = most
        self.kesesek.append(most - adat["ts"])

        if sz.utolso_seq is not None and adat["seq"] > sz.utolso_seq + 1:
            sz.elveszett += adat["seq"] - sz.utolso_seq - 1
        sz.utolso_seq = adat["seq"]
        sz.kapott += 1
        sz.utolso_erk = most
        sz.online = True

        if (adat["u_V"], adat["t_C"]) == sz.utolso_adat:
            sz.azonos += 1
        else:
            sz.azonos = 0
        sz.utolso_adat = (adat["u_V"], adat["t_C"])
        sz.u = adat["u_V"]
        sz.t = adat["t_C"]

        hibak = {}
        for c, u in enumerate(sz.u):
            if not self.naiv and not (cfg.U_PLAUZIBILIS[0] <= u <= cfg.U_PLAUZIBILIS[1]):
                ok = "merohiba (szakadas?)"
            elif u < cfg.U_MIN:
                ok = "alulfeszultseg"
            elif u > cfg.U_MAX:
                ok = "tulfeszultseg"
            else:
                sz.u_db[c] = 0
                continue
            sz.u_db[c] += 1
            if sz.u_db[c] >= self.n_fesz:
                hibak[f"seg{n} cella{c} {ok}"] = most
        for k, t in enumerate(sz.t):
            if not self.naiv and not (cfg.T_PLAUZIBILIS[0] <= t <= cfg.T_PLAUZIBILIS[1]):
                ok = "NTC hiba"
            elif t > cfg.T_MAX:
                ok = "tulmelegedes"
            else:
                sz.t_db[k] = 0
                continue
            sz.t_db[k] += 1
            if sz.t_db[k] >= self.n_hom:
                hibak[f"seg{n} NTC{k} (cella{2 * k}) {ok}"] = most
        if not self.naiv and sz.azonos + 1 >= cfg.BEFAGYOTT_N:
            hibak[f"seg{n} befagyott meres"] = most

        for k in [k for k in self.aktiv if k.startswith(f"seg{n} ") and "offline" not in k and "meresvesztes" not in k]:
            if k not in hibak:
                del self.aktiv[k]
        for k in [k for k in self.aktiv if k.startswith(f"seg{n} ") and ("offline" in k or "meresvesztes" in k)]:
            del self.aktiv[k]
        self.aktiv.update({k: v for k, v in hibak.items() if k not in self.aktiv})

        i = self.aram.get(adat["tick"])
        if i is not None:
            for c, u in enumerate(sz.u):
                sz.minta[c].append((i, u))
        if self.soc is None and i is not None:
            atlag = sum(sz.u) / len(sz.u)
            self.soc = soc_feszbol(atlag + i * R_NEVLEGES)
        if hibak:
            self._retesz(most)

    def _retesz(self, most):
        if self.elindult:
            for k, v in self.aktiv.items():
                self.reteszelt.setdefault(k, v)

    def ellenoriz(self, most):
        dt = 0.0 if self.utolso_ell is None else most - self.utolso_ell
        self.utolso_ell = most
        self.figyelmeztet = set()
        mind_friss = True
        for n, sz in enumerate(self.seg):
            if sz.utolso_erk is None:
                mind_friss = False
                continue
            kor = (most - sz.utolso_erk) * 1000.0
            if kor <= cfg.ELAVULT_MS:
                sz.friss_ido += dt
            else:
                mind_friss = False
            if self.naiv:
                continue
            if kor > self.meresvesztes_ms:
                kulcs = f"seg{n} meresvesztes"
                if kulcs not in self.aktiv:
                    self.aktiv[kulcs] = most
                    self._retesz(most)
            elif kor > cfg.ELAVULT_MS:
                self.figyelmeztet.add(f"seg{n} elavult adat ({kor:.0f} ms)")
        if not self.elindult and mind_friss and not self.aktiv:
            self.elindult = True
        for c in self.gyanus:
            self.figyelmeztet.add(f"{c} belso ellenallasa magas")

    def r_szamol(self):
        becsles = {}
        for n, sz in enumerate(self.seg):
            for c, minta in enumerate(sz.minta):
                if len(minta) < cfg.R_ABLAK // 2:
                    continue
                im = sum(x[0] for x in minta) / len(minta)
                um = sum(x[1] for x in minta) / len(minta)
                var = sum((x[0] - im) ** 2 for x in minta)
                if var / len(minta) < 100.0:
                    continue
                cov = sum((x[0] - im) * (x[1] - um) for x in minta)
                becsles[(n, c)] = -cov / var
        self.r_becsles = becsles
        if len(becsles) > 10:
            med = median(becsles.values())
            self.gyanus = {f"seg{n} cella{c}" for (n, c), r in becsles.items() if r > cfg.R_SZORZO * med}
        return becsles

    def p_limit(self):
        if not self.korlatozas:
            return cfg.P_MAX_KW
        limit = cfg.P_MAX_KW
        tl, th = cfg.T_PLAUZIBILIS
        ul, uh = cfg.U_PLAUZIBILIS
        t_max = max((t for sz in self.seg for t in sz.t if tl <= t <= th), default=25.0)
        if t_max > cfg.T_KORLATOZAS:
            arany = min((t_max - cfg.T_KORLATOZAS) / (cfg.T_MAX - 2 - cfg.T_KORLATOZAS), 1.0)
            limit = min(limit, cfg.P_MAX_KW - arany * (cfg.P_MAX_KW - cfg.P_MIN_KW))
        u_min = min((u for sz in self.seg for u in sz.u if ul <= u <= uh), default=4.0)
        if u_min < cfg.U_KORLATOZAS:
            arany = min((cfg.U_KORLATOZAS - u_min) / 0.2, 1.0)
            limit = min(limit, cfg.P_MAX_KW - arany * (cfg.P_MAX_KW - cfg.P_MIN_KW))
        return round(limit, 1)

    def nyugta(self):
        if not self.aktiv:
            self.reteszelt.clear()
            return True
        return False

    def dontes(self, most):
        if not self.elindult:
            allapot, sdc = "VARAKOZAS", False
        elif self.reteszelt or self.aktiv:
            allapot, sdc = "HIBA", False
        else:
            sdc = True
            allapot = "KORLATOZAS" if self.p_limit() < cfg.P_MAX_KW else "OK"
        return {
            "ts": most,
            "allapot": allapot,
            "sdc_zart": sdc,
            "p_limit_kW": self.p_limit() if sdc else 0.0,
            "okok": sorted(self.reteszelt or self.aktiv),
            "figyelmeztetesek": sorted(self.figyelmeztet),
        }

    def osszegzes(self, most):
        u = [x for sz in self.seg for x in sz.u]
        t = [x for sz in self.seg for x in sz.t]
        kes = sorted(self.kesesek)
        futas = max(most - self.start, 1e-9) if self.start else 1e-9
        return {
            "ts": most,
            "u_cellak": [sz.u for sz in self.seg],
            "t_ntc": [sz.t for sz in self.seg],
            "u_min": min(u) if u else None,
            "u_max": max(u) if u else None,
            "t_max": max(t) if t else None,
            "i_A": self.i,
            "u_pack_V": self.u_pack,
            "soc": round(self.soc, 4) if self.soc is not None else None,
            "rendelkezesre_allas": [round(min(sz.friss_ido / futas, 1.0), 4) for sz in self.seg],
            "csomagvesztes": [round(sz.elveszett / max(sz.kapott + sz.elveszett, 1), 4) for sz in self.seg],
            "online": [sz.online for sz in self.seg],
            "keses_ms": {
                "p50": round(kes[len(kes) // 2] * 1000, 2) if kes else None,
                "p99": round(kes[int(len(kes) * 0.99)] * 1000, 2) if kes else None,
                "max": round(kes[-1] * 1000, 2) if kes else None,
            },
            "gyanus_cellak": sorted(self.gyanus),
        }
