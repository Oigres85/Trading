#!/usr/bin/env node
/* ═══ v342 — IL PACCHETTO MACRO COME FILE, PER CHI NON PUO' APRIRE LA PAGINA ══════════════
   Il CEO: "riporti anche tutto ciò che possiamo dal sistema macro cosicché sia tu ad
   acquisire il quadro macro senza che io copi o incolli o apra il repo".
   Il repo e' PUBBLICO: se il pacchetto esiste come file, un assistente lo scarica da solo a
   ogni conversazione e resta fresco perche' la pipeline gira su cron. Niente da incollare.

   ⚠⚠ NON RISCRIVE IL PACCHETTO: lo ESEGUE. Il testo viene da buildCIOText() dentro app.js,
   caricato in una vm col medesimo harness documentato in CLAUDE.md. Una seconda
   implementazione in Node o in Python avrebbe cominciato a divergere dalla prima al primo
   ritocco — e' la classe v161/v207, pagata piu' volte in questo progetto.

   ⚠ La testata attiva e' config/prompt_header_macro.txt: si inietta in localStorage come fa
   il browser, altrimenti il pacchetto uscirebbe con il fallback e provenienzaTestata() lo
   dichiarerebbe (giustamente) come "testata locale".

   ⚠ IL FILE E' PUBBLICO: contiene SOLO il quadro macro. Dalla v341 i pacchetti di titolo,
   settore e portafoglio non esistono piu', quindi non c'e' nessuna posizione qui dentro —
   ed e' un invariante da non perdere: se un domani tornasse un pacchetto col portafoglio,
   NON va scritto in questo file. */
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import vm from "node:vm";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const src = readFileSync(join(ROOT, "assets", "app.js"), "utf8");
const testata = readFileSync(join(ROOT, "config", "prompt_header_macro.txt"), "utf8");
const statoPtf = readFileSync(join(ROOT, "config", "portfolio_state.json"), "utf8");
const seniorCfg = readFileSync(join(ROOT, "config", "senior_analyst.json"), "utf8");

/* il minimo indispensabile perche' app.js si carichi fuori dal browser */
const el = () => ({
  addEventListener() {}, removeEventListener() {}, setAttribute() {}, getAttribute: () => null,
  classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
  style: {}, dataset: {}, hidden: true, value: "", textContent: "", innerHTML: "",
  querySelector: () => el(), querySelectorAll: () => [], closest: () => null,
  appendChild() {}, insertAdjacentHTML() {}, remove() {}, focus() {}, getBoundingClientRect: () => ({}),
});
const ctx = {
  console,
  document: { querySelector: () => el(), querySelectorAll: () => [], getElementById: () => el(),
              createElement: () => el(), addEventListener() {}, body: el(), documentElement: el() },
  localStorage: { getItem: (k) => (k === "prompt_header" ? testata : null), setItem() {}, removeItem() {} },
  window: { addEventListener() {}, matchMedia: () => ({ matches: false }), innerWidth: 1280 },
  navigator: { clipboard: {} },
  fetch: () => Promise.reject(new Error("offline")),
  setInterval: () => 0, clearInterval() {}, setTimeout: () => 0, clearTimeout() {},
  Event: class {}, MutationObserver: class { observe() {} disconnect() {} },
  URL: { createObjectURL: () => "", revokeObjectURL() {} },
};
vm.createContext(ctx);
vm.runInContext(src, ctx, { filename: "app.js" });

/* ⚠ i NaN che la pipeline puo' lasciare nel JSON non sono JSON valido per JSON.parse */
const dati = readFileSync(join(ROOT, "data", "data.json"), "utf8").replace(/\bNaN\b/g, "null");
vm.runInContext(`DATA = ${dati}; if (!DATA.portfolio_state) DATA.portfolio_state = ${statoPtf}; STATO_PTF = DATA.portfolio_state; SENIOR_CFG = ${seniorCfg};`, ctx);

const pacchetto = vm.runInContext("buildCIOText()", ctx);
const pacchettoBreve = vm.runInContext("buildCIOTextBreve()", ctx);

/* ── le tre guardie: un file vuoto o mutilato e' peggio di nessun file, perche' chi lo legge
      non ha modo di accorgersene ── */
if (typeof pacchetto !== "string" || pacchetto.length < 8000) {
  console.error(`✗ pacchetto troppo corto (${(pacchetto || "").length} caratteri): non lo scrivo`);
  process.exit(1);
}
if (!/QUADRO MACRO/.test(pacchetto)) {
  console.error("✗ manca il blocco QUADRO MACRO: non lo scrivo");
  process.exit(1);
}
/* ⚠ e non deve MAI contenere posizioni: il file finisce in un repository pubblico */
for (const spia of ["SITUAZIONE PATRIMONIALE", "IL SUO LIBRO", "quote a carico", "PMC"]) {
  if (pacchetto.includes(spia)) {
    console.error(`✗ il pacchetto contiene "${spia}": e' un dato di portafoglio e questo file e' PUBBLICO`);
    process.exit(1);
  }
}

if (typeof pacchettoBreve !== "string" || pacchettoBreve.length < 4500 || pacchettoBreve.length > 6500 || pacchettoBreve.split("\n").length > 75) {
  console.error(`✗ pacchetto breve fuori misura (${(pacchettoBreve || "").length} caratteri): non lo scrivo`);
  process.exit(1);
}
for (const spia of ["SITUAZIONE PATRIMONIALE", "IL SUO LIBRO", "quote a carico"]) {
  if (pacchettoBreve.includes(spia)) { console.error(`✗ pacchetto breve contiene "${spia}"`); process.exit(1); }
}
/* v565 — registro unico degli indicatori: stessa derivazione della pagina
   (registroIndicatori in app.js), scritto come file pubblico senza posizioni.
   Superfici esterne lo leggono invece di ricostruire conteggi a mano. */
const registro = vm.runInContext("JSON.stringify(registroIndicatori(), null, 1)", ctx);
const registroObj = JSON.parse(registro);
if (!registroObj.denominatori || registroObj.denominatori.schede_visibili < 3
    || registroObj.denominatori.blocchi_macro < 10) {
  console.error("✗ registro indicatori mutilo: non lo scrivo");
  process.exit(1);
}
for (const spia of ["SITUAZIONE PATRIMONIALE", "IL SUO LIBRO", "quote a carico", "PMC"]) {
  if (registro.includes(spia)) {
    console.error(`✗ il registro contiene "${spia}": e' un dato di portafoglio e questo file e' PUBBLICO`);
    process.exit(1);
  }
}
/* v571 — coerenza date/periodi/eventi chiusi fra registro, breve e appendice.
   Il testo lo genera app.js (una derivazione sola): qui si verifica che le
   correzioni arrivino davvero nei file pubblicati, o non si scrive niente.
   - cadenza fed_market: data EFFR (effr.data), non rate_date mensile;
   - nessun implied move su trimestrali chiuse (eventoChiuso);
   - EV/EBITDA con deposito SEC piu' recente del conto: "periodo diverso"
     marcato in breve e appendice. */
{
  const datiObj = JSON.parse(dati);
  const effrData = datiObj.macro?.fedwatch?.effr?.data || null;
  const rateDate = datiObj.macro?.fed_market?.rate_date || null;
  const it = (d) => d ? `${d.slice(8, 10)}/${d.slice(5, 7)}/${d.slice(0, 4)}` : null;
  const schedaFed = (registroObj.schede_visibili || []).find(x => x.chiave === "fed_market");
  if (effrData && schedaFed) {
    if (!String(schedaFed.cadenza || "").includes(it(effrData))) {
      console.error(`✗ cadenza fed_market senza data EFFR ${it(effrData)}: ${schedaFed.cadenza}`);
      process.exit(1);
    }
    if (rateDate && rateDate !== effrData && String(schedaFed.cadenza || "").includes(it(rateDate))) {
      console.error(`✗ cadenza fed_market con rate_date mensile ${it(rateDate)} sotto valore EFFR`);
      process.exit(1);
    }
  }
  const perdite = JSON.parse(vm.runInContext(
    "JSON.stringify(seniorRighe().filter(r => r.eventoChiuso && r.implied).map(r => r.tk))", ctx));
  if (perdite.length) {
    console.error(`✗ implied move su eventi chiusi: ${perdite.join(", ")}`);
    process.exit(1);
  }
  const evDiversi = JSON.parse(vm.runInContext(
    "JSON.stringify(seniorRighe().filter(r => r.evPeriodoDiverso && Number.isFinite(r.evEbitda)).map(r => r.tk))", ctx));
  for (const tk of evDiversi) {
    const rigaBreve = pacchettoBreve.split("\n").find(x => x.startsWith(`- ${tk}:`)) || "";
    const rigaAppendice = pacchetto.split("\n").find(x => x.startsWith(`${tk}: €`)) || "";
    if (!rigaAppendice.includes("periodo diverso") || (rigaBreve && !/AVVISO .* SEC .* non nei fondamentali|periodo diverso/.test(rigaBreve))) {
      console.error(`✗ EV/EBITDA periodo diverso non marcato per ${tk} (breve/appendice)`);
      process.exit(1);
    }
  }
}
/* v578: igiene breve in emit (prima solo appendice): niente NaN/undefined/€-/n,d. */
for (const [nome, re] of [["undefined", /undefined/], ["NaN", /\bNaN\b/], ["euro-negativo", /€-\d/], ["n,d.", /n,d\./], ["prescrizione", /\b(COMPRA|VENDI) ~|stop trailing/i]]) {
  if (re.test(pacchettoBreve)) { console.error(`✗ pacchetto breve contiene ${nome}`); process.exit(1); }
}
writeFileSync(join(ROOT, "data", "indicatori.json"), registro + "\n");
console.log(`✓ data/indicatori.json — ${registroObj.denominatori.schede_visibili} schede visibili, `
  + `${registroObj.denominatori.blocchi_macro} blocchi macro, `
  + `${registroObj.denominatori.sotto_indicatori} sotto-indicatori, `
  + `${registroObj.denominatori.da_classificare} da classificare`);
writeFileSync(join(ROOT, "data", "macro_pack.txt"), pacchetto);
writeFileSync(join(ROOT, "data", "macro_pack_breve.txt"), pacchettoBreve);
console.log(`✓ data/macro_pack.txt — ${pacchetto.length.toLocaleString("it")} caratteri, ${pacchetto.split("\n").length} righe`);
console.log(`✓ data/macro_pack_breve.txt — ${pacchettoBreve.length.toLocaleString("it")} caratteri, ${pacchettoBreve.split("\n").length} righe`);
