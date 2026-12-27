"""Офлайн-тести cellar/pereklad.py — український переклад даних вкладки «Практика Суду ЄС» (без мережі).

Автор: В'ячеслав Плескач
"""
import json
import os
import sys
import tempfile
import unittest

KORIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(KORIN, 'cellar'))
import pereklad as p  # noqa: E402


class Pereklad(unittest.TestCase):
    def setUp(self):
        self.teka = tempfile.mkdtemp()
        with open(os.path.join(self.teka, 'slovnyk.tsv'), 'w', encoding='utf-8') as f:
            f.write('Rule of law\tВерховенство права\nIndependence of judges\tНезалежність суддів\n')
        with open(os.path.join(self.teka, 'punkty.jsonl'), 'w', encoding='utf-8') as f:
            f.write(json.dumps({'o': 'Article 19(1) TEU must be interpreted as precluding such legislation.',
                                'u': 'Пункт 1 статті 19 ДЄС слід тлумачити так, що він не допускає такого законодавства.'},
                               ensure_ascii=False) + '\n')
        with open(os.path.join(self.teka, 'nazvy.tsv'), 'w', encoding='utf-8') as f:
            f.write('')
        self.pam = p.Pamiat(self.teka)

    def test_nazvy(self):
        self.assertEqual(self.pam.nazva('European Commission v Republic of Poland.'), 'Європейська Комісія проти Республіки Польща')

    def test_slova_lyshe_povnistiu(self):
        self.assertEqual(self.pam.slova_ua('Rule of law – Independence of judges'), 'Верховенство права – Незалежність суддів.')
        self.assertFalse(self.pam.slova_ua('Rule of law – Something not translated'))      # без суміші мов

    def test_odna_storona_z_komoiu(self):
        self.assertEqual(p.shablon('Penguin Random House Grupo Editorial, S.A.U., est condamnée aux dépens.'),
                         'Penguin Random House Grupo Editorial, S.A.U. несе судові витрати.')
        self.assertEqual(p.shablon('Orders Middle East Bank, Munich Branch to bear its own costs and to pay those incurred by the European Commission and by Clearstream Banking AG.'),
                         'Middle East Bank, Munich Branch несе власні судові витрати та судові витрати Європейської Комісії і Clearstream Banking AG.')
        self.assertIn('несуть', p.shablon('Orders the French Republic and the European Commission each to bear its own costs.'))
        self.assertIn('несуть', p.shablon('Orders the United States of America to bear its own costs.'))
        self.assertIn('несуть', p.shablon('Orders Diesel SpA, Apple Inc. and the European Commission to bear their own costs.'))

    def test_artykl_u_nazvi(self):
        self.assertEqual(p.shablon('Orders L\u2019Oréal to pay the costs.'), "L'Oréal несе судові витрати.")
        self.assertIn('судові витрати Les Mousquetaires SAS', p.shablon('Orders the European Commission to bear its own costs and to pay those incurred by Les Mousquetaires SAS.'))
        self.assertEqual(p.shablon('La Gmina Kosakowo est condamnée aux dépens.'), 'Gmina Kosakowo несе судові витрати.')
        self.assertIn('зовнішньої діяльності', p.shablon('Orders the European External Action Service (EEAS) to pay the costs.'))

    def test_kryta_koma(self):
        o, u = 'Article 6 of Directive 2008/115 must be interpreted', dict((k, t) for k, _, t in p.makrosy())['@Aret']
        self.assertIn('кома після назви акта', p.zauvazhennia(o, f'Статтю 6 Директиви {u} слід тлумачити', []))
        self.assertNotIn('кома після назви акта', p.zauvazhennia(o, f'Статтю 6 Директиви {u}, слід тлумачити', []))

    def test_bahatoznachnyi_frahment(self):
        self.pam.slova.update({'Limitation': 'Строк давності', 'Article 52(1) \u2013 Limitation': 'Пункт 1 статті 52 \u2013 Обмеження'})
        self.assertEqual(self.pam.slova_ua('Rule of law \u2013 Article 52(1) \u2013 Limitation'),
                         'Верховенство права \u2013 Пункт 1 статті 52 \u2013 Обмеження.')
        self.assertEqual(self.pam.slova_ua('Rule of law \u2013 Limitation'), 'Верховенство права \u2013 Строк давності.')
        self.assertEqual([o for o, _ in self.pam.slova_odynytsi('Article 52(1) \u2013 Limitation \u2013 Rule of law')],
                         ['Article 52(1) \u2013 Limitation', 'Rule of law'])

    def test_rezoliutyvna_lyshe_povnistiu(self):
        a = 'On those grounds, the Court (Grand Chamber) hereby rules: 1. Article 19(1) TEU must be interpreted as precluding such legislation. 2. '
        u = self.pam.rezoliutyvna_ua(a + 'Orders the European Commission to pay the costs.')
        self.assertTrue(u.startswith('На цих підставах Суд справедливості (Велика палата) вирішив:'), u)
        self.assertIn('не допускає такого законодавства', u)
        self.assertFalse(self.pam.rezoliutyvna_ua(a + 'Some other point which nobody has translated.'))

    def test_zmina_oryhinalu(self):
        self.assertFalse(self.pam.slovo_ua('Rule of law and democracy'))     # пам'ять — за текстом, а не за номером справи

    def test_perevirka(self):
        o = 'Article 5(1) of Directive 93/13 must be interpreted as precluding national legislation.'
        self.assertEqual(p.perevirka(o, 'Пункт 1 статті 5 Директиви 93/13 слід тлумачити так, що він не допускає національного законодавства.', 'r'), [])
        self.assertTrue(p.perevirka(o, 'Пункт 1 статті 6 Директиви 93/13 слід тлумачити так, що він не допускає національного законодавства.', 'r'))
        self.assertTrue(p.perevirka(o, 'Пункт 1 статті 5 Директиви 93/13 слід тлумачити так, що він не перешкоджає національному законодавству.', 'r'))
        self.assertEqual(p.perevirka('Those principles do not, in themselves, preclude such legislation.', 'Самі собою ці принципи не перешкоджають такому законодавству.', 'r'), [])
        self.assertEqual(p.perevirka('La décision du 8°novembre 2019 est annulée.', 'Рішення від 8 листопада 2019 року скасувати.', 'r'), [])

    def test_podil_na_punkty(self):
        """«1.2», «No. 2) Act» — не номери пунктів (1.4.1: Maltese Citizenship Act, Рамкова угода про відпустку)."""
        a = 'On those grounds, the Court (Eighth Chamber) hereby rules: '
        self.assertEqual(p.punkty(a + 'Clauses 1.1, 1.2, 2.1 and 3.1(b) of the Framework Agreement preclude it.')[1],
                         [(0, 'Clauses 1.1, 1.2, 2.1 and 3.1(b) of the Framework Agreement preclude it.')])
        self.assertEqual([n for n, _ in p.punkty('1) La décision (lots nos 1 et 2) à un autre soumissionnaire est annulée. 2) Le recours est rejeté pour le surplus.')[1]], [1, 2])       # 1.8.1
        self.assertEqual([n for n, _ in p.punkty(a + '1. Declares that the (Amendment No. 2) Act infringes it; 2. Orders Malta to pay the costs.')[1]], [1, 2])
        self.assertEqual(p.punkty(a + '1. Dismisses the action; 2. Orders Malta to pay the costs.')[1][1], (2, 'Orders Malta to pay the costs.'))

    def test_posylannia_na_statti(self):
        self.assertEqual(p.posylannia_ua('Article 19(1) TEU'), 'Пункт 1 статті 19 ДЄС')
        self.assertEqual(p.posylannia_ua('Article 2(c) TEU'), 'Пункт «c» статті 2 ДЄС')          # 1.4.3: літера без нумерованого пункту
        self.assertEqual(p.posylannia_ua('Article 8(1)(b)'), 'Підпункт «b» пункту 1 статті 8')
        for t in ('Article 58(1)(a) and (2) of Regulation (EC) No 207/2009 (now Article 64(1)(a) and (2) of Regulation (EU) 2017/1001)',):
            u = p.posylannia_ua(t)
            self.assertTrue(u is None or ' – ' not in u, u)                  # тире — роздільник ланцюжка

    def test_torhovelni_marky(self):
        for o, u in (('Application for the EU word mark NEA', 'Заявка на словесну торговельну марку ЄС NEA'),
                     ('Earlier national figurative mark kik', 'Раніша національна зображувальна торговельна марка kik'),
                     ('International registration of the earlier word mark TMC', 'Міжнародна реєстрація ранішої словесної торговельної марки TMC'),
                     ('Earlier EU word marks MONSTER and MONSTER ENERGY', 'Раніші словесні торговельні марки ЄС MONSTER і MONSTER ENERGY')):
            self.assertEqual(p.marka_ua(o), u)
        for o in ('EU figurative mark representing a cross', 'Earlier mark not used', 'EU trade mark proceedings', 'Genuine use of the mark'):
            self.assertIsNone(p.marka_ua(o), o)                              # описи й загальні вирази — лише з пам'яті

    def test_dovzhyna_trety_riven(self):
        """«(a)(ii)» українською довше, але запас — лише 11 знаків на посилання: зайвий текст перевірка бачить."""
        o = ('Article 7(1)(e)(ii) and Article 51(1)(a) of Regulation (EC) No 40/94 (now Article 7(1)(e)(ii) and '
             'Article 59(1)(a) of Regulation (EU) 2017/1001)')
        u = ('Підпункт «ii» підпункту «e» пункту 1 статті 7 і підпункт «a» пункту 1 статті 51 Регламенту (ЄС) № 40/94 '
             '(нині підпункт «ii» підпункту «e» пункту 1 статті 7 і підпункт «a» пункту 1 статті 59 Регламенту (ЄС) 2017/1001)')
        self.assertEqual(p.perevirka(o, u, 'w'), [])
        self.assertTrue(any('довжина' in z for z in p.perevirka(o, u + ' і зайвий текст, якого в оригіналі немає', 'w')))
        bez = 'The Court dismisses the action brought by the applicant against the contested decision of the Board of Appeal of that office'
        self.assertTrue(any('довжина' in z for z in p.perevirka(bez, 'я' * int(1.52 * len(bez)), 'w')))

    def test_vytraty_sprava_i_sud(self):
        """Номер справи після назви сторони (фр.) і «before the Court» у рішеннях Загального суду (1.6.1)."""
        k = p.Pamiat()
        self.assertEqual(k.punkt_ua("L\u2019Office de l\u2019Union europ\u00e9enne pour la propri\u00e9t\u00e9 intellectuelle (EUIPO) supporte, outre ses propres d\u00e9pens, ceux expos\u00e9s par M. John Smith dans l\u2019affaire C-449/18 P."),
                         'Відомство Європейського Союзу з інтелектуальної власності (EUIPO) несе власні судові витрати та судові витрати пана John Smith у справі C-449/18 P.')
        self.assertEqual(k.punkt_ua('Orders Acme Foods GmbH to bear its own costs relating to the proceedings before the Court.'),
                         'Acme Foods GmbH несе власні судові витрати у провадженні в Загальному суді.')

    def test_vytraty(self):
        for o, u in (('Orders the European Commission, in addition to bearing its own costs, to pay half of the costs incurred by AL.',
                      'Європейська Комісія несе власні судові витрати та половину судових витрат AL.'),
                     ('Orders Cathay Pacific Airways to bear one third of its own costs;', 'Cathay Pacific Airways несе третину власних судових витрат;'),
                     ('Orders EUIPO to pay the costs incurred by Medis, farmacevtska družba, d.o.o.;',
                      'Відомство Європейського Союзу з інтелектуальної власності (EUIPO) відшкодовує судові витрати Medis, farmacevtska družba, d.o.o.;'),
                     ('Frontex est condamnée à supporter, outre ses propres dépens, la moitié de ceux exposés par KS.',
                      'Європейське агентство з прикордонної та берегової охорони (Frontex) несе власні судові витрати та половину судових витрат KS.')):
            self.assertEqual(p.shablon(o), u)
        for o in ('Orders European Lotto and Betting ltd. to pay the costs.',               # одна назва чи дві — не ясно
                  'Declares that the intervener is to bear its own costs.', 'Au titre du recours incident, X SA supportera ses propres dépens.'):
            self.assertIsNone(p.shablon(o), o)

    def test_makrosy(self):
        mk = p.makrosy()
        self.assertGreater(len(mk), 50)
        self.assertEqual(len({m[0] for m in mk}), len(mk))
        for k, e, u in mk:                       # туди й назад; назва акта в перекладі має ті самі числа
            self.assertEqual(p.zhornuty('Directive ' + e, mk), 'Directive ' + k)
            self.assertEqual(p.rozhornuty('Директиви ' + k, mk), 'Директиви ' + u)
            self.assertEqual(p.perevirka(e, u, 'w'), [], k)
        self.assertNotIn('Ради Ради', p.rozhornuty('Статтю 2 Директиви Ради @Apdv СТТ вона', mk))
        self.assertIn('Ради 2002/584', p.rozhornuty('Рамкового рішення Ради @Aeaw', mk))
        with self.assertRaises(SystemExit):
            p.rozhornuty('Директиви @Aneveidomyi', mk)

    def test_pamiat_repozytoriiu(self):
        """Кожен запис пам'яті проходить ту саму перевірку, що й під час додавання (числа, дати, напрям висновку)."""
        pam = p.Pamiat()
        self.assertGreater(len(pam.slova), 1000)
        vruchnu = p.perevireno()                 # додані попри зауваження після ручної перевірки
        pohani = [(o[:80], z) for d, typ in ((pam.slova, 'w'), (pam.punkty, 'r')) for o, u in d.items() if o not in vruchnu
                  for z in p.perevirka(o, u, typ)]
        self.assertEqual(pohani, [])
        self.assertLess(len(vruchnu), 40)

    def test_komy(self):
        mk = p.makrosy()
        self.assertIn('на додану вартість слід', p.rozhornuty('Статтю 2 Директиви @Apdv, СТТ вона', mk))
        self.assertIn('на додану вартість, слід', p.rozhornuty('Статтю 2 Директиви @Apdv, СТТ вона', mk, False))     # виправлення вичитки
        self.assertIn('на додану вартість, статтю', p.rozhornuty('Статтю 2 Директиви @Apdv, статтю 3 і', mk))
        self.assertIn('без громадянства, слід', p.rozhornuty('Статтю 2 Регламенту @Adub, СТТ вона', mk))   # незакритий зворот
        self.assertIn('іншій державі-члені, слід', p.rozhornuty('Статтю 2 Директиви @Bpovp, СТТ вона', mk))
        self.assertIn('ЄЕС, слід', p.rozhornuty('Поняття «кредит», що міститься в статті 3 Директиви @Bkred, СТТ воно', mk))
        self.assertIn('ЄЕС слід', p.rozhornuty('Статтю 3 Директиви @Bkred, СТТ вона', mk))

    def test_koma_pislia_zmin(self):
        """«зі змінами, внесеними <акт> № …» — зворот закриває кома (1.6.2)."""
        for zmin in ('Регламентом (ЄС) № 1791/2006', 'Директивою 2005/14/ЄС', 'Регламентом Ради (ЄС) № 1992/2003 від 27 жовтня 2003 року'):
            u = f'Статтю 5 Регламенту № 40/94, зі змінами, внесеними {zmin}{{}} слід тлумачити так, що вона'
            self.assertIn('кома після «внесеними …»', p.zauvazhennia('x', u.format(''), []), zmin)
            self.assertNotIn('кома після «внесеними …»', p.zauvazhennia('x', u.format(','), []), zmin)
        for dali in ('від 27 липня 2006 року про внесення змін до Регламенту № 1, слід', 'і Директивою 2006/1/ЄС, слід', '(OB 2003 L 296), слід', '.', '; решта'):
            u = 'Регламент № 40/94, зі змінами, внесеними Регламентом № 1791/2006 ' + dali
            self.assertNotIn('кома після «внесеними …»', p.zauvazhennia('x', u, []), dali)

    def test_posylannia(self):
        o = 'Article 6(1)(c) and Article 5(2) of Directive 2016/343 apply.'
        self.assertEqual(p.posylannia(o, 'Підпункт «c» пункту 1 статті 6 і пункт 2 статті 5 Директиви 2016/343 застосовуються.'), [])
        self.assertEqual(p.posylannia(o, 'Підпункт «c» пункту 2 статті 6 і пункт 1 статті 5 Директиви 2016/343 застосовуються.'), ['5(2)', '6(1)(c)'])
        self.assertEqual(p.posylannia(o, 'Підпункт «b» пункту 1 статті 6 і пункт 2 статті 5 Директиви 2016/343 застосовуються.'), ['6(1)(c)'])
        self.assertEqual(p.posylannia('Article 1(6) TEU', 'Пункт 1 статті 6 ДЄС'), ['1(6)'])
        for x, u in (('L’article 7, paragraphe 1, sous b), et paragraphe 4', 'Підпункт «b» пункту 1 і пункт 4 статті 7'),
                     ('L’article 31, paragraphe 7 bis,', 'Пункт 7a статті 31'),
                     ('Article 2(2)(a) and (b) and Article 4(1)', 'Підпункти «a» і «b» пункту 2 статті 2 і пункт 1 статті 4'),
                     ('Article 29(1) and (3)(a)', 'Пункт 1 і підпункт «a» пункту 3 статті 29'),
                     ('l’article 1 er, paragraphe 5, sous d)', 'підпункт «d» пункту 5 статті 1'),
                     ('Article 1(3)(i) applies', 'Підпункт (i) пункту 3 статті 1 застосовується')):
            self.assertEqual(p.posylannia(x, u), [], x)

    def test_skorochennia(self):
        st = p.skorochennia()
        self.assertIn('EPR', st)
        r = p.rozkryty(['=RU|Рамкової угоди $EPR\n', '=R|рішення\n', '\n', '2|Клаузула 5 $RU і $R\n', '1|$KC\n'], {'EPR': 'Парламенту', 'KC': 'суд'})
        self.assertEqual(r, [(2, 'Клаузула 5 Рамкової угоди Парламенту і рішення'), (1, 'суд')])
        for pohano in (['1|Стаття $XYZ'], ['=RU|а', '=RU|б', '1|$RU'], ['=ru|а'], ['=RU|']):
            with self.assertRaises(SystemExit, msg=pohano):
                p.rozkryty(pohano, {})
        self.assertEqual(p.zauvazhennia('State aid', 'Допомога $EPR', []), ['макрос'])

    def test_zauvazhennia(self):
        term = p.terminy()
        self.assertGreater(len(term), 5)
        self.assertEqual(p.zauvazhennia('Aid scheme', 'Програма допомоги', term), [])
        self.assertTrue(p.zauvazhennia('Aid scheme', 'Схема допомоги', term))
        self.assertTrue(p.zauvazhennia('Principle of legal certainty', 'Принцип юридичної визначеності', term))
        self.assertTrue(p.zauvazhennia('Concept of ‘aid’', 'Поняття «допомога', term))
        self.assertTrue(p.zauvazhennia('State aid', 'Державна  допомога', term))
        self.assertTrue(p.zauvazhennia('State aid', 'Державнa допомога', term))        # латинська «a»
        self.assertEqual(p.riznobii([('Concept of aid', 'Поняття допомоги'), ('The concept of ‘aid’', 'Поняття «допомога»')]),
                         {'concept of aid': ['поняття «допомога»', 'поняття допомоги']})

    def test_terminy_repozytoriiu(self):
        """У всій пам'яті — жодного небажаного варіанта терміна, незакритих лапок чи мішаних абеток."""
        pam, term = p.Pamiat(), p.terminy()
        pohani = [(o[:80], z) for d in (pam.slova, pam.punkty) for o, u in d.items() for z in [p.zauvazhennia(o, u, term)] if z]
        self.assertEqual(pohani, [])


class NazvyAktiv(unittest.TestCase):
    """Той самий акт (номер і дата) з тією самою назвою в оригіналі має одну українську назву (1.7.0)."""
    EN = 'Article {} of Council Directive 98/59/EC of 20 July 1998 on the approximation of the laws of the Member States relating to collective redundancies{}'
    UA = 'Статтю {} Директиви Ради 98/59/ЄС від 20 липня 1998 року про {} законодавства держав-членів щодо колективних звільнень{}'

    def para(self, st, slovo, en=' must be interpreted as meaning that it applies.', ua=' слід тлумачити так, що вона застосовується.'):
        return self.EN.format(st, en), self.UA.format(st, slovo, ua)

    def test_riznytsia(self):
        a, b = self.para(1, 'зближення'), self.para(2, 'наближення')
        self.assertEqual([x[0] for x in p.nazvy_aktiv([a, b], set())], ['98/59'])
        self.assertEqual(p.nazvy_aktiv([a, b], {'98/59'}), [])                   # прийнятий виняток
        self.assertEqual(p.nazvy_aktiv([a, self.para(2, 'зближення')], set()), [])

    def test_inshe_prodovzhennia(self):
        """Різні слова після назви й різні назви в оригіналі — не різнобій."""
        a = self.para(1, 'зближення')
        for en, ua in ((', as amended, must be read', ' зі змінами, слід тлумачити'), (', read in conjunction with Article 47', ' у поєднанні зі статтею 47'),
                       (' and Article 5 of that directive', ' і стаття 5 цієї директиви'), (';', ';')):
            self.assertEqual(p.nazvy_aktiv([a, self.para(2, 'зближення', en, ua)], set()), [], en)
        o, u = self.para(2, 'наближення')
        self.assertEqual(p.nazvy_aktiv([a, (o.replace('20 July', '21 July'), u.replace('20 липня', '21 липня'))], set()), [])       # інший акт
        i_ta = 'Regulation (EC) No 1/2020 of 1 May 2020 on support for farmers and on food', 'Регламент (ЄС) № 1/2020 від 1 травня 2020 року про підтримку фермерів {} про харчі'
        self.assertEqual(p.nazvy_aktiv([(i_ta[0], i_ta[1].format('і')), (i_ta[0] + '.', i_ta[1].format('та') + '.')], set()), [])

    def test_pamiat_repozytoriiu(self):
        pam = p.Pamiat()
        self.assertEqual(p.nazvy_aktiv(list(pam.slova.items()) + list(pam.punkty.items())), [])


class NazvyZIe(unittest.TestCase):
    """Назви справ і компаній: «et» у французькій назві, установи з «and», об'єднані справи, лапки (1.4.5)."""

    def test_et_u_frantsuzkii_nazvi(self):
        self.assertEqual(p.nazva_ua("Eurelec Trading SCRL and Scabel SA v Ministre de l'Économie et des Finances."),
                         "Eurelec Trading SCRL та Scabel SA проти Ministre de l'Économie et des Finances")
        self.assertEqual(p.nazva_ua("Daldewolf et EQ contre Conseil de l'Union européenne."), 'Daldewolf та EQ проти Ради Європейського Союзу')

    def test_ustanova_z_and(self):
        self.assertEqual(p.nazva_ua('IF v European Centre for Disease Prevention and Control.'), 'IF проти Європейського центру профілактики та контролю захворювань (ECDC)')

    def test_ob_iednani_spravy(self):
        self.assertEqual(p.nazva_ua('KF v European Commission and TB v Council of the European Union.'), 'KF проти Європейської Комісії та TB проти Ради Європейського Союзу')

    def test_lapky_v_nazvi_kompanii(self):
        self.assertEqual(p.Pamiat().punkt_ua('Orders ZAO Korporaciya ‘Masternet’ to pay the costs.'), 'ZAO Korporaciya «Masternet» несе судові витрати.')

    def test_koma_v_nazvi_bez_and(self):
        """Назва з комами без «and» — одна сторона (1.5.1)."""
        q = p.Pamiat()
        self.assertEqual(q.punkt_ua('Orders Vallegre, Vinhos do Porto, SA to pay the costs.'), 'Vallegre, Vinhos do Porto, SA несе судові витрати.')
        self.assertEqual(q.punkt_ua('Orders EUIPO to pay the costs incurred by LG Electronics, Inc.;'), q.punkt_ua('Orders EUIPO to pay the costs incurred by LG Electronics, Inc.') + ';')     # крапка скорочення перед «;»
        self.assertEqual(q.punkt_ua('Orders Alfa GmbH, Beta SA and Gamma Ltd to pay the costs.'), 'Alfa GmbH, Beta SA і Gamma Ltd несуть судові витрати.')
        self.assertEqual(q.punkt_ua('Orders Alfa “Beta” SA to pay the costs.'), 'Alfa «Beta» SA несе судові витрати.')
        self.assertEqual(q.punkt_ua('Orders the Mr Jan Novak to pay the costs.'), 'Пан Jan Novak несе судові витрати.')

    def test_nazvy_and_i_v_useredyni(self):
        """«and» і «v» усередині однієї назви не ділять сторін; «formerly», «en liquidation» — українською (1.5.1)."""
        for n, u in (("OE v Minister for Justice and Equality.", 'OE проти Minister for Justice and Equality'),
                     ("VI v Commissioners for Her Majesty\u2019s Revenue and Customs.", "VI проти Commissioners for Her Majesty's Revenue and Customs"),
                     ('Kopřiva - Horák v. o. s. v European Commission.', 'Kopřiva - Horák v. o. s. проти Європейської Комісії'),
                     ('Google LLC, formerly Google Inc. and Alphabet, Inc. v European Commission.', 'Google LLC, раніше Google Inc. та Alphabet, Inc. проти Європейської Комісії'),
                     ('ABLV Bank AS, en liquidation v Single Resolution Board.', 'ABLV Bank AS у стані ліквідації проти Єдиної ради з урегулювання (SRB)'),
                     ('CE v Comittee of the Regions.', 'CE проти Комітету регіонів'),
                     ('A v B and C v D.', 'A проти B та C проти D.')):
            self.assertEqual(p.nazva_ua(n), u)


class PerevirkaZPravylamy(unittest.TestCase):
    """Запис сум, терміни в назвах установ зі словника сторін, правопис (1.5.0)."""

    def test_sumy(self):
        for a, b in (('сумі 2165000 євро;', 'сумі 2 165 000 євро;'), ('20542,80 євро', '20 542,80 євро'), ('79 653, 89 євро', '79 653,89 євро'),
                     ('10000 польських злотих', '10 000 польських злотих'), ('30 000 євро', '30 000 євро'), ('у 2019 році', 'у 2019 році'),
                     ('у справі 12/2018 і 180 євро', 'у справі 12/2018 і 180 євро'), ('протягом 2019 10 000 євро', 'протягом 2019 10 000 євро')):
            self.assertEqual(p.sumy(a), b)
        self.assertEqual(p.zauvazhennia('EUR 2165000', '2165000 євро', []), ['запис суми'])
        self.assertEqual(p.perevirka('a fine of EUR 2165000', 'штраф 2 165 000 євро', 'r'), [])

    def test_povtor_yak_v_oryhinali(self):
        self.assertEqual(p.zauvazhennia('Duran Duran Ltd', 'Duran Duran Ltd', []), [])
        self.assertEqual(p.zauvazhennia('State aid', 'Допомога допомога', []), [])
        self.assertEqual(p.zauvazhennia('State aid', 'допомога допомога', []), ['повтор слова'])

    def test_lapky_z_apostrofom(self):
        self.assertEqual(p.zauvazhennia('Appellation d\u2019origine \u201cLonzo\u201d/\u201cLonzo', 'Назва «Lonzo»/«Lonzo', []), [])
        self.assertEqual(p.zauvazhennia('Concept of \u201caid\u201d', 'Поняття «допомога', []), ['лапки'])

    def test_ustanovy_pravyl(self):
        """Назви установ, які підставляють правила, — за тими самими термінами, що й пам'ять."""
        term, ust = p.terminy(), p.ustanovy_pravyl()
        self.assertGreater(len(ust), 300)
        self.assertEqual([(o, z) for o, u in ust for z in [p.zauvazhennia(o, u, term)] if z], [])

    @unittest.skipUnless(p._slovnyk_uk(), 'немає pymorphy3 чи українського словника')
    def test_pravopys(self):
        self.assertEqual(list(p.nevidomi_slova(['Перекласифікація і пеперекласифікація', 'ДФЄС'], {'дфєс'})), ['пеперекласифікація'])
        self.assertEqual(list(p.nevidomi_slova(["Зв'язок, п’ять об'єднаних справ"], set())), [])
        pam = p.Pamiat()
        self.assertEqual(p.nevidomi_slova(list(pam.slova.values()) + list(pam.punkty.values()), p.pravopys_vyniatky()), {})

    @unittest.skipUnless(p._slovnyk_uk(), 'немає pymorphy3')
    def test_uzhodzhennia(self):
        for x in ('видачу цього довідки A1', 'цей рішення', 'у цій провадженні', 'процесуальна строк', 'компетентного органом', 'цю держави-члена'):
            self.assertEqual(len(p.neuzhodzheni([x], set())), 1, x)
        for x in ('для цього інформація потрібна', 'при цьому держави мають', 'ця особа', 'ці держави-члени', 'цій державі-члені', 'абзац другий пункту 1',
                  'визнати недійсним договір', 'наданий прокуратурою', 'на світовому і європейському рівнях', 'тотожних товарам', 'цієї ПДВ-групи'):
            self.assertEqual(p.neuzhodzheni([x], set()), {}, x)
        self.assertEqual(p.neuzhodzheni(['цим поділ'], {'цим поділ'}), {})
        pam = p.Pamiat()
        self.assertEqual(p.neuzhodzheni(list(pam.slova.values()) + list(pam.punkty.values()), p.uzhodzhennia_vyniatky()), {})


class ZvirkaNazv(unittest.TestCase):
    """Латинські назви в перекладі: дослівно, без поділу на «і», з крапкою скорочення (1.6.0)."""

    def z(self, o, u):
        return p.nazvy_zauvazhennia(o, u, set())

    def test_bez_zauvazhen(self):
        for o, u in (('Orders Mr John Smith and Acme Foods GmbH to pay the costs.', 'Пан John Smith і Acme Foods GmbH несуть судові витрати.'),
                     ('Orders EUIPO to bear its own costs.', 'Відомство Європейського Союзу з інтелектуальної власності (EUIPO) несе власні судові витрати.'),
                     ('Orders Play\u2019n GO Marks Ltd to pay the costs.', "Play'n GO Marks Ltd несе судові витрати."),
                     ('Law on forests, Article 14b(3) of the ustawa o lasach', 'пункт 3 статті 14b ustawa o lasach (Закон про ліси)'),
                     ('the request of Mr Vasile Dumitrescu\u2019s', 'заява пана Vasile Dumitrescu'),
                     ('State aid SA.57082 (2020/N); Economic Co-operation', 'державна допомога SA.57082 (2020/N); економічна співпраця'),
                     ('criteria of in-house award', 'критерії внутрішнього (in house) укладення')):
            self.assertEqual(self.z(o, u), [], o)

    def test_zminena_nazva(self):
        self.assertTrue(self.z('Orders Acme Foods GmbH to pay the costs.', 'Acme Fods GmbH несе судові витрати.'))
        self.assertTrue(self.z('Orders Acme Foods GmbH to pay the costs.', 'cme Foods GmbH несе судові витрати.'))
        self.assertTrue(self.z('Orders Mr John Smith and Mr Paul Brown to pay the costs.', 'Пан John Smith несе судові витрати.'))
        self.assertTrue(self.z('Orders Acme Foods GmbH and Orion Trade SA to pay the costs.', 'Acme Foods GmbH несе судові витрати.'))

    def test_podilena_nazva(self):
        o = 'Orders FederSalus \u2013 Italian Association of Health Products Manufacturers and Distributors to bear its own costs.'
        self.assertIn('поділено назву', self.z(o, 'FederSalus \u2013 Italian Association of Health Products Manufacturers і Distributors несуть власні судові витрати.')[0])
        self.assertEqual(self.z(o, 'FederSalus \u2013 Italian Association of Health Products Manufacturers and Distributors несе власні судові витрати.'), [])
        o = 'Orders the Italian Republic and Airbus Defence and Space GmbH to bear their own costs.'
        self.assertIn('поділено назву', self.z(o, 'Італійська Республіка, Airbus Defence і Space GmbH несуть власні судові витрати.')[0])
        self.assertEqual(p.Pamiat().punkt_ua(o), 'Італійська Республіка і Airbus Defence and Space GmbH несуть власні судові витрати.')
        self.assertEqual(self.z('Orders Google and Alphabet to pay the costs.', 'Google і Alphabet несуть судові витрати.'), [])

    def test_artykl_pered_lapkamy(self):
        self.assertEqual(self.z('en qualit\u00e9 d\u2019\u201cassistant des h\u00f4pitaux\u201d', 'на посаді «assistant des h\u00f4pitaux»'), [])      # 1.6.1

    def test_frantsuzki_lapky(self):
        """« X » у назві сторони — українською без пробілів усередині лапок (1.7.1)."""
        o = 'Oil company \u00ab\u00a0Lukoil\u00a0\u00bb PAO est condamn\u00e9e aux d\u00e9pens.'
        self.assertEqual(p.Pamiat().punkt_ua(o), 'Oil company \u00abLukoil\u00bb PAO несе судові витрати.')

    def test_krapka_skorochennia(self):
        o = 'Orders EUIPO to pay the costs incurred by Robertet, Inc.;'
        self.assertEqual(self.z(o, 'Судові витрати Robertet, Inc;'), ['крапка скорочення'])
        self.assertEqual(self.z(o, 'Судові витрати Robertet, Inc.;'), [])
        self.assertTrue(p.Pamiat().punkt_ua('Orders EUIPO to pay the costs incurred by Pasticceria Cristiani Sas di Sergio Cristiani & C.;').endswith('& C.;'))

    def test_podil_i_pidpysy_182(self):
        """Прізвища суддів після «… R.» / «… P.» і «dépens» без крапки, «[Signature]», злиті «rejeté 2)», перелік «1) … et 2) …» у пункті."""
        r = p.rezoliutyvna
        self.assertTrue(r("1. Le recours est rejeté. 2. UF supporte les dépens dans l’affaire T-502/24 R. Kowalik-Bańczyk da Silva Passos Pavelin", "da Silva Passos").endswith("T-502/24 R."))
        self.assertTrue(r("1. Orders X to pay the costs in Case C-272/23 P. Biltgen Arastey Sahún Passer", "Passer").endswith("C-272/23 P."))
        self.assertTrue(r("1. Orders X to pay the costs. [Signature]", "").endswith("costs."))
        self.assertTrue(r("1) Le recours est rejeté 2) X Srl est condamnée aux dépens De Baere Steinfatt Kecsmár", "Kecsmár").endswith("aux dépens"))
        for t in ("1. Orders X to pay the costs in Case T-1/24 R. Smith and others", "1. Orders X to pay the costs of Fabryka Mebli S.A. and Case T-1/24 R. ABC"):
            self.assertEqual(r(t, ""), t)
        self.assertEqual([x for _, x in p.punkty("1) Le recours est rejeté 2) X est condamnée aux dépens.")[1]], ["Le recours est rejeté", "X est condamnée aux dépens."])
        self.assertEqual([n for n, _ in p.punkty("1) L’avis (AD 7) dans les domaines suivants : 1) Économie et 2) Macroéconomie, est annulé. 2) La Commission est condamnée aux dépens.")[1]], [1, 2])
        u = p.Pamiat().rezoliutyvna_ua("Par ces motifs, LE TRIBUNAL (neuvième chambre) déclare et arrête : 1) Le recours est rejeté 2) Peace United Ltd est condamnée aux dépens.")
        self.assertTrue(u.endswith("1. Позов відхилити. 2. Peace United Ltd несе судові витрати."), u)

    def test_pravyla_181(self):
        """Вади, помічені у вичитці частини 117: «і І», EDPS, «formerly» в дужках, крапка в «ltd.;», розірваний дефіс, «та всі»."""
        u = p.Pamiat().punkt_ua
        self.assertEqual(u('Orders the French Republic and the Italian Republic to bear their own costs.'), 'Французька Республіка та Італійська Республіка несуть власні судові витрати.')
        self.assertEqual(u('Orders Alfa SA and Imerys SA to pay the costs.'), 'Alfa SA і Imerys SA несуть судові витрати.')
        self.assertIn('проти Європейського інспектора із захисту даних (T-557/20', u('Sets aside the judgment of the General Court of the European Union of 26 April 2023, SRB v EDPS (T-557/20, EU:T:2023:219);'))
        self.assertEqual(u('Orders Brasserie Nationale (formerly Brasseries Funck-Bricher and Bofferding) and Munhowen SA to bear their own costs and to pay those incurred by the European Commission;'),
                         'Brasserie Nationale (раніше Brasseries Funck-Bricher і Bofferding) і Munhowen SA несуть власні судові витрати та судові витрати Європейської Комісії;')
        self.assertTrue(u('Orders adp Merkur GmbH to bear its own costs and to pay the costs incurred by Play\u2019n GO Marks ltd.;').endswith('GO Marks ltd.;'))
        self.assertIn('витрати Gall-Pharma GmbH.', u('L\u2019EUIPO supportera ses propres dépens ainsi que les dépens de Gall \u2011 Pharma GmbH.'))
        pam = p.Pamiat()
        pam.punkty['Area of 0.5 km 2.'] = 'Площа 0,5 км 2.'
        self.assertEqual(pam.punkt_ua('Area of 0.5 km 2.'), 'Площа 0,5 км\u00b2.')
        self.assertIn(' та всі судові витрати VT ', u('Orders the European Commission, in addition to bearing its own costs, to pay all of the costs incurred by VT both in the proceedings at first instance and in the appeal proceedings.'))

    def test_u_perevirtsi(self):
        """Звірка назв — частина загальної перевірки, тож її проходить і вся пам'ять (test_pamiat)."""
        self.assertTrue(p.zauvazhennia('Orders Acme Foods GmbH to pay the costs.', 'Acme Fods GmbH несе судові витрати.', []))


if __name__ == '__main__':
    unittest.main()
