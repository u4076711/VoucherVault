#!/usr/bin/env node
/*
 * Measures precision and recall of the shop matcher on the labelled URL set.
 *
 *   precision = correct matches / all matches the extension showed
 *   recall    = correct matches / all URLs that should have matched
 *
 * Targets from VV-20: precision >= 95%, recall >= 90%.
 */
const path = require('path');
const { matchUrl } = require('../src/lib/shopMatch');

const shops = require(path.join(__dirname, '../test/fixtures/shops.json'));
const labelled = require(path.join(__dirname, '../test/fixtures/labelled-urls.json'));

let tp = 0, fp = 0, fn = 0, tn = 0;
const mistakes = [];

for (const { url, expected } of labelled) {
  const best = matchUrl(url, shops).matches[0];
  const got = best ? best.shop.issuer : null;
  if (got && got === expected) tp++;
  else if (got && got !== expected) { fp++; if (expected) fn++; mistakes.push({ url, expected, got }); }
  else if (!got && expected) { fn++; mistakes.push({ url, expected, got }); }
  else tn++;
}

const precision = tp + fp ? tp / (tp + fp) : 1;
const recall = tp + fn ? tp / (tp + fn) : 1;
const pct = (x) => (x * 100).toFixed(1) + '%';

console.log(`Labelled URLs: ${labelled.length} (${labelled.filter((x) => x.expected).length} shop pages, ${labelled.filter((x) => !x.expected).length} non-shop or look-alike pages)`);
console.log(`True positives: ${tp}  False positives: ${fp}  False negatives: ${fn}  True negatives: ${tn}`);
console.log(`Precision: ${pct(precision)}  (target >= 95%)`);
console.log(`Recall:    ${pct(recall)}  (target >= 90%)`);
if (mistakes.length) {
  console.log('\nMistakes:');
  mistakes.forEach((m) => console.log(`  ${m.url}  expected=${m.expected}  got=${m.got}`));
}
process.exitCode = precision >= 0.95 && recall >= 0.9 ? 0 : 1;
