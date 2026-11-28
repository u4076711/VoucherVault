#!/usr/bin/env node
/*
 * Builds browser-specific packages from the single src/ folder:
 *
 *   dist/chrome   Manifest V3 with a background service worker
 *   dist/firefox  Manifest V3 with background scripts and a Gecko add-on id
 *
 * Usage: node scripts/build.js [outputDir]
 */
const fs = require('fs');
const path = require('path');

const SRC = path.join(__dirname, '..', 'src');
const BACKGROUND_LIBS = ['lib/browser-shim.js', 'lib/shopMatch.js', 'lib/api.js', 'lib/storage.js'];

function copyDir(from, to) {
  fs.mkdirSync(to, { recursive: true });
  for (const entry of fs.readdirSync(from, { withFileTypes: true })) {
    if (entry.name.startsWith('.')) continue;
    const src = path.join(from, entry.name);
    const dest = path.join(to, entry.name);
    if (entry.isDirectory()) copyDir(src, dest);
    else fs.copyFileSync(src, dest);
  }
}

function readManifest() {
  return JSON.parse(fs.readFileSync(path.join(SRC, 'manifest.json'), 'utf8'));
}

function chromeManifest(base) {
  return Object.assign({}, base);
}

function firefoxManifest(base) {
  const manifest = JSON.parse(JSON.stringify(base));
  delete manifest.minimum_chrome_version;
  manifest.background = { scripts: BACKGROUND_LIBS.concat(['background.js']) };
  manifest.browser_specific_settings = {
    gecko: { id: 'vouchervault-extension@vouchervault', strict_min_version: '128.0' },
  };
  return manifest;
}

function writeTarget(outDir, name, manifest) {
  const target = path.join(outDir, name);
  fs.rmSync(target, { recursive: true, force: true });
  copyDir(SRC, target);
  fs.writeFileSync(path.join(target, 'manifest.json'), JSON.stringify(manifest, null, 2) + '\n');
  return target;
}

function build(outDir) {
  outDir = outDir || path.join(__dirname, '..', 'dist');
  const base = readManifest();
  return {
    chrome: writeTarget(outDir, 'chrome', chromeManifest(base)),
    firefox: writeTarget(outDir, 'firefox', firefoxManifest(base)),
  };
}

if (require.main === module) {
  const result = build(process.argv[2]);
  console.log('Built Chrome package:  ' + path.relative(process.cwd(), result.chrome));
  console.log('Built Firefox package: ' + path.relative(process.cwd(), result.firefox));
}

module.exports = { build, chromeManifest, firefoxManifest };
