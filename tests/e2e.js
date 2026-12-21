// Uso: python3 -m http.server 8137   (in un altro terminale)
//      node tests/e2e.js 8137
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const { chromium } = require('playwright');

(async () => {
  const base = `http://localhost:${process.argv[2] || 8137}/`;
  const prova = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'modelli', 'scheda.modello.json'), 'utf8'));
  prova.titolo = 'Perché <img src=x onerror=alert(1)>';
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
  const errori = [];
  page.on('pageerror', (e) => errori.push(e.message));
  page.on('dialog', (d) => { errori.push('finestra inattesa'); d.dismiss(); });
  await page.route('**/data/archivio.json', (r) => r.fulfill({ json: { schede: [prova] } }));
  await page.goto(base);

  // Icone e file di installazione esistono davvero.
  const collegati = await page.$$eval('link[rel*="icon"], link[rel="manifest"]', (l) => l.map((x) => x.href));
  const manifesto = await (await page.request.get(base + 'manifest.webmanifest')).json();
  for (const u of [...collegati, ...manifesto.icons.map((i) => base + i.src)]) {
    assert.ok((await page.request.get(u)).ok(), 'manca ' + u);
  }

  await page.fill('#domanda', 'perche');
  assert.strictEqual(await page.locator('#elenco .riga').count(), 1, 'ricerca senza accenti');
  await page.fill('#domanda', 'argomento assente');
  assert.strictEqual(await page.locator('#elenco .riga').count(), 0);

  await page.fill('#domanda', 'Come si contrae un muscolo');
  await page.selectOption('#tipo', 'azione');
  await page.click('button[type=submit]');
  const testo = await page.inputValue('#testo');
  assert.match(testo, /Domanda: Come si contrae un muscolo/);
  assert.match(testo, /Tipo: Azione o movimento/);
  assert.match(testo, /docs\/PROCEDURA\.md/);
  await page.fill('#note', 'altro');
  assert.strictEqual(await page.isVisible('#richiesta'), false, 'il testo vecchio sparisce');

  await page.goto(base + '#nome-scheda');
  await page.waitForSelector('#scheda h2');
  assert.strictEqual(await page.locator('#scheda img').count(), 0, 'il testo non diventa codice');
  assert.strictEqual(await page.locator('.catena > li').count(), 2);
  assert.strictEqual(await page.isVisible('#ricerca'), false);
  const largo = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth);
  assert.strictEqual(largo, false, 'niente scorrimento laterale sul telefono');

  assert.deepStrictEqual(errori, []);
  await browser.close();
  console.log('ok: prove della pagina superate');
})().catch((e) => { console.error(e); process.exit(1); });
