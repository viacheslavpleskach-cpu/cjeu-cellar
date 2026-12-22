"""Перевірка й заміна локального комплекту (cjeu.py 1.5.3): коли звертатися до мережі, відмова від непридатного випуску,
замок на час заміни, дозавантаження текстів пунктів.

Автор: В'ячеслав Плескач. 22.12.2026. Без мережі. Місця, де, за мутаційною перевіркою перед раундом 5 аудиту практики,
вади в коді не помічав жоден тест.
"""
import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_zamok as z  # noqa: E402

BAZA = "cellar-meta.sqlite.gz"


class Kesh(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.m = z.modul(os.path.join(t.name, "k"))
        self.addCleanup(lambda: self.m._zamok_keshu and self.m._zamok_keshu[1].close())
        self.zapyty = []

    def onovyty(self, fajly, **kw):
        """→ (результат або текст зупинки, журнал); self.zapyty — файли, по які зверталися."""
        self.zapyty = []

        def urlopen(req, timeout=None):
            n = req.full_url.rsplit("/", 1)[1]
            self.zapyty.append(n)
            if fajly is None or n not in fajly:
                raise OSError("немає мережі")
            return contextlib.closing(io.BytesIO(fajly[n]))
        with patch.object(self.m.urllib.request, "urlopen", urlopen), contextlib.redirect_stderr(io.StringIO()) as e, \
                contextlib.redirect_stdout(io.StringIO()) as o:
            try:
                r = self.m.onovyty(**kw)
            except SystemExit as x:
                r = f"зупинка: {x}"
        return r, e.getvalue() + o.getvalue()

    def baza(self):
        import sqlite3
        c = sqlite3.connect(self.m.shliakh("meta"))
        try:
            return c.execute("SELECT v FROM rishennia").fetchone()[0]
        finally:
            c.close()

    def test_koly_zvertatysia_do_merezhi(self):
        v1, v2 = z.vypusk("v1"), z.vypusk("v2")
        self.onovyty(v1)
        self.assertEqual(sorted(self.zapyty), sorted([BAZA, "meta.json"]))
        self.onovyty(v2)                                        # щойно перевірено — без мережі
        self.assertEqual((self.zapyty, self.baza()), ([], "v1"))
        self.onovyty(v1, prymusovo=True)                        # примусово
        self.assertIn("meta.json", self.zapyty)
        davno = time.time() - 3600
        os.utime(os.path.join(self.m.KESH, ".perevireno"), (davno, davno))
        self.onovyty(v1)                                        # строк минув, випуск той самий — лише meta.json
        self.assertEqual(self.zapyty, ["meta.json"])
        os.utime(os.path.join(self.m.KESH, ".perevireno"), (davno, davno))
        self.onovyty(v2)
        self.assertEqual((self.baza(), self.m.lok_meta()["zibrano"]), ("v2", "v2"))

    def test_neprydatnyi_vypusk(self):
        v1, v2 = z.vypusk("v1"), z.vypusk("v2")
        bez_sha = json.dumps({"zibrano": "v2", "fajly": {"cellar-meta.sqlite.gz": {}}}).encode()
        for nazva, zlyi in (("інший вміст", {**v2, BAZA: v1[BAZA]}), ("обрізаний", {**v2, BAZA: v2[BAZA][:-20]}),
                            ("без SHA-256", {**v2, "meta.json": bez_sha}), ("без файла", {"meta.json": v2["meta.json"]})):
            with self.subTest(nazva):
                import shutil
                shutil.rmtree(self.m.KESH, ignore_errors=True)
                self.m._zamok_keshu = self.m._zamok_keshu and self.m._zamok_keshu[1].close()
                r, _ = self.onovyty(zlyi)
                self.assertIn("зупинка", str(r))
                self.assertFalse(os.path.exists(self.m.shliakh("meta")))
                self.onovyty(v1)
                r, log = self.onovyty(zlyi, prymusovo=True)
                self.assertNotIn("зупинка", str(r))
                self.assertTrue(r)
                self.assertIn("не активовано", log)
                self.assertEqual((self.baza(), self.m.lok_meta()["zibrano"]), ("v1", "v1"))
                self.assertEqual([x for x in os.listdir(self.m.KESH) if x.endswith((".tmp", ".novyi", ".xz", ".gz"))], [])

    def test_bez_merezhi(self):
        r, _ = self.onovyty(None)
        self.assertTrue(r is False or "зупинка" in str(r), r)
        self.onovyty(z.vypusk("v1"))
        r, log = self.onovyty(None, prymusovo=True)
        self.assertTrue(r and "зупинка" not in str(r), r)
        self.assertIn("працюю з локальним індексом", log)

    def test_stan_ne_slovnyk(self):
        """Рецензія раунду 5, Н25 (reg5.py, test_25_*): зіпсований чи не той JSON у lokalni.json — кешу не довіряти, з
        мережею — цілий випуск."""
        v1 = z.vypusk("v1")
        for vmist in ("", "{", "[]", "null", '"text"', "3"):
            with self.subTest(vmist=vmist):
                self.onovyty(v1, prymusovo=True)
                with open(os.path.join(self.m.KESH, "lokalni.json"), "w", encoding="utf-8") as f:
                    f.write(vmist)
                self.assertEqual(self.m.lok_stan(), {})
                r, _ = self.onovyty(v1, prymusovo=True)
                self.assertNotIn("зупинка", str(r))
                self.assertEqual(self.baza(), "v1")
                self.assertTrue(self.m.lok_stan())

    def test_vidbytok_onovliuietsia(self):
        """Змінився лише час файла: SHA-256 перераховується один раз, далі — за розміром і часом."""
        self.onovyty(z.vypusk("v1"))
        os.utime(self.m.shliakh("meta"), (1, 1))
        with patch.object(self.m, "sha_failu", wraps=self.m.sha_failu) as s:
            for _ in range(2):
                self.assertTrue(self.onovyty(None)[0])
                self.assertEqual(self.zapyty, [])
        self.assertEqual(s.call_count, 1)

    @unittest.skipUnless(importlib.util.find_spec("fcntl"), "потрібен fcntl")
    def test_zamok_pid_chas_zaminy(self):
        """Поки комплект замінюють, замок виключний; після повернення чи зупинки — спільний."""
        import fcntl

        def vilnyi(vyd):
            with open(os.path.join(self.m.KESH, ".zamok"), "a+b") as f:
                try:
                    fcntl.flock(f, vyd | fcntl.LOCK_NB)
                    return True
                except OSError:
                    return False
        pid_chas, sproba = [], self.m.zavantazhyty_gz

        def zavantazhyty(*a, **k):
            pid_chas.append(vilnyi(fcntl.LOCK_SH))
            return sproba(*a, **k)
        with patch.object(self.m, "zavantazhyty_gz", zavantazhyty):
            for fajly in (z.vypusk("v1"), {"meta.json": z.vypusk("v2")["meta.json"]}):
                self.onovyty(fajly, prymusovo=True)
                self.assertEqual((vilnyi(fcntl.LOCK_SH), vilnyi(fcntl.LOCK_EX)), (True, False))
        self.assertEqual(set(pid_chas), {False})

    def test_dozavantazhennia_chastyny(self):
        """Тексти пунктів суду C: беруться один раз; якщо при цьому активовано новий випуск — зупинка."""
        def z_punktamy(mitka):
            v = z.vypusk(mitka)
            m = json.loads(v["meta.json"])
            n = self.m.FAILY_CELLAR["C"] + ".gz"
            m["fajly"][n] = {"sha256": z.hashlib.sha256(v[BAZA]).hexdigest()}
            return {**v, "meta.json": json.dumps(m).encode(), n: v[BAZA]}, n
        (v1, n), (v2, _) = z_punktamy("v1"), z_punktamy("v2")
        self.onovyty(v1)
        with patch.object(self.m, "onovyty", self.m.onovyty):
            spravzhnii = self.m.onovyty
            for fajly, ochik in ((v1, [n]), (v1, [])):
                self.zapyty = []
                self.m.onovyty = lambda **k: (setattr(self.m, "onovyty", spravzhnii), self.m.potribni_punkty(["C"]))[1]
                self.assertIsNone(self.onovyty(fajly)[0])
                self.assertEqual([x for x in self.zapyty if x != "meta.json"], ochik)
            os.remove(self.m.shliakh("C"))
            os.utime(os.path.join(self.m.KESH, ".perevireno"), (1, 1))
            self.m.onovyty = lambda **k: (setattr(self.m, "onovyty", spravzhnii), self.m.potribni_punkty(["C"]))[1]
            self.assertIn("повторіть команду", str(self.onovyty(v2)[0]))

    def test_povnyi_indeks_nedostupnyi(self):
        """Режим auto: повний індекс перестав відкриватися, локального немає — далі шар CELLAR, і це запам'ятано; режим
        povnyi — зупинка."""
        korin = self.m.KESH
        for zapyt in ("povnyi", "auto"):
            with self.subTest(zapyt=zapyt), patch.dict(os.environ, {"CJEU_DZHERELO": zapyt}), \
                    patch.object(self.m, "gh", side_effect=RuntimeError("404")):
                self.m.REZHYM, self.m.FAILY = "povnyi", self.m.FAILY_POVNYI
                self.m.KESH = os.path.join(korin, "povnyi")
                r, log = self.onovyty(z.vypusk("v1"))
                if zapyt == "povnyi":
                    self.assertIn("зупинка", str(r))
                    self.assertFalse(os.path.exists(os.path.join(korin, "rezhym.json")))
                else:
                    self.assertEqual((r["zibrano"], self.baza(), self.m.REZHYM, self.m.KESH), ("v1", "v1", "cellar", korin))
                    self.assertIn("працюю з шаром CELLAR", log)
                    with open(os.path.join(korin, "rezhym.json"), encoding="utf-8") as f:
                        self.assertEqual(json.load(f)["rezhym"], "cellar")

    def test_stara_baza_lyshe_z_poperedzhenniam(self):
        """Новий випуск не активовано — попередження в КОЖНОМУ наступному запуску, а не лише в першому: до 1.5.5 позначка
        «перевірено» ставилася до активації, і попередній індекс далі читався мовчки (CJEU_PEREVIRKA_KHV, типово 10 хв)."""
        v1, v2 = z.vypusk("v1"), z.vypusk("v2")
        for prymusovo in (False, True):
            for nazva, zlyi in (("обрив бази", {**v2, BAZA: v2[BAZA][:-20]}), ("без файла", {"meta.json": v2["meta.json"]})):
                with self.subTest(nazva, prymusovo=prymusovo):
                    self.onovyty(v1, prymusovo=True)
                    if not prymusovo:
                        os.utime(os.path.join(self.m.KESH, ".perevireno"), (1, 1))
                    for zapusk in (1, 2, 3):
                        r, log = self.onovyty(zlyi, prymusovo=prymusovo and zapusk == 1)
                        self.assertTrue(r and "зупинка" not in str(r), r)
                        self.assertIn("не активовано", log, f"запуск {zapusk} — без попередження")
                        self.assertEqual(self.baza(), "v1")
                    r, log = self.onovyty(v2)
                    self.assertEqual((self.baza(), "не активовано" in log), ("v2", False))
                    self.assertEqual(self.onovyty(None)[1], "")       # щойно активовано — без звернення до мережі

    def test_meta_vypusku_ne_toho_typu(self):
        """meta.json випуску — рядок, число, список чи словник із частинами не того типу: як недоступний випуск (з попереднім
        комплектом — попередження щоразу, без нього — зупинка чи відмова), а не AttributeError; так само локальний meta.json."""
        v1, v2 = z.vypusk("v1"), z.vypusk("v2")
        m = json.loads(v2["meta.json"])
        for vmist in ('"text"', "3", "[]", "[1]", "null", "true", "{}", "", "{", {**m, "zibrano": 5}, {**m, "fajly": "x"}, {**m, "fajly": ["x"]}, {**m, "fajly": {BAZA: "x"}}, {**m, "fajly": {BAZA: {**m["fajly"][BAZA], "bait": "x"}}}):
            vmist = vmist if isinstance(vmist, str) else json.dumps(vmist)
            with self.subTest(vmist=vmist[:60]):
                import shutil
                shutil.rmtree(self.m.KESH, ignore_errors=True)
                self.m._zamok_keshu = self.m._zamok_keshu and self.m._zamok_keshu[1].close()
                zlyi = {**v2, "meta.json": vmist.encode()}
                r, _ = self.onovyty(zlyi)
                self.assertTrue(r is False or "зупинка" in str(r), r)
                self.onovyty(v1)
                os.utime(os.path.join(self.m.KESH, ".perevireno"), (1, 1))
                for _ in range(2):
                    r, log = self.onovyty(zlyi)
                    self.assertTrue(r and "зупинка" not in str(r), r)
                    self.assertIn("працюю з локальним індексом", log)
                    self.assertEqual(self.baza(), "v1")
                with open(os.path.join(self.m.KESH, "meta.json"), "w", encoding="utf-8") as f:
                    f.write(vmist)
                self.assertIsNone(self.m.lok_meta())
                self.assertNotIn("зупинка", str(self.onovyty(v1)[0]))
                self.assertEqual((self.baza(), self.m.lok_meta()["zibrano"]), ("v1", "v1"))

    def test_kesh_zhyvo(self):
        """Кеш zhyvo: порожній, обрізаний чи зіпсований файл — як відсутній; тимчасовий файл — свій у кожного процесу (1.5.5)."""
        d = {"a": "текст " * 3000, "b": list(range(3000))}
        nazvy, zamina = [], os.replace

        def replace(src, dst):
            nazvy.append(os.path.basename(src))
            zamina(src, dst)
        for pid in (111, 222):
            with patch.object(self.m.os, "getpid", lambda p=pid: p), patch.object(self.m.os, "replace", replace):
                self.m.kesh_zhyvo("62019CJ0896", "eng", d)
        self.assertEqual(len(set(nazvy)), 2, nazvy)
        self.assertEqual(self.m.kesh_zhyvo("62019CJ0896", "eng"), d)
        p = os.path.join(self.m.KESH, "zhyvo", "62019CJ0896.eng.json.gz")
        with open(p, "rb") as f:
            b = f.read()
        for vmist in (b"", b[:len(b) // 2], b[:-4], b"text", b[:100] + bytes(50) + b[150:]):
            with self.subTest(dovzhyna=len(vmist)):
                with open(p, "wb") as f:
                    f.write(vmist)
                self.assertIsNone(self.m.kesh_zhyvo("62019CJ0896", "eng"))
        davno = time.time() - self.m.KESH_ZHYVO_GOD * 3600 - 60
        self.m.kesh_zhyvo("62019CJ0896", "eng", d)
        os.utime(p, (davno, davno))
        self.assertIsNone(self.m.kesh_zhyvo("62019CJ0896", "eng"))


if __name__ == "__main__":
    unittest.main()
