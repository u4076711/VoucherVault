const fs = require('fs');
const os = require('os');
const path = require('path');
const { build } = require('../scripts/build');

describe('build', () => {
  let out;
  let result;
  beforeEach(() => {
    out = fs.mkdtempSync(path.join(os.tmpdir(), 'vv-build-'));
    result = build(out);
  });

  const manifest = (dir) => JSON.parse(fs.readFileSync(path.join(dir, 'manifest.json'), 'utf8'));

  test('Chrome package uses a service worker', () => {
    const m = manifest(result.chrome);
    expect(m.manifest_version).toBe(3);
    expect(m.background.service_worker).toBe('background.js');
  });

  test('Firefox package uses background scripts and a Gecko id', () => {
    const m = manifest(result.firefox);
    expect(m.background.service_worker).toBe(undefined);
    expect(m.background.scripts[m.background.scripts.length - 1]).toBe('background.js');
    expect(m.background.scripts).toContain('lib/browser-shim.js');
    expect(m.browser_specific_settings.gecko.id).toBe('vouchervault-extension@vouchervault');
    expect(m.minimum_chrome_version).toBe(undefined);
  });

  test('both packages contain every file the manifest and pages need', () => {
    for (const dir of [result.chrome, result.firefox]) {
      for (const file of ['popup.html', 'popup.js', 'setup.html', 'setup.js', 'connect-bridge.js',
        'ui.css', 'popup.css', 'icons/icon-128.png', 'lib/shopMatch.js', 'lib/browser-shim.js']) {
        expect(fs.existsSync(path.join(dir, file))).toBe(true);
      }
    }
  });

  test('neither package asks for broad host permissions up front', () => {
    for (const dir of [result.chrome, result.firefox]) {
      const m = manifest(dir);
      expect(m.host_permissions).toBe(undefined);
      expect(m.content_scripts).toBe(undefined);
    }
  });
});
