#!/usr/bin/env node
/* BACKTEST RETROATTIVO DEI SEGNALI (v172) — il sistema si misura sui dati che ha già.

   Perché esiste: il track record delle divergenze si popola in avanti, un run alla volta, e
   servirebbe una settimana per la prima risposta. Ma lo storico per rispondere è GIÀ sul disco:
   `metrics_history` conserva RS e MCR per titolo dall'11/07, e le serie `sparks` sono barre
   giornaliere che finiscono oggi. Si può quindi ricostruire cosa i detector AVREBBERO segnalato
   in ciascuna giornata passata e confrontarlo con quello che è poi successo davvero.

   La domanda a cui risponde: quando il sistema dice "il flusso non conferma" (RS bassa) o "la
   forza relativa accelera" (ΔRS positiva), quel titolo poi sotto/sovraperforma davvero l'indice?
   Se la risposta è no, il detector va TOLTO, non migliorato.

   METODO, coi suoi limiti dichiarati:
   - Le serie sparks non portano date: si indicizzano all'indietro dall'ultima barra, ma titolo e
     benchmark hanno offset SEPARATI dalle rispettive price_asof (v571 ciclo 3): un titolo fermo a
     una seduta prima del benchmark con offset comune confrontava sedute diverse in silenzio.
   - Il campione è quello che è: poche settimane. I risultati sono INDIZI, non prove. Lo script
     lo dichiara sempre e rifiuta di calcolare hit-rate sotto una soglia minima di osservazioni.

   Uso:  node scripts/backtest_signals.mjs [--orizzonte 7] [--verbose]                       */
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const arg = (n, d) => { const i = process.argv.indexOf(n); return i > 0 ? Number(process.argv[i + 1]) : d; };
const ORIZZONTE = arg("--orizzonte", 7);          // giorni di BORSA in avanti
const VERBOSE = process.argv.includes("--verbose");
const MIN_OSS = 8;                                 // sotto questa soglia non si pubblica un hit-rate

/* v571 — CALENDARIO SEDUTE ISO, NIENTE borsaTra SULLE FESTIVITA'.
   borsaTra contava i feriali: una festivita' USA (Labor Day, Thanksgiving,
   Natale...) dentro la finestra spostava il segnale di una barra rispetto
   alle sparks — rendimento misurato su sedute diverse da quelle dichiarate.
   Qui le sedute sono date ISO generate dalle regole NYSE (festivita' fisse
   con osservanza ven/lun, mobili n-esimo giorno, Venerdi' Santo da computo
   pasquale; chiusure straordinarie non modellate, dichiarato) e le distanze
   sono differenze di INDICE di seduta: errore 0 barre sulle festivita'. */
const _iso = (d) => d.toISOString().slice(0, 10);
function _pasqua(anno) {  // computo gregoriano (Meeus)
  const a = anno % 19, b = Math.floor(anno / 100), c = anno % 100;
  const d = Math.floor(b / 4), e = b % 4, f = Math.floor((b + 8) / 25);
  const g = Math.floor((b - f + 1) / 3), h = (19 * a + b - d - g + 15) % 30;
  const i = Math.floor(c / 4), k = c % 4, l = (32 + 2 * e + 2 * i - h - k) % 7;
  const m = Math.floor((a + 11 * h + 22 * l) / 451);
  const mese = Math.floor((h + l - 7 * m + 114) / 31);
  const giorno = ((h + l - 7 * m + 114) % 31) + 1;
  return new Date(Date.UTC(anno, mese - 1, giorno));
}
function festivitaNYSE(anno) {
  const out = new Set();
  const agg = (d) => out.add(_iso(d));
  const osservata = (mese, giorno) => {  // fissa: sab->ven prima, dom->lun dopo
    const d = new Date(Date.UTC(anno, mese - 1, giorno));
    if (d.getUTCDay() === 6) d.setUTCDate(d.getUTCDate() - 1);
    if (d.getUTCDay() === 0) d.setUTCDate(d.getUTCDate() + 1);
    agg(d);
  };
  const nEsimo = (mese, dow, n) => {
    const d = new Date(Date.UTC(anno, mese - 1, 1));
    while (d.getUTCDay() !== dow) d.setUTCDate(d.getUTCDate() + 1);
    d.setUTCDate(d.getUTCDate() + 7 * (n - 1));
    agg(d);
  };
  const ultimo = (mese, dow) => {
    const d = new Date(Date.UTC(anno, mese, 0));
    while (d.getUTCDay() !== dow) d.setUTCDate(d.getUTCDate() - 1);
    agg(d);
  };
  osservata(1, 1);            // Capodanno
  nEsimo(1, 1, 3);            // MLK
  nEsimo(2, 1, 3);            // Presidents
  const vs = _pasqua(anno); vs.setUTCDate(vs.getUTCDate() - 2); agg(vs);  // Venerdi' Santo
  ultimo(5, 1);               // Memorial
  osservata(6, 19);           // Juneteenth
  osservata(7, 4);            // Independence
  nEsimo(9, 1, 1);            // Labor
  nEsimo(11, 4, 4);           // Thanksgiving
  osservata(12, 25);          // Natale
  return out;
}
const _festCache = new Map();
const eSeduta = (iso) => {
  const d = new Date(iso + "T00:00:00Z");
  if (d.getUTCDay() === 0 || d.getUTCDay() === 6) return false;
  const anno = d.getUTCFullYear();
  if (!_festCache.has(anno)) _festCache.set(anno, festivitaNYSE(anno));
  return !_festCache.get(anno).has(iso);
};
/* indice di seduta: giorni di seduta da un'epoca fissa (conteggio esatto,
   finestre di pochi anni: il loop e' trascurabile e senza tabelle da mantenere) */
const _EPOCA = Date.UTC(2020, 0, 1);
function indiceSeduta(iso) {
  // sedute in [_EPOCA, iso] = feriali - festivita' feriali; una data
  // non-seduta ha l'indice della seduta precedente.
  const fine = new Date(iso + "T00:00:00Z").getTime();
  const giorni = Math.floor((fine - _EPOCA) / 86400000) + 1;
  let feriali = Math.floor(giorni / 7) * 5;
  for (let i = Math.floor(giorni / 7) * 7; i < giorni; i++) {
    const dow = new Date(_EPOCA + i * 86400000).getUTCDay();
    if (dow !== 0 && dow !== 6) feriali++;
  }
  let feste = 0;
  for (let anno = 2020; anno <= Number(iso.slice(0, 4)); anno++) {
    if (!_festCache.has(anno)) _festCache.set(anno, festivitaNYSE(anno));
    for (const f of _festCache.get(anno)) {
      if (f >= "2020-01-01" && f <= iso) {
        const dow = new Date(f + "T00:00:00Z").getUTCDay();
        if (dow !== 0 && dow !== 6) feste++;
      }
    }
  }
  return feriali - feste;
}
/* sedute fra due date ISO (a esclusa, b inclusa se seduta): 0 se stessa seduta */
const seduteTra = (da, a) => indiceSeduta(a) - indiceSeduta(da);
/* data ISO della seduta `n` sedute dopo `iso` (n puo' essere negativo) */
function spostaSedute(iso, n) {
  const d = new Date(iso + "T00:00:00Z");
  let restano = Math.abs(n);
  while (restano > 0) {
    d.setUTCDate(d.getUTCDate() + (n > 0 ? 1 : -1));
    if (eSeduta(_iso(d))) restano--;
  }
  return _iso(d);
}
/* v571 base di riferimento SENZA lookahead: per un segnale alla data D, la
   base e' la media dei soli esiti GIA' RISOLTI prima di D (finestra chiusa
   prima del segnale: dataFine < D). Prima la base includeva esiti futuri
   rispetto al segnale — il confronto «batte il riferimento» usava informazione
   che al segnale non esisteva. Ritorna {base, n} o null se nessuno risolto. */
function baseRisoltiPrima(osservazioni, dataSegnale) {
  const risolti = osservazioni.filter(o => o.dataFine < dataSegnale);
  if (!risolti.length) return null;
  return { base: risolti.reduce((s, o) => s + o.rel, 0) / risolti.length, n: risolti.length };
}

/* v571 ciclo 3 — rendimento relativo con k SEPARATI: kTitolo dalla price_asof del titolo,
   kBench da quella del benchmark (niente offset comune). Pura: le verifiche la provano senza dati. */
function relativoAvantiSerie(s, bench, dataSegnale, asofTitolo, asofBench, orizzonte) {
  if (!s || !bench || !asofTitolo || !asofBench) return null;
  const kT = seduteTra(dataSegnale, asofTitolo);
  const kB = seduteTra(dataSegnale, asofBench);
  const kTFine = kT - orizzonte, kBFine = kB - orizzonte;
  if (kTFine < 0 || kBFine < 0 || kT >= s.length || kB >= bench.length) return null;
  const p0 = s[s.length - 1 - kT], p1 = s[s.length - 1 - kTFine];
  const b0 = bench[bench.length - 1 - kB], b1 = bench[bench.length - 1 - kBFine];
  if (!(p0 > 0 && p1 > 0 && b0 > 0 && b1 > 0)) return null;
  return ((p1 / p0) - (b1 / b0)) * 100;
}

if (process.argv.includes("--verifiche")) {
  const V = [];
  const eq = (nome, got, atteso) => V.push([nome, got === atteso, `${got} vs ${atteso}`]);
  // Labor Day 2026-09-07 (lun): gio 09-03 -> mar 09-08 sono 2 sedute (ven, mar),
  // borsaTra ne contava 3 (ven, lun festa, mar): errore 1 barra -> ora 0.
  eq("festivita' Labor Day: sedute gio 2026-09-03 -> mar 2026-09-08 = 2 (errore 0 barre)",
     seduteTra("2026-09-03", "2026-09-08"), 2);
  eq("Thanksgiving 2026-11-26: mer 11-25 -> ven 11-27 = 1 seduta",
     seduteTra("2026-11-25", "2026-11-27"), 1);
  eq("Natale 2026-12-25 (ven): gio 12-24 -> lun 12-28 = 1 seduta",
     seduteTra("2026-12-24", "2026-12-28"), 1);
  eq("Venerdi' Santo 2026-04-03: gio 04-02 -> lun 04-06 = 1 seduta",
     seduteTra("2026-04-02", "2026-04-06"), 1);
  eq("Capodanno osservato: 2027-01-01 ven festa, gio 2026-12-31 -> lun 2027-01-04 = 1",
     seduteTra("2026-12-31", "2027-01-04"), 1);
  eq("segnale in festivita' aggancia la seduta precedente (indice uguale)",
     seduteTra("2026-09-04", "2026-09-07"), 0);
  eq("spostaSedute oltre Labor Day: ven 2026-09-04 +1 = mar 2026-09-08",
     spostaSedute("2026-09-04", 1), "2026-09-08");
  const oss = [{ dataFine: "2026-09-01", rel: 2 }, { dataFine: "2026-09-10", rel: 100 },
               { dataFine: "2026-08-20", rel: 4 }];
  const b = baseRisoltiPrima(oss, "2026-09-04");
  V.push(["base solo esiti risolti prima del segnale (futuro rel=100 escluso)",
          b && b.n === 2 && b.base === 3, JSON.stringify(b)]);
  V.push(["nessun esito risolto prima: base null dichiarata, non 0",
          baseRisoltiPrima(oss, "2026-08-01") === null, ""]);
  // v571 ciclo 3: k separati. Titolo fermo al 2026-09-04 (ven), benchmark al 2026-09-08 (mar, Labor Day in
  // mezzo): segnale 2026-09-01, orizzonte 2. kT=3 (sedute 2,3,4 set), kB=4 (2,3,4,8 set: il 7 e' Labor Day).
  // Serie costruite a mano: titolo 100->110 (+10%),
  // benchmark 200->200 (0%): relativo +10. Con offset comune (kB per entrambi) il titolo leggerebbe barre
  // di altre sedute e darebbe un altro numero (controllo che morde).
  const sT = [1, 1, 50, 100, 60, 110, 1];      // ultima barra = 2026-09-04; kT=3 -> idx3=100, kTFine=1 -> idx5=110
  const sB = [1, 1, 200, 1, 200, 1, 1];        // ultima barra = 2026-09-08; kB=4 -> idx2=200, kBFine=2 -> idx4=200
  const rel = relativoAvantiSerie(sT, sB, "2026-09-01", "2026-09-04", "2026-09-08", 2);
  const relComune = relativoAvantiSerie(sT, sB, "2026-09-01", "2026-09-08", "2026-09-08", 2);
  V.push(["k separati per price_asof titolo/benchmark: titolo fermo una seduta prima, relativo +10pp esatto; "
          + "offset comune darebbe un altro numero (controllo)",
          Math.abs(rel - 10) < 1e-9 && Math.abs(relComune - 10) > 1, `separati ${rel} vs comune ${relComune}`]);
  // future-perturbation: perturbare le barre DOPO la fine finestra non cambia il relativo
  const sT2 = [1, 1, 50, 100, 60, 110, 999], sB2 = [1, 1, 200, 1, 200, 777, 888];
  V.push(["future-perturbation: barre dopo la fine finestra perturbate, relativo invariato",
          Math.abs(relativoAvantiSerie(sT2, sB2, "2026-09-01", "2026-09-04", "2026-09-08", 2) - rel) < 1e-12, ""]);
  V.push(["finestra non matura su una delle due asof: null dichiarato, non offset comune di ripiego",
          relativoAvantiSerie(sT, sB, "2026-09-03", "2026-09-04", "2026-09-08", 2) === null, ""]);
  let ok = true;
  for (const [nome, esito, det] of V) {
    console.log((esito ? "PASS  " : "FAIL  ") + nome + (det ? ` — ${det}` : ""));
    ok = ok && esito;
  }
  process.exit(ok ? 0 : 1);
}

const data = JSON.parse(readFileSync(join(ROOT, "data", "data.json"), "utf8").replace(/\bNaN\b/g, "null"));
const universo = new Map([...(data.portfolio || []), ...(data.watchlist || [])]
  .filter(r => r && r.ticker).map(r => [r.ticker, r]));

/* serie giornaliera più lunga disponibile per un titolo (barre, dalla più vecchia alla più recente) */
/* ⚠ SEMPRE la stessa chiave per TUTTI i titoli. `all` sembrava la scelta migliore (più storia)
   ma ha granularità DIVERSA da titolo a titolo — 499 barre per MU, 33 per HG — e mescolarla col
   benchmark produceva finestre disallineate di mesi: il primo giro di questo backtest dava
   +190pp a 7 giorni, numero assurdo che ha smascherato il difetto. `m6` è giornaliera (126 barre
   ≈ 6 mesi di borsa) ed è presente e coerente su tutti: copre ampiamente lo storico dei segnali. */
const SERIE_KEY = "m6";
/* v568: NIENTE compressione del tempo. Prima i valori non finiti venivano FILTRATI:
   un buco in mezzo alla serie spostava tutte le barre precedenti di una posizione
   rispetto al benchmark (l'allineamento e' per offset dall'ultima barra), e il
   rendimento "avanti" confrontava sedute diverse senza dirlo. Ora l'allineamento
   per indice si conserva: se la serie ha buchi non finiti, il titolo e' escluso
   (null) e dichiarato nel rapporto, non riparato in silenzio. */
const ESCLUSI_BUCHI = new Set();
function serie(tk) {
  const r = universo.get(tk);
  const a = r && r.sparks && r.sparks[SERIE_KEY];
  if (!Array.isArray(a) || a.length < 40) return null;
  const s = a.map(Number);
  if (s.some(x => !Number.isFinite(x))) { ESCLUSI_BUCHI.add(tk); return null; }
  return s;
}
/* ⚠⚠ IL BENCHMARK VA CERCATO FRA QUELLI CHE ESISTONO DAVVERO (v386). Fino a qui la lista era
   ^IXIC || QQQ e NESSUNO DEI DUE E' MAI STATO nella watchlist (23 simboli, verificato su
   config/ui_watchlist.json): il backtest usciva alla riga dopo con process.exit(0), cioe'
   ANNUNCIAVA SUCCESSO SENZA AVER MISURATO NIENTE. E' la classe "verde per assenza" per cui
   esiste self_check.mjs (v277: una suite che usciva 0 senza stampare nulla) — ma questo non e'
   un gate, quindi nessuno lo sorvegliava. L'unico strumento che risponde a "i nostri segnali
   predicono davvero qualcosa?" e' stato muto per tutto il tempo.
   I candidati ora sono in ordine di preferenza e comprendono cio' che la pipeline pubblica:
   ^SOX (il comparto) PRIMA di NQ=F (Nasdaq 100) dal ciclo 3 v571 — per un libro per tre quarti
   in semiconduttori e' il confronto piu' severo e piu' onesto; --bench resta per la sensibilita'. */
const CANDIDATI = ["^IXIC", "QQQ", "^SOX", "NQ=F", "^RUT"];   // v571 ciclo 3: ^SOX prima di NQ=F (confronto piu' severo per un libro semiconduttori)
/* ⚠ IL BENCHMARK E' UN'ASSUNZIONE, NON UN DATO: cambia l'asticella contro cui ogni detector
   viene giudicato. Un libro per tre quarti in semiconduttori confrontato col Nasdaq sembra
   piu' bravo di quanto sia; confrontato col SOX, meno. Poterlo cambiare da riga di comando
   serve a vedere se una conclusione REGGE al cambio di riferimento o dipende da esso —
   `--bench ^SOX`. Una conclusione che si ribalta cambiando benchmark non e' una conclusione. */
const _iB = process.argv.indexOf("--bench");
const SCELTO = _iB > 0 ? process.argv[_iB + 1] : null;
const BENCH_TK = SCELTO ? (serie(SCELTO) ? SCELTO : null) : CANDIDATI.find((t) => serie(t));
const BENCH = BENCH_TK ? serie(BENCH_TK) : null;
if (!BENCH) {
  /* ⚠ esce 1, non 0: un backtest che non puo' misurare NON e' andato bene. E dice cosa ha
     cercato e cosa c'era, perche' il difetto sopra e' sopravvissuto proprio non dicendolo. */
  console.error("BACKTEST IMPOSSIBILE: nessun benchmark utilizzabile.");
  console.error(`  cercati (in ordine): ${CANDIDATI.join(", ")}`);
  console.error(`  presenti nell'universo: ${[...universo.keys()].join(", ")}`);
  console.error(`  serve una serie sparks.${SERIE_KEY} di almeno 40 barre.`);
  process.exit(1);
}

/* v571: ultima barra = price_asof ISO del benchmark (la data vera dell'ultima
   candela sparks), non updated_at: in weekend/festa updated_at e' dopo
   l'ultima seduta e borsaTra contava barre inesistenti. Fallback dichiarato
   a updated_at se il benchmark non porta price_asof. */
const _benchRow = universo.get(BENCH_TK) || {};
const ULTIMA_BARRA = String(_benchRow.price_asof || data.updated_at
  || new Date().toISOString()).slice(0, 10);

/* valore della serie N barre PRIMA dell'ultima */
const indietro = (arr, n) => { const i = arr.length - 1 - n; return i >= 0 && i < arr.length ? arr[i] : null; };

/* rendimento RELATIVO del titolo vs benchmark fra il giorno del segnale e ORIZZONTE barre dopo.
   v571 ciclo 3: k SEPARATI — asofTitolo dalla price_asof della riga del titolo (fallback dichiarato alla
   asof del benchmark solo se la riga non la porta), asofBench da ULTIMA_BARRA. Niente offset comune. */
function relativoAvanti(tk, dataSegnale) {
  const s = serie(tk);
  if (!s) return null;
  const riga = universo.get(tk) || {};
  const asofTitolo = String(riga.price_asof || ULTIMA_BARRA).slice(0, 10);
  return relativoAvantiSerie(s, BENCH, dataSegnale, asofTitolo, ULTIMA_BARRA, ORIZZONTE);
}

/* ---------- ricostruzione dei segnali storici da metrics_history ---------- */
const storia = (data.metrics_history || []).filter(x => x && x.date && x.titles && Object.keys(x.titles).length);
const perTicker = new Map();                        // tk -> [{date, rs, mcr}]
for (const s of storia) {
  for (const [tk, v] of Object.entries(s.titles)) {
    if (!perTicker.has(tk)) perTicker.set(tk, []);
    perTicker.get(tk).push({ date: s.date, rs: Number(v.rs), mcr: Number(v.mcr) });
  }
}
for (const arr of perTicker.values()) arr.sort((a, b) => a.date.localeCompare(b.date));

/* i segnali da testare: sono le REGOLE vere dei detector, non approssimazioni */
const SEGNALI = [
  { id: "RS debole (≤ -3pp) — base di «il flusso non conferma la narrativa»",
    attesa: "sottoperformance", test: (o) => o.rs <= -3 },
  { id: "RS molto debole (≤ -15pp)",
    attesa: "sottoperformance", test: (o) => o.rs <= -15 },
  { id: "ΔRS 7g ≥ +5pp — base di «la forza relativa ACCELERA»",
    attesa: "sovraperformance", test: (o) => o.drs7 != null && o.drs7 >= 5 },
  { id: "RS forte (≥ +5pp)",
    attesa: "sovraperformance", test: (o) => o.rs >= 5 },
  { id: "MCR ≥ 25% — base di «è qui che si decide la volatilità»",
    attesa: "nessuna direzione attesa (misura rischio, non rendimento)", test: (o) => o.mcr >= 25 },
];

const esiti = SEGNALI.map(s => ({ ...s, oss: [] }));
const tutti = [];
for (const [tk, arr] of perTicker) {
  for (let i = 0; i < arr.length; i++) {
    const o = arr[i];
    const prec = arr.filter(x => seduteTra(x.date, o.date) >= 5 && seduteTra(x.date, o.date) <= 9).pop();
    o.drs7 = prec ? Math.round((o.rs - prec.rs) * 10) / 10 : null;
    const rel = relativoAvanti(tk, o.date);
    if (rel == null) continue;
    tutti.push({ tk, ...o, rel, dataFine: spostaSedute(o.date, ORIZZONTE) });
    for (const e of esiti) if (e.test(o)) e.oss.push({ tk, date: o.date, rel, rs: o.rs, drs7: o.drs7, mcr: o.mcr, dataFine: spostaSedute(o.date, ORIZZONTE) });
  }
}

/* ---------------------------------- rapporto ---------------------------------- */
const med = (a) => a.reduce((s, v) => s + v, 0) / a.length;
console.log(`\nBACKTEST DEI SEGNALI — orizzonte ${ORIZZONTE} giorni di borsa, extra-rendimento vs ${BENCH_TK}`);
console.log(`Storico per-titolo: ${storia.length} giornate (${storia[0]?.date} → ${storia[storia.length - 1]?.date}) · osservazioni mature: ${tutti.length}`);
if (ESCLUSI_BUCHI.size) console.log(`⚠ titoli esclusi per buchi non finiti nella serie ${SERIE_KEY} (allineamento per indice non riparabile): ${[...ESCLUSI_BUCHI].join(", ")}`);
if (tutti.length) {
  console.log(`Riferimento descrittivo — TUTTE le osservazioni: media ${med(tutti.map(x => x.rel)).toFixed(2)}pp · quota positive ${Math.round(tutti.filter(x => x.rel > 0).length / tutti.length * 100)}%`);
  console.log("(il verdetto NON usa questa media: la base di ogni segnale sono i soli esiti risolti PRIMA di quel segnale, v571 — niente lookahead)\n");
}

for (const e of esiti) {
  const n = e.oss.length;
  if (!n) { console.log(`  ${e.id}\n     nessuna osservazione matura nel campione\n`); continue; }
  const rels = e.oss.map(x => x.rel);
  const m = med(rels);
  const quotaNeg = Math.round(rels.filter(r => r < 0).length / n * 100);
  // v571: delta per osservazione contro la base risolta prima del SUO segnale;
  // osservazioni senza base pregressa escluse dal delta e dichiarate.
  const deltas = [];
  for (const o of e.oss) {
    const b = baseRisoltiPrima(tutti, o.date);
    if (b) deltas.push(o.rel - b.base);
  }
  const senzaBase = n - deltas.length;
  const delta = deltas.length ? med(deltas) : 0;
  const verdetto = n < MIN_OSS
    ? `campione troppo piccolo (${n} < ${MIN_OSS}): nessun giudizio`
    : e.attesa.startsWith("sotto")
      ? (delta < -0.5 ? `INFORMATIVO: ${delta.toFixed(2)}pp peggio del riferimento` : `NON informativo: ${delta >= 0 ? "+" : ""}${delta.toFixed(2)}pp vs riferimento`)
      : e.attesa.startsWith("sovra")
        ? (delta > 0.5 ? `INFORMATIVO: +${delta.toFixed(2)}pp meglio del riferimento` : `NON informativo: ${delta >= 0 ? "+" : ""}${delta.toFixed(2)}pp vs riferimento`)
        : `dispersione ${(Math.sqrt(med(rels.map(r => (r - m) ** 2)))).toFixed(2)}pp (atteso: più alta della media)`;
  // INDIPENDENZA: osservazioni giornaliere sugli stessi titoli NON sono indipendenti (è la
  // stessa scommessa contata più volte). Si dichiara sempre quanti titoli e quante date
  // distinte ci sono dietro il numero: è il vero campione, e di solito è molto più piccolo.
  const tks = new Set(e.oss.map(x => x.tk)), dates = new Set(e.oss.map(x => x.date));
  console.log(`  ${e.id}`);
  console.log(`     ${n} osservazioni · media ${m.toFixed(2)}pp · negative ${quotaNeg}% · atteso: ${e.attesa}`);
  console.log(`     base risolta-prima: delta medio ${deltas.length ? delta.toFixed(2) + "pp" : "n.d."} su ${deltas.length} osservazioni con base pregressa${senzaBase ? ` (${senzaBase} senza esiti risolti prima, escluse dal delta)` : ""}`);
  console.log(`     campione REALE: ${tks.size} titoli distinti su ${dates.size} date — le rilevazioni giornaliere dello stesso titolo si sovrappongono e NON sono indipendenti`);
  console.log(`     → ${verdetto}${tks.size < 5 ? " ⚠ meno di 5 titoli distinti: nessuna generalizzazione possibile" : ""}`);
  if (VERBOSE) e.oss.slice(0, 6).forEach(x => console.log(`        ${x.date} ${x.tk.padEnd(7)} rs=${x.rs} drs7=${x.drs7 ?? "—"} → ${x.rel.toFixed(2)}pp`));
  console.log("");
}
console.log(`NB: campione di poche settimane. Questi sono INDIZI sulla direzione, non prove statistiche:\n    servono osservazioni su più regimi di mercato prima di togliere o promuovere un detector.\n`);
