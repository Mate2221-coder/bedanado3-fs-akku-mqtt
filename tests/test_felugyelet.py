import config as cfg
from felugyelet import Felugyelet

U_JO = [3.8] * cfg.CELLA_PER_SZEGMENS
T_JO = [30.0] * cfg.NTC_PER_SZEGMENS


class Futtato:
    def __init__(self, **kw):
        self.f = Felugyelet(**kw)
        self.t = 0.0
        self.seq = 0

    def kor(self, u=None, t=None, kihagy=()):
        self.seq += 1
        self.t += 0.1
        for n in range(cfg.SZEGMENSEK):
            if n in kihagy:
                continue
            uu = list(u[n] if isinstance(u, dict) and n in u else U_JO)
            tt = list(t[n] if isinstance(t, dict) and n in t else T_JO)
            uu[0] += self.seq * 1e-4
            self.f.meres({"seg": n, "seq": self.seq, "tick": self.seq, "ts": self.t, "u_V": uu, "t_C": tt}, self.t)
        self.f.ellenoriz(self.t)
        return self.f.dontes(self.t)


def forro(ertek, k=3):
    t = list(T_JO)
    t[k] = ertek
    return {2: t}


def test_normal_mukodes_ok():
    r = Futtato()
    for _ in range(5):
        d = r.kor()
    assert d["allapot"] == "OK"
    assert d["sdc_zart"]
    assert d["p_limit_kW"] == cfg.P_MAX_KW


def test_indulaskor_varakozik():
    r = Futtato()
    d = r.f.dontes(0.0)
    assert d["allapot"] == "VARAKOZAS"
    assert not d["sdc_zart"]


def test_tulmelegedes_csak_megerositessel():
    r = Futtato()
    r.kor()
    for _ in range(cfg.N_HOM - 1):
        d = r.kor(t=forro(61.0))
    assert d["sdc_zart"]
    d = r.kor(t=forro(61.0))
    assert not d["sdc_zart"]
    assert any("seg2 NTC3" in o and "tulmelegedes" in o for o in d["okok"])


def test_egy_zajos_minta_nem_old_le():
    r = Futtato()
    r.kor()
    r.kor(t=forro(60.4))
    d = r.kor()
    assert d["sdc_zart"]


def test_retesz_es_nyugta():
    r = Futtato()
    r.kor()
    for _ in range(cfg.N_HOM):
        r.kor(t=forro(61.0))
    assert not r.f.nyugta()
    d = r.kor()
    assert d["allapot"] == "HIBA"
    assert r.f.nyugta()
    assert r.kor()["allapot"] == "OK"


def test_szakadt_merovezetek():
    r = Futtato()
    r.kor()
    u = list(U_JO)
    u[7] = 0.0
    for _ in range(cfg.N_FESZ):
        d = r.kor(u={1: u})
    assert not d["sdc_zart"]
    assert any("seg1 cella7 merohiba" in o for o in d["okok"])


def test_ntc_szakadas_plauzibilitas():
    r = Futtato()
    r.kor()
    for _ in range(cfg.N_HOM):
        d = r.kor(t=forro(-40.0, k=5))
    assert not d["sdc_zart"]
    assert any("seg2 NTC5" in o and "NTC hiba" in o for o in d["okok"])

    n = Futtato(naiv=True)
    n.kor()
    for _ in range(cfg.N_HOM):
        d = n.kor(t=forro(-40.0, k=5))
    assert d["sdc_zart"]


def test_szimulator_ujraindulas_utan_is_van_aram():
    f = Felugyelet()
    for t in range(1000, 1100):
        f.pack({"tick": t, "i_A": 50.0, "u_V": 500.0, "t_sim": t / 10}, t / 10)
    for t in range(1, 30):
        f.pack({"tick": t, "i_A": 50.0, "u_V": 500.0, "t_sim": t / 10}, 200 + t / 10)
    assert 29 in f.aram
    assert max(f.aram) == 29


def test_naiv_rossz_okot_mond_szakadasra():
    r = Futtato(naiv=True)
    r.kor()
    u = list(U_JO)
    u[7] = 0.0
    d = r.kor(u={1: u})
    assert not d["sdc_zart"]
    assert any("alulfeszultseg" in o for o in d["okok"])


def test_elavult_adat_figyelmeztet_majd_lekapcsol():
    r = Futtato()
    r.kor()
    for _ in range(3):
        r.kor(kihagy=(4,))
    r.t += 0.05
    r.f.ellenoriz(r.t)
    d = r.f.dontes(r.t)
    assert d["sdc_zart"]
    assert any("seg4 elavult" in x for x in d["figyelmeztetesek"])
    for _ in range(3):
        d = r.kor(kihagy=(4,))
    assert not d["sdc_zart"]
    assert "seg4 meresvesztes" in d["okok"]


def test_naiv_nem_veszi_eszre_a_kiesest():
    r = Futtato(naiv=True)
    r.kor()
    for _ in range(20):
        d = r.kor(kihagy=(4,))
    assert d["sdc_zart"]


def test_lwt_offline_azonnal():
    r = Futtato()
    r.kor()
    r.f.seg_allapot(3, False, r.t)
    d = r.f.dontes(r.t)
    assert not d["sdc_zart"]
    assert "seg3 offline (LWT)" in d["okok"]


def test_befagyott_meres():
    r = Futtato()
    r.kor()
    for _ in range(cfg.BEFAGYOTT_N):
        r.seq += 1
        r.t += 0.1
        for n in range(cfg.SZEGMENSEK):
            r.f.meres({"seg": n, "seq": r.seq, "tick": r.seq, "ts": r.t, "u_V": U_JO, "t_C": T_JO}, r.t)
    assert any("befagyott" in k for k in r.f.aktiv)


def test_csomagvesztes_szamolas():
    r = Futtato()
    r.kor()
    r.seq += 3
    r.kor()
    assert r.f.osszegzes(r.t)["csomagvesztes"][0] > 0


def test_teljesitmeny_korlatozas():
    r = Futtato()
    r.kor()
    r.kor(t=forro(54.0))
    assert abs(r.f.p_limit() - 50.0) < 0.1
    r.kor(t=forro(59.0))
    assert r.f.p_limit() == cfg.P_MIN_KW


def test_korlatozas_nem_figyel_hibas_ertekre():
    r = Futtato()
    r.kor()
    u = list(U_JO)
    u[2] = 0.0
    r.kor(u={0: u})
    assert r.f.p_limit() == cfg.P_MAX_KW
