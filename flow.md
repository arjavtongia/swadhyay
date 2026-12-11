# How the code runs

Swadhyay has two parts: the **app** (static files served by GitHub Pages, plain JavaScript, no
build step) and the **Ask server** (a Cloudflare Worker in `server/`).

## Entry points

| Entry point | Started by |
|---|---|
| `index.html` → `js/app.js` (the IIFE, ending in `render()`) | Opening the site; scripts load in the order listed in `index.html` |
| `sw.js` | Registered by `js/app.js` (`navigator.serviceWorker.register('sw.js')`); caches the app for offline use |
| `server/worker.js` → `fetch(request, env)` | Cloudflare, on each HTTP request (`npx wrangler deploy`) |
| `tools/serve_ask.mjs` | `node tools/serve_ask.mjs`: runs the Worker locally on port 8787 |
| `tools/test_ask.mjs` | `node tools/test_ask.mjs "question"`: retrieval (and the model, if a key is set) from the command line |
| `tools/build_ask_index.js` | `node tools/build_ask_index.js`: builds `ask-index/v2/` and links `content/faq.json` to verses |
| `tools/build_pages.py` | `python tools/build_pages.py`: writes the plain web pages in `read/` (texts, `group/`, `prashn/`), `sitemap.xml` and `llms.txt` |
| `tools/check_site.py`, `tools/check_js.mjs` | By hand, or by `.github/workflows/check.yml` on every push to `main` and every pull request |
| `tools/indexnow.py` | `.github/workflows/indexnow.yml` on a push to `main` that changes `index.html` or `read/`; by hand with `--all` or `--changed <before> <after>` |
| `read/<id>.html`, `read/<id>/<n>.html` | A search result or link; static pages with no script, opening the app at `../#/read/<id>/<n>` |

## Order of execution (app)

1. `index.html` preloads the splash photo (`img/mahavir-480.avif` or `-596.avif` by screen width;
   browsers without AVIF get `img/mahavir.jpg` from the `<picture>`) and the head fonts, shows the
   CSS-timed splash, then loads `js/strings.js`, the icon, drawing and helper scripts, `js/askkey.js`,
   `js/ask.js` (defines `ASK`), then `js/app.js`.
2. `js/app.js` reads saved settings (`loadState()`), wires up events (`hashchange` → `render`,
   keys, swipes, scroll) and calls `render()`.
3. `render()` → `routeParts()` reads the address after `#` (e.g. `#/read/bhaktamar/12`) and draws
   that screen; `getCatalog()` fetches `content/books.json` and related JSON on first use. On every
   screen but the reader and the welcome, `navBar()` is put first in `#app`, ahead of the screen.
   `css/app.css` places it: at the foot of the screen on phones and tablets, as a sticky bar across
   the top from a 1024px viewport.
4. `afterRender()` → `syncChrome()` measures the bars into `--top-h`, `--bar-h` and `--composer-h`
   (`bottomBar()` and `tabsOnTop()` say where the tabs stand), then `fitVerses()`,
   `updateScrollCue()` and `updateScrollmark()`.
5. `sw.js` is registered and caches the app files (named by `VERSION`).

## Main flows

**Reading a text:** `#/read/<book>/<n>` → `js/app.js:render()` → `viewRead()` → book JSON from
`content/` → verse screen; swipe or arrow keys → `readerStep()`. Scripture in a shrine is drawn as
`.read-pair` → `.sanctum` (shrine, plinth, attribution) and `.notes` (`commentaryHtml()` and the
sung recording), which `css/app.css` sets side by side when `main.reader` is at least 52rem wide.

**Reciting a pooja** (texts with `scroll: true`, stories excepted): a list row's link comes from
`bookHref()` (`#/read/<book>/<saved stanza>`), so `render()` → `viewRead()` opens it directly.
`viewRead()` → `offeringOf()` per stanza → the offering words; `linesHtml()` sets `MANTRA_RE`
lines apart; `readerBack()` points the back link at the list (`bookParent()`). After drawing,
`afterRender()` scrolls to the saved stanza (`stuckHeight()`), then `trackPlace()` and
`keepAwake()`. While reading, the `scroll` listener → `trackPlace()` saves the stanza to
`state.positions`; `visibilitychange` → `keepAwake()` asks for the wake lock again.

**Showing the meaning:** `viewRead()` → `commentaryHtml(book, v, 'meaning')` per verse (and
`'rest'` for what always shows) → the shrine's `.notes` or each verse's `.verse-pair`, hidden by
CSS until `main.reader` has `.show-meaning`. The "Show meaning" button → action `meaning` →
`keepPlace()` toggles the class and saves `state.meaning`; `speakPage()` reads the meaning only while
it shows. "गायन सुनें" → action `rec-open` → shows `#rec-panel` (`recordingHtml()`).

**Home:** `#/` → `render()` → `viewHome()` → `.home-start` (greeting, `readingHtml()`),
`.home-paths` (`pathsHtml()`), `.home-day` (`todayHtml()`, `festivalCardHtml()`), `.home-story`,
`.home-sutra`. One column on phones; a grid of start and day, library, story and sutra on wide
screens.

**Asking a question** (Ask screen):

```mermaid
flowchart TD
  Q[js/app.js:askQuestion] --> A[js/app.js:answerQuestion]
  A -- follow-up, ASK.isFollowUp --> S2[js/ask.js:ASK.askServer<br/>with askContext: last 2 questions and answers]
  S2 --> W
  A --> F[js/ask.js:ASK.matchFaq<br/>content/faq.json]
  F -- common question --> Done[answer shown on phone]
  F -- no match --> S[js/ask.js:ASK.askServer<br/>phone cache, then POST /ask]
  S --> W[server/worker.js:fetch]
  W -- in Workers KV cache, not for a follow-up --> Done
  W --> R[server/retrieve.js:retrieve<br/>ask-index/ on the app's site]
  R --> M[server/answer.js:answer]
  M --> P{providers in PROVIDERS order<br/>with a key set}
  P --> N[askNvidia<br/>integrate.api.nvidia.com]
  P -- NVIDIA failed or not set --> C[askAnthropic<br/>api.anthropic.com]
  N --> K[citations cleaned and renumbered,<br/>cached in KV for 90 days unless a follow-up]
  C --> K
  K --> Done
```

As a call chain: `js/app.js:askQuestion()` → `js/app.js:answerQuestion()` →
`js/ask.js:matchFaq()` → (no match) `js/ask.js:askServer()` → `server/worker.js:fetch()` →
`server/retrieve.js:retrieve()` → `server/answer.js:answer()` → `askNvidia()`, then
`askAnthropic()` if NVIDIA fails.

A follow-up ("why?", "and his wife?"): `js/app.js:answerQuestion()` → `js/ask.js:isFollowUp()` →
`js/app.js:askContext()` (the last two questions and answers) → `js/ask.js:askServer(question,
lang, context)` (no phone cache) → `server/worker.js:fetch()` with `history` (no KV cache;
searched as this question plus the one before) → `server/answer.js:answer(..., history)` →
`earlierTurns()` puts the conversation before the question for either model.

**Server health:** `GET /health` → `server/worker.js:fetch()` → `server/answer.js:primaryModel()`
and `providers()` (reports which model answers first and which providers have keys).

**Plain web pages for search engines:** `python tools/build_pages.py` → `main()` → `build(dest)` empties `<dest>/read/` →
`Site.build_book()` per entry of `content/books.json` → `Site.load()` → `parse_book()` (the same
reading as `js/app.js:parseBook()`) → `split_parts()` (one page, or a page per chapter and per
75,000 characters of a long chapter, named by `part_name()`) → `verse_html()` (a `लिंक:` goes through
`page_of()` to the page holding that place) → `read/<id>.html` (and `read/<id>/<n>.html` with a
contents page) → `build_groups()` writes `read/group/<id>.html` → `build_questions()` writes `read/prashn/` from `content/faq.json` → `build_index()` writes `read/index.html` → `build_llms()` writes `llms.txt` → `build_sitemap()` writes `sitemap.xml`. Every page carries JSON-LD (`text_entity()`, `breadcrumbs()`, `faq_entity()`).
A visitor's browser loads the page and `css/read.css`, nothing else; its "ऐप में पढ़ें" link goes to
`index.html#/read/<id>/<n>`. With the app installed, `sw.js` answers page loads with the app shell
except under `read/`, which it fetches and saves like any other file.

**Telling search engines about changed pages** (`.github/workflows/indexnow.yml`): a push to `main`
touching `index.html` or `read/` → the workflow polls `GET /repos/.../pages/builds/latest` until
this commit (or a later one) is built → `tools/indexnow.py:main()` → `changed_urls(before, after)`
(`git diff --name-only`, each path through `url_of()`) or, run by hand, `all_urls()` from
`sitemap.xml` → `wait_until_live()` fetches the key file `883a38fcc700f1d5ee558bc4781a1242.txt` →
`submit()` POSTs the list to `api.indexnow.org/indexnow` (200 or 202 is success).

**Checking the site** (`.github/workflows/check.yml`, or by hand): the workflow finds the commit
before (the push's `before`, or the pull request's base) and fetches it →
`tools/check_site.py:main()` → `build_pages.Site()` loads `books.json` → `check_json_files()` →
`check_books()` → `check_texts()` (each text through `build_pages.parse_book()`: `लिंक:`, `चित्र:`) →
`check_pictures()` (`chitra.json`) → `check_faq()` (each source's `find` in its verse) →
`check_other_lists()` (`audio.json`, `sponsors.json`, `FESTIVALS` in `js/app.js`) →
`check_offline_list(base)` (`sw.js` `FILES` exist; with `--base`, reads `sw.js` at that commit and
asks for a new `VERSION` if the list changed) → `check_pages()` (`build_pages.build(<scratch
folder>)`, compared with `read/` and `sitemap.xml`). Then `tools/check_js.mjs`: compiles `js/*.js`,
loads `js/strings.js`, `js/drawings.js`, `js/scenes.js` and `js/kids.js` into one `vm` context
(drawing names; Hindi and English words), imports `server/*.js`, and runs
`server/retrieve.js:retrieve()` on six questions against `ask-index/v2/`. Each exits with 1 and a
list of problems.

**Rebuilding the search index:** `node tools/build_ask_index.js` → `passages()` per text → `pieces()` cuts a
passage over 1000 characters into pieces of about 900 at sentence ends, each under its heading → writes
`ask-index/<INDEX_VERSION>/` (now `v2`; the server reads it from `INDEX_URL`). On a question,
`server/retrieve.js:retrieve()` joins a chosen piece with the piece after it and with any other chosen
piece of the same verse, so a place is cited once. Overall: reads `content/` →
writes `ask-index/` and updates `content/faq.json` (uses `js/askkey.js` for word matching).

## Key modules

- `js/app.js`: the whole app UI: settings, routing, screens, reader, recordings, Ask screen.
- `css/app.css`: the whole look: tokens for day and night, the phone layout, then the wide-screen layout
  (`@media (min-width: 1024px)` and container queries) and the opening darshan.
- `js/ask.js`: Ask logic on the phone: common questions, local answer history, call to the server.
- `js/askkey.js`: word matching shared by the app, the server and the index builder.
- `js/strings.js`: all interface text in Hindi and English.
- `sw.js`: offline cache of the app; page loads get the app shell, except the plain pages in `read/`.
- `tools/build_pages.py`: writes `read/` (a plain page for each text, for search engines) and `sitemap.xml`.
- `tools/check_site.py`, `tools/check_js.mjs`: the site checks (texts and pages; scripts, drawings, words, Ask search).
- `tools/indexnow.py`: sends changed (or all) page addresses to IndexNow, for Bing and the engines that share it.
- `css/read.css`: the look of the plain pages in `read/`: the app's colours and fonts, day and night.
- `server/worker.js`: the Ask server: CORS, rate limit, KV cache, `/ask` and `/health`.
- `server/retrieve.js`: finds the best passages in `ask-index/` for a question.
- `server/answer.js`: model instructions and the calls to NVIDIA and Anthropic, with fallback.
- `server/wrangler.toml`: Worker settings: models, provider order, index address, origins, KV.
- `tools/serve_ask.mjs`, `tools/test_ask.mjs`: run and test the Ask server locally.
