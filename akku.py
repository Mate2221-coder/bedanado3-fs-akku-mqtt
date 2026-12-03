import math
import random

import config as cfg

OCV = [(0.00, 3.00), (0.05, 3.30), (0.10, 3.45), (0.20, 3.56), (0.30, 3.63), (0.40, 3.69),
       (0.50, 3.75), (0.60, 3.82), (0.70, 3.91), (0.80, 4.00), (0.90, 4.09), (1.00, 4.18)]

KAPACITAS_AH = 21.0
R_NEVLEGES = 0.0025
HOKAPACITAS = 350.0
TAU_NTC = 0.3
SZIGMA_U = 0.0008
SZIGMA_T = 0.5
SZIGMA_I = 0.3
P_TERMIKUS_HIBA = 1500.0


def ocv(soc):
    soc = min(max(soc, 0.0), 1.0)
    for (s1, u1), (s2, u2) in zip(OCV, OCV[1:]):
        if soc <= s2:
            return u1 + (u2 - u1) * (soc - s1) / (s2 - s1)
    return OCV[-1][1]


def soc_feszbol(u):
    if u <= OCV[0][1]:
        return 0.0
    for (s1, u1), (s2, u2) in zip(OCV, OCV[1:]):
        if u <= u2:
            return s1 + (s2 - s1) * (u - u1) / (u2 - u1)
    return 1.0


def menetprofil(t):
    i = (38 + 50 * math.sin(2 * math.pi * t / 9.0)
         + 35 * math.sin(2 * math.pi * t / 3.1 + 1.0)
         + 20 * math.sin(2 * math.pi * t / 23.0))
    return min(max(i, -40.0), 170.0)


class Cella:
    def __init__(self, kap_ah, r, soc, t):
        self.kap_ah = kap_ah
        self.r = r
        self.soc = soc
        self.t = t
        self.p_hiba = 0.0

    def u(self, i):
        return ocv(self.soc) - i * self.r

    def lepes(self, i, dt, t_korny, h):
        self.soc -= i * dt / 3600.0 / self.kap_ah
        hoaram = i * i * self.r + self.p_hiba - h * (self.t - t_korny)
        self.t += hoaram * dt / HOKAPACITAS


class Akku:
    def __init__(self, seed=None, t_korny=25.0, hutes=0.7, soc=0.95, gyenge=None):
        self.rnd = random.Random(seed)
        self.t_korny = t_korny
        self.hutes = hutes
        self.cellak = []
        for _ in range(cfg.SZEGMENSEK):
            seg = []
            for _ in range(cfg.CELLA_PER_SZEGMENS):
                kap = KAPACITAS_AH * self.rnd.gauss(1.0, 0.01)
                r = R_NEVLEGES * self.rnd.gauss(1.0, 0.05)
                seg.append(Cella(kap, r, soc, t_korny))
            self.cellak.append(seg)
        if gyenge:
            s, c = gyenge
            self.cellak[s][c].r *= 2.0
            self.cellak[s][c].kap_ah *= 0.9
        self.r_max = max(c.r for seg in self.cellak for c in seg)
        self.ntc = [[seg[2 * k].t for k in range(cfg.NTC_PER_SZEGMENS)] for seg in self.cellak]
        self.t_sim = 0.0
        self.i = 0.0
        self.p_limit_kw = cfg.P_MAX_KW
        self.hv = True
        self.szakadas = {}
        self.befagyott = {}
        self.utolso = {}

    def pack_fesz(self, i=None):
        if i is None:
            i = self.i
        return sum(c.u(i) for seg in self.cellak for c in seg)

    def lepes(self, dt):
        self.t_sim += dt
        i = menetprofil(self.t_sim)
        if not self.hv:
            i = 0.0
        else:
            u_ocv = self.pack_fesz(0.0)
            i_max = self.p_limit_kw * 1000.0 / max(u_ocv, 1.0)
            ocv_max = max(ocv(c.soc) for seg in self.cellak for c in seg)
            i_regen = max(0.0, (cfg.U_MAX - 0.03 - ocv_max) / self.r_max)
            i = min(max(i, -i_regen), i_max)
        self.i = i
        for seg in self.cellak:
            for c in seg:
                c.lepes(i, dt, self.t_korny, self.hutes)
        a = 1.0 - math.exp(-dt / TAU_NTC)
        for s, seg in enumerate(self.cellak):
            for k in range(cfg.NTC_PER_SZEGMENS):
                self.ntc[s][k] += a * (seg[2 * k].t - self.ntc[s][k])

    def meres(self, s):
        if s in self.befagyott and s in self.utolso:
            return self.utolso[s]
        u = []
        for c, cella in enumerate(self.cellak[s]):
            ertek = cella.u(self.i) + self.rnd.gauss(0, SZIGMA_U)
            if self.szakadas.get(s) == c:
                ertek = self.rnd.gauss(0, SZIGMA_U)
            u.append(round(min(max(ertek, 0.0), 5.0), 4))
        t = [round(min(max(x + self.rnd.gauss(0, SZIGMA_T), -40.0), 125.0), 1) for x in self.ntc[s]]
        self.utolso[s] = (u, t)
        return u, t

    def aram_meres(self):
        return round(self.i + self.rnd.gauss(0, SZIGMA_I), 2)

    def max_hom(self):
        return max(c.t for seg in self.cellak for c in seg)

    def visszaallit(self):
        self.szakadas.clear()
        self.befagyott.clear()
        for s, seg in enumerate(self.cellak):
            for c in seg:
                if c.p_hiba:
                    c.p_hiba = 0.0
                    c.t = self.t_korny
            for k in range(cfg.NTC_PER_SZEGMENS):
                self.ntc[s][k] = seg[2 * k].t
