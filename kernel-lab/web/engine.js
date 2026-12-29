// SPDX-License-Identifier: GPL-2.0-only
'use strict';
const names = {
  targeted: 'Opt-in',
  adaptive: 'Adaptive',
  adaptive_o2: 'Adaptive · O2',
  original: 'Original',
  ascending: 'Ascending',
  guarded: 'Midpoint guard',
  monotone: 'Two directions',
  control_o2: 'Original · O2',
  confirm_o2: 'Two directions · O2',
};
const number = (n) => Number(n).toLocaleString('en-US');
const fmt = (n, d = 2) => Number(n).toFixed(d);
const pct = (n, d = 1) => fmt(n * 100, d) + '%';
const label = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const helpers = {
  targeted: 'sort_r_nearly_sorted',
  original: 'sort_r',
  adaptive: 'sort_one_run',
  ascending: 'already_ordered',
  monotone: 'sort_monotone',
  guarded: 'sort_monotone',
};
const strategies = {
  targeted:
    'Existing calls to sort and sort_r keep the original heapsort. The new built-in functions sort_nearly_sorted and sort_r_nearly_sorted let a caller request the faster path when its inputs usually arrive in order or with one displaced key.',
  original:
    'This build runs the original bottom-up heapsort. Its only additions are the shared test harness and build configuration.',
  ascending:
    'A left-to-right check returns early when every adjacent pair is ordered. The first inversion sends the original array to heapsort.',
  monotone:
    'The endpoints suggest a direction. A tail check and a full scan verify it before the code leaves the array alone or reverses it. Any failed check sends the untouched array to heapsort.',
  guarded:
    'An extra check at the midpoint can reject some long, almost-ordered runs early. Only a complete scan can accept a run or reverse it.',
  adaptive:
    'The helper estimates direction from two interior keys and looks for the first inversion. It tests whether skipping one neighbor leaves the other keys in order. If so, it inserts that key and reverses a descending run when needed. Otherwise heapsort receives the untouched input.',
};
const patternAliases = [
  [/late pair|late (?:swap|inversion)/, 'late pair'],
  [/middle|displaced|misplaced/, 'middle displaced'],
  [/random block|blocks/, 'random blocks'],
  [/eight|8 keys|buckets/, 'eight keys'],
  [/ties|group/, 'ordered ties'],
  [/equal|constant/, 'constant'],
  [/random|uniform/, 'random'],
  [/reverse|descending/, 'reversed'],
  [/ordered|sorted|ascending/, 'ordered'],
];
function matchDigest(data, hex) {
  for (const [id, b] of Object.entries(data.builds))
    for (const [kind, hash] of Object.entries(b.binary)) if (hash === hex) return { id, kind };
  return null;
}
class Lens {
  constructor(data, id = 'targeted') {
    this.data = data;
    this.select(id);
  }
  select(id) {
    if (!Object.hasOwn(this.data.builds, id)) throw new Error('Unknown build');
    this.id = id;
    this.meta = this.data.builds[id];
    this.variant = this.meta.variant;
    this.last = { symbol: helpers[this.variant], n: 4096, pattern: 'ordered', kind: 'change' };
    this.index = new Map();
    for (const j of new Set(this.meta.entries)) {
      const r = this.data.records[j],
        k = r[0].toLowerCase();
      if (!this.index.has(k)) this.index.set(k, []);
      this.index.get(k).push(j);
    }
  }
  item(j) {
    const [name, f, line, dwarf, first, snippet, kind, bytes] = this.data.records[j];
    const [path, hash] = this.data.files[f];
    return { j, fid: f, name, path, line, dwarf, first, snippet, kind, bytes, hash };
  }
  get(name) {
    const hits = (this.index.get(name.toLowerCase()) || []).map((j) => this.item(j));
    return hits.sort((a, b) => Number(b.path === 'lib/sort.c') - Number(a.path === 'lib/sort.c'));
  }
  search(raw, max = 8) {
    const q = raw.trim().toLowerCase();
    if (!q) return [];
    const exact = this.get(q);
    if (exact.length) return exact.slice(0, max);
    const tokens = q.match(/[a-z0-9_]+/g) || [];
    const stop = new Set(
      'what why how locate find the in of this which linux kernel find line is does do where a an show give from for source path me about with and my explain function code file name please you know tell on get can could would to'.split(
        ' ',
      ),
    );
    const terms = tokens.filter((t) => t.length > 1 && !stop.has(t));
    if (!terms.length) return [];
    const scored = [];
    for (const j of new Set(this.meta.entries)) {
      const [name, f, , , , snippet] = this.data.records[j],
        k = name.toLowerCase(),
        path = this.data.files[f][0];
      let score = 0;
      for (const t of terms) {
        if (k === t) score += 50;
        else if (k.startsWith(t)) score += 16;
        else if (k.includes(t)) score += 9;
        else if (path.includes(t)) score += 5;
        else if (snippet.toLowerCase().includes(t)) score += 1;
      }
      if (score >= Math.max(5, terms.length * 2)) scored.push([score, j]);
    }
    scored.sort((a, b) => b[0] - a[0] || a[1] - b[1]);
    return scored.slice(0, max).map((r) => this.item(r[1]));
  }
  answer(question) {
    const q = question
      .trim()
      .toLowerCase()
      .replace(/[,](?=\d{3}\b)/g, '');
    const d = this.data,
      b = this.meta,
      v = this.variant,
      helper = helpers[v],
      s = this.last;
    const done = (kind, title, lines, ref, opts = {}) => {
      s.kind = kind;
      if (opts.sources?.length) s.symbol = opts.sources[0].name;
      return { kind, title, lines, ref, ...opts };
    };
    const sources = this.get(helper);
    const miss = () =>
      done(
        'unknown',
        'I could not match that question',
        [
          'Try a compiled function name, a test pattern, a build change or a numbered audit case. This local tool retrieves recorded source and measurements. It cannot infer undocumented intent.',
        ],
        'Local catalog · Linux ' + d.linux,
      );
    const routeId = q.match(/\b(?:route|routing)\s*(?:case\s*)?#?(\d+)\b/);
    if (routeId) {
      const index = Number(routeId[1]),
        row = d.routeCases[index];
      if (!row)
        return done(
          'unknown',
          'No such routing case',
          ['Routing IDs range from 0 through 8,284.'],
          'results/routing.csv',
        );
      const [type, n, choice, base, hinted, used] = row;
      const rule = d.rules[type];
      return done(
        'route',
        'Route ' + index + ' · ' + type,
        [
          'For this ' +
            number(n) +
            '-key array the offline rule chose the ' +
            (choice === 'hint' ? 'opt-in' : 'ordinary') +
            ' entry. It required ' +
            number(used) +
            ' comparisons.',
          rule
            ? 'For the ' +
              type +
              ' family, ' +
              rule.support +
              ' earlier arrays yielded a predicted mean of ' +
              pct(rule.mean_ratio) +
              ' of baseline.'
            : 'This family had no design examples, so the ordinary entry was used.',
          'Both entries were run separately for verification. The rule selected the entry before either result was available.',
        ],
        'results/routing.csv · results/policy.json',
        {
          metrics: [
            ['Ordinary', number(base)],
            ['Opt-in', number(hinted)],
            ['Chosen', number(used)],
          ],
          next: ['How do you choose?', 'What regressed?'],
        },
      );
    }
    if (/archive|file sizes|directories|file size/.test(q)) {
      const a = d.archiveCheck;
      return done(
        'archive',
        'File sizes from the Linux archive',
        [
          'The experiment grouped the sizes of regular files by parent directory in archive order. ' +
            number(a.eligible) +
            ' groups of 32 to 4,096 files qualified. This tests data drawn from Linux sources outside the synthetic generator.',
          'The ordinary entry made ' +
            number(a.baseline) +
            ' comparisons. The shortcut needed ' +
            number(a.adaptive) +
            ' (+' +
            pct(a.adaptive / a.baseline - 1, 2) +
            '). It cost more for every eligible group. The model’s mean error here was ' +
            fmt(a.mean_error_pp) +
            ' percentage points.',
          'This is a data replay. Filesystem and boot performance were not timed.',
        ],
        'results/archive.csv · tools/archive_workload.py',
        { next: ['How do you choose?', 'Was boot faster?'] },
      );
    }
    if (
      /routing|policy|how (?:do|did|should) (?:you|we|i) choose|opt.?in rule|workload family|when (?:should|to|do)|which workloads|which inputs|when is it useful/.test(
        q,
      )
    ) {
      const a = d.routing,
        r = a.routed;
      return done(
        'route',
        'When to opt in',
        [
          'Use a known, representative workload history. For this study the rule required 32 prior examples, a predicted mean below 90% of the ordinary cost and a 95th percentile at or below 105%. Unknown families used the original sort.',
          'Six generated families qualified — ' +
            a.selected.join(', ') +
            '. The selection was fixed before running a third set of ' +
            number(r.arrays) +
            ' distinct arrays. The choice used the known generator family, with no runtime predictor inside Linux.',
          'The rule cut total comparisons by ' +
            pct(1 - r.total / r.ordinary, 2) +
            '. Always opting in saved ' +
            pct(1 - a.always.total / a.always.ordinary, 2) +
            ' in total but increased work on ' +
            number(a.always.regressed) +
            ' arrays. Real callers may have mixed or changing inputs.',
        ],
        'results/routing.csv · results/policy.json',
        {
          metrics: [
            ['Fewer calls', number(r.improved)],
            ['Unchanged', number(r.unchanged)],
            ['More calls', number(r.regressed)],
          ],
          next: ['Route 0', 'What about file sizes?', 'Route 8050'],
        },
      );
    }
    const sample = q.match(/\b(audit|fresh|sample|case|query)\s*(?:case\s*)?#?(\d+)\b/);
    if (sample) {
      const id = Number(sample[2]),
        fresh = q.includes('fresh'),
        r = (fresh ? d.freshRows : d.auditRows)[id];
      if (!r)
        return done(
          'unknown',
          'No matching case',
          ['The first run uses IDs 0 to 9,999. The fresh run uses IDs 0 to 8,284.'],
          'results/',
        );
      const [family, n, base, got, pred, spread, donor, w, seed, split] = r;
      const dr = d.auditRows[donor];
      return done(
        'case',
        (fresh ? 'Fresh ' : 'Audit ') + id + ' · ' + family,
        [
          'Adaptive · ' +
            number(n) +
            ' keys · ' +
            split +
            ' · generator seed ' +
            seed +
            '. The original object made ' +
            number(base) +
            ' comparisons. The revised object made ' +
            number(got) +
            '.',
          'The ' +
            (fresh ? 'refined' : 'first') +
            ' forest forecast ' +
            pct(pred, 2) +
            ' of baseline. The measured ratio was ' +
            pct(got / base, 2) +
            ', an error of ' +
            fmt(100 * Math.abs(pred - got / base)) +
            ' percentage points.',
          'Measured example ' +
            donor +
            ' (' +
            dr[0] +
            ', ' +
            number(dr[1]) +
            ' keys) supplied the largest weight at ' +
            pct(w) +
            '. Tree spread was ' +
            fmt(spread * 100) +
            ' points. Weights describe model influence, not correctness.',
        ],
        'results/' +
          (fresh ? 'fresh' : 'audit') +
          '.csv · models/A' +
          (fresh ? '_refined' : '') +
          '.npz',
        {
          donor,
          metrics: [
            ['Baseline', number(base)],
            ['Prediction', number(Math.round(base * pred))],
            ['Measured', number(got)],
          ],
        },
      );
    }
    if (/install|production|daily driver|safe to|boot it|deploy|release ready/.test(q)) {
      return done(
        'checks',
        'Use this image in the test guest only',
        [
          'These minimal x86-64 images run KUnit in QEMU. They have no root filesystem and omit many features expected by a workstation or production server. The experiment makes no changes to the host.',
          'To repeat the guest checks, use the packaged boot script with QEMU and qboot.rom. Review the source patch and measure your real workload separately before considering any wider use.',
        ],
        'tools/boot.sh · config/x86_64.config',
      );
    }
    if (/\bboot\b|startup|real workload|real.world|before kunit|during init/.test(q)) {
      const a = d.profiles.adaptive,
        o = d.profiles.original;
      const equal =
        a.length === 3 &&
        o.length === 3 &&
        [...a, ...o].every((item) => JSON.stringify(item) === JSON.stringify(a[0]));
      const lines = equal
        ? [
            'Before the tests began, all six diagnostic boots produced the same counts. Each recorded ' +
              a[0].arrays +
              ' nontrivial sorts over ' +
              a[0].keys +
              ' keys, ' +
              number(a[0].comparisons) +
              ' comparator calls and ' +
              number(a[0].swaps) +
              ' exchanges.',
            'The adaptive path was eligible for ' +
              a[0].eligible +
              ' of these arrays and completed ' +
              a[0].accepted +
              '. No boot acceleration was established. These counts are specific to this minimal guest.',
          ]
        : [
            'No uniform paired boot result is recorded for this run. Check the individual diagnostic logs. No boot-time speedup was established.',
          ];
      return done('boot', 'What happened before KUnit', lines, 'logs/profile/ · tools/boot_profile.py', {
        next: ['How fast on ordered keys?', 'What regressed?'],
      });
    }
    if (/which (?:build|candidate|version)|select(?:ed|ion)|why adaptive|why monotone|winner/.test(q)) {
      return done(
        'selection',
        'From broad checks to an opt-in call',
        [
          'First, the two-direction shortcut had the lowest training score. On 280 held-out cases the midpoint guard actually averaged fewer calls. A late inversion still cost a full scan in the first selection.',
          'That observation motivated a separate Adaptive revision. It handles a single displaced key when the rest of the run checks out. The fresh audit used the Adaptive -Os build. This revision was designed after inspecting the first results.',
          'The archive replay exposed extra comparisons on every eligible file-size array. The final build keeps ordinary calls unchanged and adds explicit opt-in functions.',
        ],
        'models/selection.json · results/summary.json · tools/revise.py',
        { next: ['What changed in sort_r?', 'What regressed?'] },
      );
    }
    if (/build id|sha[- ]?256|catalog|binary|image|fingerprint|coverage|provenance|version/.test(q)) {
      return done(
        'binary',
        names[this.id] + ' · Linux ' + d.linux,
        [
          'This x86-64 test build uses ' +
            b.profile +
            ' for lib/sort.o. The boot payload and the linked debug ELF have matching build IDs and .text bytes. The wrapper calls were also verified after linking.',
          number(b.mapped) +
            ' of ' +
            number(b.scanned) +
            ' named text entries resolved to source lines. Entry positions come from DWARF and may point into an inline function. Lookups use this build only.',
          'Build ID ' + b.buildID,
        ],
        'catalog/builds.json · config/x86_64.config',
        { columns: ['Artifact', 'SHA-256'], rows: Object.entries(b.binary) },
      );
    }
    if (/worst (?:prediction|miss)|misclass|wrong|uncertain|confidence|mistake|largest miss/.test(q)) {
      return done(
        'miss',
        'Where the model was wrong',
        [
          'In the first audit, case 3353 looked like one moved key. The model predicted 23.71% of the original work. A shifted block actually took 114.34%.',
          'The revised model compares keys two and three places apart. Its largest fresh error was ' +
            fmt(d.fresh.largest_miss.error_pp) +
            ' percentage points on case 7302. Tree agreement is not a calibrated probability.',
        ],
        'results/audit.json · results/fresh.json',
        { next: ['Audit 3353', 'Fresh 7302'] },
      );
    }
    if (/model|learn|evidence|accuracy|train|transfer|matrix a\b|active learning|forecast/.test(q)) {
      const o = d.fresh.overall;
      return done(
        'learn',
        'What the model learned',
        [
          'The first decision trees used guest measurements to select the two-direction shortcut. A late inversion prompted the new adaptive source revision. The learner stays outside the kernel.',
          'For the adaptive build, a committee chose 128 measurements from a pool of 1,715 arrays. All 10,000 original-object counts were available. The frozen forest averaged ' +
            fmt(d.audit.mae_pp) +
            ' points of error on 8,285 withheld cases. Twenty random samples had median error ' +
            fmt(d.audit.random_median_pp) +
            '.',
          'After reviewing errors, we added two-step and three-step order features and changed the forest. On a separate set of 8,285 arrays the same 128 labels yielded ' +
            fmt(o.refined.mae_pp) +
            ' points of error. The quantity is the percent of original comparison calls, not elapsed time.',
        ],
        'models/refined.json · results/fresh.json',
        {
          metrics: [
            ['First forest', fmt(o.first.mae_pp) + ' pp'],
            ['Revised', fmt(o.refined.mae_pp) + ' pp'],
            ['95th error', fmt(o.refined.p95_pp) + ' pp'],
          ],
          next: ['Where was it wrong?', 'Fresh 7302'],
        },
      );
    }
    if (/regress|slowdown|slower|overhead|trade.?off|worst|drawback|risk/.test(q)) {
      if (v === 'targeted')
        return done(
          'cost',
          'The cost of an incorrect hint',
          [
            'Giving the hint to every case increased comparisons on ' +
              number(d.routing.always.regressed) +
              ' of ' +
              number(d.routing.always.arrays) +
              ' new arrays. A late second inversion can force heapsort after most of a scan.',
            'The separate ordinary entry kept the upstream counts. Both interfaces together use ' +
              number(b.codeBytes) +
              ' bytes of machine code, ' +
              number(b.codeBytes - d.builds.original.codeBytes) +
              ' more than the original sort object.',
            'Use the ordinary function when the workload is unknown. Even the study’s zero-regression result with family labels is limited to those generated arrays.',
          ],
          'results/routing.json · catalog/builds.json',
          { sources, next: ['How do you choose?', 'What about file sizes?'] },
        );
      const g = d.fresh.overall.refined,
        w = d.fresh.worst;
      if (v !== 'adaptive')
        return done(
          'cost',
          names[this.id] + ' · comparison cost',
          [
            v === 'original'
              ? 'This is an unmodified sort baseline.'
              : 'Across 280 first-round test cases, ' +
                d.stage.variants[v].test_worse +
                ' needed more comparisons. The worst overhead was ' +
                pct(d.stage.variants[v].max_test_ratio - 1) +
                '.',
            'Select Adaptive for the two additional runs and the recorded worst case.',
          ],
          'results/summary.json',
          { sources },
        );
      return done(
        'cost',
        'Where the shortcut costs more',
        [
          'In the fresh adaptive -Os run, ' +
            number(g.worse) +
            ' of ' +
            number(g.total) +
            ' arrays needed more comparisons. Large savings on ' +
            number(g.better) +
            ' arrays reduced the mean per-array ratio by ' +
            pct(1 - g.mean_ratio) +
            '.',
          'Case ' +
            w.id +
            ' had a disordered tail. It took ' +
            w.adaptive +
            ' comparisons instead of ' +
            w.original +
            ' (+' +
            pct(w.ratio - 1) +
            '). A late second break can waste most of the scan before heapsort.',
          'The ' +
            b.profile +
            ' sort object grew from ' +
            d.builds[this.id.endsWith('_o2') ? 'control_o2' : 'original'].codeBytes +
            ' to ' +
            number(b.codeBytes) +
            ' bytes of .text. No production or kernel-wide speedup was measured.',
        ],
        'results/fresh.csv · catalog/builds.json',
        { sources, next: ['Fresh 3248', 'How fast on random keys?'] },
      );
    }
    if (
      /kunit|passed|correctness|checksum|test suite|validation|invariant|oracle|verify|qemu|tested|\btests?\b/.test(
        q,
      ) &&
      !q.includes('source')
    ) {
      return done(
        'checks',
        'How the results were checked',
        [
          'All nine test kernels booted with networking disabled. Each ran lib_sort and sort_evidence. The final guest also ran sort_hint_evidence. Each matrix covers 1,776 sorts plus extra odd-width cases.',
          'The harness checks order, unique IDs, exact key-to-ID pairs, both comparator directions, custom swaps and guard bytes. Counts match for all 880 small-array or custom-swap controls per build.',
          (v === 'targeted'
            ? 'The final native comparison covered 14,674 arrays for each of three entries. Both new-build paths passed 135,378 further record checks'
            : d.correctness) +
            '. The native harness links the lab objects with only their public symbols renamed. This is a functional test, not a release certification.',
        ],
        'logs/' +
          this.id +
          '.txt · src/sort_lab.c · results/' +
          (v === 'targeted' ? 'target/' : '') +
          'correctness.txt',
        { sources: this.get('matrix').filter((x) => x.path === 'lib/sort_lab.c') },
      );
    }
    const match = patternAliases.find(([re]) => re.test(q));
    const speedAsk = /speed|fast|slower|quicker|bench|latency|performance|timing/.test(q);
    if (
      speedAsk &&
      !match &&
      !/sort|objects?|keys?|arrays?|compar/.test(q) &&
      /linux|system|machine|kernel|boot|application|schedule|overall|desktop/.test(q)
    ) {
      return done(
        'scope',
        'Only sorting was timed',
        [
          'There is no measurement of overall kernel, boot or application speed. The experiment timed isolated lib/sort.o functions on this CPU and counted comparator calls in the kernel guest.',
        ],
        'tools/native.c · src/sort_lab.c',
        { next: ['How fast on ordered keys?', 'What regressed?'] },
      );
    }
    const count = q.match(/\b([0-9]{1,6})\b/);
    if (
      /speed|fast|\btime\b|latency|bench|performance|comparisons|counts|calls|timing|how much|how many/.test(
        q,
      ) ||
      (match && !/source|code|patch|change/.test(q)) ||
      (s.kind === 'perf' && count && !q.includes(':'))
    ) {
      let n = count ? Number(count[1]) : s.n,
        pattern = match ? match[1] : s.pattern;
      s.n = n;
      s.pattern = pattern;
      const item = d.timings.find((t) => t.build === this.id && t.n === n && t.pattern === pattern);
      const guest = d.guest.find(
        (r) => r.mode === 'ascending' && Number(r.n) === n && r.pattern === pattern,
      );
      const base = this.id.endsWith('_o2') ? 'control_o2' : 'original';
      const lines = [],
        metrics = [];
      if (v === 'targeted')
        lines.push(
          'These measurements compare the explicit opt-in function against the original Linux sort. Existing callers continue to use the ordinary function.',
        );
      if (guest) {
        const before = Number(guest[base]),
          after = Number(guest[this.id]);
        lines.push(
          'The guest recorded ' +
            number(after) +
            ' comparator calls for ' +
            names[this.id] +
            ' and ' +
            number(before) +
            ' for ' +
            names[base] +
            '. These counts use 8-byte records and an ascending comparator.',
        );
        metrics.push(['Baseline calls', number(before)], ['Selected calls', number(after)]);
      }
      if (item) {
        lines.push(
          'Across 21 paired rounds the median speed ratio was ' +
            fmt(item.speedup) +
            '×. The middle half spanned ' +
            fmt(item.q1) +
            '× to ' +
            fmt(item.q3) +
            '×. The selected object won ' +
            item.wins +
            ' rounds.',
        );
        lines.push(
          'Native median times were ' +
            number(Math.round(item.base_ns)) +
            ' ns for the baseline and ' +
            number(Math.round(item.new_ns)) +
            ' ns for the selected object. Each run copies and sorts the same warm array of 32-bit keys. Ratios use paired rounds.',
        );
        const replicate = d.replicate.find(
          (t) => t.build === this.id && t.n === n && t.pattern === pattern,
        );
        if (replicate)
          lines.push(
            'A clean rebuild gave ' +
              fmt(replicate.speedup) +
              '× on the same input. Small changes around 1× can reflect timing variation.',
          );
        metrics.unshift(['Speed ratio', fmt(item.speedup) + '×']);
      } else if (v === 'original') {
        const ref = d.timings.find((t) => t.baseline === this.id && t.n === n && t.pattern === pattern);
        if (ref)
          lines.push(
            'The baseline median native time was ' +
              number(Math.round(ref.base_ns)) +
              ' ns per copy and sort.',
          );
      } else
        lines.push(
          'There is no native timing for this combination. The benchmark covers 32, 256 and 4,096 keys for nine patterns.',
        );
      if (!guest && !item) lines.push('No matching in-guest count was recorded.');
      return done(
        'perf',
        label(pattern) + ' · ' + number(n) + ' keys',
        lines,
        v === 'targeted'
          ? 'results/target/timings.csv · logs/targeted.txt'
          : 'results/timings.csv · results/guests.csv',
        { metrics, item, next: ['What about random keys?', 'What regressed?'] },
      );
    }
    const tokens = (q.match(/[a-z_][\w.]*/g) || []).map((t) => t.replace(/[.]$/, ''));
    const token =
      tokens.find((t) => t.includes('_') && this.index.has(t)) ||
      tokens.find(
        (t) =>
          this.index.has(t) &&
          ![
            'in',
            'do',
            'show',
            'dump',
            'file',
            'find',
            'read',
            'ask',
            'source',
            'test',
            'the',
            'main',
            'run',
            'size',
            'time',
            'list',
            'print',
            'change',
            'start',
          ].includes(t),
      );
    const known = token || (this.index.has(q) && q);
    if (
      /chang|diff|patch|improv|shortcut|optim|how does (?:the )?sort|why (?:is|use)|how (?:does|did) it work/.test(
        q,
      ) &&
      (!known || [helper, 'sort', 'sort_r', 'out_of_order'].includes(known))
    ) {
      return done(
        'change',
        v === 'targeted'
          ? 'A fast path callers can choose'
          : v === 'original'
            ? 'Original Linux heapsort'
            : 'What changed in sort_r',
        [
          strategies[v],
          v === 'original'
            ? 'Select a candidate build to compare the source.'
            : 'Only arrays of at least 32 records using the default swap enter this check. Smaller arrays and custom swaps retain the original path. The implementation uses constant extra space.',
          v === 'targeted'
            ? 'In the guest, sorting 4,096 ordered records took 4,096 comparisons instead of 50,989. Mixed inputs can cost more. No overall kernel speedup was measured.'
            : 'The lab tested generic sorting on Linux ' +
              d.linux +
              '. Effects on application speed and overall system speed are unmeasured.',
        ],
        'lib/sort.c · ' + (v === 'original' ? 'upstream source' : 'patches/' + v + '.patch'),
        {
          sources,
          patch: d.patches[v],
          next:
            v === 'targeted'
              ? ['What did it learn?', 'Show source for sort_one_run', 'Was boot faster?']
              : ['Show source for ' + helper, 'Was boot faster?'],
        },
      );
    }
    const name =
      known ||
      (/^(show (?:the )?)?(source|code|it|that function|where is it)\??$/.test(q) ? s.symbol : null);
    const hits = name ? this.get(name) : this.search(q);
    if (!hits.length) return miss();
    const r = hits[0],
      lines = [];
    if (name) {
      lines.push(
        r.name +
          ' maps to ' +
          r.path +
          ':' +
          r.line +
          ' in ' +
          names[this.id] +
          '. ' +
          (r.kind === 'inline'
            ? 'DWARF records this helper inside ' +
              b.inlineParent +
              '. It has no separate indexed entry.'
            : 'The line is the debug location of the linked entry, which may follow the declaration.'),
      );
      if (r.dwarf)
        lines.push(
          'The debug entry names ' +
            r.dwarf +
            '. Inlining and shared entry points can change the displayed name.',
        );
      if (r.name === helper || r.name === 'sort_r') lines.push(strategies[v]);
      if (v === 'targeted' && r.name === 'sort_one_run') lines.push(strategies.adaptive);
      if (r.name === 'sort')
        lines.push('The sort wrapper packages the callback arguments and forwards work to sort_r.');
      if (hits.length > 1)
        lines.push(
          number(hits.length) + ' entries share this name. Check the file before relying on a match.',
        );
    } else
      lines.push(
        'These are text matches in the selected build. Choose an entry to see the recorded location. The index cannot establish a behavior from a name alone.',
      );
    return done(
      'source',
      name ? r.name : 'Matching source entries',
      lines,
      'catalog/index.json.gz · DWARF 4',
      { sources: hits.slice(0, 10), next: ['Show the patch', 'How was it tested?'] },
    );
  }
}
if (typeof module !== 'undefined') module.exports = { Lens, matchDigest, names };
