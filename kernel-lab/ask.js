#!/usr/bin/env node
// SPDX-License-Identifier: GPL-2.0-only
// No node modules or network access are required.
'use strict';
const fs = require('node:fs'),
  path = require('node:path'),
  crypto = require('node:crypto');
const { gunzipSync } = require('node:zlib');
const { createInterface } = require('node:readline');
const { Lens, matchDigest, names } = require('./web/engine.js');
const { forecast } = require('./web/model.js');
const args = process.argv.slice(2);
const take = (k) => {
  const i = args.indexOf(k);
  if (i < 0) return null;
  if (!args[i + 1] || args[i + 1].startsWith('--')) throw new Error('Expected a value for ' + k);
  return args.splice(i, 2)[1];
};
const flag = (k) => {
  const i = args.indexOf(k);
  if (i < 0) return false;
  args.splice(i, 1);
  return true;
};
const help =
  'Usage\n  node ask.js [--build targeted] [--binary bin/targeted/bzImage] ["question"]\n' +
  '  node ask.js --binary bin/targeted/bzImage --extract sort_r_nearly_sorted --out my-sort.c\n' +
  '  node ask.js --keys keys.json\n  node ask.js --builds\n  node ask.js --json "Fresh 7302"\n' +
  'Without a question, enter one per line. Use /quit to exit. Binary matching is local and digest-based.';
function main() {
  if (flag('--help')) {
    console.log(help);
    return;
  }
  if (flag('--builds')) {
    console.log(Object.keys(names).join('\n'));
    return;
  }
  const d = JSON.parse(gunzipSync(fs.readFileSync(path.join(__dirname, 'catalog/lens.json.gz'))));
  const file = take('--binary'),
    build = take('--build'),
    symbol = take('--extract'),
    destination = take('--out'),
    keys = take('--keys'),
    json = flag('--json');
  if (args.some((v) => v.startsWith('--'))) throw new Error('Unknown option. Use --help.');
  let selected = build || 'targeted',
    verified;
  if (file) {
    const stat = fs.statSync(file);
    if (!stat.isFile() || stat.size > 67108864)
      throw new Error('Expected a regular lab artifact under 64 MiB.');
    const hash = crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
    verified = matchDigest(d, hash);
    if (!verified) throw new Error('Unknown SHA-256. No source mapping was assigned.');
    if (build && verified.id !== build) throw new Error('Digest and requested build disagree.');
    selected = verified.id;
  }
  const lens = new Lens(d, selected);
  if (symbol || destination) {
    if (!symbol || !destination || keys) throw new Error('Use --extract SYMBOL --out NEWFILE.');
    const entries = lens.get(symbol);
    if (entries.length === 0) throw new Error('No matching symbol in this build.');
    if (new Set(entries.map((r) => r.fid)).size !== 1)
      throw new Error('This symbol resolves to several files. Choose an entry in the explorer.');
    const entry = entries[0];
    if (verified?.kind === 'sort.o' && entry.path !== 'lib/sort.c')
      throw new Error('Use a kernel image for other source files.');
    const content = d.fullText[entry.fid];
    if (crypto.createHash('sha256').update(content).digest('hex') !== entry.hash)
      throw new Error('Source hash mismatch.');
    fs.writeFileSync(destination, content, { flag: 'wx' });
    console.log(
      JSON.stringify(
        {
          build: selected,
          artifact: verified?.kind || 'catalog',
          file: entry.path,
          line: entry.line,
          sha256: entry.hash,
          out: destination,
        },
        null,
        2,
      ),
    );
    return;
  }
  if (keys) {
    if (
      (verified && !['adaptive', 'targeted'].includes(verified.id)) ||
      (build && !['adaptive', 'targeted'].includes(build))
    )
      throw new Error(
        'The forecasting model estimates the adaptive check at -Os, including its opt-in use.',
      );
    if (fs.statSync(keys).size > 131072) throw new Error('Use a JSON array under 128 KiB.');
    const arr = JSON.parse(fs.readFileSync(keys, 'utf8'));
    if (!Array.isArray(arr)) throw new Error('Expected a JSON array of unsigned keys.');
    const answer = forecast(arr, d.prior, d.forest);
    console.log(
      JSON.stringify(
        {
          build: 'adaptive',
          n: arr.length,
          baselineSimulated: answer.baseline,
          predictedRatio: answer.ratio,
          predictedCalls: answer.calls,
          treeSpread: answer.spread,
        },
        null,
        2,
      ),
    );
    return;
  }
  if (!json)
    console.log(
      names[selected] +
        ' · Linux ' +
        d.linux +
        ' · ' +
        (verified ? verified.kind + ' SHA-256 matched' : 'catalog entry'),
    );
  const ask = (q) => {
    if (!q.trim()) return;
    const result = lens.answer(q);
    if (json) {
      console.log(JSON.stringify({ build: selected, verified: verified || null, ...result }));
      return;
    }
    console.log('\n' + result.title + '\n' + result.lines.join('\n\n'));
    if (result.rows) console.log(result.rows.map((r) => r.join('  ')).join('\n'));
    if (result.patch && /patch|diff/i.test(q)) console.log(result.patch);
    if (result.sources?.length) {
      for (const r of result.sources.slice(0, 5))
        console.log('  ' + r.name + ' · ' + r.path + ':' + r.line + ' (' + r.kind + ')');
      if (/source|code|^show |^where |^locate /i.test(q) && !/diff|patch/i.test(q)) {
        const r = result.sources[0];
        console.log(
          r.snippet
            .split('\n')
            .map(
              (s, i) =>
                (i + r.first === r.line ? '> ' : '  ') + String(i + r.first).padStart(5) + '  ' + s,
            )
            .join('\n'),
        );
      }
    }
    console.log('\n' + result.ref + '\n');
  };
  if (args.length) {
    ask(args.join(' '));
    return;
  }
  const rl = createInterface({
    input: process.stdin,
    output: process.stdout,
    terminal: Boolean(process.stdin.isTTY),
  });
  rl.setPrompt('kernel> ');
  if (process.stdin.isTTY) rl.prompt();
  rl.on('line', (q) => {
    if (q.trim() === '/quit') {
      rl.close();
      return;
    }
    ask(q);
    if (process.stdin.isTTY) rl.prompt();
  });
}
try {
  main();
} catch (e) {
  console.error(e.message);
  process.exitCode = 2;
}
