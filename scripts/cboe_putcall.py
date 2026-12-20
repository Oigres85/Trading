#!/usr/bin/env python3
"""v570 — MEMORIA CBOE PUT/CALL: una derivazione sola, due scrittori dichiarati.

Prima la memoria `memoria/cboe_putcall.jsonl` la scriveva solo il giro manuale di
analisi (`posizionamento.py`): ferma dal 20/11/2026 in silenzio, finche' la v569
non ne ha fatto un check dichiarato. Ora il nucleo vive qui (modulo puro, sola
libreria standard) e lo usano entrambi: `posizionamento.py` per la lettura del
posizionamento e la pipeline giornaliera (`update_data.py`, best-effort) per
tenere la serie fresca. Due copie della stessa domanda divergono (v161).

Fonte gratuita: CBOE, statistiche giornaliere di mercato (cdn.cboe.com, un file
per seduta). Una seduta senza file risponde 403/404: vecchia di oltre
MARGINE_ASSENTE giorni e' una borsa chiusa e si registra come assenza; recente e'
un file non ancora pubblicato e NON si registra. Un errore di rete non e'
un'assenza: si conta fra le NON lette e la freschezza resta quella vera (v389).
Mai valori inventati: se la fonte tace, il flag stale della pipeline lo dice.
"""
from __future__ import annotations

import gzip
import json
import re
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

RADICE = Path(__file__).resolve().parent.parent
CACHE_PC = RADICE / "memoria" / "cboe_putcall.jsonl"
URL_PC = "https://cdn.cboe.com/data/us/options/market_statistics/daily/{d}_daily_options"
GIORNI_PC = 380          # giorni di calendario tenuti in memoria (un anno di sedute e un margine)
MARGINE_ASSENTE = 4      # un giorno feriale senza file, piu' vecchio di cosi', e' una borsa chiusa
PARALLELI = 6            # fonti gratuite: non si martellano (v399)
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"}

RATIO = {"EQUITY PUT/CALL RATIO": "azioni", "TOTAL PUT/CALL RATIO": "totale", "INDEX PUT/CALL RATIO": "indici",
         "SPX + SPXW PUT/CALL RATIO": "spx", "CBOE VOLATILITY INDEX (VIX) PUT/CALL RATIO": "vix",
         "EXCHANGE TRADED PRODUCTS PUT/CALL RATIO": "etp"}

# v571 — le chiavi attese in ogni seduta utile: validate_macro dichiara il
# degrado parziale se l'ultima riga ne perde una (prima: riga «utile» con la
# sola azioni passava il check di freschezza e spx/vix sparivano in silenzio).
CHIAVI_ATTESE = ("spx", "indici", "vix", "azioni")


def chiave_ratio(nome):
    """Nome pubblicato CBOE -> chiave di memoria, matching NORMALIZZATO (v571).

    Il match esatto sul nome intero si rompeva a ogni variante editoriale
    della borsa («SPX PUT/CALL RATIO» senza «+ SPXW», spazi/punteggiatura
    diversi): la chiave spariva dalla riga senza un errore. Ora si
    normalizza (maiuscole, non-alfanumerici -> spazio) e si classifica per
    prefisso/parola: SPX* in testa -> spx (SPX, SPXW, SPX+SPXW), VIX come
    parola -> vix (prima di INDEX: «VOLATILITY INDEX (VIX)» e' il vix, non
    gli indici), poi EQUITY/TOTAL/INDEX/EXCHANGE TRADED PRODUCTS."""
    norm = re.sub(r"[^A-Z0-9]+", " ", str(nome or "").upper()).strip()
    if not norm:
        return None
    if norm in RATIO:
        return RATIO[norm]
    parole = norm.split()
    if parole[0].startswith("SPX"):
        return "spx"
    if "VIX" in parole:
        return "vix"
    if "EQUITY" in parole:
        return "azioni"
    if "TOTAL" in parole:
        return "totale"
    if "INDEX" in parole:
        return "indici"
    if parole[:2] == ["EXCHANGE", "TRADED"] or "ETP" in parole:
        return "etp"
    return None


def scarica(url, timeout=30):
    """GET con compressione: il file di seduta e' piccolo, la forma e' quella di posizionamento."""
    req = urllib.request.Request(url, headers={**UA, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        dati = r.read()
        return gzip.decompress(dati) if r.headers.get("Content-Encoding") == "gzip" else dati


def leggi_pc(j, d):
    """Il file CBOE di una seduta → una riga di memoria. I rapporti sono quelli PUBBLICATI dalla borsa, a due
    decimali: ricalcolarli dai volumi darebbe una seconda resa della stessa grandezza (v415)."""
    r = {"data": d}
    for x in (j or {}).get("ratios") or []:
        k = chiave_ratio(x.get("name", ""))
        if k:
            # SPXW da solo non sovrascrive un SPX/SPX+SPXW gia' letto: sono
            # perimetri diversi e l'ordine di pubblicazione non e' una regola.
            if k == "spx" and "spx" in r and re.sub(
                    r"[^A-Z0-9]+", " ", str(x.get("name", "")).upper()).split()[:1] == ["SPXW"]:
                continue
            try:
                r[k] = float(x["value"])
            except (KeyError, TypeError, ValueError):
                pass
    vol = {v.get("name"): v for v in ((j or {}).get("EQUITY OPTIONS") or [])}.get("VOLUME") or {}
    if vol.get("put") is not None and vol.get("call") is not None:
        r["azioni_put"], r["azioni_call"] = vol["put"], vol["call"]
    return r


def leggi_memoria_pc(p=CACHE_PC):
    out = {}
    try:
        testo = Path(p).read_text(encoding="utf-8")
    except OSError:
        return out
    for riga in testo.splitlines():
        try:
            r = json.loads(riga)
        except ValueError:
            continue
        if isinstance(r, dict) and r.get("data"):
            out[r["data"]] = r
    return out


def scrivi_memoria_pc(righe, p=CACHE_PC):
    Path(p).write_text("".join(json.dumps(righe[d], ensure_ascii=False, sort_keys=True) + "\n" for d in sorted(righe)),
                       encoding="utf-8")


def giorni_mancanti(oggi, memoria, giorni=GIORNI_PC):
    """I giorni feriali della finestra che la memoria non ha (ne' come seduta ne' come assenza). Oggi compreso:
    se la borsa non ha ancora pubblicato, risponde 403 e non si registra niente."""
    return [g.isoformat() for g in (oggi - timedelta(days=k) for k in range(giorni))
            if g.weekday() < 5 and g.isoformat() not in memoria]


def aggiorna_pc(oggi, memoria, leggi=scarica, paralleli=PARALLELI):
    """Legge le sedute mancanti. Un 403/404 su un giorno vecchio di oltre MARGINE_ASSENTE giorni e' una borsa
    chiusa e si registra (cosi' non si chiede di nuovo); su un giorno recente e' un file non ancora pubblicato e
    non si registra. Un errore di rete non e' un'assenza: si conta fra le NON lette (v389)."""
    mancanti = giorni_mancanti(oggi, memoria)

    def uno(d):
        try:
            return d, leggi_pc(json.loads(leggi(URL_PC.format(d=d))), d), None
        except urllib.error.HTTPError as e:
            return d, None, e.code
        except Exception as e:  # noqa: BLE001
            return d, None, type(e).__name__

    nuove, assenti, non_lette, attese = 0, 0, [], []
    with ThreadPoolExecutor(paralleli) as ex:
        for d, r, err in ex.map(uno, mancanti):
            if r is not None:
                memoria[d] = r
                nuove += 1
            elif err in (403, 404):
                if (oggi - date.fromisoformat(d)).days > MARGINE_ASSENTE:
                    memoria[d] = {"data": d, "assente": err}
                    assenti += 1
                else:
                    attese.append(d)
            else:
                non_lette.append(d)
    return {"nuove": nuove, "assenti": assenti, "non_lette": non_lette, "non_ancora_pubblicate": attese}


def aggiorna_memoria(oggi=None, percorso=CACHE_PC, leggi=scarica):
    """v570 — il giro della pipeline: legge la memoria, aggiunge le sedute mancanti, riscrive SOLO se
    qualcosa e' cambiato. Best-effort dichiarato: non solleva mai; se la fonte tace, ritorna il conteggio
    delle non lette e la memoria resta com'era (il flag stale di validate_macro dice la verita').
    Ritorna {nuove, assenti, non_lette, non_ancora_pubblicate, scritta, ultima_seduta}."""
    oggi = oggi or datetime.now(ZoneInfo("America/New_York")).date()
    memoria = leggi_memoria_pc(percorso)
    prima = len(memoria)
    try:
        agg = aggiorna_pc(oggi, memoria, leggi=leggi)
    except Exception as e:  # noqa: BLE001 — best-effort: la pipeline non cade per il put/call
        agg = {"nuove": 0, "assenti": 0, "non_lette": [type(e).__name__], "non_ancora_pubblicate": []}
    scritta = False
    if len(memoria) != prima:
        try:
            scrivi_memoria_pc(memoria, percorso)
            scritta = True
        except OSError:
            agg = {**agg, "non_lette": list(agg.get("non_lette") or []) + ["scrittura_memoria"]}
    utili = [d for d, r in memoria.items() if not r.get("assente")]
    return {**agg, "scritta": scritta, "ultima_seduta": max(utili) if utili else None}


def verifiche():
    """Prove senza rete, con lettore finto: append, dedup per data, assenze, fonte muta."""
    import tempfile
    V = []
    oggi = date(2026, 12, 20)  # domenica: ultima seduta venerdi' 18/12

    def falso(url):
        d = url.rsplit("/", 1)[-1][:10]
        if d in ("2026-12-14", "2026-12-17"):
            raise urllib.error.HTTPError(url, 403, "chiusa", None, None)  # vecchia: assenza registrata
        if d == "2026-12-18":
            return json.dumps({"ratios": [{"name": "EQUITY PUT/CALL RATIO", "value": "0.71"},
                                          {"name": "TOTAL PUT/CALL RATIO", "value": 0.95}],
                               "EQUITY OPTIONS": [{"name": "VOLUME", "put": 10, "call": 14}]}).encode()
        raise urllib.error.HTTPError(url, 404, "no", None, None)

    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "cboe.jsonl"
        scrivi_memoria_pc({"2026-12-16": {"data": "2026-12-16", "azioni": 0.7}}, p)
        # finestra corta per la prova: si chiama aggiorna_pc con giorni ridotti via memoria gia' piena
        memoria = leggi_memoria_pc(p)
        for k in range(7, 380):
            g = oggi - timedelta(days=k)
            if g.weekday() < 5:
                memoria.setdefault(g.isoformat(), {"data": g.isoformat(), "assente": 403})
        agg = aggiorna_pc(oggi, memoria, leggi=falso)
        V.append(("append: la seduta nuova entra coi rapporti pubblicati e i volumi",
                  agg["nuove"] == 1 and memoria["2026-12-18"]["azioni"] == 0.71
                  and memoria["2026-12-18"]["azioni_put"] == 10, str(agg)))
        V.append(("assenza vecchia registrata, non richiesta di nuovo",
                  memoria.get("2026-12-14", {}).get("assente") == 403 and agg["assenti"] == 2, str(agg)))
        agg2 = aggiorna_pc(oggi, memoria, leggi=falso)
        V.append(("dedup: secondo giro, nessuna seduta doppia ne' nuova",
                  agg2["nuove"] == 0 and agg2["assenti"] == 0, str(agg2)))

        def muto(url):
            raise OSError("rete muta")
        memoria2 = {"2026-12-16": {"data": "2026-12-16", "azioni": 0.7}}
        for k in range(5, 380):
            g = oggi - timedelta(days=k)
            if g.weekday() < 5:
                memoria2.setdefault(g.isoformat(), {"data": g.isoformat(), "assente": 403})
        scrivi_memoria_pc(memoria2, p)
        prima = p.read_text(encoding="utf-8")
        out = aggiorna_memoria(oggi=oggi, percorso=p, leggi=muto)
        V.append(("fonte muta: nessuna scrittura, non lette dichiarate, ultima seduta vera",
                  out["scritta"] is False and out["non_lette"] and out["ultima_seduta"] == "2026-12-16"
                  and p.read_text(encoding="utf-8") == prima, str(out)))
    riga = leggi_pc({"ratios": [
        {"name": "SPX PUT/CALL RATIO", "value": "1.21"},
        {"name": "spxw  put/call ratio", "value": 9.99},
        {"name": "CBOE Volatility Index (VIX) Put/Call Ratio", "value": 0.31},
        {"name": "INDEX PUT/CALL RATIO", "value": 1.05},
        {"name": "Equity Put/Call Ratio", "value": 0.66},
        {"name": "SOMETHING ELSE RATIO", "value": 5.0}]}, "2026-12-18")
    V.append(("matching normalizzato: prefissi SPX/SPXW -> spx (SPXW non sovrascrive SPX), VIX prima di INDEX, ignoti fuori",
              riga.get("spx") == 1.21 and riga.get("vix") == 0.31
              and riga.get("indici") == 1.05 and riga.get("azioni") == 0.66
              and len(riga) == 5, str(riga)))
    V.append(("chiave_ratio: varianti editoriali SPX + SPXW / SPXW / SPX",
              chiave_ratio("SPX + SPXW PUT/CALL RATIO") == "spx"
              and chiave_ratio("SPXW PUT/CALL RATIO") == "spx"
              and chiave_ratio("  spx-put/call  ") == "spx"
              and chiave_ratio("") is None and chiave_ratio(None) is None, ""))
    return V


if __name__ == "__main__":
    import sys
    ok = True
    for nome, esito, dettaglio in verifiche():
        print(("PASS  " if esito else "FAIL  ") + nome + (f" — {dettaglio}" if dettaglio else ""))
        ok &= bool(esito)
    sys.exit(0 if ok else 1)
