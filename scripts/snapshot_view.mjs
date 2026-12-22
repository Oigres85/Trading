#!/usr/bin/env node
/* ═══ v579 — SNAPSHOT VIEW: FONTE UNICA PURA DELLO SNAPSHOT ═══════════════════════════════
   Residuo P1 post-v578: coherence C19, emit e redteam leggevano ognuno a modo proprio
   snapshot_id, denominatori e RV5/VaR/ES da data.json, con regex e tolleranze duplicate
   (la classe v161/v207: due implementazioni della stessa domanda divergono al primo
   ritocco). Qui sta UNA derivazione sola, pura: niente fs, niente vm, niente app.js —
   entra l'oggetto data.json (o il testo del breve), escono valori tipizzati o null.
   Chi valida (scripts/valida_breve.mjs) e chi confronta (coherence C19) legge da qui.

   Contratto:
   - un campo assente/non numerico è null, MAI 0: uno zero inventato si legge come misura;
   - snapshot_id è data.updated_at verbatim (ISO), null se assente/malformato;
   - denominatori da totals.denominatori (al centesimo, v570), con somma e scarto
     calcolati qui una volta sola;
   - RV5 da termometro.p_rv5 (frazione 0-1 + base/solo-VXN), VaR/ES storici dai
     campi totals var95_hist/es95_hist; i parametrici restano esposti separati, così il
     validatore può riconoscere la sostituzione parametrico→storico invece di assorbirla;
   - estraiNumeriBreve() è il verso opposto: i numeri come il breve li STAMPA
     (formato italiano), per riconciliarli contro la vista. */

const num = (v) => (typeof v === "number" && Number.isFinite(v) ? v : null);

/* numero italiano stampato nel breve ("255.661,79" / "40.644" / "5000" / "6,2") → Number.
   La virgola distingue i decimali dai punti-migliaia; senza virgola, gruppi da 3 cifre
   dopo il punto sono migliaia, un punto con altre cifre è decimale (EUR/USD 1,0703 ha
   la virgola, ma il formato inglese può comparire: "18.58" non deve diventare 1858). */
export function parseNumeroIt(s) {
  if (s == null) return null;
  let x = String(s).trim().replace(/^\+/, "");
  if (!x) return null;
  if (x.includes(",")) x = x.replace(/\./g, "").replace(",", ".");
  else if (/^-?\d{1,3}(\.\d{3})+$/.test(x)) x = x.replace(/\./g, "");
  const v = parseFloat(x);
  return Number.isFinite(v) ? v : null;
}

/* snapshot_id: l'identità dello snapshot è updated_at. Malformato = null dichiarato,
   non una stringa qualunque che poi "non coincide" senza dire perché. */
export function snapshotId(data) {
  const id = data && typeof data.updated_at === "string" ? data.updated_at : null;
  return id && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?(\.\d+)?Z$/.test(id) ? id : null;
}

export function denominatoriSnapshot(data) {
  const den = (data && data.totals && data.totals.denominatori) || {};
  const azionarioEur = num(den.azionario_eur);
  const btpEur = num(den.btp_eur);
  const liquiditaEur = num(den.liquidita_eur);
  const patrimonioEur = num(den.patrimonio_eur);
  const completo = [azionarioEur, btpEur, liquiditaEur, patrimonioEur].every((v) => v != null);
  const sommaEur = completo ? azionarioEur + btpEur + liquiditaEur : null;
  return {
    azionarioEur, btpEur, liquiditaEur, patrimonioEur, completo,
    sommaEur,
    /* scarto interno dello snapshot stesso: se data.json non torna con se stesso,
       nessun breve può riconciliarlo — va detto qui, non imputato al breve. */
    scartoEur: completo ? sommaEur - patrimonioEur : null,
    definizione: typeof den.definizione === "string" ? den.definizione : null,
  };
}

export function rischioSnapshot(data) {
  const t = (data && data.termometro) || {};
  const rv5 = t.p_rv5 || {};
  const tot = (data && data.totals) || {};
  return {
    termometroAsof: typeof t.asof === "string" ? t.asof : null,
    rv5: {
      p: num(rv5.p),
      baseStorica: num(rv5.base_storica),
      soloVxn: num(rv5.solo_vxn),
    },
    betaLibro: num(tot.portfolio_beta_ndx),
    var95Hist: { pct: num(tot.var95_hist_pct), eur: num(tot.var95_hist_eur) },
    es95Hist: { pct: num(tot.es95_hist_pct), eur: num(tot.es95_hist_eur) },
    /* parametrici: NON sono un fallback ammesso nel breve (v578); esposti solo perché
       il validatore nomini la sostituzione quando il breve li stampa come storici. */
    var95Param: { pct: num(tot.var95_1d_pct), eur: num(tot.var95_1d_eur) },
    es95Param: { pct: num(tot.es95_1d_pct), eur: num(tot.es95_1d_eur) },
  };
}

/* ── v579 profilo libro canonico: scommesse/vol/DD oggi-max ─────────────────────────────
   Replica pura di profiliRischio() in app.js (profilo "Il tuo libro"): ammesse
   watchlist+portfolio con qta>0 e controvalore>0, righe con sparks.m6>=120,
   pesi controvalore, rendimenti sulle ultime n rilevazioni comuni. Prima il
   breve stampava scommesse dal rho di pipeline su 12 nomi e l'appendice 1,7
   su 11 dagli sparks: due derivazioni, due numeri, nessun gate. Ora il breve
   stampa questa derivazione e valida_breve la riconcilia (C19) se stampata.
   Denominatore sempre esplicito: n nomi misurati / inLibro posizioni, esclusi
   nominati, sedute della finestra. Dato insufficiente/corrotto = null, mai 0. */
export function profiloLibroSnapshot(data) {
  const righeTutte = [...((data && data.watchlist) || []), ...((data && data.portfolio) || [])];
  const ammesse = righeTutte.filter((r) => r && num(r.qta ?? r.qty) > 0 && num(r.controvalore) > 0);
  const sparks = (r) => (((r || {}).sparks || {}).m6 || []);
  const righe = ammesse.filter((r) => sparks(r).length >= 120);
  const esclusi = ammesse.filter((r) => !righe.includes(r))
    .map((r) => String(r.ticker || "").toUpperCase()).filter(Boolean);
  const vuoto = { eff: null, rho: null, volPct: null, ddOggiPct: null, ddMaxPct: null,
    n: righe.length, inLibro: ammesse.length, esclusi, sedute: null };
  if (righe.length < 4) return vuoto;
  const n = Math.min(...righe.map((r) => sparks(r).length));
  const rend = (r) => {
    const t = sparks(r).slice(-n);
    if (!t.every((v) => num(v) != null && v > 0)) return null;
    return t.slice(1).map((v, i) => v / t[i] - 1);
  };
  const rendimenti = new Map();
  for (const r of righe) {
    const x = rend(r);
    if (!x || !x.every((v) => Number.isFinite(v))) return vuoto;
    rendimenti.set(r.ticker, x);
  }
  const pesi = new Map(righe.map((r) => [r.ticker, num(r.controvalore)]));
  const totPesi = [...pesi.values()].reduce((a, b) => a + b, 0);
  if (!(totPesi > 0)) return vuoto;
  const serie = new Array(n - 1).fill(0);
  for (const [tk, w] of pesi) rendimenti.get(tk).forEach((v, i) => { serie[i] += (w / totPesi) * v; });
  const media = serie.reduce((a, b) => a + b, 0) / serie.length;
  const volPct = Math.sqrt(serie.reduce((a, v) => a + (v - media) ** 2, 0) / serie.length) * Math.sqrt(252) * 100;
  const cum = [1];
  for (const v of serie) cum.push(cum[cum.length - 1] * (1 + v));
  let picco = cum[0], peggio = 0;
  for (const v of cum) {
    if (v > picco) picco = v;
    else peggio = Math.min(peggio, v / picco - 1);
  }
  const piccoMax = Math.max(...cum);
  const ddOggiPct = piccoMax > 0 ? (cum[cum.length - 1] / piccoMax - 1) * 100 : null;
  /* correlazione media a coppie sugli stessi rendimenti (come app.js) */
  const tks = righe.map((r) => r.ticker);
  const cs = [];
  for (let i = 0; i < tks.length; i++) for (let j = i + 1; j < tks.length; j++) {
    const a = rendimenti.get(tks[i]), b = rendimenti.get(tks[j]);
    const ma = a.reduce((x, v) => x + v, 0) / a.length, mb = b.reduce((x, v) => x + v, 0) / b.length;
    let c = 0, va = 0, vb = 0;
    for (let k = 0; k < a.length; k++) { c += (a[k] - ma) * (b[k] - mb); va += (a[k] - ma) ** 2; vb += (b[k] - mb) ** 2; }
    if (va && vb) cs.push(c / Math.sqrt(va * vb));
  }
  const rho = cs.length ? cs.reduce((a, b) => a + b, 0) / cs.length : null;
  const hh = [...pesi.values()].reduce((a, w) => a + (w / totPesi) ** 2, 0);
  const den = rho == null ? null : (1 - rho) * hh + rho;
  const eff = den != null && den > 0 ? 1 / den : null;
  if (![eff, rho, volPct, ddOggiPct].every((v) => v != null && Number.isFinite(v))) return vuoto;
  return { eff, rho, volPct, ddOggiPct, ddMaxPct: peggio * 100,
    n: righe.length, inLibro: ammesse.length, esclusi, sedute: n - 1 };
}

/* la vista intera, in un oggetto solo: è ciò che C19/valida_breve consumano. */
export function vistaSnapshot(data) {
  return {
    snapshotId: snapshotId(data),
    eurusd: num(data && data.eurusd),
    denominatori: denominatoriSnapshot(data),
    rischio: rischioSnapshot(data),
    libro: profiloLibroSnapshot(data),
  };
}

/* ── il verso opposto: i numeri come il breve li stampa ─────────────────────────────────
   Ogni campo è null se la forma attesa non c'è: il validatore distingue "assente
   dichiarato" (fallback testuale) da "assente in silenzio" guardando entrambi.
   ⚠ audit v579 — ANCORATE ALLA RIGA: RV5/beta/VaR/ES e i loro fallback si leggono
   SOLO dalla riga "3 TERMOMETRO" (denominatori/FX dalla riga 1, snapshot
   dall'intestazione). Cercarle in tutto il testo lasciava che una copia altrove
   (appendice incollata, riga posizioni) coprisse l'assenza sulla riga vera: il
   gate passava per un numero che il breve, dove deve stare, non aveva. */
export function estraiNumeriBreve(breve) {
  const t = typeof breve === "string" ? breve : "";
  const righe = t.split("\n");
  const riga = (re) => righe.find((l) => re.test(l)) || "";
  const intestazione = righe[0] || "";
  const riga1 = riga(/^1 DENOMINATORI\b/);
  const riga3 = riga(/^3 TERMOMETRO\b/);
  const riga4 = riga(/^4 CONCENTRAZIONE\b/);
  const m = (testo, re) => { const x = testo.match(re); return x ? x.slice(1) : null; };
  const snap = m(intestazione, /snapshot (\d{4}-\d{2}-\d{2}T[\d:]+(?:\.\d+)?Z)/);
  const den = m(riga1, /azionario €([\d.,]+) \+ BTP €([\d.,]+) \+ liquidita' €([\d.,]+) = patrimonio €([\d.,]+)/);
  const fx = m(riga1, /EUR\/USD ([\d.,]+) snapshot/);
  /* base/solo-VXN possono essere "n.d." dichiarati (pc() in app.js) con p
     numerica: vanno letti come null DICHIARATO, non far sparire tutta la RV5. */
  const rv5 = m(riga3, /P\(RV5>30% ann\.\) ([\d,]+)% \[base (?:([\d,]+)%|n\.d\.), solo-VXN (?:([\d,]+)%|n\.d\.)\]/);
  const beta = m(riga3, /Beta libro (-?[\d,]+)/);
  const varH = m(riga3, /VaR95 storico 1g ([\d,]+)% azionario €([\d.,]+)/);
  const esH = m(riga3, /ES95 storico ([\d,]+)% azionario €([\d.,]+)/);
  /* v579 riga 4: scommesse con denominatore n/inLibro, vol/DD oggi-max e
     sedute — ancorate alla riga vera come RV5/VaR (audit T9). */
  const scomm = m(riga4, /scommesse effettive ([\d,]+) su (\d+)\/(\d+) nomi/);
  const volDd = m(riga4, /vol annua ([\d,]+)% DD oggi\/max (-?[\d,]+)\/(-?[\d,]+)% \((\d+) sedute\)/);
  return {
    snapshotId: snap ? snap[0] : null,
    denominatori: den ? {
      azionarioEur: parseNumeroIt(den[0]), btpEur: parseNumeroIt(den[1]),
      liquiditaEur: parseNumeroIt(den[2]), patrimonioEur: parseNumeroIt(den[3]),
    } : null,
    /* ⚠ FX NON passa da parseNumeroIt: lì "1.123" è un gruppo-migliaia (1123),
       giusto per gli importi € ma falso per un cambio stampato in formato
       inglese a 3 decimali. Per EUR/USD il punto è sempre decimale e la
       virgola, se c'è, è il decimale italiano: 1,0703 e 1.123 valgono uguale. */
    eurusd: fx ? parseNumeroIt(fx[0].includes(",") ? fx[0] : fx[0].replace(".", ",")) : null,
    eurusdAssenteDichiarato: /EUR\/USD n\.d\. snapshot/.test(riga1),
    rv5: rv5 ? {
      pPct: parseNumeroIt(rv5[0]),
      basePct: rv5[1] != null ? parseNumeroIt(rv5[1]) : null,
      soloVxnPct: rv5[2] != null ? parseNumeroIt(rv5[2]) : null,
    } : null,
    termometroNonCalcolato: /non calcolato/.test(riga3),
    betaLibro: beta ? parseNumeroIt(beta[0]) : null,
    betaAssenteDichiarato: /Beta libro n\.d\./.test(riga3),
    var95Hist: varH ? { pct: parseNumeroIt(varH[0]), eur: parseNumeroIt(varH[1]) } : null,
    varAssenteDichiarato: /VaR95 storico 1g n\.d\. \(storico assente, nessun fallback parametrico\)/.test(riga3),
    es95Hist: esH ? { pct: parseNumeroIt(esH[0]), eur: parseNumeroIt(esH[1]) } : null,
    esAssenteDichiarato: /ES95 storico n\.d\./.test(riga3),
    libro: scomm ? {
      eff: parseNumeroIt(scomm[0]), n: parseInt(scomm[1], 10), inLibro: parseInt(scomm[2], 10),
      volPct: volDd ? parseNumeroIt(volDd[0]) : null,
      ddOggiPct: volDd ? parseNumeroIt(volDd[1]) : null,
      ddMaxPct: volDd ? parseNumeroIt(volDd[2]) : null,
      sedute: volDd ? parseInt(volDd[3], 10) : null,
    } : null,
    libroAssenteDichiarato: /scommesse\/vol\/DD n\.d\./.test(riga4),
  };
}
