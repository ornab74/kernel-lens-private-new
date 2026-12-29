// SPDX-License-Identifier: GPL-2.0-only
// Translated from Linux 6.12.123 lib/sort.c for unsigned keys and the default swap.
// This counts comparator calls. The browser never loads or runs machine code.
'use strict';
function baselineCalls(input) {
  const a = Array.from(input);
  let n = a.length,
    root = Math.floor(n / 2),
    shift = 0,
    calls = 0;
  if (!root) return 0;
  const compare = (i, j) => {
    calls++;
    return a[i] - a[j];
  };
  const swap = (i, j) => {
    const v = a[i];
    a[i] = a[j];
    a[j] = v;
  };
  const parent = (i) => Math.floor((i - 1) / 2);
  while (true) {
    if (root) root -= 1 << shift;
    else if (n > 3) {
      swap(0, --n);
      shift = Number(compare(1, 2) <= 0);
      root = 1 + shift;
      swap(root, --n);
    } else break;
    let b = root,
      c = 2 * b + 1;
    while (c + 1 < n) {
      b = compare(c, c + 1) > 0 ? c : c + 1;
      c = 2 * b + 1;
    }
    if (c + 1 === n) b = c;
    while (b !== root && compare(root, b) >= 0) b = parent(b);
    c = b;
    while (b !== root) {
      b = parent(b);
      swap(b, c);
    }
  }
  swap(0, --n);
  if (n === 2 && compare(0, 1) > 0) swap(0, 1);
  return calls;
}
function treeValue(node, x) {
  while (Array.isArray(node)) node = node[Math.fround(x[node[0]]) <= node[1] ? 2 : 3];
  return node;
}
function describeInput(v, models) {
  const n = v.length;
  if (n < 32 || n > 4096 || !v.every((k) => Number.isInteger(k) && k >= 0 && k <= 4294967295))
    throw new Error('Use 32 to 4,096 unsigned 32-bit integer keys.');
  const baseline = baselineCalls(v);
  const unique = Array.from(new Set(v)).sort((a, b) => a - b);
  const rank = new Map(unique.map((v, i) => [v, i]));
  let rises = 0,
    falls = 0,
    firstRise = n,
    firstFall = n,
    lastRise = n,
    lastFall = n;
  let maxGap = 0,
    maxGap2 = 0;
  const steps = [];
  for (let i = 1; i < n; i++) {
    const delta = v[i] - v[i - 1];
    if (delta > 0) {
      rises++;
      firstRise = Math.min(firstRise, i);
      lastRise = i;
    }
    if (delta < 0) {
      falls++;
      firstFall = Math.min(firstFall, i);
      lastFall = i;
    }
    steps.push(Math.abs(rank.get(v[i]) - rank.get(v[i - 1])));
    maxGap = Math.max(maxGap, Math.abs(delta));
    if (i >= 2) maxGap2 = Math.max(maxGap2, Math.abs(v[i] - v[i - 2]));
  }
  const features = [
    Math.log2(n),
    baseline / n,
    rises,
    falls,
    (n - 1 - rises - falls) / (n - 1),
    Math.sign(v[n - 1] - v[0]),
    Math.sign(v[1] - v[0]),
    Math.sign(v[n - 1] - v[n - 2]),
    firstRise / n,
    firstFall / n,
  ];
  const old = ['ascending', 'monotone', 'guarded'].map((k) => treeValue(models[k], features));
  const rev = falls > rises,
    low = rev ? rises : falls,
    first = rev ? firstRise : firstFall,
    last = rev ? lastRise : lastFall;
  steps.sort((a, b) => a - b);
  const median = (steps[Math.floor((n - 2) / 2)] + steps[Math.floor((n - 1) / 2)]) / 2;
  const lag = [0, 0, 0];
  for (let k = 1; k <= 3; k++)
    for (let i = k; i < n; i++) if (rev ? v[i - k] < v[i] : v[i - k] > v[i]) lag[k - 1]++;
  const span = Math.max(1, unique[unique.length - 1] - unique[0]);
  features.push(
    low,
    Math.max(rises, falls),
    low / n,
    first / n,
    last / n,
    (last - first) / n,
    unique.length / n,
    median / n,
    steps[steps.length - 1] / n,
    ...old,
    ...lag.map((k) => Math.min(k, 3)),
    lag[1] / n,
    lag[2] / n,
    maxGap / span,
    maxGap2 / span,
  );
  return { features, baseline };
}
function forecast(v, models, forest) {
  const { features, baseline } = describeInput(v, models);
  if (features.length !== forest.features.length) throw new Error('Wrong model schema.');
  const outputs = forest.trees.map((tree) => treeValue(tree, features));
  const mean = (arr) => arr.reduce((s, k) => s + k, 0) / arr.length;
  const ratio = mean(outputs),
    spread = Math.sqrt(mean(outputs.map((x) => (x - ratio) ** 2)));
  return { baseline, ratio, spread, calls: Math.round(ratio * baseline) };
}
if (typeof module !== 'undefined') module.exports = { forecast, baselineCalls, describeInput };
