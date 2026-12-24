'use strict';

const assert = require('node:assert/strict');
const helpers = require('./lib/helpers');

async function check() {
  const browser = await helpers.launchBrowser('chromium', { headless: true });
  try {
    const page = await browser.newPage();
    page.setDefaultTimeout(5000);
    await page.setContent('<label>Search <input></label><button>Find</button><output></output>' +
      '<script>document.querySelector("button").onclick = () => {' +
      'document.querySelector("output").textContent = document.querySelector("input").value;};</script>');
    for (const width of [1440, 390]) {
      await page.setViewportSize({ width, height: 840 });
      await page.getByLabel('Search').fill('item-' + width);
      await page.getByRole('button', { name: 'Find' }).click();
      assert.equal(await page.locator('output').textContent(), 'item-' + width);
    }
    console.log('Playwright OK. Chromium ' + browser.version() + ' passed desktop and mobile smoke checks.');
  } finally {
    await browser.close();
  }
}

check().catch(error => {
  console.error(error.message);
  process.exitCode = 1;
});
