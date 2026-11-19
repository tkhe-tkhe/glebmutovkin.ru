# Конвертер исходника гайда в тело + мету сайта.
#
#   python3 tools/gaid.py <исходник.html> <slug>
#
# Исходники гайдов свёрстаны по-разному: у одного разделы — h1 подряд,
# у другого — группы h1, внутри карточки <article class='plugin-card'>.
# Опираемся на заголовки и на известные классы генератора, всё остальное
# разворачиваем в плоский поток.
#
# Кладёт:
#   src/content/gaidy/<slug>.html     тело
#   src/data/gaidy/<slug>.json        мета, оглавление, источники
#   src/images/gaidy/<slug>/NN.png    картинки, вынутые из base64
#
# Название и подводку берём с обложки исходника — их можно поправить руками
# в json, вёрстка от этого не зависит.

import base64
import html
import json
import os
import re
import sys

ISHODNIK, SLUG = sys.argv[1], sys.argv[2]
KOREN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IMG_DIR = os.path.join(KOREN, 'src/images/gaidy', SLUG)

s = open(ISHODNIK, encoding='utf-8').read()

# --- какой это исходник ------------------------------------------------------
# Четыре вёрстки, три ветки кода. Первые два (гайды про Logic и UAD) опознаются
# по обложке <section class='cover'>. Третий — «справочник»: у него своя
# боковая панель с поиском, разделы набраны h2, подразделы h3, а название
# стоит в единственном h1. Четвёртый — «инструкция» (Sennheiser EW-D): обложка
# <div class="cover" id="top">, разделы <section id=…><h2>NN. …</h2>, врезки
# <aside class="callout">, схемы <figure class="flow">, источники <ol class="sources">.
# Ветки не смешиваем: правка в одной не должна ронять другую.
INSTRUKCIYA = '<div class="cover" id="top">' in s
SPRAVOCHNIK = not INSTRUKCIYA and not re.search(r"<section class=['\"]cover['\"]>", s)

# Что скармливаем pandoc для EPUB. Обычно сам исходник; ветка «инструкция»
# подменяет его очищенным телом: в её исходнике вся оснастка страницы
# (панель, поиск, кнопки), и pandoc тащил бы её в книгу.
EPUB_VHOD = ISHODNIK

# Что уже лежит в мете. Поля, которых нет в исходнике (подводка, область,
# текст плашки «Как читать»), проставляются руками — и должны пережить
# следующий прогон скрипта, иначе правка гайда молча сотрёт их.
PUT_META = os.path.join(KOREN, f'src/data/gaidy/{SLUG}.json')
BYLO = json.load(open(PUT_META, encoding='utf-8')) if os.path.exists(PUT_META) else {}

# из разметки в чистый текст: снять теги и раскрыть сущности,
# иначе в оглавление уезжает «Preamp &amp; EQ»
tekst = lambda x: html.unescape(re.sub(r'<[^>]+>', '', x or '')).strip()

if INSTRUKCIYA:
    # ==========================================================================
    # Профиль «инструкция»: <main> с обложкой <div class="cover" id="top">,
    # своим оглавлением <div class="toc">, 24 разделами <section id=…> с h2
    # «NN. Название», подразделами h3, врезками, схемами-потоками и списком
    # источников <ol class="sources">. Панель сверху (поиск, шрифт, тема,
    # печать), боковое оглавление и скрипт — оснастка страницы, сайт даёт свою.
    # ==========================================================================
    kartinki = []

    telo = re.search(r'<main>(.*?)</main>', s, re.S).group(1)

    # --- обложка: название, подводка, редакция ------------------------------
    obl = re.search(r'<div class="cover" id="top">(.*?)</div><div class="toc">', telo, re.S)
    if not obl:
        sys.exit('ОШИБКА: обложка <div class="cover" id="top"> не найдена')
    o = obl.group(1)
    bez_br = lambda x: tekst(re.sub(r'<br\s*/?>', ' ', x))
    nazvanie = bez_br(re.search(r'<h1>(.*?)</h1>', o, re.S).group(1))
    podzagolovok = bez_br(re.search(r'<p class="subtitle">(.*?)</p>', o, re.S).group(1))
    abzacy = [bez_br(x) for x in re.findall(r'<p>(.*?)</p>', o, re.S)]
    redakciya = re.search(r'<p class="meta">(.*?)</p>', o, re.S)

    # Подводка по умолчанию — слова обложки: подзаголовок и первая строка под ним.
    # Правится руками в json, следующий прогон правку сохранит.
    podvodka = podzagolovok
    if abzacy:
        podvodka += ': ' + abzacy[0][0].lower() + abzacy[0][1:].rstrip('.')

    # дата редакции «14 октября 2026 года» -> «Октябрь 2026»
    MESYACY = {'января': 'Январь', 'февраля': 'Февраль', 'марта': 'Март', 'апреля': 'Апрель',
               'мая': 'Май', 'июня': 'Июнь', 'июля': 'Июль', 'августа': 'Август',
               'сентября': 'Сентябрь', 'октября': 'Октябрь', 'ноября': 'Ноябрь',
               'декабря': 'Декабрь'}
    data_ish = ''
    if redakciya:
        d = re.search(r'(\d{1,2}) (' + '|'.join(MESYACY) + r') (\d{4})', tekst(redakciya.group(1)))
        if d:
            data_ish = f'{MESYACY[d.group(2)]} {d.group(3)}'

    # обложку и своё оглавление снимаем целиком
    telo = telo[obl.end() - len('<div class="toc">'):]
    telo = re.sub(r'<div class="toc">.*?</ol></div>', '', telo, count=1, flags=re.S)

    # --- оснастка страницы внутри разделов -----------------------------------
    telo = re.sub(r'<div class="footer-nav">.*?</div>', '', telo, flags=re.S)  # «← →» между разделами
    telo = re.sub(r'<p class="endmark">.*?</p>', '', telo, flags=re.S)         # повтор редакции
    telo = re.sub(r'<button[^>]*>.*?</button>', '', telo, flags=re.S)          # «Сохранить карточку»
    telo = re.sub(r'<a class="backtop[^>]*>.*?</a>', '', telo, flags=re.S)

    # --- разделы: <section id=X><h2>T</h2> -> <h2 id=X>T</h2>, обёртку снимаем --
    # Обёртки не оставляем: правило .gaid section[id] делает из них карточки
    # справочника по плагинам (линия сверху, отступ), а здесь разделы плоские.
    telo = re.sub(r'<section id="([^"]+)">\s*<h2>(.*?)</h2>', r'<h2 id="\1">\2</h2>', telo, flags=re.S)
    telo = telo.replace('</section>', '')
    if '<section' in telo:
        sys.exit('ОШИБКА: остался <section> без h2 — раздел не распознан')
    telo = re.sub(r'<h3 class="page-break-print">', '<h3>', telo)              # это про печать

    # --- врезки: цветная коробка -> выноска с левой линией и меткой ----------
    # callout good (зелёная) и callout note (жёлтая) сводим к одной .note:
    # состояние показывается меткой, а не цветом.
    def vrezka(m):
        vnutri = m.group(1)
        z = re.match(r'\s*<strong>(.*?)</strong>', vnutri, re.S)
        metka = tekst(z.group(1)) if z else ''
        if z:
            vnutri = vnutri[z.end():]
        if '<p' not in vnutri and '<ul' not in vnutri:
            vnutri = f'<p>{vnutri.strip()}</p>'
        return '<div class="note">' + (f'<b>{metka}</b>' if metka else '') + vnutri + '</div>'


    telo = re.sub(r'<aside class="callout (?:note|good)">(.*?)</aside>', vrezka, telo, flags=re.S)
    if '<aside' in telo:
        sys.exit('ОШИБКА: остался <aside> неизвестного вида — врезка не распознана')

    # --- схемы-потоки, пометки, таблицы, шаги ---------------------------------
    telo = telo.replace('<figure class="flow">', '<figure class="potok">')
    telo = re.sub(r'<span class="tag">(.*?)</span>', r'<b>\1</b>', telo, flags=re.S)
    telo = telo.replace('<div class="table-wrap">', '<div class="tbl">')
    telo = telo.replace('<ol class="steps">', '<ol>')

    # --- карточка настройки ----------------------------------------------------
    # В исходнике поля редактируются нажатием, а кнопка скачивает txt. На сайте
    # скрипта нет, так что поля остаются бланком из подчёркиваний, а абзац,
    # обещающий редактирование, заменяем: иначе он говорил бы неправду.
    # Скачанный HTML остаётся рабочим — там скрипт на месте.
    telo = re.sub(r'<span class="editable"[^>]*>(.*?)</span>', r'\1', telo, flags=re.S)
    STARY = ('Поля в HTML редактируются нажатием; кнопка «Сохранить карточку» скачивает '
             'отдельный текстовый файл. В PDF поля предназначены для печати и заполнения от руки.')
    NOVYI = ('Поля можно заполнить в скачанном HTML: они редактируются нажатием, а кнопка '
             '«Сохранить карточку» скачивает отдельный текстовый файл. В PDF поля предназначены '
             'для печати и заполнения от руки.')
    if STARY in telo:
        telo = telo.replace(STARY, NOVYI)
    else:
        print('  ВНИМАНИЕ: абзац про редактирование карточки не найден — проверьте раздел '
              '«Моя настройка»: на сайте поля не редактируются')

    # --- источники: <ol class="sources"> -> <ol class="srclist"> -------------
    # Берём id (на него ссылаются «Проверка по документации: [2]»), номер из
    # «[N] Название» и адрес. Номер и порядок оставляем как в исходнике.
    istochniki, punkty = {}, ''
    spisok = re.search(r'<ol class="sources">(.*?)</ol>', telo, re.S)
    if spisok:
        for m in re.finditer(
            r'<li id="(src-[^"]+)"><b>\[(\d+)\]\s*(.*?)</b>.*?<a href="([^"]+)"', spisok.group(1), re.S
        ):
            iid, n, nazv, url = m.group(1), m.group(2), tekst(m.group(3)), m.group(4)
            istochniki[n] = {'title': nazv, 'url': url}
            punkty += (f'<li id="{iid}"><span class="sn">{n}</span><div>{html.escape(nazv)}'
                       f'<a class="link" href="{url}" target="_blank" rel="noopener">{url}</a>'
                       f'</div></li>')
        telo = telo.replace(spisok.group(0), f'<ol class="srclist">{punkty}</ol>')
        if len(istochniki) != spisok.group(1).count('<li id="src-'):
            print('  ВНИМАНИЕ: часть источников не разобрана — сверьте список внизу с исходником')
    else:
        print('  ВНИМАНИЕ: список источников <ol class="sources"> не найден')

    # --- ссылки наружу: в новой вкладке, как у остальных гайдов ----------------
    telo = re.sub(
        r'<a href="(https?://[^"]+)"[^>]*>',
        r'<a class="link" href="\1" target="_blank" rel="noopener">',
        telo,
    )

    # --- примечание о редакции: во врезку наверх, как «Версии» у справочника ---
    if redakciya:
        telo = (f'<div class="note"><b>Версия руководства</b><p>{redakciya.group(1)}</p></div>\n'
                + telo.lstrip())

    # --- оглавление: только разделы --------------------------------------------
    toc = [
        {'href': '#' + m.group(1), 'label': tekst(m.group(2)), 'uroven': 1}
        for m in re.finditer(r'<h2 id="([^"]+)"[^>]*>(.*?)</h2>', telo, re.S)
    ]

    # --- проверка якорей: каждая внутренняя ссылка должна куда-то вести ----------
    idy = set(re.findall(r'\sid="([^"]+)"', telo))
    bitye = sorted(set(re.findall(r'href="#([^"]+)"', telo)) - idy)
    if bitye:
        print(f'  ВНИМАНИЕ: ссылки без цели: {", ".join(bitye)}')

    slov = len(re.sub(r'<[^>]+>', ' ', telo).split())

    meta = {
        'slug': SLUG,
        # название, подводка и область — первые значения из обложки; правленые
        # руками значения переживают следующий прогон
        'title': BYLO.get('title') or nazvanie,
        'lede': BYLO.get('lede') or podvodka,
        'oblast': BYLO.get('oblast') or 'звук',
        'data': BYLO.get('data') or data_ish or 'Август 2026',
        'god': BYLO.get('god') or (data_ish.split()[-1] if data_ish else '2026'),
        'kak_chitat': BYLO.get('kak_chitat', ''),
        'toc': toc,
        'istochniki': istochniki,
        'slov': slov,
        'min': max(1, round(slov / 160)),
    }

    os.makedirs(os.path.join(KOREN, 'src/content/gaidy'), exist_ok=True)
    os.makedirs(os.path.join(KOREN, 'src/data/gaidy'), exist_ok=True)
    open(os.path.join(KOREN, f'src/content/gaidy/{SLUG}.html'), 'w',
         encoding='utf-8').write(telo)
    open(os.path.join(KOREN, f'src/data/gaidy/{SLUG}.json'), 'w',
         encoding='utf-8').write(json.dumps(meta, ensure_ascii=False, indent=1))

    # EPUB собираем из очищенного тела, а не из исходника со всей оснасткой
    import tempfile
    _tmp = tempfile.NamedTemporaryFile('w', suffix='.html', delete=False, encoding='utf-8')
    _tmp.write(f'<!doctype html><html lang="ru"><head><meta charset="utf-8">'
               f'<title>{html.escape(meta["title"])}</title></head><body>'
               f'<h1>{html.escape(meta["title"])}</h1>{telo}</body></html>')
    _tmp.close()
    EPUB_VHOD = _tmp.name

    print(f'{SLUG}: разделов {len(toc)}',
          f'· подразделов {len(re.findall(r"<h3", telo))}',
          f'· таблиц {len(re.findall(r"<table", telo))}',
          f'· схем {len(re.findall(r"<figure", telo))}',
          f'· источников {len(istochniki)} · слов {slov}')

elif not SPRAVOCHNIK:
    # --- обложка: название, подводка, подпись ------------------------------------
    # Генератор этих гайдов пишет атрибуты то в одинарных кавычках (август 2026),
    # то в двойных (версия 1.2 гайда про Logic, ноябрь 2026), и с ноября даёт
    # заголовкам обложки id. Поэтому ниже кавычки в узорах — ['"], а теги
    # заголовков — <h1[^>]*>.
    oblozhka = re.search(r"<section class=['\"]cover['\"]>(.*?)</section>", s, re.S)
    nazvanie = podvodka = ''
    data_ish = ''
    if oblozhka:
        o = oblozhka.group(1)
        nazvanie = tekst(re.search(r'<h1[^>]*>(.*?)</h1>', o, re.S).group(1))
        h2 = re.search(r'<h2[^>]*>(.*?)</h2>', o, re.S)
        # дата редакции с обложки: «версия 1.2 · 19 ноября 2026» -> «Ноябрь 2026»
        MESYACY = {'января': 'Январь', 'февраля': 'Февраль', 'марта': 'Март',
                   'апреля': 'Апрель', 'мая': 'Май', 'июня': 'Июнь', 'июля': 'Июль',
                   'августа': 'Август', 'сентября': 'Сентябрь', 'октября': 'Октябрь',
                   'ноября': 'Ноябрь', 'декабря': 'Декабрь'}
        d = re.search(r'(\d{1,2}) (' + '|'.join(MESYACY) + r') (\d{4})', tekst(o))
        if d:
            data_ish = f'{MESYACY[d.group(2)]} {d.group(3)}'
        podvodka = tekst(h2.group(1)) if h2 else ''
        # обложка иногда набрана капслоком («UAD PLUG-INS») — в каталоге сайта это
        # крик. Тогда берём написание из <title> документа, до тире.
        if nazvanie == nazvanie.upper():
            zag = re.search(r'<title>(.*?)</title>', s, re.S)
            if zag:
                nazvanie = tekst(zag.group(1)).split('—')[0].strip()

    # --- картинки: base64 -> файлы, в теле остаётся метка IMG:NN ------------------
    os.makedirs(IMG_DIR, exist_ok=True)
    kartinki = []


    def vynut(m):
        tag = m.group(0)
        d = re.search(r"src=['\"]data:image/([a-z+]+);base64,([^'\"]+)['\"]", tag)
        if not d:
            return tag
        n = len(kartinki) + 1
        imya = f'{n:02d}.{"jpg" if d.group(1) == "jpeg" else d.group(1)}'
        open(os.path.join(IMG_DIR, imya), 'wb').write(base64.b64decode(d.group(2)))
        kartinki.append(imya)
        alt = re.search(r"alt=['\"]([^'\"]*)", tag)
        return f'<img src="IMG:{n:02d}" alt="{html.escape(alt.group(1)) if alt else ""}">'


    s = re.sub(r'<img[^>]*>', vynut, s)

    # --- отрезаем всё, что заменяется оснасткой сайта ------------------------------
    s = re.sub(r'<nav>.*?</nav>', '', s, flags=re.S)                 # своё оглавление
    s = re.sub(r"<section class=['\"]cover['\"]>.*?</section>", '', s, flags=re.S)
    s = re.sub(r"<a class=['\"]top['\"].*?</a>", '', s, flags=re.S)          # кнопка «наверх»
    s = re.sub(r'<input[^>]*>', '', s)                               # свой поиск по гайду
    s = re.sub(r"<p id=['\"]empty['\"].*?</p>", '', s, flags=re.S)
    telo = s[s.find('<h1'):s.rfind('</main>')]

    # --- источники: свой блок внизу ------------------------------------------------
    i = re.search(r"<h1 id=['\"]sources['\"]", telo).start()
    hvost, telo = telo[i:], telo[:i]

    svepka = re.search(r'<p>(.*?)</p>', hvost, re.S)
    istochniki = {}
    for m in re.finditer(
        r"<div class=['\"]source['\"] id=['\"]src-([^'\"]+)['\"]><strong>[^<]+</strong>\s*—\s*(.*?)"
        r"<a href=['\"]([^'\"]+)['\"]>.*?</a></div>",
        hvost,
        re.S,
    ):
        kod, nazv, url = m.group(1), m.group(2).strip().rstrip(':').strip(), m.group(3)
        istochniki[kod] = {'title': re.sub(r'<[^>]+>', '', nazv), 'url': url}

    # --- карточки: у каждой свой id, по нему строится второй уровень оглавления ----
    karty = []
    for m in re.finditer(
        r"<article class=['\"]plugin-card['\"] id=['\"]([^'\"]+)['\"][^>]*>\s*<h2[^>]*>(.*?)</h2>", telo, re.S
    ):
        karty.append({'id': m.group(1), 'label': tekst(m.group(2))})

    telo = re.sub(r"<article class=['\"]plugin-card['\"] id=['\"]([^'\"]+)['\"][^>]*>", r'<section id="\1">', telo)
    telo = telo.replace('</article>', '</section>')
    telo = re.sub(r"<section class=['\"]category['\"]>", '<section>', telo)
    telo = re.sub(r"<span class=['\"]status['\"]>(.*?)</span>", r'<div class="status">\1</div>', telo,
                  flags=re.S)

    # --- заголовки на уровень ниже: h1 исходника = раздел = h2 на сайте -----------
    telo = re.sub(r'<(/?)h3([ >])', r'<\1h4\2', telo)
    telo = re.sub(r'<(/?)h2([ >])', r'<\1h3\2', telo)
    telo = re.sub(r'<(/?)h1([ >])', r'<\1h2\2', telo)


    # --- врезки: коробку с заливкой заменяем выноской с левой линией --------------
    def vrezka(m):
        tip, vnutri = m.group(1) or '', m.group(2)
        zagolovok = re.match(r'\s*<strong>(.*?)</strong>', vnutri, re.S)
        metka = tekst(zagolovok.group(1)).rstrip('.') if zagolovok else ''
        if zagolovok:
            vnutri = vnutri[zagolovok.end():]
        if '<p' not in vnutri and '<ul' not in vnutri:
            vnutri = f'<p>{vnutri.strip()}</p>'
        klass = 'note stop' if tip.strip() in ('danger', 'warning') else 'note'
        return f'<div class="{klass}">' + (f'<b>{metka}</b>' if metka else '') + vnutri + '</div>'


    telo = re.sub(r"<(?:aside|div) class=['\"]callout ?([a-z]*)['\"]>(.*?)</(?:aside|div)>", vrezka, telo,
                  flags=re.S)

    # --- таблицы, пути в интерфейсе, сноски, ссылки -------------------------------
    telo = re.sub(r"<div class=['\"]table-wrap['\"]>", '<div class="tbl">', telo)
    telo = re.sub(r"<span class=['\"]app['\"]>(.*?)</span>", r'<code class="ui">\1</code>', telo, flags=re.S)
    telo = re.sub(
        r'<a class="cite" href="#src-([^"]+)">\[[^\]]+\]</a>',
        r'<a class="ref" href="#src-\1">\1</a>',
        telo,
    )
    telo = re.sub(
        r"<a href=['\"](https?://[^'\"]+)['\"]>",
        r'<a class="link" href="\1" target="_blank" rel="noopener">',
        telo,
    )
    telo = telo.replace('<figure>', '<figure class="risunok">')
    # кавычки атрибутов — к одному виду; только внутри тегов, апостроф в тексте не трогаем
    telo = re.sub(r'<[^>]+>', lambda m: m.group(0).replace("'", '"'), telo)

    # --- список источников внизу ---------------------------------------------------
    punkty = ''.join(
        f'<li id="src-{kod}"><span class="sn">{kod}</span><div>{html.escape(v["title"])}'
        f'<a class="link" href="{v["url"]}" target="_blank" rel="noopener">{v["url"]}</a></div></li>'
        for kod, v in istochniki.items()
    )
    telo += (
        '<h2 id="istochniki">Источники</h2>'
        + (f'<div class="note"><p>{tekst(svepka.group(1))}</p></div>' if svepka else '')
        + f'<ol class="srclist">{punkty}</ol>'
    )

    # --- оглавление: разделы и, если есть, карточки внутри них --------------------
    karty_po_id = {k['id']: k for k in karty}
    toc = []
    # два узора в одном проходе, чтобы порядок в оглавлении совпадал с порядком
    # в тексте. Раздельно: общий узор с необязательной группой съедал текст
    # до следующего </h2> и терял двадцать карточек из двадцати девяти.
    for m in re.finditer(r'<h2 id="([^"]+)">(.*?)</h2>|<section id="([^"]+)">', telo, re.S):
        if m.group(1):
            toc.append({'href': '#' + m.group(1), 'label': tekst(m.group(2)), 'uroven': 1})
        elif m.group(3) in karty_po_id:
            toc.append({'href': '#' + m.group(3), 'label': karty_po_id[m.group(3)]['label'],
                        'uroven': 2})

    slov = len(re.sub(r'<[^>]+>', ' ', telo).split())

    meta = {
        'slug': SLUG,
        'title': nazvanie,
        'lede': podvodka,
        'oblast': 'звук',
        'data': data_ish or BYLO.get('data', ''),
        'god': data_ish.split()[-1] if data_ish else BYLO.get('god', ''),
        'toc': toc,
        'istochniki': istochniki,
        'slov': slov,
        'min': max(1, round(slov / 160)),
    }

    os.makedirs(os.path.join(KOREN, 'src/content/gaidy'), exist_ok=True)
    os.makedirs(os.path.join(KOREN, 'src/data/gaidy'), exist_ok=True)
    open(os.path.join(KOREN, f'src/content/gaidy/{SLUG}.html'), 'w', encoding='utf-8').write(telo)
    open(os.path.join(KOREN, f'src/data/gaidy/{SLUG}.json'), 'w', encoding='utf-8').write(
        json.dumps(meta, ensure_ascii=False, indent=1)
    )

    print(f'{SLUG}: разделов {sum(1 for t in toc if t["uroven"] == 1)}',
          f'· карточек {sum(1 for t in toc if t["uroven"] == 2)}',
          f'· источников {len(istochniki)} · слов {slov} · картинок {len(kartinki)}')
else:
    # ==========================================================================
    # Профиль «справочник»: h1 — название, h2 — разделы, h3 — подразделы.
    # Обложки нет, зато есть своя боковая панель с поиском и переключателем
    # темы — всё это снимаем, оснастку даёт сайт.
    # ==========================================================================
    kartinki = []

    telo = re.search(r'<article class="article"[^>]*>(.*?)</article>', s, re.S).group(1)

    # якорь «#» перед каждым заголовком — часть чужой оснастки
    telo = re.sub(r'<a class="heading-anchor".*?</a>', '', telo, flags=re.S)

    # название: единственный h1. На сайте его рисует каркас, из тела убираем
    h1 = re.search(r'<h1[^>]*>(.*?)</h1>', telo, re.S)
    nazvanie = tekst(h1.group(1))
    telo = telo[h1.end():]

    # шапка исходника (версии панели и ядра, дата проверки) — во врезку.
    # Для справочника это не украшение: без версий половина полей теряет смысл.
    telo = re.sub(
        r'<aside class="document-meta">\s*<p>(.*?)</p>\s*</aside>',
        lambda m: f'<div class="note"><b>Версии</b><p>{m.group(1)}</p></div>',
        telo, flags=re.S,
    )

    # --- источники: последний раздел исходника ------------------------------
    # Здесь они не сноски, а сгруппированные списки ссылок. Забираем их
    # в мету и строим общий блок сайта — иначе плашка «Как читать» скажет
    # «по 0 источникам», а список внизу будет свёрстан не как у соседей.
    istochniki, hvost = {}, ''
    for m in re.finditer(r'<h2 id="([^"]+)"[^>]*>(.*?)</h2>', telo, re.S):
        if 'сточник' in tekst(m.group(2)):
            hvost, telo = telo[m.end():], telo[:m.start()]
    gruppa = ''
    for m in re.finditer(
        r'<h3[^>]*>(.*?)</h3>|<li><a href="([^"]+)"[^>]*>(.*?)</a></li>', hvost, re.S
    ):
        if m.group(1) is not None:
            gruppa = tekst(m.group(1))
            continue
        kod = str(len(istochniki) + 1)
        nazv = tekst(m.group(3))
        istochniki[kod] = {
            'title': f'{gruppa} — {nazv}' if gruppa and gruppa not in nazv else nazv,
            'url': m.group(2),
        }
    if not istochniki:
        print('  ВНИМАНИЕ: раздел с источниками не найден — блок внизу будет пуст')

    # --- таблицы: обернуть в прокручиваемый блок ----------------------------
    # В исходнике таблицы голые. Без обёртки таблица на 4 колонки тянет
    # горизонтальную прокрутку всей страницы на телефоне.
    telo = re.sub(r'<table>(.*?)</table>',
                  r'<div class="tbl"><table>\1</table></div>', telo, flags=re.S)

    # --- ссылки, код, мусор чужой оснастки ----------------------------------
    telo = re.sub(
        r'<a href="(https?://[^"]+)"[^>]*>',
        r'<a class="link" href="\1" target="_blank" rel="noopener">',
        telo,
    )
    telo = re.sub(r'<code class="language-[a-z]*">', '<code>', telo)
    telo = re.sub(r'<button class="back-top".*?</button>', '', telo, flags=re.S)

    # --- список источников внизу: та же вёрстка, что у остальных гайдов -----
    punkty = ''.join(
        f'<li id="src-{kod}"><span class="sn">{kod}</span><div>{html.escape(v["title"])}'
        f'<a class="link" href="{v["url"]}" target="_blank" rel="noopener">{v["url"]}</a>'
        f'</div></li>'
        for kod, v in istochniki.items()
    )
    telo += f'<h2 id="istochniki">Источники</h2><ol class="srclist">{punkty}</ol>'

    # --- оглавление: только разделы -----------------------------------------
    # 76 подразделов дали бы список на 93 строки. Решение Глеба: один уровень.
    toc = [
        {'href': '#' + m.group(1), 'label': tekst(m.group(2)), 'uroven': 1}
        for m in re.finditer(r'<h2 id="([^"]+)"[^>]*>(.*?)</h2>', telo, re.S)
    ]

    slov = len(re.sub(r'<[^>]+>', ' ', telo).split())

    meta = {
        'slug': SLUG,
        # название в исходнике — длинная строка с двоеточием («3x-ui и Xray:
        # технический справочник по…»). В каталоге сайта заголовок короткий,
        # а пояснение уходит в подводку, поэтому правленое название бережём.
        'title': BYLO.get('title') or nazvanie,
        'lede': BYLO.get('lede', ''),
        'oblast': BYLO.get('oblast', ''),
        'data': BYLO.get('data', 'Август 2026'),
        'god': BYLO.get('god', '2026'),
        'kak_chitat': BYLO.get('kak_chitat', ''),
        'toc': toc,
        'istochniki': istochniki,
        'slov': slov,
        'min': max(1, round(slov / 160)),
    }

    os.makedirs(os.path.join(KOREN, 'src/content/gaidy'), exist_ok=True)
    os.makedirs(os.path.join(KOREN, 'src/data/gaidy'), exist_ok=True)
    open(os.path.join(KOREN, f'src/content/gaidy/{SLUG}.html'), 'w',
         encoding='utf-8').write(telo)
    open(os.path.join(KOREN, f'src/data/gaidy/{SLUG}.json'), 'w',
         encoding='utf-8').write(json.dumps(meta, ensure_ascii=False, indent=1))

    for pole, chto in (('lede', 'подводка'), ('oblast', 'область'),
                       ('kak_chitat', 'текст плашки «Как читать»')):
        if not meta[pole]:
            print(f'  ВНИМАНИЕ: {chto} пуста — впишите руками '
                  f'в src/data/gaidy/{SLUG}.json, следующий прогон её сохранит')

    print(f'{SLUG}: разделов {len(toc)}',
          f'· подразделов {len(re.findall(r"<h3", telo))}',
          f'· таблиц {len(re.findall(r"<table", telo))}',
          f'· блоков кода {len(re.findall(r"<pre", telo))}',
          f'· источников {len(istochniki)} · слов {slov}')

# --- файлы для скачивания -----------------------------------------------------
# Рядом с исходником .html лежат .docx и .pdf того же гайда — кладём их
# в public/files/gaidy/<slug>.<расширение>, оттуда их берут кнопки «Скачать».
# EPUB собирает pandoc из того же .html.
#
# Копируем здесь, а не руками, по одной причине: гайд правится в исходнике
# и прогоняется этим скриптом. Если файлы для скачивания не обновить тем же
# движением, на сайте будет новый текст, а в скачанном PDF — старый,
# и никто об этом не узнает.
#
# Чего не хватило — говорим вслух, в терминал. Молчаливый пропуск и есть та
# дырка, из-за которой на сайте потом висит кнопка на позавчерашний файл.

import shutil
import subprocess

FILES_DIR = os.path.join(KOREN, 'public/files/gaidy')
os.makedirs(FILES_DIR, exist_ok=True)

osnova = os.path.splitext(ISHODNIK)[0]
polozheno = []

for rasshirenie in ('pdf', 'docx'):
    ryadom = f'{osnova}.{rasshirenie}'
    if os.path.exists(ryadom):
        shutil.copyfile(ryadom, os.path.join(FILES_DIR, f'{SLUG}.{rasshirenie}'))
        polozheno.append(rasshirenie.upper())
    else:
        print(f'  ВНИМАНИЕ: рядом с исходником нет {os.path.basename(ryadom)} —'
              f' кнопки {rasshirenie.upper()} на странице не будет')

shutil.copyfile(ISHODNIK, os.path.join(FILES_DIR, f'{SLUG}.html'))
polozheno.append('HTML')

# EPUB: pandoc стоит не на всякой машине, поэтому падать из-за него нельзя —
# без epub гайд выложится, просто кнопкой меньше.
if shutil.which('pandoc'):
    itog = subprocess.run(
        ['pandoc', EPUB_VHOD, '-f', 'html', '-t', 'epub3',
         '--metadata', f'title={nazvanie}',
         '--metadata', 'author=Глеб Мутовкин',
         '--metadata', 'lang=ru',
         '--toc', '--toc-depth=3',
         '-o', os.path.join(FILES_DIR, f'{SLUG}.epub')],
        capture_output=True, text=True,
    )
    if itog.returncode == 0:
        polozheno.append('EPUB')
    else:
        print(f'  ВНИМАНИЕ: pandoc не собрал epub: {itog.stderr.strip()[:200]}')
else:
    print('  ВНИМАНИЕ: pandoc не найден — epub не собран, кнопки EPUB не будет')

if EPUB_VHOD != ISHODNIK and os.path.exists(EPUB_VHOD):
    os.remove(EPUB_VHOD)  # временный файл ветки «инструкция»

print(f'  для скачивания: {", ".join(polozheno)}')
