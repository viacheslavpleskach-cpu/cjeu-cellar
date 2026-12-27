"""Офлайн-тести cellar/portsii.py — порції українського перекладу (без мережі; повний шлях — у тимчасовій копії репозиторію).

Автор: В'ячеслав Плескач
"""
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest

KORIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(KORIN, 'cellar'))
import portsii as s  # noqa: E402

VSTUP = 'On those grounds, the Court (Third Chamber) hereby rules: '


class Dopomizhni(unittest.TestCase):
    def test_podil(self):
        t = ''.join(f'{i}w|рядок {i}\n' for i in range(300))
        ch = s.podilyty(t, 1000)
        self.assertEqual(''.join(ch), t)                                    # нічого не загублено, рядки цілі
        self.assertTrue(all(len(x.encode()) <= 1000 and x.endswith('\n') for x in ch))
        self.assertEqual(len(s.podilyty('а' * 900 + '\nб\n', 1000)), 2)      # довший за межу рядок — окремо, а не розрізано

    def test_vybirka(self):
        od = [{'t': 'w', 'o': 'x' * 500}] + [{'t': 'r', 'o': 'y' * n} for n in (10, 90, 40)] + [{'t': 'w', 'o': 'z'}] * 5
        v = s.vybirka(od, 78, 4)
        self.assertEqual(v, s.vybirka(od, 78, 4))
        self.assertEqual((v[0], len(v), len(set(v))), (3, 4, 4))             # спершу найдовший пункт, без повторів
        self.assertEqual(s.vybirka([], 78, 4), [])
        self.assertEqual(sorted(s.vybirka(od[:2], 1, 9)), [1, 2])


class PovnyiShliakh(unittest.TestCase):
    """pidhotuvaty → zvesty → zvirka → komit на трьох рішеннях."""

    def setUp(self):
        self.t = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.t)
        self.repo, self.rob = os.path.join(self.t, 'repo'), os.path.join(self.t, 'robota')
        os.makedirs(os.path.join(self.repo, 'cellar', 'pamiat_perekladu'))
        os.makedirs(os.path.join(self.repo, 'tests'))
        shutil.copy(os.path.join(KORIN, 'cjeu.py'), self.repo)
        for f in ('pereklad.py', 'portsii.py'):
            shutil.copy(os.path.join(KORIN, 'cellar', f), os.path.join(self.repo, 'cellar'))
        for f in ('terminy.tsv', 'makrosy.tsv', 'skorochennia.tsv'):
            shutil.copy(os.path.join(KORIN, 'cellar', 'pamiat_perekladu', f), os.path.join(self.repo, 'cellar', 'pamiat_perekladu'))
        for f in ('slovnyk.tsv', 'punkty.jsonl', 'nazvy.tsv'):
            open(os.path.join(self.repo, 'cellar', 'pamiat_perekladu', f), 'w').close()
        self.pyshy_test(True)
        self.meta = os.path.join(self.t, 'meta.sqlite')
        c = sqlite3.connect(self.meta)
        c.execute('CREATE TABLE rishennia (celex, data, storony, kliuchovi_slova, rezoliutyvna, dopovidach, znachennia_ua)')
        c.execute('CREATE TABLE posylannia (z, na)')
        c.executemany('INSERT INTO rishennia VALUES (?,?,?,?,?,?,?)', [
            ('62020CJ0001', '2021-01-01', 'A v B', 'Rule of law', VSTUP + 'Article 2 TEU applies.', '', '|3|'),
            ('62020CJ0002', '2021-01-02', 'C v D', 'Aid scheme', '', '', '|2|'),
            ('62020CJ0003', '2021-01-03', 'E v F', 'Milk', '', '', '|2|')])
        c.executemany('INSERT INTO posylannia VALUES (?,?)', [('x', '62020CJ0003')])
        c.commit()
        c.close()
        self.git('init', '-q')
        self.git('config', 'user.name', s.AVTOR)
        self.git('config', 'user.email', 'a@example.com')
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'start')

    def pyshy_test(self, dobre):
        with open(os.path.join(self.repo, 'tests', 'test_a.py'), 'w') as f:
            f.write(f'import unittest\nclass A(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue({dobre})\n')

    def git(self, *k):
        return subprocess.run(['git', '-C', self.repo, *k], capture_output=True, text=True, check=True).stdout.strip()

    def kom(self, *k):
        k += (('--robota', self.rob) if k[0] not in ('lyshylosia', 'zvedennia') else ()) + (('--meta', self.meta) if k[0] not in ('zvesty', 'zvirka') else ())
        return subprocess.run([sys.executable, '-B', '-I', os.path.join(self.repo, 'cellar', 'portsii.py'), *k], capture_output=True, text=True)

    def pyshy(self, f, t):
        with open(os.path.join(self.rob, f), 'w', encoding='utf-8') as h:
            h.write(t)

    def test_use(self):
        r = self.kom('pidhotuvaty', '78', '--rishen', '1')
        self.assertIn('значення 1 і 3', r.stdout, r.stderr)                  # менш цитоване, але спершу значення 1 і 3
        with open(os.path.join(self.rob, 'p78_1.txt'), encoding='utf-8') as f:
            self.assertIn('1w|Rule of law\n2r|Article 2 TEU applies.', f.read())
        self.assertNotEqual(self.kom('pidhotuvaty', '78').returncode, 0)     # не затирає підготовленого
        self.pyshy('p78_ua_1.txt', '1|Верховенство права\n')
        r = self.kom('zvesty', '78')
        self.assertEqual(r.returncode, 1)
        self.assertIn('не в пам’яті: 2', r.stdout)
        self.assertIn('бракує 2', self.kom('komit', '78').stderr)
        self.pyshy('p78_ua_2.txt', '2|Стаття 3 ДЄС застосовується.\n')       # хибне число — не додається
        self.assertEqual(self.kom('zvesty', '78').returncode, 1)
        self.pyshy('p78_ua_2.txt', '1|Панування права\n2|Стаття 2 ДЄС застосовується.\n')
        self.assertIn('двічі перекладено: 1', self.kom('zvesty', '78').stderr)
        self.pyshy('p78_ua_2.txt', '2|Стаття 2 ДЄС застосовується.\n')
        self.assertEqual(self.kom('zvesty', '78').returncode, 0)
        self.assertIn('→ Стаття 2 ДЄС застосовується.', self.kom('zvirka', '78').stdout)
        self.pyshy_test(False)
        r = self.kom('komit', '78')
        self.assertIn('тести не пройшли', r.stderr)
        self.pyshy_test(True)
        r = self.kom('komit', '78')
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('усе українською: 1 з 3, лишилося 2', r.stdout)
        self.assertEqual(self.git('log', '-1', '--format=%an|%s'), f'{s.AVTOR}|Переклад для Judex: порція 78 — 1 рішень')
        self.assertTrue(all(x.startswith(s.PAMIAT) for x in self.git('show', '--name-only', '--format=').split()))
        r = self.kom('pidhotuvaty', '79', '--rishen', '1')                   # далі — решта, найцитованіше першим
        self.assertIn('решта', r.stdout)
        with open(os.path.join(self.rob, 'p79_1.txt'), encoding='utf-8') as f:
            self.assertIn('1w|Milk', f.read())

    def test_vychytka(self):
        pam = os.path.join(self.repo, 'cellar', 'pamiat_perekladu')
        with open(os.path.join(pam, 'slovnyk.tsv'), 'w', encoding='utf-8') as f:
            f.write('Aid scheme\tПрограма допомоги\nMilk\tМолоко\nRule of law\tПанування права\n')
        with open(os.path.join(pam, 'punkty.jsonl'), 'w', encoding='utf-8') as f:
            f.write('{"o": "Article 2 TEU applies.", "u": "Статтю 2 ДЄС застосовується."}\n')
        self.assertIn('значення 1 і 3: лишилося 2 з 2 одиниць', self.kom('lyshylosia').stdout)
        self.assertIn('одиниць 2, рішень 1', self.kom('vychytka', '1', '--kb', '0').stdout)
        self.assertIn('одиниць 4, рішень 3', self.kom('vychytka', '1', '--zanovo').stdout)
        self.assertNotEqual(self.kom('vychytka', '1').returncode, 0)         # не затирає виданого
        with open(os.path.join(self.rob, 'v1_1.txt'), encoding='utf-8') as f:
            t = f.read()
        self.assertIn('[1, 3]', t.splitlines()[0])                           # спершу значення 1 і 3
        self.assertIn('1w|Rule of law\n  = Панування права\n2r|Article 2 TEU applies.\n  = Статтю 2 ДЄС', t)
        self.pyshy('v1_ua.txt', '1|Верховенство права\n2:немає такого=>щось\n')
        self.assertIn('трапляється 0 раз', self.kom('vychytano', '1').stderr)
        self.assertFalse(os.path.exists(os.path.join(pam, 'vychytano.txt')))  # помилка — нічого не записано
        self.pyshy('v1_ua.txt', '1|Верховенство права\n2:Статтю=>Стаття\n')
        r = self.kom('vychytano', '1', '--krim', '3')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('виправлено 2, без позначки: 3', r.stdout)
        self.assertIn('значення 1 і 3: лишилося 0 з 2 одиниць', r.stdout)
        with open(os.path.join(pam, 'punkty.jsonl'), encoding='utf-8') as f:
            self.assertIn('Стаття 2 ДЄС застосовується.', f.read())
        r = self.kom('komit', '1', '--vychytka')
        self.assertIn('виправлено 2', r.stdout, r.stderr)
        self.assertEqual(self.git('log', '-1', '--format=%an'), s.AVTOR)
        self.kom('vychytka', '2')
        self.assertEqual(len(s.odynytsi(os.path.join(self.rob, 'v2.jsonl'))), 1)      # лишилася тільки відкладена
        with open(os.path.join(pam, 'slovnyk.tsv'), encoding='utf-8') as f:
            t = f.read()
        with open(os.path.join(pam, 'slovnyk.tsv'), 'w', encoding='utf-8') as f:      # переклад змінено після вичитки
            f.write(t.replace('Верховенство права', 'Верховенства права'))
        self.assertIn('значення 1 і 3: лишилося 1 з 2 одиниць', self.kom('lyshylosia').stdout)

    def test_vybirka(self):
        pam = os.path.join(self.repo, 'cellar', 'pamiat_perekladu')
        with open(os.path.join(pam, 'slovnyk.tsv'), 'w', encoding='utf-8') as f:
            f.write('Aid scheme\tПрограма допомоги\nMilk\tМолоко\nRule of law\tПанування права\n')
        self.assertIn('одиниць 1,', self.kom('vychytka', '5', '--vybirka', '1').stdout)
        od = s.odynytsi(os.path.join(self.rob, 'v5.jsonl'))
        self.assertNotIn('Rule of law', [x['o'] for x in od])                # значення 1 і 3 — лише суцільна вичитка
        self.assertIn('одиниць 1,', self.kom('vychytka', '5', '--vybirka', '1', '--zanovo').stdout)
        self.assertEqual(od, s.odynytsi(os.path.join(self.rob, 'v5.jsonl')))  # той самий номер — та сама вибірка
        self.assertIn('одиниць 2,', self.kom('vychytka', '6', '--vybirka', '9').stdout)
        self.pyshy('v6_ua.txt', '1|Молоко або сир\n')
        for _ in range(2):                                                    # повторний запуск підсумку не подвоює
            r = self.kom('vychytano', '6')
        self.assertIn('виправлено 1 з 2 — 50.0 %', r.stdout, r.stderr)
        with open(os.path.join(pam, 'vybirka.tsv'), encoding='utf-8') as f:
            self.assertEqual(f.read().splitlines()[1], '6\t2\t1\t0\t0\tрешта')
        self.assertIn('решта: лишилося 0 з 2', r.stdout)
        self.assertIn('вибірка, решта, фрагменти ключових слів: виправлено 1 з 2', r.stdout)
        r = self.kom('vychytka', '7', '--vybirka', '9', '--hrupa', '13', '--typ', 'w')       # вибірка фрагментів значення 1 і 3
        self.assertEqual([x['o'] for x in s.odynytsi(os.path.join(self.rob, 'v7.jsonl'))], ['Rule of law'], r.stderr)
        r = self.kom('vychytano', '7')
        self.assertIn('вибірка, значення 1 і 3, фрагменти ключових слів: виправлено 0 з 1', r.stdout, r.stderr)
        self.assertIn('вибірка, решта, фрагменти ключових слів: виправлено 1 з 2', r.stdout)
        with open(os.path.join(pam, 'vybirka.tsv'), 'w', encoding='utf-8') as f:             # записи до 1.3.0 — без групи
            f.write('# …\n4\t206\t3\t94\t5\n')
        self.assertIn('вибірка, решта, пункти резолютивних частин: виправлено 5 з 94', self.kom('lyshylosia').stdout)
        a, b = s.mezhi(7, 450)
        self.assertTrue(0.7 < a < 0.8 and 3.1 < b < 3.2, (a, b))

    def test_vychytka_typ(self):
        pam = os.path.join(self.repo, 'cellar', 'pamiat_perekladu')
        with open(os.path.join(pam, 'slovnyk.tsv'), 'w', encoding='utf-8') as f:
            f.write('Aid scheme\tПрограма допомоги\nRule of law\tВерховенство права\n')
        with open(os.path.join(pam, 'punkty.jsonl'), 'w', encoding='utf-8') as f:
            f.write('{"o": "Article 2 TEU applies.", "u": "Стаття 2 ДЄС застосовується."}\n')
        self.assertIn('пунктів — 1, фрагментів — 1', self.kom('lyshylosia').stdout.splitlines()[0])
        self.kom('vychytka', '1', '--typ', 'r')
        self.assertEqual({x['t'] for x in s.odynytsi(os.path.join(self.rob, 'v1.jsonl'))}, {'r'})

    def test_vychytka_zminene(self):
        pam = os.path.join(self.repo, 'cellar', 'pamiat_perekladu', 'slovnyk.tsv')
        for u in ('Панування права', 'Верховенство права'):                  # переклад змінив інший чат, доки частину читали
            with open(pam, 'w', encoding='utf-8') as f:
                f.write(f'Rule of law\t{u}\n')
            if u.startswith('П'):
                self.kom('vychytka', '1')
        r = self.kom('vychytano', '1')
        self.assertIn('без позначки: 1', r.stdout)
        self.assertEqual(r.returncode, 1)

    def test_zvedennia(self):
        pam = os.path.join(self.repo, 'cellar', 'pamiat_perekladu')
        def chytaty(f):
            with open(os.path.join(pam, f), encoding='utf-8') as h:
                return h.read()
        with open(os.path.join(pam, 'slovnyk.tsv'), 'w', encoding='utf-8') as f:
            f.write('Milk\tМолоко\nRule of law\tПанування права\n')
        with open(os.path.join(pam, 'punkty.jsonl'), 'w', encoding='utf-8') as f:     # вичитка бачить «Azot», а в пам'яті — ‘Azot’
            f.write('{"o": "Article 2 TEU applies to ‘Azot’.", "u": "Панування ‘Azot’ у статті 2 ДЄС."}\n')
        c = sqlite3.connect(self.meta)
        c.execute('UPDATE rishennia SET rezoliutyvna = ? WHERE celex = ?', (VSTUP + 'Article 2 TEU applies to ‘Azot’.', '62020CJ0001'))
        c.commit()
        c.close()
        self.kom('vychytka', '1')
        self.kom('vychytano', '1')
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'vychytano')
        os.makedirs(self.rob, exist_ok=True)
        z = os.path.join(self.rob, 'z.tsv')
        self.pyshy('z.tsv', '# коментар\nRule|Article\t(?i)\\bпанування( |$)\t{в}ерховенство\\1\nMilk\tКефір\tМолоко\n')
        bulo = chytaty('slovnyk.tsv')
        r = self.kom('zvedennia', z)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('записів змінилося б: 2', r.stdout)
        self.assertIn('правило 2: 0 — нічого не знайдено', r.stdout)
        self.assertEqual(chytaty('slovnyk.tsv'), bulo)                       # без --zapysaty нічого не змінено
        self.assertIn('лише разом', self.kom('zvedennia', z, '--opys', 'x').stderr)
        r = self.kom('zvedennia', z, '--zapysaty', '--opys', 'Переклад: верховенство')
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('позначок вичитаного перенесено: 2', r.stdout)
        self.assertIn('Rule of law\tВерховенство права', chytaty('slovnyk.tsv'))
        self.assertIn('значення 1 і 3: лишилося 0 з 2 одиниць', self.kom('lyshylosia').stdout)
        self.assertEqual(self.git('log', '-1', '--format=%an|%s'), s.AVTOR + '|Переклад: верховенство')
        self.assertEqual(self.git('status', '--porcelain', '--', 'cellar'), '')

    def test_zvedennia_vidmova(self):
        """Заміна, що змінює число чи напрям висновку, не вноситься; хибний рядок правил і чужі зміни зупиняють команду."""
        pam = os.path.join(self.repo, 'cellar', 'pamiat_perekladu', 'punkty.jsonl')
        with open(pam, 'w', encoding='utf-8') as f:
            f.write('{"o": "Article 2 TEU applies.", "u": "Стаття 2 ДЄС застосовується."}\n')
        os.makedirs(self.rob, exist_ok=True)
        z = os.path.join(self.rob, 'z.tsv')
        self.pyshy('z.tsv', 'TEU\tСтаття 2\tСтаття 3\n')
        self.assertIn('незакомічені зміни', self.kom('zvedennia', z, '--zapysaty', '--opys', 'x').stderr)
        r = self.kom('zvedennia', z, '--zapysaty')
        self.assertEqual(r.returncode, 1)
        self.assertIn('НЕ ЗМІНЕНО [числа', r.stdout)
        with open(pam, encoding='utf-8') as f:
            self.assertIn('Стаття 2 ДЄС', f.read())
        for pohano in ('TEU\tа\n', 'TEU\t(\tб\n', '\n'):
            self.pyshy('z.tsv', pohano)
            self.assertNotEqual(self.kom('zvedennia', z).returncode, 0, pohano)

    def test_tsykl(self):
        """Одна команда: виправлення → коміт → зведення → коміт → наступна частина; невдале зведення відкочується, повтор не дублює коміту."""
        pam = os.path.join(self.repo, 'cellar', 'pamiat_perekladu')
        def chytaty(f):
            with open(os.path.join(pam, f), encoding='utf-8') as h:
                return h.read()
        with open(os.path.join(pam, 'slovnyk.tsv'), 'w', encoding='utf-8') as f:
            f.write('Aid scheme\tПрограма допомоги\nMilk\tМолоко\nRule of law\tПанування права\n')
        with open(os.path.join(pam, 'punkty.jsonl'), 'w', encoding='utf-8') as f:
            f.write('{"o": "Article 2 TEU applies.", "u": "Стаття 2 ДЄС застосовується."}\n')
        self.git('commit', '-q', '-am', 'pamiat')
        self.kom('vychytka', '1', '--kb', '0')
        z, d = os.path.join(self.rob, 'z.tsv'), os.path.join(self.rob, 't.tsv')
        self.pyshy('v1_ua.txt', '1|Верховенство права\n')
        self.pyshy('z.tsv', 'Milk\tМолоко\tМолоко сире\n')
        self.pyshy('t.tsv', 'Aid scheme\tПрограма допомоги\tСхема допомоги\n')   # нове правило суперечить пам'яті — зведення не пройде
        self.assertIn('лише разом', self.kom('tsykl', '1', '--pravyla', z).stderr)
        k = ('tsykl', '1', '--dali', '2', '--pravyla', z, '--opys', 'Переклад: молоко', '--terminy', d)
        r = self.kom(*k)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('ЗВЕДЕННЯ ВІДКОЧЕНО', r.stdout)
        self.assertEqual(self.git('status', '--porcelain', '--', 'cellar'), '')
        self.assertTrue(self.git('log', '-1', '--format=%s').startswith('Вичитка для Judex: частина 1 — 2 одиниць, виправлено 1'))
        self.assertIn('Milk\tМолоко\n', chytaty('slovnyk.tsv'))
        self.assertFalse(os.path.exists(os.path.join(self.rob, 'v2.jsonl')))
        self.pyshy('t.tsv', 'Milk\tкефір\tмолоко\n')
        r = self.kom(*k)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn('крок пропущено', r.stdout)
        self.assertEqual(self.git('log', '-1', '--format=%an|%s'), s.AVTOR + '|Переклад: молоко')
        self.assertIn('Milk\tМолоко сире', chytaty('slovnyk.tsv'))
        self.assertTrue(chytaty('terminy.tsv').endswith('Milk\tкефір\tмолоко\n'))
        self.assertEqual({x['o'] for x in s.odynytsi(os.path.join(self.rob, 'v2.jsonl'))}, {'Milk', 'Aid scheme'})
        self.pyshy('v2_ua.txt', '1:немає=>щось\n')
        self.assertIn('трапляється 0 раз', self.kom('tsykl', '2', '--dali', '3').stderr)
        self.assertEqual(self.git('log', '-1', '--format=%s'), 'Переклад: молоко')
        with open(os.path.join(pam, 'nazvy.tsv'), 'a', encoding='utf-8') as f:
            f.write('# чужа зміна\n')
        self.assertIn('незакомічені зміни', self.kom('tsykl', '2').stderr)

    def test_dzherelo(self):
        with open(os.path.join(self.repo, 'cellar', 'pamiat_perekladu', 'punkty.jsonl'), 'w', encoding='utf-8') as f:
            f.write('{"o": "Article 2 TEU applies.", "u": "Стаття 2 ДЄС застосовується."}\n')
        c = sqlite3.connect(self.meta)
        for n, x in ((1, 'Orders Acme SA to pay the costs.'), (2, 'Orders Beta of Turku Oy to pay the costs;'), (3, 'Article 2 TEU applies.')):
            c.execute('UPDATE rishennia SET rezoliutyvna = ? WHERE celex = ?', (VSTUP + x, f'62020CJ000{n}'))
        c.commit()
        c.close()
        r = self.kom('vychytka', '1', '--typ', 'r', '--dzherelo', 'pravyla')
        self.assertIn('одиниць 2, рішень 2, шаблонів 1', r.stdout, r.stderr)
        with open(os.path.join(self.rob, 'v1_1.txt'), encoding='utf-8') as f:
            t = f.read()
        self.assertIn('## шаблон, одиниць 2\n1r|Orders Acme SA to pay the costs.\n  = Acme SA несе судові витрати.\n  2: Beta of Turku Oy\n', t)
        self.pyshy('v1_ua.txt', '')
        self.assertIn('виправлено 0, без позначки: немає', self.kom('vychytano', '1').stdout)
        self.kom('vychytka', '2', '--typ', 'r', '--dzherelo', 'pamiat')
        self.assertEqual([x['o'] for x in s.odynytsi(os.path.join(self.rob, 'v2.jsonl'))], ['Article 2 TEU applies.'])

    def test_vyhliad(self):
        """Переставлені сторони, інший номер ради чи пропущене слово — інший шаблон, а не прихована помилка."""
        o = 'Orders {} to bear its own costs and to pay those incurred by {}.'
        u = '{} несе власні судові витрати та судові витрати {}.'
        dobre = s.vyhliad(o.format('Acme SA', 'Beta Ltd'), u.format('Acme SA', 'Beta Ltd'))
        self.assertEqual(dobre[1], ['Acme SA', 'Beta Ltd'])
        self.assertEqual(dobre[0], s.vyhliad(o.format('Zeta am See GmbH', 'X'), u.format('Zeta am See GmbH', 'X'))[0])
        self.assertNotEqual(dobre[0], s.vyhliad(o.format('Acme SA', 'Beta Ltd'), u.format('Beta Ltd', 'Acme SA'))[0])
        o = 'Annuls the decision of the {} Board of Appeal of 2 May 2021 (Case R {});'
        u = 'Скасувати рішення {} апеляційної ради від 2 травня 2021 року (справа R {});'
        dobre = s.vyhliad(o.format('Second', '1/2020-2'), u.format('Другої', '1/2020-2'))[0]
        self.assertEqual(dobre, s.vyhliad(o.format('Fifth', '77/2019-5'), u.format("П'ятої", '77/2019-5'))[0])
        self.assertNotEqual(dobre, s.vyhliad(o.format('Fifth', '77/2019-5'), u.format('Другої', '77/2019-5'))[0])
        self.assertNotEqual(dobre, s.vyhliad(o.format('Fifth', '77/2019-5'), u.format("П'ятої", '78/2019-5'))[0])

    def test_avtor(self):
        self.kom('pidhotuvaty', '78', '--rishen', '1')
        self.pyshy('p78_ua.txt', '1|Верховенство права\n2|Стаття 2 ДЄС застосовується.\n')
        self.assertEqual(self.kom('zvesty', '78').returncode, 0)
        self.git('config', 'user.name', 'Claude')
        self.assertIn('автор комітів', self.kom('komit', '78').stderr)


if __name__ == '__main__':
    unittest.main()
