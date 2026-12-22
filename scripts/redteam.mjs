#!/usr/bin/env node
/* RED TEAM del motore (v116, post-incidente SNDK limite $40,1 / stop -$366).
   La lezione dell'incidente: i test unitari validano le funzioni, non lo SPAZIO DEGLI
   STATI — il bug viveva solo con range grafico "1A" selezionato nella UI, uno stato che
   nessun test esplorava. Questo harness genera il prompt e il verdetto del motore su
   TUTTE le combinazioni di stato UI e su scenari di dati AVVELENATI, e verifica gli
   INVARIANTI FINANZIARI su ogni numero operativo:
     I1  piano d'ingresso: 0 < stop < limite ≤ prezzo, limite entro il 30% dal prezzo
     I2  stop trailing:    0 < stop ≤ 3× prezzo
     I3  prompt: mai "undefined", NaN, Infinity o importi negativi ($-…)
     I4  righe tabelle = conteggi dichiarati ("N POSIZIONI/TITOLI → N righe")
     I5  R/R "1:X" con X ≤ 60 (rapporti oltre = resistenza/ATR garbage)
     I6  coerenza di riga: stop teorico watchlist < supporto d'ingresso della stessa riga
     I7  ogni posizione DETENUTA (Qtà valorizzata, no BTP) ha uno stop (SKHYV senza stop)
     I8  Div% in [0,20] su ogni riga fondamentale (bug GOOGL "25%": errore di unità)
     I9  ROE in [-150,400]% (fuori = unità sbagliate)
     I10 Prezzo/Supp. mai ≤ 0 nelle tabelle titoli (backstop lato prompt del gate pipeline)
     I11 nessun leak di placeholder (null nudo, [object Object], undefined%)
     I12 nessun RIFERIMENTO PENDENTE: se il testo rimanda a una sezione, quella sezione esiste
   Ogni invariante nasce da un bug REALE già visto → il red team lo rende una guardia
   permanente: la classe non può ripresentarsi senza far fallire la CI. NON prova l'assenza
   di OGNI bug (impossibile), ma chiude le classi ricorrenti che finora trovava l'LLM a mano.
   Exit 1 con report dettagliato alla prima campagna con violazioni.
   In CI: gate HARD in tests.yml (il codice rotto non si pusha), best-effort + allarme
   (email/Issue) in update-data.yml (i dati freschi che rompono gli invarianti non passano
   inosservati). Uso: node scripts/redteam.mjs [path/app.js] (default assets/app.js —
   il path alternativo serve a validare il detector su codice vecchio). */
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import vm from "node:vm";
import { validaBreve } from "./valida_breve.mjs";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const APP = process.argv[2] ? process.argv[2] : join(ROOT, "assets", "app.js");
const src = readFileSync(APP, "utf8");
const baseData = JSON.parse(readFileSync(join(ROOT, "data", "data.json"), "utf8").replace(/\bNaN\b/g, "null"));
let promptHeader = null;
try { promptHeader = readFileSync(join(ROOT, "config", "prompt_header.txt"), "utf8"); } catch { /* fallback embedded */ }

/* ---------- DOM-stub minimale (stesso pattern di test_app.mjs) ---------- */
function el() {
  return {
    addEventListener() {}, removeEventListener() {},
    classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
    style: {}, dataset: {}, hidden: true, className: "", innerHTML: "", textContent: "",
    value: "", placeholder: "",
    appendChild() {}, remove() {}, after() {}, focus() {}, click() {},
    scrollIntoView() {}, querySelector: () => el(), querySelectorAll: () => [],
    dispatchEvent() {}, closest: () => null, setAttribute() {},
  };
}
function makeCtx(store) {
  const ctx = vm.createContext({
    console: { log() {}, warn() {}, error() {} },
    document: {
      querySelector: () => el(), querySelectorAll: () => [], getElementById: () => el(),
      createElement: () => el(), addEventListener() {}, body: el(),
    },
    localStorage: {
      getItem: (k) => (k in store ? store[k] : null),
      setItem: (k, v) => { store[k] = String(v); },
      removeItem: (k) => { delete store[k]; },
    },
    window: { prompt: () => null, confirm: () => false, addEventListener() {}, matchMedia: () => ({ matches: false }) },
    navigator: { clipboard: { writeText: async () => {} } },
    fetch: () => Promise.reject(new Error("offline (redteam)")),
    setInterval: () => 0, clearInterval() {}, setTimeout: () => 0, clearTimeout() {},
    Event: class {}, MutationObserver: class { observe() {} },
  });
  vm.runInContext(src, ctx, { filename: "app.js" });
  return ctx;
}

/* ---------- scenari di DATI (il baseline + gli avvelenamenti) ---------- */
const clone = (o) => JSON.parse(JSON.stringify(o));
const equities = (d) => [...(d.portfolio || []), ...(d.watchlist || [])].filter(r => r.currency === "USD" && r.price > 0);

const scenarios = {
  "S1-baseline": (d) => d,
  // l'INCIDENTE, ovunque: minimi preistorici iniettati nel range y1 di ogni titolo
  "S2-preistoria": (d) => {
    equities(d).forEach(r => {
      r.tech_by_range = r.tech_by_range || {};
      r.tech_by_range.y1 = { support: Math.round(r.price / 50 * 100) / 100, resistance: r.price * 1.2 };
    });
    return d;
  },
  // API mute: metriche chiave azzerate su metà universo (beta, sharpe, supporti, ATR, stats)
  "S3-null-storm": (d) => {
    equities(d).forEach((r, i) => {
      if (i % 2) return;
      for (const k of ["sharpe_1y", "sortino_1y", "sharpe_6m", "sortino_6m", "beta_ndx", "support",
                       "resistance", "atr_14", "atr_pct", "rsi", "vol_ratio", "rs_1m", "rs_ndx_1m",
                       "risk_contrib_pct", "avg_corr", "max_corr", "signal", "risk_reward",
                       "sma200_dist_pct", "sma50_dist_pct", "w52_dist_pct"]) r[k] = null;
      r.stats = null;
    });
    return d;
  },
  /* ⚠⚠ v365 — LA SOCIETA' IN PERDITA. Il red team girava su quattro scenari e NESSUNO aveva
     utili negativi: e' cosi' che sono sopravvissuti due difetti veri, trovati leggendo un
     pacchetto a mano invece che da un test —
       · il forward P/E su una perdita e' MONOTONO NELLA DIREZIONE SBAGLIATA (-47 -> -22 -> -11
         mentre le perdite peggiorano: sembra che migliori);
       · l'Altman Z'' usava la capitalizzazione dove il modello vuole il patrimonio contabile.
     I rami che toccano valutazione e solidita' sono quelli che toccano il capitale, ed erano
     gli unici mai esercitati. Qui l'universo diventa in perdita: utili, EBITDA, flusso libero
     e patrimonio negativi, ricavi positivi (altrimenti non e' un'azienda, e' un buco). */
  "S5-in-perdita": (d) => {
    equities(d).forEach((r, i) => {
      r.eps = -3.48 - i;
      r.pe = null;
      r.stats = Object.assign({}, r.stats || {}, {
        pe_ttm: null, eps_ttm: -3.48 - i, eps_forward: -1.95 - i, forward_pe: -44.26 + i * 5,
        net_income_fy: -1.9e9, revenue_fy: 7.6e9, profit_margin: -0.254,
        ev_ebitda: -12.3, fcf: -9.1e9, roe: -0.436, roa: -0.0024,
        price_to_book: 9.46, debt_to_equity: 1027.3,
        ps: 6.27, ev_s: 12.34, altman_z: -1.29,
      });
      /* combustione con la gestione IN PERDITA: il ramo che dice "viene dal mestiere" */
      /* v476 — la forma che la pipeline pubblica ora: liquidita' con la sua base, e il debito
         netto calcolato su di lei */
      r.combustione = { cassa: 1e9, titoli_breve: 0, liquidita: 1e9, liquidita_base: "aggregato",
        debito: 35e9, debito_netto: 34e9, bilancio_al: "2026-03-31",
        ocf_ttm: -2e9, capex_ttm: -0.2e9, fcf_ttm: -2.2e9, trimestri: 4,
        cashflow_al: "2026-03-31", mesi_operativi: 6, emissione_netta_pct: 3.13 };
    });
    return d;
  },
  // run avvelenato: valori impossibili che le cinture client devono neutralizzare
  "S4-avvelenato": (d) => {
    const rows = equities(d);
    if (rows[0]) { rows[0].stop_atr = -50; rows[0].stop_violated = true; }
    if (rows[1]) { rows[1].support = 0.01; rows[1].risk_reward = null; }
    if (rows[2]) { rows[2].atr_14 = rows[2].price; rows[2].atr_pct = 100; }
    if (rows[3]) { rows[3].resistance = rows[3].price * 100; rows[3].risk_reward = null; }
    return d;
  },
};

/* ---------- matrice di stato UI ---------- */
const RANGES = ["d1", "w1", "m1", "m3", "y1"];
const CASH = [0, 28500, 1e9];
const DIARY = JSON.stringify([{ date: "2026-07-10", text: "acquisto di prova 10 azioni" }]);

/* ---------- invarianti ---------- */
const violations = [];
function fail(where, what) { violations.push(`[${where}] ${what}`); }

function checkCampaign(name, ctx, dataCampagna) {
  /* ⚠ v256 — I1 e I2 ROVESCIATI, non rimossi. Verificavano che ogni ordine del piano avesse
     stop < limite ≤ prezzo e che gli stop trailing fossero plausibili: invarianti su un
     VERDETTO che non esiste piu' (decisionVerdict e' uscito col portafoglio). Cancellarli
     avrebbe lasciato un buco silenzioso; ora presidiano il TAGLIO — un pacchetto macro che
     tornasse a proporre operazioni sarebbe una regressione, non una funzionalita'. */
  const pOrd = vm.runInContext("buildCIOText()", ctx);
  const testataOrd = vm.runInContext("promptHeaderText()", ctx);
  const datiOrd = pOrd.slice(pOrd.indexOf(testataOrd) + testataOrd.length);
  for (const [et, re] of [["ordini", /COMPRA ~|VENDI ~|quote a limite/],
                          ["stop per posizione", /[Ss]top trailing|STOP VIOLATO/],
                          ["tabelle di titoli", /PORTAFOGLIO — \d+ POSIZIONI|WATCHLIST — \d+ TITOLI/]]) {
    if (re.test(datiOrd)) fail(name, `I1 il pacchetto macro contiene ${et}: il portafoglio e' fuori dal sistema`);
  }

  // v128: audita il PACCHETTO COMPLETO (payload + digest storici del Report CIO) se presente —
  // i digest devono reggere null-storm e dati avvelenati esattamente come la coda del prompt
  const p = vm.runInContext("typeof buildCIOText === 'function' ? buildCIOText() : buildPrompt()", ctx);
  if (p.includes("undefined")) fail(name, `I3 'undefined' nel prompt: …${p.slice(Math.max(0, p.indexOf("undefined") - 60), p.indexOf("undefined") + 30)}…`);
  if (/\bNaN\b/.test(p)) fail(name, "I3 'NaN' nel prompt");
  if (/Infinity/.test(p)) fail(name, "I3 'Infinity' nel prompt");
  const negMoney = p.match(/[$€]\s?-\s?\d[\d.,]*/);
  if (negMoney) fail(name, `I3 importo negativo nel prompt: "${negMoney[0]}"`);
  for (const m of p.matchAll(/— (\d+) (POSIZIONI|TITOLI)[^\n]*\n/g)) {
    const declared = parseInt(m[1], 10);
    const start = p.indexOf(m[0]) + m[0].length;
    const seg = p.slice(start);
    let rows = 0;
    for (const line of seg.split("\n")) {
      if (line.startsWith("|---") || line.startsWith("| Titolo")) continue;
      if (line.startsWith("| ")) { rows++; continue; }
      if (rows > 0) break;                       // fine tabella
    }
    if (rows !== declared) fail(name, `I4 tabella ${m[2]}: dichiarate ${declared} righe, trovate ${rows}`);
  }
  for (const m of p.matchAll(/1:(\d+(?:\.\d+)?)/g)) {
    if (parseFloat(m[1]) > 60) fail(name, `I5 R/R implausibile "${m[0]}" (resistenza/ATR garbage)`);
  }
  // I6 COERENZA SEMANTICA DI RIGA (v118, incidente SNDK $1509>$1485): uno stop long
  // "(teorico)" — ingresso al supporto — deve stare SOTTO il supporto d'ingresso della
  // stessa riga. Il red team numerico non lo vedeva (lo stop era >0, tecnicamente valido):
  // era una relazione FRA due celle.
  // v184: le colonne si trovano PER NOME, leggendo l'intestazione della tabella in cui la riga
  // si trova. Gli indici fissi 16/17 sono saltati appena la Tabella B ha perso cinque colonne,
  // e avrebbero continuato a puntare a due celle a caso segnalando 500 falsi allarmi. È la
  // stessa lezione di C10: un registro fisso di posizioni invecchia da solo e in silenzio.
  const euro = (s) => { const m = (s || "").match(/[\d.]+,\d+|\d[\d.]*/); if (!m) return null;
    return parseFloat(m[0].replace(/\./g, "").replace(",", ".")); };
  let iSupp = -1, iStop = -1;
  for (const line of p.split("\n")) {
    if (line.startsWith("| Titolo |")) {                       // intestazione: rilega gli indici
      const h = line.split("|").map(s => s.trim());
      iSupp = h.indexOf("Supp."); iStop = h.findIndex(x => x.startsWith("Stop 2×ATR"));
      continue;
    }
    if (!line.startsWith("| ") || !line.includes("(teorico)")) continue;
    if (iSupp < 0 || iStop < 0) { fail(name, "I6 intestazione tabella senza colonne Supp./Stop 2×ATR"); continue; }
    const cols = line.split("|").map(s => s.trim());
    const supp = euro(cols[iSupp]), stop = euro(cols[iStop]);
    if (supp != null && stop != null && stop >= supp) {
      fail(name, `I6 ${cols[1]}: stop teorico ${stop} ≥ supporto d'ingresso ${supp} (stop long impossibile — incidente SNDK)`);
    }
  }
  /* v579: il breve si valida col validatore CONDIVISO (scripts/valida_breve.mjs su
     snapshot_view), stessa riconciliazione numerica completa di coherence C19/emit:
     snapshot, denominatori, RV5, VaR/ES, igiene, prescrizioni, gate stress.
     budgetMin=0: negli scenari avvelenati un breve corto non e' il difetto sotto
     esame (il minimo di pubblicazione lo presidiano emit/C19); il massimo resta. */
  try {
    const pb = vm.runInContext("buildCIOTextBreve()", ctx);
    const esito = validaBreve(pb, dataCampagna, { appendice: p, budgetMin: 0 });
    for (const problema of esito.problemi) fail(name, `I3b breve: ${problema}`);
    const negB = pb.match(/[$€]\s?-\s?\d[\d.,]*/);
    if (negB) fail(name, `I3b importo negativo nel breve: "${negB[0]}"`);
  } catch (e) { fail(name, "buildCIOTextBreve errore: " + e.message); }
  auditTables(name, p);   // I7–I11: audit semantico delle tabelle (ogni bug passato → guardia)
  checkTitoli(name, ctx);  // I13–I16: il pacchetto del singolo titolo, mai coperto prima di v365
}

/* AUDITOR SEMANTICO DELLE TABELLE (v120) — la risposta al "ogni report scopre nuovi bug":
   invece di aspettare che l'LLM li trovi, ogni CLASSE di bug già vista diventa una guardia
   deterministica che gira su TUTTE le campagne. Parsa le tabelle per NOME di colonna (robusto
   al riordino), non per posizione fissa. Non prova l'assenza di OGNI bug (impossibile), ma
   chiude le classi ricorrenti: valore impossibile, posizione senza stop, cella ≤0, leak. */
function parseIt(s) {
  if (!s) return null;
  const m = s.match(/-?\d[\d.]*,\d+|-?\d[\d.]*/);   // numero italiano o semplice
  if (!m) return null;
  let t = m[0];
  if (t.includes(",")) t = t.replace(/\./g, "").replace(",", ".");   // "." = migliaia, "," = decimali
  const v = parseFloat(t);
  return Number.isFinite(v) ? v : null;
}
function tablesOf(p) {
  const lines = p.split("\n"), tables = [];
  for (let i = 0; i < lines.length; i++) {
    if (!lines[i].startsWith("| Titolo")) continue;
    const cols = lines[i].split("|").map(s => s.trim());
    const idx = {}; cols.forEach((c, j) => { if (c) idx[c] = j; });
    const rows = [];
    let k = i + 1;
    if (lines[k] && lines[k].startsWith("|---")) k++;
    for (; k < lines.length && lines[k].startsWith("| "); k++) {
      if (lines[k].startsWith("| Titolo") || lines[k].startsWith("|---")) continue;
      rows.push(lines[k].split("|").map(s => s.trim()));
    }
    tables.push({ idx, rows });
  }
  return tables;
}
/* ⚠⚠ v365 — IL PACCHETTO DEL SINGOLO TITOLO NON ERA MAI STATO GENERATO DAL RED TEAM.
   Cercando "buildPromptTicker" in questo file: zero occorrenze. Trentadue campagne, tutte sul
   pacchetto macro. Il pacchetto che il CEO usa quando guarda UN nome — quello con valutazione,
   solidita', analisti, opzioni — aveva copertura zero, ed e' esattamente la superficie dove i
   difetti trovati a mano si erano annidati.
   I13-I16 valgono su OGNI scenario, ma e' su S5 (societa' in perdita) che mordono. */
function checkTitoli(name, ctx) {
  const tickers = vm.runInContext(
    "(DATA.watchlist || []).filter(r => r && r.ticker && !String(r.ticker).startsWith('^')).slice(0, 3).map(r => r.ticker)", ctx);
  if (!tickers.length) { fail(name, "I13 nessun titolo su cui generare il pacchetto: il controllo e' cieco"); return; }
  for (const tk of tickers) {
    let p;
    try { p = vm.runInContext(`buildPromptTicker(${JSON.stringify(tk)})`, ctx); }
    catch (e) { fail(name, `I13 ${tk}: il pacchetto titolo esplode — ${e.message}`); continue; }
    if (!p || p.length < 200) { fail(name, `I13 ${tk}: pacchetto vuoto o troncato (${(p || "").length} caratteri)`); continue; }

    const eps = vm.runInContext(`((DATA.watchlist.find(r => r.ticker === ${JSON.stringify(tk)}) || {}).stats || {}).eps_ttm`, ctx);
    const inPerdita = typeof eps === "number" && eps < 0;

    /* I14 — su utili negativi NON esiste un P/E, e il forward non lo sostituisce: cresce
       mentre la perdita peggiora. Se il pacchetto stampa un multiplo di utili senza dirlo,
       chi legge lo usa. */
    if (inPerdita) {
      if (/- P\/E \(trailing\): -/.test(p)) fail(name, `I14 ${tk}: P/E trailing NEGATIVO stampato come multiplo`);
      if (/forward P\/E|P\/E atteso/i.test(p) && !/non lo sostituisce|non e' un multiplo|perdita attesa/i.test(p))
        fail(name, `I14 ${tk}: nomina un P/E prospettico su utili negativi senza dichiarare che non misura`);
      /* I15 — tolto il P/E, il multiplo deve esserci lo stesso: nominarlo e non darlo e' C10.
         ⚠ la prima stesura aveva la scappatoia `&& !/n\.d\./.test(p)`: quasi ogni pacchetto
         contiene "n.d." da qualche parte, quindi non poteva scattare mai — verificato rompendo
         il codice apposta. La precondizione vera sono i RICAVI, non l'assenza di "n.d.". */
      const ricavi = vm.runInContext(`((DATA.watchlist.find(r => r.ticker === ${JSON.stringify(tk)}) || {}).stats || {}).revenue_fy`, ctx);
      if (typeof ricavi === "number" && ricavi > 0 && !/P\/S \d/.test(p))
        fail(name, `I15 ${tk}: nessun P/E, ricavi presenti (${Math.round(ricavi / 1e9)} mld) e nessun P/S — il pacchetto resta senza alcun multiplo`);
    }
    /* I16 — la combustione non deve contraddirsi: se la gestione assorbe cassa, il blocco non
       puo' dire che non c'e' combustione ne' chiamarla costruzione. */
    if (/COMBUSTIONE DI CASSA/.test(p)) {
      const ocf = vm.runInContext(`((DATA.watchlist.find(r => r.ticker === ${JSON.stringify(tk)}) || {}).combustione || {}).ocf_ttm`, ctx);
      if (typeof ocf === "number" && ocf < 0) {
        if (/non c'e' combustione/.test(p)) fail(name, `I16 ${tk}: flusso operativo negativo ma dichiara "non c'e' combustione"`);
        if (/combustione e' costruzione/.test(p)) fail(name, `I16 ${tk}: chiama costruzione una perdita operativa`);
      }
      if (typeof ocf === "number" && ocf > 0 && /La gestione ASSORBE cassa/.test(p))
        fail(name, `I16 ${tk}: flusso operativo positivo ma dichiara che la gestione assorbe cassa`);
    }
    /* I11 vale anche qui: i placeholder non devono passare dalla porta di servizio */
    if (/\bundefined\b|\[object Object\]|\bNaN\b/.test(p)) fail(name, `I11 ${tk}: placeholder nel pacchetto titolo`);
  }
}

function auditTables(name, p) {
  // I11 leak di placeholder oltre a undefined/NaN/Infinity (già I3): null nudo, [object Object]
  if (/\|\s*null\s*\||\[object Object\]|\$\s*null|undefined%/.test(p)) fail(name, "I11 leak placeholder (null/[object Object]) nel prompt");
  // I12 RIFERIMENTI PENDENTI (v161): il payload non deve mandare l'LLM a cercare una sezione che
  // non esiste. Classe di bug vista TRE volte: la testata citava la regola "A4" dopo che lo
  // slim-down v155 l'aveva rimossa; poi due rimandi a CATALIZZATORI NON ANCORA PREZZATI (guida
  // weekend + testata) restavano stampati anche quando quel blocco non veniva generato (mercato
  // aperto, nessuna news post-chiusura, price_asof assente). Il rimando è utile solo se il
  // bersaglio c'è: qui si verifica che ogni rimando esplicito abbia la sua sezione nel testo.
  const REFS = [
    { ref: /vedi CATALIZZATORI NON ANCORA PREZZATI/, sec: /· ⏰ CATALIZZATORI NON ANCORA PREZZATI/ },
    { ref: /\bWORKFLOW A4\b|verifica con A4/, sec: /\[A4\]/ },
    { ref: /vedi CORRELAZIONI CALCOLATE/, sec: /=== CORRELAZIONI CALCOLATE/ },
  ];
  for (const r of REFS) {
    if (r.ref.test(p) && !r.sec.test(p)) fail(name, `I12 riferimento pendente: il testo rimanda a "${r.ref.source}" ma la sezione non è nel payload`);
  }
  for (const t of tablesOf(p)) {
    const ti = t.idx["Titolo"];
    const stopKey = Object.keys(t.idx).find(k => k.startsWith("Stop"));
    // I7 — ogni posizione DETENUTA (Qtà valorizzata) deve avere uno stop (SKHYV senza stop)
    if (t.idx["Qtà"] != null && stopKey) {
      for (const r of t.rows) {
        const tk = r[ti] || "", qty = r[t.idx["Qtà"]] || "", stop = r[t.idx[stopKey]] || "";
        if (/BTP/.test(tk) || !/\d/.test(qty) || qty === "—") continue;   // BTP e non-detenuti esclusi
        if (stop === "—" || stop === "" || !/\d/.test(stop)) fail(name, `I7 ${tk}: posizione detenuta (Qtà ${qty}) SENZA stop di protezione`);
      }
    }
    // I8 — Div% plausibile: >20% su questo universo growth = quasi sempre errore di unità (bug GOOGL 25%)
    if (t.idx["Div%"] != null) {
      for (const r of t.rows) { const v = parseIt(r[t.idx["Div%"]]); if (v != null && (v < 0 || v > 20)) fail(name, `I8 ${r[ti]}: Div% ${r[t.idx["Div%"]]} fuori range [0,20] (errore di unità)`); }
    }
    // I9 — ROE entro una banda larga ma finita: fuori = unità sbagliate
    if (t.idx["ROE"] != null) {
      for (const r of t.rows) { const v = parseIt(r[t.idx["ROE"]]); if (v != null && (v < -150 || v > 400)) fail(name, `I9 ${r[ti]}: ROE ${r[t.idx["ROE"]]} fuori range [-150,400]%`); }
    }
    // I10 — prezzi/supporti mai ≤ 0 nelle tabelle titoli (backstop del gate pipeline lato prompt)
    for (const nm of ["Prezzo", "Supp."]) {
      if (t.idx[nm] != null) { for (const r of t.rows) { const v = parseIt(r[t.idx[nm]]); if (v != null && v <= 0) fail(name, `I10 ${r[ti]}: ${nm} ${r[t.idx[nm]]} ≤ 0`); } }
    }
  }
}

/* ---------- campagne ---------- */
let campaigns = 0;
for (const [scen, mutate] of Object.entries(scenarios)) {
  const data = mutate(clone(baseData));
  const json = JSON.stringify(data);
  // assi UI: tutti i range; cash multipli e diario/testata SOLO sul baseline (S1) per tenere
  // il runtime CI sotto controllo — gli scenari avvelenati testano i dati, non le preferenze
  const cashes = scen === "S1-baseline" ? CASH : [28500];
  for (const range of RANGES) {
    for (const cash of cashes) {
      const variants = scen === "S1-baseline" && range === "m1" && cash === 28500
        ? [{ d: null, h: promptHeader }, { d: DIARY, h: promptHeader }, { d: DIARY, h: null }]
        : [{ d: DIARY, h: promptHeader }];
      for (const v of variants) {
        const store = { pref_range: range };
        if (v.d) store.action_diary = v.d;
        if (v.h) store.prompt_header = v.h;
        const ctx = makeCtx(store);
        vm.runInContext(`DATA=${json}; cashEur=${cash}; recomputeTotals();`, ctx);
        const name = `${scen} range=${range} cash=${cash}${v.d ? "" : " diario=vuoto"}${v.h ? "" : " testata=fallback"}`;
        try {
          checkCampaign(name, ctx, data);
        } catch (e) {
          fail(name, `CRASH: ${e.message}`);
        }
        campaigns++;
      }
    }
  }
}

/* ---------- verdetto ---------- */
if (violations.length) {
  console.error(`\nRED TEAM: ${violations.length} violazioni su ${campaigns} campagne\n`);
  violations.slice(0, 40).forEach(v => console.error("  ✗ " + v));
  if (violations.length > 40) console.error(`  … e altre ${violations.length - 40}`);
  process.exit(1);
}
console.log(`RED TEAM: ${campaigns} campagne (5 scenari dati × stati UI), 16 invarianti — nessuna violazione`);
