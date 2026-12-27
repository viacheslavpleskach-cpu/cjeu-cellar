"""Пошук у вебсервісі EUR-Lex (SOAP) — лише в GitHub Actions: логін і пароль беруться із секретів
EURLEX_KORYSTUVACH і EURLEX_PAROL і ніде не виводяться.

  python3 -I cellar/eurlex.py test --vyhid rezultat.json
  python3 -I cellar/eurlex.py zvirka --perelik robocha/perelik.jsonl.gz --vyhid zvirka-eurlex.json [--meta vydannia/meta.json]
  python3 -I cellar/eurlex.py poshuk --zapyt 'Text ~ "independence of judges" AND DN = 6????CJ????' \
          [--storinok 1] [--rozmir 100] [--mova en] --vyhid rezultat.json

Вебсервіс шукає (зокрема по тексту всіма мовами ЄС), але файлів документів не віддає — тексти беруться з CELLAR.
Добовий ліміт викликів — 1000 (облікового запису власника); скрипт робить не більше --maks-vyklykiv за запуск.

Автор: В'ячеслав Плескач
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from xml.sax.saxutils import escape
import xml.etree.ElementTree as ET

ADRESA = 'https://eur-lex.europa.eu/EURLexWebService'
UA = 'SDI-cjeu/1.0'
CELEX_RE = re.compile(r'\b[0-9CE][0-9]{4}[A-Z]{1,2}[0-9]{4}(?:\([0-9]{1,2}\))?\b')

SHABLON = '''<soap:Envelope xmlns:soap="http://www.w3.org/2003/05/soap-envelope" xmlns:sear="http://eur-lex.europa.eu/search">
<soap:Header>
<wsse:Security xmlns:wsse="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd" soap:mustUnderstand="true">
<wsse:UsernameToken xmlns:wsu="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd" wsu:Id="UsernameToken-1">
<wsse:Username>{korystuvach}</wsse:Username>
<wsse:Password Type="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-username-token-profile-1.0#PasswordText">{parol}</wsse:Password>
</wsse:UsernameToken>
</wsse:Security>
</soap:Header>
<soap:Body>
<sear:searchRequest>
<sear:expertQuery><![CDATA[{zapyt}]]></sear:expertQuery>
<sear:page>{storinka}</sear:page>
<sear:pageSize>{rozmir}</sear:pageSize>
<sear:searchLanguage>{mova}</sear:searchLanguage>
</sear:searchRequest>
</soap:Body>
</soap:Envelope>'''

# Тестовий набір: відомі рішення, повнотекстовий пошук, загальні кількості (порівняння з CELLAR: Суд 15 511, Загальний суд 10 044)
TESTY = [
    ('одне рішення за CELEX (C-791/19)', 'DN = 62019CJ0791', 5),
    ('кілька CELEX (C-585/18, C-313/23, C-424/24)', 'DN = 62018CJ0585 OR DN = 62023CJ0313 OR DN = 62024CJ0424', 10),
    ('повний текст: «independence of judges» у рішеннях Суду 2023 р.', 'DN = 62023CJ???? AND Text ~ "independence of judges"', 20),
    ('кількість: рішення Суду (CJ)', 'DN = 6????CJ????', 1),
    ('кількість: рішення Загального суду (TJ)', 'DN = 6????TJ????', 1),
]


class PomylkaEurlex(Exception):
    pass


class ZavelykaStorinka(PomylkaEurlex):
    pass


ROZMIRY = (1000, 500, 250, 100, 50, 20, 10)


def _oblikovi():
    k, p = os.environ.get('EURLEX_KORYSTUVACH', ''), os.environ.get('EURLEX_PAROL', '')
    if not k or not p:
        raise PomylkaEurlex('немає секретів EURLEX_KORYSTUVACH / EURLEX_PAROL')
    return k, p


def _opys_vidpovidi(kod, adresa, zah):
    """Стан відповіді для журналу: код HTTP, куди переспрямовано, тип і ознаки захисту сайту. Без них порожню відповідь
    (27.12.2026: «не XML: b''») не відрізнити від відмови в доступі."""
    ch = [f'HTTP {kod}']
    if adresa and adresa != ADRESA:
        ch.append('переспрямовано на ' + adresa.split('?')[0])
    for k in ('content-type', 'server', 'x-amzn-waf-action', 'x-cache', 'retry-after'):
        if zah.get(k):
            ch.append(f'{k}: {zah.get(k)}')
    return '; '.join(ch)


def _bez_sekretiv(t):
    for s in _oblikovi():
        if s:
            t = t.replace(s, '***')
    return t


def _lokalne(tag):
    return tag.rsplit('}', 1)[-1]


def rozibraty(xml_bytes):
    """Розбір відповіді: SOAP Fault → PomylkaEurlex; інакше totalhits, numhits і результати."""
    root = ET.fromstring(xml_bytes)
    for el in root.iter():
        if _lokalne(el.tag) == 'Fault':
            tekst = ' '.join(t.strip() for t in el.itertext() if t.strip())
            if 'WS_PAGE_SIZE_TOO_BIG' in tekst:
                raise ZavelykaStorinka('SOAP Fault: ' + tekst[:500])
            raise PomylkaEurlex('SOAP Fault: ' + tekst[:500])
    sr = next((el for el in root.iter() if _lokalne(el.tag) == 'searchResults'), None)
    if sr is None:
        raise PomylkaEurlex('у відповіді немає searchResults')
    vidp = {'totalhits': None, 'numhits': None, 'rezultaty': []}
    for ch in sr:
        n = _lokalne(ch.tag)
        if n in ('totalhits', 'numhits', 'page', 'language'):
            vidp[n] = int(ch.text) if (ch.text or '').strip().isdigit() else (ch.text or '').strip()
        elif n == 'result':
            r = {'reference': '', 'rank': '', 'document_link': '', 'nazva': '', 'celex': '', 'polia': {}}
            for x in ch:
                xn = _lokalne(x.tag)
                if xn in ('reference', 'rank'):
                    r[xn] = (x.text or '').strip()
                elif xn == 'document_link':
                    r['document_link'] = (x.text or x.get('href') or '').strip()
                elif xn == 'content':
                    for el in x.iter():  # поле = батьківський елемент VALUE
                        for y in el:
                            t = (y.text or '').strip()
                            if _lokalne(y.tag) != 'VALUE' or not t:
                                continue
                            nazva = _lokalne(el.tag)
                            r['polia'].setdefault(nazva, [])
                            if t not in r['polia'][nazva] and len(r['polia'][nazva]) < 5:
                                r['polia'][nazva].append(t[:400])
                    for el in x.iter():
                        if _lokalne(el.tag) == 'EXPRESSION_TITLE':
                            v = next((y for y in el.iter() if _lokalne(y.tag) == 'VALUE'), None)
                            if v is not None and (v.text or '').strip():
                                r['nazva'] = v.text.strip()
                                break
                    if r['polia'].get('ID_CELEX'):
                        r['celex'] = r['polia']['ID_CELEX'][0]
                    else:
                        m = CELEX_RE.findall(' '.join(x.itertext()))
                        r['celex'] = next((c for c in m if c.startswith('6')), m[0] if m else '')
            vidp['rezultaty'].append(r)
    return vidp


class Klient:
    def __init__(self, maks_vyklykiv=20, interval=1.0):
        self.k, self.p = _oblikovi()
        self.vyklykiv, self.maks, self.interval, self._ost = 0, maks_vyklykiv, interval, 0.0
        self.maks_rozmir = None  # допустимий розмір сторінки облікового запису (визначається за WS_PAGE_SIZE_TOO_BIG)

    def zapyt(self, zapyt, storinka=1, rozmir=10, mova='en'):
        """Запит із автоматичним зменшенням сторінки за WS_PAGE_SIZE_TOO_BIG.
        Увага: зі зменшеним розміром номер сторінки рахується в новому розмірі."""
        rozmir = min(rozmir, self.maks_rozmir or rozmir)
        while True:
            try:
                return self._zapyt(zapyt, storinka, rozmir, mova)
            except ZavelykaStorinka:
                menshi = [r for r in ROZMIRY if r < rozmir]
                if not menshi:
                    raise
                rozmir = self.maks_rozmir = menshi[0]
                print(f'  розмір сторінки зменшено до {rozmir} (WS_PAGE_SIZE_TOO_BIG)', flush=True)

    def _zapyt(self, zapyt, storinka=1, rozmir=10, mova='en'):
        if self.vyklykiv >= self.maks:
            raise PomylkaEurlex(f'досягнуто межі викликів за запуск ({self.maks})')
        chekaty = self._ost + self.interval - time.monotonic()
        if chekaty > 0:
            time.sleep(chekaty)
        self._ost = time.monotonic()
        self.vyklykiv += 1
        tilo = SHABLON.format(korystuvach=escape(self.k), parol=escape(self.p), zapyt=zapyt.replace(']]>', ''),
                              storinka=int(storinka), rozmir=int(rozmir), mova=escape(mova)).encode('utf-8')
        req = urllib.request.Request(ADRESA, data=tilo, headers={
            'Content-Type': 'application/soap+xml; charset=utf-8', 'User-Agent': UA})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                dani = r.read()
                opys = _opys_vidpovidi(r.status, r.geturl(), r.headers)
        except urllib.error.HTTPError as e:
            dani = e.read() or b''
            try:
                return rozibraty(dani)  # SOAP Fault приходить із кодом 500
            except ZavelykaStorinka:
                raise
            except PomylkaEurlex as pe:
                raise PomylkaEurlex(_bez_sekretiv(f'HTTP {e.code}: {pe}'))
            except ET.ParseError:
                raise PomylkaEurlex(_bez_sekretiv(f'{_opys_vidpovidi(e.code, e.geturl(), e.headers or {})}: {dani[:300]!r}'))
        try:
            return rozibraty(dani)
        except PomylkaEurlex as pe:
            raise PomylkaEurlex(_bez_sekretiv(str(pe)))
        except ET.ParseError:
            raise PomylkaEurlex(_bez_sekretiv(f'не XML ({opys}): {dani[:300]!r}'))


def _korotko(v, skilky=5):
    return [{'celex': r['celex'], 'nazva': r['nazva'][:160]} for r in v['rezultaty'][:skilky]]


def cmd_test(a):
    kl = Klient(maks_vyklykiv=10)
    zvit = {'chas': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'testy': []}
    ok = True
    for nazva, zapyt, rozmir in TESTY:
        t = {'nazva': nazva, 'zapyt': zapyt}
        try:
            v = kl.zapyt(zapyt, rozmir=rozmir)
            t.update({'stan': 'ok', 'totalhits': v['totalhits'], 'numhits': v['numhits'], 'pershi': _korotko(v),
                      'polia_pershoho': sorted(v['rezultaty'][0]['polia'])[:40] if v['rezultaty'] else []})
        except PomylkaEurlex as e:
            ok = False
            t.update({'stan': 'pomylka', 'pomylka': str(e)})
            if 'Fault' in str(e) and zvit['testy'] == []:
                zvit['testy'].append(t)
                break  # автентифікація чи формат запиту — далі немає сенсу витрачати виклики
        zvit['testy'].append(t)
    zvit['vyklykiv'] = kl.vyklykiv
    json.dump(zvit, open(a.vyhid, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    for t in zvit['testy']:
        print(f"{'OK ' if t['stan'] == 'ok' else 'ПОМИЛКА'} {t['nazva']}: "
              + (f"знайдено {t['totalhits']}; " + ', '.join(x['celex'] for x in t['pershi']) if t['stan'] == 'ok'
                 else t['pomylka']))
    print(f'викликів: {kl.vyklykiv}')
    return 0 if ok else 1


def cmd_poshuk(a):
    kl = Klient(maks_vyklykiv=a.maks_vyklykiv)
    vsi, total = [], None
    for s in range(1, a.storinok + 1):
        v = kl.zapyt(a.zapyt, storinka=s, rozmir=min(a.rozmir, kl.maks_rozmir or a.rozmir), mova=a.mova)
        total = v['totalhits']
        vsi += v['rezultaty']
        if not v['rezultaty'] or len(vsi) >= (total or 0):
            break
    rez = {'zapyt': a.zapyt, 'mova': a.mova, 'chas': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
           'totalhits': total, 'otrymano': len(vsi), 'vyklykiv': kl.vyklykiv,
           'rezultaty': [{k: r[k] for k in ('celex', 'nazva', 'reference', 'rank', 'document_link')} for r in vsi]}
    json.dump(rez, open(a.vyhid, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'знайдено {total}; отримано {len(vsi)}; викликів {kl.vyklykiv}')
    return 0


def _usi_celex(kl, zapyt, rozmir=1000):
    """Усі CELEX за запитом посторінково (розмір сторінки — допустимий для облікового запису). Повертає (множина, totalhits)."""
    usi, total, s = set(), None, 1
    v = kl.zapyt(zapyt, storinka=1, rozmir=rozmir)  # перший виклик визначає допустимий розмір
    rozmir = min(rozmir, kl.maks_rozmir or rozmir)
    while True:
        total = v['totalhits'] or 0
        usi |= {r['celex'] for r in v['rezultaty'] if r['celex']}
        if not v['rezultaty'] or s * rozmir >= total:
            return usi, total
        s += 1
        v = kl.zapyt(zapyt, storinka=s, rozmir=rozmir)


def cmd_zvirka(a):
    """Звірка повноти переліку CELLAR з EUR-Lex: рішення Суду (CJ) і Загального суду (TJ), за роками справ
    (запит DN = 6РРРР<суд>* NOT DN = 6РРРР<суд>*_* — разом із номерами з суфіксом «(01)», але без окремих
    документів-резюме _SUM, _RES, _INF, яких у EUR-Lex утричі більше, ніж рішень; так видача не впирається
    в межу EUR-Lex у 10 000 результатів на пошук). Якщо досягнуто межі викликів, записується неповний
    результат (obirvano) за опрацьовані роки."""
    import gzip
    perelik = {}
    with gzip.open(a.perelik, 'rt', encoding='utf-8') as f:
        for line in f:
            z = json.loads(line)
            perelik[z['celex']] = z
    rik_z = a.z_roku or 1954
    rik_do = dt.date.today().year
    kl = Klient(maks_vyklykiv=a.maks_vyklykiv, interval=1.0)
    rez = {'chas': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'roky': [rik_z, rik_do], 'sudy': {}}
    obirvano = ''
    for sud in ('CJ', 'TJ'):
        if obirvano:
            break
        usi, total, dubli, ostannii = set(), 0, 0, rik_z - 1
        for rik in range(rik_z, rik_do + 1):
            try:
                u, t = _usi_celex(kl, f'DN = 6{rik}{sud}* NOT DN = 6{rik}{sud}*_*')
            except PomylkaEurlex as e:
                if 'межі викликів' not in str(e):
                    raise
                obirvano = f'{sud} {rik}: {e}'
                print(f'  звірку обірвано: {obirvano}', flush=True)
                break
            usi |= u
            total += t
            dubli += max(0, t - len(u))
            ostannii = rik
        if ostannii < rik_z:
            continue
        cellar = {c for c in perelik if c[5:7] == sud and rik_z <= int(c[1:5]) <= ostannii}
        # Видача EUR-Lex посторінково нестабільна: той самий документ трапляється на двох сторінках
        # (povtoriv_u_vydachi), а інший натомість не трапляється жодного разу. Тому номери «лише в CELLAR»
        # дошукуються прямим запитом (по 10 за виклик); номери із суфіксом «(01)» так не перевірити — дужки
        # в запиті дають WS_QUERY_SYNTAX_ERROR.
        dochytano = 0
        if not obirvano:
            bez_suf = [c for c in sorted(cellar - usi) if '(' not in c][:300]
            for i in range(0, len(bez_suf), 10):
                chastyna = bez_suf[i:i + 10]
                try:
                    u, _ = _usi_celex(kl, ' OR '.join(f'DN = {c}' for c in chastyna), rozmir=kl.maks_rozmir or 100)
                except PomylkaEurlex as e:
                    if 'межі викликів' not in str(e):
                        raise
                    obirvano = f'{sud}, дошукування: {e}'
                    break
                nove = u & set(chastyna)
                usi |= nove
                dochytano += len(nove)
        lyshe_e = sorted(usi - cellar)
        lyshe_c = sorted(cellar - usi)
        # стан для клієнта (аудит № 29): збіг множин CELEX, розбіжність чи не перевірено (обірвано до кінця років)
        stan = 'ne_perevireno' if obirvano else ('zbih' if not lyshe_e and not lyshe_c else 'rozbizhnist')
        rez['sudy'][sud] = {'stan': stan, 'roky': [rik_z, ostannii], 'eurlex_totalhits': total, 'eurlex_unikalnykh': len(usi), 'cellar': len(cellar),
                            'povtoriv_u_vydachi': dubli, 'dochytano': dochytano, 'lyshe_eurlex': len(lyshe_e), 'lyshe_cellar': len(lyshe_c),
                            'pryklady_lyshe_eurlex': lyshe_e[:200], 'pryklady_lyshe_cellar': lyshe_c[:200]}
        print(f'{sud} ({rik_z}–{ostannii}): EUR-Lex {len(usi)} (totalhits {total}); CELLAR {len(cellar)}; '
              f'лише в EUR-Lex {len(lyshe_e)}, лише в CELLAR {len(lyshe_c)}', flush=True)
    rez['vyklykiv'] = kl.vyklykiv
    if obirvano:
        rez['obirvano'] = obirvano
    rez['maks_rozmir_storinky'] = kl.maks_rozmir or 1000
    json.dump(rez, open(a.vyhid, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if a.meta and os.path.exists(a.meta):
        m = json.load(open(a.meta, encoding='utf-8'))
        stany = [d.get('stan') for d in rez['sudy'].values()]
        zah = ('ne_perevireno' if obirvano or len(stany) < 2 else
               'rozbizhnist' if 'rozbizhnist' in stany else 'zbih')
        m['zvirka_eurlex'] = {'stan': zah, 'chas': rez['chas'], 'roky': rez['roky'], 'vyklykiv': kl.vyklykiv,
                              'prymitka': f'звірено роки справ {rez["roky"][0]}–{rez["roky"][1]}; інші роки цією звіркою не перевірено',
                              **({'obirvano': obirvano} if obirvano else {}),
                              'maks_rozmir_storinky': rez['maks_rozmir_storinky'],
                              **{s: {k: v for k, v in d.items() if not k.startswith('pryklady')} for s, d in rez['sudy'].items()}}
        json.dump(m, open(a.meta, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(f'викликів: {kl.vyklykiv}')
    return 3 if obirvano else 0


def zapysaty_zbii(shliakh_meta, prychyna, poperednia=None):
    """Звірка не вдалася: у meta.json — «не перевірено» зі справжньою причиною й датою останньої вдалої звірки (файл
    zvirka-eurlex.json попереднього релізу); у GitHub Actions — ще й попередження в підсумку запуску. Реліз це не зупиняє."""
    ostannia = ''
    if poperednia and os.path.exists(poperednia):
        try:
            p = json.load(open(poperednia, encoding='utf-8'))
            ostannia = '' if p.get('obirvano') else p.get('chas', '')
        except (ValueError, AttributeError):
            pass
    if shliakh_meta and os.path.exists(shliakh_meta):
        m = json.load(open(shliakh_meta, encoding='utf-8'))
        m['zvirka_eurlex'] = {'stan': 'ne_perevireno', 'prychyna': 'збій звірки: ' + prychyna[:300],
                              'chas': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
                              **({'ostannia_vdala': ostannia} if ostannia else {})}
        json.dump(m, open(shliakh_meta, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if os.environ.get('GITHUB_ACTIONS') == 'true':
        t = 'Звірка повноти з EUR-Lex не вдалася: ' + ' '.join(prychyna[:300].split()) + (
            f' (остання вдала — {ostannia[:10]})' if ostannia else '')
        print('::warning title=EUR-Lex::' + t.replace('%', '%25'))
        if os.environ.get('GITHUB_STEP_SUMMARY'):
            with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as f:
                f.write(f'### {t}\n')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)
    p = sp.add_parser('test')
    p.add_argument('--vyhid', default='rezultat.json')
    p = sp.add_parser('poshuk')
    p.add_argument('--zapyt', required=True, help='запит мовою розширеного пошуку EUR-Lex (expert query)')
    p.add_argument('--storinok', type=int, default=1)
    p.add_argument('--rozmir', type=int, default=100, help='результатів на сторінку (до 1000)')
    p.add_argument('--mova', default='en')
    p.add_argument('--maks-vyklykiv', type=int, default=20)
    p.add_argument('--vyhid', default='rezultat.json')
    p = sp.add_parser('zvirka', help='звірка повноти переліку CELLAR з EUR-Lex')
    p.add_argument('--perelik', default='robocha/perelik.jsonl.gz')
    p.add_argument('--vyhid', default='zvirka-eurlex.json')
    p.add_argument('--meta', help='meta.json, куди дописати підсумок звірки')
    p.add_argument('--poperednia', help='zvirka-eurlex.json попереднього релізу — для дати останньої вдалої звірки, якщо ця не вдасться')
    p.add_argument('--z-roku', type=int, help='звіряти лише роки справ від цього (тижнева звірка — останні 3 роки)')
    p.add_argument('--maks-vyklykiv', type=int, default=500)
    a = ap.parse_args()
    try:
        sys.exit({'test': cmd_test, 'poshuk': cmd_poshuk, 'zvirka': cmd_zvirka}[a.cmd](a))
    except (PomylkaEurlex, OSError) as e:       # OSError — зокрема обрив з'єднання й тайм-аут
        print(f'ПОМИЛКА: {e}', file=sys.stderr)
        if a.cmd == 'zvirka':
            zapysaty_zbii(a.meta, _bez_sekretiv(str(e)) if os.environ.get('EURLEX_PAROL') else str(e), a.poperednia)
        sys.exit(2)


if __name__ == '__main__':
    main()
