// Browser checks against the locally served site. See docs/youtube-shorts.md.
const assert = require('node:assert/strict');
const { chromium } = require('playwright');

const url = 'http://127.0.0.1:4267/';
const clip = {
  id: 'evj6VUOMRfw', title: 'One Prompt, Two Chips', description: 'Two chips, one request.',
  tags: ['GPU'], duration: '0:59', article: 'https://gimletlabs.ai/blog/gpus-to-wafers'
};

async function checkMedia(browser, width) {
  const page = await browser.newPage({viewport: {width, height: 844}, reducedMotion: 'reduce'});
  page.setDefaultTimeout(4000);
  let episodes = [clip];
  await page.route('**/*', route => {
    const address = route.request().url();
    if (address === url + 'assets/shorts.json') return route.fulfill({json: episodes});
    if (address.startsWith(url)) return route.continue();
    return route.abort(); // Never contact YouTube or analytics in a regression test.
  });
  await page.goto(url + '#shorts');
  const series = page.locator('#shorts');
  const play = series.getByRole('button', {name: /^Play /});
  const choose = name => page.getByRole('button', {name, exact: true}).click();
  await play.waitFor();
  const box = await play.boundingBox();
  assert(Math.abs(box.width / box.height - 9 / 16) < 0.01);
  assert.equal(await page.locator('iframe').count(), 0);
  await play.press('Enter');
  assert.equal(await series.locator('iframe').getAttribute('src'),
    'https://www.youtube-nocookie.com/embed/evj6VUOMRfw?autoplay=1');
  await choose('Podcasts & Press');
  assert(await series.isHidden(), 'Podcasts & Press hides Shorts');
  assert.equal(await page.locator('iframe').count(), 0, 'no hidden video keeps playing');
  await page.getByText('Watch keynotes', {exact: true}).click();
  await choose('Keynotes');
  await page.goBack();
  await series.waitFor();
  assert.equal(page.url(), url + '#shorts');

  episodes = [clip, {...clip, id: 'anotherClip', title: 'An example', article: ''}];
  await page.reload();
  await play.nth(1).waitFor();
  assert(await series.getByText('Two chips, one request.').first().isVisible());
  assert(await series.getByText('GPU', {exact: true}).first().isVisible());
  assert(await series.locator('a[href*="playlist?list=PLVpiBDI1Ti5A"]').isVisible());
  assert.equal(await series.locator('a[href*="gimletlabs"]').count(), 1);
  const [one, two] = await Promise.all([play.first().boundingBox(), play.last().boundingBox()]);
  assert.equal(one.y, two.y, 'episodes share a row');
  assert(await page.evaluate(() => document.documentElement.scrollWidth === innerWidth));
  if (width === 390) {
    await play.last().scrollIntoViewIfNeeded();
    assert((await play.last().boundingBox()).x < two.x, 'the mobile row scrolls');
  }
  await page.close();
  console.log('Media checks passed at ' + width + 'px');
}

(async () => {
  const browser = await chromium.launch();
  try {
    for (const width of [390, 1440]) await checkMedia(browser, width);
  } finally {
    await browser.close();
  }
})();
