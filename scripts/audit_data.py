#!/usr/bin/env python3
"""Gate di qualità sul data.json GENERATO (gira in Actions subito dopo la pipeline).
Violazioni HARD (bug di codice, mai legittime) → exit 1 e il commit dei dati si ferma;
anomalie SOFT (dati di mercato mancanti/degradati) → solo warning, i dati passano.
Uso: python3 scripts/audit_data.py [path/data.json]"""
import json
import sys
from pathlib import Path

path = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "data" / "data.json")
d = json.loads(path.read_text())
rows = [r for r in d.get("portfolio", []) if r.get("currency") == "USD"]
wl = d.get("watchlist", [])
# v548 — le posizioni azionarie stanno in watchlist (qta/pmc sovrapposti dalla pipeline),
# non piu' in portfolio: MCR, stop e sortino guardavano l'array vecchio, vuoto, e i gate
# HARD erano armati su un insieme senza elementi. Il perimetro e' chi ha una posizione.
posizioni = [r for r in wl + (d.get("portfolio") or [])
             if (r.get("qta") or r.get("qty")) and r.get("currency") != "EUR"]
hard, soft = [], []

# HARD 1: mai un P/E positivo con EPS TTM negativo (igiene v90)
for r in rows + wl:
    st = r.get("stats") or {}
    eps = r.get("eps") if r.get("eps") is not None else st.get("eps_ttm")
    if eps is not None and eps < 0:
        if r.get("pe"):
            hard.append(f"{r['ticker']}: pe={r['pe']} con EPS {eps}<0")
        if st.get("pe_ttm"):
            hard.append(f"{r['ticker']}: stats.pe_ttm={st['pe_ttm']} con EPS {eps}<0")

# HARD 2: MCR deve sommare ~100% (se presente)
mcr = [r["risk_contrib_pct"] for r in posizioni if r.get("risk_contrib_pct") is not None]
if mcr and not 90 <= sum(mcr) <= 110:
    hard.append(f"MCR somma {sum(mcr):.1f}% (atteso ~100%)")

# HARD 3: nessun PEG <= 0 nel payload (la pipeline li azzera)
for r in rows + wl:
    peg = (r.get("stats") or {}).get("peg")
    if peg is not None and peg <= 0:
        hard.append(f"{r['ticker']}: peg={peg} <= 0 nel payload")

# HARD 3b: float_pct impossibile (>100%) non deve MAI arrivare nel payload — mislead l'AI
# (multi-classe/ADR con unità Yahoo incompatibili). La pipeline lo nullifica: qui è il gate.
for r in rows + wl:
    fp = (r.get("stats") or {}).get("float_pct")
    if fp is not None and fp > 100:
        hard.append(f"{r['ticker']}: float_pct={fp}% > 100 (impossibile: unità Yahoo incompatibili, va nullificato)")

# HARD 3c: put/call ratio sano (proxy sentiment di mercato, non un singolo titolo illiquido)
pc = (macro_pc := d.get("macro", {}).get("putcall") or {}).get("ratio")
if pc is not None and (pc <= 0 or pc > 5):
    hard.append(f"put/call ratio {pc} fuori range plausibile (0,05–5]: simbolo sbagliato? (era BSX=singolo titolo)")

# HARD 4b (v115, post-incidente SNDK limite $40/stop -$366): in borsa non esistono valori
# ≤ 0 — stop, prezzi e supporti negativi o nulli nel payload sono SEMPRE un bug di codice.
# E uno stop oltre 3× il prezzo è il residuo di un run avvelenato, non un ancoraggio legittimo.
for r in rows + wl:
    px = r.get("price")
    for k in ("price", "support", "resistance", "atr_14"):
        v = r.get(k)
        if v is not None and (not isinstance(v, (int, float)) or v != v or v <= 0):
            hard.append(f"{r['ticker']}: {k}={v} ≤ 0 o non-finito nel payload")
    # supporto MAIN scollegato dal prezzo (>60% sotto): finestra recente rotta → warn rumoroso
    if r.get("support") and px and r["support"] < px * 0.4:
        soft.append(f"{r['ticker']}: support {r['support']} < 40% del prezzo {px} — finestra supporti da verificare")

# HARD 5 (post-incidente margin debt): spazzatura macro NON flaggata non deve MAI passare.
# La spazzatura FLAGGATA (data_quality) è un degrado dichiarato → warn, la pipeline vive.
macro = d.get("macro", {})
md = macro.get("margin_debt") or {}
if md and "FINRA" in str(md.get("series", "")) and md.get("value", 0) < 800_000:
    hard.append(f"margin debt 'FINRA' a ${md.get('value'):,}M < $800 mld nel 2026 senza flag: spazzatura non intercettata")
if md and md.get("unreliable") and not any(c.get("key") == "margin_debt" and c.get("status") in ("unreliable", "implausible")
                                           for c in (d.get("data_quality") or {}).get("checks", [])):
    hard.append("margin debt unreliable ma non presente nei check di data_quality")
vix_v = (macro.get("vix") or {}).get("value")
if vix_v is not None and not 5 <= vix_v <= 150:
    hard.append(f"VIX {vix_v} fuori range [5,150] non nullato")
for i in macro.get("indicators", []):
    if i.get("key") in ("cpi", "pce") and str(i.get("value")).strip() in ("0%", "0.0%"):
        hard.append(f"{i['key']} a 0% nel payload: spazzatura non nullata")

# SOFT: wall opzioni implausibili (chain degenere/0DTE) — la pipeline li filtra, qui sentinella
for tk, oc in (d.get("options") or {}).items():
    row = next((r for r in rows + wl if r.get("ticker") == tk), None)
    px = (row or {}).get("price")
    e0 = (oc.get("expiries") or [{}])[0]
    for wname in ("call_wall", "put_wall"):
        w = e0.get(wname)
        if w and px and not (px * 0.4 <= w <= px * 2.5):
            soft.append(f"{tk}: {wname}={w} implausibile vs spot {px} (chain degenere?)")

# HARD 6 (v551+): campi giudizio legacy NON devono rientrare nel payload pubblicato.
# Il generatore non li emette piu'; se compaiono, e' uno snapshot pre-v551 ripubblicato
# o una regressione: il commit dei dati si ferma invece di farli leggere a UI/pacchetto.
_legacy = [(r.get("ticker"), k) for r in rows + wl + (d.get("portfolio") or [])
           for k in ("signal", "signal_class", "health", "fin_health", "stop_atr", "stop_violated") if k in r]
if _legacy:
    hard.append(f"campi legacy v551 nel payload: {len(_legacy)} occorrenze "
                f"({sorted({k for _, k in _legacy})}), es. {_legacy[:4]}")

# SOFT freschezza: seduta di maggioranza vs updated_at; finestra rischio; trimestrali passate
from collections import Counter as _Counter
from datetime import datetime as _dt
_sed = _Counter(str(r["price_asof"])[:10] for r in wl if r.get("price_asof"))
if _sed and d.get("updated_at"):
    _mag, _n = _sed.most_common(1)[0]
    _eta = (_dt.fromisoformat(d["updated_at"].replace("Z", "+00:00")).date()
            - _dt.fromisoformat(_mag).date()).days
    if _eta > 4:
        soft.append(f"prezzi: seduta di maggioranza {_mag} ({_n} righe), {_eta} giorni prima del run")
if posizioni and (d.get("totals") or {}).get("finestra_sedute") is None:
    soft.append("totals.finestra_sedute assente: finestra delle misure di rischio non dichiarata")
for r in posizioni:
    if r.get("earnings_date") and d.get("updated_at") and str(r["earnings_date"])[:10] < d["updated_at"][:10]:
        soft.append(f"{r['ticker']}: earnings_date {r['earnings_date']} gia' passata allo snapshot")

# SOFT v553: blocchi options/predictions/futures devono avere check freschezza o assenza dichiarata
_keys={c.get("key") for c in (d.get("data_quality") or {}).get("checks",[])}
for _k in ("blocco_options","blocco_predictions","blocco_futures","snapshot_eta"):
    if _k not in _keys:
        soft.append(f"data_quality: check {_k} assente (snapshot pre-v553 o regressione sorveglianza)")
# SOFT: alert dichiarati dalla validazione macro (degradi noti, non blocking)
for a in (d.get("data_quality") or {}).get("alerts", []):
    soft.append(f"data_quality: {a}")

# SOFT: campi quant attesi dopo un run completo
# ⚠ v279 — SOLO SE C'E' UN PORTAFOGLIO. Sharpe, Sortino, VaR e beta sono metriche DI POSIZIONI:
# da v272 la pipeline non ne calcola piu' (il CEO ha chiuso il portafoglio in v256), quindi
# questi quattro campi sono null per costruzione e l'audit avvisava a ogni run. Un avviso che
# suona sempre viene ignorato — e allora smette di servire anche il giorno in cui ha ragione.
# Non e' un controllo indebolito: e' un controllo che ha smesso di avere un soggetto, e resta
# armato per il giorno in cui il portafoglio tornasse.
t = d.get("totals", {})
# ⚠ solo le posizioni AZIONARIE: Sharpe, Sortino, VaR e beta si calcolano sul comparto
# azionario, e il BTP non ha una serie di rendimenti (la pipeline lo esclude dalla varianza —
# e' la stessa distinzione, "denominatori diversi", gia' documentata in CLAUDE.md per v205).
# Con il solo BTP in portafoglio quei quattro campi sono null a ragione, non per un guasto.
_azioni = posizioni
if _azioni:
    for k in ("portfolio_sharpe_ratio", "portfolio_sortino_ratio", "var95_hist_pct", "portfolio_beta_ndx"):
        if t.get(k) is None:
            soft.append(f"totals.{k} n.d.")
n_sortino = sum(1 for r in posizioni if r.get("sortino_1y") is not None)
if posizioni and n_sortino < len(posizioni) * 0.7:
    soft.append(f"sortino_1y presente solo su {n_sortino}/{len(posizioni)} titoli")

for m in soft:
    print(f"WARN  {m}")
for m in hard:
    print(f"HARD  {m}")
print(f"\naudit: {len(hard)} violazioni hard, {len(soft)} warning su {path.name} ({len(rows)} ptf / {len(wl)} wl)")
sys.exit(1 if hard else 0)
