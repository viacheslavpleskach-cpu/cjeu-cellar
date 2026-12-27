"""Збирач і копії бази CELLAR, що відстають (27.12.2026): порожня чи стара відповідь не затирає заповнених полів, сумнівну
групу запитують ще раз; збій звірки з EUR-Lex видно в meta.json із причиною. Без мережі.

Автор: В'ячеслав Плескач
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cellar"))
import eurlex  # noqa: E402
import zbir  # noqa: E402

C = "62024CJ0163"


def riadok(zmineno, celex=C, **k):
    r = {"celex": celex, "ecli": "ECLI:EU:C:2026:722", "data": "2026-09-08", "zmineno": zmineno, "nazva_en": "", "nazva_fr": "",
         **{x: "" for x in zbir.SPYSKY}}
    r.update(k)
    return r


STARA = riadok("2026-09-08T14:18:17")
NOVA = riadok("2026-12-23T12:56:09", nazva_en="Judgment#A v B#Words", sklad="CHAMB_GD_C", dopovidach="Gavalec", rubryky="x")


def tykho():
    return contextlib.redirect_stdout(io.StringIO())


class Kopii(unittest.TestCase):
    def hrupa(self, vidpovidi, poperedni=None, n=1):
        zapyty = []

        def sparql(q):
            zapyty.append(q)
            return vidpovidi[min(len(zapyty), len(vidpovidi)) - 1]
        with patch.object(zbir, "sparql", sparql), patch.object(zbir.time, "sleep", lambda s: None), tykho():
            return zbir.hrupa("62024CJ", n, poperedni or {}), len(zapyty)

    def test_povtor_do_svizhoi_kopii(self):
        z, k = self.hrupa([[STARA], [STARA], [NOVA]])
        self.assertEqual((z[C]["dopovidach"], k), (["Gavalec"], 3))

    def test_povna_vidpovid_bez_povtoru(self):
        self.assertEqual(self.hrupa([[NOVA]])[1], 1)

    def test_stara_pislia_novoi_ne_psuie(self):
        z, _ = self.hrupa([[NOVA, riadok("2026-09-08T14:18:17", "62024CJ0001")], [STARA, riadok("2026-09-09T00:00:00", "62024CJ0001", nazva_fr="Arrêt")]], n=2)
        self.assertEqual((z[C]["nazva_en"], z["62024CJ0001"]["nazva_fr"]), ("Judgment#A v B#Words", "Arrêt"))

    def test_mezha_povtoriv(self):
        z, k = self.hrupa([[STARA]])
        self.assertEqual((k, z[C]["nazva_en"]), (zbir.MAKS_POVTORIV, ""))

    def test_kilkist_ne_zbihaietsia(self):
        with self.assertRaises(SystemExit):
            self.hrupa([[NOVA]], n=2)

    def test_starisha_za_poperednii_perelik(self):
        """Назва є, але дата зміни старіша, ніж у попередньому переліку, — теж копія, що відстає."""
        p = {C: zbir._zapys(NOVA)}
        _, k = self.hrupa([[riadok("2026-09-08T14:18:17", nazva_en="Judgment#A#")], [NOVA]], p)
        self.assertEqual(k, 2)

    def test_davnie_bez_nazvy_ne_povtoriuietsia(self):
        self.assertEqual(self.hrupa([[riadok("2010-01-01", data="1999-01-01")]])[1], 1)

    def test_zlyttia_z_poperednim(self):
        p = zbir._zapys(NOVA)
        p["dovidnyk"] = ["1.04"]
        r = zbir.zlyty_z_poperednim(zbir._zapys(STARA), p)            # відповідь старіша — лишається попередній запис
        self.assertEqual((r["zmineno"], r["sklad"], r["dovidnyk"], r.get("pereneseno")), (NOVA["zmineno"], ["CHAMB_GD_C"], ["1.04"], None))
        r = zbir.zlyty_z_poperednim(zbir._zapys(riadok("2027-01-02T00:00:00", nazva_en="New#title#")), p)  # новіша, але без складу
        self.assertEqual((r["nazva_en"], r["sklad"]), ("New#title#", ["CHAMB_GD_C"]))
        self.assertEqual(r["pereneseno"], ["sklad", "dopovidach", "rubryky"])
        r = zbir.zlyty_z_poperednim(zbir._zapys(riadok("2027-01-03T00:00:00", nazva_en="n", sklad="CHAMB_03_C", dopovidach="Rodin", rubryky="y")), r)
        self.assertEqual((r["sklad"], "pereneseno" in r), (["CHAMB_03_C"], False))

    def test_katehorii_ne_zatyraiutsia(self):
        z = {C: dict(zbir._zapys(NOVA), dovidnyk=["1.04"], predmet=["A"])}
        n = []

        def sparql(q):
            n.append(1)
            return [{"celex": C, "dovidnyk": "", "predmet": "B"}]
        with patch.object(zbir, "sparql", sparql), tykho():
            zbir.dodaty_katehorii(z)
        self.assertEqual((z[C]["dovidnyk"], z[C]["predmet"], len(n)), (["1.04"], ["B"], 1))
        z = {C: zbir._zapys(NOVA)}                                       # рубрики є, а коду немає — запитати ще раз
        vidp = iter(["", "4.02"])
        with patch.object(zbir, "sparql", lambda q: [{"celex": C, "dovidnyk": next(vidp), "predmet": ""}]), tykho():
            zbir.dodaty_katehorii(z)
        self.assertEqual(z[C]["dovidnyk"], ["4.02"])


class ZbiiZvirky(unittest.TestCase):
    def test_prychyna_v_meta(self):
        with tempfile.TemporaryDirectory() as t:
            m, p, s = (os.path.join(t, x) for x in ("meta.json", "p.json", "s.md"))
            json.dump({"rishen": 5, "zvirka_eurlex": {"stan": "ne_perevireno"}}, open(m, "w"))
            json.dump({"chas": "2026-12-20T14:11:00Z"}, open(p, "w"))
            with patch.dict(os.environ, {"GITHUB_ACTIONS": "true", "GITHUB_STEP_SUMMARY": s}), contextlib.redirect_stdout(io.StringIO()) as v:
                eurlex.zapysaty_zbii(m, "не XML (HTTP 202): b''", p)
            r = json.load(open(m))
            self.assertEqual(r["rishen"], 5)
            z = r["zvirka_eurlex"]
            self.assertEqual((z["stan"], z["ostannia_vdala"]), ("ne_perevireno", "2026-12-20T14:11:00Z"))
            self.assertIn("HTTP 202", z["prychyna"])
            self.assertIn("::warning", v.getvalue())
            self.assertIn("2026-12-20", open(s).read())

    def test_porozhnia_vidpovid_z_kodom_http(self):
        class V(io.BytesIO):
            status, headers = 202, {"x-amzn-waf-action": "challenge", "content-type": "text/html"}

            def geturl(self):
                return eurlex.ADRESA
        with patch.dict(os.environ, {"EURLEX_KORYSTUVACH": "koryst1", "EURLEX_PAROL": "taiemnyi1"}), \
                patch.object(eurlex.urllib.request, "urlopen", lambda *a, **k: V(b"")):
            with self.assertRaises(eurlex.PomylkaEurlex) as e:
                eurlex.Klient(interval=0).zapyt("DN = 62019CJ0791")
        self.assertIn("HTTP 202", str(e.exception))
        self.assertIn("x-amzn-waf-action: challenge", str(e.exception))
        self.assertNotIn("taiemnyi1", str(e.exception))


if __name__ == "__main__":
    unittest.main()
