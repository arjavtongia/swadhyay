"""
Writes a plain web page for every text in content/books.json, so search engines can find them.

The app opens texts at addresses after '#' (#/read/bhaktamar), and a search engine sees all of
those as one page: the home screen. This script writes read/<id>.html for each text (and, for a
long text, read/<id>/<n>.html for each part of it), read/index.html listing them all, and
sitemap.xml at the top. (A robots.txt here would do nothing: crawlers read it only at the root of
arjavtongia.github.io, so the sitemap is given to Google Search Console instead.) Each page carries the text itself, its meaning, its source,
and a button that opens the same place in the app.

Everything under read/ is rewritten on each run, so edit content/, never read/. Run it after
changing a text or books.json:

    python tools/build_pages.py

It reads the text format the app reads (content/README.md); parse_book() follows parseBook() in
js/app.js, so a change to the format goes in both.
"""
import html
import json
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = 'https://arjavtongia.github.io/swadhyay/'
APP_NAME = 'स्वाध्याय · Swadhyay'

# A text longer than this is split into parts, one page each: at its chapters, and inside a long chapter.
SPLIT_CHARS = 90_000
PART_CHARS = 75_000

MEANING_LABELS = ['अन्वयार्थ', 'अर्थ', 'भावार्थ', 'विशेषार्थ', 'विशेष', 'Meaning']
LABEL_RE = re.compile(r'^(' + '|'.join(MEANING_LABELS) + r')\s*:\s*(.*)$', re.I)
DEVANAGARI_DIGITS = str.maketrans('०१२३४५६७८९', '0123456789')


def esc(s):
    return html.escape(s or '', quote=True)


def parse_book(txt):
    """The same reading of a text file as parseBook() in js/app.js."""
    sections, verses, block = [], [], []
    cur = None

    def start_section(title):
        nonlocal cur
        cur = {'title': title, 'from': len(verses) + 1, 'to': len(verses)}
        sections.append(cur)

    def flush():
        nonlocal block
        if not block:
            return
        v = {'lines': [], 'padya': [], 'prose': [], 'proseEn': [], 'parts': [], 'links': [],
             'images': [], 'moral': [], 'moralEn': [], 'label': '', 'topic': '', 'topicEn': ''}
        for line in block:
            if line.startswith('@'):
                head = line[1:].split('|')
                v['label'] = head[0].strip() if len(head) > 0 else ''
                v['topic'] = head[1].strip() if len(head) > 1 else ''
                v['topicEn'] = head[2].strip() if len(head) > 2 else ''
            elif (m := re.match(r'^पद्य\s*:\s*(.*)$', line)):
                v['padya'].append(m[1])
            elif (m := re.match(r'^गद्य\s*:\s*(.*)$', line)):
                v['prose'].append(m[1])
            elif (m := re.match(r'^prose\s*:\s*(.*)$', line, re.I)):
                v['proseEn'].append(m[1])
            elif (m := re.match(r'^लिंक\s*:\s*(.*)$', line)):
                link = [s.strip() for s in m[1].split('|')]
                target = link[0].split('/')
                pos = int(target[1]) if len(target) > 1 and target[1].isdigit() else 1
                hi = link[1] if len(link) > 1 and link[1] else target[0]
                en = link[2] if len(link) > 2 and link[2] else hi
                v['links'].append({'book': target[0], 'pos': max(pos, 1), 'hi': hi, 'en': en})
            elif (m := re.match(r'^चित्र\s*:\s*(.*)$', line)):
                pic = [s.strip() for s in m[1].split('|')] + ['', '', '', '']
                v['images'].append({'src': pic[0], 'hi': pic[1], 'en': pic[2] or pic[1], 'credit': pic[3]})
            elif (m := re.match(r'^सीख\s*:\s*(.*)$', line)):
                v['moral'].append(m[1])
            elif (m := re.match(r'^moral\s*:\s*(.*)$', line, re.I)):
                v['moralEn'].append(m[1])
            elif (m := LABEL_RE.match(line)):
                v['parts'].append({'label': m[1], 'lang': 'en' if m[1].lower() == 'meaning' else 'hi', 'text': m[2]})
            else:
                v['lines'].append(line)
        block = []
        if not (v['lines'] or v['prose'] or v['images'] or v['moral'] or v['moralEn']):
            return
        if cur is None:
            start_section(None)
        v['pos'] = len(verses) + 1
        v['num'] = v['pos'] - cur['from'] + 1
        verses.append(v)
        cur['to'] = v['pos']

    for raw in txt.translate(DEVANAGARI_DIGITS).replace('\r', '').split('\n'):
        line = raw.strip()
        if line.startswith('##'):
            flush()
            parts = [s.strip() for s in re.sub(r'^##\s*', '', line).split('|')]
            hi = parts[0] if parts else ''
            start_section({'hi': hi, 'en': parts[1] if len(parts) > 1 and parts[1] else hi})
        elif line.startswith('#'):
            pass
        elif not line:
            flush()
        else:
            block.append(line)
    flush()
    kept = [s for s in sections if s['to'] >= s['from']]
    for i, s in enumerate(kept):
        s['index'] = i + 1
        for p in range(s['from'], s['to'] + 1):
            verses[p - 1]['section'] = s['index']
    return kept, verses


def verse_chars(v):
    return sum(len(x) for k in ('lines', 'padya', 'prose', 'proseEn', 'moral', 'moralEn') for x in v[k]) + \
        sum(len(p['text']) for p in v['parts'])


def split_parts(sections, verses):
    """A short text is one page. A long one gets a page per chapter, and a long chapter is cut further."""
    if sum(verse_chars(v) for v in verses) <= SPLIT_CHARS:
        return [{'from': 1, 'to': len(verses), 'section': None}]
    parts = []
    for s in sections:
        part, size = None, 0
        for p in range(s['from'], s['to'] + 1):
            c = verse_chars(verses[p - 1])
            if part is None or size + c > PART_CHARS:
                part = {'from': p, 'to': p, 'section': s}
                parts.append(part)
                size = 0
            part['to'] = p
            size += c
    return parts


def section_name(book, s):
    if s and s.get('title') and s['title'].get('hi'):
        return s['title']['hi'], s['title'].get('en') or s['title']['hi']
    unit = book.get('sectionUnit') or {'hi': 'भाग', 'en': 'Part'}
    n = s['index'] if s else 1
    return f"{unit['hi']} {n}", f"{unit['en']} {n}"


class Site:
    def __init__(self, dest=ROOT):
        self.dest = dest                       # read/ and sitemap.xml go here
        self.out = os.path.join(dest, 'read')
        with open(os.path.join(ROOT, 'content', 'books.json'), encoding='utf-8') as f:
            self.books = json.load(f)
        with open(os.path.join(ROOT, 'content', 'categories.json'), encoding='utf-8') as f:
            self.categories = json.load(f)
        try:
            with open(os.path.join(ROOT, 'content', 'sponsors.json'), encoding='utf-8') as f:
                self.sponsors = json.load(f)
        except FileNotFoundError:
            self.sponsors = {}
        self.by_id = {b['id']: b for b in self.books}
        self.parsed = {}   # id -> (sections, verses, parts)
        self.urls = []     # paths under the site, for the sitemap

    def load(self, book):
        if book['id'] not in self.parsed:
            with open(os.path.join(ROOT, book['file']), encoding='utf-8') as f:
                sections, verses = parse_book(f.read())
            self.parsed[book['id']] = (sections, verses, split_parts(sections, verses))
        return self.parsed[book['id']]

    def page_of(self, book_id, pos):
        """The page under read/ that holds this place in a text, with its anchor."""
        book = self.by_id.get(book_id)
        if not book:
            return None
        _, verses, parts = self.load(book)
        pos = min(max(pos, 1), max(len(verses), 1))
        anchor = '' if pos == 1 else f'#v{pos}'
        if len(parts) == 1:
            return f'{book_id}.html{anchor}'
        n = next(i for i, p in enumerate(parts) if p['from'] <= pos <= p['to']) + 1
        return f'{book_id}/{n}.html{anchor}'

    # ---------- page pieces ----------

    def head(self, title, description, path, depth, image=None, noindex=False):
        up = '../' * depth
        url = SITE + path
        img = SITE + (image or 'docs/social-preview.png')
        return (
            '<!doctype html>\n'
            '<!-- Written by tools/build_pages.py from content/. Edit the text there, not here. -->\n'
            '<html lang="hi">\n<head>\n'
            '<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f'<title>{esc(title)}</title>\n'
            f'<meta name="description" content="{esc(description)}">\n'
            f'<link rel="canonical" href="{esc(url)}">\n'
            + ('<meta name="robots" content="noindex">\n' if noindex else '') +
            '<meta property="og:type" content="article">\n'
            f'<meta property="og:site_name" content="{esc(APP_NAME)}">\n'
            f'<meta property="og:title" content="{esc(title)}">\n'
            f'<meta property="og:description" content="{esc(description)}">\n'
            f'<meta property="og:url" content="{esc(url)}">\n'
            f'<meta property="og:image" content="{esc(img)}">\n'
            '<meta name="theme-color" content="#f4f2ed">\n'
            f'<link rel="icon" href="{up}icons/prateek-192.png" type="image/png">\n'
            f'<link rel="apple-touch-icon" href="{up}icons/prateek-apple-180.png">\n'
            f'<link rel="stylesheet" href="{up}css/read.css">\n'
            '</head>\n<body>\n'
            f'<header class="top"><a class="brand" href="{up}"><img src="{up}icons/prateek-192.png" alt="" width="28" height="28">'
            '<span lang="hi">स्वाध्याय</span></a>'
            f'<a class="top-link" href="{up}read/">सभी पाठ <span lang="en">· All texts</span></a></header>\n'
        )

    def foot(self, depth):
        up = '../' * depth
        return (
            '<footer class="foot">'
            f'<p><a href="{up}" lang="hi">स्वाध्याय ऐप खोलें</a> · <a href="{up}">Open the Swadhyay app</a>: '
            'नित्य पाठ, पूजा, ग्रंथ, कथाएँ और तिथि, बिना इंटरनेट भी। '
            '<span lang="en">Free, in Hindi and English, works offline.</span></p>'
            f'<p><a href="{up}read/">सभी पाठ · All texts</a> · '
            '<a href="https://github.com/arjavtongia/swadhyay/issues/new?template=text-correction.yml">'
            'गलती बताएँ · Report a mistake</a></p>'
            '</footer>\n</body>\n</html>\n'
        )

    def open_button(self, book_id, pos, depth, hi='ऐप में पढ़ें', en='Read in the app'):
        up = '../' * depth
        route = f'#/read/{book_id}' + (f'/{pos}' if pos > 1 else '')
        return (f'<a class="open-app" href="{up}{route}"><span lang="hi">{esc(hi)}</span>'
                f'<span class="en" lang="en">{esc(en)}</span></a>')

    def verse_html(self, book, v, depth, show_num):
        up = '../' * depth
        out = [f'<section class="verse" id="v{v["pos"]}">']
        if v['topic'] or v['topicEn']:
            out.append('<h3 class="topic">' + esc(v['topic']) +
                       (f' <span class="en" lang="en">{esc(v["topicEn"])}</span>' if v['topicEn'] and v['topicEn'] != v['topic'] else '') +
                       '</h3>')
        for img in v['images']:
            out.append('<figure>' +
                       f'<img src="{up}{esc(img["src"])}" alt="{esc(img["hi"] or img["en"])}" loading="lazy">' +
                       '<figcaption>' + esc(img['hi']) +
                       (f' <span lang="en">{esc(img["en"])}</span>' if img['en'] and img['en'] != img['hi'] else '') +
                       (f' <small>{esc(img["credit"])}</small>' if img['credit'] else '') +
                       '</figcaption></figure>')
        if v['lines']:
            lang = {'sa': 'sa', 'pra': 'pra'}.get(book.get('textLang'), 'hi')
            lines = list(v['lines'])
            num = ''
            if show_num:
                # As the reader does: the last line's own ।/॥ give way to the number, joined by a no-break space.
                lines[-1] = re.sub(r'[\s।॥]+$', '', lines[-1])
                num = ' ' + f'<span class="num">॥ {esc(v["label"] or str(v["num"]))} ॥</span>'
            out.append(f'<p class="mool" lang="{lang}">' + '<br>'.join(esc(x) for x in lines) + num + '</p>')
        if v['padya']:
            out.append('<p class="padya">' + '<br>'.join(esc(x) for x in v['padya']) + '</p>')
        for p in v['parts']:
            lang = p['lang']
            out.append(f'<p class="meaning" lang="{lang}"><b>{esc(p["label"])}:</b> {esc(p["text"])}</p>')
        for x in v['prose']:
            out.append(f'<p class="prose">{esc(x)}</p>')
        for x in v['proseEn']:
            out.append(f'<p class="prose" lang="en">{esc(x)}</p>')
        if v['moral'] or v['moralEn']:
            out.append('<aside class="moral"><b>सीख · Lesson</b>' +
                       ''.join(f'<p>{esc(x)}</p>' for x in v['moral']) +
                       ''.join(f'<p lang="en">{esc(x)}</p>' for x in v['moralEn']) + '</aside>')
        links = []
        for ln in v['links']:
            target = self.page_of(ln['book'], ln['pos'])
            if target:
                links.append(f'<a href="{up}read/{esc(target)}">{esc(ln["hi"])}'
                             + (f' <span lang="en">· {esc(ln["en"])}</span>' if ln['en'] != ln['hi'] else '') + '</a>')
        if links:
            out.append('<p class="links">' + ''.join(links) + '</p>')
        out.append('</section>')
        return '\n'.join(out)

    def describe(self, book, verses):
        """One or two sentences for search results: the blurb, or the author and the opening words."""
        b = book.get('blurb')
        if b:
            return f"{b['hi']}। {b['en']}"
        has_meaning = any(v['parts'] or v['padya'] for v in verses)
        first = next((v['lines'][0] for v in verses if v['lines']), '')
        first = re.sub(r'[-।॥\s\d]+$', '', first)
        bits = [book['title']['hi']]
        if book['author'].get('hi'):
            bits.append(book['author']['hi'])
        hi = ', '.join(bits) + (f': "{first}"' if first else '') + (', हिंदी अर्थ सहित।' if has_meaning else '।')
        en = f"Read the {book['title']['en']}" + (' with its Hindi meaning' if has_meaning else '') + ' in Swadhyay, free and offline.'
        return hi + ' ' + en

    def sponsor_html(self, book_id):
        s = self.sponsors.get(book_id)
        if not s:
            return ''
        name = s['name']['hi'] if isinstance(s.get('name'), dict) else s.get('name', '')
        note = s.get('note')
        note = note['hi'] if isinstance(note, dict) else (note or '')
        return f'<p class="sponsor">ज्ञान दान: {esc(name)}' + (f' · {esc(note)}' if note else '') + '</p>'

    def category_title(self, cat_id):
        c = next((c for c in self.categories if c['id'] == cat_id), None)
        return c['title'] if c else {'hi': cat_id, 'en': cat_id}

    def book_header(self, book):
        out = []
        out.append(f'<h1><span lang="hi">{esc(book["title"]["hi"])}</span>'
                   f'<span class="en" lang="en">{esc(book["title"]["en"])}</span></h1>')
        a = book.get('author') or {}
        if a.get('hi') or a.get('en'):
            out.append(f'<p class="author">{esc(a.get("hi"))}' +
                       (f' <span lang="en">· {esc(a["en"])}</span>' if a.get('en') and a.get('en') != a.get('hi') else '') + '</p>')
        out.append(self.sponsor_html(book['id']))
        return '\n'.join(x for x in out if x)

    def source_html(self, book):
        s = book.get('source') or {}
        if not (s.get('hi') or s.get('en')):
            return ''
        return ('<aside class="source"><b>स्रोत · Source</b>' +
                (f'<p>{esc(s.get("hi"))}</p>' if s.get('hi') else '') +
                (f'<p lang="en">{esc(s.get("en"))}</p>' if s.get('en') else '') + '</aside>')

    def neighbours(self, book, depth):
        """The texts before and after this one in its group, so readers and search engines can walk on."""
        same = [b for b in self.books if b['category'] == book['category']]
        i = same.index(book)
        up = '../' * depth
        out = []
        if i > 0:
            p = same[i - 1]
            out.append(f'<a class="prev" href="{up}read/{p["id"]}.html">← {esc(p["title"]["hi"])}</a>')
        if i < len(same) - 1:
            n = same[i + 1]
            out.append(f'<a class="next" href="{up}read/{n["id"]}.html">{esc(n["title"]["hi"])} →</a>')
        cat = self.category_title(book['category'])
        group = f'<p class="group">संग्रह: <a href="{up}read/#{esc(book["category"])}">{esc(cat["hi"])} <span lang="en">· {esc(cat["en"])}</span></a></p>'
        return group + ('<nav class="pager">' + ''.join(out) + '</nav>' if out else '')

    # ---------- pages ----------

    def write(self, rel, text):
        path = os.path.join(self.out, *rel.split('/'))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
        self.urls.append('read/' + rel)

    def part_name(self, book, sections, verses, parts, part):
        """A part's name: its chapter, and the places it holds when the chapter is cut ("गाथा 4–6"),
        or a single place's topic, so each page's title says what is on it."""
        sec = part['section']
        titled = bool(sec and sec.get('title') and sec['title'].get('hi'))
        whole = sum(1 for q in parts if q['section'] is sec) == 1 and (part['from'], part['to']) == (sec['from'], sec['to'])
        if whole and (titled or len(sections) > 1):
            return section_name(book, sec)
        a, b = verses[part['from'] - 1], verses[part['to'] - 1]
        unit = book.get('unit') or {'hi': 'भाग', 'en': 'Part'}
        la, lb = a['label'] or str(a['num']), b['label'] or str(b['num'])
        if a is b:
            hi, en = f"{unit['hi']} {la}", f"{unit['en']} {la}"
            if a['topic']:
                hi += ' · ' + a['topic']
                en += ' · ' + (a['topicEn'] or a['topic'])
        else:
            hi, en = f"{unit['hi']} {la}–{lb}", f"{unit['en']} {la}–{lb}"
            held = verses[part['from'] - 1:part['to']]
            if len(held) <= 3 and all(v['topic'] for v in held):
                hi += ' · ' + ', '.join(v['topic'] for v in held)
                en += ' · ' + ', '.join(v['topicEn'] or v['topic'] for v in held)
        if titled or len(sections) > 1:
            shi, sen = section_name(book, sec)
            hi, en = f'{shi} · {hi}', f'{sen} · {en}'
        return hi, en

    def build_book(self, book):
        sections, verses, parts = self.load(book)
        if not verses:
            print('  no text in', book['file'], file=sys.stderr)
            return
        show_num = bool(book.get('numberMark'))
        multi_sec = len(sections) > 1
        title_both = f"{book['title']['hi']} — {book['title']['en']}"
        cover = book.get('cover')

        if len(parts) == 1:
            body = [self.head(f'{title_both} | {APP_NAME}', self.describe(book, verses), f'read/{book["id"]}.html', 1, cover),
                    '<main>', self.book_header(book), self.open_button(book['id'], 1, 1)]
            for s in sections:
                if multi_sec:
                    hi, en = section_name(book, s)
                    body.append(f'<h2 id="s{s["index"]}">{esc(hi)}' + (f' <span class="en" lang="en">{esc(en)}</span>' if en != hi else '') + '</h2>')
                for p in range(s['from'], s['to'] + 1):
                    body.append(self.verse_html(book, verses[p - 1], 1, show_num))
            body += [self.open_button(book['id'], 1, 1), self.source_html(book), self.neighbours(book, 1), '</main>', self.foot(1)]
            self.write(f'{book["id"]}.html', '\n'.join(body))
            return

        # A long text: a contents page, and a page for each part.
        rows = []
        for i, part in enumerate(parts, 1):
            part['name'] = self.part_name(book, sections, verses, parts, part)
            hi, en = part['name']
            rows.append(f'<li><a href="{book["id"]}/{i}.html">{esc(hi)}'
                        + (f' <span class="en" lang="en">{esc(en)}</span>' if en != hi else '') + '</a></li>')
        contents = [self.head(f'{title_both} | {APP_NAME}', self.describe(book, verses), f'read/{book["id"]}.html', 1, cover),
                    '<main>', self.book_header(book), self.open_button(book['id'], 1, 1),
                    '<h2>विषय-सूची <span class="en" lang="en">Contents</span></h2>',
                    '<ol class="contents">' + ''.join(rows) + '</ol>',
                    self.source_html(book), self.neighbours(book, 1), '</main>', self.foot(1)]
        self.write(f'{book["id"]}.html', '\n'.join(contents))

        for i, part in enumerate(parts, 1):
            hi, en = part['name']
            desc = f"{book['title']['hi']}: {hi}। {book['title']['en']}: {en}, in Swadhyay."
            body = [self.head(f'{hi} · {title_both} | {APP_NAME}', desc, f'read/{book["id"]}/{i}.html', 2),
                    '<main>',
                    f'<p class="book-of"><a href="../{book["id"]}.html">{esc(book["title"]["hi"])} '
                    f'<span lang="en">· {esc(book["title"]["en"])}</span></a></p>',
                    f'<h1><span lang="hi">{esc(hi)}</span>' + (f'<span class="en" lang="en">{esc(en)}</span>' if en != hi else '') + '</h1>',
                    self.open_button(book['id'], part['from'], 2)]
            for p in range(part['from'], part['to'] + 1):
                body.append(self.verse_html(book, verses[p - 1], 2, show_num))
            nav = []
            if i > 1:
                nav.append(f'<a class="prev" href="{i - 1}.html">← {esc(parts[i - 2]["name"][0])}</a>')
            nav.append(f'<a href="../{book["id"]}.html">विषय-सूची · Contents</a>')
            if i < len(parts):
                nav.append(f'<a class="next" href="{i + 1}.html">{esc(parts[i]["name"][0])} →</a>')
            body += ['<nav class="pager">' + ''.join(nav) + '</nav>', self.source_html(book), '</main>', self.foot(2)]
            self.write(f'{book["id"]}/{i}.html', '\n'.join(body))

    def build_index(self):
        out = [self.head(f'सभी पाठ — All texts | {APP_NAME}',
                         'जैन पूजा, आरती, स्तोत्र, पाठ, ग्रंथ और कथाएँ, हिंदी अर्थ सहित। '
                         'Every Jain pooja, aarti, stotra, granth and story in Swadhyay, with Hindi meaning.',
                         'read/', 1),
               '<main>',
               '<h1><span lang="hi">सभी पाठ</span><span class="en" lang="en">All texts</span></h1>',
               f'<a class="open-app" href="../"><span lang="hi">स्वाध्याय ऐप खोलें</span><span class="en" lang="en">Open the app</span></a>']
        for c in self.categories:
            books = [b for b in self.books if b['category'] == c['id']]
            if not books:
                continue
            out.append(f'<h2 id="{esc(c["id"])}">{esc(c["title"]["hi"])} <span class="en" lang="en">{esc(c["title"]["en"])}</span></h2>')
            out.append('<ul class="list">' + ''.join(
                f'<li><a href="{b["id"]}.html">{esc(b["title"]["hi"])}'
                f' <span class="en" lang="en">{esc(b["title"]["en"])}</span></a></li>' for b in books) + '</ul>')
        out += ['</main>', self.foot(1)]
        path = os.path.join(self.out, 'index.html')
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(out))

    def build_sitemap(self):
        # No <lastmod>: file times change on every checkout, and the pages must come out the same
        # each run so the check in tools/check_site.py can tell whether read/ is up to date.
        entries = ['', 'read/'] + self.urls
        xml = ['<?xml version="1.0" encoding="UTF-8"?>',
               '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
        for path in entries:
            xml.append(f'  <url><loc>{esc(SITE + path)}</loc></url>')
        xml.append('</urlset>')
        with open(os.path.join(self.dest, 'sitemap.xml'), 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(xml) + '\n')


def build(dest=ROOT):
    """Writes read/ and sitemap.xml under dest (the repository, or a scratch folder for a check)."""
    site = Site(dest)
    if os.path.isdir(site.out):
        shutil.rmtree(site.out)
    os.makedirs(site.out)
    for book in site.books:
        site.build_book(book)
    site.build_index()
    site.build_sitemap()
    return site


def main():
    site = build()
    total = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(site.out) for f in fs)
    print(f'{len(site.urls)} pages for {len(site.books)} texts in read/ ({total / 1e6:.1f} MB), and sitemap.xml')


if __name__ == '__main__':
    main()
