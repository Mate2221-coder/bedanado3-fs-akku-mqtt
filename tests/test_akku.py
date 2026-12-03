import math

import config as cfg
from akku import Akku, Cella, ocv, soc_feszbol, TAU_NTC


def test_ocv_monoton_es_inverz():
    elozo = 0
    for i in range(101):
        u = ocv(i / 100)
        assert u >= elozo
        elozo = u
        assert abs(soc_feszbol(u) - i / 100) < 1e-6


def test_kisutes_csokkenti_a_soc_ot():
    c = Cella(21.0, 0.0025, 0.9, 25.0)
    c.lepes(21.0, 360, 25.0, 0.7)
    assert abs(c.soc - 0.8) < 1e-9


def test_belso_ellenallas_esese():
    c = Cella(21.0, 0.003, 0.5, 25.0)
    assert abs((c.u(0) - c.u(100)) - 0.3) < 1e-9


def test_melegszik_aram_hatasara():
    c = Cella(21.0, 0.003, 0.5, 25.0)
    for _ in range(600):
        c.lepes(100.0, 0.1, 25.0, 0.7)
    assert c.t > 25.5


def test_visszataplalas_nem_lepi_at_a_maximumot():
    a = Akku(seed=3, soc=0.97)
    for _ in range(2000):
        a.lepes(0.1)
        for seg in a.cellak:
            for c in seg:
                assert c.u(a.i) < cfg.U_MAX


def test_ntc_kesik():
    a = Akku(seed=1)
    cella = a.cellak[0][0]
    cella.t = 50.0
    a.hv = False
    a.lepes(TAU_NTC)
    elvart = 25.0 + (cella.t - 25.0) * (1 - math.exp(-1))
    assert abs(a.ntc[0][0] - elvart) < 0.5


def test_szakadas_nullat_mer():
    a = Akku(seed=1)
    a.szakadas[1] = 5
    u, _ = a.meres(1)
    assert u[5] < 0.01
    assert u[4] > 3.0


def test_teljesitmenykorlat_betartva():
    a = Akku(seed=1)
    a.p_limit_kw = 20.0
    for _ in range(300):
        a.lepes(0.1)
        assert a.i * a.pack_fesz(0.0) / 1000 <= 20.0 + 1e-6
