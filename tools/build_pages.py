"""
Writes a plain web page for every text in content/books.json, so search engines can find them.

The app opens texts at addresses after '#' (#/read/bhaktamar), and a search engine sees all of
those as one page: the home screen. This script writes read/<id>.html for each text (and, for a
long text, read/<id>/<n>.html for each part of it), read/index.html listing them all, a page per
group in read/group/, a page per common question (content/faq.json) in read/prashn/, and at the
top sitemap.xml and llms.txt (a map of the site for AI answer engines). (A robots.txt here would do
nothing: crawlers read it only at the root of arjavtongia.github.io, so the sitemap is given to
Google Search Console instead.) Each page carries the text itself, its meaning, its source, a
button that opens the same place in the app, and schema.org structured data (JSON-LD).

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
WEBSITE_ID = SITE + '#website'
# Folders under read/ for the group pages and the question pages; no text may take these ids.
GROUP_DIR, QUESTION_DIR = 'group', 'prashn'
SCHEMA_LANG = {'hi': 'hi', 'sa': 'sa', 'pra': 'pra'}
# Authors that are not a person ("Traditional story", "An article written for this app") get no Person in the structured data.
NOT_A_PERSON = re.compile(r'story|article|traditional|written for', re.I)

# A text longer than this is split into parts, one page each: at its chapters, and inside a long chapter.
SPLIT_CHARS = 90_000
PART_CHARS = 75_000

MEANING_LABELS = ['अन्वयार्थ', 'अर्थ', 'भावार्थ', 'विशेषार्थ', 'विशेष', 'Meaning']
LABEL_RE = re.compile(r'^(' + '|'.join(MEANING_LABELS) + r')\s*:\s*(.*)$', re.I)
DEVANAGARI_DIGITS = str.maketrans('०१२३४५६७८९', '0123456789')


def esc(s):
    return html.escape(s or '', quote=True)


def json_ld(data):
    """Structured data for search engines and answer engines, as a script tag that cannot close itself early."""
    text = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    return f'<script type="application/ld+json">{text}</script>\n'


def breadcrumbs(trail):
    """trail: [(name, path under the site)]; the BreadcrumbList for it."""
    return {'@type': 'BreadcrumbList', 'itemListElement': [
        {'@type': 'ListItem', 'position': i, 'name': name, 'item': SITE + path}
        for i, (name, path) in enumerate(trail, 1)]}


def first_sentence(s, limit=160):
    """The opening of an answer, cut at a sentence end, for a description."""
    s = (s or '').strip()
    m = re.match(r'(.+?[।.?!])(\s|$)', s)
    out = m[1] if m else s
    if len(out) > limit:
        out = out[:limit].rsplit(' ', 1)[0] + '…'
    return out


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
        with open(os.path.join(ROOT, 'content', 'faq.json'), encoding='utf-8') as f:
            self.faq = json.load(f)
        self.by_id = {b['id']: b for b in self.books}
        for reserved in (GROUP_DIR, QUESTION_DIR, 'index'):
            if reserved in self.by_id:
                raise SystemExit(f'A text may not have the id "{reserved}": read/{reserved} is taken')
        # Which common questions cite each text, so a text's page can link to them.
        self.questions_of = {}
        for q in self.faq:
            for s in q.get('sources') or []:
                lst = self.questions_of.setdefault(s['book'], [])
                if q not in lst:
                    lst.append(q)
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

    def head(self, title, description, path, depth, image=None, noindex=False, graph=None, og_type='article'):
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
            + ('<meta name="robots" content="noindex">\n' if noindex else
               '<meta name="robots" content="index, follow, max-snippet:-1, max-image-preview:large">\n') +
            f'<meta property="og:type" content="{og_type}">\n'
            f'<meta property="og:site_name" content="{esc(APP_NAME)}">\n'
            '<meta property="og:locale" content="hi_IN">\n'
            '<meta property="og:locale:alternate" content="en_IN">\n'
            f'<meta property="og:title" content="{esc(title)}">\n'
            f'<meta property="og:description" content="{esc(description)}">\n'
            f'<meta property="og:url" content="{esc(url)}">\n'
            f'<meta property="og:image" content="{esc(img)}">\n'
            '<meta name="twitter:card" content="summary_large_image">\n'
            '<meta name="theme-color" content="#f4f2ed">\n'
            + (json_ld({'@context': 'https://schema.org', '@graph': graph}) if graph else '') +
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
            f'<a href="{up}read/{QUESTION_DIR}/">जैन धर्म के प्रश्न · Questions on Jain dharma</a> · '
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
        group = f'<p class="group">संग्रह: <a href="{up}read/{GROUP_DIR}/{esc(book["category"])}.html">{esc(cat["hi"])} <span lang="en">· {esc(cat["en"])}</span></a></p>'
        return group + ('<nav class="pager">' + ''.join(out) + '</nav>' if out else '')

    # ---------- structured data and the links that go with it ----------

    def trail(self, book=None, extra=None):
        """The way down to a page: the app, all texts, the text's group, the text, and maybe a part."""
        out = [('Swadhyay', ''), ('सभी पाठ · All texts', 'read/')]
        if book:
            cat = self.category_title(book['category'])
            out.append((f"{cat['hi']} · {cat['en']}", f"read/{GROUP_DIR}/{book['category']}.html"))
            out.append((f"{book['title']['hi']} · {book['title']['en']}", f"read/{book['id']}.html"))
        if extra:
            out.append(extra)
        return out

    def crumbs_html(self, trail, depth):
        """The same trail as the BreadcrumbList, for readers: every step but the page itself is a link."""
        up = '../' * depth
        steps = [f'<a href="{up}{esc(path)}">{esc(name.split(" · ")[0])}</a>' for name, path in trail[:-1]]
        return '<nav class="crumbs" aria-label="Breadcrumb">' + ' › '.join(steps) + '</nav>'

    def text_entity(self, book, verses, path, description, part_name=None):
        """The text as a schema.org CreativeWork: its names, author, language, group and where it sits."""
        a = book.get('author') or {}
        names = [book['title']['en']] + [x for x in book.get('aliases') or [] if x not in (book['title']['hi'], book['title']['en'])]
        work = {
            '@type': 'CreativeWork',
            '@id': SITE + f"read/{book['id']}.html#text",
            'name': book['title']['hi'],
            'alternateName': names[:12],
            'url': SITE + f"read/{book['id']}.html",
            'inLanguage': SCHEMA_LANG.get(book.get('textLang'), 'hi'),
            'genre': self.category_title(book['category'])['en'],
            'about': {'@type': 'Thing', 'name': 'Jainism', 'sameAs': 'https://en.wikipedia.org/wiki/Jainism'},
            'isAccessibleForFree': True,
            'isPartOf': {'@id': WEBSITE_ID},
        }
        if a.get('en') and not NOT_A_PERSON.search(a['en']):
            work['author'] = {'@type': 'Person', 'name': a['en'], 'alternateName': a.get('hi') or a['en']}
        if book.get('cover'):
            work['image'] = SITE + book['cover']
        if not part_name:
            work['description'] = description
            return [work]
        # A part's page is a chapter of the work, and points up to it.
        return [{'@type': 'CreativeWork', '@id': SITE + path + '#part', 'name': f"{part_name[0]} · {book['title']['hi']}",
                 'alternateName': f"{part_name[1]} · {book['title']['en']}", 'url': SITE + path, 'description': description,
                 'inLanguage': work['inLanguage'], 'isPartOf': work}]

    def questions_html(self, book_id, depth):
        """The common questions answered from this text, so a reader (and a crawler) can go on to them."""
        qs = self.questions_of.get(book_id) or []
        if not qs:
            return ''
        up = '../' * depth
        return ('<aside class="questions"><h2>इस पाठ से जुड़े प्रश्न <span class="en" lang="en">Questions answered from this text</span></h2><ul class="list">' +
                ''.join(f'<li><a href="{up}read/{QUESTION_DIR}/{esc(q["id"])}.html">{esc(q["q"]["hi"])}'
                        f' <span class="en" lang="en">{esc(q["q"]["en"])}</span></a></li>' for q in qs) + '</ul></aside>')

    def page_title(self, book, verses):
        """The title search results show: both names, and 'with meaning' where the text has one, as people search."""
        hi, en = book['title']['hi'], book['title']['en']
        if any(v['parts'] or v['padya'] for v in verses):
            return f'{hi} (अर्थ सहित) — {en} with meaning | {APP_NAME}'
        return f'{hi} — {en} | {APP_NAME}'

    # ---------- pages ----------

    def write(self, rel, text, url=None):
        """Writes read/<rel> and lists it in the sitemap (as url, when its address is a folder)."""
        path = os.path.join(self.out, *rel.split('/'))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
        self.urls.append(url or 'read/' + rel)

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
        path = f'read/{book["id"]}.html'
        desc = self.describe(book, verses)
        trail = self.trail(book)
        graph = self.text_entity(book, verses, path, desc) + [breadcrumbs(trail)]
        top = self.head(self.page_title(book, verses), desc, path, 1, cover, graph=graph)

        if len(parts) == 1:
            body = [top, '<main>', self.crumbs_html(trail, 1), self.book_header(book), self.open_button(book['id'], 1, 1)]
            for s in sections:
                if multi_sec:
                    hi, en = section_name(book, s)
                    body.append(f'<h2 id="s{s["index"]}">{esc(hi)}' + (f' <span class="en" lang="en">{esc(en)}</span>' if en != hi else '') + '</h2>')
                for p in range(s['from'], s['to'] + 1):
                    body.append(self.verse_html(book, verses[p - 1], 1, show_num))
            body += [self.open_button(book['id'], 1, 1), self.questions_html(book['id'], 1), self.source_html(book),
                     self.neighbours(book, 1), '</main>', self.foot(1)]
            self.write(f'{book["id"]}.html', '\n'.join(x for x in body if x))
            return

        # A long text: a contents page, and a page for each part.
        rows = []
        for i, part in enumerate(parts, 1):
            part['name'] = self.part_name(book, sections, verses, parts, part)
            hi, en = part['name']
            rows.append(f'<li><a href="{book["id"]}/{i}.html">{esc(hi)}'
                        + (f' <span class="en" lang="en">{esc(en)}</span>' if en != hi else '') + '</a></li>')
        contents = [top, '<main>', self.crumbs_html(trail, 1), self.book_header(book), self.open_button(book['id'], 1, 1),
                    '<h2>विषय-सूची <span class="en" lang="en">Contents</span></h2>',
                    '<ol class="contents">' + ''.join(rows) + '</ol>',
                    self.questions_html(book['id'], 1), self.source_html(book), self.neighbours(book, 1), '</main>', self.foot(1)]
        self.write(f'{book["id"]}.html', '\n'.join(x for x in contents if x))

        for i, part in enumerate(parts, 1):
            hi, en = part['name']
            desc = f"{book['title']['hi']}: {hi}। {book['title']['en']}: {en}, in Swadhyay."
            ppath = f'read/{book["id"]}/{i}.html'
            pgraph = self.text_entity(book, verses, ppath, desc, part['name']) + [breadcrumbs(self.trail(book, (f'{hi} · {en}', ppath)))]
            body = [self.head(f'{hi} · {title_both} | {APP_NAME}', desc, ppath, 2, graph=pgraph),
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

    def site_entities(self):
        """The site itself, named once so every page can point to it by @id."""
        return [{'@type': 'WebSite', '@id': WEBSITE_ID, 'url': SITE, 'name': 'Swadhyay', 'alternateName': 'स्वाध्याय',
                 'description': 'Jain scriptures, poojas, aartis, stories and the Jain calendar in Hindi and English, free and offline.',
                 'inLanguage': ['hi', 'en']}]

    def groups(self):
        return [(c, [b for b in self.books if b['category'] == c['id']]) for c in self.categories
                if any(b['category'] == c['id'] for b in self.books)]

    def build_index(self):
        desc = ('जैन पूजा, आरती, स्तोत्र, पाठ, ग्रंथ और कथाएँ, हिंदी अर्थ सहित। '
                'Every Jain pooja, aarti, stotra, granth and story in Swadhyay, with Hindi meaning.')
        graph = self.site_entities() + [
            {'@type': 'CollectionPage', '@id': SITE + 'read/#page', 'url': SITE + 'read/', 'name': 'सभी पाठ · All texts',
             'description': desc, 'isPartOf': {'@id': WEBSITE_ID},
             'hasPart': [{'@type': 'CollectionPage', 'name': c['title']['en'], 'url': SITE + f"read/{GROUP_DIR}/{c['id']}.html"}
                         for c, _ in self.groups()]},
            breadcrumbs([('Swadhyay', ''), ('सभी पाठ · All texts', 'read/')])]
        out = [self.head(f'सभी पाठ — All Jain texts with meaning | {APP_NAME}', desc, 'read/', 1, graph=graph, og_type='website'),
               '<main>',
               '<h1><span lang="hi">सभी पाठ</span><span class="en" lang="en">All texts</span></h1>',
               f'<p>{len(self.books)} जैन पाठ: नित्य पूजा, आरती, स्तोत्र, ग्रंथ और कथाएँ, हिंदी अर्थ सहित, मुफ़्त। '
               f'<span lang="en">{len(self.books)} Jain texts with Hindi meaning, free. Questions about Jain dharma are answered '
               f'from these texts on the <a href="{QUESTION_DIR}/">questions page</a>.</span></p>',
               f'<a class="open-app" href="../"><span lang="hi">स्वाध्याय ऐप खोलें</span><span class="en" lang="en">Open the app</span></a>']
        for c, books in self.groups():
            out.append(f'<h2 id="{esc(c["id"])}"><a href="{GROUP_DIR}/{esc(c["id"])}.html">{esc(c["title"]["hi"])}</a>'
                       f' <span class="en" lang="en">{esc(c["title"]["en"])}</span></h2>')
            out.append('<ul class="list">' + ''.join(
                f'<li><a href="{b["id"]}.html">{esc(b["title"]["hi"])}'
                f' <span class="en" lang="en">{esc(b["title"]["en"])}</span></a></li>' for b in books) + '</ul>')
        out += ['</main>', self.foot(1)]
        path = os.path.join(self.out, 'index.html')
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(out))

    def build_groups(self):
        """A page per group ("आरती और चालीसा"), for searches that name the kind of text rather than one text."""
        for c, books in self.groups():
            hi, en = c['title']['hi'], c['title']['en']
            path = f"read/{GROUP_DIR}/{c['id']}.html"
            names_hi = ', '.join(b['title']['hi'] for b in books[:4]) + (' आदि' if len(books) > 4 else '')
            names_en = ', '.join(b['title']['en'] for b in books[:4]) + (' and more' if len(books) > 4 else '')
            desc = f'{hi}: {len(books)} पाठ ({names_hi}), हिंदी में, मुफ़्त। {en}: {len(books)} texts ({names_en}), free in Swadhyay.'
            trail = self.trail(None, (f'{hi} · {en}', path))
            graph = [{'@type': 'CollectionPage', '@id': SITE + path + '#page', 'url': SITE + path, 'name': f'{hi} · {en}',
                      'description': desc, 'isPartOf': {'@id': WEBSITE_ID},
                      'mainEntity': {'@type': 'ItemList', 'numberOfItems': len(books), 'itemListElement': [
                          {'@type': 'ListItem', 'position': i, 'url': SITE + f"read/{b['id']}.html", 'name': b['title']['hi']}
                          for i, b in enumerate(books, 1)]}},
                     breadcrumbs(trail)]
            rows = []
            for b in books:
                a = b.get('author') or {}
                who = a.get('hi') if a.get('hi') and not NOT_A_PERSON.search(a.get('en') or '') else ''
                rows.append(f'<li><a href="../{b["id"]}.html">{esc(b["title"]["hi"])}'
                            f' <span class="en" lang="en">{esc(b["title"]["en"])}</span></a>'
                            + (f' <small class="by">{esc(who)}</small>' if who else '') + '</li>')
            others = ''.join(f'<li><a href="{esc(o["id"])}.html">{esc(o["title"]["hi"])}</a></li>'
                             for o, _ in self.groups() if o is not c)
            body = [self.head(f'{hi} — {en} | {APP_NAME}', desc, path, 2, graph=graph, og_type='website'),
                    '<main>', self.crumbs_html(trail, 2),
                    f'<h1><span lang="hi">{esc(hi)}</span><span class="en" lang="en">{esc(en)}</span></h1>',
                    f'<p>{len(books)} पाठ, हिंदी अर्थ सहित जहाँ अर्थ उपलब्ध है। '
                    f'<span lang="en">{len(books)} texts, with Hindi meaning where there is one.</span></p>',
                    '<ul class="list">' + ''.join(rows) + '</ul>',
                    '<h2>और संग्रह <span class="en" lang="en">Other groups</span></h2>',
                    '<ul class="list cols">' + others + '</ul>',
                    '</main>', self.foot(2)]
            self.write(f"{GROUP_DIR}/{c['id']}.html", '\n'.join(body))

    def question_sources(self, q, depth):
        """Links to the places an answer comes from, on the texts' own pages."""
        up = '../' * depth
        out = []
        for s in q.get('sources') or []:
            book = self.by_id.get(s['book'])
            target = book and self.page_of(s['book'], s.get('pos') or 1)
            if target:
                out.append(f'<li><a href="{up}read/{esc(target)}">{esc(book["title"]["hi"])}'
                           f' <span lang="en">· {esc(book["title"]["en"])}</span></a></li>')
        return out

    def faq_entity(self, q, url):
        """One common question, in Hindi and in English, each with its answer."""
        return [{'@type': 'Question', 'name': q['q'][lang], 'inLanguage': lang, 'url': url,
                 'acceptedAnswer': {'@type': 'Answer', 'text': q['a'][lang], 'inLanguage': lang, 'url': url}}
                for lang in ('hi', 'en') if q['q'].get(lang) and q['a'].get(lang)]

    def build_questions(self):
        """A page for every common question the app answers (content/faq.json), and a page listing them all.
        The answers are the app's own, written from the texts, with links to the verses they come from:
        what a search engine or an answer engine can quote for "what is ratnatraya"."""
        index_path = f'read/{QUESTION_DIR}/'
        trail_top = self.trail(None, ('जैन धर्म के प्रश्न · Questions on Jain dharma', index_path))
        for i, q in enumerate(self.faq):
            path = f"read/{QUESTION_DIR}/{q['id']}.html"
            url = SITE + path
            trail = trail_top + [(f"{q['q']['hi']} · {q['q']['en']}", path)]
            desc = f"{first_sentence(q['a']['hi'], 110)} {first_sentence(q['a']['en'], 150)}"
            graph = [{'@type': 'FAQPage', '@id': url + '#page', 'url': url, 'name': f"{q['q']['hi']} · {q['q']['en']}",
                      'isPartOf': {'@id': WEBSITE_ID}, 'mainEntity': self.faq_entity(q, url)},
                     breadcrumbs(trail)]
            sources = self.question_sources(q, 2)
            nav = []
            if i > 0:
                nav.append(f'<a class="prev" href="{esc(self.faq[i - 1]["id"])}.html">← {esc(self.faq[i - 1]["q"]["hi"])}</a>')
            if i < len(self.faq) - 1:
                nav.append(f'<a class="next" href="{esc(self.faq[i + 1]["id"])}.html">{esc(self.faq[i + 1]["q"]["hi"])} →</a>')
            body = [self.head(f"{q['q']['hi']} — {q['q']['en']} | {APP_NAME}", desc, path, 2, graph=graph),
                    '<main>', self.crumbs_html(trail, 2),
                    f'<h1><span lang="hi">{esc(q["q"]["hi"])}</span><span class="en" lang="en">{esc(q["q"]["en"])}</span></h1>',
                    f'<section class="answer"><p>{esc(q["a"]["hi"])}</p><p lang="en">{esc(q["a"]["en"])}</p></section>',
                    ('<aside class="source"><b>शास्त्र से · From the texts</b><ul class="list">' + ''.join(sources) + '</ul></aside>') if sources else '',
                    f'<a class="open-app" href="../../#/ask/{esc(q["id"])}"><span lang="hi">ऐप में और पूछें</span>'
                    '<span class="en" lang="en">Ask more in the app</span></a>',
                    '<nav class="pager">' + ''.join(nav) + '</nav>',
                    f'<p class="group"><a href="./">सभी प्रश्न · All questions</a></p>',
                    '</main>', self.foot(2)]
            self.write(f"{QUESTION_DIR}/{q['id']}.html", '\n'.join(x for x in body if x))

        desc = ('जैन धर्म के आम प्रश्नों के उत्तर, शास्त्रों के आधार पर: रत्नत्रय, तीर्थंकर, कर्म, अहिंसा, पर्व। '
                'Answers to common questions about Jain dharma, from the scriptures, in Hindi and English.')
        graph = [{'@type': 'FAQPage', '@id': SITE + index_path + '#page', 'url': SITE + index_path,
                  'name': 'जैन धर्म के प्रश्न · Questions on Jain dharma', 'description': desc, 'isPartOf': {'@id': WEBSITE_ID},
                  'mainEntity': [e for q in self.faq for e in self.faq_entity(q, SITE + f"read/{QUESTION_DIR}/{q['id']}.html")]},
                 breadcrumbs(trail_top)]
        rows = ''.join(f'<li><a href="{esc(q["id"])}.html">{esc(q["q"]["hi"])}'
                       f' <span class="en" lang="en">{esc(q["q"]["en"])}</span></a></li>' for q in self.faq)
        body = [self.head(f'जैन धर्म के प्रश्न और उत्तर — Questions on Jain dharma | {APP_NAME}', desc, index_path, 2,
                          graph=graph, og_type='website'),
                '<main>', self.crumbs_html(trail_top, 2),
                '<h1><span lang="hi">जैन धर्म के प्रश्न</span><span class="en" lang="en">Questions on Jain dharma</span></h1>',
                f'<p>{len(self.faq)} आम प्रश्न, उत्तर शास्त्रों से, हर उत्तर के साथ उसका स्रोत। '
                f'<span lang="en">{len(self.faq)} common questions, each answered from the texts with its source.</span></p>',
                '<ul class="list">' + rows + '</ul>',
                '<a class="open-app" href="../../#/ask"><span lang="hi">अपना प्रश्न पूछें</span>'
                '<span class="en" lang="en">Ask your own question in the app</span></a>',
                '</main>', self.foot(2)]
        self.write(f'{QUESTION_DIR}/index.html', '\n'.join(body), url=index_path)

    def build_llms(self):
        """llms.txt: a plain map of the site for AI answer engines (llmstxt.org), at the top of the site."""
        lines = ['# Swadhyay (स्वाध्याय)', '',
                 f'> Free Jain scripture library and app: {len(self.books)} Jain texts (poojas, aartis, stotras, '
                 'granths, stories, festival guides) with Hindi meaning, answers to common questions about Jain dharma '
                 'taken from the texts, and a Jain calendar. Hindi and English; works offline.', '',
                 'Every text has a plain HTML page under read/ with the original verses, their Hindi meaning, '
                 'and the source edition. Answers cite the verses they come from. The texts follow the Digambar tradition.', '',
                 '## Start here', '',
                 f'- [All texts]({SITE}read/): every text, by group',
                 f'- [Questions on Jain dharma]({SITE}read/{QUESTION_DIR}/): {len(self.faq)} common questions with sourced answers',
                 f'- [The app]({SITE}): reader, recordings, Jain calendar and an Ask screen', '',
                 '## Groups', '']
        lines += [f"- [{c['title']['en']} ({c['title']['hi']})]({SITE}read/{GROUP_DIR}/{c['id']}.html): {len(books)} texts"
                  for c, books in self.groups()]
        lines += ['', '## Questions', '']
        lines += [f"- [{q['q']['en']}]({SITE}read/{QUESTION_DIR}/{q['id']}.html): {first_sentence(q['a']['en'], 140)}"
                  for q in self.faq]
        with open(os.path.join(self.dest, 'llms.txt'), 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(lines) + '\n')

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
    site.build_groups()
    site.build_questions()
    site.build_index()
    site.build_llms()
    site.build_sitemap()
    return site


def main():
    site = build()
    total = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(site.out) for f in fs)
    print(f'{len(site.urls)} pages for {len(site.books)} texts in read/ ({total / 1e6:.1f} MB), and sitemap.xml')


if __name__ == '__main__':
    main()
