"""Офлайн-тести cjeu.py і розбору номерів справ у cellar/zbir.py (без мережі).

Автор: В'ячеслав Плескач
Запуск: python3 -m unittest discover -s tests -v
"""
import contextlib
import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
import types
import unittest

KORIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, KORIN)
sys.path.insert(0, os.path.join(KORIN, "cellar"))
import cjeu  # noqa: E402
import zbir  # noqa: E402


class Dopomizhni(unittest.TestCase):
    def test_nomer_spravy(self):
        self.assertEqual(cjeu.norm_sprava("C-791/19"), ["C-791/19"])
        self.assertEqual(cjeu.norm_sprava("C‑791/19"), ["C-791/19"])
        self.assertEqual(cjeu.norm_sprava("t 88/13 P"), ["T-88/13"])
        self.assertEqual(cjeu.norm_sprava("791/19"), ["C-791/19", "T-791/19"])
        self.assertIsNone(cjeu.norm_sprava("Poland"))

    def test_sklad_i_provadzhennia(self):
        self.assertEqual(cjeu.sklad_ua("CHAMB_GD_C"), "Велика палата")
        self.assertEqual(cjeu.sklad_ua("CHAMB_EXTD_05_T"), "п'ята розширена палата")
        self.assertEqual(cjeu.prov_ua("ACTION_ANNU|APPEAL"), "позов про скасування, апеляція")

    def test_celex(self):
        self.assertEqual(cjeu.sprava_z_celex("62019CJ0791"), "C-791/19")
        self.assertEqual(cjeu.sprava_z_celex("62013TJ0088"), "T-88/13")

    def test_punkty(self):
        self.assertEqual(cjeu.rozibraty_punkty("3-5, 9"), {3, 4, 5, 9})
        for z in ("3–5, 9", "3 — 5,9", "пп. 3-5, 9", "5-3, п. 9"):                # 1.5.6: тире, «п.», зворотний діапазон
            self.assertEqual(cjeu.rozibraty_punkty(z), {3, 4, 5, 9}, z)
        with self.assertRaises(SystemExit):
            cjeu.rozibraty_punkty("три")

    def test_rezoliutyvna_bez_pidpysiv(self):
        """1.5.6: прізвища суддів після резолютивної частини відрізаються, решта тексту — ні."""
        t = "1. Dismisses the action; 2. Orders the Commission to pay the costs."
        for pidpys in ("Frimodt Nielsen Dehousse Collins", "da Silva Passos Reine Truchot", "Pelikánová Jürimäe van der Woude", "R. García-Valdecasas P. Lindh"):
            self.assertEqual(cjeu.bez_pidpysiv(t + " " + pidpys, "Collins"), t, pidpys)
        self.assertEqual(cjeu.bez_pidpysiv(t + " Öberg", "Öberg"), t)
        for z in (t, "", None, "Orders the costs to be borne by Mr. John Smith", "condamne aux dépens de M. Guido Strack.",
                  t + " Commission", "2. Orders the applicant to pay the costs", "on freedom of movement within the Community. Regulation No 1612/68"):
            self.assertEqual(cjeu.bez_pidpysiv(z, "Woude"), (z or "").rstrip(), z)
        self.assertTrue(cjeu.bez_pidpysiv(t[:-1] + " by Fabryka S.A. Costeira Öberg Zilgalvis", "Öberg").endswith("Fabryka S.A."))

    def test_nomery_dlia_tekstu(self):
        r = {"sprava": "C-585/18", "spravy": "|C-585/18|C-624/18|C-625/18|"}
        rx = cjeu.nomery_dlia_tekstu(r)
        for t in ("judgment of 19 November 2019, A. K., C‑585/18, C‑624/18", "Joined Cases C-624/18 and", "(Case 585/18)"):
            self.assertTrue(rx.search(t), t)
        for t in ("C-585/181", "C-1585/18", "T-585/18/19"):
            self.assertFalse(rx.search(t), t)

    def test_obiednani_spravy(self):
        self.assertEqual(zbir.spravy_z_nazvy("Judgment#A v B#Keywords#Joined Cases C-585/18, C-624/18 and C-625/18.",
                                             "62018CJ0585"), "|C-585/18|C-624/18|C-625/18|")
        self.assertEqual(zbir.spravy_z_nazvy("Judgment#X#Joined cases 28 to 30-62.", "61962CJ0028"),
                         "|C-28/62|C-29/62|C-30/62|")
        self.assertEqual(zbir.spravy_z_nazvy("Judgment#Z v Court#Appeal#Case T-88/13 P.", "62013TJ0088"), "|T-88/13|")


class NazvaCellar(unittest.TestCase):
    """zbir._nazva: ключові слова — ланцюжок після звернення національного суду, а не саме звернення (26.12.2026)."""

    def nazva(self, en, fr=""):
        return zbir._nazva({"nazva_en": en, "nazva_fr": fr})

    def test_preiudytsiina_sprava(self):
        n, s, k, m = self.nazva("Judgment of the Court (Sixth Chamber) of 5 May 2022.#A v B – C SA.#Request for a preliminary ruling "
                                "from the Supremo Tribunal Administrativo.#Reference for a preliminary ruling – Taxation – Rates.#Case C-218/21.")
        self.assertEqual((s, k, m), ("A v B – C SA.", "Reference for a preliminary ruling – Taxation – Rates.", "eng"))
        self.assertIn("from the Supremo Tribunal Administrativo.", n)      # суд лишається в пошуку (--slova)

    def test_bez_zvernennia(self):
        self.assertEqual(self.nazva("Judgment#Commission v Poland.#Failure to fulfil obligations – Rule of law.#Case C-791/19.")[2],
                         "Failure to fulfil obligations – Rule of law.")
        self.assertEqual(self.nazva("Judgment#A v B.#Case C-1/60.")[2], "")
        self.assertEqual(self.nazva("Judgment of 16 July 2009.#Joined Cases C-202/08 P and C-208/08 P.")[1:3], ("", ""))

    def test_opysky_i_tyre_u_dzhereli(self):
        for z in ("Reuqet for a preliminary ruling from the Tribunalul Olt.", "Rquests for a preliminary ruling from Bundesarbeitsgericht.",
                  "Requests for a prelimary ruling from the Hoge Raad.", "Reference for a preliminary ruling: Finanzgericht Hamburg - Germany.",
                  "Demande de décision préjudicielle, introduite par le Conseil d'État."):
            self.assertEqual(self.nazva(f"J#A v B.#{z}#Taxation – Rates.#Case C-1/20.")[2], "Taxation – Rates.", z)
        self.assertEqual(self.nazva("J#A v B.#Request for a preliminary ruling from the Apelativen sad - Sofia.#Case C-1/20.")[2], "")
        self.assertEqual(self.nazva("J#A v B.#Reference for a preliminary ruling – VAT.#Case C-1/20.")[2], "Reference for a preliminary ruling – VAT.")

    def test_slova_z_frantsuzkoi(self):
        """Англійська назва без ланцюжка — ключові слова з французької; решта полів лишається англійською (27.12.2026)."""
        en = "Judgment of 29 May 2024.#Angel Angelidis v European Parliament.#Case T-49/23."
        fr = "Arrêt du 29 mai 2024.#Angel Angelidis contre Parlement européen.#Fonction publique – Responsabilité.#Affaire T-49/23."
        self.assertEqual(self.nazva(en, fr), ("Judgment of 29 May 2024.", "Angel Angelidis v European Parliament.",
                                              "Fonction publique – Responsabilité.", "eng"))
        self.assertEqual(self.nazva("J#A v B.#Taxation.#Case C-1/20.", "A#A contre B.#Fiscalité.#Affaire C-1/20.")[2], "Taxation.")
        self.assertEqual(self.nazva("J#A v B.#Request for a preliminary ruling from the Tribunalul Olt.#Case C-1/20.",
                                    "A#A contre B.#Demande de décision préjudicielle, introduite par le Tribunalul Olt.#Affaire C-1/20.")[2], "")

    def test_kompaniia_t_2_ne_nomer_spravy(self):
        """«T - 2 družba …» — сторона, а не номер справи: номер завжди з роком (C-562/23, C-164/25; 27.12.2026)."""
        self.assertEqual(self.nazva("J.#T - 2 družba d.o.o. v TELEKOM SLOVENIJE, d.d.#Telecommunications.#Case C-164/25.")[1:3],
                         ("T - 2 družba d.o.o. v TELEKOM SLOVENIJE, d.d.", "Telecommunications."))
        for sprava in ("T-2/14.", "C - 5 / 60.", "Joined Cases T-1/20 and T-2/20."):
            self.assertEqual(self.nazva(f"J.#A v B.#Taxation.#{sprava}")[2], "Taxation.", sprava)

    def test_stattia_19_lyshe_teu(self):
        rx = zbir.ZMIST["sudova_vlada"]
        for t in ("Second subparagraph of Article 19(1) TEU", "Article 19(1), second subparagraph, TEU", "Article 19(1) TEU"):
            self.assertTrue(rx.search(t), t)
        self.assertFalse(rx.search("Sixth VAT Directive - rounding up rule in the second subparagraph of Article 19(1)."))   # C-488/07

    def test_null_i_sutnosti_html(self):
        self.assertEqual(self.nazva("J.#X v Y.#Request for a preliminary ruling from null.#Case C-88/92."), ("J.", "X v Y.", "", "eng"))
        self.assertEqual(self.nazva("J.#Ministeriet v Fluid A/S&#xd; .#Request for a preliminary ruling from the Vestre Landsret.#Customs – "
                                    "Tariff.#Case C-368/22.")[1:3], ("Ministeriet v Fluid A/S .", "Customs – Tariff."))


class NaSyntetychnomuIndeksi(unittest.TestCase):
    """Маленький індекс тієї самої схеми, що й у релізі shar-cellar; onovyty підмінено (без мережі)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cjeu.KESH = cls.tmp
        meta = sqlite3.connect(os.path.join(cls.tmp, cjeu.FAILY["meta"]))
        meta.executescript("""
        CREATE TABLE rishennia(celex TEXT PRIMARY KEY, ecli TEXT, sprava TEXT, sud TEXT, data TEXT, sklad TEXT,
          provadzhennia TEXT, dopovidach TEXT, gen_advokat TEXT, derzhava TEXT, mova_provadzhennia TEXT, rubryky TEXT,
          nazva TEXT, storony TEXT, kliuchovi_slova TEXT, nazva_mova TEXT, tekst_mova TEXT, tekst_format TEXT,
          tekst_stan TEXT, vytiah INTEGER, k_punktiv INTEGER, rezoliutyvna TEXT, zmineno TEXT, vyd TEXT, spravy TEXT);
        CREATE TABLE posylannia(z TEXT, na TEXT);
        CREATE VIRTUAL TABLE rishennia_fts USING fts5(celex UNINDEXED, nazva, storony, kliuchovi_slova, rubryky,
          tokenize='unicode61 remove_diacritics 2');
        """)
        riadky = [
            ("62019CJ0791", "ECLI:EU:C:2021:596", "C-791/19", "Суд", "2021-07-15", "CHAMB_GD_C", "ACTION_FAIL_OBLIG",
             "Prechal", "Tanchev", "POL", "POL", "General", "Judgment of the Court (Grand Chamber)",
             "European Commission v Republic of Poland.", "Disciplinary regime applicable to judges – Independence of judges",
             "eng", "eng", "xhtml", "ok", 0, 2, "On those grounds, the Court hereby: 1. Declares …", "", "JUDG", "|C-791/19|"),
            ("62018CJ0585", "ECLI:EU:C:2019:982", "C-585/18", "Суд", "2019-11-19", "CHAMB_GD_C", "REFER_PREL",
             "Rodin", "Tanchev", "POL", "POL", "", "Judgment of the Court (Grand Chamber)",
             "A. K. and Others v Sąd Najwyższy.", "", "eng", "eng", "xhtml", "ok", 0, 1, "", "", "JUDG",
             "|C-585/18|C-624/18|C-625/18|"),
        ]
        meta.executemany("INSERT INTO rishennia VALUES (" + ",".join("?" * 25) + ")", riadky)
        for r in riadky:
            meta.execute("INSERT INTO rishennia_fts VALUES (?,?,?,?,?)", (r[0], r[12], r[13], r[14], r[11]))
        meta.execute("INSERT INTO posylannia VALUES ('62019CJ0791', '62018CJ0585')")
        meta.execute("INSERT INTO posylannia VALUES ('62019CJ0791', '62019CC0791')")
        meta.commit()
        db = sqlite3.connect(os.path.join(cls.tmp, cjeu.FAILY["C"]))
        db.executescript("""
        CREATE TABLE punkty(celex TEXT, n INTEGER, rozdil TEXT, tekst TEXT);
        CREATE VIRTUAL TABLE punkty_fts USING fts5(tekst, content='punkty', content_rowid='rowid',
          tokenize='unicode61 remove_diacritics 2');
        """)
        for c, n, t in [("62019CJ0791", 1, "By its application, the Commission claims …"),
                        ("62019CJ0791", 134, "a system of political control of the content of judicial decisions, "
                                             "that such a disciplinary regime include rules"),
                        ("62019CJ0791", 2, "see judgment of 19 November 2019, A. K. and Others, C‑585/18, C‑624/18 "
                                           "and C‑625/18, paragraph 120"),
                        ("62018CJ0585", 120, "independence of the disciplinary chamber")]:
            cur = db.execute("INSERT INTO punkty VALUES (?,?,?,?)", (c, n, "", t))
            db.execute("INSERT INTO punkty_fts(rowid, tekst) VALUES (?, ?)", (cur.lastrowid, t))
        db.commit()
        with open(os.path.join(cls.tmp, "meta.json"), "w") as f:
            json.dump({"zibrano": "2026-12-16T00:00:00Z", "ostannia_data_rishennia": "2026-12-15", "fajly": {}}, f)
        cls.stare = (cjeu.onovyty, cjeu.potribni_punkty)
        cjeu.onovyty = lambda *a, **k: cjeu.lok_meta()
        cjeu.potribni_punkty = lambda sudy: None

    @classmethod
    def tearDownClass(cls):
        cjeu.onovyty, cjeu.potribni_punkty = cls.stare

    def vykonaty(self, f, **kw):
        a = types.SimpleNamespace(**{"sud": None, "vid": None, "do": None, "sklad": None, "provadzhennia": None,
                                     "derzhava": None, "dopovidach": None, "gen_advokat": None, "rubryka": None,
                                     "storona": None, "vytiah": False, "tekst": None, "slova": None,
                                     "sort": "vidpovidnist", "limit": 30, "vyvid": None, **kw})
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            f(a)
        return out.getvalue()

    def test_kartka_za_obiednanoiu_spravoiu(self):
        v = self.vykonaty(cjeu.k_kartka, ident="C-624/18")
        self.assertIn("C-585/18", v)
        self.assertIn("Об'єднані справи: C-585/18, C-624/18, C-625/18", v)

    def test_poshuk_tekst_near(self):
        v = self.vykonaty(cjeu.k_poshuk, sud="C", tekst='NEAR("content of judicial decisions" disciplinary, 10)')
        self.assertIn("Знайдено рішень: 1", v)
        self.assertIn("пп. 134", v)

    def test_poshuk_metadani(self):
        v = self.vykonaty(cjeu.k_poshuk, sklad="velyka", provadzhennia="preiudytsiine")
        self.assertIn("C-585/18", v)
        self.assertNotIn("C-791/19", v)

    def test_tekst_punkty(self):
        v = self.vykonaty(cjeu.k_tekst, ident="C-791/19", punkty="134", shukaty=None, kontekst=0, rezoliutyvna=False)
        self.assertIn("п. 134. a system of political control", v)

    def test_liniia(self):
        v = self.vykonaty(cjeu.k_liniia, ident="C-624/18", hlybyna=1, bez_punktiv=False, rezultat=None)
        self.assertIn("Лінія практики від C-585/18", v)
        self.assertIn("Рішень, що посилаються: 1 безпосередньо", v)
        self.assertIn("C-791/19", v)
        self.assertIn("згадує C-585/18 у пп. 2", v)
        v = self.vykonaty(cjeu.k_liniia, ident="C-585/18", hlybyna=1, bez_punktiv=False, rezultat=None,
                          tekst='"political control"')
        self.assertIn("після фільтрів — 1", v)

    def test_sort_posylannia(self):
        v = self.vykonaty(cjeu.k_poshuk, sklad="velyka", sort="posylannia")
        self.assertLess(v.index("C-585/18"), v.index("C-791/19"))
        self.assertIn("посилаються рішень: 1", v)

    def test_posylannia(self):
        v = self.vykonaty(cjeu.k_posylannia, ident="62019CJ0791", napriam="obydva", hlybyna=1, limit=10)
        self.assertIn("C-585/18", v)
        self.assertIn("висновок генерального адвоката", v)


    def test_haluz_bez_skhemy_3(self):
        with self.assertRaises(SystemExit):
            self.vykonaty(cjeu.k_poshuk, haluz="sudova_vlada")
        self.assertNotIn("Галузі:", self.vykonaty(cjeu.k_kartka, ident="C-791/19"))


class PerevirkaReliza(unittest.TestCase):
    """onovyty: meta.json релізу перечитується після межі CJEU_PEREVIRKA_KHV, новий індекс підхоплюється (без мережі)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.stare = (cjeu.KESH, cjeu.REZHYM, cjeu.FAILY, cjeu.vidkryty_aktyv, cjeu.zavantazhyty_gz)
        cjeu.KESH, cjeu.REZHYM, cjeu.FAILY = self.tmp, "cellar", cjeu.FAILY_CELLAR
        self.reliz = {"zibrano": "2026-12-18T05:00:00Z", "fajly": {cjeu.FAILY["meta"] + ".gz": {"sha256": "a"}}}
        self.vyklyky = []

        def aktyv(nazva, kintsevyi):
            self.vyklyky.append(nazva)
            json.dump(self.reliz, open(kintsevyi, "w", encoding="utf-8"))

        def gz(nazva, sha, kintsevyi):
            self.vyklyky.append("gz:" + sha)
            open(kintsevyi, "w").close()
        cjeu.vidkryty_aktyv, cjeu.zavantazhyty_gz = aktyv, gz

    def tearDown(self):
        cjeu.KESH, cjeu.REZHYM, cjeu.FAILY, cjeu.vidkryty_aktyv, cjeu.zavantazhyty_gz = self.stare
        os.environ.pop("CJEU_PEREVIRKA_KHV", None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_svizhyi_reliz_pidkhopliuietsia(self):
        cjeu.onovyty(tykho=True)
        self.assertEqual(self.vyklyky, ["meta.json", "gz:a"])
        cjeu.onovyty(tykho=True)  # у межах 10 хв — без запиту
        self.assertEqual(len(self.vyklyky), 2)
        self.reliz = {"zibrano": "2026-12-18T07:00:00Z", "fajly": {cjeu.FAILY["meta"] + ".gz": {"sha256": "b"}}}
        stare = time.time() - 11 * 60
        os.utime(os.path.join(self.tmp, ".perevireno"), (stare, stare))
        m = cjeu.onovyty(tykho=True)
        self.assertEqual(self.vyklyky[2:], ["meta.json", "gz:b"])
        self.assertEqual(m["zibrano"], "2026-12-18T07:00:00Z")

    def test_mezha_zminnoiu(self):
        os.environ["CJEU_PEREVIRKA_KHV"] = "0"
        cjeu.onovyty(tykho=True)
        cjeu.onovyty(tykho=True)
        self.assertEqual(self.vyklyky.count("meta.json"), 2)
        os.environ["CJEU_PEREVIRKA_KHV"] = "abc"
        self.assertEqual(cjeu.mezha_perevirky(), 600.0)


class Haluzi(unittest.TestCase):
    """Розподіл за галузями (cellar/zbir.py) і таблиця cellar/haluzi.csv."""

    def setUp(self):
        self.h = zbir.chytaty_haluzi()

    def test_tablytsia(self):
        kody = [x["kod"] for x in self.h]
        self.assertEqual(len(kody), len(set(kody)))
        for x in self.h:
            self.assertIn(x["znachennia"], {"1", "2", "3", "4"}, x["kod"])
            self.assertTrue(x["nazva"], x["kod"])
        dovidnyk = [d for x in self.h for d in x["dovidnyk"].split("|") if d]
        self.assertEqual(len(dovidnyk), len(set(dovidnyk)), "код довідника в двох галузях")

    def test_naidovshyi_prefiks_i_predmet(self):
        hk, zn = zbir.haluzi_rishennia(["4.09.01"], ["AIDE"], "", self.h)
        self.assertEqual(hk, ["derzhavna_dopomoha"])
        self.assertEqual(zn, "|1|")
        hk, _ = zbir.haluzi_rishennia(["1.04.03.47"], [], "", self.h)
        self.assertIn("spravedlyvyi_sud", hk)
        self.assertNotIn("osnovni_prava", hk)
        self.assertEqual(zbir.haluzi_rishennia([], [], "", self.h), ([], ""))

    def test_vnutrishni_lyshe_bez_inshykh(self):
        self.assertEqual(zbir.haluzi_rishennia(["3.01"], [], "", self.h)[1], "|4|")
        self.assertEqual(zbir.haluzi_rishennia(["3.01", "4.09"], [], "", self.h)[1], "|1|")

    def test_zmist(self):
        hk, zn = zbir.haluzi_rishennia([], [], "Independence of judges – Article 19(1) TEU", self.h)
        self.assertIn("sudova_vlada", hk)
        self.assertEqual(zn, "|3|")
        punkty = [{"tekst": "the independence of the judiciary"}] * 3
        self.assertEqual(zbir.haluzi_za_punktamy(punkty), {"sudova_vlada"})
        self.assertEqual(zbir.haluzi_za_punktamy(punkty[:2]), set())

    def test_dystsyplinarna_vidpovidalnist_suddiv(self):
        # C-792/22: два пункти про незалежність і пункти про дисциплінарну відповідальність судді
        punkty = [{"tekst": "the independence of the courts must be preserved"},
                  {"tekst": "in order to preserve that independence, not to expose the judges to disciplinary proceedings"},
                  {"tekst": "As regards the possible incurring of disciplinary liability on the part of a national judge"}]
        self.assertEqual(zbir.haluzi_za_punktamy(punkty), {"sudova_vlada"})
        # службовці ЄС — не судді
        sluzhba = [{"tekst": "disciplinary proceedings against the official were opened"}] * 3
        self.assertEqual(zbir.haluzi_za_punktamy(sluzhba), set())
        # лише назва цитованого рішення — не ознака
        tsytaty = [{"tekst": "(judgment of 15 July 2021, Commission v Poland (Disciplinary regime for judges), "
                             "C-791/19, EU:C:2021:596, paragraph 52)"}] * 3
        self.assertEqual(zbir.haluzi_za_punktamy(tsytaty), set())


class NaSyntetychnomuIndeksiSkhema3(NaSyntetychnomuIndeksi):
    """Той самий індекс зі схемою 3: галузі й значення для України."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cjeu.NAZVY_HALUZEI.clear()
        meta = sqlite3.connect(os.path.join(cls.tmp, cjeu.FAILY["meta"]))
        for k in ("dovidnyk", "predmet", "haluzi", "znachennia_ua"):
            meta.execute(f"ALTER TABLE rishennia ADD COLUMN {k} TEXT")
        meta.execute("CREATE TABLE haluzi(kod TEXT, nazva TEXT, znachennia INTEGER, rozdily TEXT, klaster TEXT, "
                     "prymitka TEXT)")
        meta.executemany("INSERT INTO haluzi VALUES (?,?,?,?,?,?)",
                         [("sudova_vlada", "Незалежність суддів", 3, "23", "1", ""),
                          ("provadzhennia_ies", "Процесуальні питання судів ЄС", 4, "", "", "")])
        meta.execute("UPDATE rishennia SET haluzi = '|sudova_vlada|', znachennia_ua = '|3|' WHERE sprava = 'C-791/19'")
        meta.execute("UPDATE rishennia SET haluzi = '|provadzhennia_ies|', znachennia_ua = '|4|' WHERE sprava = 'C-585/18'")
        meta.commit()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        cjeu.NAZVY_HALUZEI.clear()

    def test_haluz_bez_skhemy_3(self):
        pass

    def test_filtr_haluzi(self):
        v = self.vykonaty(cjeu.k_poshuk, haluz="незалежн")
        self.assertIn("C-791/19", v)
        self.assertNotIn("C-585/18", v)
        v = self.vykonaty(cjeu.k_poshuk, znachennia="4")
        self.assertIn("C-585/18", v)
        self.assertNotIn("C-791/19", v)
        with self.assertRaises(SystemExit):
            self.vykonaty(cjeu.k_poshuk, haluz="немає-такої")

    def test_kartka_i_perelik(self):
        v = self.vykonaty(cjeu.k_kartka, ident="C-791/19")
        self.assertIn("Галузі: Незалежність суддів", v)
        self.assertIn("Значення для України (оцінка СДІ): загальні стандарти", v)
        v = self.vykonaty(cjeu.k_haluzi)
        self.assertIn("sudova_vlada", v)
        self.assertIn("1 рішень; 3", v)

if __name__ == "__main__":
    unittest.main()
