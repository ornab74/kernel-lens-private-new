// SPDX-License-Identifier: GPL-2.0-only
'use strict';
const $ = (id) => document.getElementById(id);
const element = (tag, txt, cls) => {
  const el = document.createElement(tag);
  if (txt !== undefined) el.textContent = txt;
  if (cls) el.className = cls;
  return el;
};
function action(label, handler, cls) {
  const node = element('button', label, cls);
  node.type = 'button';
  node.onclick = handler;
  return node;
}
let db,
  lens,
  locationRow,
  view = 'src',
  log = [],
  cursor = -1,
  clockSize = 4096,
  fileEpoch = 0;
function setStatus(text, error = false) {
  $('identity').textContent = text;
  $('identity').classList.toggle('error', error);
}
function activate(panel) {
  for (const k of ['ask', 'find', 'try']) {
    $(k + 'Tab').setAttribute('aria-pressed', String(k === panel));
    $(k + 'Panel').hidden = k !== panel;
  }
  if (panel === 'find') {
    results();
    $('find').focus();
  }
  if (panel === 'try' && !$('forecast').children.length) runPrediction();
}
function choose(id, match) {
  lens.select(id);
  $('build').value = id;
  log = [];
  cursor = -1;
  const b = lens.meta;
  setStatus(
    (match ? 'SHA-256 matched ' + match + ' · ' : 'Catalog · ') +
      names[id] +
      ' · ' +
      b.profile +
      ' · ' +
      number(b.mapped) +
      ' mapped entries · ' +
      number(b.codeBytes) +
      ' B sort code',
  );
  $('save').hidden = $('diff').disabled = lens.variant === 'original';
  $('examples').replaceChildren(
    ...['What changed?', 'How fast?', 'What regressed?', 'How do you choose?'].map((q) =>
      action(q, () => ask(q)),
    ),
  );
  $('forecast').replaceChildren();
  $('find').value = '';
  ask(id === 'targeted' ? 'What changed?' : 'What changed in sort_r?');
}
function metricStrip(items) {
  const block = element('div', undefined, 'metrics');
  for (const [name, value] of items) {
    const part = element('div');
    part.append(element('span', name), element('strong', value));
    block.append(part);
  }
  return block;
}
function track(r) {
  const el = action(
    '',
    () => {
      locationRow = r;
      show('src');
      if (innerWidth <= 800) $('evidence').scrollIntoView({ block: 'start' });
    },
    'track',
  );
  el.append(
    element('b', r.name),
    element(
      'span',
      r.path +
        ':' +
        r.line +
        '  ·  ' +
        (r.kind === 'inline' ? 'inline in ' + lens.meta.inlineParent : 'DWARF entry') +
        '  ↗',
    ),
  );
  return el;
}
function ask(question) {
  question = question.trim();
  if (!question) return;
  const response = lens.answer(question);
  log = log.slice(0, cursor + 1);
  log.push({ question, response, last: { ...lens.last } });
  if (log.length > 64) log.shift();
  cursor = log.length - 1;
  display();
}
function display() {
  const turn = log[cursor];
  if (!turn) return;
  activate('ask');
  lens.last = { ...turn.last };
  $('prev').disabled = cursor < 1;
  $('next').disabled = cursor >= log.length - 1;
  $('query').textContent = turn.question;
  $('query').title = turn.question;
  const result = turn.response;
  const el = $('response');
  el.replaceChildren(element('h2', result.title));
  if (result.metrics?.length) el.append(metricStrip(result.metrics));
  for (const p of result.lines) el.append(element('p', p));
  el.append(element('div', result.ref, 'cite'));
  if (result.sources?.length) {
    for (const r of result.sources.slice(0, 6)) el.append(track(r));
    locationRow = result.sources[0];
  } else locationRow = lens.get(helpers[lens.variant])[0];
  let follow = result.next || ['What did it learn?', 'How was it tested?'];
  if (result.kind === 'case') follow = ['Audit ' + result.donor, 'Where was it wrong?'];
  const actions = element('div', undefined, 'buttons');
  for (const q of follow) actions.append(action(q, () => ask(q)));
  if (result.kind === 'learn' || result.kind === 'case')
    actions.append(action('Try a new input', () => activate('try')));
  el.append(actions);
  if (result.kind === 'perf') clockSize = [32, 256, 4096].includes(lens.last.n) ? lens.last.n : 4096;
  const tab =
    result.kind === 'perf'
      ? 'timing'
      : result.kind === 'binary'
        ? 'proof'
        : result.kind === 'change' &&
            /\bpatch|diff\b/i.test(turn.question) &&
            lens.variant !== 'original'
          ? 'diff'
          : 'src';
  show(tab);
}
function colorLine(line, row) {
  if (/^\s*(?:\/\*|\*|\/\/)/.test(line)) {
    row.classList.add('comment');
    row.append(document.createTextNode(line));
    return;
  }
  const tags =
    /\b(if|else|for|while|return|void|bool|size_t|static|int|const|struct|unsigned|break|false|true|NULL|long|char|switch|case)\b|([a-zA-Z_]\w*)(?=\()/g;
  let pos = 0;
  for (const m of line.matchAll(tags)) {
    row.append(
      document.createTextNode(line.slice(pos, m.index)),
      element('span', m[0], m[1] ? 'kw' : 'fn'),
    );
    pos = m.index + m[0].length;
  }
  row.append(document.createTextNode(line.slice(pos)));
}
function show(which) {
  view = which;
  const pane = $('pane'),
    title = $('filetitle'),
    cap = $('caption'),
    b = lens.meta;
  pane.replaceChildren();
  pane.scrollTop = 0;
  pane.scrollLeft = 0;
  for (const key of ['src', 'diff', 'timing', 'proof'])
    $(key).setAttribute('aria-pressed', String(key === view));
  $('save').hidden = !['src', 'diff'].includes(view);
  $('save').textContent = view === 'src' ? 'Save source ↓' : 'Save patch ↓';
  if (view === 'timing') {
    renderBench();
    return;
  }
  if (view === 'proof') {
    title.textContent = 'Build receipt';
    const body = element('div', undefined, 'inspector'),
      dl = element('dl');
    body.append(
      element('h3', names[lens.id] + ' · ' + b.profile),
      element(
        'p',
        'Verified during indexing. The uncompressed boot payload and the linked debug image share a build ID and identical .text bytes.',
      ),
    );
    for (const [k, v] of [
      ['Build ID', b.buildID],
      ...Object.entries(b.binary),
      ['Sort source', db.files[b.sortFile][1]],
      ['Configuration', db.config],
      ['Upstream archive', db.archive],
    ]) {
      dl.append(element('dt', k), element('dd', v));
    }
    body.append(dl);
    pane.append(body);
    cap.textContent = 'SHA-256 for artifacts · ELF build ID shown separately';
    return;
  }
  const r = locationRow || lens.get('sort_r')[0],
    isPatch = view === 'diff';
  const full = db.fullText[r.fid];
  const lines = (
    isPatch ? db.patches[lens.variant] || 'Original implementation' : full || r.snippet
  ).split('\n');
  const start = full || isPatch ? 1 : r.first;
  const code = element('pre', undefined, 'code');
  title.textContent = isPatch ? lens.variant + '.patch' : r.path + (full ? '' : ' · excerpt');
  let highlighted;
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i],
      num = start + i;
    const row = element('span', undefined, 'line');
    const lineno = element('span', String(num), 'num');
    lineno.setAttribute('aria-hidden', 'true');
    row.append(lineno);
    if (isPatch) {
      if (line.startsWith('+')) row.classList.add('add');
      if (line.startsWith('-')) row.classList.add('del');
      if (line.startsWith('@@')) row.classList.add('hunk');
      row.append(document.createTextNode(line));
    } else {
      colorLine(line, row);
      if (num === r.line) {
        row.classList.add('hit');
        highlighted = row;
      }
    }
    code.append(row);
  }
  pane.append(code);
  if (highlighted) {
    const focusLine = () => {
      if (!highlighted.isConnected) return;
      const delta = highlighted.getBoundingClientRect().top - pane.getBoundingClientRect().top;
      pane.scrollTop = Math.max(0, pane.scrollTop + delta - 145);
    };
    focusLine();
    requestAnimationFrame(focusLine);
    document.fonts.ready.then(focusLine);
  }
  cap.textContent = isPatch
    ? 'Independent patch against Linux 6.12.123 · lib/sort.c' +
      (lens.variant === 'targeted' ? ' and include/linux/sort.h' : '')
    : r.name +
      ' · line ' +
      r.line +
      ' · ' +
      (r.kind === 'inline'
        ? 'inlined in ' + lens.meta.inlineParent
        : number(r.bytes) + ' B linked entry') +
      ' · source SHA-256 ' +
      r.hash.slice(0, 14) +
      '…';
}
function renderBench() {
  $('filetitle').textContent = 'Native object timings';
  const el = element('div', undefined, 'inspector');
  const baseline = lens.variant === 'original',
    key = baseline ? (lens.id === 'control_o2' ? 'adaptive_o2' : 'adaptive') : lens.id;
  const rows = db.timings.filter((t) => t.build === key && t.n === clockSize);
  const picker = element('select');
  picker.setAttribute('aria-label', 'Benchmark key count');
  for (const n of [32, 256, 4096])
    picker.add(new Option(number(n) + ' keys', String(n), false, n === clockSize));
  picker.onchange = () => {
    clockSize = Number(picker.value);
    show('timing');
  };
  el.append(
    element('h3', names[key] + ' vs ' + names[rows[0].baseline]),
    element(
      'p',
      'Median paired speed ratio. A value above 1× means the changed object used less CPU time. Select a row to see the measurements.',
    ),
    picker,
  );
  const mx = Math.max(...rows.map((r) => r.speedup), 1);
  for (const r of [...rows].sort((a, b) => b.speedup - a.speedup)) {
    const btn = action(
      label(r.pattern),
      () => {
        if (baseline) choose(key);
        ask('How fast on ' + r.pattern + ' for ' + r.n + ' keys?');
        if (innerWidth <= 800) $('response').scrollIntoView({ block: 'start' });
      },
      'measure',
    );
    const bar = element('div', undefined, 'meter'),
      color = r.speedup < 1 ? 'down' : '';
    btn.append(element('span', fmt(r.speedup) + '×', color));
    const fill = element('i', undefined, color);
    fill.style.width = (r.speedup / mx) * 100 + '%';
    bar.append(fill);
    btn.append(bar);
    el.append(btn);
  }
  $('pane').append(el);
  $('caption').textContent =
    '21 rounds · CPU time includes copying · 32-bit keys · warm repeated inputs';
}
function results() {
  const q = $('find').value;
  const hits = q
    ? lens.search(q, 16)
    : ['sort_r_nearly_sorted', 'sort_r', 'sort', 'start_kernel', 'schedule', 'printk', 'matrix'].flatMap(
        (k) => lens.get(k).slice(0, 1),
      );
  $('hits').replaceChildren(...hits.map(track));
  if (!hits.length) $('hits').append(element('p', 'No matching source entry.'));
}

function runPrediction() {
  const out = $('forecast'),
    mode = $('pattern').value,
    n = Number($('size').value);
  out.replaceChildren();
  try {
    let arr;
    if (mode === 'custom') {
      const fields = $('keys')
        .value.trim()
        .split(/[\s,]+/);
      if (!fields.every((t) => /^\d+$/.test(t)))
        throw new Error('Enter unsigned integers separated by spaces or commas.');
      arr = fields.map(Number);
    } else {
      if (!Number.isInteger(n) || n < 32 || n > 4096)
        throw new Error('Choose an integer length from 32 to 4,096.');
      arr = Array.from({ length: n }, (_, i) => {
        if (mode === 'middle') return i === Math.floor(n / 2) ? 0 : i + 1;
        if (mode === 'reverse') return n - i;
        if (mode === 'random') {
          let x = i + 0x85ebca6b + n * 119;
          x = Math.imul(x ^ (x >>> 16), 0x7feb352d);
          x = Math.imul(x ^ (x >>> 15), 0x846ca68b);
          return (x ^ (x >>> 16)) >>> 0;
        }
        return i;
      });
      if (mode === 'two')
        for (const j of [Math.floor(n / 3), n - 3]) [arr[j], arr[j + 1]] = [arr[j + 1], arr[j]];
    }
    const r = forecast(arr, db.prior, db.forest);
    out.append(
      element('h2', 'Estimate for ' + number(arr.length) + ' keys'),
      metricStrip([
        ['Baseline', number(r.baseline)],
        ['Forecast', number(r.calls)],
        ['Ratio', pct(r.ratio)],
      ]),
      element(
        'p',
        'The 64 trees disagree by ' +
          fmt(100 * r.spread) +
          ' percentage points (standard deviation). This is a forecast, not a correctness test.',
      ),
    );
    const pattern = {
      middle: 'middle displaced',
      ordered: 'ordered',
      reverse: 'reversed',
      random: 'random',
    }[mode];
    const saved = db.guest.find(
      (k) => pattern === k.pattern && Number(k.n) === n && k.mode === 'ascending',
    );
    if (saved)
      out.append(
        element(
          'p',
          'The matched guest input used ' +
            number(saved.adaptive) +
            ' comparisons. The forecast differs by ' +
            fmt(Math.abs(r.ratio - Number(saved.adaptive) / r.baseline) * 100) +
            ' percentage points.',
        ),
      );
    out.append(
      element(
        'div',
        'Baseline simulated in JavaScript · Adaptive -Os model · No binary execution',
        'cite',
      ),
    );
    if (lens.id !== 'adaptive')
      out.append(action('Open the Adaptive source', () => choose('adaptive'), 'track'));
  } catch (e) {
    out.append(element('p', e.message));
  }
}
async function identify(file) {
  if (!file) return;
  const epoch = ++fileEpoch;
  setStatus('Computing the local SHA-256 digest…');
  try {
    if (file.size > 64 * 1024 * 1024)
      throw new Error('This file exceeds 64 MiB. All known lab artifacts fit below that size.');
    if (!globalThis.crypto?.subtle)
      throw new Error('This browser does not provide local SHA-256 for file pages.');
    const bytes = await file.arrayBuffer();
    const hash = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)), (v) =>
      v.toString(16).padStart(2, '0'),
    ).join('');
    if (epoch !== fileEpoch) return;
    const match = matchDigest(db, hash);
    if (!match)
      throw new Error(
        'No match for ' + hash.slice(0, 16) + '… No source has been assigned to that file.',
      );
    choose(match.id, match.kind);
    show('proof');
  } catch (e) {
    if (epoch === fileEpoch)
      setStatus(e.message + ' Still showing the ' + names[lens.id] + ' catalog entry.', true);
  }
}
async function init() {
  try {
    const buf = Uint8Array.from(atob($('bundle').textContent.trim()), (s) => s.charCodeAt(0));
    if (!window.DecompressionStream)
      throw new Error('Use an up-to-date browser with gzip decompression.');
    const stream = new Blob([buf]).stream().pipeThrough(new DecompressionStream('gzip'));
    db = await new Response(stream).json();
    $('bundle').remove();
    lens = new Lens(db);
    $('grid').hidden = false;
    $('build').replaceChildren(...Object.keys(db.builds).map((k) => new Option(names[k], k)));
    $('build').disabled = $('open').disabled = false;
    $('build').onchange = (e) => {
      fileEpoch++;
      choose(e.target.value);
    };
    $('askForm').onsubmit = (e) => {
      e.preventDefault();
      ask($('question').value);
      $('question').value = '';
    };
    $('prev').onclick = () => {
      if (cursor > 0) {
        cursor--;
        display();
      }
    };
    $('next').onclick = () => {
      if (cursor < log.length - 1) {
        cursor++;
        display();
      }
    };
    for (const k of ['src', 'diff', 'timing', 'proof']) $(k).onclick = () => show(k);
    for (const k of ['ask', 'find', 'try']) $(k + 'Tab').onclick = () => activate(k);
    $('find').oninput = results;
    $('open').onclick = () => $('file').click();
    $('file').onchange = (e) => {
      identify(e.target.files[0]);
      e.target.value = '';
    };
    document.addEventListener('dragover', (e) => {
      e.preventDefault();
      document.body.classList.add('dragging');
    });
    document.addEventListener('dragleave', (e) => {
      if (!e.relatedTarget) document.body.classList.remove('dragging');
    });
    document.addEventListener('drop', (e) => {
      e.preventDefault();
      document.body.classList.remove('dragging');
      identify(e.dataTransfer.files[0]);
    });
    $('save').onclick = async () => {
      const v = lens.variant;
      const source = view === 'src',
        entry = locationRow;
      const content = source ? db.fullText[entry.fid] : db.patches[v];
      if (!content) return;
      if (source && globalThis.crypto?.subtle) {
        const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(content));
        const hex = Array.from(new Uint8Array(digest), (n) => n.toString(16).padStart(2, '0')).join('');
        if (hex !== entry.hash) {
          setStatus('Source hash mismatch. Download cancelled.', true);
          return;
        }
      }
      const a = element('a');
      a.href = URL.createObjectURL(new Blob([content], { type: 'text/plain' }));
      a.download = source ? entry.path.split('/').pop() : v + '.patch';
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    };
    $('pattern').onchange = () => {
      const manual = $('pattern').value === 'custom';
      $('manual').hidden = !manual;
      $('size').disabled = manual;
      $('forecast').replaceChildren();
    };
    $('size').oninput = $('keys').oninput = () => $('forecast').replaceChildren();
    $('run').onclick = runPrediction;
    choose('targeted');
  } catch (e) {
    setStatus('Could not open the catalog. ' + e.message, true);
    console.error(e);
  }
}
init();
