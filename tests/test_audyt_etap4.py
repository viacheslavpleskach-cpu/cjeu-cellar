"""Аудит «Судова практика у документах ВРП», етап 4 (20.12.2026): № 26, 28, 29, 31, 32, 33, 34 у cjeu-cellar.

Критерії закриття — рецензія раунду 2 (розд. 2). Усі тести офлайн: мережу, час і сон підмінено.
Автор: В'ячеслав Плескач
Запуск: python3 -m unittest discover -s tests -v
"""
import contextlib
import csv
import gzip
import hashlib
import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import types
import unittest
import urllib.error
from unittest.mock import patch

KORIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KORIN)
sys.path.insert(0, os.path.join(KORIN, "cellar"))
import cjeu  # noqa: E402
import judex  # noqa: E402
import punkty  # noqa: E402
import zbir  # noqa: E402


def eurlex_old(*abz, di=""):
    t = '<html><body><a name="MO"></a>' + "".join(f"<p>{x}</p>" for x in abz)
    if di:
        t += f'<a name="DI"></a><p>{di}</p>'
    return (t + "</body></html>").encode()


# ---------- № 26: розбивка тексту CELLAR ----------
class Rozbir26(unittest.TestCase):
    def test_propusk_nomera_ne_zlyvaietsia_z_p1(self):
        r = punkty.rozbyty(eurlex_old("1 First.", "3 Third.", "4 Fourth."))
        self.assertFalse(any("Fourth." in x["tekst"] and x["n"] == 1 for x in r["punkty"]), r)
        self.assertEqual([x["n"] for x in r["punkty"]], [1, 3, 4])
        self.assertEqual(r["rozbir"], "propusk")
        self.assertEqual(r["propusky"], [2])
        self.assertFalse(r["vytiah"], "пропуск без позначки «…» — не витяг")

    def test_vytiah_z_trykrapkoiu(self):
        r = punkty.rozbyty(eurlex_old("1 First.", "2 Second.", "…", "5 Fifth.", "6 Sixth."))
        self.assertEqual([x["n"] for x in r["punkty"]], [1, 2, 5, 6])
        self.assertEqual(r["rozbir"], "vytiah")
        self.assertTrue(r["vytiah"])

    def test_chuzhyi_nomer_u_tsytati_lyshaietsia_tekstom(self):
        r = punkty.rozbyty(eurlex_old("1 First.", "2 The rule provides:", "12. Member States shall act.", "3 Third."))
        self.assertEqual([x["n"] for x in r["punkty"]], [1, 2, 3])
        self.assertIn("Member States shall act.", r["punkty"][1]["tekst"])
        self.assertEqual(r["rozbir"], "ok")

    def test_reziume_bez_punktiv(self):
        r = punkty.rozbyty(b"<html><body><p>Summary of the judgment only.</p>" + b"x" * 10 + b"</body></html>")
        self.assertEqual(r["format"], "lyshe-reziume")
        self.assertEqual(r["rozbir"], "nema")

    def test_povtor_nomera_xhtml(self):
        t = ('<html><body><table><tr><td><p class="coj-count" id="point1">1</p></td><td><p>One.</p></td></tr>'
             '<tr><td><p class="coj-count" id="point2">2</p></td><td><p>Two.</p></td></tr>'
             '<tr><td><p class="coj-count" id="point2">2</p></td><td><p>Again.</p></td></tr></table></body></html>')
        r = punkty.rozbyty(t.encode())
        self.assertEqual(r["rozbir"], "povtor")
        self.assertEqual(r["povtory"], [2])

    def test_rezoliutyvna_ponad_6000_bez_obrizannia(self):
        di = "On those grounds, the Court hereby: " + "declares " * 800
        r = punkty.rozbyty(eurlex_old("1 First.", "2 Second.", di=di))
        self.assertGreater(len(di), 6000)
        self.assertEqual(len(r["rezoliutyvna"]), len(di.strip()))
        x = ('<html><body><table><tr><td><p class="coj-count" id="point1">1</p></td><td><p>One.</p></td></tr></table>'
             f'<p>{di}</p><p>[Signatures]</p></body></html>')
        self.assertGreater(len(punkty.rozbyty(x.encode())["rezoliutyvna"]), 6001)

    def test_reziume_legacy_ne_punkty_rishennia(self):
        # замір 20.12.2026: у 1 207 документах «legacy» пункти резюме стояли в індексі як пп. 1, 2, 3… рішення
        t = ('<html><body><p class="S40Titre">Summary of the Judgment</p>'
             '<p class="S01PointAltN"><a name="point1">1</a>. Summary proposition.</p>'
             '<p class="C19Centre">JUDGMENT OF THE COURT</p><p class="C75Debutdesmotifs">Judgment</p>'
             '<p class="C01PointnumeroteAltN"><a name="point1">1</a> By decision of the Commission.</p>'
             '<p class="C04Titre1">Legal framework</p>'
             '<p class="C01PointnumeroteAltN"><a name="point2">2</a> The applicant.</p></body></html>')
        r = punkty.rozbyty(t.encode())
        self.assertEqual([x["n"] for x in r["punkty"]], [1, 2])
        self.assertIn("By decision", r["punkty"][0]["tekst"])
        self.assertEqual(r["rozbir"], "ok")

    def test_vytiah_za_metadanymy(self):
        r = {"rozbir": "propusk", "propusky": [2], "punkty": [{"n": 1}, {"n": 3}]}
        self.assertEqual(zbir.stan_rozboru(r, ["JUDG_EXTRACT"]), "vytiah")
        self.assertEqual(zbir.stan_rozboru(r, ["JUDG"]), "propusk")

    def test_kliient_poperedzhaie_pro_propusk(self):
        r = {"tekst_stan": "ok", "k_punktiv": 3, "tekst_mova": "eng", "vytiah": 0, "rozbir": "propusk", "propusky": "2"}
        s = cjeu.stan_tekstu(r)
        self.assertIn("пропущено", s)
        self.assertIn("EUR-Lex", s)


# ---------- синтетичні індекси ----------
SKHEMA_META = """
CREATE TABLE rishennia(celex TEXT PRIMARY KEY, ecli TEXT, sprava TEXT, sud TEXT, data TEXT, sklad TEXT,
  provadzhennia TEXT, dopovidach TEXT, gen_advokat TEXT, derzhava TEXT, mova_provadzhennia TEXT, rubryky TEXT,
  nazva TEXT, storony TEXT, kliuchovi_slova TEXT, nazva_mova TEXT, tekst_mova TEXT, tekst_format TEXT,
  tekst_stan TEXT, vytiah INTEGER, k_punktiv INTEGER, rezoliutyvna TEXT, zmineno TEXT, vyd TEXT, spravy TEXT);
CREATE TABLE posylannia(z TEXT, na TEXT);
CREATE VIRTUAL TABLE rishennia_fts USING fts5(celex UNINDEXED, nazva, storony, kliuchovi_slova, rubryky,
  tokenize='unicode61 remove_diacritics 2');
"""
RIADKY = [
    ("62019CJ0791", "ECLI:EU:C:2021:596", "C-791/19", "Суд", "2021-07-15", "CHAMB_GD_C", "ACTION_FAIL_OBLIG",
     "Prechal", "Tanchev", "POL", "POL", "", "Judgment", "European Commission v Republic of Poland.", "", "eng", "eng",
     "xhtml", "ok", 0, 2, "On those grounds …", "", "JUDG", "|C-791/19|"),
    ("62003CJ0042", "ECLI:EU:C:2004:123", "C-42/03", "Суд", "2004-05-06", "CHAMB_02_C", "ACTION_FAIL_OBLIG",
     "Puissochet", "", "ITA", "ITA", "", "Judgment", "Commission v Italy.", "", "eng", "", "", "nema", 0, 0, "", "",
     "JUDG", "|C-42/03|"),
]


def sintetychnyi_indeks(teka, povnyi=False):
    meta = sqlite3.connect(os.path.join(teka, ("cjeu-meta.sqlite" if povnyi else "cellar-meta.sqlite")))
    meta.executescript(SKHEMA_META)
    meta.executemany("INSERT INTO rishennia VALUES (" + ",".join("?" * 25) + ")", RIADKY)
    for r in RIADKY:
        meta.execute("INSERT INTO rishennia_fts VALUES (?,?,?,?,?)", (r[0], r[12], r[13], r[14], r[11]))
    if povnyi:
        meta.executescript("""
        CREATE TABLE iuropa(celex TEXT PRIMARY KEY, decision_id TEXT, kliuch TEXT, palata TEXT, k_suddiv INTEGER,
          suddi TEXT, dopovidach TEXT, gen_advokat TEXT, protsedury TEXT, preiudytsiine INTEGER, priamyi INTEGER,
          apeliatsiia INTEGER, nazva_provadzhennia TEXT, dopovidach_rozbizhnist INTEGER DEFAULT 0, kandydativ INTEGER);
        CREATE TABLE rezultaty(celex TEXT, nomer INTEGER, protsedura TEXT, rezultat TEXT);
        CREATE TABLE tezy(celex TEXT, teza TEXT);
        CREATE TABLE kliuchovi_i(celex TEXT, slovo TEXT);
        CREATE TABLE zapyty(celex TEXT, nomer INTEGER, nats_sud TEXT, derzhava TEXT, data_zapytu TEXT, data_otrymannia TEXT);
        CREATE VIRTUAL TABLE iuropa_fts USING fts5(celex UNINDEXED, tezy, kliuchovi, nazva_provadzhennia);
        """)
        meta.execute("INSERT INTO iuropa VALUES ('62003CJ0042','D1','celex','Second Chamber',5,'A; B','Timmermans',"
                     "'',NULL,0,1,0,'Commission v Italy',1,2)")
        meta.execute("INSERT INTO iuropa VALUES ('62019CJ0791','D2','ecli','Grand Chamber',15,'X','Prechal','Tanchev',"
                     "NULL,0,1,0,'Commission v Poland',0,1)")
    meta.commit()
    meta.close()
    db = sqlite3.connect(os.path.join(teka, ("cjeu-punkty-C.sqlite" if povnyi else "cellar-punkty-C.sqlite")))
    db.executescript("""
    CREATE TABLE punkty(celex TEXT, n INTEGER, rozdil TEXT, tekst TEXT);
    CREATE VIRTUAL TABLE punkty_fts USING fts5(tekst, content='punkty', content_rowid='rowid',
      tokenize='unicode61 remove_diacritics 2');
    """)
    for c, n, t in [("62019CJ0791", 1, "By its application, the Commission claims …"),
                    ("62019CJ0791", 134, "that such a disciplinary regime for judges include rules")]:
        cur = db.execute("INSERT INTO punkty VALUES (?,?,?,?)", (c, n, "", t))
        db.execute("INSERT INTO punkty_fts(rowid, tekst) VALUES (?, ?)", (cur.lastrowid, t))
    db.commit()
    db.close()
    json.dump({"zibrano": "2026-12-20T00:00:00Z", "ostannia_data_rishennia": "2026-12-17", "fajly": {},
               **({"iuropa_rishen": 2, "dzherelo": "CELLAR + IUROPA (CC BY-NC-SA 4.0)"} if povnyi else {})},
              open(os.path.join(teka, "meta.json"), "w"))


def argumenty(**kw):
    return types.SimpleNamespace(**{"sud": None, "vid": None, "do": None, "sklad": None, "provadzhennia": None,
                                    "derzhava": None, "dopovidach": None, "gen_advokat": None, "rubryka": None,
                                    "storona": None, "vytiah": False, "tekst": None, "slova": None, "rezultat": None,
                                    "haluz": None, "znachennia": None, "sort": "vidpovidnist", "limit": 30,
                                    "vyvid": None, **kw})


class ZIndeksom(unittest.TestCase):
    povnyi = False

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.stare = (cjeu.KESH, cjeu.REZHYM, cjeu.FAILY, cjeu.onovyty, cjeu.potribni_punkty, list(cjeu.KOLONKY))
        cjeu.KESH, cjeu.REZHYM = self.tmp, ("povnyi" if self.povnyi else "cellar")
        cjeu.FAILY = cjeu.FAILY_POVNYI if self.povnyi else cjeu.FAILY_CELLAR
        sintetychnyi_indeks(self.tmp, self.povnyi)
        cjeu.onovyty = lambda *a, **k: cjeu.lok_meta()
        cjeu.potribni_punkty = lambda sudy: None

    def tearDown(self):
        (cjeu.KESH, cjeu.REZHYM, cjeu.FAILY, cjeu.onovyty, cjeu.potribni_punkty, kol) = self.stare
        cjeu.KOLONKY[:] = kol
        shutil.rmtree(self.tmp, ignore_errors=True)

    def vykonaty(self, f, **kw):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            f(argumenty(**kw))
        return out.getvalue(), err.getvalue()


# ---------- № 28: зв'язок IUROPA і конфлікт доповідачів у всіх форматах ----------
class Konflikt28(ZIndeksom):
    povnyi = True

    def test_kartka_bez_ecli(self):
        v, _ = self.vykonaty(cjeu.k_kartka, ident="C-42/03")
        self.assertIn("ECLI не збігся", v)
        self.assertIn("записів IUROPA на цей CELEX: 2", v)
        self.assertIn("різний", v)

    def test_konsol(self):
        v, _ = self.vykonaty(cjeu.k_poshuk, sud="C")
        blok = v.split("C-42/03", 1)[1]
        self.assertIn("суддя-доповідач CELLAR / IUROPA різний", blok)

    def test_tsv_i_xlsx(self):
        tsv = os.path.join(self.tmp, "r.tsv")
        self.vykonaty(cjeu.k_poshuk, sud="C", vyvid=tsv)
        rows = {r["sprava"]: r for r in csv.DictReader(open(tsv, encoding="utf-8"), delimiter="\t")}
        self.assertIn("різний", rows["C-42/03"]["konflikt"])
        self.assertIn("CELEX", rows["C-42/03"]["zviazok_iuropa"])
        self.assertEqual(rows["C-791/19"]["konflikt"], "")
        self.assertIn("IUROPA", rows["C-42/03"]["dani"])
        xlsx = os.path.join(self.tmp, "r.xlsx")
        try:
            import openpyxl
        except ImportError:
            self.skipTest("немає openpyxl")
        self.vykonaty(cjeu.k_poshuk, sud="C", vyvid=xlsx)
        ws = openpyxl.load_workbook(xlsx)["Суд ЄС"]
        shapka = [c.value for c in ws[1]]
        dani = {r[shapka.index("sprava")]: r for r in ws.iter_rows(min_row=2, values_only=True)}
        self.assertIn("різний", dani["C-42/03"][shapka.index("konflikt")])
        dz = openpyxl.load_workbook(xlsx)["Джерело"]
        self.assertIn("IUROPA", " ".join(str(c.value) for row in dz.iter_rows() for c in row))


# ---------- № 34: нуль збігів — розширення запиту й «текстів немає» проти «збігів немає» ----------
class Nul34(ZIndeksom):
    def test_nul_z_rozshyrenniam(self):
        v, e = self.vykonaty(cjeu.k_poshuk, sud="C", tekst='"disciplinary regimes for judge"')
        self.assertIn("Знайдено рішень: 0", v)
        self.assertIn("тексти за пунктами є", e)
        self.assertRegex(e, r"розширення.*disciplin.*: [1-9]")

    def test_tekstiv_nemaie(self):
        _, e = self.vykonaty(cjeu.k_poshuk, sud="C", derzhava="ITA", tekst="anything")
        self.assertIn("текстів за пунктами у вибірці немає", e)


# ---------- № 29: зникла група переліку, змінені тексти, звірка EUR-Lex ----------
class Perelik29(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.f = os.path.join(self.tmp, "perelik.jsonl.gz")
        z = {k: [] for k in zbir.SPYSKY}
        stari = [dict(z, celex=c, ecli="", data="2024-03-01", zmineno="", nazva_en="x", nazva_fr="") for c in
                 ("62024CJ0001", "62024CJ0002", "62024TJ0001")]
        with gzip.open(self.f, "wt", encoding="utf-8") as f:
            for r in stari:
                f.write(json.dumps(r) + "\n")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def sparql(self, q):
        if "COUNT" in q:
            return [{"sud": "TJ", "n": "1"}] if '"62024' in q else []
        if "6" + "2024TJ" in q and "dovidnyk" not in q:
            return [{"celex": "62024TJ0001", "ecli": "", "data": "2024-03-01", "zmineno": "", "nazva_en": "x",
                     "nazva_fr": "", **{k: "" for k in zbir.SPYSKY}}]
        return []

    def test_znykla_grupa_zberihaietsia_z_poznachkoiu(self):
        a = types.SimpleNamespace(vyhid=self.f, z_roku=2024)
        with patch.object(zbir, "sparql", self.sparql), patch.object(zbir.dt, "date", wraps=zbir.dt.date) as d, \
                contextlib.redirect_stdout(io.StringIO()):
            d.today.return_value = zbir.dt.date(2024, 12, 20)
            zbir.cmd_perelik(a)
        rr = {r["celex"]: r for r in zbir.chytaty_perelik(self.f)}
        self.assertEqual(set(rr), {"62024CJ0001", "62024CJ0002", "62024TJ0001"})
        self.assertTrue(rr["62024CJ0001"].get("zbereheno"), "зникла група CJ 2024 — запис позначено")
        self.assertFalse(rr["62024TJ0001"].get("zbereheno"))

    def test_zminenyi_tekst_perezavantazhuietsia(self):
        z = {"celex": "62020CJ0001", "formaty_en": ["xhtml", "xml"], "formaty_fr": [], "zmineno": "2026-12-18T10:00:00"}
        zh = {"62020CJ0001": {"stan": "ok", "mova": "eng", "sproba": "2026-12-14", "plan": zbir.PLAN_VERSIIA}}
        self.assertTrue(zbir.potribno(z, zh))
        zh["62020CJ0001"]["tekst_zmineno"] = "2026-12-18T10:00:00"
        self.assertFalse(zbir.potribno(z, zh))


class Teksty29(unittest.TestCase):
    """_teksty_tsykl: змінений у CELLAR документ із наявним англійським текстом справді запитується знову (у збірці
    20.12.2026 13:30 цикл обривався на «текст цією мовою вже є» — 182 документи «опрацьовано» без запиту)."""

    def test_zminenyi_dokument_zapytuietsia(self):
        tmp = tempfile.mkdtemp()
        try:
            z = {"celex": "62020CJ0001", "formaty_en": ["xhtml", "xml"], "formaty_fr": [], "zmineno": "2026-12-18T10:00:00",
                 "data": "2020-01-01"}
            zh = {"62020CJ0001": {"stan": "ok", "mova": "eng", "sproba": "2026-12-14", "plan": zbir.PLAN_VERSIIA,
                                  "f": "", "format": "xhtml", "k": 1}}
            novyi = ('<html><body><table><tr><td><p class="coj-count" id="point1">1</p></td><td><p>New text.</p>'
                     '</td></tr></table></body></html>').encode() + b" " * 2000
            zapyty = []
            with patch.object(zbir, "zapyt", lambda url, **kw: zapyty.append(url) or novyi), \
                    contextlib.redirect_stdout(io.StringIO()):
                zbir._teksty_tsykl(types.SimpleNamespace(kesh=tmp), [z], zh, 1e18, "2026-12-20", set(), lambda: None)
            self.assertEqual(len(zapyty), 1, "документ не запитано знову")
            self.assertEqual(zh["62020CJ0001"].get("tekst_zmineno"), "2026-12-18T10:00:00")
            self.assertFalse(zbir.potribno(z, zh))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_pomylka_ne_hubyt_zminy(self):
        tmp = tempfile.mkdtemp()
        try:
            z = {"celex": "62020CJ0001", "formaty_en": ["xhtml", "xml"], "formaty_fr": ["html"],
                 "zmineno": "2026-12-18T10:00:00", "data": "2020-01-01"}
            zh = {"62020CJ0001": {"stan": "ok", "mova": "eng", "sproba": "2026-12-14", "plan": zbir.PLAN_VERSIIA,
                                  "f": "", "format": "xhtml", "k": 1}}
            zapyty = []

            def zbii(url, headers=None, **kw):
                zapyty.append(headers.get("Accept-Language"))
                raise urllib.error.HTTPError(url, 503, "x", {}, None)
            with patch.object(zbir, "zapyt", zbii), contextlib.redirect_stdout(io.StringIO()):
                zbir._teksty_tsykl(types.SimpleNamespace(kesh=tmp), [z], zh, 1e18, "2026-12-20", set(), lambda: None)
            self.assertEqual(set(zapyty), {"eng"}, "лише та сама мова")
            self.assertEqual(zh["62020CJ0001"]["stan"], "ok")
            self.assertTrue(zbir.potribno(z, zh), "невдале повторне отримання — знову в наступній збірці")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_zapys_bez_perevirky_tekstu(self):
        # записи збірки 20.12.2026 13:30: zmineno записано, а текст не отримано — запитати знову
        z = {"celex": "62020CJ0001", "formaty_en": ["xhtml", "xml"], "formaty_fr": [], "zmineno": "2026-12-18T10:00:00"}
        zh = {"62020CJ0001": {"stan": "ok", "mova": "eng", "sproba": "2026-12-20", "plan": zbir.PLAN_VERSIIA,
                              "zmineno": "2026-12-18T10:00:00"}}
        self.assertTrue(zbir.potribno(z, zh))


class Indeks29(unittest.TestCase):
    """cmd_indeks на крихітному переліку: стан розбору, повнота переліку й звірки — у meta.json."""

    def test_meta_povnota(self):
        tmp = tempfile.mkdtemp()
        try:
            kesh = os.path.join(tmp, "kesh")
            os.makedirs(os.path.join(kesh, "2020-2022"))
            with gzip.open(os.path.join(kesh, "2020-2022", "62020CJ0001.eng.oldhtml.gz"), "wb") as g:
                g.write(eurlex_old("1 First.", "3 Third.", "4 Fourth.") + b" " * 2000)
            z = {k: [] for k in zbir.SPYSKY}
            perelik = [dict(z, celex="62020CJ0001", ecli="E1", data="2020-01-01", zmineno="", nazva_en="A#B#C",
                            nazva_fr="", formaty_en=["html"], vyd=["JUDG"]),
                       dict(z, celex="62020CJ0002", ecli="E2", data="2020-01-02", zmineno="", nazva_en="A#B#C",
                            nazva_fr="", formaty_en=["html"], vyd=["JUDG"], zbereheno="2026-12-20")]
            fp = os.path.join(tmp, "perelik.jsonl.gz")
            with gzip.open(fp, "wt", encoding="utf-8") as f:
                for r in perelik:
                    f.write(json.dumps(r) + "\n")
            json.dump({"62020CJ0001": {"f": "2020-2022/62020CJ0001.eng.oldhtml.gz", "stan": "ok", "mova": "eng"}},
                      open(os.path.join(kesh, "zhurnal.json"), "w"))
            vyhid = os.path.join(tmp, "vyd")
            with contextlib.redirect_stdout(io.StringIO()):
                zbir.cmd_indeks(types.SimpleNamespace(perelik=fp, kesh=kesh, vyhid=vyhid))
            m = json.load(open(os.path.join(vyhid, "meta.json"), encoding="utf-8"))
            self.assertFalse(m["povnota"]["perelik"]["povne"])
            self.assertEqual(m["povnota"]["perelik"]["zbereheno_z_poperednoho"], 1)
            self.assertEqual(m["zvirka_eurlex"]["stan"], "ne_perevireno")
            self.assertEqual(m["rozbir"].get("propusk"), 1)
            with gzip.open(os.path.join(vyhid, "cellar-meta.sqlite.gz")) as g:
                open(os.path.join(tmp, "m.sqlite"), "wb").write(g.read())
            con = sqlite3.connect(os.path.join(tmp, "m.sqlite"))
            self.assertEqual(con.execute("SELECT rozbir, propusky FROM rishennia WHERE celex='62020CJ0001'").fetchone(),
                             ("propusk", "2"))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_kliient_bez_zvirky(self):
        m = {"zibrano": "2026-12-20T00:00:00Z", "ostannia_data_rishennia": "2026-12-17",
             "povnota": {"perelik": {"povne": False, "zbereheno_z_poperednoho": 3}},
             "zvirka_eurlex": {"stan": "ne_perevireno", "prychyna": "звірку не запускали"}}
        s = cjeu.pidpys(m)
        self.assertIn("перелік неповний", s)
        self.assertIn("EUR-Lex не перевірено", s)


# ---------- № 31: публічні виходи лише з CELLAR ----------
class Pokhodzhennia31(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        sintetychnyi_indeks(self.tmp)
        self.db = os.path.join(self.tmp, "cellar-meta.sqlite")
        self.mj = os.path.join(self.tmp, "meta.json")
        con = sqlite3.connect(self.db)
        con.executescript("CREATE TABLE haluzi(kod TEXT PRIMARY KEY, nazva TEXT, znachennia INTEGER, rozdily TEXT, "
                          "klaster TEXT, prymitka TEXT); ALTER TABLE rishennia ADD COLUMN haluzi TEXT; "
                          "ALTER TABLE rishennia ADD COLUMN znachennia_ua TEXT;")
        con.commit()
        con.close()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def zibraty(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return judex.zibraty(self.db, self.mj)

    def test_chystyi_cellar(self):
        self.assertEqual(len(self.zibraty()["rishennia"]), 2)

    def test_tablytsia_iuropa(self):
        con = sqlite3.connect(self.db)
        con.execute("CREATE TABLE iuropa(celex TEXT, palata TEXT)")
        con.commit()
        with self.assertRaises(SystemExit):
            self.zibraty()

    def test_pryvatne_pole_u_zvychainii_tablytsi(self):
        con = sqlite3.connect(self.db)
        con.execute("ALTER TABLE rishennia ADD COLUMN palata TEXT")
        con.commit()
        with self.assertRaises(SystemExit):
            self.zibraty()

    def test_tekst_iuropa_u_riadku(self):
        con = sqlite3.connect(self.db)
        con.execute("UPDATE rishennia SET tekst_format = 'iuropa' WHERE celex = '62003CJ0042'")
        con.commit()
        with self.assertRaises(SystemExit):
            self.zibraty()

    def test_meta_povnoho_indeksu(self):
        m = json.load(open(self.mj))
        m["iuropa_rishen"] = 5
        json.dump(m, open(self.mj, "w"))
        with self.assertRaises(SystemExit):
            self.zibraty()

    def test_khesh_dzherela(self):
        gz = self.db + ".gz"
        with open(self.db, "rb") as s, gzip.open(gz, "wb") as d:
            d.write(s.read())
        m = json.load(open(self.mj))
        m["fajly"] = {"cellar-meta.sqlite.gz": {"sha256": "0" * 64}}
        json.dump(m, open(self.mj, "w"))
        with self.assertRaises(SystemExit):
            judex.pereviryty_khesh(gz, self.mj)
        m["fajly"]["cellar-meta.sqlite.gz"]["sha256"] = hashlib.sha256(open(gz, "rb").read()).hexdigest()
        json.dump(m, open(self.mj, "w"))
        judex.pereviryty_khesh(gz, self.mj)

    def test_dozvoleni_faily_teky(self):
        for n in ("cellar-meta.sqlite.gz", "meta.json"):
            open(os.path.join(self.tmp, "v_" + n), "w").close()
        teka = os.path.join(self.tmp, "vydannia")
        os.makedirs(teka)
        for n in ("cellar-meta.sqlite.gz", "meta.json", "judex-cj.json.gz"):
            open(os.path.join(teka, n), "w").close()
        self.assertEqual(judex.zaivi_faily(teka), [])
        open(os.path.join(teka, "cjeu-meta.sqlite.gz"), "w").close()
        self.assertEqual(judex.zaivi_faily(teka), ["cjeu-meta.sqlite.gz"])


# ---------- № 32: обов'язковий хеш, зміна локального файла, атомарне перемикання комплекту ----------
class Khesh32(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.stare = (cjeu.KESH, cjeu.REZHYM, cjeu.FAILY, cjeu.vidkryty_aktyv)
        cjeu.KESH, cjeu.REZHYM, cjeu.FAILY = self.tmp, "cellar", cjeu.FAILY_CELLAR
        self.dzherelo = os.path.join(self.tmp, "reliz")
        os.makedirs(self.dzherelo)
        self.reliz(b"SQLITE-1", "2026-12-18T05:00:00Z")
        self.zbii = set()

        def aktyv(nazva, kintsevyi):
            if nazva in self.zbii:
                raise RuntimeError("обрив з'єднання")
            shutil.copy(os.path.join(self.dzherelo, nazva), kintsevyi)
        cjeu.vidkryty_aktyv = aktyv

    def reliz(self, vmist, zibrano, bez_khesha=False):
        gz = os.path.join(self.dzherelo, cjeu.FAILY["meta"] + ".gz")
        with gzip.open(gz, "wb") as g:
            g.write(vmist)
        info = {} if bez_khesha else {"sha256": hashlib.sha256(open(gz, "rb").read()).hexdigest()}
        json.dump({"zibrano": zibrano, "fajly": {cjeu.FAILY["meta"] + ".gz": info}},
                  open(os.path.join(self.dzherelo, "meta.json"), "w"))

    def tearDown(self):
        cjeu.KESH, cjeu.REZHYM, cjeu.FAILY, cjeu.vidkryty_aktyv = self.stare
        shutil.rmtree(self.tmp, ignore_errors=True)

    def onovyty(self, **kw):
        with contextlib.redirect_stderr(io.StringIO()):
            return cjeu.onovyty(prymusovo=True, tykho=True, **kw)

    def test_bez_khesha_komplekt_ne_aktyvuietsia(self):
        self.onovyty()
        self.reliz(b"SQLITE-2", "2026-12-19T05:00:00Z", bez_khesha=True)
        self.onovyty()
        self.assertEqual(open(cjeu.shliakh("meta"), "rb").read(), b"SQLITE-1")
        self.assertEqual(cjeu.lok_meta()["zibrano"], "2026-12-18T05:00:00Z")

    def test_zminenyi_lokalnyi_fail_perezavantazhuietsia(self):
        self.onovyty()
        with open(cjeu.shliakh("meta"), "wb") as f:
            f.write(b"PIDMINENO")
        self.assertFalse(cjeu.lok_tsilyi("meta"))
        with contextlib.redirect_stderr(io.StringIO()):
            cjeu.onovyty(tykho=True)
        self.assertEqual(open(cjeu.shliakh("meta"), "rb").read(), b"SQLITE-1")

    def test_obryv_mizh_chastynamy(self):
        self.onovyty()
        self.reliz(b"SQLITE-2", "2026-12-19T05:00:00Z")
        self.zbii = {cjeu.FAILY["meta"] + ".gz"}
        self.onovyty()
        self.assertEqual(cjeu.lok_meta()["zibrano"], "2026-12-18T05:00:00Z", "новий meta.json не активовано")
        self.assertEqual(open(cjeu.shliakh("meta"), "rb").read(), b"SQLITE-1")


# ---------- № 33: один клієнт на домен — інтервал, повтори, блокування, кеш ----------
class Vidpovid:
    def __init__(self, dani):
        self.dani = dani

    def read(self):
        return self.dani

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def http_pomylka(url, kod, tilo=b"", zag=None):
    return urllib.error.HTTPError(url, kod, "x", zag or {}, io.BytesIO(tilo))


class Klient33(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.stare = (cjeu.KESH,)
        cjeu.KESH = self.tmp
        self.chas = [1000.0]
        self.zapyty = []
        cjeu.KLIENT.skynuty()

    def tearDown(self):
        (cjeu.KESH,) = self.stare
        shutil.rmtree(self.tmp, ignore_errors=True)

    def zapusk(self, vidpovidi, f):
        def urlopen(req, timeout=None):
            self.zapyty.append((req.full_url, self.chas[0]))
            v = vidpovidi.pop(0)
            if isinstance(v, Exception):
                raise v
            return Vidpovid(v)

        def spaty(s):
            self.chas[0] += s
        with patch.object(cjeu.urllib.request, "urlopen", urlopen), patch.object(cjeu, "_chas", lambda: self.chas[0]), \
                patch.object(cjeu, "_spaty", spaty), contextlib.redirect_stdout(io.StringIO()) as out, \
                contextlib.redirect_stderr(io.StringIO()):
            f()
        return out.getvalue()

    def zhyvo(self):
        cjeu.k_zhyvo(types.SimpleNamespace(ident="C-1/25", mova="eng", shukaty=None, vyvid=None))

    def test_300_429_intervaly(self):
        sp = json.dumps({"results": {"bindings": [{"d": {"value": "2025-05-01"}}]}}).encode()
        tilo300 = b'<a href="https://publications.europa.eu/resource/cellar/abc/DOC_1">1</a>'
        tekst = b"<html><body>" + b"<p>Judgment text.</p>" * 200 + b"</body></html>"
        v = [sp, http_pomylka("u", 300, tilo300), http_pomylka("u", 429, zag={"Retry-After": "2"}), tekst]
        out = self.zapusk(v, self.zhyvo)
        self.assertIn("Judgment text", out)
        chasy = [t for _, t in self.zapyty]
        self.assertEqual(len(chasy), 4)
        for a_, b_ in zip(chasy, chasy[1:]):
            self.assertGreaterEqual(b_ - a_, cjeu.INTERVAL_DOMENU - 1e-9, "інтервал перед кожним запитом")
        self.assertGreaterEqual(chasy[3] - chasy[2], 2, "Retry-After")

    def test_chy_ye_v_indeksi(self):
        """1.5.7: «немає в індексі» — лише після перевірки локальної копії (раніше — завжди, хоч документ там був)."""
        import sqlite3
        sp = json.dumps({"results": {"bindings": [{"d": {"value": "2025-05-01"}}]}}).encode()
        tekst = b"<html><body>" + b"<p>Judgment text.</p>" * 200 + b"</body></html>"
        out = self.zapusk([sp, tekst], self.zhyvo)
        self.assertIn("не перевірено", out)
        self.assertNotIn("Документа немає", out)
        for teka, nazva in (("", cjeu.FAILY_CELLAR["meta"]), ("povnyi", cjeu.FAILY_POVNYI["meta"])):
            for celex, ochik in (("62099CJ0001", "Документа немає в індексі"), ("62025CJ0001", "Документ є в індексі")):
                with self.subTest(nazva=nazva, celex=celex):
                    p = os.path.join(self.tmp, teka, nazva)
                    os.makedirs(os.path.dirname(p), exist_ok=True)
                    con = sqlite3.connect(p)
                    con.execute("CREATE TABLE rishennia (celex TEXT)")
                    con.execute("INSERT INTO rishennia VALUES (?)", (celex,))
                    con.commit()
                    con.close()
                    self.assertIn(ochik, self.zapusk([], self.zhyvo))       # текст — з кешу zhyvo
                    os.remove(p)

    def test_mezha_povtoriv_503(self):
        sp = json.dumps({"results": {"bindings": [{"d": {"value": "2025-05-01"}}]}}).encode()
        v = [sp] + [http_pomylka("u", 503) for _ in range(20)]
        out = self.zapusk(v, self.zhyvo)
        self.assertLessEqual(len(self.zapyty), 1 + 2 * cjeu.MAKS_SPROB, "повтори обмежені")
        self.assertIn("не вдалося", out)

    def test_blokuvannia_zupyniaie(self):
        v = [http_pomylka("u", 403, b"blocked by policy")] + [b"x"] * 5
        with self.assertRaises(SystemExit) as k:
            self.zapusk(v, self.zhyvo)
        self.assertIn("заблоковано", str(k.exception))
        self.assertEqual(len(self.zapyty), 1)

    def test_kesh(self):
        sp = json.dumps({"results": {"bindings": [{"d": {"value": "2025-05-01"}}]}}).encode()
        tekst = b"<html><body>" + b"<p>Judgment text.</p>" * 200 + b"</body></html>"
        self.zapusk([sp, tekst], self.zhyvo)
        n = len(self.zapyty)
        out = self.zapusk([], self.zhyvo)
        self.assertEqual(len(self.zapyty), n, "повторний виклик — з кешу")
        self.assertIn("Judgment text", out)


if __name__ == "__main__":
    unittest.main()
