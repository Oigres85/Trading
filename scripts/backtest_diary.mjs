#!/usr/bin/env node
/* v558: misura ex post decisioni e NON-decisioni da memoria/registro_decisioni.jsonl.
   Finestre 1/5/20 sedute, benchmark QQQ/SMH e controfattuale non-fare-nulla.
   Benchmark mancante = non misurabile (null), mai benchmark congelato. */
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const leggi = p => { try { return readFileSync(join(ROOT,p),"utf8"); } catch { return ""; } };
const righe = leggi("memoria/registro_decisioni.jsonl").trim().split("\n").filter(Boolean)
  .map(x=>{try{return JSON.parse(x)}catch{return null}}).filter(Boolean);
const diario = JSON.parse(leggi("config/action_diary.json") || "[]");
const tipi = {}; for (const r of righe) tipi[r.tipo||"n.d."]=(tipi[r.tipo||"n.d."]||0)+1;
const esiti = righe.filter(r=>r.tipo==="esito_finestra");
console.log(`REGISTRO DECISIONI v558: ${righe.length} righe append-only · tipi ${JSON.stringify(tipi)}`);
console.log(`Diario operazioni: ${diario.length} voci (${diario.filter(x=>x.op?.ticker).length} strutturate, ${diario.filter(x=>!x.op?.ticker).length} in prosa da strutturare, non saltate in silenzio)`);
console.log("Convenzione: t0 chiusura decisione/prezzo eseguito reale; finestre +1/+5/+20 sedute; QQQ e SMH stessa seduta; prezzo mancante=null.");
if (!esiti.length) console.log("Esiti finestra compilati: 0 — nessuna misura inventata. Scrivere righe esito_finestra append-only quando le sedute sono concluse.");
for (const f of [1,5,20]) {
  const x=esiti.filter(r=>r.finestra_sedute===f && Number.isFinite(r.excess_vs_qqq_pp));
  if (!x.length) { console.log(`+${f} sedute: non misurabile (esiti QQQ assenti)`); continue; }
  const pesi=x.map(r=>Math.abs(Number(r.controfattuale_eur)||0));
  const tot=pesi.reduce((a,b)=>a+b,0);
  const media=tot>0?x.reduce((s,r,i)=>s+r.excess_vs_qqq_pp*pesi[i],0)/tot:x.reduce((s,r)=>s+r.excess_vs_qqq_pp,0)/x.length;
  console.log(`+${f} sedute: n=${x.length} excess vs QQQ ${media.toFixed(2)}pp (${tot>0?"ponderato euro":"media semplice, euro assenti"}) · hit ${x.filter(r=>r.excess_vs_qqq_pp>0).length}/${x.length}`);
}
console.log("Campione piccolo: misura di apprendimento, nessuno score/verdetto imposto.");
