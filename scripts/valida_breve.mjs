#!/usr/bin/env node
/* ═══ v579 — VALIDATORE CONDIVISO DEL PACCHETTO BREVE ═══════════════════════════════════
   Residuo P1 post-v578: le guardie sul breve vivevano in tre copie divergenti —
   emit (budget+spie+igiene), redteam I3b (igiene+budget max), coherence C19
   (budget+snapshot+patrimonio+RV5+VaR) — ognuna cieca a ciò che le altre vedevano
   (ES mai riconciliato, denominatori solo patrimonio, base/solo-VXN mai letti).
   Qui sta UNA validazione sola, pura, sopra scripts/snapshot_view.mjs (fonte unica
   dei valori attesi): emit, redteam e coherence la chiamano con le loro opzioni e
   trasformano `problemi` nel proprio verdetto (exit 1 / violazione / flag C19).

   Opzioni (i default sono il contratto di pubblicazione, v576/v578):
   - budgetMin/budgetMax/maxRighe: misura del breve (redteam abbassa budgetMin:
     negli scenari avvelenati un breve corto non è il difetto sotto esame);
   - appendice: testo completo — RV20/DD5 devono stare LÌ (termometro
     completo), non nel breve (gate stress v574). Se RV5 è presente
     l'appendice è RICHIESTA di default (appendiceRichiesta): ometterla non
     deve spegnere il controllo in silenzio (audit v579);
   - numerico: riconciliazione completa contro data.json; senza data è un
     problema dichiarato, mai un verde per assenza.
   Tolleranze = solo arrotondamento di stampa: importi all'euro (±1 €, somma
   interna ±2 €), percentuali a una cifra (±0,15pp), beta a due (±0,015),
   EUR/USD a quattro (±0,00015). Oltre, è divergenza, non resa tipografica. */
import { vistaSnapshot, estraiNumeriBreve } from "./snapshot_view.mjs";

/* spie di portafoglio nel file PUBBLICO: il breve essenziale porta le posizioni per
   decisione v576, ma non i blocchi-libro dell'appendice (stessa lista di emit v578). */
const SPIE = ["SITUAZIONE PATRIMONIALE", "IL SUO LIBRO", "quote a carico"];
const IGIENE = [
  ["undefined", /undefined/],
  ["NaN", /\bNaN\b/],
  ["Infinity", /Infinity/],
  /* segno DOPO la valuta ("€-100", "$-100", "€ -100") è resa malformata;
     il negativo legittimo è "-€100"/"-$100" e non va segnalato. */
  ["valuta-negativo", /[$€]\s*-\d/],
  ["n,d.", /n,d\./],
  ["prescrizione", /\b(COMPRA|VENDI) ~|stop trailing/i],
];

export function validaBreve(breve, data, opts = {}) {
  const {
    appendice = null,
    appendiceRichiesta = true,
    budgetMin = 4500,
    budgetMax = 6500,
    maxRighe = 75,
    numerico = true,
  } = opts;
  const problemi = [];
  const testo = typeof breve === "string" ? breve : "";
  const righe = testo ? testo.split("\n").length : 0;
  const misure = { char: testo.length, righe };

  if (!testo) {
    return { ok: false, problemi: ["breve vuoto o non testuale"], misure };
  }
  if (testo.length < budgetMin || testo.length > budgetMax)
    problemi.push(`budget ${testo.length} char fuori ${budgetMin}-${budgetMax}`);
  if (righe > maxRighe) problemi.push(`righe ${righe} oltre ${maxRighe}`);
  for (const spia of SPIE)
    if (testo.includes(spia)) problemi.push(`contiene "${spia}" (blocco-libro nel breve pubblico)`);
  for (const [nome, re] of IGIENE)
    if (re.test(testo)) problemi.push(`igiene: contiene ${nome}`);
  /* gate stress v574: RV20/DD5 solo in appendice, mai nel breve */
  if (testo.includes("P(RV20") || testo.includes("P(MaxDD5"))
    problemi.push("RV20/DD5 nel breve nonostante gate stress (appendice)");

  if (!numerico) return { ok: problemi.length === 0, problemi, misure };
  if (!data || typeof data !== "object") {
    problemi.push("data.json assente: riconciliazione numerica impossibile (verde per assenza vietato)");
    return { ok: false, problemi, misure };
  }

  const vista = vistaSnapshot(data);
  const letto = estraiNumeriBreve(testo);
  misure.snapshotId = vista.snapshotId;
  const vicino = (nome, stampato, atteso, toll, unita = "") => {
    /* gate assenza (audit v579): atteso null + stampato presente è un numero
       senza sorgente in data.json, non un campo da ignorare — prima vicino()
       tornava in silenzio e beta/FX/base-RV5 inventati passavano. */
    if (atteso == null) {
      if (stampato != null)
        problemi.push(`${nome}: stampato ${stampato}${unita} nel breve ma assente in data.json`);
      return;
    }
    if (stampato == null) { problemi.push(`${nome}: numerico assente nel breve (atteso ${atteso}${unita})`); return; }
    if (Math.abs(stampato - atteso) > toll)
      problemi.push(`${nome}: breve ${stampato}${unita} != data.json ${atteso}${unita} (scarto ${Math.abs(stampato - atteso).toFixed(4)} > tolleranza ${toll})`);
  };

  /* snapshot_id: identità esatta, nessuna tolleranza — un breve di un altro
     snapshot riconciliato contro questo data.json è la classe C18/pacchetto stantio. */
  if (!vista.snapshotId) problemi.push("snapshot_id assente/malformato in data.json (updated_at)");
  else if (!letto.snapshotId) problemi.push("snapshot_id assente nell'intestazione del breve");
  else if (letto.snapshotId !== vista.snapshotId)
    problemi.push(`snapshot breve ${letto.snapshotId} != data.json ${vista.snapshotId}`);

  vicino("EUR/USD", letto.eurusd, vista.eurusd, 0.00015);
  if (vista.eurusd == null && letto.eurusd == null && !letto.eurusdAssenteDichiarato)
    problemi.push("EUR/USD assente senza fallback dichiarato nel breve (\"n.d.\")");

  /* denominatori: tutti e quattro, più la somma interna di entrambi i lati */
  const den = vista.denominatori;
  if (!den.completo) {
    problemi.push("denominatori incompleti in data.json (totals.denominatori): breve non riconciliabile");
  } else {
    if (Math.abs(den.scartoEur) > 0.01)
      problemi.push(`denominatori data.json incoerenti: azionario+BTP+liquidita' - patrimonio = ${den.scartoEur.toFixed(2)} €`);
    if (!letto.denominatori) {
      problemi.push("riga 1 DENOMINATORI non leggibile nel breve (forma attesa azionario+BTP+liquidita'=patrimonio)");
    } else {
      vicino("denominatore azionario", letto.denominatori.azionarioEur, den.azionarioEur, 1, " €");
      vicino("denominatore BTP", letto.denominatori.btpEur, den.btpEur, 1, " €");
      vicino("denominatore liquidita'", letto.denominatori.liquiditaEur, den.liquiditaEur, 1, " €");
      vicino("patrimonio", letto.denominatori.patrimonioEur, den.patrimonioEur, 1, " €");
      const d = letto.denominatori;
      if ([d.azionarioEur, d.btpEur, d.liquiditaEur, d.patrimonioEur].every((v) => v != null)) {
        const scarto = d.azionarioEur + d.btpEur + d.liquiditaEur - d.patrimonioEur;
        if (Math.abs(scarto) > 2)
          problemi.push(`somma denominatori nel breve non torna: scarto ${scarto.toFixed(2)} € oltre arrotondamento`);
      }
    }
  }

  /* termometro RV5: p, base storica e solo-VXN — o fallback dichiarato, mai silenzio */
  const r = vista.rischio;
  if (r.rv5.p != null) {
    if (!letto.rv5) problemi.push("RV5 numerica assente nel breve (termometro presente in data.json)");
    else {
      vicino("P(RV5)", letto.rv5.pPct, r.rv5.p * 100, 0.15, "%");
      vicino("P(RV5) base storica", letto.rv5.basePct, r.rv5.baseStorica != null ? r.rv5.baseStorica * 100 : null, 0.15, "%");
      vicino("P(RV5) solo-VXN", letto.rv5.soloVxnPct, r.rv5.soloVxn != null ? r.rv5.soloVxn * 100 : null, 0.15, "%");
    }
    if (appendice == null) {
      if (appendiceRichiesta)
        problemi.push("appendice assente: termometro completo (RV20/DD5) non verificabile con RV5 presente");
    } else if (!appendice.includes("TERMOMETRO VOLATILITA"))
      problemi.push("termometro completo (RV20/DD5) assente in appendice");
  } else {
    if (letto.rv5) problemi.push("RV5 numerica nel breve ma termometro assente in data.json");
    else if (!letto.termometroNonCalcolato)
      problemi.push("termometro assente senza fallback dichiarato nel breve (\"non calcolato\")");
  }

  vicino("beta libro", letto.betaLibro, r.betaLibro, 0.015);
  if (r.betaLibro == null && letto.betaLibro == null && !letto.betaAssenteDichiarato)
    problemi.push("beta libro assente senza fallback dichiarato nel breve (\"n.d.\")");

  /* VaR/ES storici: % ed €; assenza = fallback dichiarato, parametrico ≠ storico */
  const coda = (nome, lettoCoda, atteso, param, assenteDichiarato) => {
    /* coppia %/€ incompleta in data.json (audit v579): pct null con € presente
       (o viceversa) è un dato rotto a metà — il fallback dichiarato nel breve
       non lo copre, e vicino() da solo lo vedeva solo se il breve stampava. */
    if ((atteso.pct == null) !== (atteso.eur == null))
      problemi.push(`${nome} storico: coppia incompleta in data.json (pct ${atteso.pct}, eur ${atteso.eur})`);
    if (atteso.pct != null) {
      if (!lettoCoda) { problemi.push(`${nome} storico numerico assente nel breve`); return; }
      vicino(`${nome} storico %`, lettoCoda.pct, atteso.pct, 0.15, "%");
      vicino(`${nome} storico €`, lettoCoda.eur, atteso.eur, 1, " €");
    } else if (lettoCoda) {
      const sostituto = param.pct != null && Math.abs(lettoCoda.pct - param.pct) <= 0.15;
      problemi.push(`${nome} storico nel breve (${lettoCoda.pct}%) ma assente in data.json`
        + (sostituto ? `: è il parametrico (${param.pct}%) travestito da storico` : ""));
    } else if (assenteDichiarato === false) {
      problemi.push(`${nome} storico assente senza fallback dichiarato nel breve`);
    }
  };
  coda("VaR95", letto.var95Hist, r.var95Hist, r.var95Param, letto.varAssenteDichiarato);
  coda("ES95", letto.es95Hist, r.es95Hist, r.es95Param, letto.esAssenteDichiarato);

  /* v579 C19 scommesse/vol/DD oggi-max: riconciliati contro la vista canonica
     (profiloLibroSnapshot) SE stampati in riga 4 — eff a 2 cifre (±0,015),
     denominatore n/inLibro e sedute esatti, vol/DD a 1 cifra (±0,15pp).
     Non stampati = nessun gate (contratto "se stampate"); ma un "n.d."
     dichiarato mentre data.json li calcola è un'assenza falsa e si nomina. */
  const lib = vista.libro || {};
  misure.libro = lib;
  if (letto.libro) {
    if (lib.eff == null) {
      problemi.push(`scommesse effettive stampate (${letto.libro.eff} su ${letto.libro.n}/${letto.libro.inLibro}) ma non calcolabili in data.json (sparks>=120: ${lib.n}/${lib.inLibro} nomi)`);
    } else {
      vicino("scommesse effettive", letto.libro.eff, lib.eff, 0.015);
      if (letto.libro.n !== lib.n || letto.libro.inLibro !== lib.inLibro)
        problemi.push(`denominatore scommesse: breve ${letto.libro.n}/${letto.libro.inLibro} nomi != data.json ${lib.n}/${lib.inLibro} (esclusi ${lib.esclusi.join("/") || "nessuno"})`);
      if (letto.libro.volPct != null) vicino("vol annua libro", letto.libro.volPct, lib.volPct, 0.15, "%");
      if (letto.libro.ddOggiPct != null) vicino("DD oggi libro", letto.libro.ddOggiPct, lib.ddOggiPct, 0.15, "%");
      if (letto.libro.ddMaxPct != null) vicino("DD max libro", letto.libro.ddMaxPct, lib.ddMaxPct, 0.15, "%");
      if (letto.libro.sedute != null && letto.libro.sedute !== lib.sedute)
        problemi.push(`sedute vol/DD: breve ${letto.libro.sedute} != data.json ${lib.sedute}`);
    }
  } else if (letto.libroAssenteDichiarato && lib.eff != null) {
    problemi.push(`scommesse/vol/DD dichiarati n.d. nel breve ma calcolabili in data.json (eff ${lib.eff.toFixed(2)} su ${lib.n}/${lib.inLibro} nomi)`);
  }

  return { ok: problemi.length === 0, problemi, misure };
}
