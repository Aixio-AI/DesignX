// Run with "node --test tests/test_review_gallery.cjs" and Playwright Chromium.
// Set PLAYWRIGHT_CHANNEL=chrome to use a local Chrome installation instead.
const {test, before, after} = require('node:test');
const assert = require('node:assert/strict');
const {execFileSync} = require('node:child_process');
const {chromium} = require('playwright');

let browser;
before(async () => { browser = await chromium.launch({channel: process.env.PLAYWRIGHT_CHANNEL}); });
after(async () => { await browser?.close(); });

function render(platform, online) {
  const source = `
import sys
sys.path.insert(0, f'DX-{sys.argv[1]}-command/commands/merge/scripts')
import review_gallery as gallery
gallery.image_uri = lambda *_: 'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ypt8AAAAASUVORK5CYII='
templates = [dict(id='tpl-'+letter*20, title=title, classification=['Poster']*7, images=['1.png'])
             for letter, title in [('a', 'X'*64), ('b', '中文标题')]]
manifest = dict(discussion_url='review', source_revision='a'*40, templates=templates)
print(gallery.render_gallery(manifest, None, autosave=sys.argv[2]=='true'))
`;
  const python = process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
  return execFileSync(python, ['-B', '-X', 'utf8', '-c', source, platform, String(online)],
    {cwd: __dirname + '/..', encoding: 'utf8'});
}

async function review(t, platform, online = true) {
  const context = await browser.newContext({offline: true});
  t.after(() => context.close());
  context.setDefaultTimeout(4000);
  const html = render(platform, online);
  const state = {version: 0, selection: null};
  const mock = {state, failRead: false, loseReply: false, posts: 0, reads: 0};
  await context.route('**/*', async route => {
    const req = route.request();
    if (req.resourceType() === 'document') return route.fulfill({contentType: 'text/html', body: html});
    assert.equal(req.url(), 'https://review.invalid/selection');
    if (req.method() === 'GET') {
      mock.reads++;
      return mock.failRead ? route.fulfill({status: 500}) : route.fulfill({json: state});
    }
    mock.posts++;
    const {version, selection} = req.postDataJSON();
    if (version !== state.version) return route.fulfill({status: 409, json: {}});
    state.version++;
    state.selection = selection;
    if (mock.loseReply) return route.abort('failed');
    return route.fulfill({json: {version: state.version}});
  });
  mock.open = async () => {
    const page = await context.newPage();
    await page.goto('https://review.invalid/');
    await page.waitForSelector(mock.failRead ? '#reload-selection:visible' : 'select:enabled');
    return page;
  };
  return mock;
}

const id = 'tpl-' + 'a'.repeat(20);
const saved = page => page.waitForSelector('#export:enabled');
async function checkLocked(page) {
  for (const selector of ['select', 'textarea', '#approve-all', '#export']) {
    assert.equal(await page.locator(selector + ':enabled').count(), 0, selector);
  }
}
async function download(page) {
  const [file] = await Promise.all([page.waitForEvent('download'), page.click('#export')]);
  return JSON.parse(require('node:fs').readFileSync(await file.path(), 'utf8'));
}

for (const platform of ['hf', 'ms']) {
  test(platform + ' conflict locks the stale tab and preserves its draft across reload', async t => {
    const mock = await review(t, platform);
    const a = await mock.open();
    const b = await mock.open();
    await a.selectOption('select', 'accepted');
    await saved(a);
    await b.selectOption('select', 'rejected');
    await b.waitForSelector('#reload-selection:visible');
    await checkLocked(b);
    assert.equal(await b.inputValue('select'), 'rejected');
    assert.deepEqual(mock.state.selection.selected_ids, [id]);
    await b.click('#reload-selection');
    await saved(b);
    assert.equal(await b.inputValue('select'), 'accepted');
    assert.match(await b.innerText('#conflict li'), /本页：拒绝.*已保存：接受/s);
    await b.selectOption('select', 'rejected');
    await saved(b);
    assert.deepEqual(mock.state.selection.rejected_ids, [id]);
    assert.equal(mock.posts, 3);
  });

  test(platform + ' an untouched tab cannot export stale or unverifiable decisions', async t => {
    const mock = await review(t, platform);
    const a = await mock.open();
    const b = await mock.open();
    let downloads = 0;
    b.on('download', () => downloads++);
    await a.selectOption('select', 'rejected');
    await saved(a);
    await a.fill('textarea', 'contrast');
    await saved(a);
    await b.click('#export');
    await b.waitForSelector('#reload-selection:visible');
    await checkLocked(b);
    assert.match(await b.innerText('#conflict li'), /contrast/);
    await b.click('#reload-selection');
    await saved(b);
    mock.failRead = true;
    await b.click('#export');
    await b.waitForSelector('#reload-selection:visible');
    await checkLocked(b);
    assert.equal(downloads, 0);
    mock.failRead = false;
    await b.click('#reload-selection');
    await saved(b);
    assert.deepEqual(await download(b), mock.state.selection);
    assert.equal(downloads, 1);
    assert.equal(mock.posts, 2);
  });

  test(platform + ' lost acknowledgement, reason-only conflict and failed initial read', async t => {
    const mock = await review(t, platform);
    const a = await mock.open();
    mock.loseReply = true;
    await a.selectOption('select', 'rejected');
    await a.waitForSelector('#retry-save:visible');
    assert.equal(await a.isDisabled('#export'), true);
    mock.loseReply = false;
    await a.click('#retry-save');
    await saved(a);
    assert.equal(mock.state.version, 1);
    assert.equal(mock.reads, 2);
    assert.equal(await a.isVisible('#conflict'), false);
    mock.failRead = true;
    const b = await mock.open();
    await checkLocked(b);
    mock.failRead = false;
    await b.click('#reload-selection');
    await saved(b);
    assert.deepEqual(await download(b), mock.state.selection);
    await a.fill('textarea', 'first');
    await saved(a);
    await b.fill('textarea', 'second');
    await b.waitForSelector('#reload-selection:visible');
    await checkLocked(b);
    assert.match(await b.innerText('#conflict li'), /second.*first/s);
    assert.equal(mock.state.selection.reasons[id], 'first');
  });

  test(platform + ' decision changes clear stale reasons and unsaved edits warn before leaving', async t => {
    const mock = await review(t, platform);
    const page = await mock.open();
    for (const batch of [false, true]) {
      await page.selectOption('select', 'rejected');
      await saved(page);
      await page.fill('textarea', 'old');
      assert.equal(await page.evaluate(() =>
        !window.dispatchEvent(new Event('beforeunload', {cancelable: true}))), true);
      await saved(page);
      if (batch) await page.click('#approve-all');
      else await page.selectOption('select', 'accepted');
      await saved(page);
      assert.equal(await page.inputValue('textarea'), '');
      assert.equal(mock.state.selection.reasons, undefined);
      assert.equal(await page.evaluate(() =>
        window.dispatchEvent(new Event('beforeunload', {cancelable: true}))), true);
    }
  });

  test(platform + ' static export, small screens and accessible preview names', async t => {
    const mock = await review(t, platform, false);
    const page = await mock.open();
    for (const width of [320, 390]) {
      await page.setViewportSize({width, height: 800});
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width);
      assert.ok(await page.evaluate(() =>
        Array.from(document.querySelectorAll('select')).every(el => el.getBoundingClientRect().right <= innerWidth)));
    }
    const button = page.locator('.page').first();
    assert.ok((await button.getAttribute('aria-label')).startsWith(await button.innerText()));
    await button.press('Enter');
    await page.waitForSelector('dialog[open]');
    await page.keyboard.press('Escape');
    await page.waitForSelector('dialog:not([open])', {state: 'attached'});
    await page.selectOption('select', 'rejected');
    await page.fill('textarea', 'example');
    assert.equal((await download(page)).reasons[id], 'example');
    assert.equal(mock.reads + mock.posts, 0);
  });
}
