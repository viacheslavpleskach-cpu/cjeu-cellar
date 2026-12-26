"""Офлайн-тести cellar/judex.py — дані вкладки «Практика Суду ЄС» сайту Judex (без мережі).

Автор: В'ячеслав Плескач
Запуск: python3 -m unittest discover -s tests -v
"""
import gzip
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest

KORIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKRYPT = os.path.join(KORIN, 'cellar', 'judex.py')

KOLONKY = ('celex', 'ecli', 'sprava', 'sud', 'data', 'sklad', 'provadzhennia', 'dopovidach', 'gen_advokat', 'derzhava',
           'mova_provadzhennia', 'rubryky', 'nazva', 'storony', 'kliuchovi_slova', 'nazva_mova', 'tekst_mova',
           'tekst_format', 'tekst_stan', 'vytiah', 'k_punktiv', 'rezoliutyvna', 'zmineno', 'vyd', 'spravy',
           'dovidnyk', 'predmet', 'haluzi', 'znachennia_ua')


def rishennia(celex, data, **kw):
    z = dict.fromkeys(KOLONKY, '')
    z.update(celex=celex, data=data, vytiah=0, k_punktiv=10, tekst_stan='ok', tekst_mova='eng')
    z.update(kw)
    return z


class Judex(unittest.TestCase):
    def setUp(self):
        self.teka = tempfile.mkdtemp()
        db = sqlite3.connect(os.path.join(self.teka, 'cellar-meta.sqlite'))
        db.execute(f"CREATE TABLE rishennia({', '.join(KOLONKY)})")
        db.execute('CREATE TABLE haluzi(kod, nazva, znachennia, rozdily, klaster, prymitka)')
        db.execute('CREATE TABLE posylannia(z, na)')
        zapysy = [
            rishennia('62019CJ0791', '2021-07-15', ecli='ECLI:EU:C:2021:596', sprava='C-791/19', sklad='CHAMB_GD_C',
                      provadzhennia='ACTION_FAIL_OBLIG', derzhava='POL', storony='European Commission v Republic of Poland.',
                      kliuchovi_slova='Rule of law – Independence of judges', dopovidach='Prechal', gen_advokat='Tanchev',
                      rezoliutyvna='On those grounds, the Court hereby rules: X. Lenaerts Prechal Vilaras', spravy='|C-791/19|',
                      haluzi='|sudova_vlada|', znachennia_ua='|3|'),
            rishennia('62018CJ0585', '2019-11-19', sprava='C-585/18', sklad='CHAMB_GD_C', provadzhennia='REFER_PREL',
                      derzhava='POL|OP_DATPRO', nazva='Judgment. Requests for a preliminary ruling from the Sąd Najwyższy.',
                      rezoliutyvna='On those grounds, the Court rules: X. Lenaerts Prechal Vilaras', spravy='|C-585/18|C-624/18|C-625/18|',
                      haluzi='|sudova_vlada|', znachennia_ua='|3|'),
            rishennia('62013TJ0088', '2015-02-05', sprava='T-88/13', sklad='CHAMB_EXTD_02_T', tekst_stan='nema', vytiah=1),
            rishennia('62024TJ0001', '2026-12-10', sprava='T-1/24', tekst_stan='reziume', tekst_mova='fra'),
        ]
        db.executemany(f"INSERT INTO rishennia VALUES ({','.join('?' * len(KOLONKY))})",
                       [tuple(z[k] for k in KOLONKY) for z in zapysy])
        db.executemany('INSERT INTO haluzi VALUES (?,?,?,?,?,?)',
                       [('sudova_vlada', 'Незалежність суддів', 3, '23', '1', '')])
        db.executemany('INSERT INTO posylannia VALUES (?,?)',
                       [('62019CJ0791', '62018CJ0585'), ('62024TJ0001', '62018CJ0585'), ('62024TJ0001', '62018CJ0585')])
        db.commit()
        db.close()
        json.dump({'zibrano': '2026-12-18T06:05:14Z', 'ostannia_data_rishennia': '2026-12-10'},
                  open(os.path.join(self.teka, 'meta.json'), 'w'))

    def tearDown(self):
        shutil.rmtree(self.teka)

    def zapustyty(self, *dod):
        subprocess.run([sys.executable, '-I', SKRYPT, '--teka', self.teka, *dod], check=True, capture_output=True)
        with gzip.open(os.path.join(self.teka, 'judex-cj.json.gz'), 'rt', encoding='utf-8') as f:
            return json.load(f)

    def test_polia(self):
        d = self.zapustyty()
        self.assertEqual(d['meta']['rishen'], 4)
        self.assertEqual(d['meta']['onovleno'], '2026-12-18')
        r = {x['s']: x for x in d['rishennia']}
        a = r['C-791/19']
        self.assertEqual(a['k'], 'Велика палата')
        self.assertEqual(a['p'], ["позов про невиконання зобов'язань державою"])
        self.assertEqual(a['g'], ['POL'])
        self.assertEqual(a['n'], 'European Commission v Republic of Poland')
        self.assertEqual(a['h'], ['sudova_vlada'])
        self.assertEqual(a['z'], ['3'])
        self.assertIn('r', a)                              # з 2020 р. — резолютивна частина є
        self.assertNotIn('ss', a)
        b = r['C-585/18']
        self.assertNotIn('r', b)                           # до 2020 р. — без резолютивної частини
        self.assertEqual(b['ss'], ['C-585/18', 'C-624/18', 'C-625/18'])
        self.assertEqual((b['zs'], b.get('r')), ('Sąd Najwyższy', None))   # 2019 р. — без резолютивної частини
        self.assertNotIn('zs', r['C-791/19'])
        self.assertEqual(b['g'], ['POL'])                  # службовий код OP_DATPRO відкинуто
        self.assertEqual(b['i'], 2)                        # два різні рішення посилаються (повтор не рахується)
        self.assertEqual(r['T-88/13']['t'], 'nema')
        self.assertEqual(r['T-88/13']['v'], 1)
        self.assertEqual(r['T-88/13']['k'], 'друга розширена палата')
        self.assertEqual(r['T-1/24']['u'], 'T')
        self.assertEqual(r['T-1/24']['m'], 'fra')
        self.assertTrue(all('a' not in x for x in d['rishennia']))   # перший випуск — без дати додавання
        self.assertEqual(d['derzhavy'], {'POL': 'Польща'})
        self.assertEqual(d['haluzi'], [['sudova_vlada', 'Незалежність суддів', 3]])

    def test_data_dodavannia(self):
        poper = os.path.join(self.teka, 'poperedni.json.gz')
        with gzip.open(poper, 'wt', encoding='utf-8') as f:
            json.dump({'rishennia': [{'id': '62019CJ0791', 'a': '2026-12-13'}, {'id': '62018CJ0585'},
                                     {'id': '62013TJ0088'}]}, f)
        d = self.zapustyty('--poperedni', poper)
        r = {x['s']: x for x in d['rishennia']}
        self.assertEqual(r['C-791/19']['a'], '2026-12-13')    # перенесено
        self.assertNotIn('a', r['C-585/18'])                   # був без дати — лишається без дати
        self.assertEqual(r['T-1/24']['a'], '2026-12-18')       # нове — дата збірки
        self.assertEqual(d['meta']['novykh'], 1)

    def test_bez_poperednoho_faila(self):
        d = self.zapustyty('--poperedni', os.path.join(self.teka, 'nema.json.gz'))
        self.assertTrue(all('a' not in x for x in d['rishennia']))


if __name__ == '__main__':
    unittest.main()
