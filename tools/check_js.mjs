/*
 * The JavaScript half of the site check (tools/check_site.py is the other):
 *   - every script in js/ and server/ compiles;
 *   - every drawing a picture names (the "drawing" in each chitra.json under content/) exists in
 *     js/drawings.js, js/scenes.js or js/kids.js;
 *   - every interface word in js/strings.js has both a Hindi and an English form;
 *   - the Ask search still finds the right text for a few plain questions.
 *
 *   node tools/check_js.mjs
 *
 * Prints each problem and exits with 1 if there are any.
 */
import fs from 'fs';
import path from 'path';
import vm from 'vm';
import { fileURLToPath, pathToFileURL } from 'url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const problems = [];
const problem = (where, what) => problems.push(where + ': ' + what);
const read = p => fs.readFileSync(path.join(ROOT, p), 'utf8');

/* The app's scripts are plain browser scripts, loaded in order into one page; here, into one context. */
const page = vm.createContext({ console });
for (const f of fs.readdirSync(path.join(ROOT, 'js')).filter(f => f.endsWith('.js')).sort()) {
  try {
    new vm.Script(read('js/' + f), { filename: 'js/' + f });
  } catch (e) {
    problem('js/' + f, 'does not compile: ' + e.message);
  }
}
for (const f of ['js/strings.js', 'js/drawings.js', 'js/scenes.js', 'js/kids.js']) {
  try {
    vm.runInContext(read(f) + '\n;this.STRINGS = typeof STRINGS !== "undefined" ? STRINGS : this.STRINGS;' +
      'this.DRAWINGS = typeof DRAWINGS !== "undefined" ? DRAWINGS : this.DRAWINGS;' +
      'this.SCENES = typeof SCENES !== "undefined" ? SCENES : this.SCENES;', page, { filename: f });
  } catch (e) {
    problem(f, 'fails to load: ' + e.message);
  }
}

/* Drawings named in the pictures. */
const drawings = Object.assign({}, page.DRAWINGS || {}, page.SCENES || {});
const chitraFiles = ['content/chitra.json'].concat(
  fs.readdirSync(path.join(ROOT, 'content'), { withFileTypes: true })
    .filter(d => d.isDirectory() && fs.existsSync(path.join(ROOT, 'content', d.name, 'chitra.json')))
    .map(d => 'content/' + d.name + '/chitra.json'));
for (const f of chitraFiles) {
  const data = JSON.parse(read(f));
  for (const [book, pics] of Object.entries(data)) {
    for (const pic of pics) {
      if (pic.drawing && !drawings[pic.drawing]) problem(f, book + ': drawing "' + pic.drawing + '" does not exist');
    }
  }
}

/* Interface words in both languages. */
const S = page.STRINGS || {};
if (!S.hi || !S.en) {
  problem('js/strings.js', 'STRINGS.hi or STRINGS.en is missing');
} else {
  for (const k of Object.keys(S.hi)) if (!(k in S.en)) problem('js/strings.js', '"' + k + '" has Hindi but no English');
  for (const k of Object.keys(S.en)) if (!(k in S.hi)) problem('js/strings.js', '"' + k + '" has English but no Hindi');
}

/* The Ask server's modules, and its search over ask-index/v2. */
for (const f of ['server/retrieve.js', 'server/answer.js', 'server/worker.js']) {
  try {
    await import(pathToFileURL(path.join(ROOT, f)).href);
  } catch (e) {
    problem(f, 'fails to load: ' + e.message);
  }
}
const ASK_CASES = [
  ['रत्नत्रय क्या है?', 'ratnatray-pooja'],
  ['What is uttam kshama?', 'dashlakshan-pooja'],
  ['भक्तामर स्तोत्र किसने लिखा?', 'bhaktamar'],
  ['तत्त्वार्थसूत्र का पहला सूत्र', 'tattvarth-sutra'],
  ['Who was Bahubali?', 'bahubali'],
  ['णमोकार मंत्र का अर्थ', 'namokar'],
];
try {
  const { retrieve } = await import(pathToFileURL(path.join(ROOT, 'server/retrieve.js')).href);
  const load = async p => JSON.parse(read('ask-index/v2/' + p));
  for (const [q, want] of ASK_CASES) {
    const { passages } = await retrieve(q, load);
    const got = passages.map(p => p.book);
    if (!got.includes(want)) problem('Ask search', '"' + q + '" should find ' + want + ', found ' + (got.join(', ') || 'nothing'));
  }
} catch (e) {
  problem('Ask search', 'failed: ' + e.message);
}

if (problems.length) {
  console.log(problems.length + ' problem(s):');
  problems.forEach(p => console.log(' - ' + p));
  process.exit(1);
}
console.log('All good: scripts, ' + Object.keys(drawings).length + ' drawings, ' + Object.keys(S.hi).length +
  ' interface words, and ' + ASK_CASES.length + ' Ask searches.');
