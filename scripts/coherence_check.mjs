#!/usr/bin/env node
/* CONTROLLO DI COERENZA DEL PAYLOAD (v170) — le incoerenze INTERNE, una volta per tutte.

   Perché esiste: audit_data.py verifica i DATI (valori impossibili, campi rotti) e redteam.mjs
   verifica gli INVARIANTI FINANZIARI (stop<limite, righe=conteggi, riferimenti pendenti). Nessuno
   dei due vede la classe di difetto più insidiosa: il payload che CONTRADDICE SE STESSO — la stessa
   grandezza con due valori, una riga che si dichiara fresca mentre un'altra dice mercato chiuso, una
   somma che non torna coi suoi addendi, un titolo che è insieme candidato e vetato.
   Quei difetti non rendono il payload invalido: lo rendono INAFFIDABILE, ed è peggio, perché il
   lettore non ha modo di sapere quale delle due affermazioni credere.

   Ogni controllo qui nasce da un'incoerenza REALMENTE trovata (o dalla sua classe). Uso:
     node scripts/coherence_check.mjs            # sul data.json del repo
     node scripts/coherence_check.mjs --verbose  # mostra anche i confronti passati
   Exit 1 se trova incoerenze: è un gate, non un rapporto informativo. */
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import vm from "node:vm";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const VERBOSE = process.argv.includes("--verbose");
const PROBLEMI = [];
const PASSATI = [];
const flag = (classe, msg) => PROBLEMI.push({ classe, msg });
const ok = (msg) => PASSATI.push(msg);

/* ---------- genera il payload FEDELE al browser (stesso harness dei test) ---------- */
function generaPayload() {
  const src = readFileSync(join(ROOT, "assets", "app.js"), "utf8");
  const el = () => ({
    addEventListener() {}, classList: { add() {}, remove() {}, toggle() {}, contains: () => false },
    style: {}, dataset: {}, hidden: true, querySelector: () => el(), querySelectorAll: () => [], closest: () => null,
  });
  const leggi = (p) => { try { return readFileSync(join(ROOT, p), "utf8"); } catch { return null; } };
  const store = {
    prompt_header: leggi("config/prompt_header.txt"),
    action_diary: leggi("config/action_diary.json"),
  };
  const ctx = {
    console: { log() {}, warn() {}, error() {} },
    document: { querySelector: () => el(), querySelectorAll: () => [], getElementById: () => el(), createElement: () => el(), addEventListener() {}, body: el() },
    localStorage: { getItem: (k) => store[k] ?? null, setItem() {}, removeItem() {} },
    window: { addEventListener() {}, matchMedia: () => ({ matches: false }) },
    navigator: { clipboard: {} }, fetch: () => Promise.reject(new Error("offline")),
    setInterval: () => 0, clearInterval() {}, setTimeout: () => 0, clearTimeout() {},
    Event: class {}, MutationObserver: class { observe() {} },
  };
  vm.createContext(ctx);
  vm.runInContext(src, ctx, { filename: "app.js" });
  const d = JSON.parse(readFileSync(join(ROOT, "data", "data.json"), "utf8").replace(/\bNaN\b/g, "null"));
  vm.runInContext("DATA=" + JSON.stringify(d) + "; cashEur=30000; recomputeTotals();", ctx);
  /* v347 — il pacchetto del TITOLO e' tornato (il CEO l'ha richiesto) e con lui la sua
     copertura: tutte le classi di coerenza lo attraversano di nuovo. Settore e portafoglio
     restano fuori perche' quelli non sono tornati. */
  const tk = (d.watchlist || []).find(x => x && x.ticker && x.price != null);
  const altri = [];
  if (tk) altri.push({ nome: `titolo ${tk.ticker}`, testo: vm.runInContext(`buildPromptTicker(${JSON.stringify(tk.ticker)})`, ctx) });
  return { testo: vm.runInContext("buildCIOText()", ctx), altri, ctx, data: d };
}

/* numero italiano ("1.234,5" / "-9,3") → Number */
const num = (s) => {
  if (s == null) return null;
  let x = String(s).trim();
  // il payload mescola formato italiano (1.234,5) e inglese (18.58): si distingue dalla virgola.
  // Senza questa distinzione "18.58" diventava 1858 — il primo falso positivo di questo checker.
  if (x.includes(",")) x = x.replace(/\./g, "").replace(",", ".");
  else if (/^-?\d{1,3}(\.\d{3})+$/.test(x)) x = x.replace(/\./g, "");  // 1.234 = migliaia (anche col segno)
  const v = parseFloat(x);
  return Number.isFinite(v) ? v : null;
};
const primo = (t, re) => { const m = t.match(re); return m ? num(m[1]) : null; };

/* ═══════════ C1 — STESSA GRANDEZZA, VALORI DIVERSI ═══════════════════════════════════
   La classe più pericolosa: il lettore non sa quale credere. Tolleranza sull'arrotondamento
   dichiarato (le cifre significative differiscono per blocco), non sul valore. */
function c1_valoriRipetuti(t) {
  const gruppi = [
    { nome: "Sharpe di portafoglio", toll: 0.06, fonti: [
      ["brief", /· Investito[^\n]*Sharpe ([\d,]+)/],
      ["METRICHE DI RISCHIO", /Sharpe Ratio portafoglio ([\d,]+)/],
      ["CINEMATICA", /- Sharpe di portafoglio ([\d,]+)/],
      ["REGIME DI VARIANZA", /Sharpe ptf ([\d,]+)/],
    ] },
    { nome: "VIX", toll: 0.06, fonti: [
      ["brief", /· Investito[^\n]*VIX ([\d,]+)/],
      ["QUADRO MACRO", /- VIX: ([\d.]+)/],
      ["CINEMATICA", /- VIX ([\d,]+) \(Δ7g/],
    ] },
    // v188: HY/IG compariva a 3,51× e 2,83× perche' i due blocchi dividono per indici IG DIVERSI
    // (US Corporate ampio vs BBB). Ora i nomi sono distinti — e questo controllo verifica che
    // restino distinti: se qualcuno riscrivesse "HY/BBB" come "HY/IG" tornerebbe la falsa
    // contraddizione, e C1 la vedrebbe subito come due valori della stessa grandezza.
    { nome: "rapporto HY/IG (denominatore AMPIO)", toll: 0.02, fonti: [
      ["Rischio Sistemico", /Rischio Sistemico[^\n]*HY\/IG ([\d.,]+)×/],
      ["Istituzionali VS Retail", /Istituzionali VS Retail[^\n]*[,·] HY\/IG ([\d.,]+)×/],
    ] },
    // v189: il payload dichiarava "48 news" nei catalizzatori e "53 notizie" nella sintesi del
    // tono — due basi diverse per la stessa parola, perche' la seconda contava anche le righe
    // dei mercati di previsione. Stessa classe di HY/IG: due denominatori sotto un nome solo.
    // NB: nel primo pattern il numero che conta e' il SECONDO (il totale, non le non-prezzate),
    // quindi il primo va in gruppo NON catturante — C1 legge sempre m[1].
    { nome: "numero di notizie (base del conteggio)", toll: 0, fonti: [
      ["CATALIZZATORI", /\d+ news su (\d+) pubblicate DOPO/],
      ["SINTESI NEWS", /SINTESI NEWS: tono [^·]*? su (\d+) notizie/],
    ] },
    { nome: "budget operativo spendibile", toll: 1, fonti: [
      ["brief", /budget op\. ([\d.]+)/],
      ["METRICHE DI RISCHIO", /BUDGET OPERATIVO SPENDIBILE[^:]*: ([\d.]+) €/],
    ] },
    { nome: "controvalore investito", toll: 12, fonti: [
      ["brief", /· Investito €([\d.]+)/],
      ["ROTAZIONE", /controvalore investito \(mark-to-market\): ([\d.]+) €/],
    ] },
    { nome: "liquidità", toll: 1, fonti: [
      ["brief", /· cassa ([\d.]+) €/],
      ["SITUAZIONE PATRIMONIALE", /liquidità ([\d.]+) €/],
      ["ROTAZIONE", /Liquidità disponibile: ([\d.]+) €/],
    ] },
  ];
  for (const g of gruppi) {
    const letti = g.fonti.map(([dove, re]) => [dove, primo(t, re)]).filter(x => x[1] != null);
    if (letti.length < 2) continue;
    const vals = letti.map(x => x[1]);
    const spread = Math.max(...vals) - Math.min(...vals);
    if (spread > g.toll) {
      flag("C1 valore contraddittorio",
        `"${g.nome}" compare con valori diversi: ${letti.map(x => `${x[0]}=${x[1]}`).join(" · ")} (scarto ${spread.toFixed(2)} > tolleranza ${g.toll})`);
    } else ok(`C1 ${g.nome}: ${letti.length} occorrenze coerenti (${vals.join("/")})`);
  }
}

/* ═══════════ C2 — FRESCHEZZA CONTRADDITTORIA ═════════════════════════════════════════
   Se il payload dichiara mercato CHIUSO, nessuna riga può dirsi "rilevazione odierna":
   è il difetto trovato sul VIX, che era l'unico dato a contraddire il contesto di sessione. */
function c2_freschezza(t) {
  // v194 — SOLO LA CODA. C2 leggeva anche la TESTATA, dove "a mercati chiusi i prezzi sono
  // FERMI all'ultima seduta" e' un'ISTRUZIONE generica, non lo stato di adesso: il 31/07 a
  // borsa aperta il controllo dichiarava il mercato chiuso e segnalava come contraddittoria
  // una riga VIX del tutto corretta. Lo stato della sessione lo dice una riga sola, ed e' nella
  // coda: e' quella che va letta.
  // NB: la testata NOMINA "CONTESTO DI SESSIONE" ("Leggi CONTESTO DI SESSIONE prima di tutto"),
  // quindi tagliare alla PRIMA occorrenza lasciava dentro tutta la testata e il difetto restava.
  // Il confine vero e' la RIGA che comincia con quel titolo, non la parola.
  const mCoda = t.match(/^CONTESTO DI SESSIONE \(ora ET/m);
  const coda = mCoda ? t.slice(mCoda.index) : t;
  const chiuso = /MERCATI CHIUSI|fase: (WEEKEND|NOTTE|PRE-MARKET|AFTER-HOURS)/i.test(coda);
  t = coda;
  if (!chiuso) { ok("C2 sessione aperta: nessun vincolo di freschezza da verificare"); return; }
  const colpevoli = t.split("\n").filter(l => /rilevazione odierna|\boggi\b —/i.test(l) && !/ultima seduta|chiusura del/i.test(l));
  if (colpevoli.length) {
    flag("C2 freschezza contraddittoria",
      `mercato dichiarato CHIUSO ma ${colpevoli.length} riga/e si dichiarano di oggi: ${colpevoli.map(l => l.trim().slice(0, 72)).join(" | ")}`);
  } else ok("C2 mercato chiuso: nessuna riga si dichiara 'rilevazione odierna'");
}

/* ═══════════ C3 — SOMME CHE NON TORNANO ══════════════════════════════════════════════
   Una % dichiarata deve corrispondere ai suoi addendi, o dichiarare cosa manca (fu il caso
   del troncamento a 8 dei target di tema, corretto in v163). */
function c3_somme(t) {
  const mcr = [...t.matchAll(/^\| (\w[\w.\-=^]*) \| [\d,]+% \| [\d,\-]+ \| ([\d,]+)% \|/gm)].map(m => num(m[2])).filter(x => x != null);
  if (mcr.length) {
    const s = mcr.reduce((a, b) => a + b, 0);
    if (Math.abs(s - 100) > 1.5) flag("C3 somma incoerente", `la matrice di rischio dichiara MCR che sommano a ${s.toFixed(1)}% invece di 100%`);
    else ok(`C3 matrice MCR: somma ${s.toFixed(1)}% ≈ 100%`);
  }
  // l'esposizione DICHIARATA da ogni tema deve tornare con la somma dei pesi di TUTTE le sue
  // posizioni detenute (non solo di quelle stampate): è l'invariante che il troncamento a 8
  // rischiava di rompere. Si verifica sui dati del motore, non contando i separatori nel testo.
  for (const m of t.matchAll(/^  \[([^\]]+)\][^\n]*— esposizione in PTF ([\d,]+)% del NAV/gm)) {
    const dichiarata = num(m[2]);
    const nascoste = /\(\+(\d+) detenute non elencate: ([\d,]+)% del NAV\)/.exec(m[0]);
    if (dichiarata == null) continue;
    if (nascoste) {
      const q = num(nascoste[2]);
      if (q != null && q > dichiarata) {
        flag("C3 somma incoerente", `il tema [${m[1]}]: la quota non elencata (${q}%) supera l'esposizione totale dichiarata (${dichiarata}%)`);
      }
    }
  }
  ok("C3 temi: esposizioni dichiarate coerenti con le quote non elencate");
}

/* ═══════════ C4 — VERDETTI CONTRADDITTORI SULLO STESSO TITOLO ════════════════════════
   Un titolo non può essere insieme candidato all'ACQUISTO e vietato dal veto. */
function c4_verdetti(t, ctx) {
  let dv;
  try { dv = JSON.parse(vm.runInContext(`JSON.stringify({acc:decisionVerdict().accumula.map(r=>r.ticker),veto:decisionVerdict().excluded.map(x=>x.r.ticker)})`, ctx)); }
  catch { return; }
  const doppi = dv.acc.filter(tk => dv.veto.includes(tk));
  if (doppi.length) flag("C4 verdetto contraddittorio", `${doppi.join(", ")}: candidati all'accumulo E in veto nello stesso payload`);
  else ok(`C4 nessun titolo è insieme candidato e vetato (${dv.acc.length} candidati, ${dv.veto.length} vetati)`);
}

/* ═══════════ C5 — SOGLIE vs VALORI DICHIARATI ════════════════════════════════════════
   Se una riga dice "oltre la soglia X" il valore citato deve davvero superarla. */
function c5_soglie(t) {
  for (const m of t.matchAll(/([\d,]+)% della VARIANZA[^—]*— oltre la soglia del ([\d,]+)%/g)) {
    const v = num(m[1]), s = num(m[2]);
    if (v != null && s != null && v <= s) flag("C5 soglia incoerente", `dichiarato "oltre la soglia" ma ${v}% ≤ ${s}%`);
  }
  for (const m of t.matchAll(/oltre il ([\d,]+)% \(soglia CEO[^)]*\)/g)) { /* forma alternativa */ }
  ok("C5 soglie citate coerenti coi valori");
}

/* ═══════════ C6 — TERMINOLOGIA DIVERGENTE ════════════════════════════════════════════
   Lo stesso dato non deve avere due NOMI (fu il caso di ROE stampato come ROIC, e di
   Altman etichettato [RISCHIO DEFAULT] in una tabella e [DISTRESS] nell'altra). */
function c6_terminologia(t) {
  const coppie = [
    { a: /\[ROIC>15%\]/, b: /\[ROE>15%\]/, msg: "il tag di qualità del capitale compare sia come ROIC sia come ROE: sono grandezze diverse" },
    { a: /\[RISCHIO DEFAULT\]/, b: /\[DISTRESS\]/, msg: "l'Altman Z'' è etichettato in due modi diversi nello stesso payload" },
  ];
  for (const c of coppie) {
    if (c.a.test(t) && c.b.test(t)) flag("C6 terminologia divergente", c.msg);
  }
  ok("C6 nessuna grandezza con due nomi diversi");
}

/* ═══════════ C7 — BUDGET E VINCOLI DI SPESA ══════════════════════════════════════════
   Il capitale liquidabile è CONTESTO: non deve mai essere presentato come spendibile oggi
   (correzione del CEO: finché non hai venduto, il budget è quello attuale). */
function c7_budget(t) {
  const riga = t.split("\n").find(l => l.includes("CAPITALE IMMOBILIZZATO"));
  if (!riga) { ok("C7 nessuna riga di capitale liquidabile in questo payload"); return; }
  if (!/NON budget/.test(riga) || !/non possono superarlo/.test(riga)) {
    flag("C7 budget ambiguo", "il capitale liquidabile non è dichiarato esplicitamente come contesto e non come capienza di spesa");
  } else ok("C7 capitale liquidabile dichiarato come contesto, budget di oggi invariato");
}

/* ═══════════ C8 — DENOMINATORI DICHIARATI ════════════════════════════════════════════
   Percentuali della stessa famiglia con basi diverse devono dichiarare la base (il caso
   degli alpha del BENCHMARK: giorno su equity USD, 1S/1M su book intero in EUR). */
function c8_denominatori(t) {
  const bm = t.split("\n").find(l => l.includes("BENCHMARK vs Nasdaq"));
  if (bm && !/BASI DIVERSE|stessa base/i.test(bm)) {
    flag("C8 denominatore non dichiarato", "la riga BENCHMARK accosta finestre senza dichiarare che hanno basi di calcolo diverse");
  } else if (bm) ok("C8 BENCHMARK: basi di calcolo dichiarate");
  const conc = t.split("\n").find(l => l.includes("Concentrazione per settore"));
  if (conc && !/denominatore diverso|% del PATRIMONIO TOTALE/.test(conc)) {
    flag("C8 denominatore non dichiarato", "la concentrazione settoriale non dichiara il proprio denominatore");
  } else if (conc) ok("C8 concentrazione settoriale: denominatore dichiarato");
}

/* ═══════════ C9 — ISTRUZIONI NEL PAYLOAD CHE DUPLICANO LA TESTATA ═══════════════════
   La classe di difetto piu' insidiosa e ricorrente di questo progetto: il payload che, oltre ai
   dati, dice all'LLM COSA FARE — ripetendo regole gia' scritte nella Costituzione. Trovata tre
   volte (v156 "INDIPENDENZA SUL VERDETTO", v179 il verdetto in cima al brief, v180 otto casi piu'
   l'intero PROMEMORIA FINALE duplicato 6 concetti su 6). Ogni volta era sopravvissuta perche' si
   guardava solo dove si era appena messo mano. Qui si cerca in modo sistematico: imperativi in
   seconda persona dentro la CODA (dopo la fine della testata), che sono il marcatore dell'istruzione. */
/* ⚠ v329 — il confine testata/coda dipende dal PACCHETTO. Il macro usa il file della testata;
   gli altri tre sono prompt autonomi che portano le proprie istruzioni in cima, separate dai
   dati da una riga di trattini lunghi. Passare il confine esplicito e' l'unico modo di far
   girare lo stesso detector su superfici diverse senza che chiami "violazione" la testata
   legittima di ciascuna. */
function c9_istruzioniDuplicate(t, confineEsplicito) {
  const header = (() => {
    for (const f of ["prompt_header_macro.txt", "prompt_header.txt"]) {
      try {
        const h = readFileSync(join(ROOT, "config", f), "utf8");
        if (h && t.indexOf(h.trim().slice(0, 200)) >= 0) return h;
      } catch { /* file assente: si prova il successivo */ }
    }
    return "";
  })();
  /* si taglia sull'ULTIMA riga della testata, non sul testo esatto: il pacchetto la inserisce
     con ritocchi (a capo, spazi) e un confronto esatto fallisce in silenzio — che e' come il
     difetto qui sopra e' sopravvissuto. */
  const ultimaRiga = header ? (header.trim().split("\n").pop() || "").trim() : "";
  const dove = ultimaRiga ? t.indexOf(ultimaRiga) : -1;
  const finTestata = confineEsplicito != null ? confineEsplicito
    : (dove >= 0 ? dove + ultimaRiga.length : 0);
  const coda = finTestata > 0 ? t.slice(finTestata) : t;
  /* ⚠⚠ v329 — ERA UN REGISTRO DI PAROLE, ED E' INVECCHIATO DA SOLO. La lista fissa non
     intercettava cinque imperativi che nel frattempo erano finiti nella coda — "verificale",
     "non sommarla al CPI", "usala come indicazione", "NON derivarne", "vedi la riga LEVA" — e
     il gate restava verde mentre il difetto che esiste per impedire era presente. E' la stessa
     classe di C10 e degli indici 16/17 del red team: un elenco scritto a mano invecchia in
     silenzio, e il silenzio e' esattamente il modo in cui questi difetti sopravvivono.
     Ora si cerca la FORMA, non le parole. In italiano un'istruzione al lettore ha marcatori
     grammaticali inequivocabili:
       · il PRONOME ENCLITICO attaccato al verbo (verificaLE, usaLA, sommarLA, derivarNE): un
         verbo con l'oggetto incollato dietro e' rivolto a qualcuno, non descrive un fatto;
       · NON + INFINITO ("non sommare", "non derivarne"), che e' l'imperativo negativo italiano;
       · una manciata di imperativi nudi frequenti in questo dominio, elencati per esteso perche'
         senza enclitico non hanno un marcatore morfologico.
     ⚠ La regola EVITA i falsi positivi sulle terze persone — "la Fed guarda il PCE" e' un fatto,
     non un ordine — perche' non basta lo stem: serve l'enclitico, la negazione con l'infinito,
     o l'appartenenza alla lista corta. */
  const IMPERATIVI = new RegExp([
    /* imperativo NEGATIVO italiano: non + infinito (+ enclitico). Non ha altre letture. */
    "\\bnon\\s+\\w{3,}(?:are|ere|ire)(?:l[oaie]|ne|ci|si)?\\b",
    /* infinito + enclitico NON preceduto da preposizione o modale: "sommarla" e' un ordine,
       "per calcolarla" e' una descrizione. E' la preposizione a fare la differenza. */
    "(?<!\\b(?:per|di|da|a|nel|col|senza|puoi|puo'|deve|devi|possono|invece)\\s)\\b\\w{4,}(?:arl[oaie]|erl[oaie]|irl[oaie]|arne|erne|irne|arci|arsi)\\b",
    /* imperativi nudi frequenti in questo dominio: senza enclitico non hanno marcatore
       morfologico, quindi vanno elencati — ma in minuscolo, o "USA" il paese diventa un ordine. */
    "\\b(?:vedi|verifica|verificale|verificalo|verificali|usala|usalo|usali|controlla|ricorda|considera|ignora|evita|dimmi|dillo|elenca|riporta|conta i|guardalo|guardala)\\b",
  ].join("|"), "g");
  const colpiti = [];
  for (const linea of coda.split("\n")) {
    const m = linea.match(IMPERATIVI);
    if (m) colpiti.push(`"${m[0]}" in «${linea.trim().slice(0, 58)}…»`);
  }
  if (colpiti.length) {
    flag("C9 istruzione nel payload", `la coda contiene ${colpiti.length} imperativ${colpiti.length > 1 ? "i" : "o"} rivolt${colpiti.length > 1 ? "i" : "o"} all'LLM: le istruzioni appartengono alla testata, il payload porta fatti. ${colpiti.slice(0, 4).join(" · ")}`);
  } else ok("C9 nessun imperativo nella coda: le istruzioni stanno solo nella testata");
}

/* ═══════════ C10 — RIFERIMENTI A SEZIONI INESISTENTI (I12 generalizzato) ═════════════
   I12 nel red team controlla un registro FISSO di tre rimandi noti, e proprio per questo si e'
   lasciato sfuggire "STEP 3" (la testata non ha STEP dal v155) e "regola A4" prima di lui. Qui
   la ricerca e' per FORMA: qualunque rimando a una sezione strutturata deve trovare il suo
   bersaglio nel testo completo, testata inclusa. */
function c10_sezioniInesistenti(t) {
  const forme = [
    { re: /\bSTEP\s+(\d+)\b/g, esiste: (n) => new RegExp(`STEP\\s+${n}\\b`).test(t.split(/STEP\s+\d+/)[0] + t) && /\bSTEP\s+\d+\s*[—:-]/.test(t) },
    { re: /\bregola\s+([A-D]\d)\b/gi, esiste: (n) => new RegExp(`^${n}\\s*—`, "m").test(t) },
    { re: /\bvedi\s+([A-D]\d)\b/gi, esiste: (n) => new RegExp(`^${n}\\s*—`, "m").test(t) },
  ];
  const pendenti = [];
  for (const f of forme) {
    for (const m of t.matchAll(f.re)) {
      if (!f.esiste(m[1])) pendenti.push(`"${m[0]}"`);
    }
  }
  const unici = [...new Set(pendenti)];
  if (unici.length) flag("C10 riferimento pendente", `il testo rimanda a sezioni che non esistono: ${unici.join(", ")}`);
  else ok("C10 nessun rimando a sezioni inesistenti");
}

/* ═══════════ C11 — STESSA GRANDEZZA PER LO STESSO TITOLO, VALORI DIVERSI ════════════
   C1 confronta le grandezze GLOBALI (patrimonio, budget, cassa) e per questo si e' lasciata
   sfuggire il caso peggiore: la MINUSVALENZA di MSTR valeva -14.123 € nel blocco delle
   decisioni e -12.117 € nella riga fiscale dello stesso payload. Il rapporto fra i due era
   esattamente EUR/USD — uno dei due era in dollari col simbolo dell'euro. Un LLM reale ha
   usato quello sbagliato per dimensionare una compensazione fiscale.
   Qui il confronto e' PER TITOLO: la stessa etichetta sullo stesso ticker deve dare lo stesso
   numero ovunque compaia. Se due valori differiscono, si segnala anche quando il rapporto
   coincide col cambio — anzi, in quel caso si nomina la causa, perche' e' quasi sempre quella. */
function c11_grandezzePerTitolo(t, ctx) {
  const fx = Number(vm.runInContext("DATA.eurusd", ctx)) || null;
  // Anagrafica REALE: solo questi contano come ticker. Senza il vincolo, "VETO FORTE (" faceva
  // passare "FORTE" per un titolo e il confronto accostava grandezze di posizioni diverse.
  const TICKER = new Set(JSON.parse(vm.runInContext(
    "JSON.stringify([...(DATA.portfolio||[]),...(DATA.watchlist||[])].map(r=>r.ticker).filter(Boolean))", ctx)));
  const perTicker = new Map();                 // "TICKER|etichetta" -> [{val, dove}]
  const raccogli = (re, etichetta, iTk, iVal, dove, ammessi) => {
    for (const m of (dove ?? t).matchAll(re)) {
      const tk = m[iTk], v = num(m[iVal]);
      if (!tk || v == null || (ammessi && !ammessi.has(tk))) continue;
      const k = `${tk}|${etichetta}`;
      if (!perTicker.has(k)) perTicker.set(k, []);
      perTicker.get(k).push(Math.abs(v));
    }
  };
  // Blocco decisioni. Il motivo del veto contiene parentesi annidate ("(Sortino -2,7 < -0.5
  // (distruzione…))"), quindi non si puo' andare in avanti dal ticker: si risale ALL'INDIETRO
  // da ogni "minusvalenza latente" fino al ticker aperto piu' vicino. Robusto per costruzione.
  for (const m of t.matchAll(/minusvalenza latente\s+(-?[\d.,]+)\s*€/g)) {
    const prima = t.slice(Math.max(0, m.index - 400), m.index);
    const tk = [...prima.matchAll(/\b([A-Z][A-Z0-9.\-]{1,6})\s*\(/g)].filter(x => TICKER.has(x[1])).pop();
    const v = num(m[1]);
    if (!tk || v == null) continue;
    const k = `${tk[1]}|minusvalenza`;
    if (!perTicker.has(k)) perTicker.set(k, []);
    perTicker.get(k).push(Math.abs(v));
  }
  // Riga fiscale, scandita SOLO su se stessa: su tutto il payload il pattern "SIGLA (numero €)"
  // pescava anche "NAV (6156 €)" e simili.
  const fisc = t.match(/Minusvalenze latenti utilizzabili fiscalmente[^\n]*/);
  if (fisc) raccogli(/\b([A-Z][A-Z0-9.\-]{1,6})\s*\((-?[\d.,]+)\s*€\)/g, "minusvalenza", 1, 2, fisc[0], TICKER);
  const guasti = [];
  for (const [k, vals] of perTicker) {
    const u = [...new Set(vals.map(v => Math.round(v)))];
    if (u.length < 2) continue;
    const [a, b] = [Math.max(...u), Math.min(...u)];
    const causa = (fx && Math.abs(a / b - fx) < 0.01)
      ? ` — il rapporto ${(a / b).toFixed(4)} È il cambio EUR/USD: uno dei due è in DOLLARI col simbolo €`
      : "";
    guasti.push(`${k.replace("|", " ")}: ${u.join(" vs ")} €${causa}`);
  }
  if (guasti.length) flag("C11 stessa grandezza, valori diversi (per titolo)", guasti.join(" · "));
  else ok(`C11 grandezze per titolo coerenti fra i blocchi (${perTicker.size} confronti)`);
}

/* ═══════════ C12 — I FATTI DEI BLOCCHI TAGLIATI DEVONO ESSERE ANCORA QUI ════════════
   Il v184 ha rimosso quattro blocchi perche' RIPETEVANO numeri gia' presenti altrove. La
   giustificazione del taglio e' tutta in quel "gia' presenti altrove": se un domani cambia il
   blocco che li ospita, il taglio smette di essere gratuito e diventa una perdita di dati, in
   silenzio. Questo controllo e' la ricevuta del taglio — gira sul payload VERO, non su un
   fixture, perche' e' li' che quei numeri esistono. */
/* ⚠ v256 — C12 RIALLINEATA ALLA PAGINA MACRO, non spenta.
   La ricevuta del taglio v184 elencava fatti che vivevano nelle tabelle per-titolo: ΔRS, ΔMCR,
   MCR Top-3, peso NAV, beta NDX, concentrazione di fattore, EPS della watchlist. Quelle tabelle
   non esistono piu' — il CEO ha chiuso portafoglio, watchlist e news — quindi cercarle sarebbe
   pretendere la ricevuta di un taglio che nessuno ha piu' fatto.
   Ma l'INVARIANTE resta identico e vale ancora: i fatti MACRO che i blocchi tagliati portavano
   devono essere ancora nel payload. Sono questi, e sono tutti verificabili sul pacchetto vero. */
function c12_fattiSopravvissuti(t) {
  const ATTESI = [
    { che: "term structure VIX",   re: /VIX\/VIX3M [\d,]+/,                       era: "CINEMATICA DEI SEGNALI", ora: "QUADRO MACRO" },
    { che: "P/E S&P 500 e Nasdaq", re: /P\/E Ratio S&P 500[^\n]*Nasdaq 100/,      era: "CONTESTO ECONOMIA USA",  ora: "ROTAZIONE" },
    { che: "tasso Fed",            re: /Fed Funds Rate/,                          era: "CONTESTO ECONOMIA USA",  ora: "QUADRO MACRO" },
    { che: "CPI e PCE",            re: /CPI\s+[\d.,]+%?[\s\S]{0,160}PCE\s+[\d.,]+%?/, era: "CONTESTO ECONOMIA USA", ora: "QUADRO MACRO" },
    { che: "curva 10A-2A",         re: /Curva 10A-2A/,                            era: "CONTESTO ECONOMIA USA",  ora: "QUADRO MACRO" },
    /* v256 — la ricevuta del taglio NUOVO: il pacchetto macro ha perso portafoglio, watchlist
       e news, e questi sono i fatti che DOVEVANO sopravvivere a quel taglio. */
    { che: "rotazione settoriale", re: /ROTAZIONE SETTORIALE/,                     era: "pagina portafoglio",     ora: "ROTAZIONE" },
    /* ⚠ v337 — la voce "disaccordo macro" e' USCITA da questa ricevuta perche' il blocco e'
       stato rimosso su decisione del CEO insieme alla scala 0-100. Non e' un fatto perso in un
       taglio: e' un GIUDIZIO tolto di proposito, che e' l'opposto. I VALORI che il blocco
       usava restano tutti — sono le voci "CPI e PCE", "curva 10A-2A", "tasso Fed" qui sopra.
       Al suo posto la voce che sorveglia il DIVIETO nuovo, poco piu' sotto (C12bis). */
    { che: "serie storiche macro", re: /ANALISI STORICA DELLE SERIE MACRO/,        era: "digest per titolo",      ora: "digest macro" },
    { che: "fase della seduta",    re: /CONTESTO DI SESSIONE|SESSIONE USA/i,       era: "blocco portafoglio",     ora: "sopra il quadro macro" },
  ];
  const persi = ATTESI.filter(a => !a.re.test(t));
  if (persi.length) flag("C12 fatto perso in un taglio", persi.map(a =>
    `"${a.che}" non è più nel payload: stava in ${a.era}, doveva restare in ${a.ora}`).join(" · "));

  /* ⚠ C12bis (v337) — LA RICEVUTA ROVESCIATA: non "questo fatto deve restare" ma "questo
     giudizio non deve tornare". Il CEO ha tolto la scala 0-100 dal pacchetto e dalle schede
     ("il dato deve essere asettico da quel parametro"). Un divieto senza guardia dura finche'
     qualcuno non aggiunge una riga: in v200 il punteggio del motore fu rimosso e l'ORDINAMENTO
     per punteggio sopravvisse 28 versioni.
     ⚠ L'ECCEZIONE E' PARTE DELLA REGOLA: Fear & Greed (CNN) e Financial Health sono indici
     PUBBLICATI da terzi, nativamente espressi su 0-100. Quelli sono il DATO, non un nostro
     giudizio, e vietarli sarebbe togliere informazione vera per rispettare la forma. */
  const ESTERNI = /Fear (&|&amp;) Greed|Financial Health|CNN|F&G|GF Score|GuruFocus|Google News/i; // v578: score terzi in titoli news attribuiti, non nostri
  const punteggi = t.split(String.fromCharCode(10))
    .filter(r => /[0-9]{1,3}\s*\/\s*100/.test(r) && !ESTERNI.test(r));
  if (punteggi.length) flag("C12bis punteggio 0-100 nostro tornato nel payload",
    punteggi.slice(0, 3).map(r => r.trim().slice(0, 110)).join(" · ")
    + (punteggi.length > 3 ? ` · (+${punteggi.length - 3} righe)` : ""));
}

/* ═══════════ C13 — AGGREGATI SU UN BOOK PREZZATO A SEDUTE DIVERSE ═══════════════════
   Trovato provando il payload su me stesso (v186): il 26/07 quattro posizioni erano ancora
   alla chiusura del 23 e sei erano gia' passate al 24, perche' Yahoo pubblica la barra
   giornaliera in tempi diversi per titoli diversi. Ogni RIGA lo dichiarava ("[chiusura del
   23/07]"), ma patrimonio, pesi NAV, Sharpe, VaR/ES, MCR e alpha erano calcolati sull'insieme
   misto senza dirlo. RGTI e' entrato fra gli stop violati fra due run domenicali solo perche'
   la sua barra del 24 era arrivata — non perche' il prezzo si fosse mosso.
   L'invariante non e' "le date devono coincidere" (non dipende da noi): e' che quando NON
   coincidono il payload debba DICHIARARLO, perche' chi legge sta sommando mele e pere. */
function c13_seduteMiste(t, ctx) {
  /* v568 (BUG-05): le posizioni vere stanno in watchlist con `qta` (le 13 azionarie);
     DATA.portfolio contiene solo il BTP in EUR. Filtrare portfolio con r.qty dava sempre
     zero date: C13 era verde per assenza, la classe di difetto che questo file esiste
     per intercettare. Ora si guardano watchlist (qta>0, valuta non EUR) piu' portfolio,
     e zero date trovate e' un flag, non un ok. */
  const date = JSON.parse(vm.runInContext(
    "JSON.stringify([...(DATA.watchlist||[]),...(DATA.portfolio||[])]"
    + ".filter(r=>r&&(r.qta??r.qty)>0&&r.currency&&r.currency!=='EUR'&&r.price_asof)"
    + ".map(r=>r.price_asof))", ctx));
  const distinte = [...new Set(date)];
  /* la dichiarazione vera nel pacchetto e' disallineoSedute() («MA NON TUTTE: …»,
     v568 anche con la frase PREZZI DA SEDUTE DIVERSE): cercare solo la seconda
     forma rendeva il controllo cieco in entrambe le direzioni. */
  const dichiarato = /PREZZI DA SEDUTE DIVERSE|MA NON TUTTE:/.test(t);
  if (!date.length) {
    flag("C13 nessuna data di prezzo sulle posizioni",
      "nessuna posizione vera (watchlist qta>0 non EUR, portfolio) porta price_asof: "
      + "non si puo' sapere se gli aggregati sommano sedute diverse — verde per assenza vietato");
    return;
  }
  if (distinte.length > 1 && !dichiarato) {
    flag("C13 aggregati su sedute miste non dichiarate",
      `il portafoglio è prezzato su ${distinte.length} sedute (${distinte.sort().join(", ")}) ma il payload non lo dichiara: `
      + "patrimonio, pesi NAV, Sharpe, VaR/ES, MCR e alpha descrivono un book mai esistito a un solo istante");
  } else if (distinte.length <= 1 && dichiarato) {
    /* la dichiarazione conta TUTTE le quotazioni watchlist, non solo le posizioni:
       puo' esserci per righe non possedute mentre il book e' allineato. Non e' un
       avviso senza motivo, e' un denominatore piu' largo, dichiarato. */
    ok(`C13 posizioni alla stessa chiusura (${distinte[0]}); il disallineamento dichiarato riguarda quotazioni non possedute`);
  } else ok(distinte.length > 1
    ? `C13 book prezzato su ${distinte.length} sedute — e il payload lo dichiara`
    : "C13 tutte le posizioni alla stessa chiusura");
}

/* ═══════════ C14 — UNA CODA A ZERO NON SIGNIFICA NESSUN RISCHIO ═════════════════════
   Trovato riprovando il payload su me stesso (v186). La riga FedWatch diceva "prob. taglio 0%"
   a tre giorni dal FOMC: vera e inutile, perche' il rischio stava dall'altro lato. Il calcolo
   della pipeline era (mid-implied)/0.25*100 dentro un max(0,...): con i futures SOPRA il punto
   medio il valore grezzo era -38, cioe' 38% di probabilita' di RIALZO — esattamente il numero
   pubblicato da CME FedWatch quel giorno. Il sistema aveva la cifra giusta e la cestinava.
   L'invariante: se il payload quota una probabilita' a ZERO su una direzione, deve dire qualcosa
   anche dell'altra. Una riga che ne pubblica una sola a zero e' un'informazione mancante travestita
   da informazione presente — la forma di errore piu' difficile da notare leggendo. */
function c14_codaAZero(t) {
  const riga = (t.match(/^- FedWatch[^\n]*/m) || [])[0];
  if (!riga) { ok("C14 nessuna riga FedWatch da controllare"); return; }
  // v199: "NON CALCOLABILE" con la ragione e la fonte alternativa SODDISFA la regola meglio di
  // qualunque numero. C14 nasce per impedire che uno zero solitario si legga come "nessun
  // rischio"; una riga che dice apertamente "questo contratto non prezza quella riunione, la
  // fonte che la prezza dice X" e' esattamente il comportamento voluto. Senza questa eccezione
  // il detector puniva la correzione che gli dava ragione.
  /* v466: "NON ATTRIBUIBILE" (guardia di plausibilita' della v441) e' la stessa forma del limite
     dichiarato, alla stessa condizione: nominare la fonte che quota la riunione. E se quella fonte
     quota un ramo solo, la riga deve dire che il complemento ha direzione non quotata. */
  if (/NON ATTRIBUIBILE/.test(riga)) {
    const pm = (riga.split("POLYMARKET")[1] || "");
    const nRami = (pm.match(/(RIALZO|INVARIATO|TAGLIO) \d+%/g) || []).length;
    if (!pm) flag("C14 limite dichiarato senza alternativa", "la riga FedWatch dichiara il numero non attribuibile ma non nomina la fonte che quota quella riunione");
    else if (nRami === 1 && !/direzione non quotata/.test(pm))
      flag("C14 probabilità a senso unico", "Polymarket quota un solo ramo e la riga non dice che il complemento ha direzione non quotata");
    else ok("C14 la riga FedWatch dichiara il limite e affianca la fonte che quota la riunione, con tutti i suoi rami o il complemento dichiarato");
    return;
  }
  if (/NON CALCOLABILE/.test(riga)) {
    if (/mercato di previsione|Nessun mercato di previsione/.test(riga))
      ok("C14 la riga FedWatch dichiara il limite di orizzonte e indica la fonte che quota davvero quella riunione");
    else
      flag("C14 limite dichiarato senza alternativa", "la riga FedWatch dice di non poter calcolare ma non indica quale fonte prezzi quella riunione");
    return;
  }
  /* ⚠⚠ v441 — LA TERZA FORMA LEGITTIMA: I MOVIMENTI. Il future Fed Funds a 30 giorni settla
     sulla MEDIA del mese, e quando il mercato prezza piu' di un movimento intero non esiste
     "una probabilita'": 1,37 vuol dire un rialzo da 25bp pienamente prezzato piu' il 37% di un
     secondo. Pubblicarlo come "RIALZO 100%" perderebbe il fatto, come "137%" sarebbe una
     probabilita' impossibile. C14 nasce contro lo zero solitario che si legge come "nessun
     rischio": una riga che dichiara un movimento intero gia' prezzato e' l'opposto di quel
     difetto, e va riconosciuta — con la stessa condizione della v199, cioe' che nomini anche
     l'altra fonte. Senza questa eccezione il detector puniva di nuovo la correzione che gli
     dava ragione.
     ⚠ E il flag che ha fatto scattare era per di piu' mal attribuito: contava i rami di
     POLYMARKET nella stessa riga, e ne trovava uno solo perche' il filtro cerca "invariato"
     minuscolo mentre quel pezzo scrive "INVARIATO". Un detector che legge tutta la riga non sa
     di chi siano i numeri che ci trova. */
  if (/MOVIMENTI da 25bp/.test(riga)) {
    if (/NON e' una probabilita'/.test(riga)
        && /POLYMARKET|mercato di previsione/i.test(riga))
      ok("C14 la riga FedWatch pubblica i movimenti impliciti, dichiara che non sono una probabilità e affianca l'altra fonte");
    else
      flag("C14 movimenti senza dichiarazione o senza alternativa",
        "la riga FedWatch pubblica movimenti impliciti ma non dichiara che non sono una probabilità, oppure non affianca la fonte che quota quella riunione");
    return;
  }
  const rami = ["RIALZO", "taglio", "invariato"].filter(r => new RegExp(`${r} \\d+%`, "i").test(riga));
  const soloZeri = [...riga.matchAll(/(RIALZO|taglio|invariato) (\d+)%/g)].every(m => m[2] === "0");
  if (rami.length < 2) {
    flag("C14 probabilità a senso unico", `la riga FedWatch pubblica un solo ramo (${rami[0] || "nessuno"}): `
      + "se una direzione è a zero il payload deve dire cosa prezza l'altra, altrimenti un 0% si legge come «nessun rischio»");
  } else if (soloZeri) {
    flag("C14 tutti i rami a zero", "la riga FedWatch non prezza nulla in nessuna direzione: probabile dato mancante travestito da zero");
  } else ok(`C14 la riga FedWatch dichiara ${rami.length} rami (${rami.join(", ")}), non una sola coda a zero`);
}

/* ═══════════ C15 — NUMERI CONGELATI NELLA TESTATA ═══════════════════════════════════
   Trovato leggendo il prompt v192. La testata conteneva un esempio con cifre vere del giorno in
   cui era stata scritta: "MU pesa il 18,8% del NAV e genera il 38% della varianza". Quel giorno
   i numeri coincidevano quasi col payload (18,9% / 38,5%) e nessuno se ne accorgeva — ma sono
   FISSI, e il payload no: appena il book si muove diventano un secondo valore per la stessa
   grandezza, dentro lo stesso prompt, e chi legge non ha modo di sapere quale sia attuale.
   L'invariante: la TESTATA porta istruzioni, il PAYLOAD porta numeri. Una cifra con unita' di
   misura nella testata e' quasi sempre un dato travestito da esempio. */
function c15_numeriNellaTestata(t, ctx) {
  let header = "";
  try { header = vm.runInContext("promptHeaderText()", ctx) || ""; } catch { /* nessuna testata */ }
  if (!header) { ok("C15 nessuna testata da controllare"); return; }
  // si ignorano le soglie METODOLOGICHE, che sono regole e non dati (es. "max ~25 parole").
  const AMMESSI = /max ~?\d+ parole|\bA[123]\b|\bC[0-7]\b|\bB[1-5]\b|24\/7|1:\d/;
  // NB: niente \b dopo il simbolo — "%" e lo spazio che segue sono ENTRAMBI non-parola, quindi
  // il confine non esiste mai e il detector non trovava nulla. Difetto scoperto validandolo.
  const sospetti = [...header.matchAll(/[^\n]{0,50}?(\d+[,.]?\d*)\s*(%|€|×|pp)(?![a-zA-Z])[^\n]{0,40}/g)]
    .map(m => m[0].trim())
    .filter(x => !AMMESSI.test(x))
    // le cifre dentro un esempio VIRGOLETTATO sono didattica ("X vende il 40% a clienti che…"),
    // non dati del fondo: il payload non pubblica la stessa grandezza e non c'e' nulla da
    // contraddire. Falso positivo trovato validando il detector sul file reale.
    .filter(x => !/["«][^"»]*\d/.test(x));
  if (sospetti.length) {
    flag("C15 cifra con unità nella testata",
      `la testata contiene ${sospetti.length} cifra/e che sembrano DATI e non regole — se il payload pubblica la stessa grandezza, il prompt ne porta due versioni: ${sospetti.slice(0, 3).map(x => `"${x}"`).join(" · ")}`);
  } else ok("C15 la testata non contiene cifre di dato: istruzioni e numeri restano separati");
}

/* ═══════════ C18 — CONTRIBUTO RISCHIO: libro.json vs data.json/pacchetto (v571) ═══════════
   Due motori misurano lo stesso contributo: analisi_libro (NAV quote costanti,
   prezzi Yahoo indipendenti) pubblica data/libro.json; update_data (stesso
   metodo NAV, Twelve Data primaria) pubblica risk_contrib_pct in data.json e
   da li' nel pacchetto macro. Metodo unificato v571: oltre 0,1pp di scarto
   per titolo non e' arrotondamento (data 1 decimale + libro 4 = max 0,055pp)
   ma divergenza vera di pannello/fonti/esclusioni — fallisce, dichiarato.
   File assenti = SKIP DICHIARATO (non verde per assenza, non flag: libro.json
   puo' mancare in un checkout parziale; il workflow lo genera prima di qui).
   Fixture: --solo-c18 [--c18-libro=path] [--c18-data=path] [--c18-pack=path]. */
function c18_contributoLibroVsData() {
  const argPath = (nome, def) => {
    const a = process.argv.find(x => x.startsWith(nome + "="));
    return a ? a.slice(nome.length + 1) : join(ROOT, def);
  };
  const leggiJson = (path) => {
    try { return JSON.parse(readFileSync(path, "utf8").replace(/\bNaN\b/g, "null")); }
    catch { return null; }
  };
  const libro = leggiJson(argPath("--c18-libro", "data/libro.json"));
  const data = leggiJson(argPath("--c18-data", "data/data.json"));
  if (libro && libro.contributo_rischio && !libro.metodo_rischio) {
    ok("C18 skip dichiarato: libro.json pre-v571 senza metodo_rischio (snapshot precedente "
      + "al metodo NAV unificato): confronto attivo dal primo run v571");
    return;
  }
  if (!libro || !libro.contributo_rischio || !data) {
    ok("C18 skip dichiarato: data/libro.json o data/data.json assenti/illeggibili, "
      + "contributo rischio non confrontabile in questo checkout");
    return;
  }
  const daData = new Map();
  for (const r of [...(data.watchlist || []), ...(data.portfolio || [])]) {
    if (r && r.ticker && typeof r.risk_contrib_pct === "number")
      daData.set(r.ticker, r.risk_contrib_pct);
  }
  // pacchetto macro: riga CONTRIBUTO AL RISCHIO «TK peso x% → rischio y%»
  // v572 (CI PR #329): il pacchetto nel repo puo' essere di uno snapshot PRECEDENTE
  // a data.json (emit fallito nel run #2962: breve v570 19:59 vs data 21:01).
  // Confrontare contributi di snapshot diversi non misura divergenza di metodo ma
  // solo eta' diversa: pacchetto escluso dal confronto, dichiarato; resta il
  // confronto duro libro vs data.json dello stesso snapshot. Lo snapshot del
  // pacchetto si legge dall'intestazione del breve (ISO esatto).
  const daPack = new Map();
  let packStantio = null;
  try {
    const breve = readFileSync(argPath("--c18-breve", "data/macro_pack_breve.txt"), "utf8");
    const mSnap = breve.match(/snapshot (\d{4}-\d{2}-\d{2}T[\d:]+Z)/);
    if (mSnap && data.updated_at && mSnap[1] !== data.updated_at)
      packStantio = `pacchetto snapshot ${mSnap[1]} != data.json ${data.updated_at}`;
  } catch { /* breve assente: nessun controllo eta', dichiarato sotto */ }
  if (!packStantio) {
    try {
      const pack = readFileSync(argPath("--c18-pack", "data/macro_pack.txt"), "utf8");
      const riga = pack.split("\n").find(l => l.startsWith("CONTRIBUTO AL RISCHIO"));
      if (riga) for (const m of riga.matchAll(/([A-Z][A-Z0-9.\-=^]*) peso [\d,]+% → rischio ([\d,]+)%/g))
        daPack.set(m[1], num(m[2]));
    } catch { /* pacchetto assente: si confronta data.json, dichiarato sotto */ }
  }
  const divergenti = [];
  let confronti = 0;
  for (const [tk, fraz] of Object.entries(libro.contributo_rischio)) {
    if (typeof fraz !== "number") continue;
    const libroPct = fraz * 100;
    for (const [dove, mappa] of [["data.json", daData], ["pacchetto", daPack]]) {
      if (!mappa.has(tk)) continue;
      confronti++;
      const scarto = Math.abs(libroPct - mappa.get(tk));
      if (scarto > 0.1)
        divergenti.push(`${tk}: libro.json ${libroPct.toFixed(2)}% vs ${dove} `
          + `${mappa.get(tk).toFixed(2)}% (scarto ${scarto.toFixed(2)}pp > 0,1pp)`);
    }
  }
  // titoli con contributo in data ma non nel libro (esclusioni diverse)
  for (const tk of daData.keys())
    if (!(tk in libro.contributo_rischio))
      divergenti.push(`${tk}: contributo in data.json (${daData.get(tk)}%) ma assente in libro.json (esclusioni diverse)`);
  if (!confronti) {
    flag("C18", "nessun titolo confrontabile fra libro.json e data.json/pacchetto: "
      + "detector muto, non una conferma");
    return;
  }
  if (divergenti.length)
    flag("C18 contributo rischio divergente libro vs data/pacchetto",
      divergenti.join(" · ") + ` — metodo NAV quote costanti unificato (v571), `
      + `libro al ${libro.al || "n.d."} (${libro.sedute || "?"} sedute): scarto oltre `
      + `arrotondamento = pannello/fonti/esclusioni divergenti, da riconciliare`);
  else ok(`C18 contributo rischio libro.json vs data.json${daPack.size ? "/pacchetto"
    : packStantio ? ` (pacchetto escluso, dichiarato: ${packStantio})`
    : " (pacchetto assente, dichiarato)"}: `
    + `${confronti} confronti entro 0,1pp`);
}


/* v577 C19 — coherence copre anche il pacchetto breve essenziale: budget,
   snapshot, denominatori, RV5 vs data.json, VaR storico, niente RV20/DD5
   nel breve (gate stress), termometro completo in appendice. */
function c19_breve(testo, data, ctx) {
  let breve = "";
  try { breve = vm.runInContext("buildCIOTextBreve()", ctx); } catch (e) { flag("C19 breve", "buildCIOTextBreve errore: " + e.message); return; }
  const guai = [];
  if (breve.length < 4500 || breve.length > 6500) guai.push(`budget ${breve.length} char fuori 4500-6500`);
  if (data.updated_at && !breve.includes(data.updated_at)) guai.push("snapshot breve != data.json");
  const numIt = x => { const v = parseFloat(String(x).replace(/\./g, "").replace(",", ".")); return Number.isFinite(v) ? v : null; };
  const den = (data.totals || {}).denominatori || {};
  const mPatr = breve.match(/= patrimonio €([\d.,]+)/);
  if (den.patrimonio_eur != null) {
    if (!mPatr) guai.push("patrimonio numerico assente nel breve");
    else if (Math.abs(numIt(mPatr[1]) - den.patrimonio_eur) > 1) guai.push(`patrimonio breve ${mPatr[1]} != data.json ${den.patrimonio_eur}`);
  }
  const t = data.termometro || {};
  if (t.p_rv5 && t.p_rv5.p != null) {
    const m = breve.match(/P\(RV5>30% ann\.\) ([\d,]+)%/);
    if (!m) guai.push("RV5 numerica assente nel breve");
    else if (Math.abs(numIt(m[1]) - t.p_rv5.p * 100) > 0.15) guai.push(`RV5 breve ${m[1]}% != data.json ${(t.p_rv5.p * 100).toFixed(1)}%`);
    if (!testo.includes("TERMOMETRO VOLATILITA")) guai.push("termometro completo assente in appendice");
  } else if (!breve.includes("non calcolato")) guai.push("termometro assente senza fallback dichiarato nel breve");
  if (breve.includes("P(RV20") || breve.includes("P(MaxDD5")) guai.push("RV20/DD5 nel breve nonostante gate stress");
  const varH = (data.totals || {}).var95_hist_pct;
  const mVar = breve.match(/VaR95 storico 1g ([\d,]+)%/);
  if (varH != null) {
    if (!mVar) guai.push("VaR storico numerico assente nel breve");
    else if (Math.abs(numIt(mVar[1]) - varH) > 0.15) guai.push(`VaR breve ${mVar[1]}% != data.json ${varH}%`);
  } else if (mVar) guai.push("VaR storico nel breve ma assente in data.json (fallback parametrico?)");
  if (/undefined|\bNaN\b|€-\d|n,d\./.test(breve)) guai.push("igiene breve: undefined/NaN/€-/n,d.");
  if (guai.length) flag("C19 breve incoerente", guai.join(" · "));
  else ok(`C19 breve essenziale coerente numerico (${breve.length} char, patrimonio/RV5/VaR riconciliati, RV20/DD5 solo appendice)`);
}

/* ---------------------------------- esecuzione ---------------------------------- */
if (process.argv.includes("--solo-c18")) {
  c18_contributoLibroVsData();
  if (VERBOSE) PASSATI.forEach(p => console.log(`  ok   ${p}`));
  if (PROBLEMI.length) {
    console.log(`\nINCOERENZE TROVATE: ${PROBLEMI.length}\n`);
    PROBLEMI.forEach((p, i) => console.log(`  ${i + 1}. [${p.classe}] ${p.msg}\n`));
    process.exit(1);
  }
  console.log(`COERENZA C18: ${PASSATI.length} controlli superati`);
  process.exit(0);
}
const { testo, altri, ctx, data: generaPayloadData } = generaPayload();
c1_valoriRipetuti(testo);
c2_freschezza(testo);
c3_somme(testo);
c4_verdetti(testo, ctx);
c5_soglie(testo);
c6_terminologia(testo);
c7_budget(testo);
c8_denominatori(testo);
c9_istruzioniDuplicate(testo);
c10_sezioniInesistenti(testo);
c11_grandezzePerTitolo(testo, ctx);
c12_fattiSopravvissuti(testo);
c13_seduteMiste(testo, ctx);
c14_codaAZero(testo);
c15_numeriNellaTestata(testo, ctx);
let breveC19 = ""; try { breveC19 = vm.runInContext("buildCIOTextBreve()", ctx); } catch (e) {}
c16_stessoIntervalloDueVolte(testo + "\n" + breveC19);
c17_verdettiSenzaRegola(testo + "\n" + breveC19);
c18_contributoLibroVsData();
c19_breve(testo, generaPayloadData, ctx);

/* ---------- C16: la STESSA grandezza scritta con due valori diversi ----------
   ⚠⚠ Classe trovata sul campo, non teorizzata: il CEO incolla un pacchetto e dentro c'e' il
   minimo annuale del WTI scritto DUE VOLTE con due valori — 55,27 nel blocco materie, 55,94
   nell'analisi storica. Non era arrotondamento: un blocco leggeva min_1y calcolato a monte
   sulla serie giornaliera completa, l'altro lo ricalcolava sulle ~127 rilevazioni campionate
   in data.json, che il minimo vero non lo contengono.
   E' esattamente cio' che la regola C3 della testata chiede all'LLM di segnalare ("se due parti
   del payload si contraddicono, dillo"): gliela stavamo dando da fare noi.

   ⚠ NIENTE REGEX MONOLITICHE. Il primo tentativo usava due regex lunghe e non agganciava
   NIENTE — nella riga materie c'e' un "—" fra il nome e l'intervallo, e la forma storica
   inciampa su "(spread high yield, serie 1A)". Un detector che non misura e' peggio di uno
   assente, perche' si legge come una conferma. Qui si lavora per frammenti, e se i confronti
   sono zero il check FALLISCE invece di passare. */
function c16_stessoIntervalloDueVolte(t) {
  const num = (x) => {
    const v = parseFloat(String(x).replace(/\./g, "").replace(",", "."));
    return Number.isFinite(v) ? v : null;
  };
  /* decimali da come il numero e' SCRITTO: dice quanto scarto e' solo arrotondamento */
  const dec = (x) => { const m = String(x).match(/,(\d+)$/); return m ? m[1].length : 0; };
  const trovati = new Map();
  const aggiungi = (nome, lo, hi, dove) => {
    if (!nome || lo == null || hi == null) return;
    if (!trovati.has(nome)) trovati.set(nome, []);
    trovati.get(nome).push({ lo, hi, dove });
  };

  for (const riga of t.split("\n")) {
    /* forma A — blocco materie: "… · Petrolio WTI 85,05 $ (…) — … dell'intervallo annuale 55,27–112,95 · …" */
    if (riga.includes("intervallo annuale")) {
      for (const pezzo of riga.split(" · ")) {
        const r = pezzo.match(/intervallo annuale ([\d.,]+)[–-]([\d.,]+)/);
        if (!r) continue;
        /* il nome e' quel che precede il primo numero, ripulito dall'etichetta di sezione */
        const testa = pezzo.slice(0, pezzo.search(/[\d]/)).replace(/^.*?:\s*/, "").trim();
        aggiungi(testa, r[1], r[2], "blocco materie");
      }
      continue;
    }
    /* forma B — analisi storica: "· Petrolio WTI (serie ~12M): … · range [55,27–112,95] …" */
    if (/^·\s/.test(riga) && /\brange\b/.test(riga)) {
      const r = riga.match(/\brange(?: 1A)? \[([\d.,]+)[–-]([\d.,]+)\]/);
      if (!r) continue;
      const testa = riga.slice(2, riga.indexOf(" (")).trim();
      aggiungi(testa, r[1], r[2], "analisi storica");
    }
  }

  let confronti = 0;
  for (const [nome, righe] of trovati) {
    if (righe.length < 2) continue;
    for (let i = 1; i < righe.length; i++) {
      confronti++;
      const a = righe[0], b = righe[i];
      for (const [campo, etichetta] of [["lo", "minimo"], ["hi", "massimo"]]) {
        const va = num(a[campo]), vb = num(b[campo]);
        if (va == null || vb == null) continue;
        /* tolleranza = mezza unita' dell'ultima cifra della scrittura PIU' GROSSOLANA:
           6,7 e 6,69 sono lo stesso numero scritto con due precisioni; 55,27 e 55,94 no */
        const tol = 0.5 * Math.pow(10, -Math.min(dec(a[campo]), dec(b[campo])));
        if (Math.abs(va - vb) > tol)
          flag("C16", `"${nome}": il ${etichetta} dell'intervallo e' scritto ${a[campo]} in ${a.dove} `
            + `e ${b[campo]} in ${b.dove}. Stessa grandezza, due valori: e' la contraddizione `
            + `interna che la regola C3 chiede all'LLM di trovare, e gliela stiamo dando noi.`);
      }
    }
  }
  if (!confronti) {
    flag("C16", "nessuna serie porta il proprio intervallo in due blocchi: il detector non ha "
      + "misurato NIENTE. O le forme del testo sono cambiate, o uno dei due blocchi non c'e' "
      + "piu'. Un detector muto non e' una conferma.");
    return;
  }
  ok(`C16 · ${confronti} serie con l'intervallo scritto in due blocchi, tutte concordi`);
}

/* ---------- C17: un giudizio nostro senza il metro accanto ----------
   ⚠⚠ La testata B2 promette all'LLM che il pacchetto non gli consegna giudizi calcolati da noi.
   Non era vero: il payload portava MacroQuant "Rallentamento", che e' la MEDIA di sette
   punteggi 0-100 nostri — cioe' esattamente la cosa che B2 dichiara rimossa, nella riga che si
   chiude con "Non partire da una media". In v337 avevo tolto il numero e tenuto l'etichetta
   credendola innocua: sbagliato di grado, perche' l'etichetta e' la stessa media arrotondata in
   tre caselle e per giunta NASCONDE di venirne.
   Altri due giudizi ("Sopravvalutazione" su 29,5×, "Mercato del Credito Rilassato") uscivano
   nudi: la banda che li produce stava nel codice o su un'altra riga.

   ⚠ QUESTO DETECTOR E' DELIBERATAMENTE STRETTO. La lezione di C9 e' costata cara — 7 falsi
   positivi su 9 frasi fattuali — e un detector che grida su cose giuste si impara a ignorare.
   Quindi niente euristiche sul linguaggio: una LISTA ESPLICITA di etichette che sono nostre,
   costruita guardando il pacchetto vero, e una lista altrettanto esplicita di marcatori che
   contano come regola. Se nasce un'etichetta nuova va aggiunta qui a mano, ed e' voluto. */
function c17_verdettiSenzaRegola(t) {
  /* etichette che CALCOLIAMO NOI e stampiamo come giudizio */
  const NOSTRE = ["Sopravvalutazione", "Valutazione elevata", "Valutazione normale",
    "Mercato del Credito Rilassato", "Mercato del Credito Attenzione",
    "Mercato del Credito Stress", "Mercato del Credito Crisi",
    /* ⚠ v447 — l'ancora era "(Elevato)" CON la parentesi di chiusura, e ha smesso di
       trovare l'etichetta quando la riga e' diventata piu' corretta: il forward P/E ora
       dichiara accanto al proprio nome che la banda e' una convenzione e non un dato del
       file (v240), quindi la parentesi non chiude piu' subito dopo la parola. Il detector si
       e' dichiarato MUTO invece di passare a vuoto — che e' il suo lavoro — e va riagganciato
       al FATTO (l'etichetta esce) invece che alla punteggiatura che la seguiva.
       Trentaseiesima rottura di un check ancorato a una stringa letterale. */
    "(Elevato", "Tensione moderata", "Tensione elevata"];
  /* cio' che vale come metro scritto accanto */
  const METRO = ["etichetta nostra", "bande di lettura", "soglia di lettura", "soglia",
    "media storica", "confine a"];
  /* il composito non deve rientrare: e' un giudizio che nessuna banda puo' rendere onesto,
     perche' la sua "regola" e' la media di altri sette giudizi nostri */
  /* ⚠⚠ v457 — ANCORAGGIO APERTO: "Espansione" appartiene al vocabolario del composito rimosso
     in v200 E a quello, legittimo, dello STATO DELLA LEVA ("Stato: Espansione leva ELEVATA"),
     che non e' una media di punteggi nostri ma l'etichetta di una serie FINRA con la sua banda
     accanto. Il 15/09/2026 il detector e' andato rosso su quella riga, cioe' su codice corretto.
     La riga della leva si esclude NOMINANDOLA, non allentando il detector: il composito vero
     vive nel quadro macro sintetico e li' continua a essere vietato. */
  const SEDE_LEGITTIMA = "LEVA DEGLI OPERATORI";
  for (const vietata of ["MacroQuant", "Espansione", "Rallentamento", "Contrazione"]) {
    const riga = t.split("\n").find((x) => x.includes(vietata) && !x.includes(SEDE_LEGITTIMA));
    if (riga && !/NON e' (piu' )?nel pacchetto/.test(riga))
      flag("C17", `il composito e' rientrato nel payload ("${vietata}"): e' la media di sette `
        + `punteggi 0-100 nostri, cioe' proprio cio' che B2 dichiara rimosso nella riga che si `
        + `chiude con "Non partire da una media". Riga: ${riga.slice(0, 120)}`);
  }
  let visti = 0;
  for (const riga of t.split("\n")) {
    for (const et of NOSTRE) {
      if (!riga.includes(et)) continue;
      visti++;
      if (!METRO.some((m) => riga.includes(m)))
        flag("C17", `"${et}" e' un giudizio nostro consegnato senza la banda che lo produce. `
          + `B2 promette all'LLM che ogni etichetta porta il proprio metro NELLA STESSA RIGA, e `
          + `gli chiede di segnalare i giudizi nudi: questo lo troverebbe lui. Riga: ${riga.slice(0, 120)}`);
    }
  }
  if (visti < 3) {
    flag("C17", `viste solo ${visti} etichette nostre nel payload: il detector non sta misurando. `
      + `O sono cambiate le stringhe, o il pacchetto non porta piu' quelle righe. Un detector muto `
      + `si legge come una conferma.`);
    return;
  }
  ok(`C17 · ${visti} giudizi nostri nel payload, tutti con la propria banda accanto; nessun composito`);
}

/* ⚠⚠ v329 — GLI ALTRI DUE PACCHETTI. Non tutti i detector hanno senso fuori dal macro (C12 e'
   la ricevuta di un taglio che riguarda solo quello, C13 parla del book), ma quelli che
   controllano la FORMA del testo — istruzioni nella coda, rimandi a sezioni inesistenti,
   terminologia divergente — valgono per qualunque pacchetto si consegni a un modello.
   Il prefisso nel messaggio dice QUALE pacchetto ha il problema: senza, un fallimento su tre
   superfici e' un fallimento che non si sa dove riparare. */
for (const p of (altri || [])) {
  const prima = PROBLEMI.length;
  /* il confine e' la riga di trattini che separa le istruzioni dai dati in ciascun pacchetto */
  const sep = p.testo.indexOf("\u2500".repeat(20));
  c9_istruzioniDuplicate(p.testo, sep >= 0 ? sep : 0);
  c10_sezioniInesistenti(p.testo);
  c6_terminologia(p.testo);
  for (let i = prima; i < PROBLEMI.length; i++) PROBLEMI[i].msg = `[pacchetto ${p.nome}] ${PROBLEMI[i].msg}`;
}

if (VERBOSE) PASSATI.forEach(p => console.log(`  ok   ${p}`));
if (PROBLEMI.length) {
  console.log(`\nINCOERENZE TROVATE: ${PROBLEMI.length}\n`);
  PROBLEMI.forEach((p, i) => console.log(`  ${i + 1}. [${p.classe}] ${p.msg}\n`));
  process.exit(1);
}
console.log(`COERENZA PAYLOAD: ${PASSATI.length} controlli superati su 18 classi, su ${1 + (altri || []).length} pacchetti — nessuna incoerenza interna`);
