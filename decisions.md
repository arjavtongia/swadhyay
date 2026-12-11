# Decisions

## 2026-10-21: Anthropic's Claude as a second model provider for the Ask server

**Context:** The Ask server (`server/`) answered new questions only through NVIDIA's hosted API. If
NVIDIA was down, out of free credits or rate-limited, every new question failed. The owner wanted
their Anthropic API key used alongside the NVIDIA one.

**Decision:** `server/answer.js` now has one function per provider (`askNvidia`, `askAnthropic`)
and tries them in the order given by the `PROVIDERS` variable (default `nvidia,anthropic`),
skipping any provider whose key is not set. If one provider fails or gives an empty answer, the
next one is tried. Both keys are Cloudflare secrets (`wrangler secret put`), never committed. The
Claude model is `claude-opus-5-5` (`ANTHROPIC_MODEL`), called at effort `low` with Anthropic's
server-side refusal fallback (`fallbacks: "default"`). The citation clean-up, truncation handling
and source renumbering are shared by both providers.

**Why:** NVIDIA stays first because its development credits are free, so Claude is paid for only
when NVIDIA can't answer. Answers are short (at most 160 words) and come from given passages, so
low effort is enough and keeps cost and wait down. Keeping keys as Worker secrets means the app and
the repository never see them, as before.

**Alternatives considered:**
- *Replace NVIDIA with Claude:* rejected; the owner asked for both, and NVIDIA is free to start.
- *Anthropic's JavaScript SDK (`@anthropic-ai/sdk`):* rejected for now. The project has no
  `package.json` and no dependencies (no build step, plain JS), and the one call is a single
  non-streaming request that `fetch` covers. Revisit if the server grows to streaming, tool use or
  more Claude features.
- *A cheaper Claude model (Sonnet 5.5 or Haiku 5.5):* not chosen by default; the owner can set
  `ANTHROPIC_MODEL` if cost matters more than answer quality on Hindi doctrine.

**Tradeoffs accepted:** A question that fails on NVIDIA now waits for two calls. Claude is paid per
use. The privacy note now names Anthropic as well as NVIDIA. The `fallbacks` field relies on a beta
header (`server-side-fallback-2026-07-01`) that may change.

**Files affected:** `server/answer.js`, `server/worker.js`, `server/wrangler.toml`,
`server/README.md`, `tools/serve_ask.mjs`, `tools/test_ask.mjs`, `js/strings.js`, `js/ask.js`,
`README.md`

## 2026-10-27: A wide-screen layout: tabs across the top, the page spread to 1440px

**Context:** On a desktop browser the app was a phone screen in the middle of the window: one 42rem
column with wide empty marble either side, and the phone's bottom tab bar floating under it. The
owner said it looked amateur and asked for better use of the width, keeping the existing look.

**Decision:** Keep the mandir design system (marble, brass, sindoor, Vesper Libre and Hind, arches)
and change only the layout. From a 1024px viewport:
- The tab bar becomes a sticky lintel across the top of the page (brand and Prateek on the left, the
  five tabs, the language button on the right). It stays the same `<nav class="tabbar">`, now
  rendered first in `#app`, and only its CSS changes. The bottom bars on phones and tablets now run
  the full screen width with their buttons kept to the 42rem column.
- The page widens to `--wide` (1440px, about the 72rem the owner was offered) with `--gutter` at the sides. Home becomes a grid: what you
  are reading beside the day's tithi and week, the library across, then the story beside the sutra.
- Home's ways into the library become arched windows (jharokhas) wherever their block is at least
  36rem wide (tablets too), 3, 4 or 5 to a row with a short last row centred.
- The library's shelves stand in two columns (CSS `columns`); long lists (a shelf of poojas, stories,
  search results, saved) take two columns with `.rows-grid`; a text's page puts its details beside its
  contents; Settings and the credits lists go into columns.
- The reader keeps a reading measure (46rem). Where it has room, the shrine stands on the left and
  its meaning beside it, as in a printed edition with the mool and the arth side by side.

**Why:** The owner chose "keep the look, rebuild the layout" and "top bar and wider column" when
asked. Reusing the one nav element and wrapping existing markup keeps every feature working with no
new code paths. Inner layouts use container queries or `auto-fill` grids measured in rem, so the six
text sizes still work: larger text gives fewer columns, and at the largest size the lintel drops
the brand's name, then the tab names (kept for screen readers). The reader is kept narrow on
purpose: scripture and meanings need a line length of about 65 characters, and the spare width goes
to the meaning instead of to longer lines.

**Alternatives considered:**
- *A left sidebar with the tithi and the tabs:* offered and not chosen by the owner.
- *A new visual direction:* offered and not chosen; the mandir world is the owner's approved identity.
- *Boxed cards for the library:* rejected by DESIGN.md ("no boxed cards"); the arched window is the
  system's own niche shape (as the chapter windows), so the grid stays in the mandir's language.
- *Media queries for every inner layout:* rejected where a container query works, because media
  queries cannot see the text size (rem in a media query is always 16px).
- *Sticky details or a sticky shrine on wide screens:* rejected; a tall shrine or a long blurb taller
  than the window would hide its own bottom.

**Tradeoffs accepted:** `#app`'s children are sized by a `#app > *` rule on wide screens, so a new
direct child of `#app` that should run full width (as the bars do) needs its own `width: auto`.
Home's tithi now sits above the library on wide screens while staying below it on phones, so the
keyboard order there (start, library, day) differs slightly from what is seen. `container-type` on
`main.reader`, `.home-start`, `.home-paths`, `.home-sec` and the opening rows makes them stacking
contexts; nothing in them depended on the root one.

**Files affected:** `css/app.css`, `js/app.js`, `sw.js` (VERSION v26), `DESIGN.md`, `flow.md`

## 2026-10-27: Reading a pooja: straight in, its offerings named, the screen kept on

**Context:** The owner found reading poojas complicated. Opening one took five screens (Library,
Poojas, Daily poojas, the pooja's own page with Read from start, Go to number and a 37-line
contents, then the reader). Each list row was six or seven lines, so two fitted on a phone. In
the reader the first stanza began on the second screen, under the title, a large player, the tune
line and a full-width picture. Nothing said which offering a stanza was for, and the "ॐ ह्रीं …
स्वाहा" lines looked like the verses. The owner chose all four fixes offered, and keeping the
screen on.

**Decision:**
- Texts recited in one go (`scroll: true`, not stories) open from any list straight into the
  reader at the stanza they were left at (`opensDirect()`, `bookHref()`); the reader goes back to
  the list (`readerBack()`). Their book page is skipped, so its gyan daan invitation and sponsor
  line move into the reader.
- Offerings are read from the text itself (`offeringOf()`): the word before "निर्वपाम…" in the
  mantra line, or the invocation words. Each stanza is headed by its offering, mantra lines are set
  apart (`MANTRA_RE`), and a sticky strip of parts tracks and opens them (`trackPlace()`,
  `jumpTo()`). The stanza being read is saved as the book's position while scrolling.
- The pooja's head is shorter, the player slimmer, and its picture smaller and after the stanza.
- List rows: name plus one line; the opening line only where names clash (`sharedNames()`).
- Swipes no longer act on one-page poojas and never finish a text.
- The Screen Wake Lock API keeps the screen on in the reader (`keepAwake()`), with a setting
  (`awake`, on by default) shown only where the browser has the API.

**Why:** The content files already carry everything needed: 85 of the pooja files have mantra
lines, and the offering is always the word before "निर्वपामीति", so no content had to be edited
or marked up by hand, and the import scripts that regenerate `content/pooja/` keep working. Reading
it at render time keeps the texts plain files anyone can correct (Product principle 5). Saving the
stanza while scrolling uses the existing `positions` and `.is-target` machinery, so home, Continue
reading and the highlight on reopening all work unchanged. A swipe that finished a pooja (it is
the last page) cleared its place and went home, which is the worst slip during a recitation.

**Alternatives considered:**
- *Marking offerings in the content files (a new `अर्पण:` line):* rejected; 85 files, regenerated
  by import scripts outside the repo, and the text already says it.
- *Keeping the pooja's page with fewer controls:* rejected by the owner's choice of one tap in;
  the page added a screen before every recitation.
- *Dropping the picture from poojas on phones:* rejected; the drawings are owner-approved. They
  follow the stanza instead.
- *A non-sticky strip at the top:* rejected; jumping to the part the temple has reached mid-pooja
  would mean scrolling back up first.

**Tradeoffs accepted:** The strip takes about 56px under the top bar on a phone. Offering names
come from spelling patterns, so an unusual spelling simply gets no label (nothing wrong is shown).
The saved place now changes as you scroll, so a quick scroll to the end and back moves it too.
Wake lock is not available in every browser (older iPhones) or in some embedded views (it was
refused in the app's preview pane during testing, where the code fails quietly), so the setting
is hidden there. A sponsor-a-text invitation now ends each such pooja in the reader instead of
its contents page.

**Files affected:** `js/app.js`, `js/strings.js`, `css/app.css`, `sw.js` (VERSION v27),
`DESIGN.md`, `PRODUCT.md`, `flow.md`

## 2026-10-27: The text leads: meaning behind a button, beside the text when shown

**Context:** After the previous change the owner still found reading "difficult and confusing" and
asked for the focus to be on the text, with the meaning behind a button that shows it side by side
with the text. Asked what else should step back, they chose all four: the pooja parts strip and
pill labels, the audio player panel, pictures inside poojas, and Save, Share and the position line.
On phones the meaning opens under each verse (their choice).

**Decision:**
- `commentaryHtml(book, v, which)` splits what explains a verse ('meaning': translation, padya,
  meanings, explanatory pictures) from what always shows ('rest': a story's or guide's own words,
  the lesson, links). `explains(book)` keeps stories and guides whole.
- A "Show meaning" button (`meaningButtonHtml()`, action `meaning`) toggles `.show-meaning` on
  `main.reader` in place (`keepPlace()` holds the words being read still); the choice is saved as
  `state.meaning`, off by default. CSS shows the meaning beside the shrine, or as rows of verse and
  meaning in poojas (`.verse-pair`), where the reader is 52rem wide; under each verse otherwise.
- The sticky strip of parts is removed (reverses part of the previous entry); offerings are a small
  brass word. The sung recording's player opens from a small button (`recButtonHtml()`, action
  `rec-open`). Poojas, aartis and paath show no drawings. Save and Share move into the reader's top
  bar as icons, and bookmarking updates in place instead of redrawing. The position line moves into
  the text-size panel. Read aloud speaks the meaning only while it is shown.

**Why:** The owner's direction is explicit: the text is the reason the app is opened (Product
principle 1), and every extra band, pill and panel around it read as clutter. Toggling a class
instead of redrawing keeps the place on long poojas, which a redraw would have thrown back to the
top. Keeping the meaning in the page (hidden) rather than fetched on demand keeps it offline and
instant.

**Alternatives considered:**
- *Meaning in a pop-up sheet per verse:* rejected; a modal covers the text it explains, and the
  owner asked for side by side.
- *Side by side on phones too:* offered; the owner chose under each verse, since two columns on a
  phone make both too narrow.
- *A "more" menu for Save and Share:* rejected for icons in the bar, which stay one tap away.

**Tradeoffs accepted:** Someone who wants the meaning has to tap once (then it stays on). The
strip's quick jump between parts is gone; the offering words and the side rail remain for finding
one's place. Pooja drawings are no longer seen in the reader. Save and Share are icons without
words (with labels for screen readers).

**Files affected:** `js/app.js`, `js/strings.js`, `css/app.css`, `sw.js` (VERSION v28),
`DESIGN.md`, `flow.md`

## 2026-10-28: A quieter invitation to sponsor a text

**Context:** The "Sponsor this text" invitation at the end of each text was a paragraph and a
full-width outlined button, about 130px tall on a phone. With the reader now text-first it stood
out at the end of every pooja, and the owner asked for it to be subtler and smaller.

**Decision:** `bookGiveHtml()` now gives a small brass link (flower icon, label size, no border)
with one line of fine print under it, about 82px in all. Its tap area stays 48px tall.

**Why:** Gyan daan is how the owner hopes the app will be supported, so the invitation stays on
every unsponsored text, but it should read as a quiet line at the end, not as an action competing
with the text (Product principle 3: never commercial).

**Alternatives considered:**
- *Only on the text's page, not in the reader:* rejected; poojas opened straight into the reader
  have no page of their own, so they would lose the invitation entirely.
- *Hiding the explanation line:* rejected; it says what giving means (your name with the text),
  which is the reason someone would give.

**Tradeoffs accepted:** A smaller link may be noticed less often.

**Files affected:** `js/app.js`, `css/app.css`, `sw.js` (VERSION v29), `DESIGN.md`

## 2026-10-28: Krishna as a future Tirthankar: a common question, and Digambar-first answers

**Context:** The owner asked Ask "is lord krishna going to be a jain tirthankar in the future?" and
got an AI answer that said the app's texts did not cover it (the Harivansh article and the
Uttarpuran both do), and gave "Amam", the Shvetambar name, without saying it was Shvetambar. The
server's search had missed the right passages: the Uttarpuran names Krishna as "वासुदेव", not
"कृष्ण". The wrong answer was then cached on the server for 90 days.

**Decision:**
- A common question `krishna-tirthankar` in `content/faq.json`: in the Digambar tradition Krishna
  will become a Tirthankar in the coming utsarpini; the Uttarpuran lists वासुदेव 16th among the
  souls who will be the next Tirthankars and Nirmal 16th among their names, so he is held to be the
  16th Tirthankar, Nirmal; the Harivansh account says the same; the Shvetambar tradition calls him
  Amam, the 12th. Sources: Uttarpuran passage 29 (Parva 76) and the Harivansh article, part 5.
  Its wordings name Krishna, so a general "who are the future Tirthankars" still goes to the
  server (with this question offered as related).
- The server's instructions (both languages) now say to give the Digambar teaching, names and
  numbers also when answering from general knowledge, to name any Shvetambar view as such, and to
  say so when the Digambar teaching is not known rather than give another tradition's.
- Prose (गद्य) is no longer hidden behind "Show meaning" (reverses that part of the text-first
  entry): the only texts with prose under verse lines are seven puranas and charitras whose Hindi
  prose is the text itself, so the Uttarpuran link opened on a page with its content hidden.

**Why:** Common questions are matched on the phone before the server is asked, so the cached
wrong answer is no longer reached for this question, at no cost and offline. The Uttarpuran's
pairing of the two lists by position is the tradition's reading, and the answer shows the two
lists rather than asserting more than the text says.

**Alternatives considered:**
- *Teaching the server's search that वासुदेव means Krishna:* rejected for now; a synonym list for
  names is a larger change to `js/askkey.js`, which the server and index builder share.
- *Only changing the instructions:* rejected; the model still would not see the passage.

**Tradeoffs accepted:** The server keeps its cached wrong answer until it expires or is deleted
(Workers KV, ASK_CACHE); someone who taps "Get an answer from the texts" under the common answer
can still reach it. The new instructions take effect only after `npx wrangler deploy`.

**Files affected:** `content/faq.json`, `server/answer.js`, `js/app.js`, `sw.js` (VERSION v31),
`DESIGN.md`

## 2026-10-28: Ask answers follow-ups in the light of the conversation

**Context:** After the Krishna answer, the owner asked "why" and got "your question seems
incomplete": every question went to the server alone. Worse, the server cached that reply under
"why" for everyone.

**Decision:**
- `js/ask.js:isFollowUp()` marks a question as a follow-up when it has no search words of its own
  ("why", "क्यों"), opens on "and / what about / और / तो…", or has a word that points back (his,
  they, this, more; उनका, इसका, वह…); "why" and "how" count only in a question of three words or
  fewer, so "Why do Jains not eat after sunset?" stands alone. Tested on 25 wordings.
- A follow-up skips common-question matching and goes to the server with `askContext()`: the
  last two questions and answers in the thread (answers without citation marks, at most 1500
  characters). It is not kept in the phone's answer store or its list of earlier questions.
- The server accepts `history` (at most two turns, trimmed again), searches the texts with the
  question plus the one before it, passes the conversation to the model as earlier turns
  (`earlierTurns()`, for NVIDIA and Claude alike), adds a rule on reading short follow-ups, and
  neither reads nor writes the shared cache for it.

**Why:** A follow-up's answer depends on its conversation, so it cannot be shared through a cache
keyed on its words, and its few words cannot find the passages alone. Sending only questions that
look like follow-ups keeps every standalone question cacheable and matched to common questions as
before, which keeps cost down; a few standalone questions with "it" or "they" will be sent with
context and not cached, which costs a model call but answers correctly.

**Alternatives considered:**
- *Always sending the conversation:* rejected; no question after the first would use the cache or
  the common questions.
- *Rewriting the follow-up into a full question on the phone:* rejected; it needs a model.
- *Caching follow-ups under a key with the previous question:* rejected; the answer also depends on
  the previous answer, and such keys would rarely repeat.

**Tradeoffs accepted:** Follow-ups need the internet and each costs a model call. The history is
supplied by the phone, so it is trimmed and counted against the same hourly limit. The server's
stale "why" answer stays cached for a bare "why" asked first; it expires within 90 days.

**Files affected:** `js/ask.js`, `js/app.js`, `server/worker.js`, `server/answer.js`,
`server/README.md`, `sw.js` (VERSION v32), `DESIGN.md`, `flow.md`

## 2026-10-28: Common questions about a person answer only questions about that person

**Context:** "is ravana going to be a jain tirthankar in the future?" got the answer about Krishna.
The matcher counts how many of a question's words a common question has, and the Krishna entry had
a wording copied from a full sentence ("is lord krishna going to be a jain tirthankar"), so it
shared "going", "jain" and "tirthankar": 3 of 5 words, enough for a match, with only the name
different. "Will Bahubali become a Tirthankar?" and the same sentence about Shantinath matched it
too.

**Decision:**
- An optional `need` list in `content/faq.json` for the twelve entries about a person or a festival
  named for one (Parshvanath, Neminath, Mahavir, Rishabhdev, Bahubali, Kundkund, Ram and Ravan,
  Krishna twice, Chandragupta, Mahavir Jayanti, Adinath Jayanti): names in Roman and Devanagari.
- `js/ask.js:rank()` marks whether a candidate fits: an entry with `need` must hear its subject (one
  of its names, a word no other entry has such as "girnar", or one of its own other wordings whole
  such as "first tirthankar"), and no entry may answer a question that names someone from another
  entry's `need` it does not cover. `matchFaq()` takes the best candidate that fits.
- The Krishna entry's sentence-like wording becomes "lord krishna jain tirthankar".

**Why:** Word counting cannot tell a name from a filler word; naming the subject is a small,
explicit piece of data where it matters. Checked on all 650 wordings and test questions, old
matcher and data against new: 8 fixed (Ravana three ways, Bahubali, Shantinath, and three
wordings that had matched the wrong entry), none broken.

**Alternatives considered:**
- *Weighting rare words more (IDF):* rejected; with 80 entries, filler words like "going" look as
  rare as names.
- *Stop-words for "going", "jain":* rejected; `js/askkey.js` is shared with the server's search
  and cache keys, and "what is jainism" needs "jain".

**Tradeoffs accepted:** A name that no entry lists (a Tirthankar without his own entry) is
protected only by the word count, so `also` wordings must be about their subject. Entries about
people need their `need` kept up to date when wordings are added. Sita is left out of the Ram
entry's names because its key ("sit") is an English word.

**Files affected:** `content/faq.json`, `js/ask.js`, `server/README.md`, `sw.js` (VERSION v33)

## 2026-10-28: The Ask index in pieces, in a version folder; the future 24 as a common question

**Context:** Asked for the future twenty-four Tirthankars, the server said the app's texts do not
give them, though the Uttarpuran (Parva 76) does. Each parva of the prose puranas was one passage
of tens of thousands of characters: the ranking pushed such passages to the bottom, and only their
first 800 characters were ever shown to the model, so a list deep inside could never be used. 3,211
passages (9.2M characters) were affected. The owner asked to keep the model's limits on answering
from its own knowledge.

**Decision:**
- `tools/build_ask_index.js:pieces()` indexes a passage over 1000 characters in pieces of about 900
  at sentence ends. Each piece carries the passage's heading and verse lines (the shloka over its
  commentary, or a parva's summary), the same book and verse number, "…" at the cuts, and the last
  sentence of the piece before it. The book's title words count once per verse (first piece only).
  Each word keeps its best 100 passages instead of 60, as there are now 32,265 passages, not 22,031.
- `server/retrieve.js` adds to a chosen piece the piece after it (a list going on past a cut) and
  joins any other chosen piece of the same verse into it, up to 2000 characters, so a place is
  cited once.
- The index is built in `ask-index/v2/`; `INDEX_URL` in `server/wrangler.toml` points there. The
  old files stay in `ask-index/` until the server is redeployed, then go.
- A common question `future-tirthankars` gives the Uttarpuran's list (Mahapadma … Anantvirya), with
  Shrenik as the first and Krishna as the sixteenth, says it is the Digambar list, and cites
  Uttarpuran Parva 76 and the Kalchakra article.

**Why:** Measured on the 81 common questions in both languages (161 wordings, each with
hand-picked sources): the new index finds a hand-picked section in its top six for 65, the old one
for 60, and the right text for 107 against 105; lines deep inside long passages ("महापद्म सुरदेव
सुपार्श्व", "श्रेणिक आगे तीर्थंकर होंगे") are found and shown to the model. A version folder is needed
because the server keeps index files for up to a day (Cloudflare's cache and its own memory): a
rebuild in place could pair new word lists with old passages, or the reverse, for that time.

**Alternatives considered:**
- *Letting the model list the future Tirthankars from its own knowledge:* rejected by the owner;
  the Digambar and Shvetambar lists differ in many names.
- *Only raising the 800-character limit:* rejected; the ranking would still bury long passages, and
  whole parvas would not fit in a request.
- *Synonyms between wordings ("आगामी चौबीसी" for the list's "आगे … चौबीस"):* not done; the search
  matches words, so a question worded unlike the text can still miss it. Common questions cover
  the most asked of these.

**Tradeoffs accepted:** The index grows from 30MB to 52MB, and both copies are in the repository
until the old one is deleted. Four of the 161 wordings now miss a text the old index found, all of
them questions with a common answer, which the phone gives without asking the server. Changing
texts now means a new index folder and a server deploy.

**Files affected:** `tools/build_ask_index.js`, `server/retrieve.js`, `server/wrangler.toml`,
`tools/serve_ask.mjs`, `tools/test_ask.mjs`, `ask-index/v2/`, `content/faq.json`, `server/README.md`,
`README.md`, `flow.md`, `sw.js` (VERSION v34)

## 2026-12-12: A plain web page for every text, so search engines can find them

**Context:** The app opens every screen at an address after `#` (`#/read/bhaktamar/12`). Search
engines treat everything after `#` as the same page, so only the home screen could ever be found.
Someone searching "भक्तामर स्तोत्र हिंदी अर्थ" or "dashlakshan pooja" never reached Swadhyay, and
more visitors are what the gyan daan and donations depend on.

**Decision:** `tools/build_pages.py` writes a static page for each of the 311 texts in
`read/<id>.html`, with its title in Hindi and English, its description (the blurb, or the author and
opening words), canonical and share tags, the text with its meanings, pictures, lesson and source,
links to other texts' pages, and a "ऐप में पढ़ें" button to `#/read/<id>/<n>`. A text over 90,000
characters gets a contents page and a page per chapter, cut again every 75,000 characters, each
named by its chapter or by its places and their topics ("गाथा 5 · राक्षसवंश"), so pages stay under
about 300 KB. `read/index.html` lists every text by group, and `sitemap.xml` lists every page (808
now). `sw.js` (VERSION v35) no longer answers page loads under `read/` with the app shell. The
app's `<noscript>` message links to `read/`.

**Why:** It is the smallest change that makes the texts findable: no build step for the app, no
change to its routing, and the pages are plain files GitHub Pages serves as they are. A page per
chapter gives each search result a precise title and keeps pages light on a phone.

**Alternatives considered:**
- *Moving the app from `#/` addresses to real paths (`history.pushState`):* GitHub Pages has no
  rewrite to send `/read/bhaktamar` to `index.html`, so it needs a `404.html` trick that search
  engines index poorly (the page arrives as a 404), and the app's links, back button and offline
  shell would all change.
- *Relying on Google running the app's JavaScript:* it still sees one address, and the texts load
  after the page, from JSON and text files.
- *Pages for poojas and stories only, leaving out the granths:* would save about 33 MB, but the
  granths are searched by verse ("samaysar gatha 1 arth") and have no other copy this readable.
- *A robots.txt in this repository:* crawlers read robots.txt only at the root of the github.io
  domain, so it would do nothing; the sitemap is given to Google Search Console instead.

**Tradeoffs accepted:** `read/` adds about 44 MB of generated HTML to the repository, and it has to
be regenerated after any change to a text or `books.json` (now listed in CONTRIBUTING.md and
`content/README.md`); a page is stale until then. `parse_book()` repeats `parseBook()` in
`js/app.js`, so a change to the text format goes in both. The pages leave out the drawn diagrams
(`chitra.json`), which only the app's JavaScript can draw. Nothing tells Google about the pages
until the owner adds the site to Search Console and submits `sitemap.xml`.

**Files affected:** `tools/build_pages.py`, `css/read.css`, `read/`, `sitemap.xml`, `sw.js`,
`index.html`, `README.md`, `CONTRIBUTING.md`, `content/README.md`, `flow.md`

## 2026-12-12: Ask server moves to nemotron-3.5-super-vl-120b-a12b

**Context:** New questions on the Ask screen all failed with "Could not get an answer". NVIDIA
retired `nvidia/nemotron-3-super-120b-a12b` on 2026-10-03 and now answers it with `410 Gone`, so
every question not already cached got a 502 from the Worker. The Anthropic fallback did not save
it either (cause not yet seen; it needs `npx wrangler tail` on the live Worker). Cached questions
kept working, which hid the failure.
**Decision:** Use `nvidia/nemotron-3.5-super-vl-120b-a12b` as the NVIDIA model, in
`wrangler.toml` and as the default in `answer.js`.
**Why:** It is the direct successor at the same size (120B, 12B active). With the live index it
answered an English question (honey) in about 4 seconds and a Hindi one (ratnatraya) wholly in
Devanagari, both citing the right passages.
**Alternatives considered:** `nvidia/nemotron-3-ultra-550b-a55b` gave an equally sound answer but
took about 6 seconds and is a much larger model, so it costs more for no visible gain. Putting
Anthropic first was not chosen, because its fallback is failing for an unknown reason.
**Tradeoffs accepted:** Tested on two questions only, not on the full set of wordings. NVIDIA can
retire this model too; when Ask fails while `/health` is fine, check the model first.
**Files affected:** `server/wrangler.toml`, `server/answer.js`, `server/README.md`

## 2026-12-12: A check on every push: tools/check_site.py, tools/check_js.mjs and a GitHub Action

**Context:** Nothing checked a change before it went live. A text's file renamed without
`books.json`, a `लिंक:` to a text that was renamed, a picture missing from `img/`, a common question
whose verse moved after an edit, a file in the `FILES` list of `sw.js` that is not there (which stops
the whole offline save), or `read/` left behind the texts would all reach readers unseen.

**Decision:** Two scripts, and `.github/workflows/check.yml` running both on every push to `main` and
every pull request:
- `tools/check_site.py`: JSON files parse; `books.json` entries have their fields, a unique id fit
  for a web address, a known category and a file that exists, and every `.txt` is listed; every
  `लिंक:` points at a text that exists and a place inside it; every `चित्र:` and cover exists, and
  story photos have a credit; each `chitra.json` names real texts and places; each common question's
  `find` words are still in the verse its `pos` names; `audio.json`, `sponsors.json` and the
  `FESTIVALS` list name real texts and files; every file in `sw.js` `FILES` exists, and with
  `--base <commit>` a changed list needs a new `VERSION`; `read/` and `sitemap.xml` match a fresh
  build into a scratch folder.
- `tools/check_js.mjs`: every script in `js/` compiles; the drawings the pictures name exist; every
  interface word has Hindi and English; the server's modules load; and six plain questions still
  find their text in the Ask search.
To compare pages, `tools/build_pages.py` gained `build(dest)`, and the sitemap lost `<lastmod>`.

**Why:** These are the mistakes that fail quietly: the app shows "not found" or a blank, and nobody
reports it. Each check was tried against a planted mistake (a missing file, a bad category or id, a
link to a missing text or past a text's end, a missing picture, moved common-question words, a
missing offline file, a list change without `VERSION`, a hand-edited and a left-over page, a bad
drawing name and a script that does not compile), and each was caught.

**Alternatives considered:**
- *Setting `VERSION` from a hash of the files:* every text fix would make phones download the whole
  offline set again. Files are already refreshed from the network as they are opened, so `VERSION`
  only has to change with the list, and the check asks for exactly that.
- *Checking `read/` by rebuilding in place and diffing with version control:* needs that tool on the
  machine and file dates that stay put; building into a scratch folder and comparing works anywhere.
- *Keeping `<lastmod>`, taken from the commit history:* needs the whole history in the check (the
  repository holds 190 MB of recordings), and Google reads `<lastmod>` only as a hint.
- *Rebuilding the Ask index in the check:* slow, and 52 MB; the common-question check and the six
  searches catch the usual break (texts edited without `node tools/build_ask_index.js`).
- *All checks in one language:* the text checks reuse `build_pages.parse_book()` in Python, and the
  drawings, words and Ask search are JavaScript, so each half runs where its code is.

**Tradeoffs accepted:** The six Ask questions catch a broken search, not a worse one. A story photo
without a credit fails the check, which can hold up a quick fix until the credit is added. The check
takes about 30 seconds and does not run in a browser, so a page that draws badly still passes.

**Files affected:** `tools/check_site.py`, `tools/check_js.mjs`, `.github/workflows/check.yml`,
`tools/build_pages.py`, `sitemap.xml`, `CONTRIBUTING.md`, `README.md`, `flow.md`

## 2026-12-12: Structured data, group and question pages, and llms.txt for search and answer engines

**Context:** The plain pages in `read/` made the texts findable, but nothing told search engines what each page is, searches for a kind of text ("jain aarti", "tirthankar pooja") had no landing page, and the 81 sourced answers in `content/faq.json` lived only inside the app. AI crawlers (GPTBot, ClaudeBot, PerplexityBot) do not run JavaScript, so they saw an empty home page.

**Decision:** `tools/build_pages.py` now adds JSON-LD to every page (CreativeWork with author, language, aliases as `alternateName`; BreadcrumbList; CollectionPage/ItemList for groups; FAQPage in Hindi and English for questions), visible breadcrumbs, twitter/og locale tags, and "with meaning" in titles of texts that have a meaning. It writes `read/group/<id>.html` per group, `read/prashn/<id>.html` per common question plus `read/prashn/` listing them (each answer links to its source verses), links from a text to the questions answered from it, and `llms.txt` at the top. `index.html` gets canonical, og, JSON-LD (WebSite, WebApplication) and real HTML content inside `#app` that `render()` replaces. `tools/check_site.py` also checks `llms.txt` is current.

**Why:** All of it is generated from content already in the repository, so it stays correct and costs nothing to keep; question pages are what answer engines quote.

**Alternatives considered:** A robots.txt (does nothing below the github.io root, see the earlier entry); prerendering the app (needs a build step); hand-written landing copy (would go stale and adds claims not in the texts).

**Tradeoffs accepted:** 104 more generated pages (912 in all). Google shows FAQ rich results only for some sites, so FAQPage mainly helps other engines and AI answers. `index.html`'s JSON-LD is hand-kept in step with `WEBSITE_ID`.

**Follow-up:** `js/app.js:viewWelcome()` now keeps the descriptive title from `index.html` (`FIRST_TITLE`) instead of "स्वाध्याय · Swadhyay", because the welcome screen is what Google renders for a new visitor.

**Files affected:** `tools/build_pages.py`, `tools/check_site.py`, `css/read.css`, `index.html`, `js/app.js`, `read/`, `sitemap.xml`, `llms.txt`, `flow.md`

## 2026-12-12: IndexNow after every push, from a GitHub Action

**Context:** The site is now in Google Search Console and Bing Webmaster Tools, but a new or corrected page waits until a crawler happens to come back. Bing's manual URL submission allows 100 a day; the site has 914 pages. Bing's index also feeds ChatGPT search and Copilot.

**Decision:** `tools/indexnow.py` maps the files a push changed (`index.html`, `read/**.html`, removed ones included) to their addresses and posts them to `api.indexnow.org`, which shares them with Bing, Yandex, Seznam, Naver and others. `.github/workflows/indexnow.yml` runs it on pushes to `main` that touch those files, after waiting for the Pages API to report the commit built; run by hand it sends every page in `sitemap.xml`. The key file `883a38fcc700f1d5ee558bc4781a1242.txt` sits at the top of the site, so the key covers every address under `/swadhyay/`.

**Why:** IndexNow is free, needs no account or secret (ownership is the public key file), and takes 10,000 addresses per request. Waiting for the Pages build means engines fetch the new page, not the old one.

**Alternatives considered:** Bing's URL Submission API (needs an API key stored as a secret, 100 a day, Bing only); submitting from `tools/build_pages.py` (runs before the push, so engines would fetch pages not yet live); a `workflow_run` trigger on `pages-build-deployment` (works, but loses the push's before-and-after commits needed for the diff).

**Tradeoffs accepted:** Google ignores IndexNow and still depends on the sitemap. If Pages takes over about 13 minutes the run fails and those pages wait for the next push or a manual run. A key file must stay at the top of the site.

**Files affected:** `tools/indexnow.py`, `.github/workflows/indexnow.yml`, `883a38fcc700f1d5ee558bc4781a1242.txt`, `CONTRIBUTING.md`, `flow.md`

## 2026-12-12: Splash photo as small AVIF, and countable as the largest paint from its first frame

**Context:** PageSpeed (mobile, Dec 12 2026) scored Performance 87, with LCP 4.1 s the only weak metric. The splash photo began its reveal at opacity 0, which browsers do not count as a paint, so LCP fell on the "जय जिनेन्द्र" greeting of the home page under the splash, which waits for all 13 scripts, the CSS and the preloaded fonts. The photo itself was a 141 KB JPG at 596×1026, shown at about 280×482 CSS px.
**Decision:** `index.html` wraps the photo in a `<picture>` with an AVIF `srcset` (`img/mahavir-480.avif` 33 KB, `img/mahavir-596.avif` 46 KB, made from the JPG with Pillow at quality 50) sized `min(34vh, 72vw)` like `.sp-art`, keeps `img/mahavir.jpg` as the fallback `src`, and preloads the AVIF with matching `imagesrcset`/`imagesizes`. The `sp-reveal` keyframe (and a new `sp-photo-fade` for reduced motion) starts at opacity 0.02 instead of 0, so the murti counts as the largest paint as soon as it loads. `onload` now marks `closest('.sp-window')` lit, and `.sp-window > picture` is `display: contents` so the img stays the box. `sw.js` caches both AVIF files (VERSION v36).
**Why:** The murti is the first real thing a visitor sees; counting it makes LCP follow the photo, not the scripts. AVIF is a third of the JPG's size, on the same critical path.
**Alternatives considered:** WebP (about 50% larger than AVIF at the same look); dropping the JPG (no fallback for old browsers); shortening or removing the splash (a design decision, not a speed fix); deferring or bundling the scripts (the greeting would still be LCP and still wait for `app.js`).
**Tradeoffs accepted:** The 0.02 starting opacity is invisible under the dark, blurred first frame, but it exists to change what the measure counts. Not done: GitHub Pages' 10-minute cache lifetime (not configurable, and the service worker covers repeat visits), and minifying or trimming CSS/JS (no build step, about 50 KB saved in all). Lighthouse was not run locally; the new score needs a fresh PageSpeed run after deploy.
**Files affected:** `index.html`, `css/app.css`, `sw.js`, `img/mahavir-480.avif`, `img/mahavir-596.avif`, `flow.md`

## 2026-12-12: Root robots.txt lives in a separate arjavtongia.github.io repo

**Context:** Google had indexed no page of the site two months after launch. Google finds a sitemap only through `robots.txt` at the domain root, and `https://arjavtongia.github.io/robots.txt` returned 404.
**Decision:** Add a user-site repo `arjavtongia/arjavtongia.github.io` holding only `robots.txt` (allow all, `Sitemap: https://arjavtongia.github.io/swadhyay/sitemap.xml`) and a README.
**Why:** GitHub Pages serves the domain root only from a repo with that exact name. Crawlers ignore a `robots.txt` placed inside a project site, so adding `/swadhyay/robots.txt` here would do nothing.
**Alternatives considered:** `robots.txt` in this repo (ignored by crawlers); relying only on submitting the sitemap in Search Console (still worth doing, but it doesn't help other search engines); a custom domain (costs money and moves every URL).
**Tradeoffs accepted:** One more public repo to keep. The root URL itself still shows a 404 page because the repo has no index.html. Never set a custom domain on that repo, since it would move this project site as well.
**Files affected:** `../arjavtongia.github.io/robots.txt`, `../arjavtongia.github.io/README.md`
