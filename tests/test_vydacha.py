"""Видача команд cjeu.py на штучному індексі: реквізити рішення, дослівні пункти з номерами, лінія практики, посилання,
попередження про мову, витяг, пропуски номерів, вік і повноту; окремо — шар із полями IUROPA (дані вигадано).

Автор: В'ячеслав Плескач. 22.12.2026. Без мережі. Самоперевірка після аудиту практики: місця, де вада дала б хибну цитату,
реквізит або номер пункту, а жоден офлайн-тест її не помічав.
"""
import contextlib
import csv
import datetime as dt
import importlib.util
import io
import os
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

KORIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_s = importlib.util.spec_from_file_location("cjeu_vydacha", os.path.join(KORIN, "cjeu.py"))
J = importlib.util.module_from_spec(_s)
_s.loader.exec_module(J)

POLIA = ("celex ecli sprava sud data sklad provadzhennia dopovidach gen_advokat derzhava mova_provadzhennia rubryky nazva storony kliuchovi_slova "
         "nazva_mova tekst_mova tekst_format tekst_stan vytiah k_punktiv rezoliutyvna zmineno vyd spravy dovidnyk predmet haluzi znachennia_ua rozbir "
         "propusky zbereheno").split()
R = [
    dict(celex="62019CJ0791", ecli="ECLI:EU:C:2021:596", sprava="C-791/19", sud="Суд", data="2021-07-15", sklad="CHAMB_GD_C", provadzhennia="ACTION_FAIL_OBLIG",
         dopovidach="Prechal", gen_advokat="Tanchev", derzhava="POL", rubryky="1.04|4.02", storony="Commission v Poland", kliuchovi_slova="Disciplinary regime",
         tekst_mova="eng", tekst_stan="ok", k_punktiv=4, rezoliutyvna="1. Declares that Poland has failed.", spravy="|C-791/19|", haluzi="|sudova|", znachennia_ua="|3|", rozbir="ok"),
    dict(celex="62018CJ0585", ecli="ECLI:EU:C:2019:982", sprava="C-585/18", sud="Суд", data="2019-11-19", sklad="CHAMB_EXTD_05_C|CHAMB_03_C", provadzhennia="REFER_PREL|APPEAL",
         dopovidach="Rodin", gen_advokat="", derzhava="POL|HUN", storony="A. K. v Sąd Najwyższy", tekst_mova="fra", tekst_stan="ok", k_punktiv=1,
         spravy="|C-585/18|C-624/18|", vytiah=1, rozbir="vytiah"),
    dict(celex="62020TJ0100", ecli="ECLI:EU:T:2022:1", sprava="T-100/20", sud="Загальний суд", data="2022-03-01", sklad="JUDGE_SINGL_T", provadzhennia="ACTION_ANNU",
         storony="X v Commission", tekst_mova="eng", tekst_stan="ok", k_punktiv=2, spravy="|T-100/20|", rozbir="propusk", propusky="2-4"),
    dict(celex="61962CJ0026", ecli="ECLI:EU:C:1963:1", sprava="C-26/62", sud="Суд", data="1963-02-05", sklad="", provadzhennia="REFER_PREL", storony="Van Gend",
         tekst_mova="eng", tekst_stan="reziume", spravy="|C-26/62|"),
    dict(celex="62022CJ0007", ecli="ECLI:EU:C:2023:7", sprava="C-7/22", sud="Суд", data="2023-05-04", sklad="CHAMB_01_C", provadzhennia="REFER_PREL", storony="Y",
         tekst_mova="eng", tekst_stan="ok", k_punktiv=1, spravy="|C-7/22|", rozbir="povtor")]
PUNKTY = {"C": [("62019CJ0791", 1, "By its application, the Commission claims."), ("62019CJ0791", 2, "See A. K., C‑585/18 and C‑624/18, paragraph 120."),
                ("62019CJ0791", 13, "Disciplinary bodies must be independent."), ("62019CJ0791", 134, "A regime of political control of the content of judicial decisions."),
                ("62018CJ0585", 120, "L’indépendance de la chambre disciplinaire."), ("62022CJ0007", 5, "As held in C-585/181, nothing.")],
          "T": [("62020TJ0100", 1, "The Commission v Poland, C-791/19, paragraph 134."), ("62020TJ0100", 5, "The action is dismissed.")]}
POSYL = [("62019CJ0791", "62018CJ0585"), ("62019CJ0791", "62019CC0791"), ("62020TJ0100", "62019CJ0791"), ("62022CJ0007", "62018CJ0585"), ("62018CJ0585", "61962CJ0026")]


class Osnova(unittest.TestCase):
    IUROPA = False

    @classmethod
    def setUpClass(cls):
        t = tempfile.TemporaryDirectory()
        cls.addClassCleanup(t.cleanup)
        cls.t = t.name
        con = sqlite3.connect(os.path.join(cls.t, J.FAILY_CELLAR["meta"]))
        con.executescript(f"CREATE TABLE rishennia({', '.join(p + (' INTEGER' if p in ('vytiah', 'k_punktiv') else ' TEXT') for p in POLIA)});"
                          "CREATE TABLE haluzi(kod TEXT, nazva TEXT, znachennia INTEGER, rozdily TEXT, klaster TEXT, prymitka TEXT); CREATE TABLE posylannia(z TEXT, na TEXT);"
                          "CREATE VIRTUAL TABLE rishennia_fts USING fts5(celex UNINDEXED, nazva, storony, kliuchovi_slova, rubryky);"
                          "INSERT INTO haluzi VALUES('sudova','Незалежність суддів',3,'23','1','');")
        for r in R:
            r = {"nazva": "Judgment of " + r["sprava"], "vyd": "JUDG", "vytiah": 0, "k_punktiv": 0, **{p: "" for p in POLIA if p not in ("nazva", "vyd", "vytiah", "k_punktiv")}, **r}
            con.execute(f"INSERT INTO rishennia VALUES({','.join('?' * len(POLIA))})", [r[p] for p in POLIA])
            con.execute("INSERT INTO rishennia_fts VALUES(?,?,?,?,?)", (r["celex"], r["nazva"], r["storony"], r["kliuchovi_slova"], r["rubryky"]))
        con.executemany("INSERT INTO posylannia VALUES(?,?)", POSYL)
        if cls.IUROPA:
            con.executescript("""
            CREATE TABLE iuropa(celex TEXT, kliuch TEXT, palata TEXT, k_suddiv INTEGER, dopovidach TEXT, gen_advokat TEXT, suddi TEXT, kandydativ INTEGER, dopovidach_rozbizhnist INTEGER);
            CREATE TABLE rezultaty(celex TEXT, nomer INTEGER, protsedura TEXT, rezultat TEXT); CREATE TABLE zapyty(celex TEXT, nomer INTEGER, nats_sud TEXT, derzhava TEXT, data_zapytu TEXT);
            CREATE TABLE tezy(celex TEXT, teza TEXT); CREATE TABLE kliuchovi_i(celex TEXT, slovo TEXT); CREATE VIRTUAL TABLE iuropa_fts USING fts5(celex UNINDEXED, t);
            INSERT INTO iuropa VALUES('62019CJ0791','ecli','Grand Chamber',17,'Prechal','Tanchev','Lenaerts; Silva',1,0);
            INSERT INTO iuropa VALUES('62018CJ0585','sprava','Fifth',5,'Inshyi','','',2,1);
            INSERT INTO rezultaty VALUES('62019CJ0791',2,'interim','rejected'),('62019CJ0791',1,'infringement','successful'),('62020TJ0100',1,'annulment','unfounded');
            INSERT INTO zapyty VALUES('62018CJ0585',1,'Sąd Najwyższy','POL','2018-08-30'); INSERT INTO tezy VALUES('62018CJ0585','Teza A'); INSERT INTO kliuchovi_i VALUES('62018CJ0585','judges');
            INSERT INTO iuropa_fts VALUES('62018CJ0585','unikalneslovo');""")
        con.commit(); con.close()
        for s in "CT":
            con = sqlite3.connect(os.path.join(cls.t, J.FAILY_CELLAR[s]))
            con.executescript("CREATE TABLE punkty(celex TEXT, n INTEGER, rozdil TEXT, tekst TEXT);"
                              "CREATE VIRTUAL TABLE punkty_fts USING fts5(tekst, content='punkty', content_rowid='rowid', tokenize='unicode61 remove_diacritics 2');")
            for c, n, t_ in PUNKTY[s]:
                con.execute("INSERT INTO punkty_fts(rowid, tekst) VALUES(?,?)", (con.execute("INSERT INTO punkty VALUES(?,?,'',?)", (c, n, t_)).lastrowid, t_))
            con.commit(); con.close()

    def k(self, *argv, meta=None):
        m = {"zibrano": dt.datetime.now(dt.timezone.utc).isoformat(), "ostannia_data_rishennia": "2026-12-15", "fajly": {}, **(meta or {})}
        out, err, kin = io.StringIO(), io.StringIO(), ""
        J.NAZVY_HALUZEI.clear()
        with patch.object(J, "KESH", self.t), patch.object(J, "REZHYM", "povnyi" if self.IUROPA else "cellar"), patch.object(J, "onovyty", lambda *a, **k: m), \
                patch.object(J, "KOLONKY", list(J.KOLONKY)), patch.object(J, "potribni_punkty", lambda s: None), patch.object(sys, "argv", ["cjeu.py", *argv]), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                J.main()
            except SystemExit as e:
                kin = str(e.code)
        return out.getvalue(), err.getvalue(), kin

    def spravy(self, *argv):
        o = self.k("poshuk", *argv)[0]
        return [r.split()[0] for r in o.split("\n")[1:] if r[:2] in ("C-", "T-")]


class Cellar(Osnova):
    def test_kartka(self):
        for ident in ("C-791/19", "С‑791/19", "791/19", "ecli:eu:c:2021:596", "62019cj0791"):
            o, _, kin = self.k("kartka", ident)
            self.assertTrue(o.startswith("C-791/19 — Суд, Велика палата, рішення від 15.07.2021\nECLI: ECLI:EU:C:2021:596   CELEX: 62019CJ0791   вид документа: JUDG\n"
                                         "Назва: Judgment of C-791/19\nСторони: Commission v Poland\n"
                                         "Провадження: позов про невиконання зобов'язань державою (ACTION_FAIL_OBLIG)\nДержава: POL; мова провадження: \n"
                                         "Суддя-доповідач: Prechal; генеральний адвокат: Tanchev\nКлючові слова:\n  Disciplinary regime\n"
                                         "Рубрики довідника практики: 1.04; 4.02\nГалузі: Незалежність суддів\n"), o + kin)
        for r in ("Текст: текст за пунктами (4 пп., англійською)\nРезолютивна частина:\n  1. Declares that Poland has failed.\n",
                  "посилається це рішення, — 2; рішень, що посилаються на нього, — 1 (posylannia C-791/19)", "uri=CELEX:62019CJ0791\n", "(останнє рішення — 15.12.2026)"):
            self.assertIn(r, o)
        o = self.k("kartka", "C-624/18")[0]
        self.assertIn("C-585/18 — Суд, п'ята розширена палата, третя палата, рішення від 19.11.2019\nОб'єднані справи: C-585/18, C-624/18\n", o)
        self.assertIn("Провадження: преюдиційне звернення, апеляція (REFER_PREL|APPEAL)\nДержава: POL|HUN", o)
        self.assertIn("генеральний адвокат: —", o)
        self.assertIn("(1 пп., французькою); опубліковано витягом", o)
        self.assertIn("УВАГА: у нумерації пропущено пп. 2-4 (не витяг)", self.k("kartka", "T-100/20")[0])
        self.assertIn("номер пункту повторюється", self.k("kartka", "C-7/22")[0])
        self.assertIn("C-26/62 — Суд, склад не зазначено, рішення від 05.02.1963", self.k("kartka", "C-26/62")[0])
        self.assertIn("в індексі немає", self.k("kartka", "C-1/99")[2])
        self.assertIn("Не розпізнано номер", self.k("kartka", "Poland")[2])

    def test_tekst_doslivno(self):
        zag = "C-791/19 (15.07.2021), текст за пунктами (4 пп., англійською)\nhttps://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:62019CJ0791\n\n"
        p = {n: f"п. {n}. {t}" for c, n, t in PUNKTY["C"] if c == "62019CJ0791"}
        for argv, nn in (((), (1, 2, 13, 134)), (("--punkty", "1, 13"), (1, 13)), (("--punkty", "2-13"), (2, 13)), (("--punkty", "13-2"), (2, 13)), (("--punkty", "134"), (134,))):
            with self.subTest(argv):
                self.assertEqual(self.k("tekst", "C-791/19", *argv)[0], zag + "\n\n".join(p[n] for n in nn) + "\n")
        o, e, _ = self.k("tekst", "C-791/19", "--punkty", "3,134,200")
        self.assertIn("Пунктів 3, 200 у тексті немає\n", e)
        o, e, _ = self.k("tekst", "C-791/19", "--shukaty", "C-585/18")
        self.assertEqual(o, zag + "п. 2 ◄. See A. K., C‑585/18 and C‑624/18, paragraph 120.\n")
        self.assertIn("у 1 пп.: 2", e)
        o = self.k("tekst", "C-791/19", "--shukaty", "independent", "--kontekst", "1")[0]
        self.assertEqual([r.split(". ")[1] for r in o.split("\n\n")[1:]], ["2", "13 ◄", "134"])
        self.assertIn("немає", self.k("tekst", "C-791/19", "--shukaty", "zzz")[1])
        self.assertTrue(self.k("tekst", "C-791/19", "--rezoliutyvna")[0].endswith("\n\nрезолютивна частина: 1. Declares that Poland has failed.\n"))
        self.assertIn("(витяг)", self.k("tekst", "C-585/18", "--punkty", "3")[1])
        self.assertIn("п. 5. The action is dismissed.", self.k("tekst", "T-100/20")[0])
        o = self.k("tekst", "C-26/62")[0]
        self.assertIn("лише резюме", o)
        self.assertIn("Пунктів в індексі немає. EUR-Lex: https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:61962CJ0026", o)
        f = os.path.join(self.t, "t", "x.txt")
        self.k("tekst", "C-585/18", "--vyvid", f)
        with open(f, encoding="utf-8") as fh:
            self.assertIn("\n\nп. 120. L’indépendance de la chambre disciplinaire.\n\n" + J.DZHERELO, fh.read())

    def test_poshuk_filtry(self):
        for argv, ochik in ((("--sud", "C"), ["C-7/22", "C-791/19", "C-585/18", "C-26/62"]), (("--sud", "T"), ["T-100/20"]), (("--vid", "2021-07-15", "--do", "2022-03-01"), ["T-100/20", "C-791/19"]),
                            (("--sklad", "velyka"), ["C-791/19"]), (("--sklad", "3"), ["C-585/18"]), (("--sklad", "rozshyrena"), ["C-585/18"]), (("--provadzhennia", "apeliatsiia"), ["C-585/18"]),
                            (("--provadzhennia", "preiudytsiine"), ["C-7/22", "C-585/18", "C-26/62"]), (("--derzhava", "HUN"), ["C-585/18"]), (("--derzhava", "pol"), ["C-791/19", "C-585/18"]),
                            (("--dopovidach", "Rodin"), ["C-585/18"]), (("--rubryka", "4.02"), ["C-791/19"]), (("--storona", "Gend"), ["C-26/62"]), (("--vytiah",), ["C-585/18"]),
                            (("--haluz", "незалежн"), ["C-791/19"]), (("--znachennia", "3"), ["C-791/19"]), (("--slova", "disciplinary"), ["C-791/19"]),
                            (("--tekst", "disciplinary"), ["C-791/19"]), (("--tekst", "commission", "--sort", "data"), ["T-100/20", "C-791/19"]),
                            (("--sud", "C", "--sort", "posylannia"), ["C-585/18", "C-791/19", "C-26/62", "C-7/22"])):
            with self.subTest(argv):
                self.assertEqual(self.spravy(*argv), ochik)
        o = self.k("poshuk", "--tekst", "commission OR independent OR control")[0]
        self.assertIn("C-791/19     15.07.2021  Суд, Велика палата; позов про невиконання зобов'язань державою; POL\n             Commission v Poland\n"
                      "             галузі: Незалежність суддів\n             пп. 1, 13, 134\n             By its application, the «Commission» claims.\n", o)
        o, e, _ = self.k("poshuk", "--tekst", '"bodies independent"')
        self.assertIn("Знайдено рішень: 0", o)
        self.assertIn("тексти за пунктами є (4 рішень)", e)
        self.assertIn("(bodies AND independent): 1 рішень", e)
        self.assertIn("текстів за пунктами у вибірці немає (1 рішень", self.k("poshuk", "--tekst", "zzz", "--storona", "Gend")[1])
        for argv, slovo in ((("--derzhava", "XXX"), "потрібен код ISO-3"), (("--sklad", "x"), "--sklad"), (("--rezultat", "x"), "повним індексом"), (("--sud", "Z"), "--sud"), ((), "хоча б один фільтр")):
            self.assertIn(slovo, self.k("poshuk", *argv)[2])
        self.assertEqual([r.split()[0] for r in self.k("novi", "--z", "2022-03-01")[0].split("\n") if r[:2] in ("C-", "T-")], ["C-7/22", "T-100/20"])

    def test_reiestr(self):
        f = os.path.join(self.t, "r.tsv")
        self.k("poshuk", "--sud", "C", "--limit", "1", "--vyvid", f)
        with open(f, encoding="utf-8", newline="") as fh:
            r = list(csv.DictReader(fh, delimiter="\t"))
        self.assertEqual([x["sprava"] for x in r], ["C-7/22", "C-791/19", "C-585/18", "C-26/62"])
        self.assertEqual({k: r[1][k] for k in ("data", "sud", "sklad", "derzhava", "storony", "rubryky", "dopovidach", "gen_advokat", "tekst", "ecli", "celex", "url", "haluzi", "dani")},
                         {"data": "2021-07-15", "sud": "Суд", "sklad": "Велика палата", "derzhava": "POL", "storony": "Commission v Poland", "rubryky": "1.04; 4.02",
                          "dopovidach": "Prechal", "gen_advokat": "Tanchev", "tekst": "текст за пунктами (4 пп., англійською)", "ecli": "ECLI:EU:C:2021:596", "celex": "62019CJ0791",
                          "url": "https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:62019CJ0791", "haluzi": "Незалежність суддів", "dani": "CELLAR"})

    def test_liniia_i_posylannia(self):
        o = self.k("liniia", "C-624/18", "--hlybyna", "2")[0]
        self.assertIn("Лінія практики від C-585/18 (19.11.2019; Суд, п'ята розширена палата, третя палата)\nРішень, що посилаються: 2 безпосередньо, ще 1 — на них (другий рівень)\n"
                      "За роками: 2021 — 1, 2022 — 1, 2023 — 1; Велика палата — 1\n  15.07.2021  C-791/19    Суд, Велика палата; позов про невиконання зобов'язань державою; POL\n"
                      "      Commission v Poland\n      згадує C-585/18 у пп. 2\n  ↳ 01.03.2022  T-100/20    Загальний суд, суддя одноособово; позов про скасування\n      X v Commission\n"
                      "      другий рівень: посилається на рішення першого рівня\n  04.05.2023  C-7/22      Суд, перша палата; преюдиційне звернення\n      Y\n"
                      "      номера C-585/18 у тексті не знайдено (посилання — з метаданих)\n", o)
        self.assertNotIn("T-100/20", self.k("liniia", "C-585/18")[0])
        o = self.k("liniia", "C-585/18", "--tekst", "disciplinary")[0]
        self.assertTrue("після фільтрів — 1" in o and "C-7/22" not in o)
        o = self.k("posylannia", "C-791/19")[0]
        self.assertIn("Посилається на (2):\n  C-585/18     19.11.2019  A. K. v Sąd Najwyższy\n  C-791/19     висновок генерального адвоката (62019CC0791; поза індексом рішень)\n"
                      "\nНа нього посилаються (1, від новіших):\n  T-100/20     01.03.2022  суддя одноособово; X v Commission\n", o)
        o = self.k("posylannia", "C-26/62", "--hlybyna", "2", "--napriam", "vkhidni")[0]
        self.assertNotIn("Посилається на", o)
        self.assertIn("    1 × C-791/19     15.07.2021  Commission v Poland\n    1 × C-7/22 ", o.replace("62022CJ0007", ""))

    def test_vik_i_povnota(self):
        d = lambda dniv: (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=dniv, hours=1)).isoformat()   # noqa: E731
        self.assertIn("УВАГА: індекс старший за 10 днів (11 дн.)", self.k("kartka", "C-7/22", meta={"zibrano": d(11)})[0])
        self.assertNotIn("старший", self.k("kartka", "C-7/22", meta={"zibrano": d(10)})[0])
        for m, r in (({"povnota": {"perelik": {"povne": False, "zbereheno_z_poperednoho": 7}}}, "перелік неповний — 7 рішень"), ({"zvirka_eurlex": {"stan": "ne_perevireno", "prychyna": "WAF"}}, "не перевірено (WAF)"),
                     ({"zvirka_eurlex": {"obirvano": "429"}}, "звірку з EUR-Lex обірвано (429)"), ({"zvirka_eurlex": {"CJ": {"lyshe_eurlex": 3}}}, "є розбіжності")):
            self.assertIn(r, self.k("kartka", "C-7/22", meta=m)[0])
        self.assertNotIn("УВАГА", self.k("kartka", "C-791/19", meta={"povnota": {"perelik": {"povne": True}}, "zvirka_eurlex": {"CJ": {"lyshe_eurlex": 0}}})[0])


    def test_skorochenu_vydachu_nazvano(self):
        """Показано не все — про це сказано; з --vyvid чи коли показано все — ні."""
        f = os.path.join(self.t, "s.tsv")
        for argv, shche in ((("poshuk", "--sud", "C"), 3), (("liniia", "C-624/18", "--hlybyna", "2"), 2)):
            o = self.k(*argv, "--limit", "1")[0]
            self.assertIn(f"\n… ще {shche}; усі — --vyvid", o)
            for dod in (("--limit", "1", "--vyvid", f), ("--limit", str(shche + 1))):
                self.assertNotIn("… ще", self.k(*argv, *dod)[0])
        o = self.k("posylannia", "C-585/18", "--limit", "1")[0]
        self.assertIn("  … ще 1 (--limit)\n", o)
        self.assertNotIn("… ще", self.k("posylannia", "C-585/18", "--limit", "2")[0])
        b = os.path.join(self.t, J.FAILY_CELLAR["T"])
        con = sqlite3.connect(b)
        con.executemany("INSERT INTO punkty VALUES('62020TJ0100', ?, '', ?)", [(n, f"Point {n}.") for n in range(6, 45)])
        con.commit()
        try:
            o, e, _ = self.k("tekst", "T-100/20")
            self.assertIn("Усього 41 пп.; показано перші 40 — решта: --punkty або --vyvid", e)
            self.assertTrue("п. 43. Point 43." in o and "п. 44." not in o)
            g = os.path.join(self.t, "s.txt")
            self.assertNotIn("показано перші", self.k("tekst", "T-100/20", "--vyvid", g)[1])
            with open(g, encoding="utf-8") as fh:
                self.assertIn("п. 44. Point 44.", fh.read())
            con.execute("DELETE FROM punkty WHERE n = 44"); con.commit()
            self.assertNotIn("показано перші", self.k("tekst", "T-100/20")[1])
        finally:
            con.execute("DELETE FROM punkty WHERE n > 5"); con.commit(); con.close()

    def test_poriadok_za_kilkistiu_punktiv(self):
        self.assertEqual(self.spravy("--tekst", "commission OR independent OR control"), ["C-791/19", "T-100/20"])          # більше пунктів зі збігом — вище
        self.assertEqual(self.spravy("--tekst", "commission OR independent OR control", "--sort", "data"), ["T-100/20", "C-791/19"])


class ZIuropa(Osnova):
    IUROPA = True

    def test_kartka_iuropa(self):
        o = self.k("kartka", "C-791/19", meta={"iuropa_rishen": 2, "iuropa_ostannia_data": "2025-06-30"})[0]
        self.assertIn("IUROPA: палата — Grand Chamber; суддів — 17; суддя-доповідач — Prechal; генеральний адвокат — Tanchev\n  Зшито з IUROPA за: ECLI\n  Склад: Lenaerts; Silva\n"
                      "  Процедури й результати: infringement: successful; interim: rejected\n", o)
        self.assertIn("Повний індекс (CELLAR + IUROPA)", o)
        self.assertIn("дані IUROPA — до 30.06.2025", o)
        o = self.k("kartka", "C-585/18")[0]
        self.assertIn("  Зшито з IUROPA за: номер справи й дата (ECLI не збігся); записів IUROPA на цей CELEX: 2 — узято один — реквізити IUROPA (палата, склад, результат) звірити", o)
        self.assertIn("суддя-доповідач у CELLAR і IUROPA різний", o)
        self.assertIn("  Запит: Sąd Najwyższy (POL), від 30.08.2018\n  Тези IUROPA (headnotes, 1): Teza A\n  Предметні ключові слова IUROPA: judges\n", o)
        self.assertIn("IUROPA: рішення немає", self.k("kartka", "C-7/22")[0])

    def test_poshuk_iuropa(self):
        self.assertEqual(self.spravy("--rezultat", "unfounded"), ["T-100/20"])
        self.assertEqual(self.spravy("--slova", "unikalneslovo"), ["C-585/18"])
        o = self.k("poshuk", "--sklad", "rozshyrena")[0]
        self.assertIn("УВАГА: суддя-доповідач CELLAR / IUROPA різний: Rodin / Inshyi — звірити", o)
        self.assertIn("результат: infringement: successful", self.k("liniia", "C-585/18")[0])
        f = os.path.join(self.t, "i.tsv")
        e = self.k("poshuk", "--sud", "C", "--vyvid", f)[1]
        self.assertIn("не публікувати", e)
        with open(f, encoding="utf-8", newline="") as fh:
            r = {x["sprava"]: x for x in csv.DictReader(fh, delimiter="\t")}
        self.assertEqual((r["C-791/19"]["dani"], r["C-791/19"]["zviazok_iuropa"], r["C-7/22"]["zviazok_iuropa"]), (J.DANI_POVNYI, "ECLI", "немає в IUROPA (лише CELLAR)"))


if __name__ == "__main__":
    unittest.main()
