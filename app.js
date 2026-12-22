'use strict';
const TIPI = { patologia: 'Patologia', azione: 'Azione o movimento', sostanza: 'Sostanza o molecola', altro: 'Altro' };
const PROFONDITA = { completa: 'Completo', rapida: 'Rapido' };
const RISULTATI = ['biologici', 'fisiologici', 'chimici', 'biochimici'];
const $ = (id) => document.getElementById(id);
let schede = [];
let caricamento = 'in corso';

const norma = (s) => String(s).normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();
const VUOTE = new Set(['il', 'lo', 'la', 'le', 'gli', 'un', 'una', 'uno', 'di', 'del', 'della', 'dei', 'delle', 'da', 'in', 'nel', 'nella', 'con', 'su', 'per', 'tra', 'che', 'come', 'cosa', 'non', 'si', 'al', 'alla', 'ed']);
const parole = (s) => norma(s).split(/[^\p{L}\p{N}]+/u).filter((p) => p.length > 1 && !VUOTE.has(p));

function testi(x, uscita = []) {
  if (typeof x === 'string') uscita.push(x);
  else if (x && typeof x === 'object') Object.values(x).forEach((v) => testi(v, uscita));
  return uscita;
}

function cerca(domanda) {
  const cercate = parole(domanda);
  if (!cercate.length) return schede;
  return schede.filter((s) => {
    const dentro = norma(testi(s).join(' '));
    return cercate.every((p) => dentro.includes(p));
  });
}

/* Ogni testo entra nella pagina come testo, mai come codice. */
function el(nome, attributi = {}, ...figli) {
  const n = document.createElement(nome);
  for (const [k, v] of Object.entries(attributi)) n.setAttribute(k, v);
  n.append(...figli.filter((f) => f !== null && f !== undefined && f !== ''));
  return n;
}

function disegnaElenco() {
  const trovate = cerca($('domanda').value);
  let vuoto = schede.length ? 'Nessuna scheda con queste parole: prepara la richiesta.' : 'Ancora nessuna scheda: prepara la prima richiesta.';
  if (caricamento === 'in corso') vuoto = 'Caricamento…';
  if (caricamento === 'errore') vuoto = 'Non riesco a leggere l’archivio delle schede. La pagina va aperta da un sito o da un server locale.';
  $('elenco').replaceChildren(...(trovate.length
    ? trovate.map((s) => el('a', { class: 'riga', href: '#' + s.id },
      el('strong', {}, s.titolo), el('br'),
      el('span', { class: 'tenue' }, `${TIPI[s.tipo] || s.tipo} · ${s.data}`), el('br'), s.sintesi))
    : [el('p', { class: 'tenue' }, vuoto)]));
}

function fonte(f) {
  const nome = f.id ? `${f.tipo} ${f.id}` : `${f.tipo}: fonte non reperita`;
  const collega = (indirizzo, testo) => (/^https?:\/\//i.test(indirizzo || '')
    ? el('a', { href: indirizzo, target: '_blank', rel: 'noopener noreferrer' }, testo) : testo);
  return el('li', {},
    collega(f.url, nome),
    f.url_doi ? ' · ' : '',
    f.url_doi ? collega(f.url_doi, 'DOI') : '',
    f.titolo ? ` — ${f.titolo} ` : ' ',
    el('span', { class: f.verificata ? 'si' : 'no' }, f.verificata ? 'verificata' : 'non verificata'));
}

function voce(v, intestazione) {
  return el('div', { class: 'voce' },
    intestazione ? el('strong', {}, intestazione) : null,
    el('p', {}, el('span', { class: 'etichetta' }, v.livello), v.testo),
    v.fonti && v.fonti.length ? el('ul', { class: 'fonti' }, ...v.fonti.map(fonte)) : null);
}

function parte(titolo, contenuto) {
  return contenuto.length ? [el('h3', {}, titolo), ...contenuto] : [];
}

function disegnaCatena(catena) {
  const nomi = new Map(catena.map((p) => [p.id, p.passo]));
  return el('ol', { class: 'catena' }, ...catena.map((p) => {
    const nodo = voce(p, p.passo);
    if (p.verso && p.verso.length) nodo.append(el('p', { class: 'tenue' }, 'Porta a: ' + p.verso.map((i) => nomi.get(i) || i).join('; ')));
    return el('li', {}, nodo);
  }));
}

function disegnaScheda(s) {
  const elenco = (lista) => (lista || []).map((v) => voce(v, v.nome));
  /* Il collegamento al PDF si accetta solo se è un file della cartella reports. */
  const pdf = /^reports\/[a-z0-9-]+\.pdf$/.test(s.pdf || '')
    ? [el('p', {}, el('a', { class: 'bottone', href: s.pdf, download: s.id + '.pdf' }, 'Scarica il PDF'))] : [];
  $('scheda').replaceChildren(
    el('p', {}, el('a', { href: '#' }, '← Tutte le schede')),
    el('h2', {}, s.titolo),
    el('p', { class: 'tenue' }, `${TIPI[s.tipo] || s.tipo} · ${s.data} · domanda: ${s.domanda}`),
    ...pdf,
    el('p', {}, s.sintesi),
    ...parte('Funzionamento normale', elenco(s.funzionamento_normale)),
    ...parte('Che cosa si altera', elenco(s.alterazione)),
    ...parte('Catena dei meccanismi', s.catena && s.catena.length ? [disegnaCatena(s.catena)] : []),
    ...parte('Precursori', elenco(s.precursori)),
    ...parte('Bersagli molecolari', elenco(s.bersagli)),
    ...RISULTATI.flatMap((r) => parte(`Risultati ${r}`, elenco((s.risultati || {})[r]))),
    ...parte('Che cosa non si sa', s.lacune && s.lacune.length ? [el('ul', {}, ...s.lacune.map((l) => el('li', {}, l)))] : []),
    ...parte('Conclusioni', s.conclusioni ? [el('p', {}, s.conclusioni)] : []),
    ...parte('Note', s.note ? [el('p', {}, s.note)] : []));
}

function testoRichiesta() {
  const domanda = $('domanda').value.trim();
  const note = $('note').value.trim();
  const vicine = parole(domanda).length
    ? schede.filter((s) => parole(domanda).some((p) => norma(s.titolo + ' ' + s.domanda).includes(p))).slice(0, 10)
    : [];
  return [
    'RICHIESTA DI RICERCA — Meccanismi molecolari',
    'Segui la procedura di docs/PROCEDURA.md di questo repository.',
    '',
    `Domanda: ${domanda}`,
    `Tipo: ${TIPI[$('tipo').value]}`,
    `Approfondimento: ${PROFONDITA[$('profondita').value]}`,
    `In particolare: ${note || 'nessuna richiesta aggiuntiva'}`,
    '',
    'Schede già presenti che potrebbero c’entrare:',
    ...(vicine.length ? vicine.map((s) => `- ${s.id}: ${s.titolo}`) : ['- nessuna']),
  ].join('\n');
}

function percorso() {
  const s = schede.find((x) => '#' + x.id === location.hash);
  if (s) disegnaScheda(s);
  $('scheda').hidden = !s;
  $('ricerca').hidden = !!s;
  window.scrollTo(0, 0);
}

$('modulo').addEventListener('submit', (e) => {
  e.preventDefault();
  if (!$('domanda').value.trim()) return;
  $('testo').value = testoRichiesta();
  $('esito').textContent = '';
  $('richiesta').hidden = false;
  $('richiesta').scrollIntoView();
});

/* Se la domanda cambia, il testo preparato non vale più. */
$('modulo').addEventListener('input', () => { $('richiesta').hidden = true; disegnaElenco(); });

$('copia').addEventListener('click', async () => {
  try {
    await navigator.clipboard.writeText($('testo').value);
    $('esito').textContent = 'Copiata.';
  } catch {
    $('testo').select();
    $('esito').textContent = 'Copia automatica non riuscita: il testo è selezionato, copialo a mano.';
  }
});

window.addEventListener('hashchange', percorso);

disegnaElenco();
fetch('data/archivio.json', { cache: 'no-cache' })
  .then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
  .then((a) => { schede = a.schede; caricamento = 'fatto'; disegnaElenco(); percorso(); })
  .catch(() => { caricamento = 'errore'; disegnaElenco(); });
