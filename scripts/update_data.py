#!/usr/bin/env python3
"""Aggiorna data/data.json con quotazioni, dati tecnici, macro e news.

Fonti (tutte gratuite):
- Yahoo Finance (yfinance): quotazioni, storico, fondamentali, rating analisti,
  trimestrali, opzioni (put/call), VIX, futures Fed Funds, Treasury 10A, EURUSD,
  EURJPY, USDJPY, Bitcoin, petrolio WTI, KOSPI, Nasdaq
- CNN: Fear & Greed Index
- FRED (csv pubblico o API con FRED_API_KEY): CPI, PCE, PIL, vendite al dettaglio, NFP,
  disoccupazione, fiducia consumatori, tassi Fed, JGB 10A — fallback BLS API e DBnomics
- NY Fed: range obiettivo Fed quando FRED non risponde
- Borsa Italiana (scrape): prezzo BTP Valore Ott 2028
- RSS (solo news sui titoli in portafoglio): CNBC, Bloomberg, Yahoo Finance,
  Investing.com, Google News
"""
import calendar
import collections
import csv
# ⚠ v389 — `html` MANCAVA, e le news erano morte da quando sono nate (v304).
# Ogni run del CI stampava tre righe identiche — `!! news CNBC Economia: name 'html' is not
# defined` — e nessuno le leggeva, perche' la pipeline usciva 0: l'except le trasformava in
# un avviso su stderr. Conseguenza: `macro["news"]` non veniva MAI scritto, e il blocco del
# pacchetto che pubblica i titoli e' condizionato alla sua esistenza, quindi il pacchetto
# TACEVA. Non "nessuna notizia": proprio nessuna riga sull'argomento.
# E' la classe gia' scritta in CLAUDE.md — i fallback devono essere RUMOROSI — applicata alla
# fonte invece che al dato: un import mancante dentro un try/except per-fonte non rompe niente
# e spegne una funzionalita' intera.
import html
import io
import json
import logging
import math
import os
import re
import sys
import time
import urllib.parse
from datetime import datetime, timezone, timedelta
from pathlib import Path

try:
    from zoneinfo import ZoneInfo            # py3.9+: gestisce la DST correttamente
except Exception:                            # noqa: BLE001 — ambiente minimale senza modulo
    ZoneInfo = None

import numpy as np
import pandas as pd
import requests
import yfinance as yf

from rumore_yf import zittisci_yfinance
from fonti_primarie import backup_macro as _backup_macro_v553   # fonte UNICA, condivisa col rapporto
from comuni import r2_rumore, testo_feed  # v510 — una funzione, due consumatori: pipeline e strumenti
from comuni import seduta_aperta, trimestre_a  # v514 — la barra in formazione e il trimestre per data, una regola sola
# v511 — le derivazioni delle serie macro che l'analisi legge anche ALLA FONTE (scripts/fonti_dirette.py): vivono in
#   comuni.py, e qui si importano coi nomi di prima. Due copie della stessa domanda divergono al primo ritocco (v161).
from comuni import (distanza_mesi as _distanza_mesi, mese_meno as _mese_meno, var_per_data as _var_per_data,  # noqa: E402
                    delta_mensile, rango_midrank as _rango_midrank, credito_ccc, nfci_da, sloos_da,
                    numero_o_none as _numero_o_none, FG_STORIA_MINIMO, data_fg as _data_fg, storia_fear_greed,
                    fg_intero as _fg_intero, fear_greed_base, fredgraph)

# yfinance logga internamente ("$TICKER: possibly delisted", 404 quoteSummary) su indici/ticker
# flaky: catturiamo già le eccezioni a valle, quindi il muro per titolo non deve inquinare stderr.
# ⚠⚠ MA NON SI BUTTANO: prima qui c'era setLevel(CRITICAL), che le SCARTAVA. Conseguenza vera,
#    non teorica: quando Yahoo blocca il CI la pipeline non lasciava NESSUNA traccia del perché —
#    la stessa classe della seduta persa (v383/v384), una degradazione che non si vede. Ora si
#    raccolgono e si riassumono per causa alla fine del run: 200 righe diventano 3, e quelle 3
#    dicono se a fermarci è stata la rete, il rate limit o davvero un titolo.
_RUMORE_YF, _ = zittisci_yfinance()

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "data.json"
PREV_DATA: dict = {}   # snapshot del run precedente (settato da main; usato da carry-forward/ratchet)

UA = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Accept": "*/*",
}

DEFAULT_WATCHLIST = [
    {"ticker": "OKLO", "name": None, "currency": "USD"},
    {"ticker": "SPCX", "name": None, "currency": "USD"},
    {"ticker": "CBRS", "name": None, "currency": "USD"},
    {"ticker": "^KS11", "name": "KOSPI", "currency": "PTS"},
    {"ticker": "^IXIC", "name": "Nasdaq Composite", "currency": "PTS"},
    {"ticker": "BTC-USD", "name": "Bitcoin", "currency": "USD"},
    {"ticker": "CL=F", "name": "Petrolio WTI", "currency": "USD"},
]


# ═══ v272 — LA PIPELINE SEGUE LA WATCHLIST DEL CEO, E BASTA ══════════════════════════════
# Domanda del CEO: "quando premo rigenera ci sono punti morti del precedente sistema che
# aggiorna e che in effetti andrebbero tolti perche' rallentano il workflow?". Si', ed erano
# la maggioranza. Misurato: la pipeline scaricava 37 simboli (12 portafoglio + 25 watchlist)
# e VENTUNO non erano nella watchlist che lui guarda — OKLO, SPCX, INTC, AMZN, SMCI, PATH,
# SNDK, CRCL, TSMC, LUMN, US2000, CEG, CRM, CBRS, NOW, IBM, MSFT, AVGO, META e altri: resti
# del sistema di prima, scaricati a ogni run e letti da nessuno. Ogni simbolo costa un giro
# di fetch_symbol (prezzi, storico, fondamentali, tecnici) piu' la catena opzioni.
# Da qui la lista e' UNA SOLA: config/ui_watchlist.json, quella che il CEO scrive dalla
# pagina. Quello che aggiunge in watchlist la pipeline lo segue al giro dopo; quello che
# toglie smette di costare. Spariscono anche le due liste scollegate che erano la causa dei
# buchi ("^SOX non seguito") di cui si era lamentato.
# ⚠ IL PORTAFOGLIO NON SI CALCOLA PIU'. Era gia' uscito dal prodotto in v256 per sua
# decisione ("portafoglio watchlist e news andranno tutti via"), ma la pipeline continuava a
# calcolarne quantita', prezzo medio di carico, plusvalenze, contributo al rischio, Sharpe,
# Sortino e correlazioni: 86.197 caratteri per run che nessuna riga della pagina leggeva.
UI_WATCHLIST = ROOT / "config" / "ui_watchlist.json"


def load_holdings():
    """La lista dei simboli da seguire: config/ui_watchlist.json (scritta dalla UI).
    Ripiego su config/holdings.json e poi sui default, cosi' un file rotto non lascia la
    pipeline senza niente da fare."""
    try:
        simboli = json.loads(UI_WATCHLIST.read_text())
        if isinstance(simboli, list) and simboli:
            wl = []
            for t in simboli:
                t = str(t).strip().upper()
                if not t:
                    continue
                # ⚠ il BTP ha la sua funzione (fetch_btp): non e' su Yahoo, e chiederglielo
                # sarebbe una chiamata sprecata che finisce in errore a ogni run.
                if t == "BTP-V28":
                    continue
                # gli indici e i future non hanno una valuta di quotazione utile: "PTS" e' la
                # convenzione gia' usata qui per dire "punti, non dollari".
                cur = "PTS" if t.startswith("^") or t.endswith("=F") else "USD"
                if t.endswith("=X"):
                    cur = "PTS"
                wl.append({"ticker": t, "name": None, "currency": cur})
            print(f"lista simboli da config/ui_watchlist.json: {len(wl)} titoli", file=sys.stderr)
            return [], wl, None
    except Exception as e:  # noqa: BLE001
        print(f"!! ui_watchlist non leggibile ({e}), uso i default", file=sys.stderr)
    # ⚠ v274 — NIENTE PIU' RIPIEGO SU holdings.json. Il file e' stato cancellato: finche'
    # esisteva, qualcuno (io, fra un mese) poteva ricollegarlo per sbaglio e riportarsi dentro
    # 37 simboli e un portafoglio che il CEO ha chiuso in v256. Un ripiego verso un file morto
    # non e' una rete di sicurezza: e' una strada che riporta indietro.
    return [], DEFAULT_WATCHLIST, None


PORTFOLIO, WATCHLIST, BROKER = load_holdings()

# benchmark settoriale per il calcolo RS 1M: sox=semiconduttori, ndx=tech, sp500=default
SECTOR_BENCH = {
    "NVDA": "sox", "AMD": "sox", "MU": "sox", "INTC": "sox", "RGTI": "sox",
    "QCOM": "sox", "AVGO": "sox", "TXN": "sox", "MRVL": "sox", "ON": "sox",
    "MSTR": "ndx", "TSLA": "ndx", "PLTR": "ndx", "GOOGL": "ndx",
    "META": "ndx", "AMZN": "ndx", "MSFT": "ndx", "AAPL": "ndx",
    "OKLO": "ndx", "SPCX": "ndx", "CBRS": "ndx",
}

BTP = {
    "ticker": "BTP-V28", "name": "BTP Valore Ott 2028", "isin": "IT0005565400",
    "nominal": 40000, "pmc": 100.0, "fallback_price": 103.25,
}

TOP_ETF_LIST = [
    ("SPY",  "S&P 500"),
    ("QQQ",  "Nasdaq 100"),
    ("IWM",  "Russell 2000"),
    ("GLD",  "Oro"),
    ("TLT",  "T-Bond 20Y+"),
    ("VGT",  "Tecnologia"),
    ("XLF",  "Finanza"),
    ("XLE",  "Energia"),
    ("XLV",  "Salute"),
    ("VNQ",  "Real Estate"),
]

# Put/Call ratio come proxy del SENTIMENT DI MERCATO: SPY (ETF S&P 500, opzioni liquidissime,
# ratio ~1.0 rappresentativo). NON usare un singolo titolo (era "BSX"=Boston Scientific: ratio
# ~12 = spazzatura che inquinava marketDirectionScore e smart money).
PUTCALL_SYMBOL = ("SPY", "S&P 500 ETF")

# aliquote per la stima del guadagno netto
TAX_STOCK = 0.26   # capital gain azioni
TAX_BTP = 0.125    # titoli di Stato (aliquota agevolata 12,5%)

# Tasso privo di rischio annuo per lo Sharpe Ratio (parametro di configurazione).
# Default: 3.63% (rendimento T-Bill USA di riferimento). Modificabile via env RISK_FREE_RATE.
RISK_FREE_RATE = float(os.environ.get("RISK_FREE_RATE", "0.0363"))
TRADING_DAYS = 252   # giorni di borsa per l'annualizzazione

# ---- Sanity check anti "Garbage In, Garbage Out" ----
# Conta i valori palesemente errati (glitch API) scartati; il totale finisce in data.json
# come "sanity_filtered" così il prompt AI può dichiararlo.
SANITY_FILTERED = 0


def sane_val(v, lo, hi, what=""):
    """Se il valore è fuori da un range fisicamente plausibile, lo scarta (→ None) e lo conta."""
    global SANITY_FILTERED
    if v is None:
        return None
    try:
        v = float(v)
    except (TypeError, ValueError):
        return None
    if not (lo <= v <= hi):
        SANITY_FILTERED += 1
        print(f"!! sanity check: scartato {what}={v} (range plausibile {lo}..{hi})", file=sys.stderr)
        return None
    return v


# Calendario FOMC (fonte: federalreserve.gov, pubblicato in anticipo) — serve a rendere
# esplicita nel prompt la data della prossima riunione accanto al tasso attuale.
# ⚠ UNICA fonte di verità: giorno della DECISIONE (2° giorno della riunione), quello che conta
# per i mercati. Prima convivevano due liste hardcoded (qui i giorni-1, in fetch_fedwatch i
# giorni-2) e il prompt stampava due date diverse per la stessa riunione (28/07 vs 29/07).
# ⚠⚠ v509 — FINIVA IL 09/12/2026: dal giorno dopo nessuna riunione nota, cioe' FedWatch spento
#   proprio quando il mercato prezza il 2027. Le date del 2027 sono quelle che la Fed pubblica
#   nella pagina del calendario (FED_CALENDARIO_URL, verificata il 24/10/2026: gennaio 26-27,
#   marzo 16-17, aprile 27-28, giugno 8-9, luglio 27-28, settembre 14-15, ottobre 26-27,
#   dicembre 7-8). Resta una lista scritta a mano, quindi invecchia: `validate_macro` suona
#   (fomc_calendario) quando restano meno di due riunioni future — prima che finisca, non dopo.
FOMC_DECISIONI = ["2026-01-28", "2026-03-18", "2026-04-29", "2026-06-17",
                  "2026-07-29", "2026-09-16", "2026-10-28", "2026-12-09",
                  "2027-01-27", "2027-03-17", "2027-04-28", "2027-06-09",
                  "2027-07-28", "2027-09-15", "2027-10-27", "2027-12-08"]

# ⚠⚠ v510 — LA BANK OF JAPAN, CON LA STESSA REGOLA: il giorno della DECISIONE, cioe' il secondo di una riunione di
#   due, dalla pagina della banca (BOJ_CALENDARIO_URL, verificata il 24/10/2026). La riunione di ottobre 2026 e' il
#   29-30: la lista ne scriveva il primo giorno, il 29, e il pacchetto annunciava la decisione con un giorno
#   d'anticipo a sei giorni dalla riunione. Il 2027 la banca l'ha pubblicato (gennaio 21-22, marzo 17-18, aprile
#   27-28, giugno 10-11, luglio 21-22, settembre 21-22, ottobre 28-29, dicembre 16-17): la v396 aveva tolto le date
#   STIMATE, queste sono dichiarate. Resta una lista scritta a mano: `validate_macro` suona (boj_calendario) quando
#   restano meno di due riunioni future, come per il FOMC.
BOJ_CALENDARIO_URL = "https://www.boj.or.jp/en/mopo/mpmsche_minu/index.htm"
BOJ_DECISIONI = ["2026-01-23", "2026-03-19", "2026-04-28", "2026-06-16",
                 "2026-07-31", "2026-09-18", "2026-10-30", "2026-12-18",
                 "2027-01-22", "2027-03-18", "2027-04-28", "2027-06-11",
                 "2027-07-22", "2027-09-22", "2027-10-29", "2027-12-17"]

# v555 — BCE e Bank of England con la stessa regola del FOMC/BoJ: giorno della DECISIONE dai
# calendari ufficiali delle due banche (verificati 12/12/2026: BCE e BoE decidono entrambe il
# 17/12/2026, BoJ il 18/12). Prima il calendario di pagina e l'agenda della sintesi mostravano
# solo uscite USA e trimestrali: la settimana 14-18/12/2026 sembrava ORCL+retail+MU, mentre
# PPI, BCE, BoE, BoJ e quadruple witching cadevano negli stessi cinque giorni. Liste a mano
# sorvegliate da validate_macro (bce_calendario/boe_calendario) come boj_calendario.
BCE_DECISIONI = ["2026-12-17", "2027-02-04", "2027-03-18", "2027-04-29",
                 "2027-06-10", "2027-07-22", "2027-09-09", "2027-10-28", "2027-12-16"]
BOE_DECISIONI = ["2026-12-17", "2027-02-04", "2027-03-18", "2027-04-29",
                 "2027-06-17", "2027-07-29", "2027-09-16", "2027-11-04", "2027-12-16"]


def movimenti_impliciti_fomc(implied, effr, riunione, mese_contratto, esito=None):
    """La metodologia CME FedWatch, invece della nostra approssimazione (v441).

    ⚠⚠ IL CONTRATTO E' UNA MEDIA DI MESE, NON UN TASSO DI FINE MESE. Il future Fed Funds a 30
    giorni settla sulla MEDIA dell'EFFR sul mese di CALENDARIO. La formula vecchia faceva
    `(mid - implied)/0.25` e trattava il tasso implicito come se fosse quello DOPO la riunione:
    con il FOMC il 16 settembre solo 14 giorni su 30 portano il tasso nuovo, quindi quella
    formula sottostima di quasi il doppio. Misurato sui dati del 09/09 (implied 3,79, EFFR
    3,63): la formula vecchia dava 66%, la metodologia CME da' 1,37 movimenti da 25bp.

    ⚠ SI CONFRONTA CON L'EFFR, NON COL PUNTO MEDIO DEL RANGE. Il contratto settla sull'EFFR
    effettivo (3,63), non sul centro della fascia dichiarata (3,625): sono due grandezze
    diverse e il sistema le pubblica gia' entrambe, in due righe che dicono di esserlo.

    ⚠⚠ E SI RESTITUISCONO I MOVIMENTI, NON UNA PROBABILITA'. Sopra il movimento intero non
    esiste "una probabilita'": 1,37 significa un rialzo da 25bp pienamente prezzato PIU' il 37%
    di un secondo. Schiacciarlo a "100%" perderebbe il fatto, e chiamarlo "137%" sarebbe una
    probabilita' impossibile — la classe v400, dove la formula calcola una cosa e l'etichetta
    ne dichiara un'altra. La conversione in probabilita' la fa chi stampa, e solo dentro (0, 1].

    Ritorna None quando il conto non e' affermabile, invece di pubblicare un numero che non
    significa niente (v199): fuori dal mese del contratto, o con un implied cosi' lontano da
    non essere attribuibile alla riunione di questo mese.
    """
    # v477 — `esito` (facoltativo) riceve il PERCHE' di un None, come il gemello JS della v462:
    #   "fuori dal mese" e "fuori scala" sono due diagnosi diverse, e la riga ne dice una sola.
    def _no(perche, grezzo=None):
        if esito is not None:
            esito["motivo"], esito["grezzo"] = perche, grezzo
        return None
    if implied is None or effr is None or not riunione:
        return _no("dati")
    try:
        r = datetime.strptime(riunione, "%Y-%m-%d").date()
    except Exception:  # noqa: BLE001
        return _no("dati")
    # ⚠ Il front-month prezza SOLO il proprio mese: una riunione di ottobre non e' dentro il
    #   contratto di settembre. E' la regola v199 nella sua forma corretta — il limite non e'
    #   "35 giorni" ma "lo stesso mese di calendario del contratto".
    if (r.year, r.month) != (mese_contratto.year, mese_contratto.month):
        return _no("mese")
    # il FOMC annuncia a fine seconda giornata: il target nuovo vale dal giorno LAVORATIVO dopo
    eff = r + timedelta(days=1)
    while eff.weekday() >= 5:
        eff += timedelta(days=1)
    if eff.month != r.month:               # riunione a cavallo del mese: nessun giorno residuo
        return _no("mese")
    giorni = calendar.monthrange(r.year, r.month)[1]
    n1 = eff.day - 1                       # giorni al tasso VECCHIO
    n2 = giorni - n1                       # giorni al tasso NUOVO
    if n2 <= 0:
        return _no("mese")
    r_fine = (implied - (n1 / giorni) * effr) / (n2 / giorni)
    mosse = (r_fine - effr) / 0.25
    # ⚠ Guardia di plausibilita': oltre tre movimenti da 25bp su una riunione sola il numero non
    #   e' attribuibile a questa riunione. Si dichiara invece di pubblicare (v396: meglio non
    #   avere dati che averli non corretti). Non e' una soglia sul mercato: e' il confine oltre
    #   il quale la nostra ipotesi sul contratto smette di reggere.
    if abs(mosse) > SOGLIA_PLAUSIBILITA_FOMC:
        return _no("plausibilita", round(mosse, 2))
    return {"mosse_25bp": round(mosse, 2), "tasso_atteso_fine_mese": round(r_fine, 3),
            "giorni_vecchio": n1, "giorni_nuovo": n2, "giorni_mese": giorni,
            "base_effr": effr, "riunione": riunione}


# oltre questo numero di movimenti da 25bp su una riunione sola il conto non e' attribuibile
SOGLIA_PLAUSIBILITA_FOMC = 3

# ═══ v477 — IL CONTRATTO CONTINUO CAMBIA MESE A META' MESE, E LO ABBIAMO MISURATO ══════════════
# La v441 dichiarava di non poter verificare QUALE contratto Yahoo serva come `ZQ=F` (trappola
# v203). Verificato il 13/10/2026: `ZQ=F` riportava `underlyingSymbol: ZQX26.CBT`, cioe'
# NOVEMBRE, con prezzo 96,06 identico a ZQX26 — mentre fino al 12/10 aveva il prezzo di ottobre
# (96,1175 = ZQV26). Il continuo ROTOLA prima della fine del mese, e il sistema leggeva il mese
# dopo come se fosse quello della riunione: l'11/09 dava 1,97 movimenti sul FOMC del 16/09 (CME
# ~0,7, Polymarket 0,82) — l'ottobre letto come settembre, con 14 giorni su 30 di leva.
# E la base era la media MENSILE di FEDFUNDS (3,75 a settembre, che mescola 15 giorni prima e 15
# dopo il rialzo del 16/09) invece dell'EFFR giornaliero (3,88): a ogni riunione che segue un
# movimento il conto usciva fuori scala (il "APERTO" della v462).
# ⚠ Ora i contratti si leggono PER ESTESO, mese per mese (ZQ + codice mese + anno), e la base e'
#   l'EFFR del giorno pubblicato dalla NY Fed. E' la metodologia CME per intero, che la v441 ha
#   scelto (strada b) e non poteva applicare senza i contratti dei singoli mesi.
_MESI_CME = "FGHJKMNQUVXZ"


def simbolo_fed_funds(anno, mese):
    """Il future Fed Funds a 30 giorni di QUEL mese, per esteso: ZQX26.CBT = novembre 2026."""
    return f"ZQ{_MESI_CME[mese - 1]}{anno % 100:02d}.CBT"


def _mese_dopo(anno, mese):
    return (anno + 1, 1) if mese == 12 else (anno, mese + 1)


def mesi_contratti_fomc(riunioni, calendario=None):
    """I mesi i cui contratti servono alla catena: per ogni riunione il mese DOPO, se e' noto e
    senza riunioni (il suo tasso medio E' il tasso deciso), altrimenti il mese della riunione."""
    cal = calendario if calendario is not None else FOMC_DECISIONI
    con_riunione = {(int(d[:4]), int(d[5:7])) for d in cal}
    anni = {int(d[:4]) for d in cal}
    mesi = []
    for d in riunioni:
        a, m = int(d[:4]), int(d[5:7])
        dopo = _mese_dopo(a, m)
        for x in ((dopo,) if (dopo[0] in anni and dopo not in con_riunione) else ()) + ((a, m),):
            if x not in mesi:
                mesi.append(x)
    return mesi


def catena_fedwatch(effr, riunioni, tassi_mese, calendario=None):
    """La catena CME: il tasso atteso DOPO ogni riunione, riunione per riunione.

    · `effr`: l'EFFR giornaliero di oggi — il tasso in vigore fino alla prossima decisione;
    · `riunioni`: le prossime date di decisione, in ordine;
    · `tassi_mese`: {(anno, mese): 100 - prezzo} dei contratti letti per esteso;
    · `calendario`: le date FOMC note (per sapere quali mesi NON hanno riunioni).

    Per ogni riunione il tasso DOPO si legge, nell'ordine:
      1. dal contratto del MESE DOPO, se quel mese e' noto e senza riunioni: la sua media E' il
         tasso deciso, senza ponderazioni — e' cio' che CME fa per le riunioni di fine mese, dove
         il mese della riunione ha pochi giorni al tasso nuovo e il conto avrebbe leva 10;
      2. altrimenti dal contratto del MESE DELLA RIUNIONE, ponderando i giorni prima e dopo
         (movimenti_impliciti_fomc, la v441), con base il tasso dopo la riunione precedente.
    I movimenti di ogni riunione sono quelli IN PIU' rispetto alla precedente; i cumulati si
    contano da oggi. Una riunione che non si ricava interrompe la catena: le successive
    dipendono da lei, e si dichiarano invece di essere calcolate su una base mancante."""
    cal = calendario if calendario is not None else FOMC_DECISIONI
    con_riunione = {(int(d[:4]), int(d[5:7])) for d in cal}
    anni = {int(d[:4]) for d in cal}
    out, pre, rotta = [], effr, None
    for d in riunioni:
        voce = {"date": d, "riunione": d, "prezzata_dal_contratto": False}
        out.append(voce)
        if effr is None:
            voce["motivo"] = "dati"
            continue
        if rotta:
            voce["motivo"] = "catena"
            continue
        a, m = int(d[:4]), int(d[5:7])
        dopo = _mese_dopo(a, m)
        if dopo[0] in anni and dopo not in con_riunione and tassi_mese.get(dopo) is not None:
            post, contr, tasso_c = tassi_mese[dopo], simbolo_fed_funds(*dopo), tassi_mese[dopo]
            voce["metodo"] = "mese_dopo"
            mosse = (post - pre) / 0.25
            if abs(mosse) > SOGLIA_PLAUSIBILITA_FOMC:
                voce.update(motivo="plausibilita", mosse_grezze=round(mosse, 2), contratto=contr)
                rotta = "plausibilita"
                continue
        elif tassi_mese.get((a, m)) is not None:
            es = {}
            mv = movimenti_impliciti_fomc(tassi_mese[(a, m)], pre, d, datetime(a, m, 1).date(), esito=es)
            contr, tasso_c = simbolo_fed_funds(a, m), tassi_mese[(a, m)]
            if mv is None:
                voce.update(motivo=es.get("motivo") or "dati", mosse_grezze=es.get("grezzo"), contratto=contr)
                rotta = voce["motivo"]
                continue
            post, mosse = mv["tasso_atteso_fine_mese"], mv["mosse_25bp"]
            voce.update(metodo="mese_riunione", giorni_vecchio=mv["giorni_vecchio"],
                        giorni_nuovo=mv["giorni_nuovo"], giorni_mese=mv["giorni_mese"])
        else:
            voce.update(motivo="contratto", contratto=simbolo_fed_funds(*(
                dopo if (dopo[0] in anni and dopo not in con_riunione) else (a, m))))
            rotta = "contratto"
            continue
        voce.update(prezzata_dal_contratto=True, mosse_25bp=round(mosse, 2),
                    mosse_cumulate=round((post - effr) / 0.25, 2), tasso_atteso_fine_mese=round(post, 3),
                    base_effr=round(pre, 3), contratto=contr, tasso_contratto=round(tasso_c, 3))
        pre = post
    return out


def effr_giornaliero():
    """L'EFFR del giorno: NY Fed (la fonte primaria, gratis e senza chiave), poi FRED `EFFR`.
    ⚠ MAI `FEDFUNDS`: e' la media MENSILE, e un mese che contiene una riunione mescola il tasso
    di prima e quello di dopo (v462). Senza EFFR giornaliero la catena non si calcola."""
    try:
        rr = http_get("https://markets.newyorkfed.org/api/rates/unsecured/effr/last/1.json").json()["refRates"][0]
        return {"valore": float(rr["percentRate"]), "data": str(rr["effectiveDate"])[:10], "fonte": "NY Fed"}
    except Exception as e:  # noqa: BLE001
        print(f"!! fedwatch: EFFR NY Fed non letto: {e}", file=sys.stderr)
    try:
        s = fred_series("EFFR", 10)
        if s:
            return {"valore": float(s[-1][1]), "data": str(s[-1][0])[:10], "fonte": "FRED EFFR"}
    except Exception as e:  # noqa: BLE001
        print(f"!! fedwatch: EFFR FRED non letto: {e}", file=sys.stderr)
    return None


def _prezzo_contratto(simbolo):
    """Ultimo prezzo di un contratto per esteso. None se Yahoo non risponde: un contratto non
    letto si DICHIARA nella catena, non si sostituisce col continuo."""
    try:
        p = yf.Ticker(simbolo).fast_info.last_price
        if p is not None and float(p) > 0:
            return float(p)
    except Exception:  # noqa: BLE001
        pass
    try:
        h = yf.Ticker(simbolo).history(period="5d")["Close"].dropna()
        if len(h):
            return float(h.iloc[-1])
    except Exception:  # noqa: BLE001
        pass
    return None


def fedwatch_da(adesso=None):
    """Il blocco macro["fedwatch"]: i contratti per esteso, l'EFFR del giorno e la catena delle riunioni (v477). Solleva
    se il contratto del mese in corso non si legge: il chiamante lo dichiara.
    v512 — estratto dal giro macro senza cambiarne il calcolo: la sessione dell'analisi (scripts/fonti_titoli.py) lo
    rifa' ALLA FONTE all'ora dell'analisi, perche' i future quotano tutto il giorno e il run della pipeline arriva con
    99-263 minuti di ritardo (v437). Una derivazione sola (v161). E non legge `macro`: non dipende dall'ordine in cui
    il giro scrive le chiavi (v443) per costruzione."""
    # ⚠⚠ v477 — i contratti PER ESTESO, mese per mese, non il continuo `ZQ=F`, che rotola sul
    #   mese dopo prima della fine del mese (verificato il 13/10/2026). `implied` e' la media
    #   attesa del MESE IN CORSO, dal suo contratto: e' cio' che il pacchetto dice che sia.
    _adesso = adesso or datetime.now(timezone.utc)
    oggi_utc = _adesso.date()
    fomc = [d for d in FOMC_DECISIONI
            if d >= _adesso.strftime("%Y-%m-%d")]
    _mesi_fw = [(oggi_utc.year, oggi_utc.month)] + [
        x for x in mesi_contratti_fomc(fomc[:4]) if x != (oggi_utc.year, oggi_utc.month)]
    contratti, tassi_mese = [], {}
    for (_a, _m) in _mesi_fw:
        _s = simbolo_fed_funds(_a, _m)
        _p = _prezzo_contratto(_s)
        contratti.append({"mese": f"{_a}-{_m:02d}", "simbolo": _s, "prezzo": _p,
                          "tasso": round(100 - _p, 4) if _p is not None else None})
        if _p is not None:
            tassi_mese[(_a, _m)] = 100 - _p
    if tassi_mese.get((oggi_utc.year, oggi_utc.month)) is None:
        raise RuntimeError(f"contratto del mese in corso non letto ({simbolo_fed_funds(oggi_utc.year, oggi_utc.month)})")
    implied = round(tassi_mese[(oggi_utc.year, oggi_utc.month)], 3)
    target = target_low = None
    try:                                        # 1) FRED
        target = fred_series("DFEDTARU", 1)[-1][1]
        target_low = fred_series("DFEDTARL", 1)[-1][1]
    except Exception:  # noqa: BLE001
        try:                                    # 2) NY Fed
            rr = http_get("https://markets.newyorkfed.org/api/rates/unsecured/effr/last/1.json").json()["refRates"][0]
            target, target_low = float(rr["targetRateTo"]), float(rr["targetRateFrom"])
        except Exception:  # noqa: BLE001        # 3) fascia ricavata dal tasso implicito
            target_low = math.floor(implied / 0.25) * 0.25
            target = target_low + 0.25
    mid = (target + target_low) / 2
    # v186 — IL SEGNO CONTA, ED ERA BUTTATO VIA.
    # (mid - implied)/0.25 e' la distanza dal punto medio del range in "quarti di punto":
    # POSITIVA quando i futures prezzano un tasso PIU BASSO (taglio atteso), NEGATIVA quando
    # ne prezzano uno PIU ALTO (rialzo atteso). Il max(0, ...) schiacciava a zero tutto il
    # ramo del rialzo, e il payload stampava "prob. taglio 0%" — vero e inutile, perche' il
    # rischio stava dall'altra parte. Il 26/07/2026 il valore grezzo era -38,0: cioe' 38% di
    # probabilita' di RIALZO, esattamente il numero pubblicato da CME FedWatch quel giorno.
    # Il sistema aveva la cifra giusta e la cestinava a tre giorni dal FOMC.
    # ═══ v441 — LA METODOLOGIA CME, al posto della nostra approssimazione ═════════════
    # La formula vecchia era `quarti = (mid - implied)/0.25*100`, e sbagliava tre volte:
    #   1. trattava la MEDIA DEL MESE come il tasso POST-riunione (sottostima quasi 2x);
    #   2. confrontava col punto medio del RANGE invece che con l'EFFR, che il contratto
    #      settla davvero e che il sistema pubblica gia' in fed_market.current_rate;
    #   3. proiettava le riunioni successive con `+ i*12`, dodici punti a riunione scritti
    #      a mano: il pacchetto pubblicava 78% a ottobre e 90% a dicembre, numeri che
    #      nessun mercato ha quotato (classe v240, una soglia inventata).
    # Misurato il 09/09 con implied 3,79 ed EFFR 3,63: la vecchia dava 66%, CME pubblicava
    # ~57%, e la metodologia corretta sul NOSTRO implied da' 1,37 movimenti da 25bp.
    # ⚠ Il front-month prezza SOLO il proprio mese: le riunioni successive non si proiettano
    #   piu' — si dichiara che questo contratto non le prezza (v199).
    #   ⚠ v477: ora ogni riunione si prezza col contratto del PROPRIO mese (o del mese dopo,
    #   se senza riunioni) — la catena qui sotto. Proiettare resta vietato: si legge.
    # ⚠⚠ v443 — QUESTA LETTURA TORNAVA SEMPRE None, E IL BLOCCO NON PUBBLICAVA NULLA.
    #   `macro["fed_market"]` viene scritto MILLE RIGHE PIU' SOTTO: qui la chiave non esiste
    #   ancora, quindi `effr_corrente` era None, `mov` era None, e ogni riunione usciva
    #   "non prezzata dal contratto" con tutti i campi a null. Il pacchetto restava corretto
    #   solo perche' `app.js` rifa' il conto da se' (il ripiego della v441) — cioe' il difetto
    #   era invisibile proprio dove si guarda.
    #   E' la lezione v399 nella sua forma piu' pura: i sei gate della v441 provavano il
    #   CONTROLLO (la funzione, chiamata a mano) e non il COLLEGAMENTO (da dove arriva il suo
    #   ingresso in produzione).
    # ⚠⚠ v477 — LA BASE E' L'EFFR DEL GIORNO, non la media mensile FEDFUNDS: il 06/10 la
    #   media di settembre valeva 3,75 (meta' mese prima del rialzo del 16/09, meta' dopo)
    #   contro un EFFR di 3,88, e ogni riunione che segue un movimento usciva fuori scala.
    #   Nessuna lettura da `macro`: la chiave fed_market si scrive mille righe piu' sotto (v443).
    effr_corrente = None
    _effr = effr_giornaliero()
    if _effr:
        effr_corrente = _effr["valore"]
    catena = catena_fedwatch(effr_corrente, fomc[:4], tassi_mese)
    meetings = []
    for voce in catena:
        # ⚠ Una PROBABILITA' esiste solo dentro (0, 1]: sopra, il movimento intero e' gia'
        #   prezzato e il resto e' la quota di un secondo. Schiacciare a 100 perderebbe il
        #   fatto, scrivere 137% sarebbe una probabilita' impossibile (v400). Vale per ogni
        #   riunione sui movimenti IN PIU' rispetto alla precedente.
        voce["cut_prob"] = voce["hike_prob"] = voce["hold_prob"] = None
        if voce.get("prezzata_dal_contratto"):
            m25 = voce["mosse_25bp"]
            if 0 < m25 <= 1:
                voce["hike_prob"] = round(m25 * 100)
            elif -1 <= m25 < 0:
                voce["cut_prob"] = round(-m25 * 100)
            if voce["hike_prob"] is not None or voce["cut_prob"] is not None:
                voce["hold_prob"] = max(0, 100 - (voce["cut_prob"] or 0) - (voce["hike_prob"] or 0))
            elif m25 == 0:
                voce["hold_prob"] = 100
        meetings.append(voce)
    mov = meetings[0] if meetings and meetings[0].get("prezzata_dal_contratto") else None
    cut_prob = mov["cut_prob"] if mov else None
    hike_prob = mov["hike_prob"] if mov else None
    return {
        "target_range": f"{target_low:.2f}–{target:.2f}%",
        "implied_rate": implied,
        "delta_bp": round((implied - mid) * 100),
        "next_cut_prob": cut_prob,
        "next_hike_prob": hike_prob,
        # il FATTO che il calcolo produce davvero, accanto alla probabilita' che ne deriva
        # solo dove e' tale. `None` significa "questo contratto non prezza quella riunione".
        "movimenti": mov,
        "base_effr": effr_corrente,
        # v477 — l'EFFR del giorno con la sua data e la fonte, e i contratti per esteso letti
        #   in questo run: la catena si ricostruisce da qui, e un contratto non letto si vede
        "effr": _effr,
        "contratti": contratti,
        "next_fomc": next_fomc_date(),   # data esplicita della prossima riunione FOMC
        "meetings": meetings,
        # ⚠ v509 — il dot plot NON sta piu' qui: era scritto a mano (3,6 · 3,4 · 3,1 · 3,0, la
        #   Fed che taglia) e ora si legge dalla Fed nel blocco suo, `proiezioni_fomc`
    }


def next_fomc_date():
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return next((d for d in FOMC_DECISIONI if d >= today), None)


# ═══ v509 — IL DOT PLOT SI LEGGE DALLA FED: era scritto a mano, senza data, e vecchio di un anno ═══
# Fino alla v508 il blocco FedWatch portava quattro mediane SCRITTE NEL CODICE («da aggiornare a
# ogni SEP»): 3,6 · 3,4 · 3,1 · 3,0, la Fed che TAGLIA, mentre la tabella ufficiale del 16/09/2026
# dice 4,1 · 4,1 · 3,9 · 3,6 · 3,2, la Fed che ALZA e nel 2027 non taglia. Nessun gate poteva
# vederlo: un numero scritto a mano non si rompe, invecchia (v410, v411, v424), e senza data non
# si distingue da uno fresco (v396).
#  · il LINK alla tabella lo pubblica la Fed nella pagina del calendario (v496: e' la fonte a dire
#    dove sta il file), e vale il piu' recente non successivo a oggi;
#  · la tabella si legge per INTESTAZIONE — gli anni dalla riga di testa, il valore dalla riga che
#    comincia con «Federal funds rate», la proiezione precedente dalla riga sotto, che la tabella
#    stessa etichetta — mai per posizione fra righe diverse (v207);
#  · tre esiti (v389): letto · riportato dal run precedente, con la sua data e l'errore di oggi ·
#    non letto. Un dot plot senza data non esce.
FED_CALENDARIO_URL = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
FED_SITO = "https://www.federalreserve.gov"
# convenzione (v240): le proiezioni escono alle riunioni che le prevedono, e fra due di esse nel
# calendario 2026-2027 passano al piu' 98 giorni (09/12/2026 → 17/03/2027): oltre 110 la tabella
# piu' recente linkata e' piu' vecchia di quanto il calendario permetta
SEP_MAX_GIORNI = 110


def ultima_tabella_proiezioni(pagina, oggi):
    """(data ISO, url) della tabella delle proiezioni piu' recente fra quelle che la pagina del
    calendario FOMC linka, non successiva a `oggi` (AAAA-MM-GG); None se la pagina non ne linka."""
    link = {}
    for href, d in re.findall(r'href="(/monetarypolicy/fomcprojtabl(\d{8})\.htm)"', pagina or ""):
        iso = f"{d[:4]}-{d[4:6]}-{d[6:]}"
        if iso <= oggi:
            link[iso] = FED_SITO + href
    if not link:
        return None
    ultima = max(link)
    return ultima, link[ultima]


def _righe_tabella(pagina, titolo):
    """Le righe della prima tabella dopo `titolo`, come liste di testi di cella ripuliti."""
    pagina = pagina or ""
    i = pagina.find(titolo)
    j = pagina.find("<table", i) if i >= 0 else -1
    k = pagina.find("</table>", j) if j >= 0 else -1
    if k < 0:
        return []
    return [[re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", c))).strip()
             for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", r, re.S)]
            for r in re.findall(r"<tr[^>]*>(.*?)</tr>", pagina[j:k], re.S)]


def proiezioni_tasso_fed(pagina):
    """La mediana del tasso sui Fed Funds dalla Tabella 1 delle proiezioni economiche (SEP), con la
    proiezione precedente che la tabella stampa sotto. {anni, mediana, precedente} o None se la
    forma non e' quella attesa: una forma cambiata si DICHIARA, non s'indovina."""
    righe = _righe_tabella(pagina, "Table 1")
    anni = None
    for c in righe:
        if c and re.fullmatch(r"20\d\d", c[0]):
            if "Longer run" not in c:
                return None
            anni = c[:c.index("Longer run") + 1]      # il primo blocco e' quello delle MEDIANE
            break
    if not anni:
        return None

    def valori(c):
        out = []
        for x in c[1:1 + len(anni)]:
            try:
                out.append(float(x))
            except ValueError:
                out.append(None)          # una cella vuota e' un buco, non uno zero (v205)
        return out

    for n, c in enumerate(righe):
        if not (c and c[0].startswith("Federal funds rate")):
            continue
        med = valori(c)
        if len(med) != len(anni) or med[0] is None or any(v is not None and not 0 <= v <= 20 for v in med):
            return None
        out = {"anni": anni, "mediana": med}
        sotto = righe[n + 1] if n + 1 < len(righe) else []
        if sotto and sotto[0].lower().endswith("projection"):
            out["precedente"] = {"etichetta": sotto[0], "mediana": valori(sotto)}
        return out
    return None


def proiezioni_fomc(oggi=None, get=None, precedente=None):
    """Il dot plot ufficiale: il link dalla pagina del calendario, i valori dalla tabella. Tre esiti:
    «letto» (con riunione, fonte e giorno della lettura) · «riportato» (quello del run precedente, con
    la sua data e l'errore di oggi) · «non_letto» (e perche'). Non solleva mai."""
    get = get or http_get
    oggi = oggi or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    try:
        u = ultima_tabella_proiezioni(get(FED_CALENDARIO_URL).text, oggi)
        if not u:
            raise RuntimeError("la pagina del calendario FOMC non linka nessuna tabella delle proiezioni")
        riunione, url = u
        p = proiezioni_tasso_fed(get(url).text)
        if not p:
            raise RuntimeError(f"la tabella delle proiezioni del {riunione} non ha la forma attesa")
        return {"stato": "letto", "riunione": riunione, "fonte": url, "letto_il": oggi, **p}
    except Exception as e:  # noqa: BLE001
        errore = str(e)[:200]
    print(f"!! proiezioni FOMC: {errore}", file=sys.stderr)
    prec = precedente if isinstance(precedente, dict) else {}
    if prec.get("stato") in ("letto", "riportato") and prec.get("riunione") and prec.get("mediana"):
        return dict(prec, stato="riportato", errore=errore)
    return {"stato": "non_letto", "errore": errore}

# candidati per la classifica delle maggiori capitalizzazioni mondiali
TOP_CAP_CANDIDATES = {
    "NVDA": "NVIDIA", "MSFT": "Microsoft", "AAPL": "Apple", "GOOGL": "Alphabet",
    "AMZN": "Amazon", "META": "Meta", "AVGO": "Broadcom", "TSLA": "Tesla",
    "TSM": "TSMC", "BRK-B": "Berkshire", "LLY": "Eli Lilly", "WMT": "Walmart",
    "JPM": "JPMorgan", "V": "Visa", "XOM": "Exxon", "ORCL": "Oracle",
    "MA": "Mastercard", "COST": "Costco", "ASML": "ASML", "2222.SR": "Saudi Aramco",
}








# ⚠ v266 — FRED RIFIUTA LO USER-AGENT DA BROWSER. Misurato: la stessa URL csv risponde 200 a
# `curl` e a un UA che si dichiara, e va in timeout con lo UA finto-Chrome che usiamo altrove —
# la protezione anti-bot vede un browser che non si comporta da browser. Conseguenza: il ripiego
# csv di FRED era MORTO per tutte le serie (CPI, PCE, PIL, vendite, NFP, disoccupazione, curva),
# non solo per quelle nuove. Non si vedeva perche' in CI c'e' FRED_API_KEY e si passa dall'API
# ufficiale: il ripiego non veniva mai esercitato, quindi il guasto stava li' in silenzio ad
# aspettare il giorno in cui l'API avrebbe fallito. Su FRED ci si identifica per quello che
# siamo, che oltre a funzionare e' anche la cosa onesta.
UA_ONESTO = {"User-Agent": "Trading-dashboard/1.0 (+https://github.com/Oigres85/Trading)",
             "Accept": "*/*"}


def http_get(url, tries=3, timeout=25):
    last = None
    intestazioni = UA_ONESTO if ("stlouisfed.org" in url or "federalreserve.gov" in url) else UA
    for i in range(tries):
        try:
            r = requests.get(url, headers=intestazioni, timeout=timeout)
            if r.status_code == 200:
                return r
            last = Exception(f"HTTP {r.status_code}")
        except Exception as e:  # noqa: BLE001
            last = e
        time.sleep(2 * (i + 1))
    raise last


def clamp(v, lo=0, hi=100):
    return max(lo, min(hi, v))


def rsi14(closes: pd.Series) -> float | None:
    if len(closes) < 20:
        return None
    delta = closes.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rs = gain / loss.replace(0, float("nan"))
    val = 100 - 100 / (1 + rs.iloc[-1])
    return None if math.isnan(val) else round(float(val), 1)


def smc_analysis(hist, lookback=90):
    """Smart Money Concepts da OHLC (gratis): struttura/BOS, FVG, liquidità, order block, bias 0-100.
    Heuristica trasparente sui prezzi giornalieri (non un feed proprietario)."""
    try:
        h = hist.tail(lookback)
        if len(h) < 25:
            return None
        H = [float(x) for x in h["High"]]; L = [float(x) for x in h["Low"]]
        C = [float(x) for x in h["Close"]]; O = [float(x) for x in h["Open"]]
        n = len(C); price = C[-1]; k = 2
        sh_idx = [i for i in range(k, n - k) if H[i] == max(H[i - k:i + k + 1])]
        sl_idx = [i for i in range(k, n - k) if L[i] == min(L[i - k:i + k + 1])]
        last_sh = H[sh_idx[-1]] if sh_idx else max(H)
        last_sl = L[sl_idx[-1]] if sl_idx else min(L)
        prev_sh = H[sh_idx[-2]] if len(sh_idx) >= 2 else None
        prev_sl = L[sl_idx[-2]] if len(sl_idx) >= 2 else None
        structure = "laterale"
        if prev_sh is not None and prev_sl is not None:
            if last_sh > prev_sh and last_sl > prev_sl:
                structure = "rialzista"
            elif last_sh < prev_sh and last_sl < prev_sl:
                structure = "ribassista"
        bos = "rialzista" if price > last_sh else "ribassista" if price < last_sl else None
        # FVG aperti (gap a 3 candele non ancora riempiti) nelle ultime ~30 candele
        bull_fvg = bear_fvg = 0; last_fvg = None
        for i in range(max(2, n - 30), n):
            if L[i] > H[i - 2] and not any(L[j] <= H[i - 2] for j in range(i + 1, n)):
                bull_fvg += 1; last_fvg = {"dir": "rialzista", "lo": round(H[i - 2], 2), "hi": round(L[i], 2)}
            if H[i] < L[i - 2] and not any(H[j] >= L[i - 2] for j in range(i + 1, n)):
                bear_fvg += 1; last_fvg = {"dir": "ribassista", "lo": round(H[i], 2), "hi": round(L[i - 2], 2)}
        liq_above = min([H[i] for i in sh_idx if H[i] > price], default=None)
        liq_below = max([L[i] for i in sl_idx if L[i] < price], default=None)
        # order block: ultima candela contraria prima di un impulso (bull: candela giù poi su forte)
        ob = None
        for i in range(n - 2, max(1, n - 20), -1):
            if C[i] > O[i] and C[i - 1] < O[i - 1] and (C[i] - O[i]) > 1.3 * abs(O[i - 1] - C[i - 1]):
                ob = {"dir": "rialzista", "lo": round(min(O[i - 1], C[i - 1]), 2), "hi": round(max(O[i - 1], C[i - 1]), 2)}; break
        score = 50
        score += 18 if structure == "rialzista" else -18 if structure == "ribassista" else 0
        score += 14 if bos == "rialzista" else -14 if bos == "ribassista" else 0
        score += min(12, bull_fvg * 4) - min(12, bear_fvg * 4)
        score = int(clamp(score))
        label = ("Accumulazione" if score >= 65 else "Lieve rialzo" if score >= 55
                 else "Distribuzione" if score <= 35 else "Lieve ribasso" if score <= 45 else "Neutro")
        return {"bias": score, "label": label, "structure": structure, "bos": bos,
                "bull_fvg": bull_fvg, "bear_fvg": bear_fvg, "last_fvg": last_fvg,
                "liq_above": round(liq_above, 2) if liq_above else None,
                "liq_below": round(liq_below, 2) if liq_below else None,
                "order_block": ob}
    except Exception:  # noqa: BLE001
        return None



# nomi comuni → ticker corretti (per chi inserisce "APPLE" invece di "AAPL")
TICKER_ALIAS = {
    "APPLE": "AAPL", "GOOGLE": "GOOGL", "ALPHABET": "GOOGL", "AMAZON": "AMZN",
    "MICROSOFT": "MSFT", "FACEBOOK": "META", "NVIDIA": "NVDA", "TESLA": "TSLA",
    "NETFLIX": "NFLX", "MICRON": "MU", "INTEL": "INTC", "BITCOIN": "BTC-USD",
    "TSMC": "TSM",   # l'ADR USA di Taiwan Semiconductor è TSM: "TSMC" su Yahoo non esiste
}

# Settori noti che Yahoo non popola (ADR neo-quotati: info.sector assente per settimane).
# Senza override finivano nel bucket fantasma "EQUITY" (il quoteType usato come settore!)
# e la CONCENTRAZIONE Technology risultava SOTTOSTIMATA nel prompt — v112.
SECTOR_OVERRIDES = {"SKHYV": "Technology"}


def _finite_pos(v):
    """True solo per numeri FINITI e positivi. NaN è truthy e sopravvive ai check
    booleani ingenui (`if atr:`): questo è il pavimento matematico di sistema (v115)
    per stop, prezzi, ATR — le grandezze che in borsa non possono essere ≤ 0."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and math.isfinite(v) and v > 0


def _risk_reward_str(limite, target, atr):
    """R/R teorico "1:X.X" con risk = 2×ATR sotto il limite e reward = target − limite.
    None (→ n.d.) se dati mancanti, risk non positivo o target sotto il limite."""
    try:
        # _finite_pos anche qui (v115): NaN passerebbe i check booleani e produrrebbe "1:nan"
        if not (_finite_pos(limite) and _finite_pos(target) and _finite_pos(atr)):
            return None
        risk = 2.0 * float(atr)
        reward = float(target) - float(limite)
        if risk <= 0 or reward <= 0:
            return None
        return f"1:{reward / risk:.1f}"
    except Exception:  # noqa: BLE001
        return None


_TIINGO_CACHE = {}
_TIINGO_CALLS = [0]
_TIINGO_OK = [0]
_TIINGO_FAIL = [0]
TIINGO_MAX_CALLS_RUN = 45  # free tier 50/ora, 1000/giorno: margine dichiarato

def tiingo_daily(ticker):
    """v553 — Tiingo PRIMARIA prezzi USA (secret CI esistente), cache per-run.
    Ritorna (df, "tiingo") o None. Senza chiave: zero chiamate."""
    tk = ticker.upper()
    if tk in _TIINGO_CACHE:
        return _TIINGO_CACHE[tk]
    key = os.environ.get("TIINGO_API_KEY")
    out = None
    if key and _TIINGO_CALLS[0] < TIINGO_MAX_CALLS_RUN:
        _TIINGO_CALLS[0] += 1
        try:
            start = (datetime.now(timezone.utc) - timedelta(days=380)).strftime("%Y-%m-%d")
            js = http_get(f"https://api.tiingo.com/tiingo/daily/{tk.lower()}/prices?startDate={start}&token={key}",
                          tries=2, timeout=20).json()
            if isinstance(js, list) and len(js) >= 2:  # v563: storici corti ammessi, decide il caller
                df = pd.DataFrame(js)
                df["Date"] = pd.to_datetime(df["date"]).dt.tz_localize(None)
                df = df.set_index("Date").rename(columns={
                    "adjOpen": "Open", "adjHigh": "High", "adjLow": "Low",
                    "adjClose": "Close", "adjVolume": "Volume"})
                need = {"Open", "High", "Low", "Close", "Volume"}
                if need.issubset(df.columns):
                    out = (df.tail(260)[list(need)].dropna(subset=["Close"]), "tiingo")
                    _TIINGO_OK[0] += 1
        except Exception as e:  # noqa: BLE001
            _TIINGO_FAIL[0] += 1
            print(f"!! tiingo {ticker}: {e}", file=sys.stderr)
    _TIINGO_CACHE[tk] = out
    return out

_TD_CACHE = {}
_TD_CALLS = [0]
_TD_OK = [0]
_TD_FAIL = [0]
_TD_RISPARMIATE = [0]   # v571: chiamate non fatte per gate intraday (dichiarate)
_TD_TIMES = []
TD_MAX_CALLS_RUN = 90  # free Basic: 8 crediti/min, 800/giorno; 73 simboli/run, margine run multipli


def _ultima_seduta_completa(adesso_et):
    """Data ISO dell'ultima seduta USA completa a quell'istante ET (festivita'
    ignorate, dichiarato: in un giorno di festa post-chiusura la chiamata
    parte e restituisce la barra precedente — quota spesa, mai dato falso)."""
    from datetime import timedelta as _td
    d = adesso_et.date()
    if d.weekday() < 5 and (adesso_et.hour, adesso_et.minute) >= (16, 0):
        return d.isoformat()
    d -= _td(days=1)
    while d.weekday() >= 5:
        d -= _td(days=1)
    return d.isoformat()


def td_gate_intraday(ticker, adesso=None, prev_data=None):
    """v571/v572 — QUOTA TWELVE DATA: la barra 1day intraday e' parziale e
    cambia a ogni run; bruciare 8 crediti/min per rileggerla a ogni run
    orario esaurisce gli 800/giorno e la primaria muore proprio
    post-chiusura, quando la barra e' definitiva. Regola: la chiamata si
    risparmia quando PREV_DATA porta gia' la chiusura dell'ultima seduta
    COMPLETA (price_asof == ultima seduta completa), in qualunque fase:
    intraday (riferimento = chiusura precedente), pre-apertura,
    post-chiusura (secondo run della sera) e weekend (domenica: chiusura
    del venerdi' gia' definitiva, zero chiamate). Intraday vale anche
    price_asof > ultima (barra odierna parziale gia' letta). Fuori
    sessione price_asof > ultima NON risparmia: una barra futura non e'
    una chiusura definitiva verificata. Se PREV_DATA non ha quella
    chiusura la chiamata serve e parte. Il risparmio non congela un
    prezzo parziale: fetch_symbol ripiega su Yahoo, la cui chiusura
    fuori sessione e' definitiva; cambia la fonte dichiarata, non il
    dato. Conteggio in fonti_operative/log.
    Ritorna (chiama: bool, motivo: str)."""
    from zoneinfo import ZoneInfo
    adesso = adesso or datetime.now(ZoneInfo("America/New_York"))
    if adesso.tzinfo is None:
        adesso = adesso.replace(tzinfo=ZoneInfo("America/New_York"))
    else:
        adesso = adesso.astimezone(ZoneInfo("America/New_York"))
    intraday = adesso.weekday() < 5 and (9, 30) <= (adesso.hour, adesso.minute) < (16, 0)
    prev = prev_data if prev_data is not None else PREV_DATA
    tk = str(ticker or "").upper()
    riga = next((r for lista in ("watchlist", "portfolio")
                 for r in (prev.get(lista) or [])
                 if isinstance(r, dict) and str(r.get("ticker") or "").upper() == tk), None)
    ultima = _ultima_seduta_completa(adesso)
    asof = str((riga or {}).get("price_asof") or "")[:10]
    if riga and asof and (asof == ultima or (intraday and asof > ultima)):
        fase = "intraday" if intraday else "fuori sessione"
        return False, (f"{fase}: chiusura definitiva {ultima} gia' in PREV_DATA "
                       f"(price_asof {asof}), chiamata risparmiata")
    return True, (f"chiusura {ultima} non in PREV_DATA "
                  f"(price_asof {asof or 'n.d.'}): chiamata utile")

def twelvedata_daily(ticker, adesso=None):
    """v560 — Twelve Data free, alternativa a Tiingo (login bloccato da Cloudflare).
    Ritorna (df, "twelvedata") o None. Senza chiave: zero chiamate. Pacing 8/min.
    `adesso` iniettabile solo per i test del gate quota (v572)."""
    tk = {"^VIX": "VIX"}.get(ticker.upper(), ticker.upper())
    if tk in _TD_CACHE:
        return _TD_CACHE[tk]
    key = os.environ.get("TWELVE_DATA_API_KEY")
    out = None
    if key:
        _chiama, _motivo = td_gate_intraday(ticker, adesso=adesso)
        if not _chiama:
            _TD_RISPARMIATE[0] += 1
            if _TD_RISPARMIATE[0] == 1:
                print(f"·· twelvedata: gate quota v572 — {_motivo}; le altre "
                      f"chiamate con chiusura definitiva in PREV_DATA si risparmiano "
                      f"(conteggio finale in fonti_operative)", file=sys.stderr)
            _TD_CACHE[tk] = None
            return None
    if key and _TD_CALLS[0] < TD_MAX_CALLS_RUN:
        now = time.monotonic()
        _TD_TIMES[:] = [t for t in _TD_TIMES if now - t < 61]
        if len(_TD_TIMES) >= 8:
            time.sleep(max(0.0, 61 - (now - _TD_TIMES[0])))
            now = time.monotonic()
            _TD_TIMES[:] = [t for t in _TD_TIMES if now - t < 61]
        _TD_TIMES.append(time.monotonic())
        _TD_CALLS[0] += 1
        try:
            js = http_get(
                "https://api.twelvedata.com/time_series"
                f"?symbol={urllib.parse.quote(tk)}&interval=1day&outputsize=300"
                f"&adjust=all&order=ASC&apikey={key}",
                tries=2, timeout=20).json()
            vals = js.get("values") if isinstance(js, dict) else None
            if isinstance(vals, list) and len(vals) >= 2:  # v563: storici corti ammessi, decide il caller
                df = pd.DataFrame(vals)
                df["Date"] = pd.to_datetime(df["datetime"]).dt.tz_localize(None)
                df = df.set_index("Date").rename(columns={
                    "open": "Open", "high": "High", "low": "Low",
                    "close": "Close", "volume": "Volume"})
                for c in ("Open", "High", "Low", "Close", "Volume"):
                    df[c] = pd.to_numeric(df[c], errors="coerce")
                need = {"Open", "High", "Low", "Close", "Volume"}
                if need.issubset(df.columns):
                    out = (df.sort_index().tail(260)[list(need)].dropna(subset=["Close"]),
                           "twelvedata")
                    _TD_OK[0] += 1
            elif isinstance(js, dict) and js.get("status") == "error":
                _TD_FAIL[0] += 1
                print(f"!! twelvedata {ticker}: {js.get('message')}", file=sys.stderr)
        except Exception as e:  # noqa: BLE001
            _TD_FAIL[0] += 1
            print(f"!! twelvedata {ticker}: {e}", file=sys.stderr)
    _TD_CACHE[tk] = out
    return out

def primaria_daily(ticker):
    """v560: Twelve Data se configurata, altrimenti Tiingo; Yahoo resta fallback."""
    if os.environ.get("TWELVE_DATA_API_KEY"):
        out = twelvedata_daily(ticker)
        if out is not None:
            return out
        if not td_gate_intraday(ticker)[0]:
            return None   # v572 gate quota: niente ripiego su Tiingo, Yahoo dichiarato
    return tiingo_daily(ticker)

def backup_daily(ticker):
    """Riserva prezzi: Twelve Data/Tiingo. Stooq respinto (challenge anti-bot/licenza)."""
    return primaria_daily(ticker)

def trimestrale_config(ticker, percorso=None):
    """v553 — config trimestrali confermate/stimate/assenti. Ritorna dict o None."""
    try:
        path = Path(percorso) if percorso else ROOT / "config" / "trimestrali_confermate.json"
        dati = json.loads(path.read_text())
        for r in dati.get("trimestrali", []):
            if str(r.get("ticker", "")).upper() == ticker.upper():
                return r
    except Exception as e:  # noqa: BLE001
        print(f"!! trimestrali_confermate: {e}", file=sys.stderr)
    return None

# Asset SENZA bilanci (indici, cripto, commodity, ETF): il quoteSummary Yahoo risponde 404.
# Saltarli pulisce i log e velocizza la build. ETF noti = TOP_ETF_LIST + SECTOR_ETF + benchmark.
NO_FUNDAMENTALS_ETF = {"SPY", "QQQ", "IWM", "GLD", "TLT", "VGT", "VNQ", "SOXX", "SMH",
                       "XLK", "XLF", "XLE", "XLV", "XLY", "XLP", "XLI", "XLU", "XLB", "XLRE", "XLC"}

def has_fundamentals(ticker, currency):
    """True per le AZIONI USA con bilanci reali, INCLUSE le multi-classe (BRK-B, BF-B). Esclude
    solo ciò che su Yahoo non ha quoteSummary: indici (^), futures/commodity/fx (=), cripto e
    coppie valutarie (suffisso tipo -USD/-USDT, 3+ lettere) ed ETF noti."""
    tk = ticker.upper()
    if currency != "USD" or tk in NO_FUNDAMENTALS_ETF:
        return False
    if re.search(r"[\^=]", tk):          # indici (^GSPC), futures/fx (CL=F, EURUSD=X)
        return False
    if re.search(r"-[A-Z]{3,}$", tk):    # cripto/coppie: BTC-USD, ETH-USDT — NON tocca BRK-B/BF-B (-B)
        return False
    return True


def bench_close(sym, fallback=None, period="2mo"):
    """Chiusure giornaliere di un benchmark, con FALLBACK (es. ^SOX index → SOXX ETF, molto più
    stabile da IP datacenter). L'RS usa la % di variazione: index ed ETF equivalgono. None se ko."""
    for s in (sym, fallback):
        if not s:
            continue
        try:
            h = yf.Ticker(s).history(period=period, interval="1d", auto_adjust=True)["Close"].dropna()   # Adj Close: split/dividendi non gonfiano la RS
            if len(h) >= 2:
                return h
        except Exception:  # noqa: BLE001
            pass
    return None


def norm_div_yield(v):
    """Normalizza il campo dividendYield di Yahoo a FRAZIONE. FALLBACK euristico (usare
    div_yield_frac quando c'è dividendRate+prezzo): yfinance dà il campo in PERCENTO
    (ORCL 1.39=1,39%, TLT 4.53=4,53%) → /100. ⚠ la soglia 0.25 sbagliava sui titoli a
    yield BASSO (GOOGL 0.25→"25%", MU 0.05→"5%", bug v118): sotto 0.25 non si può
    distinguere "0,25%" (percento) da "25%" (frazione) senza il tasso assoluto."""
    if v is None:
        return None
    return v / 100 if v > 0.25 else v


def div_yield_frac(rate, price, yfield):
    """Dividend yield come FRAZIONE, fonte NON AMBIGUA: dividendo annuo $/azione ÷ prezzo.
    dividendRate è un valore assoluto (GOOGL $0,84, MU $0,46) → yield = rate/price esatto,
    nessuna euristica. Fallback al campo % di Yahoo (norm_div_yield) se il tasso manca.
    Cap di sicurezza: un yield >30% nel nostro universo è un errore di unità → None (il
    payload lo mostra '—', mai un '25%' assurdo su una large-cap tech)."""
    y = None
    if _finite_pos(rate) and _finite_pos(price):
        y = rate / price
    else:
        y = norm_div_yield(yfield)
    if y is not None and y > 0.30:
        return None
    return y


def scrub_cross_currency_stats(stats, financial_currency, quote_currency):
    """GOTCHA ADR/valuta (stessa famiglia di float_pct>100): se i bilanci sono in valuta
    locale (financialCurrency ≠ currency — es. TSM: TWD vs prezzo ADR in USD) i campi di
    Yahoo che mischiano prezzo e bilancio escono con UNITÀ INCOMPATIBILI → spazzatura
    (visto sul campo: TSM P/B 99,2× invece di ~12×, P/FCF 3,2× invece di ~25×).
    Nullifica i campi cross-currency e marca lo stat (fallback rumoroso, non silenzioso)."""
    if stats and financial_currency and quote_currency and financial_currency != quote_currency:
        for k in ("price_to_book", "ev_ebitda", "fcf", "enterprise_value",
                  "revenue_fy", "net_income_fy"):
            stats[k] = None
        stats["cross_currency"] = True
    return stats


def ore_depositi(sub, oggi=None, giorni=130, massimo=30):
    """v500 — L'ORA IN CUI EDGAR HA ACCETTATO I DEPOSITI DEI RISULTATI. Decisione del CEO del 18/10/2026: il VWAP
    calcolato dall'ultima trimestrale accanto ai pavimenti di ogni titolo. Il VWAP parte dalla prima seduta DOPO il
    comunicato, e quale sia lo dice l'ora: prima dell'apertura muove la seduta stessa, dopo la chiusura la successiva.
    La data del comunicato la dichiara un'altra fonte (Nasdaq, letta dall'analisi): qui c'e' solo l'ora, per gli
    8-K con item 2.02 e, per gli emittenti esteri, per tutti i 6-K — che non hanno item: quale sia il comunicato dei
    conti si decide accanto alla data dichiarata, mai indovinandolo da qui (v399, v448).
    ⚠⚠ v501 — L'ora si pubblica come EDGAR la scrive (acceptanceDateTime, troncata ai secondi), ed e' UTC: la 'Z'
    della fonte e' un UTC VERO. Misurato il 18/10/2026 sull'8-K di Oracle del 10/09: il JSON scrive 20:16:50Z, l'indice
    del deposito "Accepted 2026-09-10 16:16:50" (ora di New York). La v500 la dichiarava ora di New York, e questa
    docstring si rassicurava che "prima dell'apertura e dopo la chiusura resterebbero tali": falso — un deposito alle
    09:04 di New York (13:04Z) si leggeva a seduta aperta. Chi legge converte col fuso (rotazione.ancora_conti).
    Nessuna rete qui dentro: riceve la risposta di EDGAR gia' letta dal giro del calendario."""
    rec = ((sub or {}).get("filings") or {}).get("recent") or {}
    forme = rec.get("form") or []
    oggi = oggi or datetime.now(timezone.utc).date()
    voci = rec.get("items") or [""] * len(forme)
    acc = rec.get("acceptanceDateTime") or [""] * len(forme)
    date_dep = rec.get("filingDate") or [""] * len(forme)
    out = []
    for f, it, a, d in zip(forme, voci, acc, date_dep):     # la pagina recente va dal piu' recente
        if not ((f == "8-K" and "2.02" in str(it or "")) or f in ("6-K", "6-K/A")):
            continue
        try:
            eta = (oggi - datetime.fromisoformat(str(d)[:10]).date()).days
        except ValueError:
            continue
        if eta > giorni or not a:
            continue
        out.append({"forma": f, "data": str(d)[:10], "accettato": str(a)[:19]})
        if len(out) >= massimo:
            break
    return out


def storia_quotazione(sub, oggi=None, anni=5):
    """v492 — QUANDO IL TITOLO HA SMESSO DI ESSERE UN VEICOLO DI QUOTAZIONE (SPAC), dal registro SEC.

    Chiesta dal CEO la lettura a 5 anni (medie a 30, 50 e 200 settimane), su OKLO lo storico della
    fonte comincia con AltC Acquisition Corp., il veicolo che l'ha portato in borsa: dal 2021 al
    09/05/2024 un prezzo fermo intorno a 10 $ che non e' Oklo. Una media a 200 settimane che ne
    comprende 75 del veicolo disegna un "supporto" vicino al prezzo che nessuno ha mai difeso.
    ⚠ Non si indovina dal prezzo (un tratto piatto intorno a 10 $ e' un'euristica, v399, v448): si
    legge il FATTO che il registrante deposita — l'8-K con item 5.06, "Change in Shell Company
    Status", con cui una societa' dichiara di aver smesso di essere un veicolo. Su OKLO: 8-K del
    13/05/2024, chiusura del 09/05; il primo giorno di scambi come Oklo e' il 10/05 (misurato).
    Tre esiti distinti (v389):
      {"fine_veicolo": data, "deposito": data}  — c'e' un 8-K 5.06: i prezzi fino a quella data
                                                   sono del veicolo;
      {"fine_veicolo": None, "verificato_dal": d} — nessun 5.06, e i depositi letti coprono la
                                                   finestra, oppure nella parte non coperta non
                                                   cade nessun cambio di nome (chi esce da un
                                                   veicolo cambia nome: AltC -> Oklo);
      {"non_verificabile": perche}                — un cambio di nome cade prima dei depositi letti
                                                   (EDGAR ne da' al massimo un migliaio nella
                                                   pagina recente), o nessun 8-K fra i depositi:
                                                   un emittente estero deposita 6-K e 20-F, che
                                                   non hanno l'item 5.06.
    Nessuna rete qui dentro: riceve la risposta di EDGAR gia' letta dal giro del calendario."""
    rec = ((sub or {}).get("filings") or {}).get("recent") or {}
    forme = rec.get("form") or []
    if not forme:
        return {"non_verificabile": "nessun deposito letto su SEC EDGAR"}
    date_dep = rec.get("filingDate") or [""] * len(forme)
    voci = rec.get("items") or [""] * len(forme)
    rif = rec.get("reportDate") or [""] * len(forme)
    for f, d, it, r in zip(forme, date_dep, voci, rif):     # la pagina recente va dal piu' recente
        if str(f).startswith("8-K") and "5.06" in str(it or ""):
            return {"fine_veicolo": str(r or d)[:10], "deposito": str(d)[:10]}
    if not any(str(f).startswith("8-K") for f in forme):
        return {"non_verificabile": "nessun 8-K fra i depositi letti: un emittente estero deposita 6-K e 20-F, "
                                    "che non hanno l'item 5.06"}
    dal = min(str(d)[:10] for d in date_dep if d)
    oggi = oggi or datetime.now(timezone.utc).date()
    inizio = oggi.replace(year=oggi.year - anni, day=min(oggi.day, 28) if oggi.month == 2 else oggi.day).isoformat()
    if dal > inizio:
        scoperti = [x for x in (sub.get("formerNames") or [])
                    if inizio <= str(x.get("to") or "")[:10] < dal]
        if scoperti:
            x = scoperti[0]
            return {"non_verificabile": f"un cambio di nome ({x.get('name')}, fino al {str(x.get('to'))[:10]}) cade "
                                        f"prima dei depositi letti (dal {dal}): un veicolo di quotazione non si esclude"}
    return {"fine_veicolo": None, "verificato_dal": dal}


def risk_ratios(daily_ret):
    """Sharpe e Sortino ANNUALIZZATI da una serie di LOG-rendimenti giornalieri (≥60 oss.,
    altrimenti (None, None)). Estratto in helper (v112) per calcolare la stessa identica
    metrica su finestre diverse: 12M (veto value trap) e 6M (score dei riabilitati growth).
    Sortino: stesso numeratore dello Sharpe, al denominatore la sola downside deviation
    (radice della media dei quadrati dei rendimenti sotto il Rf giornaliero)."""
    if len(daily_ret) < 60:
        return None, None
    sharpe = sortino = None
    std_d = float(daily_ret.std(ddof=1))
    rf_log = math.log1p(RISK_FREE_RATE)                          # Rf coerente in spazio log
    rp = float(daily_ret.mean()) * TRADING_DAYS                  # log-rendimento annualizzato
    if std_d > 0:
        sharpe = round((rp - rf_log) / (std_d * (TRADING_DAYS ** 0.5)), 2)
    downside = np.minimum(daily_ret.values - rf_log / TRADING_DAYS, 0.0)
    dd_ann = float(np.sqrt(np.mean(downside ** 2)) * (TRADING_DAYS ** 0.5))
    if dd_ann > 0:
        sortino = round((rp - rf_log) / dd_ann, 2)
    return sharpe, sortino


def bar_asof(serie_o_df):
    """Data della BARRA da cui nasce un dato di mercato, in ISO (YYYY-MM-DD).

    ⚠ v261 — PERCHE' SERVE, e perche' non basta `updated_at`.
    La pipeline gira ~20 volte al giorno e ogni run timbra `updated_at`. Ma la barra
    giornaliera sotto quel run puo' essere di ieri, di venerdi', o di tre giorni fa: nei weekend,
    nei festivi, nelle mezze sedute e quando Yahoo pubblica la barra in ritardo. Il portafoglio
    lo dichiarava gia' per ogni titolo (`price_asof`); i blocchi MACRO no — ereditavano solo
    `updated_at`, quindi in un run di domenica il VIX di venerdi' arrivava all'LLM come se fosse
    di adesso. Trovato da un audit indipendente delle fonti e confermato dal CEO, che ha chiesto
    che ogni dato dichiari quando e' stato rilevato "affinche' anche il prompt LLM capisca la
    qualita' temporale del dato e non lo interpreti come assoluto".
    Null-safe per costruzione: se l'indice non e' temporale o la serie e' vuota, torna None e
    chi legge ricade sul comportamento precedente — meglio nessuna data di una data inventata."""
    try:
        idx = getattr(serie_o_df, "index", None)
        if idx is None or len(idx) == 0:
            return None
        ultimo = idx[-1]
        d = getattr(ultimo, "date", None)
        return d().isoformat() if callable(d) else str(ultimo)[:10]
    except Exception:  # noqa: BLE001
        return None


# ═══ v316 — LA COLONNA DI TRADINGVIEW, CALCOLATA DA NOI ═══════════════════════════════════
# Il CEO: "nel box tradingview a fianco c'e' una colonna con dati di tradingview per esempio
# stagionalita', conto economico, performance e dettagli tecnici... possiamo farli tutti nostri
# affinche' siano parte delle informazioni generate nell'analisi di un titolo?".
# ⚠⚠ NON SI RAGLIA IL WIDGET, SI CALCOLA. Quei numeri stanno dentro un iframe di terzi: leggerli
# sarebbe fragile, vietato dai loro termini, e soprattutto INUTILE — le formule sono pubbliche e
# l'OHLCV ce l'abbiamo gia' scaricato qui. Quello che pubblichiamo lo calcoliamo, con la formula
# dichiarata: cosi' il numero e' nostro e sappiamo cosa significa.
# ⚠ E NON SI CALCOLA LATO PAGINA. Le `sparks` in data.json sono SOTTO-CAMPIONATE e SENZA DATE
# (51 punti per un anno intero): un MACD o un ADX calcolati li' sopra darebbero numeri che
# sembrano giusti e non lo sono. Qui c'e' la barra giornaliera vera, ed e' l'unico posto dove
# questi conti si possono fare senza mentire.
def _ema_serie(s, n):
    return s.ewm(span=n, adjust=False).mean()


def _rsi(c, n=14):
    d = c.diff()
    su = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    giu = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    rs = su / giu.replace(0, float("nan"))
    out = 100 - 100 / (1 + rs)
    return out.mask(giu.eq(0) & su.gt(0), 100.0).mask(su.eq(0) & giu.gt(0), 0.0)


def _adx(h, n=14):
    """Average Directional Index (Wilder). Misura la FORZA del trend, non la direzione."""
    import pandas as pd
    alto, basso, chiu = h["High"], h["Low"], h["Close"]
    su, giu = alto.diff(), -basso.diff()
    dm_su = ((su > giu) & (su > 0)) * su
    dm_giu = ((giu > su) & (giu > 0)) * giu
    tr = pd.concat([alto - basso, (alto - chiu.shift()).abs(), (basso - chiu.shift()).abs()], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / n, adjust=False).mean()
    di_su = 100 * dm_su.ewm(alpha=1 / n, adjust=False).mean() / atr.replace(0, float("nan"))
    di_giu = 100 * dm_giu.ewm(alpha=1 / n, adjust=False).mean() / atr.replace(0, float("nan"))
    dx = 100 * (di_su - di_giu).abs() / (di_su + di_giu).replace(0, float("nan"))
    return dx.ewm(alpha=1 / n, adjust=False).mean(), di_su, di_giu


def conto_trimestrale(t, quanti=6):
    """Il CONTO ECONOMICO trimestrale: ricavi, utile netto, margine. La pipeline pubblicava solo
    l'annuale (4 righe), e su una societa' ciclica l'anno nasconde esattamente cio' che conta —
    il trimestre in cui la curva gira. ⚠ Yahoo cambia i nomi delle voci: si cercano per
    ALIAS e se non si trova la voce si lascia il campo vuoto, non si stima."""
    try:
        q = t.quarterly_financials
        if q is None or q.empty:
            return None
    except Exception:  # noqa: BLE001
        return None

    def voce(*nomi):
        for n in nomi:
            if n in q.index:
                return q.loc[n]
        return None

    ric = voce("Total Revenue", "Operating Revenue", "Revenue")
    uti = voce("Net Income", "Net Income Common Stockholders", "Net Income From Continuing Operation Net Minority Interest")
    ope = voce("Operating Income", "Total Operating Income As Reported", "EBIT")
    if ric is None:
        return None
    fuori = []
    for col in list(q.columns)[:quanti]:
        try:
            r = float(ric.get(col)) if ric is not None and ric.get(col) == ric.get(col) else None
        except Exception:  # noqa: BLE001
            r = None
        if r is None:
            continue
        def num(s):
            try:
                v = float(s.get(col)) if s is not None else None
                return v if v == v else None
            except Exception:  # noqa: BLE001
                return None
        u, o = num(uti), num(ope)
        fuori.append({"trim": col.strftime("%Y-%m-%d"), "ricavi": round(r),
                      "utile": round(u) if u is not None else None,
                      "operativo": round(o) if o is not None else None,
                      "margine": round(u / r * 100, 1) if u is not None and r else None,
                      "margine_op": round(o / r * 100, 1) if o is not None and r else None})
    return fuori or None


# ══ v514 — AZIONI IN CIRCOLAZIONE, DILUIZIONE E ROTAZIONE DEL FLOTTANTE ═════════════════════════════════════════════
# Il CEO, 25/10/2026: *"Inserisci anche un'analisi del flottante, se è utile"*. Misurato prima di scrivere: la parte che
#   cambia la lettura e' la DILUIZIONE — sull'anno, per data, MSTR +32%, BE +26%, OKLO +25%, TSLA +22%, CRWV +13%, SMCI
#   +11% —, cioe' quanta societa' in meno possiede ogni azione. Il flottante di Yahoo non ha una data (v396): si pubblica
#   dichiarato, e la sua rotazione giornaliera (mediana 0,75% sui 58 nomi seguiti, 5-11% sui nomi speculativi del libro)
#   dice quanto e' «caldo» lo scambio rispetto alle azioni che girano davvero.
AZ_VOCI = ("Ordinary Shares Number", "Share Issued")    # la prima e' «emesse meno azioni proprie», la seconda il ripiego
# fra due trimestri consecutivi un rapporto fuori da qui non e' una diluizione: e' un frazionamento che la fonte non ha
#   rettificato o una riclassificazione delle classi — la variazione che lo attraversa non si pubblica (v396). Convenzione
#   (v240): Yahoo rettifica i frazionamenti (NFLX 10:1 del 17/11/2025, misurato), e questa e' la rete se non lo fa
AZ_SALTO = (0.55, 1.9)
ROTAZIONE_SEDUTE = 63           # un trimestre di borsa


def azioni_in_circolazione(t, quanti=6):
    """Le azioni in circolazione a fine trimestre dallo stato patrimoniale trimestrale, con la loro data: [{trim,
    azioni}], dal piu' recente, e la voce che le porta. None se la fonte non le ha."""
    try:
        bs = t.quarterly_balance_sheet
    except Exception:  # noqa: BLE001
        return None
    if bs is None or bs.empty:
        return None
    voce = next((v for v in AZ_VOCI if v in bs.index), None)
    if voce is None:
        return None
    serie = []
    for col in list(bs.columns)[:quanti]:
        try:
            v = float(bs.loc[voce].get(col))
        except (TypeError, ValueError):
            continue
        if v == v and v > 0:
            serie.append({"trim": col.strftime("%Y-%m-%d"), "azioni": int(round(v))})
    serie.sort(key=lambda x: x["trim"], reverse=True)
    return {"voce": voce, "serie": serie} if serie else None


def variazioni_azioni(serie):
    """Le variazioni delle azioni in circolazione, per DATA (comuni.trimestre_a, la regola dei conti delle schede: v161):
    sull'anno (il trimestre di 365 giorni prima) e sul trimestre (91). Un salto fuori da AZ_SALTO fra due trimestri
    consecutivi ferma la variazione che lo attraversa, e si dichiara."""
    if not serie:
        return {}
    u = serie[0]
    out = {"al": u["trim"], "azioni": u["azioni"]}
    salti = [{"dal": b["trim"], "al": a["trim"], "rapporto": round(a["azioni"] / b["azioni"], 2)}
             for a, b in zip(serie, serie[1:]) if not AZ_SALTO[0] <= a["azioni"] / b["azioni"] <= AZ_SALTO[1]]
    if salti:
        out["salti"] = salti
    for k, gg in (("var_anno", 365), ("var_trim", 91)):
        b = trimestre_a(serie, u["trim"], gg)
        if b is None:
            continue
        if any(b["trim"] <= s["dal"] and s["al"] <= u["trim"] for s in salti):
            out[k] = {"da": b["trim"], "pct": None, "perche": "salto"}
        else:
            out[k] = {"da": b["trim"], "pct": round((u["azioni"] / b["azioni"] - 1) * 100, 2) + 0.0}   # mai -0.0
    return out


def rotazione_flottante(hist, flottante, adesso=None, sedute=ROTAZIONE_SEDUTE):
    """La quota del flottante scambiata in una seduta media: il volume medio delle ultime `sedute` CONCLUSE (la barra di
    oggi a seduta aperta e' in formazione: comuni.seduta_aperta, la regola degli strumenti) diviso il flottante. Una
    seduta senza volume e' un buco, non uno zero (v205). Il volume e' datato, il flottante della fonte no: chi stampa lo
    dice. None senza almeno venti sedute."""
    if hist is None or getattr(hist, "empty", True) or "Volume" not in hist or not flottante or flottante <= 0:
        return None
    v = hist["Volume"].dropna()
    if len(v) and seduta_aperta(v.index[-1].strftime("%Y-%m-%d"), adesso):
        v = v.iloc[:-1]
    v = v[v > 0].iloc[-sedute:]
    if len(v) < 20:
        return None
    m = float(v.mean())
    return {"pct": round(m / flottante * 100, 2), "sedute": int(len(v)), "dal": v.index[0].strftime("%Y-%m-%d"),
            "al": v.index[-1].strftime("%Y-%m-%d"), "volume_medio": int(round(m))}


def flottante_e_azioni(t, hist, info, flottante, adesso=None):
    """Il blocco della riga: azioni in circolazione datate con le variazioni, rotazione del flottante, data della
    quotazione (da cui dipendono i vincoli di vendita dopo l'offerta, che il sistema non legge: si dichiara)."""
    out = {}
    a = azioni_in_circolazione(t)
    if a:
        out.update(a)
        out.update(variazioni_azioni(a["serie"]))
    r = rotazione_flottante(hist, flottante, adesso)
    if r:
        out["rotazione"] = r
    ms = (info or {}).get("firstTradeDateMilliseconds")
    if isinstance(ms, (int, float)) and ms > 0:
        out["quotata_dal"] = datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%d")
    return out or None


def barre_ohlc(hist, quante=70):
    """Le ultime barre giornaliere, per disegnare le candele nel PDF.
    ⚠⚠ SENZA QUESTE IL PDF NON PUO' ESISTERE. Le `sparks` in data.json sono chiusure
    SOTTO-CAMPIONATE e SENZA DATE: con quelle si disegnerebbe una linea che somiglia al prezzo,
    non le candele — e una candela senza apertura, massimo e minimo non e' una candela.
    ⚠ Settanta barre e non trecento: il peso in data.json cresce per ogni titolo seguito, e
    settanta sedute sono il trimestre che si guarda su un grafico giornaliero. Chi vuole
    l'orizzonte lungo ha le medie e la performance, che sono gia' pubblicate."""
    if hist is None or hist.empty:
        return None
    h = hist.tail(quante)
    fuori = []
    for d, r in h.iterrows():
        try:
            o, hi, lo, c = float(r["Open"]), float(r["High"]), float(r["Low"]), float(r["Close"])
        except Exception:  # noqa: BLE001
            continue
        if not all(x == x for x in (o, hi, lo, c)):
            continue
        fuori.append({"d": d.strftime("%Y-%m-%d"), "o": round(o, 2), "h": round(hi, 2),
                      "l": round(lo, 2), "c": round(c, 2)})
    return fuori or None


def batteria_tecnica(hist):
    """I 'dettagli tecnici': medie mobili e oscillatori, ognuno con la propria formula standard.
    ⚠ Il CONTEGGIO delle medie battute e' la sintesi che TradingView chiama 'Moving Averages':
    non e' un giudizio nostro, e' quante medie il prezzo sta sopra su quante ne esistono. Lo
    pubblichiamo come conteggio proprio per questo — un'etichetta 'compra/vendi' sarebbe un
    verdetto, e i verdetti sono stati tolti dal sistema in v200."""
    if hist is None or len(hist) < 30:
        return None
    c, alto, basso = hist["Close"], hist["High"], hist["Low"]
    p = float(c.iloc[-1])
    medie = {}
    for n in (10, 20, 30, 50, 100, 200):
        if len(c) >= n:
            sma = float(c.rolling(n).mean().iloc[-1])
            ema = float(_ema_serie(c, n).iloc[-1])
            medie[f"sma{n}"] = {"liv": round(sma, 2), "dist_pct": round((p / sma - 1) * 100, 2)}
            medie[f"ema{n}"] = {"liv": round(ema, 2), "dist_pct": round((p / ema - 1) * 100, 2)}
    sopra = sum(1 for v in medie.values() if v["dist_pct"] > 0)

    osc = {}
    rsi = _rsi(c)
    if rsi.notna().any():
        osc["rsi14"] = round(float(rsi.iloc[-1]), 1)
    ml, ms = _ema_serie(c, 12), _ema_serie(c, 26)
    macd = ml - ms
    segnale = _ema_serie(macd, 9)
    osc["macd"] = {"linea": round(float(macd.iloc[-1]), 2), "segnale": round(float(segnale.iloc[-1]), 2),
                   "istogramma": round(float(macd.iloc[-1] - segnale.iloc[-1]), 2)}
    if len(c) >= 14:
        bb, aa = basso.rolling(14).min(), alto.rolling(14).max()
        k = 100 * (c - bb) / (aa - bb).replace(0, float("nan"))
        osc["stoch_k"] = round(float(k.iloc[-1]), 1) if k.notna().iloc[-1] else None
        osc["stoch_d"] = round(float(k.rolling(3).mean().iloc[-1]), 1) if len(k.dropna()) >= 3 else None
        osc["williams_r"] = round(float(-100 * (aa.iloc[-1] - p) / (aa.iloc[-1] - bb.iloc[-1])), 1) if aa.iloc[-1] != bb.iloc[-1] else None
    if len(c) >= 20:
        tp = (alto + basso + c) / 3
        md = (tp - tp.rolling(20).mean()).abs().rolling(20).mean()
        cci = (tp - tp.rolling(20).mean()) / (0.015 * md.replace(0, float("nan")))
        osc["cci20"] = round(float(cci.iloc[-1]), 1) if cci.notna().iloc[-1] else None
    if len(c) >= 30:
        adx, dsu, dgiu = _adx(hist)
        if adx.notna().iloc[-1]:
            osc["adx14"] = round(float(adx.iloc[-1]), 1)
            osc["di_su"] = round(float(dsu.iloc[-1]), 1)
            osc["di_giu"] = round(float(dgiu.iloc[-1]), 1)
    if len(c) >= 11:
        osc["momentum10"] = round(float(p - c.iloc[-11]), 2)

    return {"prezzo": round(p, 2), "medie": medie, "medie_battute": sopra, "medie_totali": len(medie),
            "oscillatori": osc,
            "_come": "medie e oscillatori calcolati da noi sulla barra giornaliera Yahoo "
                     "(auto_adjust=True) con le formule standard: RSI e ADX di Wilder, MACD 12/26/9, "
                     "stocastico 14/3, CCI 20, Williams %R 14"}


def performance_orizzonti(hist, monthly=None):
    """I ritorni per orizzonte. ⚠ Da qui in avanti l'orizzonte oltre l'anno esce dalla serie
    MENSILE: chiedere 3 anni a una serie giornaliera di 252 barre darebbe il ritorno di un anno
    con l'etichetta di tre — un numero fuori orizzonte, peggio di nessun numero (v199)."""
    if hist is None or hist.empty:
        return None
    c = hist["Close"]
    p = float(c.iloc[-1])
    out, dispon = {}, len(c)
    for k, n in (("s1", 5), ("m1", 22), ("m3", 66), ("m6", 126), ("a1", 252)):
        if dispon > n:
            out[k] = round((p / float(c.iloc[-(n + 1)]) - 1) * 100, 2)
    try:  # da inizio anno: la prima seduta dell'anno solare, non 252 sedute fa
        anno = c[c.index.year == c.index[-1].year]
        if len(anno) >= 2:
            out["ytd"] = round((p / float(anno.iloc[0]) - 1) * 100, 2)
    except Exception:  # noqa: BLE001
        pass
    if monthly is not None and len(monthly) > 12:
        for k, m in (("a1", 12), ("a3", 36), ("a5", 60), ("a10", 120)):
            if k == "a1" and "a1" in out:
                continue
            if len(monthly) > m:
                out[k] = round((p / float(monthly.iloc[-(m + 1)]) - 1) * 100, 2)
    return out or None


def mesi_conclusi(serie, adesso=None):
    """Una serie di barre MENSILI senza il mese in corso (e senza quelli dopo), nel mese di New York (v470): la barra
    mensile di Yahoo per il mese corrente e' una variazione a meta' mese (v511). v512 — una regola sola per la
    stagionalita' del titolo e per quella di S&P 500 e Nasdaq-100, che contava il mese in corso fra quelli conclusi."""
    if serie is None:
        return serie
    ny = adesso or datetime.now(timezone.utc)
    if ZoneInfo is not None:
        ny = ny.astimezone(ZoneInfo("America/New_York"))
    return serie[[(d.year, d.month) < (ny.year, ny.month) for d in serie.index]]


def stagionalita_titolo(monthly, min_anni=8, adesso=None):
    """Stagionalita' del TITOLO, mese per mese, sul suo storico mensile.
    ⚠ Sotto `min_anni` osservazioni per mese non si pubblica niente: una 'media' su tre anni fra
    esiti opposti non e' una stagionalita', e' rumore con un'etichetta. Stessa disciplina gia'
    applicata alla stagionalita' del Nasdaq.
    ⚠ v511 — IL MESE IN CORSO NON E' CONCLUSO: la barra mensile di Yahoo per il mese corrente e' una
    variazione a meta' mese, e contarla fra gli anni di quel mese mescola un mese intero con un pezzo
    (la classe della barra in formazione, v471). Il 25/10/2026 ottobre «su 42 anni» comprendeva
    l'ottobre 2026 a tre quarti. Si tolgono i mesi dal corrente in poi, nel mese di New York (v470)."""
    if monthly is None or len(monthly) < min_anni * 12:
        return None
    monthly = mesi_conclusi(monthly, adesso)
    r = monthly.pct_change().dropna() * 100
    fuori = []
    for m in range(1, 13):
        v = r[r.index.month == m]
        if len(v) < min_anni:
            continue
        fuori.append({"mese": m, "media": round(float(v.mean()), 2), "mediana": round(float(v.median()), 2),
                      "positivi_pct": round(float((v > 0).mean() * 100)), "campione": int(len(v)),
                      "peggio": round(float(v.min()), 1), "meglio": round(float(v.max()), 1)})
    return fuori or None


# ═══ v401 — LA FINESTRA CORTA, E IL PAVIMENTO CHE LA RENDE LEGGIBILE ════════════════════════
# 60 sedute: un trimestre di borsa. E' la finestra piu' corta su cui una regressione semplice
# dica ancora qualcosa, ed e' quella su cui un canale che si accende diventa visibile.
_FINESTRA_BREVE = 60
# v403 — la quota di sedute in cui il canale si muove di piu': un quinto, non un decimo, perche'
# il decimo su un anno lascia ~25 osservazioni e sotto df 30 non esiste un pavimento affidabile.
_QUOTA_EVENTO = 0.20


# v510 — r2_rumore vive in scripts/comuni.py (importata in testa): la usano anche gli strumenti d'analisi,
#   e una seconda copia divergerebbe al primo ritocco (v161, v207). numeri_libro pubblicava il beta del libro
#   su TLT (0,53, R² 0,01) come un numero, mentre le schede dicevano «non misurabile» sullo stesso canale.


def sensibilita_macro(closes, serie_bench):
    """IL PONTE MACRO -> TITOLO, MISURATO. Il CEO ha chiesto una sezione su come i dati macro
    incidono sul titolo. L'unica forma che non sia un oroscopo e' questa: la REGRESSIONE dei
    rendimenti giornalieri del titolo su quelli di uno strumento che rappresenta il canale.
    ⚠⚠ IL BETA SENZA R² E SENZA CAMPIONE E' UN NUMERO INVENTATO A META'. Un beta di 1,8 sui tassi
    con R² 0,02 significa 'nessuna relazione misurabile', e senza l'R² accanto verrebbe letto come
    'il titolo e' molto sensibile ai tassi'. Qui viaggiano sempre insieme, e la finestra e' comune
    per costruzione (si allineano le DATE, non le posizioni — lezione v207)."""
    import pandas as pd
    # ⚠⚠ v325 — QUESTA FUNZIONE PRENDEVA I RENDIMENTI E LI PRENDEVA NELL'UNITA' SBAGLIATA.
    # La pipeline le passava `daily_ret`, che sono log-rendimenti in FRAZIONE, mentre qui dentro
    # il benchmark veniva convertito in PERCENTUALE: il beta usciva diviso per cento. Su MU
    # contro il proprio settore dava 0,01 con correlazione 0,82 — un valore impossibile, perche'
    # con quella correlazione e volatilita' simili il beta deve stare intorno a 1.
    # ⚠ E l'ho scoperto solo dall'inventario di un agente: quando in v316 provai la funzione, le
    # passai io le percentuali e ottenni 1,46, cioe' il valore giusto. AVEVO PROVATO UNA STRADA
    # CHE LA PRODUZIONE NON PERCORRE — la stessa classe di v238 ("la sintassi valida non dice
    # niente sull'esecuzione") applicata alle unita' di misura.
    # Ora la funzione prende le CHIUSURE e si calcola i rendimenti da se': una convenzione sola,
    # dentro, dove il chiamante non puo' sbagliarla.
    if closes is None or len(closes) < 61:
        return None
    ret = closes.pct_change().dropna() * 100
    if len(ret) < 60:
        return None

    def _misura(a, b):
        """beta, R2 e il PAVIMENTO DEL RUMORE su una coppia di serie gia' allineate."""
        var = float(b.var())
        if not var:
            return None
        corr = float(a.corr(b))
        soglia = r2_rumore(len(a))
        r2 = corr * corr
        return {"beta": round(float(a.cov(b) / var), 2), "r2": round(r2, 3),
                "corr": round(corr, 2), "campione": int(len(a)),
                "da": str(a.index[0].date()), "a": str(a.index[-1].date()),
                "r2_soglia": round(soglia, 3) if soglia is not None else None,
                "acceso": bool(soglia is not None and r2 >= soglia)}

    fuori = {}
    for nome, (sym, canale, s) in serie_bench.items():
        if s is None or len(s) < 60:
            continue
        rb = s.pct_change().dropna() * 100
        # v561: normalizza tz prima dell'align (canali macro Yahoo tz-aware, prezzi
        # Twelve Data/Tiingo tz-naive): la chiave e' la data di seduta.
        if getattr(ret.index, "tz", None) is not None:
            ret = ret.copy(); ret.index = ret.index.tz_localize(None)
        if getattr(rb.index, "tz", None) is not None:
            rb = rb.copy(); rb.index = rb.index.tz_localize(None)
        a, b = ret.align(rb, join="inner")     # finestra COMUNE per date, mai per posizione
        if len(a) < 60:
            continue
        lungo = _misura(a, b)
        if lungo is None:
            continue
        # ═══ v401 — DUE FINESTRE, PERCHE' UNA MEDIA SU UN ANNO SPEGNE UN CANALE APPENA ACCESO.
        # Misurato leggendo il pacchetto CRWV come il modello che lo riceve: il canale TASSI
        # usciva con R2 0,00 su 251 sedute e "nessuna relazione misurabile", mentre il titolo
        # perdeva il 7% nella seduta in cui il decennale toccava il 4,7% e la stampa lo chiamava
        # "the most leveraged AI landlord". Due analisti su due hanno dovuto scrivere che
        # andavano CONTRO la misura. Quando succede, la finestra e' sbagliata, non il lettore:
        # una sensibilita' RECENTE e CONDIZIONALE non si vede in dodici mesi di media.
        # ⚠ La finestra corta NON sostituisce quella lunga e non e' un beta piu' vero: serve a
        # vedere se un canale si e' ACCESO o SPENTO. Si pubblica solo quando c'e' abbastanza
        # storia in piu' da renderla un'altra misura (>= 90 osservazioni): con 60 sarebbe la
        # stessa finestra stampata due volte.
        breve = None
        if len(a) >= 90:
            ab, bb = a.iloc[-_FINESTRA_BREVE:], b.iloc[-_FINESTRA_BREVE:]
            breve = _misura(ab, bb)
        # ═══ v403 — LA CO-MOVIMENTAZIONE NON E' LA SENSIBILITA' AGLI EVENTI ══════════════════
        # Le due finestre della v401 hanno risposto, e hanno risposto NO: sul canale tassi di
        # CRWV il beta e' salito da +0,18 a +1,35 fra l'anno e il trimestre, ma l'R2 e' rimasto
        # sotto il pavimento del rumore. La lettura giusta e' che il 01/09 e' stato un EVENTO,
        # non un regime — e una regressione lineare sui rendimenti giornalieri e' CIECA per
        # costruzione a una relazione di coda: una giornata violenta non produce R2 su sessanta
        # sedute. Qui si guarda alla domanda che il libro pone davvero: "quando questo canale si
        # muove FORTE, quanto si muove il titolo, e quanto di quel movimento e' spiegato".
        # ⚠⚠ SELEZIONARE SUL REGRESSORE NON DISTORCE IL BETA — si sceglie sulla |x|, non sulla y,
        # ed e' l'equivalente di un esperimento con piu' escursione. Ma l'R2 SI': il denominatore
        # cambia, quindi NON e' confrontabile con quello delle altre due finestre e chi lo stampa
        # deve dirlo. E' la regola dei denominatori non dichiarati, applicata a una misura nostra.
        # ⚠ Il quinto delle sedute (non il decimo) perche' su ~251 osservazioni il decile ne
        # lascia ~25, cioe' df 23: sotto la soglia in cui r2_rumore restituisce un pavimento
        # affidabile, e un pavimento inventato sarebbe peggio del silenzio.
        evento = None
        soglia_mov = float(b.abs().quantile(1 - _QUOTA_EVENTO))
        forti = b.abs() >= soglia_mov
        if int(forti.sum()) >= 32:
            evento = _misura(a[forti], b[forti])
            evento["escursione_min"] = round(soglia_mov, 2)
        fuori[nome] = {"strumento": sym, "canale": canale, **lungo, "breve": breve, "evento": evento}
    return fuori or None


# I canali si scaricano UNA VOLTA per run, non una volta per titolo: 23 titoli x 4 canali
# sarebbero 92 chiamate per un dato che e' lo stesso per tutti.
_CANALI = {}


def canali_macro():
    """Gli strumenti che rappresentano i canali di trasmissione. Sono ETF QUOTATI, non serie
    statistiche: hanno la stessa barra giornaliera dei titoli, quindi la finestra comune esiste
    per costruzione. Un canale 'tassi' preso da FRED avrebbe frequenza e calendario diversi — e
    confrontare due serie senza giorni in comune e' il difetto che v207 ha gia' pagato."""
    if _CANALI:
        return _CANALI
    for nome, sym, canale in (
        ("mercato", "QQQ", "il mercato: quanta parte del movimento e' semplicemente indice"),
        ("settore", "SOXX", "il comparto: quanto e' scommessa sul settore invece che sulla societa'"),
        ("tassi", "TLT", "i tassi a lunga (TLT sale quando il rendimento scende): il costo del capitale"),
        ("dollaro", "UUP", "il dollaro: ricavi esteri e costi in valuta"),
    ):
        _CANALI[nome] = (sym, canale, bench_close(sym, period="1y"))
    return _CANALI


def drop_void_bars(hist):
    """Barre senza Close via. Yahoo può appendere la barra ODIERNA con Close=NaN e volume
    valorizzato (visto sul campo, lug 2026: ^KS11 dopo la chiusura coreana) → il prezzo
    diventava null in dashboard e prompt, accecando la lettura leading del KOSPI richiesta
    dalla testata. Una barra senza chiusura non è una barra: il prezzo resta l'ultima
    chiusura valida (semantica documentata: "price = ULTIMA CHIUSURA REGOLARE").
    v115 — via anche le BARRE-GLITCH (protezione supporti/ATR/minimi fantasma):
    Close/Low ≤ 0, High < Low, o Low sotto il 50% del corpo (min(Open, Close)) — la firma
    del bad tick: una scrollata VERA chiude vicino al minimo e NON viene toccata, un
    minimo fantasma a -70% intrabar con chiusura regolare sì. Prezzi/volumi negativi
    non esistono in borsa: qui c'è il blocco fisico a monte di tutti i calcoli."""
    if hist.empty:
        return hist
    m = hist["Close"].notna() & (hist["Close"] > 0)
    if all(c in hist.columns for c in ("Open", "High", "Low")):
        body_min = hist[["Open", "Close"]].min(axis=1)
        m &= hist["Low"].notna() & (hist["Low"] > 0) & (hist["High"] >= hist["Low"]) \
             & (hist["Low"] >= body_min * 0.5)
    return hist[m]


# Strumenti che CONTRATTANO quando Wall Street dorme: la loro ultima candela GIORNALIERA è
# stantia mentre il mercato è vivo (v125). Per questi il prezzo mostrato = ULTIMO SCAMBIO LIVE
# (fast_info.last_price), non la chiusura: KOSPI in crollo asiatico, BTC 24/7, futures 24/5.
LIVE_FOREIGN_INDICES = {"^KS11", "^KS200", "^N225", "^HSI", "^HSCE", "^TWII", "^STOXX50E",
                        "^FTSE", "^GDAXI", "^FCHI", "^AXJO", "^BSESN", "000001.SS"}
def is_live_market(ticker):
    """True per cripto (-USD), futures (=F) e indici esteri che scambiano fuori dall'orario USA."""
    tk = (ticker or "").upper()
    return tk.endswith("-USD") or tk.endswith("=F") or tk in LIVE_FOREIGN_INDICES


def live_last_price(t):
    """Ultimo prezzo di scambio LIVE via fast_info (real-time, non l'ultima candela chiusa).
    None se non disponibile/degenere — il chiamante ricade sulla chiusura."""
    try:
        lp = float(t.fast_info.last_price)
        return lp if _finite_pos(lp) else None
    except Exception:  # noqa: BLE001
        return None


def buyback_yield_frac(repurchase, issuance, mcap):
    """Buyback yield NETTO delle emissioni = (riacquisti − emissioni) / market cap, frazione.
    Nel cashflow yfinance 'Repurchase Of Capital Stock' è NEGATIVO (uscita di cassa) e
    l'issuance è positiva (entrata): net = (−repurchase − issuance). Metrica discriminante
    growth: >0 restituisce capitale riducendo le azioni, <0 DILUISCE (tipico SBC-heavy).
    Cap plausibilità ±25% (oltre = unità sporche → None). None se mcap assente."""
    if not mcap or mcap <= 0:
        return None
    rep = -float(repurchase) if repurchase is not None else 0.0    # riacquisti come positivo
    iss = float(issuance) if issuance is not None else 0.0
    if repurchase is None and issuance is None:
        return None
    y = (rep - iss) / float(mcap)
    return round(y, 4) if abs(y) <= 0.25 else None


def _live_is_informative(lp, last_close):
    """FIX FALSO-LIVE (v137, visto sul KOSPI): a mercato ESTERO CHIUSO fast_info resta congelato
    sull'ultimo scambio = la chiusura stessa. Attivare l'override in quel caso non aggiunge
    informazione ma ARRETRA il riferimento (prev = chiusura precedente) → il prompt mostrava
    la variazione della seduta GIÀ CHIUSA con l'etichetta [LIVE], come fosse in corso adesso
    (KOSPI -6,37% ripetuto identico su 3 run serali). Live "informativo" = scambio DIVERSO
    dalla chiusura più recente; identico → si resta sulla candela con [chiusura del DD/MM]."""
    return lp is not None and last_close and abs(lp / last_close - 1) >= 1e-6


# ═══ v367 — CREDITO E FLUSSO FUORI MERCATO ═══════════════════════════════════════════════
# Il CEO ha chiesto i CDS sul debito che le societa' accendono per investire, e i movimenti nei
# dark pool. Verificato con le fonti in mano, non a opinione:
#   · CDS single-name: Markit/ICE, A PAGAMENTO. TRACE (obbligazioni societarie) risponde 401
#     senza credenziali. Non c'e' modo gratuito di avere uno spread CDS, e inventarne un proxy
#     travestito da quotazione sarebbe peggio di non averlo.
#     Quello che si puo' avere sono i FATTI CHE IL CDS PREZZA, e sono tutti in bilancio.
#     ⚠ SUPERATO IN PARTE DALLA v497: ICE Clear Credit pubblica GRATIS il prezzo di fine giornata
#     dei CDS a 5 anni compensati (aggiorna_cds). A pagamento restano lo storico e l'insieme
#     completo Markit; i fatti di bilancio restano, accanto allo spread e non al suo posto.
#   · Dark pool: FINRA pubblica ATS e OTC non-ATS per simbolo, settimanali, GRATIS e senza
#     autenticazione. Piu' il volume short giornaliero, sempre gratis.

_SHORT_CACHE = {}          # {data: {ticker: (short, totale)}} — scaricato una volta per run


def _finra_short_giorno(giorno):
    """Volume short di TUTTI i titoli per una giornata. Il file FINRA e' unico per data:
    scaricarlo una volta e filtrarlo costa una richiesta invece di una per titolo."""
    if giorno in _SHORT_CACHE:
        return _SHORT_CACHE[giorno]
    url = f"https://cdn.finra.org/equity/regsho/daily/CNMSshvol{giorno}.txt"
    fuori = {}
    try:
        r = requests.get(url, timeout=20)
        if r.status_code == 200 and "Symbol" in r.text[:200]:
            for riga in r.text.splitlines()[1:]:
                p = riga.split("|")
                if len(p) < 5:
                    continue
                try:
                    fuori[p[1]] = (float(p[2]), float(p[4]))
                except ValueError:
                    continue
    except Exception:
        pass
    _SHORT_CACHE[giorno] = fuori
    return fuori


def short_volume(ticker, giorni=8):
    """Quota di volume venduta allo scoperto negli ultimi giorni di contrattazione.
    ⚠ NON e' lo short interest: quello e' la posizione aperta, questo e' il FLUSSO di una
    giornata, e comprende il market making. Una quota alta non vuol dire "molti ribassisti"."""
    oggi = datetime.now(timezone.utc).date()
    serie = []
    for d in range(1, giorni + 3):
        g = oggi - timedelta(days=d)
        if g.weekday() >= 5:
            continue
        dati = _finra_short_giorno(g.strftime("%Y%m%d")).get(ticker)
        if dati and dati[1] > 0:
            serie.append({"d": g.isoformat(), "pct": round(dati[0] / dati[1] * 100, 1)})
        if len(serie) >= giorni:
            break
    if not serie:
        return None
    serie.reverse()
    return {"serie": serie, "ultimo_pct": serie[-1]["pct"],
            "media_pct": round(sum(x["pct"] for x in serie) / len(serie), 1)}


def fuori_mercato(ticker, settimane=6):
    """Azioni scambiate FUORI dai mercati regolamentati, da FINRA, per settimana.
    ⚠⚠ DUE COSE DIVERSE, e confonderle e' l'errore classico su questo dato:
      · ATS = i dark pool veri (sedi alternative registrate);
      · OTC non-ATS = internalizzatori e wholesaler, cioe' dove finisce gran parte del flusso
        AL DETTAGLIO. Una quota alta qui NON e' accumulazione istituzionale: spesso e' il
        contrario. Vanno tenute separate, e il pacchetto lo dice."""
    fine = datetime.now(timezone.utc).date()
    inizio = fine - timedelta(weeks=settimane + 4)   # la pubblicazione ha ~3 settimane di ritardo
    corpo = {"limit": 400,
             "compareFilters": [{"fieldName": "issueSymbolIdentifier", "fieldValue": ticker, "compareType": "equal"}],
             "dateRangeFilters": [{"fieldName": "weekStartDate",
                                   "startDate": inizio.isoformat(), "endDate": fine.isoformat()}]}
    try:
        r = requests.post("https://api.finra.org/data/group/otcMarket/name/weeklySummary",
                          json=corpo, timeout=25)
        if r.status_code != 200 or not r.text.strip():
            return None
        righe = list(csv.DictReader(io.StringIO(r.text)))
    except Exception:
        return None
    # i totali per simbolo sono le righe _SMBL; le _SMBL_FIRM sono lo stesso totale spezzato per sede
    agg = {}
    for x in righe:
        tipo = x.get("summaryTypeCode") or ""
        if not tipo.endswith("_SMBL"):
            continue
        sett = x.get("weekStartDate")
        try:
            q = float(x.get("totalWeeklyShareQuantity") or 0)
        except ValueError:
            continue
        d = agg.setdefault(sett, {"ats": 0.0, "otc": 0.0})
        if tipo.startswith("ATS"):
            d["ats"] += q
        elif tipo.startswith("OTC"):
            d["otc"] += q
    if not agg:
        return None
    sett = sorted(agg)[-settimane:]
    fuori = []
    for w in sett:
        ats, otc = round(agg[w]["ats"]), round(agg[w]["otc"])
        riga = {"w": w, "ats": ats, "otc": otc}
        if (ats > 0) != (otc > 0):
            riga["incompleta"] = True     # una delle due meta' non e' stata pubblicata
        fuori.append(riga)
    piene = [x for x in fuori if not x.get("incompleta")]
    return {"settimane": fuori, "ultima": (piene[-1]["w"] if piene else sett[-1]),
            "incomplete": sum(1 for x in fuori if x.get("incompleta"))}


def credito(t, comb=None):
    """⚠⚠ AL POSTO DEL CDS, I FATTI CHE IL CDS PREZZA.
    Su CoreWeave questi numeri dicono piu' di qualunque spread: oneri finanziari per trimestre
    267 -> 311 -> 388 -> 536 milioni, cioe' RADDOPPIATI in un anno e 1,5 miliardi su dodici mesi,
    contro un EBIT di -101 milioni. La gestione operativa non copre NESSUNA parte degli interessi,
    e il costo del debito accelera mentre il debito serve a costruire.
    Nessun modello: sono righe di conto economico e di stato patrimoniale."""
    out = {}
    try:
        inc = t.quarterly_income_stmt
    except Exception:
        inc = None
    try:
        bs = t.quarterly_balance_sheet
    except Exception:
        bs = None
    oneri, n_on, data_on = _somma_trimestri(inc, "Interest Expense")
    ebit, n_eb, data_eb = _somma_trimestri(inc, "EBIT")
    if ebit is None:
        ebit, n_eb, data_eb = _somma_trimestri(inc, "Operating Income")
    if oneri is None and ebit is None:
        return None
    out["oneri_ttm"] = oneri
    out["ebit_ttm"] = ebit
    out["trimestri"] = min(n_on, n_eb) if (n_on and n_eb) else (n_on or n_eb)
    # ⚠ v510 — LA DATA DEL CONTO E' QUELLA DELL'EBIT, e non manca quando mancano gli oneri: prima veniva dagli oneri,
    #   e cinque societa' senza la voce (PLTR, OKLO, AAPL, ASML, NKE) uscivano «conto al None» anche nella base di
    #   Altman. Gli oneri portano la loro data quando e' un'altra, e allora il rapporto fra i due non si fa: mescolerebbe
    #   due periodi (v207)
    out["conto_al"] = data_eb or data_on
    if data_on and data_on != out["conto_al"]:
        out["oneri_al"] = data_on
    if oneri and oneri > 0 and ebit is not None and data_on == data_eb:
        out["copertura"] = round(ebit / oneri, 2)     # <1 = non copre, <0 = non copre nulla
    # il VERSO degli oneri: un costo del debito che accelera e' un fatto diverso dal suo livello
    if inc is not None and getattr(inc, "empty", True) is False and "Interest Expense" in inc.index:
        try:
            s = inc.loc["Interest Expense"].dropna()
            if len(s) >= 4:
                rec, vec = float(s.iloc[0]), float(s.iloc[3])
                # ⚠ v510 — UN ULTIMO TRIMESTRE A ZERO NON E' UN COSTO SPARITO. MU il 24/10/2026: 124 → 74 → 32 → 0
                #   milioni, e la riga stampava «oneri -100,0% in 4 trimestri» accanto a «costo n.d.: l'ultimo
                #   trimestre della fonte non riporta oneri finanziari (non vuol dire zero)». Due affermazioni
                #   opposte sullo stesso dato: la variazione non si calcola, e lo zero lo dichiara la riga del costo, che
                #   lo legge da oneri_trim (v205) — un solo posto, nessun campo in piu' che nessuno leggerebbe (v390)
                if rec != 0 and vec > 0:
                    out["oneri_var_4trim_pct"] = round((rec / vec - 1) * 100, 1)
                out["oneri_trim"] = [round(float(x)) for x in s.iloc[:4]][::-1]
        except Exception:
            pass
    corr, d_corr = _riga_bilancio(bs, "Current Debt")
    lungo, d_lungo = _riga_bilancio(bs, "Long Term Debt")
    if corr is not None:
        out["debito_corrente"] = corr
    if lungo is not None:
        out["debito_lungo"] = lungo
    # v566 — EBITDA accanto a EBIT, mai al suo posto. v567 (review Gemini Enterprise
    # verificata): trimestri ALLINEATI sulle colonne EBITDA (ricavi/oneri sulle stesse
    # colonne, non somme indipendenti: i fiscali non solari MU/NVDA/MRVL/ORCL perdevano
    # il margine), margine >100% o <-200% = n.s. dichiarato (poste non operative /
    # ricavi pre-scala: MSTR, ANT, RGTI), leva solo su 4 trimestri, debito netto UNICO
    # da combustione() (Total Debt - liquidita'), mai ricalcolato qui.
    def _allineata(voce_rif, voce):
        if inc is None or getattr(inc, "empty", True) or voce_rif not in inc.index or voce not in inc.index:
            return None
        try:
            rif = inc.loc[voce_rif].dropna().iloc[:4]
            alt = inc.loc[voce].reindex(rif.index)
        except Exception:
            return None
        if len(rif) == 0 or alt.isna().any():
            return None
        return float(alt.sum())
    ebitda, n_ebitda, data_ebitda = _somma_trimestri(inc, "EBITDA")
    fonte_ebitda = "EBITDA"
    if ebitda is None:
        ebitda, n_ebitda, data_ebitda = _somma_trimestri(inc, "Normalized EBITDA")
        fonte_ebitda = "Normalized EBITDA"
    if ebitda is not None:
        out["ebitda_ttm"] = ebitda
        out["ebitda_fonte"] = fonte_ebitda
        out["ebitda_trimestri"] = n_ebitda
        # v571: ebitda_al SEMPRE esposto (non solo se diverso da conto_al):
        # chi marca EV/EBITDA in UI deve poter confrontare le date senza
        # inferirle dall'assenza del campo.
        if data_ebitda:
            out["ebitda_al"] = data_ebitda
        ricavi = _allineata(fonte_ebitda, "Total Revenue")
        if ricavi and ricavi > 0:
            out["ricavi_ttm"] = ricavi
            marg = round(ebitda / ricavi * 100, 1)
            if marg > 100 or marg < -200:
                out["margine_ebitda_ns"] = "poste non operative o ricavi pre-scala: margine non significativo"
            else:
                out["margine_ebitda_pct"] = marg
        oneri_all = _allineata(fonte_ebitda, "Interest Expense")
        if oneri_all and oneri_all > 0:
            out["copertura_ebitda"] = round(ebitda / oneri_all, 2)
        debito_netto = (comb or {}).get("debito_netto")
        # v571: la data del BILANCIO da cui viene il debito netto, esposta
        # sempre: da combustione() (bilancio_al) o dalle righe bs lette qui.
        bilancio_al = (comb or {}).get("bilancio_al") if debito_netto is not None else None
        if debito_netto is not None and not bilancio_al:
            # combustione senza data dichiarata: la data si legge dalle righe
            # di bilancio qui (stessa fonte), mai inventata.
            bilancio_al = (_riga_bilancio(bs, "Total Debt")[1]
                           or _riga_bilancio(bs, "Cash And Cash Equivalents")[1]
                           or d_corr or d_lungo)
        if debito_netto is None:
            tot, d_tot = _riga_bilancio(bs, "Total Debt")
            cassa, d_cassa = _riga_bilancio(bs, "Cash And Cash Equivalents")
            aggregato, d_agg = _riga_bilancio(bs, "Cash Cash Equivalents And Short Term Investments")
            breve, d_breve = _riga_bilancio(bs, "Other Short Term Investments")
            bilancio_al = d_tot or d_agg or d_cassa or d_corr or d_lungo or d_breve
            if aggregato is not None and (cassa is None or aggregato >= cassa):
                liq = aggregato
            elif cassa is not None or breve is not None:
                liq = (cassa or 0) + (breve or 0)
            else:
                liq = None
            debito_lordo = tot if tot is not None else (
                (corr or 0) + (lungo or 0) if (corr is not None or lungo is not None) else None)
            if debito_lordo is not None and liq is not None:
                debito_netto = debito_lordo - liq
        if bilancio_al:
            out["bilancio_al"] = bilancio_al
        if debito_netto is not None:
            out["debito_netto"] = debito_netto
            # leva solo su TTM pieno, EBITDA positivo E bilancio allo stesso
            # periodo dell'ultimo trimestre EBITDA (v571): un debito netto di
            # un trimestre diverso diviso per l'EBITDA TTM mescola due
            # istanti (emissione/rimborso fra le due date falsano la leva in
            # silenzio). Tolleranza 7 giorni (v572): i fiscali 52/53
            # settimane chiudono il venerdi' vicino a fine mese (WDC periodo
            # SEC 2026-10-02 vs conto normalizzato 2026-09-30, 2 giorni) —
            # stesso trimestre, non un periodo diverso. Oltre 7 giorni o
            # date ignote -> rapporto ASSENTE, date esposte sopra.
            _stesso_periodo = False
            if bilancio_al and data_ebitda:
                try:
                    _stesso_periodo = abs((datetime.strptime(str(bilancio_al)[:10], "%Y-%m-%d")
                                           - datetime.strptime(str(data_ebitda)[:10], "%Y-%m-%d")).days) <= 7
                except (TypeError, ValueError):
                    _stesso_periodo = bilancio_al == data_ebitda
            if ebitda > 0 and n_ebitda == 4 and _stesso_periodo:
                out["debito_netto_ebitda"] = round(debito_netto / ebitda, 2)
    return {k: v for k, v in out.items() if v is not None}


def _riga_bilancio(df, *voci):
    """Prima voce presente nel DataFrame, colonna piu' recente. None se manca o e' NaN."""
    if df is None or getattr(df, "empty", True):
        return None, None
    for v in voci:
        if v in df.index:
            try:
                x = df.loc[v].iloc[0]
            except Exception:
                continue
            if x is None or x != x:      # NaN
                continue
            return float(x), str(df.columns[0])[:10]
    return None, None


def _somma_trimestri(df, voce, n=4):
    """Somma degli ultimi n trimestri di una voce. Torna anche QUANTI ne ha davvero sommati:
    un TTM costruito su tre trimestri non e' un TTM, e chi legge deve saperlo."""
    if df is None or getattr(df, "empty", True) or voce not in df.index:
        return None, 0, None
    try:
        serie = df.loc[voce].dropna()
    except Exception:
        return None, 0, None
    if len(serie) == 0:
        return None, 0, None
    usati = serie.iloc[:n]
    # ⚠ v510 — la data e' quella del trimestre piu' recente DAVVERO sommato, non della prima colonna del DataFrame:
    #   quella puo' essere vuota (MU il 24/10/2026: colonna al 31/08 tutta vuota, «conto al 2026-08-31» su quattro
    #   trimestri che finivano il 31/05). E' la regola che _somma_quattro (v504) applicava gia', ora per tutti.
    d = _data_colonna(usati.index[0])
    return float(usati.sum()), len(usati), (d.isoformat() if d else None)




# ═══ v501 — IL DEBITO DAI BILANCI DEPOSITATI (SEC EDGAR, XBRL) ═════════════════════════════════════════════════════
# Richiesta del CEO del 18/10/2026: per ogni societa' «il debito totale in essere, il costo effettivo del debito (tassi
# delle cedole contrattuali), le scadenze principali a breve termine e l'eventuale uso di derivati per coprirsi dal
# rischio tassi», dai 10-Q e 10-K. Debito totale, quota corrente e oneri li porta gia' yfinance (combustione, credito);
# qui si leggono dai fatti XBRL DEPOSITATI le voci che yfinance non ha: le scadenze del capitale anno per anno, il
# tasso dichiarato (una media ponderata del debito, o in mancanza il tasso effettivo di UNO strumento: la voce si
# pubblica accanto al valore e la resa la nomina, credito.riga_tasso), il valore di mercato del debito contro il suo
# valore di carico, le linee di credito non utilizzate, la carta commerciale, i derivati sui tassi.
# ⚠ companyfacts porta solo i fatti NON dimensionali: una voce dichiarata per strumento (una cedola per obbligazione, i
#   nozionali degli swap per tipo) qui non si vede, e la sua assenza NON dice che la societa' non ce l'ha (v406).
# ⚠ Un companyfacts pesa qualche megabyte (Oracle 4 MB): si legge SOLO quando la societa' ha depositato un 10-Q o un
#   10-K nuovo, e al massimo XBRL_PER_RUN per run; il resto aspetta il run dopo, dichiarato. La cache sta nel repo
#   (data/debito_sec.json) come lo storico dei CDS: chi entra in watchlist la trova al giro dopo.
# ⚠ Gli emittenti esteri (20-F, 6-K) non depositano 10-Q/10-K e usano un'altra tassonomia (IFRS): dichiarati, non letti.
DEBITO_SEC = ROOT / "data" / "debito_sec.json"
XBRL_PER_RUN = 15  # v580: 11 posizioni USA + margine watchlist
XBRL_FORME = ("10-K", "10-Q", "10-K/A", "10-Q/A")
# ⚠⚠ v502 — UNA VOCE CONTA SOLO SE LA SOCIETA' L'HA DICHIARATA NELL'ULTIMO ANNO DI BILANCI. Il primo run della v501 ha
#   pubblicato il valore di mercato del debito di SMCI al 30/06/2013, il tasso di NVDA da un 10-K del 2018, le linee di
#   credito di AMD del 2016: per una voce che la societa' ha smesso di dichiarare in forma non dimensionale, «il fatto
#   piu' recente» e' un fatto vecchio di anni, e letto accanto al 10-Q di agosto si legge come lo stato di oggi. Ora ogni
#   voce deve essere depositata nei XBRL_FRESCO_GIORNI prima dell'ultimo 10-Q/10-K della societa' — la stessa finestra
#   dei derivati, che la usavano gia' (un anno di depositi comprende l'ultimo 10-K, dove vivono le scadenze per anno) —
#   e quella ferma a prima si DICHIARA con la data del suo ultimo deposito (v396, v406), non si pubblica.
XBRL_FRESCO_GIORNI = 400
# la cache di una versione precedente si rilegge: e' stata calcolata senza la regola qui sopra
XBRL_VERSIONE = 580  # v580: fondamentali TTM XBRL in cache, rilettura forzata
XBRL_SCADENZE = (
    ("entro_12_mesi", "LongTermDebtMaturitiesRepaymentsOfPrincipalInNextTwelveMonths"),
    ("resto_esercizio", "LongTermDebtMaturitiesRepaymentsOfPrincipalRemainderOfFiscalYear"),
    ("anno_2", "LongTermDebtMaturitiesRepaymentsOfPrincipalInYearTwo"),
    ("anno_3", "LongTermDebtMaturitiesRepaymentsOfPrincipalInYearThree"),
    ("anno_4", "LongTermDebtMaturitiesRepaymentsOfPrincipalInYearFour"),
    ("anno_5", "LongTermDebtMaturitiesRepaymentsOfPrincipalInYearFive"),
    ("oltre_5", "LongTermDebtMaturitiesRepaymentsOfPrincipalAfterYearFive"),
)
XBRL_TASSO = ("LongTermDebtWeightedAverageInterestRate", "DebtWeightedAverageInterestRate",
              "DebtInstrumentInterestRateEffectivePercentage")
# il valore di mercato del debito si confronta SOLO col carico della stessa voce e della stessa data (v207)
XBRL_EQUO = (("LongTermDebtFairValue", ("LongTermDebt", "DebtInstrumentCarryingAmount")),
             ("DebtInstrumentFairValue", ("DebtInstrumentCarryingAmount", "LongTermDebt")))
XBRL_DERIVATI = re.compile(r"InterestRate.*(Derivative|Swap|Hedg)|(Derivative|Swap|Hedg).*InterestRate")


def _elem(rec, chiave, i):
    v = (rec or {}).get(chiave) or []
    return v[i] if i < len(v) else None


def ultimo_bilancio_sec(sub):
    """Il 10-Q o 10-K piu' recente nella pagina 'recent' di EDGAR: {forma, data, accn, periodo}, o None per chi non
    li deposita (gli emittenti esteri: 20-F e 6-K)."""
    rec = ((sub or {}).get("filings") or {}).get("recent") or {}
    for i, f in enumerate(rec.get("form") or []):
        if f in XBRL_FORME:
            return {"forma": f, "data": _elem(rec, "filingDate", i), "accn": _elem(rec, "accessionNumber", i),
                    "periodo": _elem(rec, "reportDate", i)}
    return None


def _fatti_xbrl(facts, tag, unita=None):
    """[(fatto, unita')] della voce us-gaap nei 10-Q/10-K: le altre forme (8-K, registrazioni) non sono bilanci."""
    t = (((facts or {}).get("facts") or {}).get("us-gaap") or {}).get(tag) or {}
    out = []
    for u, lista in (t.get("units") or {}).items():
        if unita is not None and u != unita:
            continue
        for f in lista or []:
            if f.get("form") in XBRL_FORME and f.get("end") and f.get("val") is not None:
                out.append((f, u))
    return out


def _piu_recente(fatti):
    return max(fatti, key=lambda x: (str(x[0].get("end")), str(x[0].get("filed")))) if fatti else None


def _freschi(fatti, soglia):
    """I fatti depositati dalla soglia in poi (v502): una voce ferma a bilanci vecchi non descrive il debito di oggi."""
    return [x for x in fatti if soglia is None or str(x[0].get("filed")) >= soglia]


def _deposito_vecchio(fatti):
    return max((str(x[0].get("filed")) for x in fatti), default=None)


def _importi(facts, tag):
    """I fatti in valuta: in dollari se ci sono, altrimenti nell'unica valuta dichiarata (con la valuta accanto)."""
    tutti = [x for x in _fatti_xbrl(facts, tag) if x[1] != "pure" and "/" not in x[1]]
    usd = [x for x in tutti if x[1] == "USD"]
    return usd or tutti


def ttm_xbrl(facts, tag, unita=None):
    """TTM di una voce di FLUSSO dai fatti XBRL companyfacts, funzione PURA.

    Formula: esercizio 10-K + YTD corrente (10-Q, dall'inizio del nuovo
    esercizio) - YTD dello stesso periodo dell'esercizio precedente.
    Valuta del codice esistente: debito_xbrl/_fatti_xbrl leggono solo voci
    istantanee del debito (scadenze, tasso, equo) e ignorano `start`, quindi
    NON possono dare un TTM; questa funzione e' il pezzo mancante, ma non e'
    ancora collegata a debito_sec ne' a nessun campo pubblicato: finche' un
    consumatore non la valida su un companyfacts reale, nessun numero TTM
    XBRL esce nel payload (dichiarato, non silenzioso).

    Validazione (se una manca ritorna None, mai un TTM approssimato):
    - solo fatti di durata (start+end) in 10-K/10-Q e loro /A; le voci
      istantanee (debito) e i trimestri singoli non sono YTD e restano fuori;
    - unita' unica: quella chiesta, o USD se presente, o l'unica dichiarata;
      piu' unita' senza USD = ambiguo -> None;
    - stesso periodo depositato piu' volte (comparativi, /A): vale il deposito
      piu' recente; valori in conflitto a parita' di data di deposito -> None;
    - esercizio annuale di 300-400 giorni (52/53 settimane incluse; un
      esercizio corto da cambio di calendario non e' una base TTM);
    - YTD corrente che parte entro 10 giorni dalla fine dell'esercizio e dura
      60-300 giorni; YTD precedente che parte entro 10 giorni dall'inizio
      dell'esercizio, con durata entro 14 giorni da quella corrente.
    Mai stantio (audit Antigravity): la base e' SOLO l'esercizio piu' recente
    (ann_max) e l'YTD deve finire dopo ann_max; una terna piu' vecchia non
    vince mai su un 10-K successivo. E se il periodo piu' recente depositato
    e' un 10-Q standalone (trimestre singolo) senza un YTD che finisca alla
    stessa data, il TTM a quella data non e' calcolabile -> None, non il TTM
    del trimestre prima presentato come corrente. Un trimestre singolo che
    finisce alla stessa data dell'YTD (il Q3 nel 10-Q Q3) non blocca nulla.
    Se l'ultimo fatto e' l'esercizio annuale e non c'e' YTD successivo, il TTM
    e' l'esercizio stesso, dichiarato nel metodo.
    Ritorna {valore, unita, al, metodo, componenti:{annuale, ytd, ytd_precedente}}
    con periodo/forma/deposito di ogni componente, per l'audit."""
    def _data(v):
        try:
            return datetime.fromisoformat(str(v)[:10]).date()
        except Exception:  # noqa: BLE001
            return None

    grezzi = []
    for f, u in _fatti_xbrl(facts, tag, unita):
        ini, fin = _data(f.get("start")), _data(f.get("end"))
        if isinstance(f.get("val"), bool):   # True non e' un importo di 1
            continue
        try:
            val = float(f["val"])
        except (TypeError, ValueError, KeyError):
            continue
        if ini is None or fin is None or fin <= ini or not math.isfinite(val):
            continue
        grezzi.append({"start": ini, "end": fin, "val": val, "unita": u,
                       "form": f.get("form"), "filed": str(f.get("filed") or "")})
    if not grezzi:
        return None
    unita_viste = {g["unita"] for g in grezzi}
    if unita is None:
        if "USD" in unita_viste:
            unita = "USD"
        elif len(unita_viste) == 1:
            unita = next(iter(unita_viste))
        else:
            return None
    # dedup per periodo: comparativi e rettifiche (/A) ridepositano lo stesso
    # periodo; vale l'ultimo deposito, un conflitto coevo non si arbitra.
    per_periodo = {}
    for g in grezzi:
        if g["unita"] != unita:
            continue
        k = (g["start"], g["end"])
        prec = per_periodo.get(k)
        if prec is None or g["filed"] > prec["filed"]:
            per_periodo[k] = g
        elif g["filed"] == prec["filed"] and g["val"] != prec["val"]:
            return None
    voci = sorted(per_periodo.values(), key=lambda g: (g["end"], g["start"]))
    annuali = [g for g in voci if str(g["form"]).startswith("10-K")
               and 300 <= (g["end"] - g["start"]).days <= 400]
    if not annuali:
        return None

    def _comp(g):
        return {"da": g["start"].isoformat(), "a": g["end"].isoformat(),
                "valore": g["val"], "forma": g["form"], "depositato": g["filed"] or None}

    # Mai stantio: base = ann_max (l'esercizio piu' recente) e basta. Prima il
    # loop provava ogni YTD contro ogni annuale: con un 10-K 2026 gia'
    # depositato restituiva la terna al Q3 2026 su base 2025, e con un 10-Q
    # standalone piu' recente dell'YTD restituiva il TTM del trimestre prima.
    ann = max(annuali, key=lambda g: g["end"])
    ultimo_end = max(g["end"] for g in voci)
    # YTD valido solo se finisce DOPO ann_max e alla data del periodo piu'
    # recente depositato: se l'ultimo periodo e' uno standalone senza YTD
    # alla stessa data, qui non entra nessun candidato e si ritorna None.
    ytd_candidati = [g for g in voci if str(g["form"]).startswith("10-Q")
                     and 60 <= (g["end"] - g["start"]).days <= 300
                     and g["end"] > ann["end"] and g["end"] == ultimo_end
                     and 0 <= (g["start"] - ann["end"]).days <= 10]
    for ytd in ytd_candidati:
        durata_ytd = (ytd["end"] - ytd["start"]).days
        prev = [g for g in voci
                if abs((g["start"] - ann["start"]).days) <= 10
                and abs((g["end"] - g["start"]).days - durata_ytd) <= 14
                and g["end"] < ann["end"]]
        if len(prev) != 1:
            continue
        return {"valore": ann["val"] + ytd["val"] - prev[0]["val"],
                "unita": unita, "al": ytd["end"].isoformat(),
                "metodo": "10-K annuale + YTD corrente - YTD esercizio precedente (companyfacts)",
                "componenti": {"annuale": _comp(ann), "ytd": _comp(ytd),
                               "ytd_precedente": _comp(prev[0])}}
    # nessun periodo successivo all'ultimo esercizio: il TTM e' l'esercizio chiuso
    if not any(g["end"] > ann["end"] for g in voci):
        return {"valore": ann["val"], "unita": unita, "al": ann["end"].isoformat(),
                "metodo": "10-K annuale (nessun YTD successivo depositato)",
                "componenti": {"annuale": _comp(ann), "ytd": None, "ytd_precedente": None}}
    return None


XBRL_FONDAMENTALI = (
    ("ricavi", ("RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues",
                "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet")),
    ("ebit", ("OperatingIncomeLoss",)),
    ("oneri", ("InterestExpenseNonoperating", "InterestExpense", "InterestExpenseDebt")),
    ("ocf", ("NetCashProvidedByUsedInOperatingActivities",)),
    ("capex", ("PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets")),
    ("ammortamenti", ("DepreciationDepletionAndAmortization", "DepreciationAmortizationAndAccretionNet",
                      "Depreciation")),
)


def fondamentali_xbrl(facts):
    """v580: fondamentali TTM dai fatti XBRL depositati (companyfacts), per voce.

    Ogni voce usa ttm_xbrl (10-K + YTD - YTD precedente, mai stantio, solo
    10-K/10-Q): se non validabile la voce manca e si dichiara in `mancanti`,
    mai un numero approssimato. Tag alternativi in ordine: vince il primo
    che produce un TTM; se due tag producono TTM alla stessa data con valori
    divergenti oltre l'1% la voce e' ambigua e manca (dichiarata).
    EBITDA = EBIT + ammortamenti SOLO se entrambe le voci finiscono alla
    stessa data; margine solo con ricavi>0 alla stessa data. Unita' USD
    obbligatoria: altra valuta = non confrontabile, manca dichiarata.
    Emittenti 20-F/6-K (ANT/SKHY) non arrivano qui: senza_10q dichiarato."""
    out, mancanti = {}, []
    for chiave, tags in XBRL_FONDAMENTALI:
        candidati = []
        for tag in tags:
            t = ttm_xbrl(facts, tag, unita="USD")
            if t:
                candidati.append((tag, t))
        if not candidati:
            mancanti.append(chiave)
            continue
        # data piu' recente vince; a parita' di data valori divergenti = ambiguo
        al_max = max(t["al"] for _, t in candidati)
        recenti = [(tag, t) for tag, t in candidati if t["al"] == al_max]
        valori = [t["valore"] for _, t in recenti]
        if len(valori) > 1 and max(valori) - min(valori) > 0.01 * max(1.0, abs(max(valori))):
            mancanti.append(chiave + " (tag divergenti)")
            continue
        tag, t = recenti[0]
        out[chiave] = {"valore": t["valore"], "al": t["al"], "tag": tag,
                       "metodo": t["metodo"], "componenti": t["componenti"]}
    if "ammortamenti" not in out:
        # AMD/MRVL/ORCL (validato SEC 22/12/2026): nessun totale D&A, somma
        # di due voci alla stessa data; mai sommare se il totale esiste.
        for tags in (("OtherDepreciationAndAmortization", "AmortizationOfIntangibleAssets"),
                     ("Depreciation", "AmortizationOfIntangibleAssets")):
            parti = [ttm_xbrl(facts, t, unita="USD") for t in tags]
            if all(parti) and len({x["al"] for x in parti}) == 1:
                out["ammortamenti"] = {"valore": sum(x["valore"] for x in parti),
                                       "al": parti[0]["al"], "tag": "+".join(tags),
                                       "metodo": "somma voci D&A TTM XBRL, stessa data"}
                if "ammortamenti" in mancanti:
                    mancanti.remove("ammortamenti")
                break
    ebit, amm = out.get("ebit"), out.get("ammortamenti")
    if ebit and amm and ebit["al"] == amm["al"]:
        out["ebitda"] = {"valore": ebit["valore"] + amm["valore"], "al": ebit["al"],
                         "tag": "OperatingIncomeLoss+ammortamenti",
                         "metodo": "EBIT TTM XBRL + ammortamenti TTM XBRL, stessa data"}
        ric = out.get("ricavi")
        if ric and ric["al"] == ebit["al"] and ric["valore"] > 0:
            marg = round(out["ebitda"]["valore"] / ric["valore"] * 100, 1)
            if -200 <= marg <= 100:
                out["margine_ebitda_pct"] = marg
    elif ebit:
        mancanti.append("ebitda (ammortamenti assenti o data diversa)")
    ocf, capex = out.get("ocf"), out.get("capex")
    if ocf and capex and ocf["al"] == capex["al"]:
        out["fcf"] = {"valore": ocf["valore"] - abs(capex["valore"]), "al": ocf["al"],
                      "tag": "OCF-capex", "metodo": "OCF TTM XBRL - capex TTM XBRL, stessa data"}
    out["fonte"] = "SEC EDGAR companyfacts XBRL 10-K/10-Q, TTM=10-K+YTD-YTD precedente"
    if mancanti:
        out["mancanti"] = mancanti
    return out


def debito_xbrl(facts):
    """Le voci del debito dai fatti XBRL depositati (companyfacts). Ogni voce porta la data a cui si riferisce e il
    deposito da cui viene; una voce che la societa' non dichiara in forma non dimensionale manca, e si dice."""
    out = {}
    usg = ((facts or {}).get("facts") or {}).get("us-gaap") or {}
    # l'ultimo 10-Q/10-K della societa' e la finestra di un anno di depositi: UNA soglia per tutte le voci (v161)
    ultimo = max((str(f.get("filed")) for t in usg.values() for lista in (t.get("units") or {}).values()
                  for f in (lista or []) if f.get("form") in XBRL_FORME), default=None)
    soglia = ((datetime.fromisoformat(ultimo[:10]) - timedelta(days=XBRL_FRESCO_GIORNI)).date().isoformat()
              if ultimo else None)
    stantii = {}
    # le scadenze del capitale: tutte alla STESSA data, quella piu' recente in cui la societa' le ha dichiarate
    sc_tutte = {k: _importi(facts, tag) for k, tag in XBRL_SCADENZE}
    sc = {k: _freschi(v, soglia) for k, v in sc_tutte.items()}
    if not any(sc.values()) and any(sc_tutte.values()):
        stantii["scadenze"] = _deposito_vecchio([x for v in sc_tutte.values() for x in v])
    fine = max((str(f.get("end")) for v in sc.values() for f, _ in v), default=None)
    if fine:
        voci, dep, valuta = {}, None, None
        for k, v in sc.items():
            alla = [x for x in v if str(x[0].get("end")) == fine]
            if alla:
                f, u = max(alla, key=lambda x: str(x[0].get("filed")))
                voci[k] = float(f["val"])
                dep = dep or {"forma": f.get("form"), "depositato": f.get("filed")}
                valuta = valuta or u
        out["scadenze"] = {"al": fine, **(dep or {}), "valuta": valuta, "voci": voci}
    tassi_vecchi = []
    for tag in XBRL_TASSO:
        validi = [x for x in _fatti_xbrl(facts, tag, "pure") if 0 < float(x[0]["val"]) < 0.3]
        tassi_vecchi.extend(validi)
        x = _piu_recente(_freschi(validi, soglia))
        if x:
            out["tasso"] = {"valore_pct": round(float(x[0]["val"]) * 100, 2), "al": str(x[0]["end"]), "voce": tag,
                            "forma": x[0].get("form"), "depositato": x[0].get("filed")}
            break
    if "tasso" not in out and tassi_vecchi:
        stantii["tasso"] = _deposito_vecchio(tassi_vecchi)
    equi_vecchi, equi_freschi = [], False
    for equo, carichi in XBRL_EQUO:
        tutti = _importi(facts, equo)
        equi_vecchi.extend(tutti)
        x = _piu_recente(_freschi(tutti, soglia))
        if not x:
            continue
        equi_freschi = True     # un valore di mercato recente senza un carico della stessa data non e' una voce vecchia
        for car in carichi:
            alla = [y for y in _freschi(_importi(facts, car), soglia)
                    if str(y[0].get("end")) == str(x[0]["end"]) and y[1] == x[1]]
            if alla:
                y = max(alla, key=lambda z: str(z[0].get("filed")))
                if float(y[0]["val"]) > 0:
                    r = float(x[0]["val"]) / float(y[0]["val"])
                    v = {"al": str(x[0]["end"]), "voci": [equo, car], "forma": x[0].get("form"),
                         "depositato": x[0].get("filed")}
                    # un rapporto fuori da 0,3-1,5 e' quasi certamente un confronto fra basi diverse: non si pubblica
                    out["equo"] = ({**v, "rapporto_pct": round(r * 100, 1)} if 0.3 <= r <= 1.5
                                   else {**v, "fuori_scala": round(r, 3)})
                break
        if "equo" in out:
            break
    if "equo" not in out and equi_vecchi and not equi_freschi:
        stantii["equo"] = _deposito_vecchio(equi_vecchi)
    for chiave, tag in (("linee_disponibili", "LineOfCreditFacilityRemainingBorrowingCapacity"),
                        ("carta_commerciale", "CommercialPaper")):
        tutti = _importi(facts, tag)
        x = _piu_recente(_freschi(tutti, soglia))
        if x:
            out[chiave] = {"valore": float(x[0]["val"]), "valuta": x[1], "al": str(x[0]["end"])}
        elif tutti:
            stantii[chiave] = _deposito_vecchio(tutti)
    if stantii:
        out["stantii"] = stantii
    # i derivati sui tassi: le voci che li NOMINANO, dichiarate nell'ultimo anno di depositi (la stessa soglia)
    der = []
    if ultimo:
        for tag, t in sorted(usg.items()):
            if not XBRL_DERIVATI.search(tag):
                continue
            if any(f.get("form") in XBRL_FORME and str(f.get("filed")) >= soglia
                   for lista in (t.get("units") or {}).values() for f in (lista or [])):
                der.append(tag)
    out["derivati_tassi"] = {"voci": der[:6], "n": len(der)}
    return out


def aggiorna_debito_sec(bilanci, get=None, percorso=DEBITO_SEC, budget=XBRL_PER_RUN, priorita=(), ua=None,
                        oggi=None, pausa=0.15):
    """bilanci: {tk: (cik, ultimo_bilancio_sec)} dei nomi seguiti che depositano 10-Q/10-K. Si legge companyfacts solo
    per chi ha un deposito diverso da quello in cache, con le posizioni per prime, al massimo `budget` per run.
    Un errore lascia la voce vecchia (dichiarata) e il nome resta da leggere al run dopo."""
    get = get or requests.get
    oggi = oggi or datetime.now(timezone.utc).date().isoformat()
    try:
        cache = json.loads(Path(percorso).read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        cache = {}
    per = dict(cache.get("per_titolo") or {})
    pr = {t: i for i, t in enumerate(priorita)}
    # si rilegge chi ha un deposito nuovo E chi e' in cache da una versione precedente (v502: calcolata senza la regola
    # della freschezza, che la cache da sola non puo' correggere)
    da_leggere = [tk for tk, (_, ub) in bilanci.items()
                  if ((per.get(tk) or {}).get("deposito") or {}).get("accn") != (ub or {}).get("accn")
                  or (per.get(tk) or {}).get("versione") != XBRL_VERSIONE]
    da_leggere.sort(key=lambda tk: (pr.get(tk, len(pr)), tk in per, tk))
    letti, errori = [], {}
    for tk in da_leggere[:budget]:
        cik, ub = bilanci[tk]
        try:
            r = get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{int(cik):010d}.json", headers=ua or {}, timeout=40)
            r.raise_for_status()
            _facts = r.json()
            per[tk] = {"cik": int(cik), "deposito": ub, "letto_il": oggi, "versione": XBRL_VERSIONE,
                       **debito_xbrl(_facts), "fondamentali_ttm": fondamentali_xbrl(_facts)}
            letti.append(tk)
        except Exception as e:  # noqa: BLE001
            errori[tk] = str(e)[:120]
            if tk in per:
                per[tk] = {**per[tk], "errore_ultimo": {"il": oggi, "errore": errori[tk]}}
        if pausa:
            time.sleep(pausa)          # SEC chiede meno di 10 richieste al secondo
    if letti or errori:
        try:
            Path(percorso).write_text(json.dumps({"aggiornato": oggi, "per_titolo": per}, ensure_ascii=False,
                                                 indent=1, sort_keys=True), encoding="utf-8")
        except Exception as e:  # noqa: BLE001
            print(f"!! debito SEC: cache non scritta ({e})", file=sys.stderr)
    attesa = sorted(set(da_leggere[budget:]) | set(errori))
    return {"fonte": "SEC EDGAR, fatti XBRL dei 10-Q e 10-K (companyfacts): solo fatti non dimensionali",
            "per_titolo": {tk: per[tk] for tk in sorted(bilanci) if tk in per},
            "letti_ora": letti, "in_attesa": attesa, "errori": errori, "budget": budget, "versione": XBRL_VERSIONE,
            "fresco_giorni": XBRL_FRESCO_GIORNI}


# ═══ v522 — IL GIRO DI SEC EDGAR, UNA FUNZIONE SOLA PER LA PIPELINE E PER LA SESSIONE ════════════════════════════
# Risposta del CEO del 31/10/2026 alla domanda sul contatto (*"3 si ma scegli tu soluzione migliore"*): la sessione manda
# a SEC la STESSA intestazione della pipeline, e rilegge calendario dei risultati, storia della quotazione, ore dei
# depositi e voci dei bilanci con QUESTA funzione (v161). Prima viveva dentro main(), e una seconda copia nella sessione
# sarebbe divergita al primo ritocco. SEC chiede un User-Agent che identifichi chi legge: senza, risponde 403
# (misurato il 31/10/2026 da questo ambiente: 403 senza contatto, 200 in 0,4 secondi col contatto).
SEC_UA = {"User-Agent": "Trading-Dashboard/1.0 (biagio.garofalo@siigep.tech)"}


def seguiti_sec(watchlist):
    """I simboli che EDGAR puo' conoscere: indici, cambi, future e cripto non sono societa'."""
    s = {str((x or {}).get("ticker", "")).upper() for x in (watchlist or [])}
    return {t for t in s if t and not t.startswith("^") and not t.endswith(("=F", "=X", "-USD"))}


def sec_edgar_da(_seguiti, posizioni=(), get=None, ua=None, percorso_debito=DEBITO_SEC, budget=XBRL_PER_RUN,
                 pausa=0.12, pausa_xbrl=0.15):
    """Il giro di EDGAR sui nomi seguiti: {"sec_calendario" (o None), "debito_sec" (o None), "bilanci" ({tk: l'ultimo
    10-Q/10-K}), "errori_titoli" ({tk: errore}), "errore_debito"}. Solleva solo se la mappa ticker→CIK non si legge:
    senza, nessun nome si legge, e chi chiama lo dichiara. `get` si sostituisce nei gate."""
    import statistics as _st
    get = get or requests.get
    ua = ua or SEC_UA
    _r = get("https://www.sec.gov/files/company_tickers.json", headers=ua, timeout=25)
    _r.raise_for_status()
    _mappa = {v["ticker"].upper(): v["cik_str"] for v in _r.json().values()}
    sec_cal, senza_cik, esteri = {}, [], []
    storia = {}           # v492 — la fine del veicolo di quotazione (8-K item 5.06), vedi storia_quotazione
    ore = {}              # v500 — l'ora dei depositi dei risultati (8-K 2.02, 6-K), vedi ore_depositi
    bilanci_xbrl, senza_10q = {}, []   # v501 — il debito dai bilanci depositati, vedi aggiorna_debito_sec
    errori = {}
    for _tk in sorted(_seguiti):
        _cik = _mappa.get(_tk)
        if not _cik:
            senza_cik.append(_tk)
            continue
        try:
            _s = get(f"https://data.sec.gov/submissions/CIK{_cik:010d}.json", headers=ua, timeout=25)
            _s.raise_for_status()
            _sub = _s.json()
            # v492 — PRIMA del filtro degli esteri: la storia della quotazione si dichiara per tutti
            storia[_tk] = storia_quotazione(_sub)
            ore[_tk] = ore_depositi(_sub)     # v500 — PRIMA del filtro degli esteri: i 6-K servono a loro
            _ub = ultimo_bilancio_sec(_sub)    # v501 — il 10-Q/10-K piu' recente: da li' il debito XBRL
            if _ub:
                bilanci_xbrl[_tk] = (_cik, _ub)
            else:
                senza_10q.append(_tk)
            _rec = _sub.get("filings", {}).get("recent", {})
            _forme = _rec.get("form", [])
            _items = _rec.get("items", [""] * len(_forme))
            _dep = [d for f, d, it in zip(_forme, _rec.get("filingDate", []), _items)
                    if f == "8-K" and "2.02" in (it or "")]
            if not _dep:
                esteri.append(_tk)
                continue
            voce = {"ultimo_deposito": _dep[0], "n_depositi": len(_dep)}
            if len(_dep) >= 4:
                _ds = [datetime.strptime(x, "%Y-%m-%d").date() for x in _dep[:8]]
                _gap = [(_ds[i] - _ds[i + 1]).days for i in range(len(_ds) - 1)]
                _cad = int(_st.median(_gap))
                # solo una cadenza plausibilmente trimestrale autorizza una previsione
                # ⚠ v396 — LA DATA ATTESA E' STATA TOLTA. Era `ultimo deposito + cadenza
                # mediana`, cioe' una PROIEZIONE NOSTRA su dati che acquisiamo: il CEO l'ha
                # vietata ("meglio non avere dati che avere dati non corretti"). Restano i
                # FATTI, che sono la parte che vale: quando la societa' ha depositato davvero
                # e ogni quanti giorni lo fa. Da quelli chi legge sa cosa aspettarsi senza
                # che il sistema gli metta in mano una data che nessuno ha fissato.
                if 80 <= _cad <= 100:
                    voce["cadenza_gg"] = _cad
                else:
                    voce["cadenza_irregolare_gg"] = _cad
            sec_cal[_tk] = voce
        except Exception as e:  # noqa: BLE001
            errori[_tk] = f"{type(e).__name__}: {str(e)[:120]}"
        if pausa:
            time.sleep(pausa)          # SEC chiede meno di 10 richieste al secondo
    cal = None
    if sec_cal or esteri or storia or ore:
        cal = {
            # v500 — l'ora di accettazione dei depositi dei risultati degli ultimi 130 giorni: da quale seduta parte
            #   il VWAP ancorato ai conti (l'analisi la abbina alla data del comunicato dichiarata da Nasdaq)
            "ore_depositi": {"per_titolo": ore, "giorni": 130,
                             "fonte": "SEC EDGAR, acceptanceDateTime degli 8-K con item 2.02 e dei 6-K",
                             # ⚠ v501 — UTC, misurato: vedi ore_depositi
                             "orologio": "UTC"},
            # v492 — per ogni titolo letto: quando ha smesso di essere un veicolo di quotazione
            #   (SPAC). Chi legge lo storico lungo taglia li': i prezzi di prima sono di un'altra
            #   societa'. Un titolo assente qui non e' verificato, e lo dichiara chi legge
            "storia_quotazione": {"per_titolo": storia, "finestra_anni": 5,
                                  "fonte": "SEC EDGAR, 8-K con item 5.06 (Change in Shell Company Status)"},
            "per_titolo": sec_cal,
            "senza_8k": esteri,          # emittenti esteri: 6-K/20-F, nessun item 2.02
            "senza_cik": senza_cik,      # indici, cambi, materie prime: non sono societa'
            "fonte": "SEC EDGAR, 8-K con item 2.02 (Results of Operations)",
        }
    # v501 — il debito dai bilanci depositati: dopo il giro, con le posizioni per prime
    ds = err_ds = None
    try:
        ds = aggiorna_debito_sec(bilanci_xbrl, get=get, percorso=percorso_debito, budget=budget, priorita=posizioni,
                                 ua=ua, pausa=pausa_xbrl)
        ds["senza_10q"] = sorted(senza_10q)
    except Exception as e:  # noqa: BLE001
        err_ds = f"{type(e).__name__}: {str(e)[:120]}"
    return {"sec_calendario": cal, "debito_sec": ds, "bilanci": {tk: ub for tk, (_c, ub) in bilanci_xbrl.items()},
            "errori_titoli": errori, "errore_debito": err_ds}


# ═══ v501 — ALTMAN Z'' SUL BILANCIO PIU' RECENTE ════════════════════════════════════════════════════════════════
# Richiesta del CEO del 18/10/2026: «Monitora anche Altman Z-Score fornendo la % di rischio del parametro ed il range
# temporale entro il quale puo' avvenire il potenziale default». La probabilita' e la finestra si leggono nell'analisi
# (scripts/credito.py: rating equivalente e frequenze storiche di Altman); qui si calcola il punteggio, una volta.

def altman_voci(t, cred=None):
    """(ta, tl, ca, cl, re, ebit, al, base) per altman_zpp. Dallo stato patrimoniale TRIMESTRALE piu' recente con
    l'EBIT degli ultimi quattro trimestri — lo stesso di credito(), una derivazione sola (v161) — quando ci sono tutti
    e quattro; altrimenti dal bilancio ANNUALE, come prima della v501, e la base lo dichiara."""
    try:
        bsq = t.quarterly_balance_sheet
    except Exception:  # noqa: BLE001
        bsq = None
    ta, al = _riga_bilancio(bsq, "Total Assets")
    tl, _ = _riga_bilancio(bsq, "Total Liabilities Net Minority Interest", "Total Liab")
    c = cred or {}
    if ta and tl and c.get("ebit_ttm") is not None and c.get("trimestri") == 4:
        ca, _ = _riga_bilancio(bsq, "Current Assets", "Total Current Assets")
        cl, _ = _riga_bilancio(bsq, "Current Liabilities", "Total Current Liabilities")
        re_, _ = _riga_bilancio(bsq, "Retained Earnings")
        return (ta, tl, ca, cl, re_, c["ebit_ttm"], al,
                f"trimestrale: stato patrimoniale al {al}, EBIT degli ultimi 4 trimestri (conto al "
                f"{c.get('conto_al') or 'n.d.'})")
    try:
        bs = t.balance_sheet
    except Exception:  # noqa: BLE001
        bs = None
    ta, al = _riga_bilancio(bs, "Total Assets")
    tl, _ = _riga_bilancio(bs, "Total Liabilities Net Minority Interest", "Total Liab")
    ca, _ = _riga_bilancio(bs, "Current Assets", "Total Current Assets")
    cl, _ = _riga_bilancio(bs, "Current Liabilities", "Total Current Liabilities")
    re_, _ = _riga_bilancio(bs, "Retained Earnings")
    try:
        inc = t.income_stmt
    except Exception:  # noqa: BLE001
        inc = None
    ebit, _ = _riga_bilancio(inc, "EBIT", "Operating Income", "Pretax Income")
    return (ta, tl, ca, cl, re_, ebit, al,
            f"annuale: bilancio dell'esercizio al {al} (i quattro trimestri non erano tutti disponibili)")


def altman_zpp(ta_, tl_, ca_, cl_, re_, ebit, al=None, base=None):
    """Z'' (variante NON-MANIFATTURIERI/servizi, Altman 1995 — corretta per tech/software asset-light):
    Z'' = 6.56·WC/TA + 3.26·RE/TA + 6.72·EBIT/TA + 1.05·PATRIMONIO/TL, senza la costante 3,25 del modello per i
    mercati emergenti (la aggiunge chi legge per il rating equivalente: scripts/credito.py).
    NIENTE termine Sales/TA: la formula classica penalizzava a sproposito i business con pochi asset e alto
    multiplo. Proxy fedele: tollera al massimo 1 componente mancante (pesata 0, conteggiata in altman_missing); se
    mancano di piu' → nessun campo. Restituisce i campi delle stats, con la data del bilancio, la base e le quattro
    componenti (v501: chi legge deve vedere QUALE termine tiene giu' il punteggio)."""
    if not (ta_ and ta_ > 0 and tl_ and tl_ > 0):
        return {}
    wc = (ca_ - cl_) if (ca_ is not None and cl_ is not None) else None
    # ⚠ X4 dello Z'' e' PATRIMONIO NETTO CONTABILE / passivita' totali (coeff. 1,05).
    # Con `market_cap` al numeratore — che appartiene allo Z-score ORIGINALE, dove
    # pero' il coefficiente e' 0,6 — il quarto termine domina e il punteggio misura
    # quanto il mercato ama il titolo invece della solidita' del bilancio:
    # misurato PLTR 326,52 · NVDA 120,18 contro uno Z'' plausibile fra -5 e +10.
    book = ta_ - tl_
    comp = [
        (6.56, wc / ta_ if wc is not None else None),
        (3.26, re_ / ta_ if re_ is not None else None),
        (6.72, ebit / ta_ if ebit is not None else None),
        (1.05, book / tl_),
    ]
    missing = sum(1 for _, x in comp if x is None)
    if missing > 1:
        return {}
    z_ = round(sum(w_ * (x or 0.0) for w_, x in comp), 2)
    meta = {"altman_al": al, "altman_base": base}
    # lo Z'' vive fra circa -10 e +15: i cutoff sono 1,1 e 2,6. Fuori da questa
    # banda il numero non e' "molto solido", e' un calcolo sbagliato — e non
    # deve arrivare in pagina con un flag di rischio attaccato.
    if -15 <= z_ <= 20:
        return {"altman_z": z_, "altman_missing": missing, "altman_model": "Z''", **meta,
                "altman_x": [None if x is None else round(x, 4) for _, x in comp]}
    return {"altman_fuori_scala": z_, **meta}


def combustione(t, mcap, buyback):
    """⚠⚠ IL RIQUADRO DELLA COMBUSTIONE — chiesto per un libro growth con nomi in perdita, dove
    conta piu' del P/E. Cassa, debito, flusso operativo, capex: da yfinance, GRATIS.

    ⚠ E' nato perche' stavo per derivare la cassa da una catena di rapporti — enterprise_value
    meno market_cap, debito da debtToEquity x patrimonio, patrimonio da market_cap/priceToBook.
    Su CRWV quella catena dava cassa 5,6 mld e debito 51,7 mld. Il bilancio vero dice 2,24 e
    35,1: sbagliata di 2,5 volte sulla cassa. Tre rapporti moltiplicati moltiplicano l'errore,
    e il bilancio diretto costa una chiamata in piu'. Non si deriva cio' che si puo' leggere.

    ⚠ E ribalta la lettura: su CRWV il flusso OPERATIVO e' positivo (~6 mld TTM) e l'FCF
    negativo e' TUTTO capex. "Quanto sopravvive" e' la domanda sbagliata per chi costruisce:
    quella giusta e' come finanzia la costruzione e cosa succede se il mercato dei capitali
    chiude. Per questo il blocco porta i pezzi separati, e non un solo numero di "autonomia"."""
    out = {}
    try:
        bs = t.quarterly_balance_sheet
    except Exception:
        bs = None
    try:
        cf = t.quarterly_cashflow
    except Exception:
        cf = None

    # ⚠⚠ v476 — LA LIQUIDITA' NON E' SOLO LA CASSA. La voce cercata per prima era "Cash And
    #   Cash Equivalents" e quella che comprende i titoli a breve termine era il RIPIEGO: ogni
    #   volta che la cassa c'era, buoni del Tesoro e carta commerciale restavano fuori.
    #   Misurato su RGTI al 30/06/2026 (bilancio su stockanalysis): cassa 27,8 milioni, titoli a
    #   breve 366, liquidita' 393,7 — il sistema pubblicava 5,5 mesi di autonomia su una societa'
    #   che, al consumo di quel semestre, ne ha circa quattro anni. E il debito netto di chi tiene
    #   la liquidita' in titoli (GOOGL, MSFT, META) usciva gonfiato della stessa differenza.
    #   `cassa` resta quello che dice il nome (contanti e equivalenti); autonomia e debito netto si
    #   calcolano sulla LIQUIDITA', e la base si DICHIARA: "il dato non c'e'" e "il dato e' zero"
    #   si leggono uguali (v406).
    cassa, d1 = _riga_bilancio(bs, "Cash And Cash Equivalents")
    aggregato, d1b = _riga_bilancio(bs, "Cash Cash Equivalents And Short Term Investments")
    breve, _ = _riga_bilancio(bs, "Other Short Term Investments")
    liquidita, base = None, None
    # ⚠ un aggregato MINORE della cassa e' impossibile per definizione: e' un errore della fonte,
    #   e si ripiega sulla somma delle voci invece di pubblicarlo.
    if aggregato is not None and (cassa is None or aggregato >= cassa):
        liquidita, base = aggregato, "aggregato"
        if cassa is not None:
            breve = aggregato - cassa    # una scomposizione sola, coerente con l'aggregato
    elif cassa is not None and breve is not None:
        liquidita, base = cassa + breve, "somma"
    elif cassa is not None:
        liquidita, base, breve = cassa, "solo_cassa", None
    if d1 is None:
        d1 = d1b
    debito, _ = _riga_bilancio(bs, "Total Debt")
    patrim, _ = _riga_bilancio(bs, "Stockholders Equity")
    ocf, n_ocf, d2 = _somma_trimestri(cf, "Operating Cash Flow")
    capex, n_cap, _ = _somma_trimestri(cf, "Capital Expenditure")

    if liquidita is None and ocf is None:
        return None                      # niente da dire: meglio assente che vuoto

    out["cassa"] = cassa
    out["titoli_breve"] = breve
    out["liquidita"] = liquidita
    out["liquidita_base"] = base
    out["debito"] = debito
    out["patrimonio"] = patrim
    out["bilancio_al"] = d1
    out["ocf_ttm"] = ocf
    out["capex_ttm"] = capex
    out["trimestri"] = min(n_ocf, n_cap) if (n_ocf and n_cap) else (n_ocf or n_cap)
    out["cashflow_al"] = d2
    if ocf is not None and capex is not None:
        out["fcf_ttm"] = ocf + capex     # capex e' gia' negativo in yfinance
    # quanti mesi di COSTRUZIONE copre la liquidita' da sola, al ritmo attuale (v476: la
    # liquidita', non la sola cassa)
    if liquidita is not None and capex is not None and capex < 0:
        out["mesi_capex"] = round(liquidita / (abs(capex) / 12.0), 1)
    # quanti mesi di PERDITA di cassa copre, se il flusso operativo e' negativo
    if liquidita is not None and ocf is not None and ocf < 0:
        out["mesi_operativi"] = round(liquidita / (abs(ocf) / 12.0), 1)
    # emissione netta di azioni: buyback_yield negativo = diluizione
    if buyback is not None and buyback < 0:
        out["emissione_netta_pct"] = round(abs(buyback) * 100, 2)
    if debito is not None and liquidita is not None:
        out["debito_netto"] = debito - liquidita
    # ⚠⚠ v477 — GLI "INVESTIMENTI" NON SONO SEMPRE COSTRUZIONE. "Capital Expenditure" di
    #   yfinance somma gli acquisti di IMPIANTI ("Purchase Of PPE") e quelli di ATTIVITA'
    #   IMMATERIALI ("Purchase Of Intangibles"). Su quasi tutto il libro la seconda voce manca o
    #   e' minima; su MSTR e' il 99,9%: 21,7 mld di "investimenti" di cui 21 milioni in impianti.
    #   Il pacchetto scriveva "la liquidita' copre 1,4 mesi di INVESTIMENTI" — aritmeticamente
    #   vero e comunicativamente falso: un cantiere fermato lascia opere a meta' e contratti non
    #   onorati, un acquisto fermato no. La fonte non dice COSA siano quelle attivita' (che su
    #   MSTR siano bitcoin lo sa il registro pubblico, non questo file): si pubblica la
    #   composizione che la fonte DICHIARA, non un'interpretazione.
    #   ⚠ La scomposizione esce solo se SOMMA al totale entro l'1%: due voci che non tornano col
    #   totale sono due numeri che si contraddicono (classe v415), e allora si tace.
    #   ⚠ `capex_ttm` e `fcf_ttm` NON cambiano definizione: il segno del flusso libero decide chi
    #   dipende dal mercato dei capitali (v404, v467), e su MSTR resta negativo comunque —
    #   anche coi soli impianti la gestione non si autofinanzia.
    imp, n_imp, _ = _somma_trimestri(cf, "Purchase Of PPE")
    imm, n_imm, _ = _somma_trimestri(cf, "Purchase Of Intangibles")
    if (capex is not None and capex < 0 and imp is not None and imm is not None and imm < 0
            and n_imp == n_cap and n_imm == n_cap
            and abs((imp + imm) - capex) <= 0.01 * abs(capex)):
        out["capex_impianti_ttm"] = imp
        out["capex_immateriali_ttm"] = imm
        quota = imm / capex * 100
        out["quota_immateriali_pct"] = round(quota, 1)
        # oltre la meta' il denominatore "investimenti" non descrive piu' un piano di
        # costruzione. CONVENZIONE dichiarata (v240): la maggioranza, non una soglia di mercato.
        if quota >= 50:
            out["investimenti_immateriali_prevalenti"] = True
            if liquidita is not None and imp < 0:
                out["mesi_impianti"] = round(liquidita / (abs(imp) / 12.0), 1)
    # ⚠⚠ v477 — L'OBBLIGO CHE IL FLUSSO OPERATIVO NON VEDE. I dividendi sulle azioni
    #   privilegiate sono un'uscita di FINANZIAMENTO: stanno fuori dal flusso operativo, quindi
    #   fuori da `mesi_operativi`. Su MSTR valgono 952 milioni in 12 mesi contro 20 di perdita
    #   operativa, e il pacchetto scriveva "la liquidita' copre oltre 5 anni di perdita
    #   operativa" — vero, e lontanissimo da cio' che la liquidita' deve davvero coprire.
    #   Si pubblicano i dividendi e, quando la gestione NON li copre, l'autonomia sulle due
    #   uscite insieme. Con la gestione che li copre la domanda non si pone (WDC: 10 milioni di
    #   dividendi contro 3,9 mld di flusso operativo).
    #   ⚠ L'ultimo trimestre viaggia col totale: su MSTR e' passato da 49 a 400 milioni in un
    #   anno, e un'autonomia calcolata sui 12 mesi sottostima il ritmo di oggi. Si pubblica il
    #   FATTO (il trimestre), non un annualizzato: annualizzare sarebbe una proiezione (v396).
    pref, n_pref, _ = _somma_trimestri(cf, "Preferred Stock Dividend Paid")
    if pref is not None and pref < 0:
        out["dividendi_privilegiate_ttm"] = pref
        out["dividendi_privilegiate_trimestri"] = n_pref
        try:
            _ult = cf.loc["Preferred Stock Dividend Paid"].dropna()
            if len(_ult):
                out["dividendi_privilegiate_ultimo_trim"] = float(_ult.iloc[0])
        except Exception:  # noqa: BLE001
            pass
        _perdita = abs(ocf) if (ocf is not None and ocf < 0) else 0.0
        _copre = ocf is not None and ocf >= abs(pref)
        if liquidita is not None and not _copre and n_pref == 4:
            out["mesi_obblighi"] = round(liquidita / ((abs(pref) + _perdita) / 12.0), 1)
    return {k: v for k, v in out.items() if v is not None}


# ═══ v504 — LA SOLIDITA' OPERATIVA: quanta cassa produce l'attivita' ═════════════════════════════════════════════════
# Il CEO, 18/10/2026: «Per i titoli tieni conto della differenza tra solidita' operativa da cash flow e solidita'
# patrimoniale statica. Rendila strutturale». La PATRIMONIALE c'e' dalla v501 — Altman sul bilancio piu' recente, la
# liquidita' contro il debito a breve —, ed e' una FOTOGRAFIA del bilancio a una data. L'OPERATIVA e' un FLUSSO: quanta
# cassa produce l'attivita', se l'utile diventa cassa, in quanti giorni un dollaro speso in merce torna incassato.
# Le due possono dire cose opposte, ed e' il caso che il CEO ha portato (misurato il 18/10/2026 su yfinance):
#   SMCI — Altman 6,77 (SICUREZZA), ma flusso operativo -6,8 mld in 12 mesi con 2,2 mld di utile: il magazzino e' salito
#          di 8,9 mld, e il ciclo di cassa e' passato da 94 a 156 giorni;
#   DELL — Altman 0,89 (PERICOLO), ma flusso operativo +12,2 mld, 1,07 volte l'utile: il circolante negativo nasce dal
#          ciclo di cassa (-25 giorni: i fornitori sono pagati in 122, i clienti pagano in 45) e il patrimonio negativo
#          dalle azioni proprie riacquistate (20,0 mld), non da perdite (utili non distribuiti +10,1 mld).
# Qui si MISURA; la resa e la lettura vivono in scripts/credito.py (v498: la pipeline misura, l'analisi decide).
# ⚠ Flusso operativo e cassa libera dei 12 mesi NON si ricalcolano: sono quelli di combustione() (ocf_ttm, fcf_ttm) —
#   una grandezza, un proprietario (v161). Qui ci sono le voci che la combustione non porta.
# ⚠ I giorni sono le voci di FINE trimestre divise per il conto DELLO STESSO trimestre (i ricavi per i crediti, il costo
#   del venduto per magazzino e fornitori) × 91,25: convenzione dichiarata (v240) — i libri di testo usano le medie di
#   inizio e fine periodo, e con una crescita del 90% la differenza conta. Le colonne si trovano per DATA, mai per
#   posizione (v207, v393). Si pubblicano INTERI, e il ciclo si fa con i pezzi gia' arrotondati: la somma stampata
#   torna sempre (v415).
# ⚠ Senza un magazzino materiale il ciclo NON si pubblica: i debiti verso fornitori di chi vende servizi sono in gran
#   parte per gli investimenti (CRWV: 377 «giorni» di fornitori su un costo del venduto di 0,9 mld), e il ciclo
#   affermerebbe un finanziamento dei fornitori che non c'e'.
GIORNI_TRIMESTRE = 91.25
MAGAZZINO_MATERIALE_GIORNI = 5.0      # sotto, il magazzino non e' materiale (convenzione, v240)
CICLO_TOLLERANZA_GIORNI = 20          # una colonna "dello stesso trimestre" cade entro 20 giorni dalla data cercata


def _intero(x):
    """Mezzo in su, come Math.round (v496): mai il banker's rounding di round()."""
    return int(math.floor(float(x) + 0.5))


def _data_colonna(col):
    try:
        return col.date() if hasattr(col, "date") else datetime.fromisoformat(str(col)[:10]).date()
    except (TypeError, ValueError):
        return None


def _valore_alla_data(df, voci, data, tolleranza=CICLO_TOLLERANZA_GIORNI):
    """La prima voce presente, nella colonna che cade entro `tolleranza` giorni da `data` (per DATA, v207). None se la
    voce manca, e' NaN o nessuna colonna cade li'."""
    if df is None or getattr(df, "empty", True):
        return None
    for v in voci:
        if v not in df.index:
            continue
        try:
            riga = df.loc[v]
        except Exception:  # noqa: BLE001
            continue
        if hasattr(riga, "columns"):          # un'etichetta ripetuta: si legge la prima
            riga = riga.iloc[0]
        for col, x in riga.items():
            d = _data_colonna(col)
            if d is None or abs((d - data).days) > tolleranza:
                continue
            try:
                x = float(x)
            except (TypeError, ValueError):
                continue
            if x == x:
                return x
    return None


def giorni_ciclo(bs, inc, data):
    """Il ciclo di conversione di cassa alla data di un bilancio trimestrale: {al, crediti, magazzino, fornitori, ciclo,
    motivo}. crediti = crediti commerciali / ricavi del trimestre, magazzino e fornitori = la voce / costo del venduto
    del trimestre, × 91,25; ciclo = crediti + magazzino - fornitori, coi pezzi gia' interi. `motivo` quando il ciclo non
    c'e': 'senza_magazzino' (la voce non c'e' nel bilancio, o vale meno di MAGAZZINO_MATERIALE_GIORNI) · 'voci_mancanti'
    (crediti, magazzino, fornitori, ricavi o costo del venduto non sono nella fonte a quella data)."""
    out = {"al": data.isoformat(), "crediti": None, "magazzino": None, "fornitori": None, "ciclo": None}
    cr = _valore_alla_data(bs, ("Accounts Receivable", "Receivables"), data)
    mg = _valore_alla_data(bs, ("Inventory",), data)
    fo = _valore_alla_data(bs, ("Accounts Payable", "Payables"), data)
    ric = _valore_alla_data(inc, ("Total Revenue", "Operating Revenue"), data)
    cv = _valore_alla_data(inc, ("Cost Of Revenue", "Reconciled Cost Of Revenue"), data)
    if cr is not None and ric and ric > 0:
        out["crediti"] = _intero(cr / ric * GIORNI_TRIMESTRE)
    if cv and cv > 0:
        if mg is not None:
            out["magazzino"] = _intero(mg / cv * GIORNI_TRIMESTRE)
        if fo is not None:
            out["fornitori"] = _intero(fo / cv * GIORNI_TRIMESTRE)
    senza = (bs is None or getattr(bs, "empty", True) or "Inventory" not in bs.index
             or (mg is not None and cv and cv > 0 and mg / cv * GIORNI_TRIMESTRE < MAGAZZINO_MATERIALE_GIORNI))
    if senza:
        out["motivo"] = "senza_magazzino"
    elif None in (out["crediti"], out["magazzino"], out["fornitori"]):
        out["motivo"] = "voci_mancanti"
    else:
        out["ciclo"] = out["crediti"] + out["magazzino"] - out["fornitori"]
    return out


def _somma_quattro(df, voci):
    """(somma, trimestri, data) degli ultimi quattro trimestri NON vuoti della prima voce presente, con la data del piu'
    recente davvero usato: un flusso e i ricavi si confrontano solo se finiscono lo stesso giorno (v207). La data di
    _somma_trimestri e' la prima colonna del DataFrame anche quando quella colonna e' vuota (AMZN il 18/10/2026: ricavi
    al 30/06 vuoti), e qui serve quella del dato."""
    if df is None or getattr(df, "empty", True):
        return None, 0, None
    for v in voci:
        if v not in df.index:
            continue
        try:
            s = df.loc[v]
            if hasattr(s, "columns"):
                s = s.iloc[0]
            s = s.dropna()
        except Exception:  # noqa: BLE001
            continue
        if len(s) == 0:
            continue
        usati = s.iloc[:4]
        d = _data_colonna(usati.index[0])
        return float(usati.sum()), len(usati), (d.isoformat() if d else None)
    return None, 0, None


def solidita_operativa(t, comb=None):
    """v504 — le voci della solidita' OPERATIVA che la combustione non porta: il ciclo di cassa all'ultimo bilancio
    completo e allo stesso trimestre dell'anno prima, il flusso operativo dell'ULTIMO trimestre (il verso di oggi, accanto
    ai 12 mesi), l'utile e i ricavi di 12 mesi, quanto ha assorbito il magazzino, quanto e' andato agli azionisti, e le
    voci del patrimonio che spiegano lo Z'' (utili non distribuiti, azioni proprie). `comb` non si usa per ricalcolare:
    flusso e cassa libera dei 12 mesi restano suoi. None se la fonte non ha lo stato patrimoniale trimestrale."""
    try:
        bs = t.quarterly_balance_sheet
    except Exception:  # noqa: BLE001
        bs = None
    try:
        inc = t.quarterly_income_stmt
    except Exception:  # noqa: BLE001
        inc = None
    try:
        cf = t.quarterly_cashflow
    except Exception:  # noqa: BLE001
        cf = None
    _, al = _riga_bilancio(bs, "Total Assets")
    if al is None:
        return None
    out = {"bilancio_al": al}
    # il ciclo all'ultima colonna in cui la fonte porta tutte le voci, al massimo tre trimestri indietro: se il conto e'
    #   indietro rispetto allo stato patrimoniale (v503: AMZN, MU) la data del ciclo lo dice, e non si mescolano due date
    date_bs = sorted({d for d in (_data_colonna(c) for c in bs.columns) if d is not None}, reverse=True)
    ciclo = None
    for d in date_bs[:4]:
        g = giorni_ciclo(bs, inc, d)
        if g.get("motivo") != "voci_mancanti":
            ciclo = g
            break
    if ciclo is None and date_bs:
        ciclo = giorni_ciclo(bs, inc, date_bs[0])
    if ciclo:
        out["giorni"] = ciclo
        if ciclo.get("ciclo") is not None:
            d1 = datetime.fromisoformat(ciclo["al"]).date() - timedelta(days=365)
            g1 = giorni_ciclo(bs, inc, d1)
            if g1.get("ciclo") is not None:
                out["giorni_anno_prima"] = g1
    # il flusso dell'ULTIMO trimestre, e il giorno in cui finisce: e' anche la fine della finestra dei 12 mesi della
    #   combustione (che salta i trimestri vuoti come qui), quindi il confronto coi ricavi e con l'utile si fa a quella data
    x, k, d = _somma_quattro(cf, ("Operating Cash Flow",))
    if x is not None:
        s = cf.loc["Operating Cash Flow"]
        if hasattr(s, "columns"):
            s = s.iloc[0]
        s = s.dropna()
        out["ocf_ultimo_trim"] = float(s.iloc[0])
        out["ocf_ultimo_al"] = d
    n, fine = {}, {}
    for chiave, df, voci in (("utile_12m", inc, ("Net Income", "Net Income Common Stockholders")),
                             ("ricavi_12m", inc, ("Total Revenue", "Operating Revenue")),
                             ("var_magazzino_12m", cf, ("Change In Inventory",)),
                             ("riacquisti_12m", cf, ("Repurchase Of Capital Stock",)),
                             ("dividendi_12m", cf, ("Cash Dividends Paid", "Common Stock Dividend Paid"))):
        x, k, d = _somma_quattro(df, voci)
        if x is not None:
            out[chiave], n[chiave], fine[chiave] = x, k, d
    if n:
        out["trimestri"] = n                 # quanti trimestri ha davvero sommato ogni voce: tre non fanno 12 mesi
        out["fine_periodo"] = fine           # l'ultimo trimestre di ciascuna: si confronta col flusso solo alla pari
    for chiave, voci in (("utili_non_distribuiti", ("Retained Earnings",)), ("azioni_proprie", ("Treasury Stock",))):
        x, _ = _riga_bilancio(bs, *voci)
        if x is not None:
            out[chiave] = x
    return out


# ── v520 — ROIC e ROE (richiesta del CEO del 31/10/2026: «1 si … Sarebbe utile anche ROE») ──────────────────────
#   Il ROE di Yahoo (`stats.roe`) non dichiara ne' la data ne' il periodo (v396), e il ROIC non lo calcolava nessuno.
#   Qui si calcolano entrambi dalle voci dei bilanci, coi loro denominatori e le loro date — CONVENZIONI dichiarate:
#   · ROIC = risultato operativo dei 12 mesi (Operating Income: senza le poste non operative — su Strategy i guadagni
#     contabili sul bitcoin non entrano) al netto delle imposte, diviso il capitale investito MEDIO fra inizio e fine
#     dei 12 mesi, come la fonte lo pubblica (Invested Capital: patrimonio degli azionisti ordinari piu' il debito
#     finanziario, senza togliere la cassa);
#   · ROE = utile degli azionisti ordinari dei 12 mesi diviso il loro patrimonio MEDIO fra inizio e fine;
#   · l'aliquota e' quella EFFETTIVA dei 12 mesi (imposte / utile prima delle imposte) se cade fra 0 e ALIQUOTA_MAX,
#     altrimenti la media dell'aliquota normalizzata che la fonte stessa pubblica (Tax Rate For Calcs); un risultato
#     operativo negativo non riceve un beneficio fiscale;
#   · un denominatore negativo o nullo non da' un rendimento: da' un buco, col suo motivo (v205).
ALIQUOTA_MAX = 0.5                # un'aliquota effettiva oltre il 50% (o negativa) e' un anno anomalo, non la sua aliquota
RENDIMENTO_ESERCIZI = 4           # esercizi chiusi pubblicati: uno puo' chiudere lo stesso trimestre dei 12 mesi
TRE_TRIMESTRI_GIORNI = 273 + CICLO_TOLLERANZA_GIORNI   # quattro trimestri contigui: il primo e l'ultimo distano ~273 g


def _quattro_contigui(df, voci):
    """(somma, data di fine) dei quattro trimestri piu' recenti NON vuoti della prima voce presente, solo se sono
    CONTIGUI: quattro colonne piene che saltano un trimestre vuoto coprono quindici mesi, non dodici (v207)."""
    if df is None or getattr(df, "empty", True):
        return None, None
    for v in voci:
        if v not in df.index:
            continue
        try:
            s = df.loc[v]
            if hasattr(s, "columns"):
                s = s.iloc[0]
            s = s.dropna()
        except Exception:  # noqa: BLE001
            continue
        if len(s) < 4:
            return None, None
        usati = s.iloc[:4]
        d0, d3 = _data_colonna(usati.index[0]), _data_colonna(usati.index[3])
        if d0 is None or d3 is None or (d0 - d3).days > TRE_TRIMESTRI_GIORNI:
            return None, None
        return float(usati.sum()), d0
    return None, None


def _valore_colonna(df, voci, col):
    """La prima voce presente nella colonna `col` (annuali: la colonna dell'esercizio). None se manca o e' NaN."""
    for v in voci:
        if df is None or v not in df.index or col not in df.columns:
            continue
        try:
            x = df.loc[v, col]
            if hasattr(x, "iloc"):
                x = x.iloc[0]
            x = float(x)
        except (TypeError, ValueError, KeyError):
            continue
        if x == x:
            return x
    return None


def _aliquota(ante, imposte, normalizzate):
    """(aliquota, base): 'effettiva' = imposte / utile prima delle imposte, se l'utile e' positivo e l'aliquota cade
    fra 0 e ALIQUOTA_MAX; altrimenti 'fonte' = la media delle aliquote normalizzate della fonte; (None, None) se nessuna."""
    if ante is not None and ante > 0 and imposte is not None:
        a = imposte / ante
        if 0 <= a <= ALIQUOTA_MAX:
            return a, "effettiva"
    v = [x for x in (normalizzate or []) if x is not None and x == x and 0 <= x <= ALIQUOTA_MAX]
    if v:
        return sum(v) / len(v), "fonte"
    return None, None


def _medio(fine, inizio):
    """(valore medio, base): 'media' fra inizio e fine, 'fine' se l'inizio manca; (None, motivo) se uno dei due e'
    negativo o nullo — un denominatore che non e' positivo non da' un rendimento."""
    if fine is None:
        return None, "assente"
    if fine <= 0 or (inizio is not None and inizio <= 0):
        return None, "non_positivo"
    if inizio is None:
        return fine, "fine"
    return (fine + inizio) / 2, "media"


def _rendimento_periodo(op, ante, imposte, normalizzate, utile, ic_fine, ic_inizio, pn_fine, pn_inizio):
    """ROIC e ROE di un periodo dalle sue voci: {roic, roe, nopat, aliquota, aliquota_base, capitale_base,
    patrimonio_base, motivo_roic, motivo_roe}. Frazioni a quattro decimali, arrotondate una volta sola (v496)."""
    out = {}
    ic, base_ic = _medio(ic_fine, ic_inizio)
    pn, base_pn = _medio(pn_fine, pn_inizio)
    if op is None:
        out["motivo_roic"] = "risultato_operativo_mancante"
    else:
        if op > 0:
            a, ab = _aliquota(ante, imposte, normalizzate)
            nopat = None if a is None else op * (1 - a)
            out.update({"aliquota": None if a is None else round(a, 4), "aliquota_base": ab})
        else:
            nopat = op                       # un risultato operativo negativo non riceve un beneficio fiscale
            out["aliquota_base"] = "nessuna_perdita"
        if nopat is None:
            out["motivo_roic"] = "aliquota_non_ricavabile"
        elif ic is None:
            out["motivo_roic"] = "capitale_" + base_ic
        else:
            out.update({"roic": round(nopat / ic, 4), "nopat": nopat, "capitale_medio": ic, "capitale_base": base_ic})
    if utile is None:
        out["motivo_roe"] = "utile_mancante"
    elif pn is None:
        out["motivo_roe"] = "patrimonio_" + base_pn
    else:
        out.update({"roe": round(utile / pn, 4), "utile": utile, "patrimonio_medio": pn, "patrimonio_base": base_pn})
    return out


VOCI_OPERATIVO = ("Operating Income",)
VOCI_ANTE = ("Pretax Income",)
VOCI_IMPOSTE = ("Tax Provision",)
VOCI_ALIQUOTA_FONTE = ("Tax Rate For Calcs",)
VOCI_UTILE_ORDINARI = ("Net Income Common Stockholders", "Net Income")
VOCI_CAPITALE_INVESTITO = ("Invested Capital",)
VOCI_PATRIMONIO_ORDINARI = ("Common Stock Equity", "Stockholders Equity")


def rendimento_da(inc, bs, ai=None, ab=None):
    """v520 — ROIC e ROE dei 12 mesi (conto e stato patrimoniale TRIMESTRALI) e degli ultimi RENDIMENTO_ESERCIZI
    esercizi chiusi (ANNUALI), dalle stesse convenzioni. La fine dei 12 mesi e' l'ultimo trimestre del risultato
    operativo; le altre voci del conto devono finire lo STESSO trimestre (alla pari, v504), e i bilanci si leggono PER
    DATA alla fine e un anno prima (v207). None se il conto trimestrale non ha quattro trimestri contigui."""
    op, fine = _quattro_contigui(inc, VOCI_OPERATIVO)
    ut, fine_ut = _quattro_contigui(inc, VOCI_UTILE_ORDINARI)
    if fine is None:
        fine = fine_ut
    if fine is None:
        return None
    def _pari(x, d):
        return x if (x is not None and d is not None and abs((d - fine).days) <= CICLO_TOLLERANZA_GIORNI) else None
    ante, d_a = _quattro_contigui(inc, VOCI_ANTE)
    imp, d_i = _quattro_contigui(inc, VOCI_IMPOSTE)
    norm = []
    for v in VOCI_ALIQUOTA_FONTE:
        if inc is not None and not getattr(inc, "empty", True) and v in inc.index:
            s = inc.loc[v].dropna()
            norm = [float(x) for c, x in s.items()
                    if _data_colonna(c) and 0 <= (fine - _data_colonna(c)).days <= TRE_TRIMESTRI_GIORNI]
            break
    inizio = fine - timedelta(days=365)
    p = _rendimento_periodo(
        _pari(op, fine) if op is not None else None, _pari(ante, d_a), _pari(imp, d_i), norm, _pari(ut, fine_ut),
        _valore_alla_data(bs, VOCI_CAPITALE_INVESTITO, fine), _valore_alla_data(bs, VOCI_CAPITALE_INVESTITO, inizio),
        _valore_alla_data(bs, VOCI_PATRIMONIO_ORDINARI, fine), _valore_alla_data(bs, VOCI_PATRIMONIO_ORDINARI, inizio))
    out = {"al": fine.isoformat(), "dal": (inizio + timedelta(days=1)).isoformat(), **p}
    icf = _valore_alla_data(bs, VOCI_CAPITALE_INVESTITO, fine)
    pnf = _valore_alla_data(bs, VOCI_PATRIMONIO_ORDINARI, fine)
    if icf and icf > 0 and pnf is not None:
        out["quota_patrimonio"] = round(pnf / icf, 3)     # quanta parte del capitale investito e' degli azionisti
    es = []
    if ai is not None and not getattr(ai, "empty", True):
        cols = sorted([c for c in ai.columns if _data_colonna(c)], key=_data_colonna, reverse=True)
        for c in cols:
            if len(es) >= RENDIMENTO_ESERCIZI:
                break
            d = _data_colonna(c)
            q = _rendimento_periodo(
                _valore_colonna(ai, VOCI_OPERATIVO, c), _valore_colonna(ai, VOCI_ANTE, c),
                _valore_colonna(ai, VOCI_IMPOSTE, c),
                [x for x in [_valore_colonna(ai, VOCI_ALIQUOTA_FONTE, c)] if x is not None],
                _valore_colonna(ai, VOCI_UTILE_ORDINARI, c),
                _valore_alla_data(ab, VOCI_CAPITALE_INVESTITO, d),
                _valore_alla_data(ab, VOCI_CAPITALE_INVESTITO, d - timedelta(days=365)),
                _valore_alla_data(ab, VOCI_PATRIMONIO_ORDINARI, d),
                _valore_alla_data(ab, VOCI_PATRIMONIO_ORDINARI, d - timedelta(days=365)))
            if q.get("roic") is None and q.get("roe") is None:
                continue
            es.append({"al": d.isoformat(), **{k: q[k] for k in ("roic", "roe", "capitale_base", "patrimonio_base",
                                                                 "motivo_roic", "motivo_roe") if k in q}})
    out["esercizi"] = es
    return out


def rendimento_capitale(t):
    """v520 — rendimento_da sulle quattro tabelle di un yfinance.Ticker. None se la fonte non ha il conto trimestrale."""
    tab = []
    for nome in ("quarterly_income_stmt", "quarterly_balance_sheet", "income_stmt", "balance_sheet"):
        try:
            tab.append(getattr(t, nome))
        except Exception:  # noqa: BLE001
            tab.append(None)
    return rendimento_da(*tab)


def riga_precedente(ticker):
    """La riga dello STESSO titolo nello snapshot del run precedente, ovunque stia.
    Cerca in entrambe le liste perche' un titolo puo' passare da watchlist a portafoglio fra
    due run: agganciarsi alla lista invece che al ticker perderebbe il confronto proprio
    quando la posizione viene aperta."""
    for lista in ("portfolio", "watchlist"):
        for r in (PREV_DATA.get(lista) or []):
            if r.get("ticker") == ticker:
                return r
    return None


MIN_STORIA_RISERVA = 200   # sotto questo, la riserva costerebbe SMA200 e i massimi a 52 settimane


def ultima_seduta(hist):
    """La data dell'ultima barra di uno storico, o None se l'indice non e' di date."""
    try:
        return str(hist.index[-1].date())
    except Exception:  # noqa: BLE001
        return None


def seduta_gia_pubblicata(ticker):
    """La seduta piu' RECENTE gia' pubblicata per questo titolo dai run precedenti.

    ⚠ Tiene memoria anche del flag di arretramento: guardando solo `price_asof` del run
    precedente, al secondo run arretrato di fila il riferimento sarebbe gia' la data vecchia e
    il confronto tornerebbe muto proprio mentre il sistema e' ancora indietro. Il 29/08/2026 la
    regressione e' durata almeno quattro run."""
    prec = riga_precedente(ticker) or {}
    viste = [str(x) for x in (prec.get("price_asof"), prec.get("price_asof_arretrata_da")) if x]
    return max(viste) if viste else None


def recupera_seduta_persa(ticker, hist, price_src):
    """Yahoo ha lo storico ma NON l'ultima seduta gia' pubblicata: prova la fonte di riserva.

    ⚠⚠ NASCE DAL 29/08/2026, ed e' il seguito di v383. Yahoo ha servito la barra di venerdi'
    senza Close, drop_void_bars l'ha scartata (correttamente) e il prezzo e' ricaduto su
    giovedi': 22 strumenti su 24 tornati indietro di una seduta, per almeno quattro run.
    La ridondanza sui prezzi ESISTEVA GIA' — backup_daily, catena Stooq → Tiingo — ma era
    agganciata al solo caso `hist.empty`, cioe' Yahoo che non risponde affatto. Il caso reale
    non e' quello: Yahoo risponde, con un anno di barre, e ne manca UNA — l'ultima, che e'
    l'unica che conta per il prezzo. Il piano B c'era e non poteva scattare.

    ⚠ SI SOSTITUISCE TUTTO LO STORICO, non il solo prezzo. Innestare la chiusura di venerdi' su
    tecnica, ATR, medie e sparkline calcolate SENZA quella barra darebbe una riga a DUE ETA':
    la classe di incoerenza per cui esiste coherence_check, e la ragione per cui v383 aveva
    scelto di dichiarare invece di rattoppare. O la riga viene da una fonte sola, o non si tocca.

    ⚠ E NON SI BARATTA LA STORIA PER UNA SEDUTA: sotto MIN_STORIA_RISERVA barre si terrebbe un
    giorno in piu' perdendo SMA200, massimo a 52 settimane e drawdown. In quel caso si tiene
    Yahoo e la regressione resta DICHIARATA da v383 — che e' il comportamento peggiore
    accettabile, non un fallimento silenzioso."""
    attesa = seduta_gia_pubblicata(ticker)
    adesso = ultima_seduta(hist)
    # v563 — la storia minima e' RELATIVA: per una nuova quotazione (ANT: 19 barre in
    # tutto il 17/12/2026) pretendere 200 barre dalla riserva/retry rendeva il recupero
    # impossibile per costruzione e il flag prezzi_seduta restava acceso anche con la
    # barra disponibile alla fonte. Il divieto di barattare la storia vale rispetto alla
    # storia CHE C'E': sotto MIN_STORIA_RISERVA si chiede almeno quanto gia' pubblicato.
    storia_minima = min(MIN_STORIA_RISERVA, len(hist))
    if not (attesa and adesso and attesa > adesso):
        return hist, price_src                       # niente da recuperare: la strada normale
    def _retry_yahoo():
        # v562: barra persa spesso transitoria/rate-limit; solo storico completo.
        # solo sedute recenti: un attesa vecchia non e' una barra persa di questo run
        try:
            _att = datetime.strptime(attesa, "%Y-%m-%d").date()
            if abs((datetime.now(timezone.utc).date() - _att).days) > 7:
                return hist, price_src
        except Exception:
            return hist, price_src
        try:
            retry = drop_void_bars(yf.Ticker(ticker).history(period="1y", interval="1d",
                                                             auto_adjust=True))
            if len(retry) >= storia_minima and (ultima_seduta(retry) or "") >= attesa:
                print(f"·· {ticker}: seduta {attesa} recuperata con retry Yahoo", file=sys.stderr)
                return retry, "yahoo"
        except Exception as e:  # noqa: BLE001
            print(f"·· {ticker}: retry Yahoo fallito ({e})", file=sys.stderr)
        return hist, price_src
    bk = backup_daily(ticker)
    if bk is None:
        print(f"·· {ticker}: seduta {attesa} persa da Yahoo, la fonte di riserva non risponde",
              file=sys.stderr)
        return _retry_yahoo()
    alt = drop_void_bars(bk[0])
    alt_seduta = ultima_seduta(alt)
    if len(alt) < storia_minima:
        print(f"·· {ticker}: {bk[1]} avrebbe la seduta ma solo {len(alt)} barre "
              f"(<{storia_minima}): tengo Yahoo, non baratto la storia per un giorno",
              file=sys.stderr)
        return _retry_yahoo()
    if not (alt_seduta and alt_seduta > adesso):
        print(f"·· {ticker}: anche {bk[1]} si ferma a {alt_seduta}: la seduta {attesa} non e' "
              f"recuperabile in questo run", file=sys.stderr)
        return _retry_yahoo()
    print(f"·· {ticker}: Yahoo fermo a {adesso} contro {attesa} gia' pubblicata → SEDUTA "
          f"RECUPERATA da {bk[1]} ({alt_seduta}, {len(alt)} barre)", file=sys.stderr)
    return alt, bk[1]


def arrotonda_alla_scala(v, prezzo):
    """Arrotonda tenendo la RISOLUZIONE dello strumento, non un numero fisso di decimali.

    ⚠⚠ NASCE DA UNA PIPELINE CADUTA. `round(atr_14, 2)` va bene su MU a 1016 $ e distrugge il
    dato su EURUSD=X a 1,16: l'ATR vero di quel cambio vale ~0,005, cioe' esattamente sul
    confine dei due decimali. Il 07/09 e' uscito 0,01, l'08/09 e' uscito 0,00 e `audit_data`
    ha alzato una violazione HARD ("atr_14=0.0 <= 0 nel payload") — giustamente, perche' in
    borsa un valore nullo non esiste. Il gate aveva ragione; a sbagliare era la scrittura.

    ⚠ Il difetto non si vedeva perche' scattava PER CASO: da che lato dell'arrotondamento
    cadeva l'ATR di un cambio decideva se la pipeline moriva o no. E' la classe v233/v349 —
    *un check che dipende dal caso invece che dalla proprieta' va rosso da solo* — qui sul
    dato invece che sul check.

    ⚠ E il segno che il valore era gia' sbagliato PRIMA di annullarsi c'era: `atr_pct` si
    calcola dall'ATR NON arrotondato e diceva 0,43%, mentre `atr_14` arrotondato diceva 0,01
    su un prezzo di 1,16 — cioe' 0,86%. Due derivazioni della stessa grandezza, una
    distrutta dall'arrotondamento e una no (classe v161/v207).
    """
    if v is None or prezzo is None or prezzo <= 0:
        return round(v, 2) if v is not None else None
    # ⚠ Sopra i 10 NON si cambia niente: due decimali su un titolo a 15 $ hanno gia' tutta la
    # risoluzione che serve, e allargarli cambierebbe valori che andavano bene. Una correzione
    # si stringe a cio' che e' rotto.
    if prezzo >= 10:  dec = 2
    elif prezzo >= 1: dec = 5
    else:             dec = 7
    return round(v, dec)


def seduta_arretrata(ticker, price_asof):
    """La seduta pubblicata ORA e' PIU' VECCHIA di quella gia' a disco? Ritorna quella vecchia.

    ⚠⚠ SUCCESSO DAVVERO, ED E' PASSATO INOSSERVATO PER ORE. Il 29/08/2026 i run delle 10:51 e
    11:24 hanno ripubblicato la seduta del 27 dopo che quattro run consecutivi avevano il 28:
    Yahoo ha servito la barra di venerdi' senza Close e `drop_void_bars` l'ha scartata — cioe'
    la pipeline ha fatto la cosa GIUSTA, ma il risultato e' che 22 strumenti su 24 sono tornati
    indietro di una seduta. MRVL da 216,62 (-10,3% sulla trimestrale) e' risalito a 241,45, il
    SOX ha recuperato il 3,6% mai avvenuto, e `macro.momentum.sp500.asof` e' passato da
    2026-08-28 a 2026-08-27. Dashboard e rapporto mostravano giovedi' credendolo l'ultimo dato.

    ⚠ QUI NON SI RATTOPPA IL PREZZO, e la scelta e' deliberata. Riportare avanti la chiusura di
    venerdi' su una riga la cui tecnica (ATR, medie, RSI, sparkline) e' calcolata SENZA quella
    barra produrrebbe una riga a due eta': esattamente la classe di incoerenza per cui esiste
    coherence_check, e il difetto che il gate valuta ha gia' pagato in v183. Il dato fetchato e'
    internamente coerente — e' solo VECCHIO. Si dichiara, e chi legge decide.

    ⚠ L'ALLARME DEVE RESTARE ACCESO, non suonare una volta sola. Se guardasse solo il
    `price_asof` del run precedente, al secondo run consecutivo arretrato quel campo porterebbe
    gia' la data vecchia e il confronto tornerebbe silenzioso — proprio mentre il sistema e'
    ancora indietro. Il 29/08/2026 la regressione e' durata almeno QUATTRO run (10:51, 11:24,
    13:40, 14:06): un allarme che suona sulla sola transizione non l'avrebbe raccontata.
    Percio' si guarda la seduta piu' RECENTE mai pubblicata per questo titolo, tenendo memoria
    anche del flag precedente."""
    massima = seduta_gia_pubblicata(ticker)
    return massima if (price_asof and massima and massima > str(price_asof)) else None


def rendimenti_log(closes):
    """I log-rendimenti giornalieri di una serie di chiusure: base unica di Sharpe, volatilita', beta e correlazioni."""
    return np.log(closes / closes.shift(1)).replace([np.inf, -np.inf], np.nan).dropna()


def rendimenti_datati(daily_ret, n=252):
    """(_ret_series, _ret_dates) di una riga: gli ultimi n log-rendimenti con le loro date. v512 — una costruzione sola
    per il giro dei titoli e per la sessione che rifa' CDS e vendite allo scoperto alla fonte (scripts/fonti_titoli.py):
    il lato azionario di quelle misure si legge sugli stessi rendimenti (v161)."""
    return ([round(float(x), 6) for x in daily_ret.tail(n)],
            [d.strftime("%Y-%m-%d") for d in daily_ret.index[-n:]])


def analisti_da(t, ticker=""):
    """Revisioni, dispersione degli utili e dei target di un titolo, da yfinance (v361). None se la fonte non porta
    niente o non risponde.
    v512 — estratta da fetch_symbol senza cambiarne una riga: la sessione dell'analisi (scripts/fonti_titoli.py) la
    rilegge ALLA FONTE all'ora dell'analisi, e la stessa domanda alla stessa fonte deve dare la stessa risposta nei
    due posti (v161). Un gate le confronta sugli stessi ingressi."""
    analisti = None
    try:
        def _riga(df, per):
            if df is None or getattr(df, "empty", True) or per not in df.index:
                return None
            return df.loc[per]

        def _n(x):
            try:
                v = float(x)
                return None if v != v else v
            except (TypeError, ValueError):
                return None

        tr = _riga(t.eps_trend, "+1y")
        tr0 = _riga(t.eps_trend, "0y")     # v517 — l'esercizio IN CORSO, dalla stessa tabella: la base del PEG
        rv = _riga(t.eps_revisions, "+1y")
        es = _riga(t.earnings_estimate, "+1y")
        pt = t.analyst_price_targets or {}
        ora = _n(tr["current"]) if tr is not None else None
        g90 = _n(tr["90daysAgo"]) if tr is not None else None
        g7 = _n(tr["7daysAgo"]) if tr is not None else None
        analisti = {
            # la TRAIETTORIA della stima sull'esercizio prossimo: e' la revisione
            "eps_ora": round(ora, 4) if ora else None,
            "eps_90g_fa": round(g90, 4) if g90 else None,
            # v400 — il FATTO accanto al rapporto: su un utile NEGATIVO il rapporto inverte il
            # senso (-4,37 / -3,42 = +28% mentre il conto peggiora), quindi chi stampa deve
            # poter guardare la differenza fra due stime e non solo la loro divisione.
            "eps_7g_fa": round(g7, 4) if g7 else None,
            # v517 — il consenso sull'esercizio IN CORSO, stessa tabella e stessa base dell'esercizio prossimo: con i
            #   due il PEG ha una crescita DICHIARATA (CEO, 30/10/2026: «aggiungere come parametro rapporto PEG»)
            "eps_anno_corrente": (round(_n(tr0["current"]), 4) if (tr0 is not None and _n(tr0["current"]) is not None)
                                  else None),
            "revisione_90g_pct": round((ora / g90 - 1) * 100, 2) if (ora and g90) else None,
            "revisione_7g_pct": round((ora / g7 - 1) * 100, 2) if (ora and g7) else None,
            # AMPIEZZA: quanti hanno alzato e quanti abbassato. Il verso conta piu' del numero.
            "su_30g": int(rv["upLast30days"]) if (rv is not None and _n(rv["upLast30days"]) is not None) else None,
            "giu_30g": int(rv["downLast30days"]) if (rv is not None and _n(rv["downLast30days"]) is not None) else None,
            # DISPERSIONE degli utili attesi: forbice larga su consenso unanime = non stanno
            # valutando la stessa azienda
            "eps_min": round(_n(es["low"]), 4) if (es is not None and _n(es["low"])) else None,
            "eps_max": round(_n(es["high"]), 4) if (es is not None and _n(es["high"])) else None,
            "eps_n": int(es["numberOfAnalysts"]) if (es is not None and _n(es["numberOfAnalysts"]) is not None) else None,
            # DISPERSIONE dei target: il minimo puo' stare SOTTO il prezzo, e la media lo nasconde
            "target_min": round(_n(pt.get("low")), 2) if _n(pt.get("low")) else None,
            "target_max": round(_n(pt.get("high")), 2) if _n(pt.get("high")) else None,
            "target_mediana": round(_n(pt.get("median")), 2) if _n(pt.get("median")) else None,
        }
        # v558 sanita': revisioni senza movimenti/analisti o con base che cambia segno
        # non sono misure utilizzabili; target resta opinion con flag se base debole.
        _mov = (analisti.get("su_30g") or 0) + (analisti.get("giu_30g") or 0)
        _flag = []
        if ((analisti.get("revisione_7g_pct") is not None or analisti.get("revisione_90g_pct") is not None)
                and (_mov == 0 or (analisti.get("eps_n") is not None and analisti["eps_n"] < 3)
                     or abs(analisti.get("revisione_7g_pct") or 0) > 50
                     or abs(analisti.get("revisione_90g_pct") or 0) > 100
                     or (ora is not None and ((g7 is not None and ora * g7 < 0) or (g90 is not None and ora * g90 < 0))))):
            analisti["revisione_7g_pct"] = None
            analisti["revisione_90g_pct"] = None
            _flag.append("revisioni EPS n.d.: base analisti/movimenti insufficiente, cambio segno o variazione anomala")
        # v575: stessa soglia app/pipeline: eps_n<=5 oppure dispersione target >3x
        _disp = (analisti["target_max"] / analisti["target_min"]
                 if analisti.get("target_max") and analisti.get("target_min") else None)
        if analisti.get("target_mediana") is not None and (
                (analisti.get("eps_n") is not None and analisti["eps_n"] <= 5)
                or (_disp is not None and _disp > 3)):
            _flag.append(f"target mediana con base debole/dispersa ({analisti.get('eps_n')} analisti"
                         + (f", dispersione max/min {_disp:.1f}x" if _disp else "")
                         + "): verificare su Investing free")
        analisti["affidabilita"] = _flag
        if not any(v is not None for k, v in analisti.items() if k != "affidabilita"):
            analisti = None
    except Exception as e:  # noqa: BLE001
        print(f"!! analisti {ticker}: {e}", file=sys.stderr)
    return analisti


def fetch_symbol(ticker, name=None, currency="USD"):
    """Quote + dati tecnici + rating + trimestrale + sparkline per un titolo."""
    ticker = TICKER_ALIAS.get(ticker.strip().upper(), ticker.strip())
    t = yf.Ticker(ticker)
    price_src = "yahoo"
    riserva_possibile = currency == "USD" and not re.search(r"[\^=]|-", ticker)
    hist = None
    if riserva_possibile and (os.environ.get("TWELVE_DATA_API_KEY")
                              or os.environ.get("TIINGO_API_KEY")):
        bk = primaria_daily(ticker)  # v560 primaria; Yahoo cross-check/fallback sotto
        if bk is not None and len(bk[0]) >= 30:
            hist, price_src = drop_void_bars(bk[0]), bk[1]
    if hist is None or hist.empty:
        hist = drop_void_bars(t.history(period="1y", interval="1d", auto_adjust=True))
        price_src = "yahoo"
    if hist.empty and riserva_possibile:
        bk = backup_daily(ticker)
        if bk is not None and len(bk[0]) >= 2:  # v563: meglio 19 barre vere che nessuna riga
            hist, price_src = drop_void_bars(bk[0]), bk[1]
            print(f"·· prezzi {ticker} da {price_src} (fallback: Yahoo senza storico)", file=sys.stderr)
    elif riserva_possibile and price_src == "yahoo":
        # ⚠⚠ IL CASO CHE MANCAVA (v384): Yahoo risponde, con un anno di barre, e ne manca UNA —
        #    l'ultima. Per un anno il piano B e' esistito senza poter scattare proprio qui.
        hist, price_src = recupera_seduta_persa(ticker, hist, price_src)
    if hist.empty:
        print(f"!! nessuno storico per {ticker}", file=sys.stderr)
        return None
    # v561: indice SEMPRE tz-naive per data di seduta. Twelve Data/Tiingo sono naive,
    # Yahoo e' tz-aware: mescolarli faceva cadere sensibilita_macro (align naive/aware).
    if getattr(hist.index, "tz", None) is not None:
        hist = hist.copy()
        hist.index = hist.index.tz_localize(None)
    closes = hist["Close"]
    # ISOLAMENTO SESSIONI: price = ULTIMA CHIUSURA REGOLARE (Adj Close, auto_adjust=True).
    # I prezzi extended-hours (preMarketPrice/postMarketPrice) vivono SOLO in "prepost" e in
    # prezzo_limite_aggiustato: MAI dentro metriche statiche (returns, ATR, mcap, covarianze).
    price = float(closes.iloc[-1])
    prev = float(closes.iloc[-2]) if len(closes) > 1 else price
    # DATA dell'ultima chiusura valida: se Yahoo ha voidato la barra odierna (drop_void_bars,
    # visto su ^KS11) il prezzo è quello del giorno PRIMA — il prompt lo deve dichiarare
    # ("[chiusura del DD/MM]") o l'LLM legge un movimento vecchio come se fosse di oggi.
    try:
        price_asof = str(closes.index[-1].date())
    except Exception:  # noqa: BLE001 — indice non-datetime (backup esotici): meglio niente che sbagliato
        price_asof = None

    # LIVE OVERRIDE v125 (punto cieco 72h): per gli strumenti che scambiano mentre Wall Street
    # è chiusa (KOSPI, BTC, futures) il prezzo mostrato è l'ULTIMO SCAMBIO LIVE, non la candela
    # giornaliera stantia. La chiusura più recente diventa il RIFERIMENTO per la variazione
    # (così il crollo asiatico -8,9% appare come tale). Le metriche statiche (ATR/returns/SMA)
    # restano sulla serie giornaliera: solo il prezzo/variazione mostrati diventano live.
    price_live = False
    if is_live_market(ticker):
        lp = live_last_price(t)
        # guardia anti-glitch (<50% dalla chiusura) + guardia anti-FALSO-LIVE (v137): un last_price
        # IDENTICO alla chiusura = mercato chiuso/feed congelato → niente override, resta la candela
        if lp is not None and abs(lp / price - 1) < 0.5 and _live_is_informative(lp, price):
            prev = price       # la chiusura più recente è il riferimento della variazione live
            price = lp
            price_asof = None   # non è una chiusura: è live
            price_live = True

    # ⚠⚠ Guardia di REGRESSIONE DI SEDUTA (v383) — vedi seduta_arretrata(). Sta QUI, dopo il
    #   live override: prima, price_asof puo' ancora essere azzerato e il confronto sarebbe
    #   fatto su una data che poi non viene pubblicata.
    arretrata_da = seduta_arretrata(ticker, price_asof)
    if arretrata_da:
        print(f"·· {ticker}: SEDUTA ARRETRATA — pubblico {price_asof}, il run precedente aveva "
              f"{arretrata_da} (barra piu' recente assente o senza chiusura)", file=sys.stderr)

    monthly = None
    try:
        mh = t.history(period="max", interval="1mo")
        ath = float(mh["High"].max())
        monthly = mh["Close"].dropna()
    except Exception:  # noqa: BLE001
        ath = float(hist["High"].max())

    # t.info fa una chiamata quoteSummary che dà 404 (rumoroso) su indici/cripto/commodity/ETF:
    # per questi NON serve (prezzo/tecnica vengono dallo storico, il nome dal config) → skip.
    info = {}
    if has_fundamentals(ticker, currency):
        try:
            info = t.info or {}
        except Exception:  # noqa: BLE001
            info = {}
    pe = sane_val(info.get("trailingPE") or info.get("forwardPE"), 0.1, 3000, f"{ticker} P/E")

    sma50 = float(closes.rolling(50).mean().iloc[-1]) if len(closes) >= 50 else None
    sma200 = float(closes.rolling(200).mean().iloc[-1]) if len(closes) >= 200 else None
    rsi = rsi14(closes)

    # Rendimenti LOGARITMICI giornalieri (12 mesi): base unica di Sharpe, volatilità, beta
    # e correlazioni. I log-return sono additivi nel tempo e non sovrastimano il rendimento
    # composto come la media aritmetica dei rendimenti semplici (bias ~ +sigma^2/2 sui titoli volatili).
    daily_ret = rendimenti_log(closes)
    sharpe_1y, sortino_1y = risk_ratios(daily_ret)
    # Finestra 6M (~126 sedute): metrica di REGIME per lo score dei RIABILITATI growth —
    # dopo un crash la finestra 12M resta contaminata dal drawdown per mesi e schiaccia
    # lo score di titoli già in recupero; il 6M misura il regime corrente. Il VETO resta sul 12M.
    sharpe_6m, sortino_6m = risk_ratios(daily_ret.tail(126))

    vol = float(hist["Volume"].iloc[-1])
    # RVol (volume relativo) su base FULL-DAY: se l'ultimo bar è di OGGI e la sessione USA è ancora
    # in corso (prima delle ~21 UTC) è PARZIALE → confrontarlo con la media giornaliera darebbe
    # sempre <1 e il flag [Volumi Anomali] non scatterebbe MAI. Uso allora l'ultima seduta COMPLETA.
    # vol==0 (tipico degli indici ^ senza volume) → RVol n.d., non 0.
    _vols = hist["Volume"].dropna()
    _now = datetime.now(timezone.utc)
    _partial = len(_vols) > 0 and _vols.index[-1].date() == _now.date() and _now.hour < 21
    _ri = -2 if (_partial and len(_vols) >= 32) else -1
    _vol_rv = float(_vols.iloc[_ri]) if len(_vols) >= abs(_ri) else 0.0
    _win = _vols.iloc[_ri - 30:_ri] if len(_vols) >= abs(_ri) + 30 else _vols.tail(30)
    vol_avg30 = float(_win.mean()) if len(_win) else 0.0
    vol_ratio = round(_vol_rv / vol_avg30, 2) if (vol_avg30 and _vol_rv > 0) else None

    # ATR(14) — Average True Range con smoothing di Wilder (EWMA alpha=1/14).
    # È la base degli stop loss dinamici del motore (2×ATR): assorbe la volatilità
    # fisiologica del titolo invece di usare percentuali fisse.
    atr_14 = None
    try:
        tr = pd.concat([
            hist["High"] - hist["Low"],
            (hist["High"] - hist["Close"].shift(1)).abs(),
            (hist["Low"] - hist["Close"].shift(1)).abs(),
        ], axis=1).max(axis=1).dropna()
        if len(tr) >= 15:
            atr_14 = float(tr.ewm(alpha=1 / 14, adjust=False).mean().iloc[-1])
    except Exception as e:  # noqa: BLE001
        print(f"!! ATR {ticker}: {e}", file=sys.stderr)

    # sparkline su più orizzonti: 1g (5m), 1 settimana, 1 mese, 3 mesi, 6 mesi, 1 anno, all
    sparks = {
        "w1": [round(float(c), 2) for c in closes.tail(5)],
        "m6": [round(float(c), 2) for c in closes.tail(126)],
        "all": [round(float(c), 2) for c in monthly] if monthly is not None and len(monthly) > 2 else [round(float(c), 2) for c in closes[::5]],
        "m1": [round(float(c), 2) for c in closes.tail(22)],
        "m3": [round(float(c), 2) for c in closes.tail(66)],
        "y1": [round(float(c), 2) for c in closes[::5]],
        "d1": [],
    }
    try:
        h1 = t.history(period="1d", interval="5m")["Close"].dropna()
        if len(h1) >= 2:
            sparks["d1"] = [round(float(c), 2) for c in h1[::2]]
    except Exception:  # noqa: BLE001
        pass

    # supporto/resistenza/performance per orizzonte (cambiano col range scelto)
    def tech_window(n):
        h = hist.tail(n)
        if h.empty:
            return None
        c0 = float(h["Close"].iloc[0]); c1 = float(h["Close"].iloc[-1])
        return {"support": round(float(h["Low"].min()), 2),
                "resistance": round(float(h["High"].max()), 2),
                "change_pct": round((c1 / c0 - 1) * 100, 2) if c0 else None}
    tech_by_range = {k: tech_window(n) for k, n in
                     (("w1", 5), ("m1", 22), ("m3", 66), ("y1", 252))}

    # prossima trimestrale (t.calendar = altra chiamata quoteSummary → skip su indici/cripto/ETF)
    earnings_date = None
    if has_fundamentals(ticker, currency):
        try:
            dates = (t.calendar or {}).get("Earnings Date") or []
            today = datetime.now(timezone.utc).date()
            future = [d for d in dates if d >= today]
            if future:
                earnings_date = min(future).isoformat()
        except Exception:  # noqa: BLE001
            pass

    # v553 — trimestrale da config: solo confermata IR sovrascrive; stimata/assente dichiarate
    _tc = trimestrale_config(ticker)
    earnings_src = "yahoo-calendar (data attesa, non confermata dall'emittente)" if earnings_date else None
    if _tc:
        if _tc.get("stato") == "confermata" and _tc.get("data"):
            earnings_date = _tc["data"]
            earnings_src = f"confermata IR: {_tc.get('fonte')} {_tc.get('url') or ''}".strip()
        elif _tc.get("stato") == "stimata":
            earnings_date = earnings_date or _tc.get("data")
            earnings_src = f"stimata non confermata IR: {_tc.get('fonte')}"
        elif _tc.get("stato") == "assente_dichiarata":
            earnings_src = f"assenza dichiarata: {_tc.get('fonte')}"
    _oggi = datetime.now(timezone.utc).date().isoformat()
    earnings_stato = ("assenza_dichiarata" if _tc and _tc.get("stato") == "assente_dichiarata" and not earnings_date
                      else "pubblicata_ex_post" if earnings_date and earnings_date < _oggi
                      else "attesa" if earnings_date else "n.d.")
    # rating analisti e target price
    rating = None
    key = info.get("recommendationKey")
    tgt = info.get("targetMeanPrice")
    if key and key != "none":
        rating = {
            "key": key,
            "n": info.get("numberOfAnalystOpinions"),
            "target": round(float(tgt), 2) if tgt else None,
            "upside_pct": round((float(tgt) / price - 1) * 100, 1) if tgt else None,
        }

    # ⚠⚠ v361 — TRE COSE DICHIARATE "TETTO STRUTTURALE" CHE ERANO GRATIS.
    # Tre revisori indipendenti hanno indicato revisioni degli utili, dispersione del consenso e
    # dispersione dei target come i buchi che piu' pesano su un mandato di crescita, e io avevo
    # risposto al CEO che erano un tetto strutturale: "richiedono una fonte dati che il sistema
    # non ha". Era falso. yfinance 1.3.0 — la libreria che questa pipeline usa gia' per tutto il
    # resto — le espone tutte e tre, dallo stesso endpoint, senza chiave e senza costo.
    # Non le ho cercate: le ho dichiarate impossibili.
    # ⚠ LA LEZIONE E' QUELLA DI TUTTA LA GIORNATA: "il sistema non ce l'ha" e' un'affermazione
    # che va VERIFICATA come qualsiasi numero. L'inventario dichiarato falso costa quanto un
    # dato sbagliato — e stavolta l'ho scritto io.
    # PERCHE' CONTANO, in ordine:
    # · le REVISIONI battono il target: il target e' vecchio quanto il suo ultimo aggiornamento,
    #   la revisione dice cosa sta cambiando adesso. Su NVDA la stima FY+1 e' passata da 12,59 a
    #   13,04 in novanta giorni, con 4 analisti al rialzo e 0 al ribasso.
    # · la DISPERSIONE dice se stanno valutando la stessa azienda: consenso 13,04 con forbice
    #   9,65-16,97 non e' un consenso, e' una media fra due tesi opposte.
    # · il MINIMO dei target su NVDA e' 180 contro un prezzo di 209: la media di 304 lo nasconde,
    #   ed e' il numero che dice quanto e' distante chi la pensa peggio.
    analisti = analisti_da(t, ticker)   # v512 — la stessa funzione che la sessione rilegge alla fonte

    # quotazione pre/after market (se la sessione la espone)
    prepost = None
    for pk, lab in (("preMarketPrice", "pre"), ("postMarketPrice", "after")):
        p = info.get(pk)
        if p:
            prepost = {"label": lab, "price": round(float(p), 2),
                       "change_pct": round((float(p) / price - 1) * 100, 2)}
            break

    eps = info.get("trailingEps")
    beta = info.get("beta")
    # IGIENE P/E: con EPS TTM negativo (azienda in perdita) un P/E positivo è privo di senso —
    # il fallback su forwardPE (riga sopra) mascherava la perdita. Obbligatoriamente n.d.
    if eps is not None and float(eps) < 0:
        pe = None

    # conto economico annuale (ricavi, utile netto, margine) + Financial Health Score
    financials = []
    if has_fundamentals(ticker, currency):
        try:
            inc = t.income_stmt
            rev_row = inc.loc["Total Revenue"] if "Total Revenue" in inc.index else None
            ni_row = inc.loc["Net Income"] if "Net Income" in inc.index else None
            if rev_row is not None and ni_row is not None:
                for col in list(inc.columns)[:5]:
                    rev, ni = rev_row.get(col), ni_row.get(col)
                    if rev and not pd.isna(rev) and ni is not None and not pd.isna(ni):
                        financials.append({"year": int(pd.Timestamp(col).year),
                                           "revenue": round(float(rev)),
                                           "net_income": round(float(ni)),
                                           "margin": round(float(ni) / float(rev) * 100, 1)})
                financials.sort(key=lambda x: x["year"])
        except Exception as e:  # noqa: BLE001
            print(f"!! financials {ticker}: {e}", file=sys.stderr)

    # BUYBACK YIELD (v138) — dal cashflow annuale già scaricabile da yfinance: riacquisti
    # netti delle emissioni / market cap. Il market cap arriva dopo (stats): qui salvo solo
    # i flussi; il rapporto si calcola nel blocco stats. Best-effort: righe assenti → None.
    _bb_repurchase, _bb_issuance = None, None
    if has_fundamentals(ticker, currency):
        try:
            cf = t.cashflow
            for _row, _dst in (("Repurchase Of Capital Stock", "rep"), ("Issuance Of Capital Stock", "iss"),
                               ("Common Stock Issuance", "iss")):
                if _row in cf.index:
                    _ser = cf.loc[_row].dropna()
                    if len(_ser):
                        _val = float(_ser.iloc[0])            # colonna più recente
                        if _dst == "rep":
                            _bb_repurchase = _val
                        elif _bb_issuance is None:
                            _bb_issuance = _val
        except Exception as e:  # noqa: BLE001
            print(f"!! cashflow {ticker}: {e}", file=sys.stderr)

    # statistiche chiave (come scheda "Più dati finanziari") + stime
    # ⚠ TUTTE INIZIALIZZATE QUI, PRIMA DEL RAMO: sono usate nel record finale, che viene
    # costruito anche per i simboli senza fondamentali (indici, futures, ETF). Vedi il gate
    # "v369 nessuna variabile del record assegnata solo dentro un ramo" in test_update_data.py.
    stats = None
    _comb = _cred = _fuori = _short = _sol = _flot = _rend = None
    if has_fundamentals(ticker, currency):
        g = info.get
        def num(*keys):
            for k in keys:
                v = g(k)
                if v is not None and not (isinstance(v, float) and math.isnan(v)):
                    return float(v)
            return None
        shares_out = num("sharesOutstanding", "impliedSharesOutstanding")
        float_sh = num("floatShares")
        stats = {
            "market_cap": num("marketCap"),
            "shares": shares_out,
            "float_shares": float_sh,
            # float_pct nullificato se >100%: impossibile (il float non può superare le azioni
            # in circolazione). Succede su multi-classe (GOOGL) e ADR (TSM) dove Yahoo restituisce
            # floatShares e sharesOutstanding in UNITÀ INCOMPATIBILI → % senza senso per l'AI.
            "float_pct": (lambda p: p if (p is not None and p <= 100) else None)(
                round(float_sh / shares_out * 100, 1) if float_sh and shares_out else None),
            "avg_volume_30d": num("averageVolume", "averageDailyVolume10Day"),
            "pe_ttm": num("trailingPE"),
            "forward_pe": num("forwardPE"),
            "eps_ttm": num("trailingEps"),
            "eps_forward": num("forwardEps"),
            "revenue_fy": num("totalRevenue"),
            "net_income_fy": num("netIncomeToCommon"),
            "revenue_growth": num("revenueGrowth"),
            "earnings_growth": num("earningsGrowth", "earningsQuarterlyGrowth"),
            "profit_margin": num("profitMargins"),
            "roe": num("returnOnEquity"),
            "debt_to_equity": num("debtToEquity"),
            "dividend_yield": div_yield_frac(num("dividendRate", "trailingAnnualDividendRate"), price, num("dividendYield")),
            "price_to_book": num("priceToBook"),
            "target_mean": num("targetMeanPrice"),
            "fcf": num("freeCashflow"),
            "gross_margin": num("grossMargins"),
            "enterprise_value": num("enterpriseValue"),
            "ev_ebitda": num("enterpriseToEbitda"),
            "peg": num("pegRatio", "trailingPegRatio"),
            "roa": num("returnOnAssets"),
            "short_float": num("shortPercentOfFloat"),
            "buyback_yield": buyback_yield_frac(_bb_repurchase, _bb_issuance, num("marketCap")),
        }
        stats = {k: (round(v, 4) if v is not None else None) for k, v in stats.items()}
        # ⚠ v365 — P/S ed EV/S. Il pacchetto diceva all'LLM che per una societa' in perdita
        # il multiplo giusto e' il price-to-sales, e poi non glielo forniva: un rimando a una
        # grandezza che non esiste, cioe' la classe che la regola C10 vieta. Il P/E su chi perde
        # non e' solo inutile, e' monotono nella direzione sbagliata (misurato: -47 -> -22 -> -11
        # mentre le perdite peggiorano), quindi il sostituto non e' un lusso.
        # ⚠ v365 — il riquadro della combustione (vedi combustione() piu' sopra)
        try:
            _comb = combustione(t, stats.get("market_cap"), stats.get("buyback_yield"))
            if _comb:
                _comb["valuta"] = g("financialCurrency") or g("currency")
        # ⚠⚠ v447 — LA VALUTA DI BILANCIO VALE PER TUTTO IL CONTO ECONOMICO, non solo per
        # combustione e credito. La regola v404 ("solo segni e rapporti, mai grandezze fra
        # titoli: SKHY pubblica in won") era stata applicata a `fcf_ttm` e NON al conto
        # economico, che pubblica RICAVI e UTILE in valore assoluto. Misurato sul pacchetto
        # vero: SKHY "ricavi 44621.6 mld" (won) e TSM "2263.9 mld" (TWD) accanto a MU
        # "30.8 mld" (dollari), senza che nessuna delle tre righe dica in che valuta e'.
        # E' la classe v412 — una correzione applicata a un ramo e non agli altri.
        # ⚠ Il campo esce SEMPRE, anche quando coincide con la valuta di quotazione: un
        # campo che c'e' solo nel caso strano costringe chi legge a dedurre dal silenzio.
        except Exception as _e:
            print(f"!! combustione {ticker}: {type(_e).__name__} {_e}", file=sys.stderr)
            _comb = None
        # ⚠ v514 — azioni in circolazione, diluizione, rotazione del flottante: un try suo, come ogni blocco
        try:
            # ⚠⚠ v515 — si chiamava _az, lo stesso nome della variabile di Altman piu' sotto: il primo run della v514
            #   ha pubblicato in «azioni» il dizionario dello Z-Score, e le schede hanno scritto «diluizione forte:
            #   nessun nome» con MSTR a +32%. Due variabili omonime con contenuti diversi (classe v393).
            _flot = flottante_e_azioni(t, hist, info, float_sh)
        except Exception as _e:
            print(f"!! azioni e flottante {ticker}: {type(_e).__name__} {_e}", file=sys.stderr)
            _flot = None
        # ⚠ v504 — la solidita' OPERATIVA (vedi solidita_operativa() piu' sopra): un try suo, come ogni blocco
        try:
            _sol = solidita_operativa(t, _comb)
            if _sol:
                _sol["valuta"] = g("financialCurrency") or g("currency")
        except Exception as _e:
            print(f"!! solidita operativa {ticker}: {type(_e).__name__} {_e}", file=sys.stderr)
            _sol = None
        # ⚠ v520 — ROIC e ROE dai bilanci, coi loro denominatori e le date (vedi rendimento_da): un try suo
        try:
            _rend = rendimento_capitale(t)
            if _rend:
                _rend["valuta"] = g("financialCurrency") or g("currency")
        except Exception as _e:
            print(f"!! rendimento del capitale {ticker}: {type(_e).__name__} {_e}", file=sys.stderr)
            _rend = None

        # ⚠ v367 — credito (al posto del CDS) e flusso fuori mercato. Ogni fonte in un try
        # suo: FINRA e' un servizio esterno, e un suo disservizio non deve far cadere il run.
        try:
            _cred = credito(t, _comb)
            if _cred:
                _cred["valuta"] = g("financialCurrency") or g("currency")
        except Exception as _e:
            print(f"!! credito {ticker}: {type(_e).__name__} {_e}", file=sys.stderr)
            _cred = None
        if not (ticker.startswith("^") or ticker.endswith("=F")):
            try:
                _fuori = fuori_mercato(ticker)
            except Exception as _e:
                print(f"!! fuori mercato {ticker}: {type(_e).__name__} {_e}", file=sys.stderr)
            try:
                _short = short_volume(ticker)
            except Exception as _e:
                print(f"!! short volume {ticker}: {type(_e).__name__} {_e}", file=sys.stderr)

        # ADR con bilanci in valuta locale → via i rapporti prezzo-vs-bilancio (unità miste)
        stats = scrub_cross_currency_stats(stats, g("financialCurrency"), g("currency"))
        # ⚠ v367 — P/S ed EV/S DOPO la ripulitura cross-currency: se i bilanci sono in valuta
        # locale e il prezzo in un'altra, revenue_fy e' gia' None e questi restano n.d. da soli.
        _mc, _rev = stats.get("market_cap"), stats.get("revenue_fy")
        _ev = stats.get("enterprise_value")
        stats["ps"] = round(_mc / _rev, 2) if (_mc and _rev and _rev > 0) else None
        stats["ev_s"] = round(_ev / _rev, 2) if (_ev and _rev and _rev > 0) else None

        # sanity: un PEG negativo (utili o crescita attesa negativi) non è usabile nei modelli → n.d.
        if stats.get("peg") is not None and stats["peg"] <= 0:
            stats["peg"] = None
        # IGIENE P/E anche nelle stats: EPS TTM < 0 → pe_ttm obbligatoriamente n.d.
        if stats.get("eps_ttm") is not None and stats["eps_ttm"] < 0:
            stats["pe_ttm"] = None
        # MULTIPLI DI VALUTAZIONE NEGATIVI = privi di senso (patrimonio netto negativo → P/B<0;
        # EBITDA negativo → EV/EBITDA<0): un "P/B -55,7×" o "EV/EBITDA -513×" (visto su CBRS) non è
        # un multiplo, è rumore. Nullati: la distress la dicono già ROE<0, margini<0 e Altman.
        for _k in ("price_to_book", "ev_ebitda"):
            if stats.get(_k) is not None and stats[_k] <= 0:
                stats[_k] = None

        # Altman Z''-Score (variante NON-MANIFATTURIERI/servizi): vedi altman_zpp e altman_voci.
        # Flag di distress del mandato: < 1.81 → [RISCHIO DEFAULT] (nota: i cutoff canonici
        # dello Z'' sono 1.1/2.6, quindi 1.81 è un flag PRUDENZIALE dentro la zona grigia).
        # ⚠⚠ v501 — dal bilancio TRIMESTRALE piu' recente, non dall'annuale: un monitor su un bilancio
        #   vecchio di un anno non monitora niente (CRWV: l'annuale era al 31/12, il trimestrale al 30/06).
        try:
            _az = altman_zpp(*altman_voci(t, _cred))
            stats.update({k: v for k, v in _az.items() if k != "altman_fuori_scala"})
            if "altman_fuori_scala" in _az:
                stats["altman_fuori_scala"] = _az["altman_fuori_scala"]
                print(f"!! altman {ticker}: Z''={_az['altman_fuori_scala']} fuori dalla banda plausibile, non pubblicato",
                      file=sys.stderr)
        except Exception as e:  # noqa: BLE001
            print(f"!! altman {ticker}: {e}", file=sys.stderr)


    # ⚠ v447 — LA TRONCATURA ERA NOSTRA, NON DELLA FONTE. L'annotazione diceva che Yahoo
    # consegnava "Taiwan Semiconductor Manu…" gia' tagliato: falso, il taglio e' queste due
    # righe. Il pacchetto apriva con "ANALISI DI TSM (Taiwan Semiconductor Manu…)" e il PASSO 0
    # ordina di cercare la societa' online senza dire per intero come si chiama — cioe' la
    # v397 sopravvissuta dentro un nostro troncamento.
    # ⚠ `longName` prima di `shortName`: e' il nome per esteso, e per gli emittenti esteri e'
    # l'unico che identifica la societa'. Il tetto sale a 64 e resta perche' `name` finisce
    # anche nelle etichette dei grafici, dove una stringa senza fine sfonda la colonna (v394).
    auto_name = (info.get("longName") or info.get("shortName") or ticker).strip()
    if len(auto_name) > 64:
        auto_name = auto_name[:63].rstrip() + "…"
    # sanity: una variazione intraday >+150% / <-80% su una large cap (>$5 mld) è un glitch API.
    # Con UNA sola barra di storico (IPO del giorno prima: visto su SKHYV) prev==price darebbe
    # uno 0% FINTO — meglio n.d. che un numero inventato (il day-2 reale era +13%).
    chg = round((price / prev - 1) * 100, 2) if len(closes) > 1 else None
    mcap = info.get("marketCap") or 0
    if chg is not None and mcap > 5e9 and not (-80 <= chg <= 150):
        global SANITY_FILTERED
        SANITY_FILTERED += 1
        print(f"!! sanity check: change_pct {chg}% scartato per {ticker} (mcap ${mcap/1e9:.0f}B)", file=sys.stderr)
        chg = None
    return {
        "ticker": ticker,
        "name": name or auto_name,
        "currency": currency,
        # v447 — la valuta in cui sono espressi RICAVI, UTILE e le voci del conto economico.
        # Diversa da `currency` per gli emittenti esteri (TSM: TWD contro un ADR in USD;
        # SKHY: KRW). Chi stampa una grandezza assoluta la nomina; chi stampa un rapporto no.
        "valuta_bilancio": (info.get("financialCurrency") or currency),
        "price_src": price_src,          # "yahoo" | "stooq" (fallback prezzi etichettato)
        "price": round(price, 2),
        "price_asof": price_asof,        # data dell'ultima chiusura valida (staleness dichiarabile)
        "price_asof_arretrata_da": arretrata_da,   # v383: seduta PIU' RECENTE che un run precedente aveva gia' pubblicato
        "price_live": price_live,        # True = ultimo scambio LIVE (KOSPI/BTC/futures fuori orario USA)
        "change_pct": chg,
        "pe": round(float(pe), 1) if pe and pe > 0 else None,
        "ath": round(ath, 2),
        "ath_dist_pct": round((price / ath - 1) * 100, 1),
        "sma200_dist_pct": round((price / sma200 - 1) * 100, 1) if sma200 else None,   # distanza % da SMA200 (price action pura)
        "sma50_dist_pct": round((price / sma50 - 1) * 100, 1) if sma50 else None,      # distanza % da SMA50 (setup TURNAROUND SQUEEZE)
        "w52_high": round(float(hist["High"].max()), 2),
        "w52_low": round(float(hist["Low"].min()), 2),
        "w52_dist_pct": round((price / float(hist["High"].max()) - 1) * 100, 1),
        # ⚠ v266 — MASSIMO E MINIMO DELLA GIORNATA, dall'ULTIMA BARRA di `hist`, non da un
        # download in piu': la tabella watchlist ha le colonne del broker del CEO, dove
        # "Massimo" vuol dire massimo di oggi. Prima quelle celle ripiegavano sul massimo a
        # 52 settimane, cioe' mostravano 207,52 accanto a un prezzo di 172,01 sotto
        # un'intestazione che dice un'altra cosa: un numero vero al posto sbagliato, che e'
        # il modo piu' silenzioso di mentire (la classe "grafico che segna una linea retta").
        "day_high": round(float(hist["High"].iloc[-1]), 2) if len(hist) else None,
        "day_low": round(float(hist["Low"].iloc[-1]), 2) if len(hist) else None,
        "support": round(float(hist["Low"].tail(20).min()), 2),
        "resistance": round(float(hist["High"].tail(20).max()), 2),
        "rsi": rsi,
        "volume": int(vol),
        "vol_ratio": vol_ratio,   # RVol full-day robusto (vedi sopra): n.d. se volume 0/assente
        "atr_14": arrotonda_alla_scala(atr_14, price) if atr_14 else None,
        "atr_pct": round(atr_14 / price * 100, 2) if atr_14 and price else None,
        "sparks": sparks,
        "earnings_date": earnings_date,
        "earnings_src": earnings_src,
        "earnings_stato": earnings_stato,
        "rating": rating,
        "analisti": analisti,   # v361 — revisioni, dispersione degli utili e dei target
        "eps": round(float(eps), 2) if eps is not None else None,
        "beta": round(float(beta), 2) if beta is not None else None,
        "sharpe_1y": sharpe_1y,
        "sortino_1y": sortino_1y,
        "sharpe_6m": sharpe_6m,          # finestra di REGIME per lo score dei riabilitati growth
        "sortino_6m": sortino_6m,
        "prepost": prepost,
        # OFFLOADING per l'LLM: prezzo di riferimento REALE per ordini limite. Se c'è un gap
        # pre/after (sessione estesa) usa QUEL prezzo; altrimenti l'ultima chiusura regolare.
        # Evita che l'AI calcoli male "chiusura + gap%" a mano.
        "prezzo_limite_aggiustato": round(float(prepost["price"]), 2) if prepost else round(price, 2),
        # ⚠⚠ v328 — IL REWARD SI MISURA DAL PREZZO CHE PAGHERESTI, NON DAL SUPPORTO.
        # Il limite era il MINIMO DELLE ULTIME 20 SEDUTE: il rapporto descriveva quindi
        # l'operazione di chi ha comprato sul minimo, non di chi compra oggi — e la differenza
        # non e' piccola. Misurato sui dati veri: MU usciva 1:1.9 mentre dal prezzo di
        # riferimento vale 0,28 (sette volte), NVDA 1:2.7 contro 0,17 (sedici volte), e su 23
        # righe su 23 lo scarto andava NELLA STESSA DIREZIONE: ottimista.
        # Non era un errore di stima, era una definizione che lusinga. Ora il denominatore e' il
        # prezzo che si pagherebbe davvero, e il campo accanto dichiara quale base e' stata usata
        # — cosi' nessuna riga puo' piu' affermare una base diversa dalla propria.
        "risk_reward": _risk_reward_str(
            round(float(prepost["price"]), 2) if prepost else round(price, 2),   # il prezzo che pagheresti
            float(hist["High"].tail(20).max()),           # target = resistenza a 20 sedute
            atr_14),
        "risk_reward_base": "prezzo esteso" if prepost else "ultima chiusura",
        # MAI il quoteType come settore ("EQUITY" non è un settore: falsava la concentrazione)
        "sector": SECTOR_OVERRIDES.get(ticker) or info.get("sector") or "Altro",
        "stats": stats,
        "combustione": _comb,   # v365 — cassa, debito, flusso operativo, capex. None se la fonte non li da'.
        "credito": _cred,       # v367 — al posto del CDS: oneri finanziari, copertura, scadenze.
        "solidita": _sol,       # v504 — ciclo di cassa, flusso dell'ultimo trimestre, utile, magazzino, azionisti.
        "azioni": _flot,        # v514 — azioni in circolazione datate, diluizione, rotazione del flottante, quotazione.
        "rendimento": _rend,    # v520 — ROIC e ROE dei 12 mesi e per esercizio, datati, coi loro denominatori.
        "fuori_mercato": _fuori,# v367 — ATS (dark pool) e OTC non-ATS per settimana, FINRA.
        "short_flusso": _short, # v367 — quota di volume venduta allo scoperto, FINRA, giornaliera.
        "tech_by_range": tech_by_range,
        "financials": financials,
        "smc": smc_analysis(hist),
        # v316 — la colonna di TradingView, calcolata da noi (richiesta del CEO)
        "tv": {k: v for k, v in (
            ("tecnica", batteria_tecnica(hist)),
            ("ohlc", barre_ohlc(hist)),
            ("performance", performance_orizzonti(hist, monthly)),
            ("stagionalita", stagionalita_titolo(monthly)),
            # ⚠ si passano le CHIUSURE, non i rendimenti: l'unita' la decide la funzione (v325)
            ("sensibilita", sensibilita_macro(closes, canali_macro()) if has_fundamentals(ticker, currency) else None),
            ("conto_trim", conto_trimestrale(t) if has_fundamentals(ticker, currency) else None),
        ) if v},
        # serie rendimenti giornalieri (uso interno per lo Sharpe di portafoglio; rimossa prima del dump)
        "_ret_series": rendimenti_datati(daily_ret)[0],
        "_ret_dates": rendimenti_datati(daily_ret)[1],
    }


def benchmark_mese():
    """La variazione a un mese dei tre benchmark della forza relativa (S&P 500, SOX, NDX), in percentuale.
    v519 — una funzione sola per portafoglio, watchlist e la lettura in sessione dell'analisi
    (scripts/fonti_titoli.py): due copie della stessa domanda divergono al primo ritocco (v161)."""
    bench_m1 = {}
    for sym, key, fb in (("^GSPC", "sp500", None), ("^SOX", "sox", "SOXX"), ("^NDX", "ndx", None)):
        h = bench_close(sym, fb)   # ^SOX flaky da IP datacenter → fallback SOXX (stessa % RS)
        bench_m1[key] = (float(h.iloc[-1]) / float(h.iloc[-22]) - 1) * 100 if (h is not None and len(h) >= 22) else None
    return bench_m1


def forza_relativa(ticker, row, bench_m1):
    """(rs_1m, rs_bench, rs_ndx_1m): la variazione a un mese della riga (dalle sparks m1) meno quella del suo benchmark
    di settore e del Nasdaq-100. v519 — estratta da fetch_equities e fetch_watchlist, che la scrivevano due volte."""
    bkey = SECTOR_BENCH.get(ticker, "sp500")
    bm1 = bench_m1.get(bkey) or bench_m1.get("sp500")
    m1 = row.get("sparks", {}).get("m1", [])
    rs_1m, rs_ndx_1m = None, None
    if len(m1) >= 2 and m1[0]:
        stk_m1 = (m1[-1] / m1[0] - 1) * 100
        if bm1 is not None:
            rs_1m = round(stk_m1 - bm1, 1)
        if bench_m1.get("ndx") is not None:
            rs_ndx_1m = round(stk_m1 - bench_m1["ndx"], 1)
    return rs_1m, bkey, rs_ndx_1m


def fetch_equities():
    # benchmark 1 mese per RS relativa (SP500, SOX, NDX)
    bench_m1 = benchmark_mese()

    rows = []
    for pos in PORTFOLIO:
        # ⚠ v254 — UN NOME MANCANTE NON PUÒ FERMARE L'INTERA ACQUISIZIONE.
        # `pos["name"]` ha sollevato KeyError su BE/SKHY/WDC/MRVL, scritte in holdings.json
        # dal diario senza il campo `name`: ogni run del CI moriva QUI, prima di scaricare un
        # solo prezzo, e data.json e' rimasto fermo a 9 posizioni per un giorno intero mentre
        # il portafoglio vero ne aveva 13. La causa e' stata corretta a monte (in app.js), ma
        # il nome e' un'ETICHETTA DA MOSTRARE: che la sua assenza abbatta la pipeline dei
        # prezzi e' una fragilita' a se' stante. Senza nome si usa il ticker.
        row = fetch_symbol(pos["ticker"], pos.get("name") or pos["ticker"])
        if not row:
            continue
        value = row["price"] * pos["qty"]
        cost = pos["pmc"] * pos["qty"]
        # RS 1M vs benchmark settoriale + RS 1M vs NDX (metro diretto del mandato)
        rs_1m, bkey, rs_ndx_1m = forza_relativa(pos["ticker"], row, bench_m1)
        row.update({
            "qty": pos["qty"], "pmc": pos["pmc"],
            # snapshot reale broker in EUR (controvalore/profitto) se fornito in config
            "bval": pos.get("bval"), "bgain": pos.get("bgain"),
            "value": round(value, 2),
            "gain": round(value - cost, 2),
            "gain_pct": round((value / cost - 1) * 100, 2),
            "rs_1m": rs_1m,
            "rs_bench": bkey,
            "rs_ndx_1m": rs_ndx_1m,
        })
        rows.append(row)
    return rows


def fetch_watchlist():
    bench_m1 = benchmark_mese()

    rows = []
    for w in WATCHLIST:
        row = fetch_symbol(w["ticker"], w.get("name"), w.get("currency", "USD"))
        if not row:
            continue
        rs_1m, bkey, rs_ndx_1m = forza_relativa(w["ticker"], row, bench_m1)
        row["rs_1m"] = rs_1m
        row["rs_bench"] = bkey
        row["rs_ndx_1m"] = rs_ndx_1m
        rows.append(row)
    return rows


URL_BTP = "https://www.borsaitaliana.it/borsa/obbligazioni/mot/btp/scheda/{isin}.html"
FONTE_BTP = "Borsa Italiana, prezzo ufficiale"


def prezzo_btp_da(html):
    """v521 — il prezzo del BTP e la SUA data dalla pagina di Borsa Italiana. La pagina scrive «Prezzo ufficiale
    101,59099 Data Pr Ufficiale 29/10/26» (misurato il 31/10/2026): il prezzo ufficiale si pubblica una volta per
    seduta del MOT, e la data dice di quale. Le altre forme (lastPrice, Ultimo prezzo) restano come ripieghi della
    pagina, e senza la data lo dicono (v396). Ritorna {"prezzo", "data", "voce"} o None.
    ⚠⚠ v522 — LA PAGINA PORTA DUE PREZZI DATATI, e il piu' recente non era quello letto. Misurato il 31/10/2026: «Prezzo
    ufficiale 101,59099 Data Pr Ufficiale 29/10/26» e «Prezzo di riferimento 101,63 Data di riferimento 30/10/2026». Il
    prezzo ufficiale esce piu' tardi: il sabato la pagina aveva quello di giovedi'. Il broker valorizza a 101,63 (la
    fotografia del 31/10: 400 x 101,63 = 40.652 €, piu' il rateo). Vale l'ULTIMO dato ufficiale con la sua data (v396):
    il piu' recente dei due; a pari data il prezzo di riferimento, quello con cui il broker valorizza. L'altro viaggia
    accanto (`altro`), e il RATEO NETTO della pagina (gli interessi maturati, al netto dell'imposta, per 100 di
    nominale) si pubblica a parte: il valore resta a corso secco, e il broker lo aggiunge al controvalore."""
    def _num(s):
        try:
            return float(s.replace(".", "").replace(",", ".")) if "," in s else float(s)
        except (TypeError, ValueError):
            return None
    txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html or ""))

    def _datato(voce, pat_p, pat_d):
        m = re.search(pat_p + r"\s*([0-9]{2,3},[0-9]{1,6})", txt)
        if not (m and _num(m.group(1))):
            return None
        d = re.search(pat_d + r"\s*([0-9]{2})/([0-9]{2})/([0-9]{2,4})", txt[m.end():m.end() + 200])
        data = None
        if d:
            aa = d.group(3) if len(d.group(3)) == 4 else "20" + d.group(3)
            try:
                data = datetime(int(aa), int(d.group(2)), int(d.group(1))).date().isoformat()
            except ValueError:
                data = None
        return {"prezzo": _num(m.group(1)), "data": data, "voce": voce}
    cand = [x for x in (_datato("prezzo di riferimento", r"Prezzo di riferimento", r"Data di riferimento"),
                        _datato("prezzo ufficiale", r"Prezzo ufficiale", r"Data Pr Ufficiale")) if x]
    if cand:
        # il piu' recente con la data; a pari data (o senza date) il primo, cioe' il prezzo di riferimento
        out = dict(max(cand, key=lambda x: (x["data"] or "", -cand.index(x))))
        altri = [x for x in cand if x["voce"] != out["voce"]]
        if altri:
            out["altro"] = altri[0]
        r = re.search(r"Rateo Netto\s*([0-9]{1,2},[0-9]{1,6})", txt)
        if r and _num(r.group(1)) is not None:
            out["rateo_netto"] = _num(r.group(1))
        return out
    for voce, pat in (("lastPrice", r'"lastPrice"\s*:\s*([0-9.]+)'),
                      ("ultimo prezzo", r"Ultimo prezzo[^0-9]{0,200}?([0-9]{2,3}[.,][0-9]{1,4})")):
        m = re.search(pat, html or "") if voce == "lastPrice" else re.search(pat, txt)
        if m and _num(m.group(1)):
            return {"prezzo": _num(m.group(1)), "data": None, "voce": voce}
    return None


def leggi_prezzo_btp(get=None):
    """La lettura di Borsa Italiana, o None col motivo su stderr. La usano la pipeline e la sessione (v161)."""
    get = get or http_get
    try:
        return prezzo_btp_da(get(URL_BTP.format(isin=BTP["isin"])).text)
    except Exception as e:  # noqa: BLE001
        print(f"!! prezzo BTP non letto da Borsa Italiana: {e}", file=sys.stderr)
        return None


def fetch_btp(prev=None, lettura="leggi"):
    """La riga del BTP. ⚠⚠ v521 — IL RIPIEGO ERA MUTO: senza Borsa Italiana il BTP valeva 103,25, un prezzo scritto
    nel codice, e la riga non lo diceva — su un titolo che entra nel denominatore della quota azionaria (v432). Ora:
    1) Borsa Italiana, col prezzo e la sua data; 2) il prezzo del run precedente, se veniva da Borsa Italiana,
    DICHIARATO riportato e con la sua data; 3) il prezzo scritto nel codice, dichiarato NON di mercato.
    `prev` e' la riga del BTP del run precedente; `lettura` la lettura gia' fatta (per i gate)."""
    letta = leggi_prezzo_btp() if lettura == "leggi" else lettura
    prev = prev if isinstance(prev, dict) else {}
    rateo = None
    if letta and letta.get("prezzo"):
        price, asof = letta["prezzo"], letta.get("data")
        rateo = letta.get("rateo_netto")      # v522 — per 100 di nominale; il valore resta a corso secco
        # v522 — la fonte nomina la voce letta: prezzo ufficiale o di riferimento, il piu' recente dei due
        src = f"Borsa Italiana, {letta.get('voce')}" if asof else f"Borsa Italiana ({letta.get('voce')}, senza data)"
    elif isinstance(prev.get("price"), (int, float)) and str(prev.get("price_src") or "").startswith("Borsa Italiana"):
        price, asof = float(prev["price"]), prev.get("price_asof")
        src = "riportato dal run precedente (Borsa Italiana non ha risposto)"
    elif (isinstance(prev.get("price"), (int, float)) and "price_src" not in prev
          and abs(float(prev["price"]) - BTP["fallback_price"]) > 1e-9):
        # uno snapshot precedente alla v521 non dichiara la fonte: un prezzo diverso da quello scritto nel codice e'
        # stato letto (era l'unico altro ramo), ma la sua data non c'e'
        price, asof = float(prev["price"]), None
        src = "riportato dal run precedente (Borsa Italiana non ha risposto; snapshot precedente alla v521, senza data)"
    else:
        price, asof = BTP["fallback_price"], None
        src = (f"RIPIEGO: {str(BTP['fallback_price']).replace('.', ',')} scritto nel codice, NON un prezzo di mercato "
               "(Borsa Italiana non ha risposto e il run precedente non ha un prezzo letto)")
        print(f"!! prezzo BTP: {src}", file=sys.stderr)
    value = BTP["nominal"] * price / 100
    cost = BTP["nominal"] * BTP["pmc"] / 100
    return {
        "ticker": BTP["ticker"], "name": BTP["name"], "isin": BTP["isin"],
        "qty": BTP["nominal"], "pmc": BTP["pmc"], "currency": "EUR",
        "bval": (BROKER or {}).get("controvalore_btp"), "bgain": (BROKER or {}).get("btp_bgain"),
        "price": round(price, 2), "price_asof": asof, "price_src": src, "change_pct": None, "rateo_netto": rateo,
        "value": round(value, 2), "gain": round(value - cost, 2),
        "gain_pct": round((value / cost - 1) * 100, 2),
        "pe": None, "ath": None, "ath_dist_pct": None, "w52_high": None, "w52_low": None,
        "day_high": None, "day_low": None, "w52_dist_pct": None,
        "support": None, "resistance": None, "rsi": None,
        "volume": None, "vol_ratio": None,
        "cedola": "4,10/4,50%",
        "sparks": {}, "earnings_date": None, "rating": None,
        "eps": None, "beta": None, "prepost": None,
        "sector": "Obbligazioni", "tech_by_range": {}, "stats": None,
        "financials": [],
    }


def _finestra_comune(a, b):
    """Ritaglia due serie [(data_iso, valore)] alla FINESTRA TEMPORALE COMUNE.

    v207 — nasce da un difetto misurato: due serie normalizzate a 100 su date di partenza
    DIVERSE non sono confrontabili, e sottrarne i valori finali non produce un "gap" ma la
    differenza fra due periodi diversi. Il caso reale era S&P su 7 settimane contro PIL su
    3 anni, pubblicato nel payload come "disaccoppiamento -3 pp".

    Ritorna (a_tagliata, b_tagliata) oppure None se non c'è sovrapposizione utilizzabile —
    e in quel caso il chiamante NON deve pubblicare il confronto. Le date FRED sono ISO,
    quindi l'ordinamento lessicografico coincide con quello cronologico.
    """
    if not a or not b:
        return None
    da, fino = max(a[0][0], b[0][0]), min(a[-1][0], b[-1][0])
    if da >= fino:
        return None
    ta = [(d, v) for d, v in a if da <= d <= fino]
    tb = [(d, v) for d, v in b if da <= d <= fino]
    if len(ta) < 2 or len(tb) < 2:
        return None
    # ⚠⚠ v349 — LO STESSO INTERVALLO NON E' LA STESSA PARTENZA, e il docstring qui sopra
    # descrive esattamente il difetto che restava vivo. Ritagliare su [da, fino] allinea la
    # FINESTRA; con due frequenze diverse le due serie hanno pero' la loro PRIMA osservazione
    # dentro quella finestra in due date diverse, e il chiamante ribasa ciascuna sul proprio
    # primo punto — cioe' di nuovo su due partenze diverse.
    # Misurato sui dati veri del 23/08/2026, ramo NDX di corp_profit:
    #   ndx_al partiva da 2021-09-01, cp_al da 2021-10-01 (l'NDX e' mensile, i profitti
    #   trimestrali) — un mese di Nasdaq in piu' che i profitti non avevano.
    #   ndx_gap pubblicato 40,1 pp · ricalcolato su base comune 27,3 pp.
    # Non era un decimale: 40,1 supera la soglia dichiarata di 40 pp, quindi worst_gap
    # prendeva l'NDX invece dell'S&P e il sistema pubblicava "Asset Inflation (driver: NDX)"
    # dove il dato allineato dice "Tensione moderata". Il numero sbagliato era quello stampato
    # in cima, con la sua etichetta.
    # Si avanza `da` alla prima data in cui ENTRAMBE hanno un'osservazione e si ritaglia di
    # nuovo: cosi' il ribasamento del chiamante parte dallo stesso mese per tutte e due.
    da2 = max(ta[0][0], tb[0][0])
    if da2 != da:
        ta = [(d, v) for d, v in ta if d >= da2]
        tb = [(d, v) for d, v in tb if d >= da2]
        if len(ta) < 2 or len(tb) < 2:
            return None
    return ta, tb


def fred_series(series_id, n=14, freq=None):
    # con FRED_API_KEY (gratuita, https://fred.stlouisfed.org/docs/api/api_key.html)
    # usa l'API ufficiale, molto più affidabile del csv pubblico
    # freq: None (nativa) | "m" mensile | "q" trimestrale (aggregazione media)
    key = os.environ.get("FRED_API_KEY")
    if key:
        fq = f"&frequency={freq}&aggregation_method=avg" if freq else ""
        r = http_get("https://api.stlouisfed.org/fred/series/observations"
                     f"?series_id={series_id}&api_key={key}&file_type=json{fq}"
                     f"&sort_order=desc&limit={n + 4}")
        obs = r.json()["observations"]
        out = []
        for o in reversed(obs):
            try:
                out.append((o["date"], float(o["value"])))
            except ValueError:
                continue
        return out[-n:]
    # v545 — SENZA CHIAVE `freq` ERA IGNORATO: il csv pubblico restituiva la frequenza nativa (per SP500, le sedute),
    # cioe' il difetto v207 rimasto vivo nel ramo che la sessione percorre. Il csv accetta la stessa aggregazione
    # dell'API (`fq`, `fas=avg`): misurato il 17/11/2026, SP500 mensile uguale al centesimo.
    fq = {"m": "&fq=Monthly&fas=avg", "q": "&fq=Quarterly&fas=avg"}.get(freq, "")
    r = http_get(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}{fq}")
    return fredgraph(r.text)[-n:]      # v511 — un parser solo per la pipeline e l'analisi (comuni.py)


# ═══ v545 — L'S&P 500 MENSILE HA DUE FORNITORI, E UNA STORIA CORTA SI DICHIARA ═════════════════════════════════════
# Il 17/11/2026, fra il run delle 00:04 UTC e quello delle 02:15, FRED ha accorciato la serie SP500 a UN ANNO (parte
# dal 17/11/2025, anche chiedendo una data d'inizio; il Dow Jones sulla stessa FRED ne ha ancora dieci). Nessun
# errore: una risposta valida, solo piu' corta. `fred_series("SP500", 64, freq="m")` ha dato 11 mesi invece di 64,
# `_finestra_comune` ha fatto il suo mestiere e il confronto con i profitti e' sceso a 2 trimestri: il gap pubblicato
# (−8 pp) misurava TRE MESI sotto l'etichetta di cinque anni, e la pagina ha perso il grafico senza dirlo. Stesso
# taglio in `decouple` (7 mesi invece di 37, con la tessera che scriveva «su 3 anni»).
# La media mensile delle chiusure giornaliere di Yahoo ^GSPC e' LA STESSA GRANDEZZA di `aggregation_method=avg`:
# misurata il 17/11/2026 sugli undici mesi che FRED da' ancora (2025-12 → 2026-10), uguale al centesimo. E' una
# seconda FONTE, non una seconda derivazione (v161).
def media_mensile(coppie, oggi):
    """[(AAAA-MM-GG, chiusura)] giornaliere → [(AAAA-MM-01, media del mese)] dei soli mesi INTERI, come fa FRED:
    il mese di `oggi` e' in formazione e non si pubblica (FRED lo lascia vuoto; v193), e il PRIMO mese della serie
    non si puo' dimostrare intero (con la serie che parte dal 17/11/2025, FRED comincia dal 2025-12)."""
    per_mese = {}
    for d, v in coppie or []:
        per_mese.setdefault(str(d)[:7], []).append(float(v))
    return [(m + "-01", round(sum(per_mese[m]) / len(per_mese[m]), 2))
            for m in sorted(per_mese)[1:] if m < str(oggi)[:7]]


def sp500_giornaliero_yahoo():
    """Le chiusure giornaliere dell'S&P 500 da Yahoo (^GSPC), dieci anni: [(AAAA-MM-GG, chiusura)]."""
    h = yf.Ticker("^GSPC").history(period="10y", interval="1d", auto_adjust=True)["Close"].dropna()
    return [(str(d.date()), float(v)) for d, v in h.items()]


FONTE_SP500_FRED = "FRED SP500"
FONTE_SP500_YAHOO = "Yahoo ^GSPC (media mensile delle chiusure)"


def _avviso_sp500(let):
    """La frase che dichiara un ripiego o una storia corta; None quando la prima fonte ha dato tutto."""
    altre = [t for t in let.get("tentate") or [] if t.get("fonte") != let.get("fonte")]

    def _una(t):
        if t.get("mesi") is None:
            return f"{t.get('fonte')} {t.get('esito')}"
        return f"{t.get('fonte')} dà {t.get('mesi')} mesi su {let.get('chiesti')} chiesti (dal {t.get('dal')})"

    if not let.get("serie"):
        return "S&P 500 mensile NON LETTO: " + "; ".join(_una(t) for t in let.get("tentate") or [])
    if not let.get("intera"):
        return (f"S&P 500 mensile, STORIA CORTA: {let.get('mesi')} mesi su {let.get('chiesti')} chiesti "
                f"(dal {let.get('dal')}, {let.get('fonte')})"
                + ("; " + "; ".join(_una(t) for t in altre) if altre else ""))
    if altre:
        return f"S&P 500 mensile da {let.get('fonte')}: " + "; ".join(_una(t) for t in altre)
    return None


def _lettura_su(let, n):
    """La stessa lettura sugli ultimi `n` mesi: una richiesta sola serve i due confronti (v161)."""
    if not let:
        return None
    serie = list(let.get("serie") or [])[-n:]
    out = dict(let, serie=serie, mesi=len(serie), chiesti=n, intera=len(serie) >= n,
               dal=serie[0][0] if serie else None)
    out["avviso"] = _avviso_sp500(out)
    return out


def sp500_mensile(n, oggi=None, letture=None):
    """La media MENSILE dell'S&P 500 sugli ultimi `n` mesi, con la fonte e la lunghezza DICHIARATE.

    Vince la prima fonte che da' TUTTI i mesi chiesti; se nessuna li da', la piu' lunga, e la lettura lo dice
    (`intera` False, `avviso` col conto di ciascuna). Una risposta che non e' mensile (piu' osservazioni nello
    stesso mese) non e' la grandezza chiesta e vale come non letta. `letture`, per i gate, e' la catena
    [(nome, funzione senza argomenti)].
    """
    oggi = oggi or datetime.now(timezone.utc).date().isoformat()
    if letture is None:
        letture = [
            (FONTE_SP500_FRED, lambda: fred_series("SP500", n, freq="m")),
            (FONTE_SP500_YAHOO, lambda: media_mensile(sp500_giornaliero_yahoo(), oggi)),
        ]
    tentate, migliore = [], None
    for nome, leggi in letture:
        try:
            serie = [(str(d), float(v)) for d, v in (leggi() or [])][-n:]
            if len({d[:7] for d, _ in serie}) != len(serie):
                raise ValueError("la risposta non e' mensile (piu' osservazioni nello stesso mese)")
        except Exception as e:  # noqa: BLE001
            tentate.append({"fonte": nome, "mesi": None, "dal": None, "esito": f"non letta ({str(e)[:120]})"})
            print(f"!! S&P 500 mensile, {nome}: {e}", file=sys.stderr)
            continue
        tentate.append({"fonte": nome, "mesi": len(serie), "dal": serie[0][0] if serie else None,
                        "esito": "storia intera" if len(serie) >= n else "storia corta"})
        if serie and (migliore is None or len(serie) > len(migliore[1])):
            migliore = (nome, serie)
        if len(serie) >= n:
            break
    nome, serie = migliore if migliore else (None, [])
    let = {"serie": serie, "fonte": nome, "mesi": len(serie), "chiesti": n, "intera": len(serie) >= n,
           "dal": serie[0][0] if serie else None, "tentate": tentate}
    let["avviso"] = _avviso_sp500(let)
    if let["avviso"]:
        print(("·· " if let["intera"] else "!! ") + let["avviso"], file=sys.stderr)
    return let


def _storia_sp500(let):
    """Cio' che il blocco pubblica della lettura: la serie no (sta gia' nel blocco, a base 100)."""
    return {k: (let or {}).get(k) for k in ("mesi", "chiesti", "intera", "dal", "avviso", "tentate")}


def blocco_decouple(sp_let, gd):
    """`macro.decouple`: S&P 500 e PIL reale sulla finestra comune, a base 100 (v207), con la fonte dell'S&P.
    None quando le due serie non hanno una finestra comune: il confronto non si pubblica."""
    al = _finestra_comune((sp_let or {}).get("serie") or [], gd)
    if not al:
        return None
    sp2, gd2 = al
    sp_base, gd_base = sp2[0][1], gd2[0][1]
    return {
        "sp500": [{"d": d, "v": round(v / sp_base * 100, 1)} for d, v in sp2],
        "gdp":   [{"d": d, "v": round(v / gd_base * 100, 1)} for d, v in gd2],
        "sp500_fonte": sp_let.get("fonte"),
        "sp500_storia": _storia_sp500(sp_let),
    }


def blocco_corp_profit(cp, sp_let, ndx_pairs):
    """`macro.corp_profit`: S&P 500 e Nasdaq 100 contro i profitti aziendali (FRED CP), a base 100.

    `cp` trimestrale grezza, `sp_let` la lettura di `sp500_mensile`, `ndx_pairs` il Nasdaq mensile o None.
    ⚠ v545 — IL GAP DELL'S&P SI PUBBLICA SOLO SULLA STORIA INTERA. Con una storia corta la finestra comune e' di
    pochi mesi, e quel numero sotto la stessa chiave si leggerebbe come il divario pluriennale (la soglia dei 40 pp
    e' pensata per cinque anni): `gap` e' None, `sp500_storia` dice perche', e il punteggio si fa sul solo Nasdaq.
    None quando non c'e' nessuno dei due confronti.
    """
    cp_raw = list(cp or [])                    # v248: l'NDX si allinea ai profitti GREZZI, non a quelli ritagliati
    sp_let = sp_let or {}
    intera = bool(sp_let.get("intera"))
    gap, sp_out, cp_out = None, [], []
    al_cp = _finestra_comune(sp_let.get("serie") or [], cp_raw)
    if al_cp:
        sp_cp, cp2 = al_cp
        cp_base, sp_base = cp2[0][1], sp_cp[0][1]
        sp_out = [{"d": d, "v": round(v / sp_base * 100, 1)} for d, v in sp_cp]
        cp_out = [{"d": d, "v": round(v / cp_base * 100, 1)} for d, v in cp2]
        if intera:
            cur_sp = round(sp_cp[-1][1] / sp_base * 100, 1)
            cur_cp = round(cp2[-1][1] / cp_base * 100, 1)
            gap = round(cur_sp - cur_cp, 1)
    # Nasdaq 100: v248 (stessa FINESTRA dei profitti, non solo stessa frequenza) e v349 (stessa PARTENZA)
    ndx_hist, ndx_gap = None, None
    if ndx_pairs and len(ndx_pairs) > 10:
        al_ndx = _finestra_comune(ndx_pairs, cp_raw)
        if al_ndx:
            ndx_al, cp_al = al_ndx
            nb, cb = ndx_al[0][1], cp_al[0][1]
            if nb and cb:
                ndx_gap = round(ndx_al[-1][1] / nb * 100 - cp_al[-1][1] / cb * 100, 1)
        # la serie per il grafico resta a base propria: disegna l'andamento, il gap NON la usa
        ndx_base_v = float(ndx_pairs[0][1])
        ndx_hist = [{"d": d, "v": round(float(v) / ndx_base_v * 100, 1)} for d, v in ndx_pairs]
    if not al_cp and ndx_gap is None:
        return None
    # score/label sul gap PEGGIORE, non sulla media (v110): un flag di rischio non si diluisce
    gaps = [g for g in (gap, ndx_gap) if g is not None]
    worst_gap = round(max(gaps), 1) if gaps else None
    if worst_gap is None:
        score, label = None, "non valutabile: storia dell'S&P 500 corta e Nasdaq 100 non letto"
    else:
        score = clamp(round(100 - max(0, worst_gap - 10) / 60 * 100))
        label = ("Asset Inflation estrema" if worst_gap > 70 else "Asset Inflation" if worst_gap > 40
                 else "Tensione moderata" if worst_gap > 20 else "Allineati")
        if gap is None:
            label += " (solo NDX: S&P 500 con storia corta)"
        elif ndx_gap is not None and ndx_gap > gap and worst_gap > 20:
            label += " (driver: NDX)"
    return {
        "sp500":   sp_out,
        "profits": cp_out,
        "ndx":     ndx_hist,
        "gap":     gap,
        "ndx_gap": ndx_gap,
        "worst_gap": worst_gap,
        "score":   score,
        "label":   label,
        "sp500_fonte": sp_let.get("fonte"),
        "sp500_storia": _storia_sp500(sp_let),
    }


# ═══ v395 — IL CALENDARIO UFFICIALE DELLE USCITE, AL POSTO DELLA PROIEZIONE ═══════════════
# Il pacchetto dichiarava da sempre "IN USCITA NELLE PROSSIME 2 SETTIMANE — TUTTE DATE STIMATE":
# le uscite macro erano proiettate dal ritardo TIPICO della fonte (CADENZA_FONTE lato pagina),
# cioe' una regola del pollice, non un appuntamento. Su un CPI la differenza fra il 13 e il 15
# decide se un'analisi e' scritta prima o dopo il dato che la smentisce.
#
# FRED pubblica il calendario VERO, e la chiave che serve la pipeline ce l'ha gia': niente
# fonte nuova, niente scraping, un'API che gia' interroghiamo per le osservazioni.
#
# ⚠ E' la stessa promozione fatta in v390 con SEC EDGAR, dove le date STIMATE di yfinance sono
# state affiancate dai depositi 8-K veri. Qui pero' non c'e' da scegliere fra due derivazioni:
# il calendario e' l'appuntamento dichiarato dall'ente, la proiezione e' una stima nostra —
# quando c'e' il primo, il secondo non serve. Quando manca, la stima resta e SI DICHIARA tale.
#
# ⚠⚠ LE SERIE `PRIMARIA:` SONO SALTATE, e non e' un dettaglio. UMich lo leggiamo dalla fonte
# primaria e FRED lo ridistribuisce con 1-2 mesi di ritardo di licenza: il calendario FRED
# descriverebbe la RIDISTRIBUZIONE, non la pubblicazione. E' letteralmente il difetto di v393,
# dove la riga UMich affermava tre cose e due erano false perche' descriveva il ripiego.
def calendario_uscite_fred(voci, quante=3):
    """Prossime date di pubblicazione DICHIARATE dal calendario FRED, per chiave indicatore.

    `voci` sono coppie (chiave, serie) — di norma STORICO_IND, cioe' la stessa tabella da cui
    esce lo storico: una corrispondenza sola, non due che possono divergere.
    Le richieste sono raggruppate per RELEASE: NFP e disoccupazione escono dallo stesso
    comunicato (Employment Situation) e le tre serie di tassi dallo stesso H.15, quindi una
    chiamata serve piu' indicatori. Senza chiave API non si indovina: si alza l'eccezione.
    """
    key = os.environ.get("FRED_API_KEY")
    if not key:
        raise RuntimeError("FRED_API_KEY assente: il calendario ufficiale passa dall'API, "
                           "il csv pubblico non lo espone")
    oggi_d = datetime.now(timezone.utc).date()
    oggi = oggi_d.isoformat()
    # ⚠ v396 — SI GUARDA ANCHE ALL'INDIETRO, e non e' un dettaglio. Il CEO ha vietato le
    # proiezioni: "solo ultimo dato ufficiale con data acquisizione e la data del prossimo
    # aggiornamento". La data in cui il dato corrente e' stato PUBBLICATO era finora una
    # nostra stima ("pubblicato ~15/08"), costruita dal ritardo tipico della fonte. Il
    # calendario la contiene davvero: e' l'ultima uscita gia' avvenuta. Chiedendo la finestra
    # all'indietro si sostituisce una stima con un fatto, invece di limitarsi a toglierla.
    da = (oggi_d - timedelta(days=200)).isoformat()
    date_per_release, nome_release, out = {}, {}, {}
    # ⚠ le righe di STORICO_IND hanno QUATTRO campi (chiave, serie, trasformazione, punti):
    # qui servono i primi due. Spacchettarne due su una riga da quattro alza ValueError e
    # avrebbe fatto morire il blocco in CI — trovato dal check con la http_get finta, non
    # leggendo il codice. E' la ragione per cui la logica si prova anche quando la fetch no.
    for riga in voci:
        chiave, serie = riga[0], riga[1]
        if str(serie).startswith("PRIMARIA:"):
            continue                      # vedi la nota qui sopra: non e' FRED a pubblicarlo
        try:
            r = http_get("https://api.stlouisfed.org/fred/series/release"
                         f"?series_id={serie}&api_key={key}&file_type=json")
            rel = (r.json().get("releases") or [None])[0]
            if not rel:
                raise ValueError("nessuna release per la serie")
            rid = int(rel["id"])
            nome_release[rid] = str(rel.get("name") or "").strip()
            if rid not in date_per_release:
                # include_release_dates_with_no_data=true e' CIO' CHE RENDE VISIBILE IL FUTURO:
                # senza, FRED restituisce solo le uscite gia' avvenute (quelle che portano dati).
                d = http_get("https://api.stlouisfed.org/fred/release/dates"
                             f"?release_id={rid}&api_key={key}&file_type=json"
                             "&include_release_dates_with_no_data=true"
                             f"&realtime_start={da}&sort_order=asc&limit=400")
                # ⚠ il taglio si rifa' anche lato nostro: `realtime_start` e' il periodo di
                # realtime dell'API, che NON e' la stessa cosa della data di uscita. Fidarsi
                # del nome di un parametro e' come fidarsi di un commento invece del calcolo.
                tutte = sorted({str(x.get("date", ""))[:10]
                                for x in d.json().get("release_dates", [])
                                if len(str(x.get("date", ""))) >= 10})
                # una serie giornaliera (H.15) ha ~140 uscite in 200 giorni: si tengono le due
                # ultime avvenute e le prossime, non tutta la storia.
                date_per_release[rid] = {
                    "passate": [x for x in tutte if x <= oggi][-2:],
                    "prossime": [x for x in tutte if x > oggi][:quante],
                }
                time.sleep(0.1)
            _d = date_per_release[rid]
            if _d["passate"] or _d["prossime"]:
                out[chiave] = {"prossime": _d["prossime"], "passate": _d["passate"],
                               "release": nome_release[rid], "release_id": rid, "serie": serie}
            time.sleep(0.1)
        except Exception as e:  # noqa: BLE001
            print(f"!! calendario FRED per {chiave} ({serie}): {e}", file=sys.stderr)
    return out


# ═══ v398 — LE NOTIZIE SUL SINGOLO TITOLO, E PERCHE' TORNANO ══════════════════════════════
# Erano state tolte in v269 e la ragione era MISURATA, non estetica: ~57 richieste RSS a ogni
# run (una ventina di feed fissi piu' una per ogni titolo seguito) per riempire un blocco che
# nessuno apriva. Quel costo qui non si ripresenta, ed e' stato misurato prima di scrivere il
# codice: UNA richiesta per ogni titolo IN POSIZIONE — tredici — che rispondono in 6,8 secondi
# su un run che ne dura novanta. E il blocco non e' piu' "un blocco che nessuno apre": finisce
# nel pacchetto del titolo, che e' quello che il CEO incolla.
#
# ⚠⚠ PERCHE' NON BASTA LA RICERCA WEB DELL'LLM, che il pacchetto gia' ordina. Perche' l'LLM
# cerca sul titolo che sta analizzando e NON CONOSCE IL LIBRO: una notizia su un altro nome del
# gruppo correlato — gli otto titoli che si muovono insieme — riguarda anche la posizione in
# esame, e quel collegamento lo puo' fare solo chi ha il libro. E' l'unica ragione per cui
# questo blocco vale il suo costo.
#
# ⚠ L'ATTRIBUZIONE VIENE DALLA FONTE, non da noi. Yahoo espone anche un feed multi-ticker che
# costerebbe UNA richiesta sola, ma restituisce le voci senza dire a quale ticker appartengono:
# per attribuirle dovremmo cercare il nome nel titolo, cioe' indovinare. Una richiesta per
# titolo costa sei secondi in piu' e toglie di mezzo un'euristica. Provato: 13/13 feed
# rispondono, 242 voci.
# ═══ v399 — LA FONTE E' CAMBIATA DOPO AVERLA PROVATA IN CI, NON PRIMA ═════════════════════
# La v398 usava il feed Yahoo per ticker. Provato nel run vero del CI: **tutti e tredici** i
# titoli sono tornati 429 — Yahoo assegna una quota per IP e quella dei runner di GitHub e'
# gia' consumata dai prezzi. Il sistema lo ha DICHIARATO ("13 su 13 NON letti") invece di
# mostrare un silenzio che si legge come "non e' successo niente", quindi la rete ha retto: ma
# una funzionalita' che dichiara sempre di non aver potuto leggere non serve a nessuno.
#
# ⚠⚠ E' la trappola v203 presa in tempo: la fetch NON era esercitabile da qui, l'ho scritto
# prima di pubblicare, e la verifica in CI ha detto che la fonte era sbagliata. Il costo e'
# stato un run; il costo di non averlo fatto sarebbe stato un blocco vuoto per sempre.
#
# Misurate quattro alternative da un IP di datacenter, che e' la condizione del CI:
#   · Nasdaq  `feed/rssoutbound?symbol=TK` → 200, 15 voci, TUTTE datate, SPECIFICHE del ticker
#   · Seeking Alpha → 200, 30 voci, ma sono analisi e opinioni piu' che notizie
#   · Google News → 200 e molte voci, ma si interroga con una STRINGA DI RICERCA: l'attribuzione
#     al titolo la dovremmo indovinare noi, ed e' precisamente cio' che non vogliamo fare
#   · Yahoo → 429, sempre
# Vince Nasdaq: l'attribuzione viene dalla FONTE, non da un'euristica nostra.
#
# ⚠ NASDAQ E' LENTO (3,1 s a titolo, misurati): tredici in fila sono 40 secondi su un run che
# ne dura novanta, cioe' +32 minuti di CI al giorno su 48 run. Quattro richieste in parallelo
# li portano a 10 secondi con lo stesso esito (13/13). Il parallelismo e' basso di proposito:
# la fonte e' gratuita e non va martellata — e' la stessa ragione per cui un 429 non si ritenta.
def news_titoli(tickers, per_titolo=6, giorni=14):
    """Titoli di notizia per ciascun ticker. Nasdaq primario, Yahoo di riserva.

    Ritorna {"per_titolo": {...}, "senza_notizie": [...], "non_letti": [...], "fonti": {...}}.
    I tre esiti restano DISTINTI perche' significano cose diverse: "nessuna notizia su questo
    titolo" e "la fonte non mi ha risposto" si leggono uguali e sono l'opposto (v389).
    ⚠ `fonti` dice CHI HA SERVITO ciascun titolo: la lezione di v393, dove la riga di UMich
    affermava tre cose false perche' descriveva il ripiego invece della fonte vera.
    """
    from concurrent.futures import ThreadPoolExecutor
    limite = datetime.now(timezone.utc) - timedelta(days=giorni)
    NOMI = {"MU":"Micron","AMD":"AMD","NVDA":"Nvidia","ANT":"Anthropic","PLTR":"Palantir",
            "CRWV":"CoreWeave","MSTR":"Strategy Bitcoin","MRVL":"Marvell","WDC":"Western Digital",
            "BE":"Bloom Energy","RGTI":"Rigetti","ORCL":"Oracle","SKHY":"SK hynix"}
    CANALI = (("Nasdaq", "https://www.nasdaq.com/feed/rssoutbound?symbol={tk}"),
              ("Yahoo Finance", "https://feeds.finance.yahoo.com/rss/2.0/headline"
                                "?s={tk}&region=US&lang=en-US"),
              ("Google News", "https://news.google.com/rss/search?q={q}+stock"
                              "&hl=en-US&gl=US&ceid=US:en"))

    def prendi(tk):
        """Ritorna (tk, voci, fonte_che_ha_servito, motivo_se_vuoto)."""
        ultimo = None
        for nome, modello in CANALI:
            try:
                # ⚠⚠ NON si usa http_get: quello ritenta TRE volte con attesa crescente, cioe'
                # martella proprio quando la fonte sta dicendo "rallenta". Un 429 non e' un
                # guasto da ritentare: e' un "non adesso" da dichiarare e da passare oltre.
                r = requests.get(modello.format(tk=urllib.parse.quote(tk), q=urllib.parse.quote(NOMI.get(tk, tk))),
                                 headers=UA, timeout=20)
                if r.status_code == 429:
                    ultimo = "429"
                    continue
                if r.status_code != 200:
                    ultimo = f"HTTP {r.status_code}"
                    continue
                voci = [v for v in voci_rss(r.text, nome, None, 25)
                        if datetime.strptime(v["quando"], "%Y-%m-%dT%H:%M:%SZ")
                           .replace(tzinfo=timezone.utc) >= limite]
                if voci:
                    voci.sort(key=lambda v: v["quando"], reverse=True)
                    return tk, voci[:per_titolo], nome, None
                ultimo = "nessuna voce nella finestra"
            except Exception as e:  # noqa: BLE001
                ultimo = type(e).__name__
        return tk, [], None, ultimo

    fuori, muti, non_letti, fonti = {}, [], [], {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        for tk, voci, fonte, motivo in pool.map(prendi, list(tickers)):
            if voci:
                fuori[tk] = voci
                fonti[tk] = fonte
            elif motivo == "nessuna voce nella finestra":
                muti.append(tk)          # la fonte ha risposto: e' un fatto sul mondo
            else:
                non_letti.append(tk)     # la fonte NON ha risposto: e' un buco nostro
    if muti or non_letti:
        print(f"   news per titolo: {len(fuori)} con voci"
              + (f", {len(muti)} senza notizie recenti ({', '.join(sorted(muti))})" if muti else "")
              + (f", {len(non_letti)} NON LETTI, nessun canale ha risposto "
                 f"({', '.join(sorted(non_letti))}): non e' assenza di notizie" if non_letti else ""))
    return {"per_titolo": fuori, "senza_notizie": sorted(muti), "non_letti": sorted(non_letti),
            "fonti": fonti, "canali": [c[0] for c in CANALI], "finestra_giorni": giorni,
            "letto_il": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}


# ═══ v398 — UN SOLO PARSER RSS, NON DUE ═══════════════════════════════════════════════════
# Le notizie per TITOLO (chieste dal CEO) leggono lo stesso formato delle notizie macro. Due
# copie dello stesso parser sono la classe che questo progetto ha gia' pagato tre volte
# (v161 usRegularSessionOpen, v207 miniDualChart, v316 la consegna del pacchetto): divergono
# al primo ritocco, e la divergenza non rompe niente — produce solo due letture diverse dello
# stesso feed. Il parser sta qui, e chi legge RSS passa da qui.
#
# ⚠ Le regole dure sono quelle gia' misurate sulle news macro e restano invariate:
#   · senza <pubDate> la voce NON entra — una notizia che non si puo' datare non si puo' pesare;
#   · un titolo sotto i 12 caratteri e' spazzatura del feed;
#   · una <description> uguale al titolo non e' un riassunto, e si scarta.
def voci_rss(testo, fonte, filtro_re=None, limite=30):
    """Estrae le voci da un feed RSS. Ritorna [] su feed vuoto: non alza, e' il chiamante
    che decide se l'assenza e' un guasto o un fatto."""
    import email.utils as _eu
    fuori = []
    for pezzo in re.findall(r"<item>(.*?)</item>", testo, re.S)[:limite]:
        tm = re.search(r"<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", pezzo, re.S)
        de = re.search(r"<description>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</description>", pezzo, re.S)
        lm = re.search(r"<link>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</link>", pezzo, re.S)
        dm = re.search(r"<pubDate>(.*?)</pubDate>", pezzo, re.S)
        if not tm or not dm:
            continue                      # senza data non entra: non si puo' pesare
        # v510 — testo_feed decodifica FINCHE' ci sono entita': Nasdaq scrive «&amp;quot;», e un giro solo
        #   lasciava «&quot;» nei titoli del brief, delle notizie e dei pacchetti
        titolo = testo_feed(tm.group(1))
        if not titolo or len(titolo) < 12:
            continue
        if filtro_re is not None and not filtro_re.search(titolo):
            continue                      # filtro per parola: dichiarato in pagina
        try:
            quando = _eu.parsedate_to_datetime(dm.group(1)).astimezone(timezone.utc)
        except Exception:  # noqa: BLE001
            continue
        rias = ""
        if de:
            rias = testo_feed(de.group(1))[:320]
            if rias.lower() == titolo.lower():
                rias = ""          # ripetere il titolo non e' un riassunto
        fuori.append({"titolo": titolo[:180], "riassunto": rias, "fonte": fonte,
                      "quando": quando.strftime("%Y-%m-%dT%H:%M:%SZ"),
                      "url": (lm.group(1).strip() if lm else "")[:400]})
    return fuori


def bls_series(series_id, n=14):
    """Fallback per le serie BLS (CPI, NFP, disoccupazione) — API pubblica v1, senza chiave."""
    r = http_get(f"https://api.bls.gov/publicAPI/v1/timeseries/data/{series_id}")
    rows = r.json()["Results"]["series"][0]["data"]
    out = []
    for x in rows:
        if not x["period"].startswith("M") or x["period"] == "M13":  # M13 = media annuale
            continue
        try:
            out.append((f"{x['year']}-{x['period'][1:]}-01", float(x["value"].replace(",", ""))))
        except ValueError:
            continue
    out.reverse()
    return out[-n:]


def dbnomics_series(code, n=14):
    """Fallback via DBnomics (BEA, OECD...)."""
    r = http_get(f"https://api.db.nomics.world/v22/series/{code}?observations=1&format=json")
    doc = r.json()["series"]["docs"][0]
    pairs = [(p, v) for p, v in zip(doc["period"], doc["value"]) if isinstance(v, (int, float))]
    return pairs[-n:]


def jgb10_yield():
    """Rendimento JGB 10 anni dal csv ufficiale del MOF giapponese (mese corrente)."""
    text = http_get("https://www.mof.go.jp/jgbs/reference/interest_rate/jgbcm.csv").content.decode("shift_jis", errors="ignore")
    last = None
    for line in text.splitlines():
        cols = line.split(",")
        # righe dati: data in era Reiwa (es. R8.6.12), 10 anni = 11ª colonna
        if len(cols) > 10 and re.match(r"^[A-Z]\d+\.\d+\.\d+$", cols[0].strip()):
            try:
                last = float(cols[10])
            except ValueError:
                continue
    if last is None:
        raise ValueError("csv MOF senza dati 10 anni")
    return last


UMICH_MONTHS = {m: i + 1 for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June",
     "July", "August", "September", "October", "November", "December"])}


def umich_series(n=2):
    """Fiducia consumatori dalla fonte PRIMARIA (sca.isr.umich.edu).

    Perché esiste: FRED distribuisce UMCSENT con 1-2 mesi di ritardo di LICENZA, quindi il
    payload mostrava al CIO una rilevazione vecchia come fosse l'ultima disponibile — e non
    è solo questione di data: nel run del 26/07/2026 FRED dava 44,8 (maggio, minimi storici)
    mentre la fonte primaria dava già 49,5 (giugno), cioè un RECUPERO del 10,5%. Un dato
    stantio che punta nella direzione opposta è peggio di un dato dichiarato mancante.
    Ritorna la stessa forma di fred_series: [(data ISO, valore), ...] in ordine cronologico.
    """
    ua = {"User-Agent": "Mozilla/5.0 (Macintosh) AppleWebKit/537.36"}
    txt = requests.get("https://www.sca.isr.umich.edu/files/tbmics.csv", headers=ua, timeout=20).text
    out = []
    for row in csv.DictReader(io.StringIO(txt)):
        raw = (row.get("ICS_ALL") or "").strip()
        mese = (row.get("Month") or "").strip()
        anno = (row.get("YYYY") or "").strip()
        if not raw or mese not in UMICH_MONTHS or not anno.isdigit():
            continue
        try:
            out.append((f"{int(anno):04d}-{UMICH_MONTHS[mese]:02d}-01", float(raw)))
        except ValueError:
            continue
    if not out:
        raise ValueError("CSV UMich senza righe valide")
    out.sort(key=lambda x: x[0])
    return out[-n:] if n else out


UMICH_HOME_URL = "https://www.sca.isr.umich.edu/"


def umich_lettura(pagina=None):
    """⚠ v510 — PRELIMINARE O DEFINITIVA, LO DICE LA FONTE. Il pacchetto scriveva sempre «questo e' il dato
    definitivo del mese indicato», fisso: vero il 24/10/2026 (il definitivo di ottobre era uscito il 23), falso nelle
    settimane fra il preliminare di meta' mese e il definitivo di fine mese. La pagina principale della fonte dichiara
    quale lettura pubblica («Preliminary Results for October 2026», «Final Results for ...»): si legge quella, e
    senza la dichiarazione non si afferma niente (v396).
    Ritorna {"lettura": "preliminare"|"definitiva", "mese": "AAAA-MM-01"}, o None se la pagina non lo dichiara."""
    if pagina is None:
        pagina = requests.get(UMICH_HOME_URL, headers={"User-Agent": "Mozilla/5.0 (Macintosh) AppleWebKit/537.36"},
                              timeout=20).text
    testo = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", pagina or ""))
    m = re.search(r"(Preliminary|Final) Results for ([A-Z][a-z]+) (\d{4})", testo)
    if not m or m.group(2) not in UMICH_MONTHS:
        return None
    return {"lettura": "definitiva" if m.group(1) == "Final" else "preliminare",
            "mese": f"{int(m.group(3)):04d}-{UMICH_MONTHS[m.group(2)]:02d}-01"}


# ⚠⚠ v393 — CHI HA SERVITO IL DATO E' PARTE DEL DATO, e finora non usciva dalla funzione.
# UMich ha una fonte primaria (sca.isr.umich.edu, che pubblica il definitivo a FINE mese) e un
# ripiego su FRED UMCSENT, che sconta 1-2 mesi di ritardo di LICENZA. Il pacchetto scriveva
# SEMPRE la seconda versione — "via FRED ... questo valore non e' l'ultimo pubblicato" — anche
# quando a servire era stata la primaria, cioe' DIFFAMAVA UN DATO FRESCO dicendo che era vecchio.
# Misurato il 30/08/2026: valore 51,7 di agosto dalla primaria, dichiarato come lettura di FRED
# vecchia di 29 giorni e non aggiornata. Un LLM reale l'ha corretto, giustamente.
# E' la stessa regola gia' applicata allo STORICO ("lo storico esce dalla stessa fonte del
# valore"): qui vale per l'etichetta e per il calendario, che dalla fonte dipendono entrambi.
FONTE_SERVITA: dict = {}


def series_fallback(label, primary, fallback=None):
    try:
        s = primary()
        FONTE_SERVITA[label] = "primaria"
        return s
    except Exception as e:  # noqa: BLE001
        print(f"!! {label}: fonte primaria ko ({e}), provo fallback", file=sys.stderr)
        if fallback is None:
            raise
        s = fallback()
        FONTE_SERVITA[label] = "ripiego"
        return s


# ═══ v395 — LA TABELLA CHIAVE→SERIE VIVE UNA VOLTA SOLA ═══════════════════════════════════
# Stava dentro fetch_macro() e serviva al solo storico. Il calendario ufficiale delle uscite
# (v395) ha bisogno ESATTAMENTE della stessa corrispondenza: quale serie FRED sta dietro a
# quale indicatore. Scriverne una seconda copia sarebbe la classe gia' pagata qui tre volte —
# MACRO_CARD_BY_PANEL che copriva 7 pannelli su 37, il registro fisso di C10, gli indici 16/17
# del red team: un elenco duplicato invecchia da solo e in silenzio.
# ⚠ Il marcatore `PRIMARIA:` non e' decorativo: dice che quel valore NON viene da FRED, quindi
# il calendario FRED descriverebbe la ridistribuzione e non la fonte — che e' precisamente
# l'errore di v393 sulla riga UMich. Chi legge questa tabella deve saltarle.
STORICO_IND = [
    # chiave     serie FRED               trasformazione  quanti punti
    ("cpi",      "CPIAUCNS",              "yoy",          60),   # grezza: lo storico segue il valore
    ("pce",      "PCEPI",                 "yoy",          60),
    ("gdp",      "A191RL1Q225SBEA",       "diretta",      24),
    ("retail",   "RSAFS",                 "mom",          60),
    ("nfp",      "PAYEMS",                "delta_k",      60),
    ("unemp",    "UNRATE",                "diretta",      60),
    ("umich",    "PRIMARIA:umich",        "diretta",      60),   # v292 — vedi nota sotto
    ("philly",   "GACDFSA066MSFRBPHI",    "diretta",      60),
    # ⚠ v295 — `curve` e `t30` NON prendono lo storico qui, ed e' un difetto che ho
    # introdotto io in v292: quelle due serie il file le aveva GIA'.
    #   · 10A-2A → `macro.curve_history` (501 punti), che `serieIndicatore` legge da un
    #     `case` dedicato: il mio storico non veniva nemmeno disegnato, era peso morto puro.
    #   · 30 anni → `macro.tassi.storico.a30` (369 punti), messo li' da v289.
    # Erano ~14KB spediti a ogni caricamento per niente, e — peggio del peso — due copie
    # della stessa serie che possono divergere quando una delle due fonti cambia finestra.
    # Prima di aggiungere una serie: cercare se il file ce l'ha gia'.
    ("curve3m",  "T10Y3M",                "diretta",     250),
    ("real10",   "DFII10",                "diretta",     250),
    ("breakeven","T10YIE",                "diretta",     250),
]
# ⚠⚠ v510 — LE DUE SERIE CHE LO STORICO PRENDE ALTROVE NON AVEVANO CALENDARIO. Il calendario ufficiale (v395) leggeva
#   la sola STORICO_IND, da cui `curve` e `t30` mancano per una ragione giusta (v295: lo storico ce l'hanno gia'), e il
#   pacchetto dichiarava «il calendario ufficiale non copre la serie» su due serie che FRED pubblica ogni giorno
#   lavorativo. Qui la corrispondenza chiave→serie: non tocca lo storico, e la leggono ANCHE i due indicatori, cosi'
#   il calendario descrive per costruzione la serie da cui esce il valore — una corrispondenza sola (v395), non due.
CALENDARIO_EXTRA = [("curve", "T10Y2Y"), ("t30", "DGS30")]
# v555 — "ppi": la serie final demand (PPIFIS) serve solo a far leggere al calendario FRED la
# data di uscita dichiarata BLS (15/12/2026 per novembre); non diventa un indicatore di pagina,
# quindi sta fuori da CALENDARIO_EXTRA, la cui invariante (v395/v510) e' che ogni chiave sia
# letta anche dal suo indicatore via SERIE_FUORI_STORICO.
CALENDARIO_SOLO_DATE = [("ppi", "PPIFIS")]
SERIE_FUORI_STORICO = dict(CALENDARIO_EXTRA)


def composito_macroquant(macro):
    """MacroQuant (riproduzione trasparente stile BCA): composito del ciclo dai fattori macro disponibili. NON e' il
    dato proprietario BCA Research.
    ⚠⚠ v508 — UNA COMPONENTE SENZA VALORE NON PUO' FAR CADERE LA PIPELINE. Il 21/10/2026 FRED non rispondeva: i
    campanelli BofA sono usciti con la percentuale nulla, «100 - None» ha sollevato TypeError fuori da ogni try, e la
    pipeline e' morta nove volte di fila per sette ore — e con lei TUTTI gli altri dati, compresa l'ondata serale dei
    CDS di quel giorno, persa per sempre (ICE non pubblica lo storico). Ora una componente entra solo se il suo valore
    e' un numero, e quelle senza si NOMINANO (v406): un composito su meno componenti si legge uguale a uno completo, e
    non lo e'."""
    mq, assenti = [], []
    for i in macro.get("indicators", []) or []:
        if i.get("impact") is None:
            continue
        v = _numero_o_none(i.get("impact"))
        if v is None:
            assenti.append(i.get("label"))
        else:
            mq.append((i.get("label"), v))

    def voce(nome, blocco, campo, f=lambda v: v):
        b = macro.get(blocco)
        if not b:
            return
        v = _numero_o_none(b.get(campo)) if isinstance(b, dict) else None
        if v is None:
            assenti.append(nome)
        else:
            mq.append((nome, f(v)))
    voce("Valutazione (Buffett)", "buffett", "score")
    voce("Segnali ribassisti BofA", "signposts", "pct", lambda v: 100 - v)
    voce("Fear & Greed", "fear_greed", "score")
    voce("Volatilità (VIX)", "vix", "value", lambda v: round(clamp(100 - v / 50 * 100)))
    voce("Rischio Credito (HY)", "credit", "score")
    voce("Smart Money (VIX+HY/IG+P/C)", "smart_money", "score")
    if not mq:
        return None
    score = round(sum(s for _, s in mq) / len(mq))
    out = {
        "score": score,
        "label": "Espansione" if score >= 60 else "Contrazione" if score <= 40 else "Rallentamento",
        "components": [{"label": l, "score": round(s)} for l, s in mq],
        "note": "Riproduzione trasparente stile BCA MacroQuant dai fattori macro pubblici "
                "(il MacroQuant ufficiale di BCA Research è proprietario e a pagamento).",
    }
    if assenti:
        out["assenti"] = assenti
    return out


def fetch_macro():
    macro = {}

    # CNN Fear & Greed (con i 7 componenti, come su cnn.com/markets/fear-and-greed)
    try:
        data = http_get("https://production.dataviz.cnn.io/index/fearandgreed/graphdata").json()
        fg = data["fear_and_greed"]
        comp_labels = {
            "market_momentum_sp500": "Momentum S&P 500",
            "stock_price_strength": "Forza dei prezzi",
            "stock_price_breadth": "Ampiezza del mercato",
            "put_call_options": "Opzioni Put/Call",
            "market_volatility_vix": "Volatilità (VIX)",
            "safe_haven_demand": "Domanda beni rifugio",
            "junk_bond_demand": "Domanda bond high yield",
        }
        comps = []
        for key, lab in comp_labels.items():
            c = data.get(key)
            if isinstance(c, dict) and c.get("rating"):
                comps.append({"label": lab, "rating": c["rating"],
                              "score": round(c["score"]) if c.get("score") is not None else None})
        # FOMO derivato: avidità + momentum recente S&P 500 (più sale forte, più FOMO)
        fomo = None
        try:
            sp = yf.Ticker("^GSPC").history(period="1mo")["Close"].dropna()
            mom = (float(sp.iloc[-1]) / float(sp.iloc[0]) - 1) * 100
            fomo = round(max(0, min(100, 0.6 * fg["score"] + 0.4 * (50 + mom * 6))))
        except Exception:  # noqa: BLE001
            fomo = round(fg["score"])
        fomo_label = "FOMO elevata" if fomo >= 70 else "FOMO moderata" if fomo >= 50 else "Nessuna FOMO"
        # ⚠ v510 — LA DATA E I BUCHI. La rilevazione la dichiara la fonte (`timestamp`): il blocco la buttava, e pagina,
        #   pacchetto e analisi non potevano dire di quando fosse il punteggio (v396). E `round(fg.get(..., 0))` scriveva
        #   0 — «paura estrema» — dove la fonte non dava il confronto: un buco non e' uno zero (v205)
        #   v511 — punteggio, data, confronti e anno vengono da comuni.fear_greed_base: la stessa derivazione dell'analisi,
        #   che legge la CNN alla fonte (scripts/fonti_dirette.py). Qui si aggiungono le componenti e la FOMO, che servono
        #   alla pagina; lo storico che non si calcola non porta via il resto (dentro fear_greed_base)
        macro["fear_greed"] = {**fear_greed_base(data), "components": comps, "fomo": fomo, "fomo_label": fomo_label}
    except Exception as e:  # noqa: BLE001
        print(f"!! fear&greed: {e}", file=sys.stderr)

    # VIX e VXN, stessa fonte e stessa forma: il VXN viveva solo nel
    # termometro (CBOE EOD, asof comune) senza una data sua accanto al VIX
    # macro (Yahoo, barra anche intraday) — date miste non dichiarate.
    # Ora entrambi portano value/asof/fonte e validate_macro flagga la
    # coppia se le barre divergono di oltre 1 seduta.
    for _chiave_vol, _simbolo_vol in (("vix", "^VIX"), ("vxn", "^VXN")):
        try:
            h = yf.Ticker(_simbolo_vol).history(period="3mo")["Close"].dropna()
            if len(h) < 1:
                raise ValueError(f"{_simbolo_vol}: nessuna barra")
            macro[_chiave_vol] = {
                "value": round(float(h.iloc[-1]), 2),
                "change_pct": (round((float(h.iloc[-1]) / float(h.iloc[-2]) - 1) * 100, 2)
                               if len(h) > 1 else None),
                "spark": [round(float(c), 2) for c in h.tail(30)],
                "asof": bar_asof(h),      # v261: la barra da cui viene, non il run
                "fonte": f"yahoo:{_simbolo_vol} history Close",
            }
        except Exception as e:  # noqa: BLE001
            print(f"!! {_chiave_vol}: {e}", file=sys.stderr)

    # FedWatch (tassi impliciti dai futures Fed Funds 30-day) — v512: il calcolo vive in fedwatch_da
    try:
        macro["fedwatch"] = fedwatch_da()
    except Exception as e:  # noqa: BLE001
        print(f"!! fedwatch: {e}", file=sys.stderr)

    # ═══ v509 — LE PROIEZIONI DEL FOMC, lette dalla Fed con la loro data ═══
    # Fuori dal try di FedWatch: un contratto non letto non deve portarsi via il dot plot, ne' il
    # contrario (v201-v204, il vicino del taglio). Non solleva mai: i tre esiti stanno nel dato.
    macro["proiezioni_fomc"] = proiezioni_fomc(
        precedente=(PREV_DATA.get("macro") or {}).get("proiezioni_fomc"))

    # Serie FRED
    def yoy(series):
        return _var_per_data(series, 12)

    def mom(series):
        return _var_per_data(series, 1)

    # impact: 0 = molto negativo per i mercati, 100 = molto positivo
    indicators = []
    try:
        # ⚠ v393 — L'ANNO SU ANNO DEL CPI SI CALCOLA SULLA SERIE GREZZA, NON SU QUELLA
        # DESTAGIONALIZZATA. Il BLS titola "prices rose X percent over the last 12 months"
        # esplicitamente *on an unadjusted basis*, ed e' il numero che stampa la stampa e che
        # un LLM trova cercando online. Misurato su luglio 2026: CPIAUCNS da' 3,36% -> "3,4%",
        # CPIAUCSL 3,30% -> "3,3%". La destagionalizzazione serve al mese su mese, dove toglie
        # il rumore stagionale; sull'anno su anno quel rumore si cancella da solo e resta solo
        # la revisione annuale dei fattori, che fa divergere il nostro numero da quello
        # pubblicato senza che nessuno dei due sia sbagliato. Ma "CPI a/a" ha UN significato
        # solo per chi legge, e va prodotto quello.
        v, d, mesi = yoy(series_fallback("cpi", lambda: fred_series("CPIAUCNS"),
                                         lambda: bls_series("CUUR0000SA0")))
        ind = {"key": "cpi", "label": "Inflazione CPI (a/a)", "value": f"{v}%", "date": d,
               "impact": round(clamp(100 - abs(v - 2) * 30))}
        if mesi != 12:
            ind["span_mesi"] = mesi
        indicators.append(ind)
    except Exception as e:  # noqa: BLE001
        print(f"!! cpi: {e}", file=sys.stderr)
    try:
        v, d, mesi = yoy(series_fallback("pce", lambda: fred_series("PCEPI"),
                                         lambda: dbnomics_series("BEA/NIPA-T20804/DPCERG-M")))
        ind = {"key": "pce", "label": "Inflazione PCE (a/a)", "value": f"{v}%", "date": d,
               "impact": round(clamp(100 - abs(v - 2) * 30))}
        if mesi != 12:
            ind["span_mesi"] = mesi
        indicators.append(ind)
    except Exception as e:  # noqa: BLE001
        print(f"!! pce: {e}", file=sys.stderr)
    try:
        s = series_fallback("gdp", lambda: fred_series("A191RL1Q225SBEA", 2),
                            lambda: dbnomics_series("BEA/NIPA-T10101/A191RL-Q", 2))
        v = s[-1][1]
        indicators.append({"key": "gdp", "label": "PIL USA (t/t ann.)", "value": f"{v}%", "date": s[-1][0],
                           "impact": round(clamp(50 + (v - 1.5) * 25))})
    except Exception as e:  # noqa: BLE001
        print(f"!! gdp: {e}", file=sys.stderr)
    try:
        v, d, mesi = mom(fred_series("RSAFS"))
        ind = {"key": "retail", "label": "Vendite al dettaglio (m/m)", "value": f"{v}%", "date": d,
               "impact": round(clamp(50 + v * 40))}
        if mesi != 1:
            ind["span_mesi"] = mesi
        indicators.append(ind)
    except Exception as e:  # noqa: BLE001
        print(f"!! retail: {e}", file=sys.stderr)
    try:
        s = series_fallback("nfp", lambda: fred_series("PAYEMS", 3),
                            lambda: bls_series("CES0000000001", 3))
        delta, _d_nfp, _mesi_nfp = delta_mensile(s)          # v511 — per data, comuni.py (lo usa anche l'analisi)
        _ind_nfp = {"key": "nfp", "label": "Non-Farm Payrolls", "value": f"{delta:+d}K", "date": _d_nfp,
                    "impact": round(clamp(50 + (delta - 100) / 4))}
        if _mesi_nfp != 1:
            _ind_nfp["span_mesi"] = _mesi_nfp
        indicators.append(_ind_nfp)
    except Exception as e:  # noqa: BLE001
        print(f"!! nfp: {e}", file=sys.stderr)
    try:
        s = series_fallback("unemp", lambda: fred_series("UNRATE", 2),
                            lambda: bls_series("LNS14000000", 2))
        v = s[-1][1]
        indicators.append({"key": "unemp", "label": "Disoccupazione", "value": f"{v}%", "date": s[-1][0],
                           "impact": round(clamp(100 - (v - 3.5) * 40))})
    except Exception as e:  # noqa: BLE001
        print(f"!! unrate: {e}", file=sys.stderr)
    try:
        s = series_fallback("umich", lambda: umich_series(2), lambda: fred_series("UMCSENT", 2))
        v = s[-1][1]
        _ind_um = {"key": "umich", "label": "Fiducia consumatori (UMich)",
                   "value": f"{v}", "date": s[-1][0],
                   # v393 — chi ha servito decide etichetta E calendario lato pagina
                   "fonte": FONTE_SERVITA.get("umich", "primaria"),
                   "impact": round(clamp((v - 40) * 1.7))}
        # v510 — la lettura (preliminare o definitiva) la dichiara la fonte primaria, e vale solo se e' dello STESSO mese
        #   del valore: una dichiarazione su un altro mese non dice niente su questo
        if _ind_um["fonte"] == "primaria":
            try:
                _lt = umich_lettura()
                if _lt and _lt["mese"] == s[-1][0]:
                    _ind_um["lettura"] = _lt["lettura"]
            except Exception as e:  # noqa: BLE001
                print(f"!! umich lettura: {e}", file=sys.stderr)
        indicators.append(_ind_um)
    except Exception as e:  # noqa: BLE001
        print(f"!! umcsent: {e}", file=sys.stderr)
    try:
        s = fred_series(SERIE_FUORI_STORICO["curve"], 1)   # spread curva 10A-2A (segnale recessione)
        v = s[-1][1]
        indicators.append({"key": "curve", "label": "Curva 10A-2A", "value": f"{v:+.2f} pp",
                           "date": s[-1][0], "impact": round(clamp(50 + v * 40))})
    except Exception as e:  # noqa: BLE001
        print(f"!! curve: {e}", file=sys.stderr)
    # ── v266 — LE SERIE CHE MANCAVANO (richiesta del CEO: 3 mesi, 30 anni, tassi reali e
    # inflazione attesa, attivita' manifatturiera). Tutte da FRED, tutte con la loro data:
    # un numero senza rilevazione qui non entra.
    try:
        s3 = fred_series("T10Y3M", 1)            # 10A-3M: la curva che la Fed guarda per la recessione
        v = s3[-1][1]
        indicators.append({"key": "curve3m", "label": "Curva 10A-3M", "value": f"{v:+.2f} pp",
                           "date": s3[-1][0], "impact": round(clamp(50 + v * 40))})
    except Exception as e:  # noqa: BLE001
        print(f"!! curve3m: {e}", file=sys.stderr)
    try:
        s30 = fred_series(SERIE_FUORI_STORICO["t30"], 1)
        v = s30[-1][1]
        # ⚠ IMPACT AL CONTRARIO degli altri: il 30 anni alto SCONTA i titoli a lunga duration.
        # Il neutro sta al 4%, e ogni punto in piu' toglie 25 punti d'impatto.
        indicators.append({"key": "t30", "label": "Treasury USA 30A", "value": f"{v:.2f}%",
                           "date": s30[-1][0], "impact": round(clamp(50 - (v - 4.0) * 25))})
    except Exception as e:  # noqa: BLE001
        print(f"!! t30: {e}", file=sys.stderr)
    try:
        sr = fred_series("DFII10", 1)            # TIPS 10A = tasso REALE, il costo del denaro al netto dell'inflazione
        v = sr[-1][1]
        indicators.append({"key": "real10", "label": "Tasso reale 10A (TIPS)", "value": f"{v:.2f}%",
                           "date": sr[-1][0], "impact": round(clamp(50 - (v - 1.0) * 25))})
    except Exception as e:  # noqa: BLE001
        print(f"!! real10: {e}", file=sys.stderr)
    try:
        sb = fred_series("T10YIE", 1)            # breakeven 10A = inflazione che il mercato SI ASPETTA
        v = sb[-1][1]
        indicators.append({"key": "breakeven", "label": "Inflazione attesa 10A (breakeven)",
                           "value": f"{v:.2f}%", "date": sb[-1][0],
                           "impact": round(clamp(100 - abs(v - 2) * 30))})
    except Exception as e:  # noqa: BLE001
        print(f"!! breakeven: {e}", file=sys.stderr)
    try:
        # ⚠ NON E' L'ISM, ED E' DETTO. L'ISM e' sotto licenza e non e' ridistribuibile: FRED lo
        # ha tolto nel 2016 e non esiste una fonte gratuita legittima. Il Philly Fed e' la stessa
        # specie di misura — indagine mensile sulla manifattura, diffusion index, pubblicata
        # PRIMA dell'ISM — e viene etichettata per quello che e'. Meglio un sostituto dichiarato
        # che un ISM inventato: e' la regola che vale per ogni altro dato di questo sistema.
        sp = fred_series("GACDFSA066MSFRBPHI", 1)
        v = sp[-1][1]
        indicators.append({"key": "philly", "label": "Manifattura Philly Fed (al posto dell'ISM)",
                           "value": f"{v:+.1f}", "date": sp[-1][0],
                           # ⚠ v271 — PENDENZA ABBASSATA, PERCHE' SATURAVA. Con 1.2 un +41,4
                           # dava 99,7 → 100, e il pacchetto lo presentava come l'indicatore
                           # PIU' FAVOREVOLE di trenta, a punteggio pieno: un'indagine di un
                           # solo distretto, vecchia di quaranta giorni, messa in cima a tutto.
                           # Un punteggio che tocca il tetto non distingue piu' "molto forte"
                           # da "fortissimo", ed e' li' che una scala smette di informare.
                           "impact": round(clamp(50 + v * 0.9))})
    except Exception as e:  # noqa: BLE001
        print(f"!! philly: {e}", file=sys.stderr)
    try:
        ch = fred_series("T10Y2Y", 520)          # ~2 anni giornalieri per il grafico storico
        macro["curve_history"] = [{"d": d, "v": v} for d, v in ch if v is not None]
    except Exception as e:  # noqa: BLE001
        print(f"!! curve_history: {e}", file=sys.stderr)

    # Analisi macro: curva dei rendimenti vs recessioni (dati storici FRED, ~35 anni)
    try:
        curve_m = fred_series("T10Y2Y", 360, freq="m")          # 10A-2A mensile
        gdp_q = fred_series("GDPC1", 150, freq="q")             # PIL reale trimestrale
        usrec_m = fred_series("USREC", 360, freq="m")           # indicatore recessione NBER (0/1)
        claims_m = fred_series("ICSA", 360, freq="m")           # sussidi disoccupazione (media mensile)
        # crescita PIL reale YoY (%)
        gdp_growth = []
        for i in range(4, len(gdp_q)):
            prev = gdp_q[i - 4][1]
            if prev:
                gdp_growth.append({"d": gdp_q[i][0], "v": round((gdp_q[i][1] / prev - 1) * 100, 2)})
        # periodi di recessione da USREC (mesi consecutivi con valore >= 0.5)
        recessions, start = [], None
        for d, v in usrec_m:
            if v >= 0.5 and start is None:
                start = d
            elif v < 0.5 and start is not None:
                recessions.append({"start": start, "end": d})
                start = None
        if start is not None:
            recessions.append({"start": start, "end": usrec_m[-1][0]})
        # UNIFICAZIONE LETTURA CURVA (v138): current_curve = ultimo valore GIORNALIERO T10Y2Y
        # (stesso numero di indicators/curve_history — prima qui c'era la MEDIA MENSILE e il
        # payload mostrava due valori diversi per la stessa grandezza, es. +0,41 vs +0,36).
        # La serie mensile resta SOLO per il modello storico shiftato (steepening/12m fa).
        try:
            cur_v = fred_series("T10Y2Y", 1)[-1][1]
        except Exception:  # noqa: BLE001 — fallback alla media mensile se il daily fallisce
            cur_v = curve_m[-1][1] if curve_m else None
        cur_m = curve_m[-1][1] if curve_m else None
        v12 = curve_m[-13][1] if len(curve_m) > 13 else None       # 12 mesi fa (media mensile)
        steepening = (cur_m is not None and v12 is not None and cur_m - v12 > 0.2)
        was_inverted = any(v < 0 for _, v in curve_m[-24:])         # invertita negli ultimi 2 anni
        # ⚠⚠ v306 — TRE SERIE LUNGHE TOLTE: NESSUNO LE DISEGNAVA. Misurato nella revisione:
        # `curve` (360 punti), `gdp_growth` (146) e `claims` (360) pesavano ~25KB in data.json
        # e non venivano rese da nessuna parte — `serieIndicatore("yield_recession")` legge
        # `macro.curve_history`, non queste. Peso spedito a ogni caricamento per niente, la
        # stessa classe del difetto trovato in v295 (due serie duplicate).
        # ⚠ GLI SCALARI RESTANO e sono nel pacchetto (curva attuale, PIL, richieste di
        # sussidio, l'etichetta): quelli servono, e toglierli sarebbe la pulizia che si porta
        # via il fatto — classe v201-v204, gia' pagata quattro volte qui.
        # ⚠ `claims` era l'unica serie di richieste di sussidio che avessimo: se un domani si
        # vuole disegnarla, si rimette QUESTA riga — non si reinventa la fonte.
        macro["yield_recession"] = {
            "recessions": recessions,
            "current_curve": round(cur_v, 2) if cur_v is not None else None,
            "curve_12m_ago": round(v12, 2) if v12 is not None else None,
            "steepening": steepening,
            "was_inverted_24m": was_inverted,
            "label": ("Irripidimento post-inversione — segnale storico di recessione entro 12 mesi"
                      if steepening and was_inverted else
                      "Curva in irripidimento" if steepening else
                      "Curva invertita — rischio recessione" if (cur_v is not None and cur_v < 0) else
                      "Curva normale"),
            "gdp_last": gdp_growth[-1]["v"] if gdp_growth else None,
            "claims_last": round(claims_m[-1][1]) if claims_m else None,
        }
    except Exception as e:  # noqa: BLE001
        print(f"!! yield_recession: {e}", file=sys.stderr)

    # Benchmarks Day % (per modulo Alpha & Benchmarking): S&P 500, Nasdaq 100, SOX
    try:
        bdays = {}
        for sym, key, fb in (("^GSPC", "sp500", None), ("^NDX", "ndx", None), ("^SOX", "sox", "SOXX")):
            hb = bench_close(sym, fb, period="5d")   # ^SOX flaky → fallback SOXX
            if hb is not None and len(hb) >= 2:
                bdays[key] = round((float(hb.iloc[-1]) / float(hb.iloc[-2]) - 1) * 100, 2)
        if bdays:
            macro["benchmarks"] = bdays
    except Exception as e:  # noqa: BLE001
        print(f"!! benchmarks: {e}", file=sys.stderr)

    # prossime pubblicazioni (cadenza tipica) + sentiment per i popup macro
    NEXT_RELEASE = {
        "cpi": "Mensile, ~metà mese (BLS) · l'inflazione bassa è positiva per i mercati",
        "pce": "Mensile, fine mese (BEA) · indicatore preferito dalla Fed",
        "gdp": "Trimestrale (BEA) · crescita >2% positiva",
        "retail": "Mensile, ~metà mese (Census) · consumi forti = economia solida",
        "nfp": "Primo venerdì del mese (BLS) · creazione posti di lavoro",
        "unemp": "Primo venerdì del mese (BLS) · disoccupazione bassa positiva",
        "umich": "Fine mese (UMich) · fiducia dei consumatori",
        "curve": "Giornaliero (FRED) · curva invertita = rischio recessione",
        "curve3m": "Giornaliero (FRED) · il tratto 10A-3M è quello che la Fed guarda per la recessione",
        "t30": "Giornaliero (FRED) · il 30 anni alto pesa sui titoli a lunga duration",
        "real10": "Giornaliero (FRED) · rendimento al netto dell'inflazione: è il vero costo del denaro",
        "breakeven": "Giornaliero (FRED) · l'inflazione che il mercato si aspetta a 10 anni",
        "philly": "Mensile, ~terza settimana (Philadelphia Fed) · sostituto dichiarato dell'ISM, che è sotto licenza",
    }
    # ⚠ v266 — UN INDICATORE SENZA CADENZA NON PARTE. Il CEO ha chiesto che ogni dato macro
    # porti quando è stato rilevato e quando si aggiorna, "affinché anche il prompt LLM capisca
    # la qualità temporale del dato e non lo interpreti come assoluto". Col .get(key, "") un
    # indicatore nuovo usciva con la cadenza VUOTA e nessuno se ne accorgeva: la regola valeva
    # solo per le serie già scritte. Ora la dimenticanza rompe il run invece di passare.
    orfani = [i["key"] for i in indicators if not NEXT_RELEASE.get(i["key"])]
    if orfani:
        raise RuntimeError(f"indicatori senza cadenza in NEXT_RELEASE: {orfani} — "
                           "ogni dato macro deve dire quando si aggiorna")
    for ind in indicators:
        ind["next_release"] = NEXT_RELEASE[ind["key"]]
    macro["indicators"] = indicators

    # Mercati di riferimento (BTC, WTI, KOSPI e Nasdaq sono in watchlist)
    markets = []
    for sym, label, fmt, decimals, suffix in [
        ("^TNX", "Treasury USA 10A", "{v:.2f}%", 2, " pp"),
        ("EURUSD=X", "EUR/USD", "{v:.4f}", 2, "%"),
        ("EURJPY=X", "EUR/JPY", "{v:.2f}", 2, "%"),
        # ⚠ v272 — RAME, PETROLIO, ORO E SOX SONO USCITI DA QUI. Il CEO: "elimina in macro
        # rame, petrolio, oro, sox perche' devono essere presenti in watchlist". Aveva
        # ragione due volte: adesso la pipeline segue la sua watchlist, quindi quei simboli
        # li scarica gia' di la' — tenerli anche qui significava scaricarli DUE VOLTE e
        # mostrarli in due posti, che e' il doppione che mi ha gia' fatto notare per il VIX.
    ]:
        try:
            h = yf.Ticker(sym).history(period="5d")["Close"].dropna()
            last, prev = float(h.iloc[-1]), float(h.iloc[-2])
            change = round(last - prev, 2) if suffix == " pp" else round((last / prev - 1) * 100, decimals)
            markets.append({"key": sym, "label": label,
                            "value": fmt.format(v=last),
                            "change_pct": change, "suffix": suffix})
        except Exception as e:  # noqa: BLE001
            print(f"!! mercato {sym}: {e}", file=sys.stderr)
    macro["markets"] = markets

    # ═══ v280 — MATERIE PRIME E SEMICONDUTTORI, COL LORO STORICO ═══════════════════════════
    # Richiesta del CEO, una per messaggio: "Semiconduttori (SOX) / rame / petrolio / oro
    # inserisci grafico storico nella tab macro".
    # ⚠ NON E' UN RITORNO INDIETRO rispetto a v272, dove li aveva fatti togliere. Allora erano
    # schede-NUMERO che duplicavano la sua watchlist ("devono essere presenti in watchlist");
    # oggi la watchlist non c'e' piu' (v275) e quello che chiede e' un'altra cosa: la SERIE nel
    # tempo. Un livello dice dov'e' il rame adesso, la curva dice se il ciclo industriale sta
    # girando — ed e' l'unica delle due che il suo broker non gli mostra accanto al prezzo.
    # ⚠ BLOCCO AUTOSUFFICIENTE, non agganciato alla watchlist: tre di questi simboli sono anche
    # in config/ui_watchlist.json e sarebbe stato piu' economico riusare quelle barre, ma allora
    # le schede macro sparirebbero il giorno in cui il CEO toglie un simbolo dalla sua lista.
    # Il quadro macro non deve dipendere da una preferenza di visualizzazione.
    materie = {}
    for chiave, sym, label, dec, unita in [
        ("sox", "^SOX", "Semiconduttori (SOX)", 0, ""),
        ("rame", "HG=F", "Rame", 3, "$/lb"),
        ("petrolio", "CL=F", "Petrolio WTI", 2, "$"),
        ("oro", "GC=F", "Oro", 0, "$/oz"),
    ]:
        try:
            h = yf.Ticker(sym).history(period="1y")["Close"].dropna()
            if len(h) < 30:
                print(f"!! materie {sym}: solo {len(h)} barre, salto", file=sys.stderr)
                continue
            # ⚠ si DIRADA a ~120 punti invece di spedirne 250: su una card larga 300px due punti
            # per pixel non si vedono, e pesano nel file che il browser scarica ogni volta.
            passo = max(1, len(h) // 120)
            storia = [{"d": d.strftime("%Y-%m-%d"), "v": round(float(v), dec if dec else 2)}
                      for d, v in list(h.items())[::passo]]
            if storia and storia[-1]["d"] != h.index[-1].strftime("%Y-%m-%d"):
                storia.append({"d": h.index[-1].strftime("%Y-%m-%d"), "v": round(float(h.iloc[-1]), dec if dec else 2)})
            ultimo, prec = float(h.iloc[-1]), float(h.iloc[-2])
            anno_min, anno_max = float(h.min()), float(h.max())
            materie[chiave] = {
                "symbol": sym, "label": label, "unita": unita,
                "value": round(ultimo, dec) if dec else round(ultimo),
                "change_pct": round((ultimo / prec - 1) * 100, 2),
                # ⚠⚠ v316 — QUESTO CAMPO SI CHIAMAVA "pct_1y" E IL COMMENTO DICEVA "posizione nel
                # range dell'anno", ma la formula calcola la VARIAZIONE a 1 anno. app.js la
                # stampava come "N° percentile dell'anno": l'oro a +31,3% in un anno veniva
                # pubblicato come "31° percentile", cioe' nel terzo BASSO del suo intervallo.
                # La lettura si INVERTE — e il semiconduttori usciva a "116° percentile", che non
                # esiste. Ora sono DUE campi con due nomi veri: la variazione e la posizione.
                "var_1y": round((ultimo / float(h.iloc[0]) - 1) * 100, 1),
                "pos_range_1y": (round((ultimo - anno_min) / (anno_max - anno_min) * 100, 1)
                                 if anno_max > anno_min else None),
                "min_1y": round(anno_min, dec) if dec else round(anno_min),
                "max_1y": round(anno_max, dec) if dec else round(anno_max),
                "history": storia,
            }
        except Exception as e:  # noqa: BLE001
            print(f"!! materie {sym}: {e}", file=sys.stderr)
    if materie:
        macro["materie"] = materie

    # v298 — ETF a dieci anni RIMOSSO su richiesta del CEO ("elimina: ETF a dieci anni").
    # Tolto anche da qui e non solo dalla pagina: 38KB in data.json che nessuno disegna
    # sono esattamente il peso morto trovato nella revisione v295. Se tornasse la scheda,
    # torna anche questo blocco — il codice sta nella storia di git, non in un commento.

    # ═══ v289 — LA CURVA DEI TASSI, DA OSSERVAZIONI PUBBLICATE ════════════════════════════
    # Il CEO: "ok ma non con dati presunti ma dati effettivi". Vincolo giusto e questo blocco lo
    # rispetta alla lettera: ogni punto e' un'OSSERVAZIONE pubblicata da FRED, con la sua data
    # vera. Niente interpolazioni, niente proiezioni, niente valori riempiti.
    # ⚠ E' l'opposto del calendario di v287, dove le date sono STIME e ogni riga lo dichiara.
    # Qui non c'e' niente da stimare: il rendimento del decennale del 12 agosto e' un numero
    # pubblicato il 12 agosto.
    #
    # ⚠ GLI ID SONO STATI VERIFICATI UNO PER UNO, non indovinati: `DGS02` — la forma che veniva
    # spontanea — restituisce HTTP 404, quello giusto e' `DGS2`. In questo progetto c'e' gia'
    # una regola su questo (v195: "un ID indovinato e scritto come se fosse certo sarebbe stato
    # peggio di un tentativo dichiarato"), e stavolta e' bastato provarli prima.
    #
    # ⚠ I BUCHI RESTANO BUCHI. Le serie giornaliere di FRED non hanno osservazioni nei giorni di
    # chiusura, e riempirli con l'ultimo valore disegnerebbe un tratto piatto che nessun mercato
    # ha fatto — cioe' un dato presunto travestito da dato. Si pubblica solo cio' che esiste.
    # ═══ v304 — NEWS MACRO: TRE FONTI, NON CINQUANTASETTE ═══════════════════════════════
    # Il CEO: "in Prossime due settimane aggiungi news inerenti tutti i dati macro (questa
    # finestra deve essere espandibile)". Le news c'erano e sono uscite in v269, ma il motivo
    # NON era che fossero inutili: erano ~57 richieste RSS a ogni run — una ventina di feed
    # fissi piu' uno per ogni titolo seguito — per riempire un blocco che nessuno apriva.
    # Qui sono TRE richieste e solo macro. Il costo che aveva fatto togliere la funzione non
    # si ripresenta.
    #
    # ⚠ SCELTE DI FONTE, MISURATE E NON PRESE DALL'ELENCO VECCHIO:
    #   · i due feed "economia/indicatori" di Investing NON espongono <pubDate>, e servono
    #     articoli vecchi (uno dava Bitcoin a 63.000). Una notizia senza data non si puo'
    #     pesare: esclusi.
    #   · Reddit e i forum restano VIETATI — la testata lo impone da quando un LLM marco'
    #     [VERIFICATO] medie mobili e target con fonte Reddit.
    #   · misurata la freschezza: Bloomberg 2h dall'ultima, CNBC finanza 5h, CNBC economia 19h
    #     (la macro esce meno spesso, non e' un difetto del feed), MarketWatch 12h.
    #
    # ⚠⚠ IL FILTRO E' UN REGISTRO DI PAROLE, quindi e' fallibile e va DICHIARATO: ogni voce
    # porta la fonte e l'ora, e la pagina scrive che sono titoli filtrati per parola chiave,
    # non una selezione redazionale. Un elenco che sembra curato quando e' automatico e' la
    # classe di difetto peggiore di questo progetto.
    # ⚠⚠ IL FILTRO LO FA LA FONTE, NON L'ELENCO DI PAROLE. Provate tre tarature: stretta,
    # scartava il PPI ("Wholesale prices were flat in July") e il deficit di bilancio; larga,
    # faceva passare "Modi Maps India's Growth Push" (per "growth") e un pezzo sulle detrazioni
    # fiscali (per "tax"). Un filtro a parole su un titolo di giornale non distingue la
    # "growth" di un'economia da quella di una societa': e' il limite dello strumento, non
    # della taratura. La strada giusta: CNBC Economia E' GIA' un feed di economia — la
    # selezione l'ha fatta una redazione, e si prende tutto. Bloomberg e MarketWatch sono
    # generalisti e passano dal filtro, che resta imperfetto e viene DICHIARATO in pagina.
    NEWS_FONTI = [
        ("CNBC Economia",  "https://search.cnbc.com/rs/search/combinedcms/view.xml?partnerId=wrss01&id=20910258", False),
        ("Bloomberg",      "https://feeds.bloomberg.com/markets/news.rss", True),
        ("MarketWatch",    "https://feeds.content.dowjones.io/public/rss/mw_topstories", True),
    ]
    # ⚠⚠ TERMINI INTERI, NON SOTTOSTRINGHE, E NIENTE `split()` SU FRASI. La prima stesura
    # spezzava "bank of japan" in tre parole: "of" diventava un termine e, cercato come
    # sottostringa, faceva passare "Hollywood Box OFfices Are Back" come notizia macro.
    # Un filtro che accetta tutto non e' un filtro — ed e' peggio di nessun filtro, perche'
    # l'elenco SEMBRA curato. Ora i termini sono frasi intere e si cercano con i confini di
    # parola: "rate" non matcha "corporate", "fed" non matcha "federated".
    NEWS_TERMINI = [
        "inflation", "cpi", "pce", "ppi", "fed", "federal reserve", "rate", "rates", "yield",
        "yields", "treasury", "treasuries", "bond", "bonds", "jobs", "payroll", "payrolls",
        "unemployment", "gdp", "economy", "economic", "recession", "tariff", "tariffs",
        "trade deficit", "ecb", "boj", "bank of japan", "powell", "fomc", "rate cut",
        "rate hike", "consumer sentiment", "retail sales", "manufacturing", "ism", "pmi",
        "housing", "dollar", "jobless", "labor market", "central bank", "monetary policy",
        # ⚠ aggiunti dopo aver guardato COSA VENIVA SCARTATO: il filtro stretto buttava via
        # "Wholesale prices were flat in July" (che e' il PPI) e "U.S. budget deficit surged"
        # (che e' politica fiscale). Un filtro si tara sui falsi negativi, non solo sui falsi
        # positivi — e i falsi negativi si vedono solo se si stampa cio' che si e' scartato.
        "wholesale prices", "producer prices", "consumer prices", "budget deficit", "deficit",
        "wages", "wage growth", "spending", "stimulus", "tax", "tariffs on", "growth",
        "slowdown", "soft landing", "hard landing", "yield curve", "credit",
        "inflazione", "tassi", "disoccupazione", "recessione", "dazi", "bce",
    ]
    NEWS_RE = re.compile(r"\b(" + "|".join(re.escape(x) for x in NEWS_TERMINI) + r")\b", re.I)
    try:
        import email.utils as _eu
        news = []
        # ⚠⚠ v421 — TRE ESITI DISTINTI, NON UNO. `fonti` elencava le fonti CONFIGURATE, quindi
        # il pacchetto scriveva "(fonti: CNBC Economia, Bloomberg, MarketWatch)" anche in un run
        # in cui MarketWatch non aveva servito NIENTE — e "letta, nessuna voce macro" e "NON
        # letta" si leggono uguali e significano l'opposto. E' esattamente il guasto della v389,
        # dove un `try/except` per-fonte ha tenuto le news macro morte per un anno senza che
        # nessuno potesse accorgersene: il job usciva 0 e l'elenco delle fonti continuava a
        # nominare quelle morte. La v399 lo ha gia' chiuso per le notizie PER TITOLO tenendo tre
        # esiti distinti; il blocco macro era rimasto indietro (classe v412, una correzione
        # applicata a un ramo e non all'altro).
        # ⚠ Il conteggio di `validate_macro` non lo prende: sorveglia l'eta' AGGREGATA, quindi
        # due fonti vive su tre tengono il totale fresco e la terza puo' morire in silenzio.
        # E' la "dodici sorveglianti e una fonte scoperta" della v389, un livello piu' sotto.
        serviti, muti, non_letti = [], [], []
        for fonte, url, filtra in NEWS_FONTI:
            try:
                r = http_get(url, timeout=15)
                testo = r.text
                prese = voci_rss(testo, fonte, NEWS_RE if filtra else None, 30)
                news.extend(prese)
                (serviti if prese else muti).append(fonte)
            except Exception as e:  # noqa: BLE001
                non_letti.append(fonte)
                print(f"!! news {fonte}: {e}", file=sys.stderr)
        # piu' recenti in cima, senza doppioni di titolo
        visti, puliti = set(), []
        for n in sorted(news, key=lambda x: x["quando"], reverse=True):
            k = n["titolo"].lower()[:60]
            if k in visti:
                continue
            visti.add(k)
            puliti.append(n)
        if puliti:
            macro["news"] = {
                "voci": puliti[:18],
                "fonti": serviti,
                "fonti_mute": muti,
                "fonti_non_lette": non_letti,
                "filtro": ("CNBC Economia entra per intero (e' gia' un feed di economia); "
                           "Bloomberg e MarketWatch passano da un filtro per termine macro, "
                           "imperfetto per costruzione"),
            }
            print(f"   news macro: {len(puliti[:18])} voci da {len(NEWS_FONTI)} fonti")
    except Exception as e:  # noqa: BLE001
        print(f"!! news macro: {e}", file=sys.stderr)

    # ═══ v390 — LE DATE DELLE TRIMESTRALI, DAL DEPOSITO E NON DA UNA STIMA ═══════════════
    # Il pacchetto pubblica `earnings_date` di yfinance dichiarandolo — correttamente — una
    # STIMA. Ma su quella stima si regge la regola piu' operativa della disciplina di rischio:
    # "quanta parte del libro riprezza nella stessa finestra di tre settimane". Una regola
    # costruita su date stimate e' una regola che si sposta da sola.
    #
    # SEC EDGAR pubblica il FATTO: l'8-K con item 2.02 ("Results of Operations and Financial
    # Condition") e' il deposito con cui la societa' comunica i risultati, e ha una data vera.
    # Gratis, senza chiave, con il solo obbligo di dichiarare uno User-Agent identificabile.
    #
    # ⚠ COSA SI PUBBLICA E COSA NO. Il deposito passato e' un fatto e si pubblica sempre. La
    # data FUTURA non esiste in EDGAR: si ricava dalla cadenza dei depositi precedenti, ed e'
    # una SECONDA STIMA, indipendente da quella di yfinance. Averne due che concordano vale
    # piu' di una sola; averne due che divergono e' informazione a sua volta.
    # ⚠⚠ E LA CADENZA SI PUBBLICA SOLO SE E' PLAUSIBILMENTE TRIMESTRALE (80-100 giorni).
    # Misurato su MSTR: deposita 8-K con item 2.02 anche FUORI dal ciclo trimestrale
    # (2025-10-06, 2025-07-07), e la mediana degli scarti crolla a 67 giorni producendo
    # un'attesa sbagliata di 24 giorni. Un numero che sembra una misura e non lo e' e' peggio
    # di nessun numero (v199): fuori banda si pubblica il deposito e si tace sull'attesa.
    # ⚠ GLI EMITTENTI ESTERI NON HANNO 8-K: SK hynix e TSMC depositano 6-K e 20-F, che non
    # hanno gli "items". Per loro EDGAR non risponde alla domanda, e va DICHIARATO invece di
    # lasciare una riga vuota che si legge come "nessuna trimestrale".
    try:
        # v522 — il giro vive in sec_edgar_da: la stessa funzione la chiama la sessione (scripts/fonti_titoli.py)
        # la lista viene dalla stessa fonte della pipeline (config/ui_watchlist.json), non
        # da un elenco scritto a mano che invecchierebbe da solo: un titolo nuovo entra qui
        # senza che nessuno se ne ricordi. Indici, cambi e future non sono societa' e finiscono
        # in `senza_cik`, che e' un esito dichiarato e non un buco.
        _, _wl_sec, _ = load_holdings()
        try:
            _pos_x = [str(p.get("ticker") or p.get("tk") or "").upper() for p in
                      (json.loads((ROOT / "config" / "posizioni.json").read_text(encoding="utf-8")).get("posizioni") or [])]
        except Exception:  # noqa: BLE001
            _pos_x = []
        _sec = sec_edgar_da(seguiti_sec(_wl_sec), posizioni=_pos_x, ua=SEC_UA)
        for _tk, _e in sorted(_sec["errori_titoli"].items()):
            print(f"!! SEC EDGAR {_tk}: {_e}", file=sys.stderr)
        if _sec["sec_calendario"]:
            macro["sec_calendario"] = _sec["sec_calendario"]
            print(f"   SEC EDGAR: {len(_sec['sec_calendario']['per_titolo'])} titoli con deposito trimestrale, "
                  f"{len(_sec['sec_calendario']['senza_8k'])} emittenti senza 8-K")
        _ds = _sec["debito_sec"]
        if _ds is not None:
            macro["debito_sec"] = _ds
            print(f"   debito SEC (XBRL): {len(_ds['per_titolo'])} titoli in archivio, letti ora {len(_ds['letti_ora'])}"
                  + (f", in attesa {len(_ds['in_attesa'])}" if _ds["in_attesa"] else "")
                  + (f", ERRORI {sorted(_ds['errori'])}" if _ds["errori"] else "")
                  + (f", esteri senza 10-Q/10-K {_ds['senza_10q']}" if _ds["senza_10q"] else ""))
        elif _sec["errore_debito"]:
            print(f"!! debito SEC (XBRL): {_sec['errore_debito']}", file=sys.stderr)
    except Exception as e:  # noqa: BLE001
        print(f"!! SEC EDGAR: {e}", file=sys.stderr)

    # ── v395: il calendario UFFICIALE delle uscite macro (vedi calendario_uscite_fred) ──
    # ⚠ Il fallimento e' RUMOROSO e sorvegliato da validate_macro: una fonte che nessun check
    # guarda puo' morire il giorno in cui nasce, ed e' costato la vita intera alle news (v389).
    try:
        _cal = calendario_uscite_fred(STORICO_IND + CALENDARIO_EXTRA + CALENDARIO_SOLO_DATE)
        if _cal:
            macro["calendario_uscite"] = {
                "per_chiave": _cal,
                "fonte": "FRED release calendar (api.stlouisfed.org/fred/release/dates)",
                "letto_il": datetime.now(timezone.utc).date().isoformat(),
            }
            print(f"   calendario FRED: {len(_cal)} indicatori con data di uscita CONFERMATA")
        else:
            # v508 — dalla v396 il sistema non proietta piu' nessuna data: senza calendario la prossima uscita e'
            #   «dato non disponibile». Questi messaggi dicevano il contrario («resta la proiezione»), ed e' la frase che
            #   si legge proprio il giorno in cui FRED non risponde (21/10/2026)
            print("!! calendario FRED: nessuna data restituita — le prossime uscite macro sono 'dato non disponibile' "
                  "(nessuna data proiettata, v396)", file=sys.stderr)
    except Exception as e:  # noqa: BLE001
        print(f"!! calendario FRED: {e} — le prossime uscite macro sono 'dato non disponibile' (nessuna data "
              "proiettata, v396)", file=sys.stderr)

    # ═══ v309 — STAGIONALITA' DEL NASDAQ 100 E CICLO ELETTORALE ═════════════════════════
    # Il CEO: "reinserisci scheda macro per stagionalita' mensile nasdaq100 e se puoi aggiungi
    # anche variabile in concomitanza di elezioni midterm (valuta tu come strutturarlo)".
    # STRUTTURA SCELTA: due serie sullo stesso asse dei dodici mesi — la media di TUTTI gli
    # anni e quella dei soli anni di MIDTERM — piu' la dispersione (peggiore e migliore) e la
    # percentuale di mesi positivi. Il confronto e' il punto: da solo "ottobre +1,7%" non dice
    # niente, "ottobre +1,7% su tutti gli anni ma +3,9% negli anni di midterm, 80% positivi"
    # dice qualcosa di specifico su QUESTO anno.
    #
    # ⚠⚠ IL CAMPIONE E' DIECI ANNI E VA GRIDATO, NON SCRITTO IN NOTA. Dieci osservazioni per
    # mese sono pochissime: la dispersione di ottobre va da -8,7% a +18,9%, cioe' la media
    # +3,9% e' una media fra esiti opposti. Questo progetto ha gia' tolto un motore predittivo
    # con SETTE segnali maturati (v200, hit-rate 29%): una statistica su dieci casi si pubblica
    # con la sua incertezza accanto o non si pubblica.
    # ⚠ L'ANNO IN CORSO E' ESCLUSO dal campione storico: usare il 2026 per descrivere il 2026
    # sarebbe circolare. Il ciclo si conta cosi': anno 1 = post-elezione, anno 2 = MIDTERM,
    # anno 3 = pre-elezione, anno 4 = elezione presidenziale. Il 2026 e' un anno 2.
    try:
        ndx = yf.Ticker("^NDX").history(period="max", interval="1mo", auto_adjust=True)["Close"].dropna()
        if len(ndx) > 120:
            rend = ndx.pct_change().dropna() * 100
            anno_ora = datetime.now(timezone.utc).year
            per_mese = {m: {"tutti": [], "midterm": []} for m in range(1, 13)}
            for ts, v in rend.items():
                if ts.year >= anno_ora:
                    continue                      # l'anno in corso non descrive se stesso
                per_mese[ts.month]["tutti"].append(float(v))
                if ((ts.year - 1) % 4) + 1 == 2:  # anno di midterm
                    per_mese[ts.month]["midterm"].append(float(v))
            mesi = []
            for m in range(1, 13):
                t, mid = per_mese[m]["tutti"], per_mese[m]["midterm"]
                if not t:
                    continue
                voce = {"mese": m, "media": round(sum(t) / len(t), 2), "n": len(t)}
                if len(mid) >= 5:                 # sotto cinque osservazioni non si pubblica una media
                    voce.update({
                        "media_mid": round(sum(mid) / len(mid), 2),
                        "n_mid": len(mid),
                        "pos_mid": round(sum(1 for x in mid if x > 0) / len(mid) * 100),
                        "peggio_mid": round(min(mid), 1),
                        "meglio_mid": round(max(mid), 1),
                    })
                mesi.append(voce)
            anni_mid = sorted({ts.year for ts in rend.index
                               if ts.year < anno_ora and ((ts.year - 1) % 4) + 1 == 2})
            macro["stagionalita_ndx"] = {
                "mesi": mesi,
                "dal": int(rend.index[0].year), "al": anno_ora - 1,
                "anni_midterm": anni_mid,
                "ciclo_ora": ((anno_ora - 1) % 4) + 1,
                "mese_ora": datetime.now(timezone.utc).month,
                "fonte": "^NDX, barre mensili (yfinance, auto_adjust)",
            }
            print(f"   stagionalita' NDX: {len(mesi)} mesi, {len(anni_mid)} anni di midterm nel campione")
    except Exception as e:  # noqa: BLE001
        print(f"!! stagionalita' NDX: {e}", file=sys.stderr)

    # ═══ v292 — LO STORICO DEI 13 INDICATORI: LA TRAIETTORIA, NON SOLO IL PUNTO ═══════════
    # Il CEO: "possiamo ottenere i dati macro con la stessa logica del VIX nel box TradingView?".
    # Da TradingView no — misurato: i simboli ECONOMICS:* (USIRYY, USNFP, USUR, USGDPQQ, USCCI,
    # USRSMM) rispondono tutti "disponibile solo su TradingView", col VIX che rende nella stessa
    # pagina come controllo. Ma la FORMA si puo' dare lo stesso, con i nostri dati, e questa e'
    # la parte che mancava: le schede macro cadevano sulla "scala con le zone" di v272 non per
    # scelta grafica, ma perche' NON C'ERA UNA SERIE — un solo valore non fa una linea.
    #
    # ⚠⚠ IL GRAFICO DEVE MOSTRARE LA STESSA GRANDEZZA DEL TITOLO. Se la scheda dice "CPI 3,5%
    # a/a", la linea dev'essere l'a/a: disegnare l'indice CPIAUCSL (che sale da sempre, per
    # costruzione) sotto un titolo che parla di variazione annua e' un grafico che dice il falso
    # senza rompersi — la classe di difetto v205, gia' costata una volta. Percio' ogni serie
    # porta la SUA trasformazione, la stessa che produce il numero in evidenza.
    #
    # ⚠ I punti sono OSSERVAZIONI pubblicate, come per la curva dei tassi: niente riempimenti,
    # niente interpolazioni. Dove la fonte non ha pubblicato, non c'e' punto.
    per_chiave = {i.get("key"): i for i in indicators}
    for chiave, sid, modo, quanti in STORICO_IND:
        ind = per_chiave.get(chiave)
        if not ind:
            continue
        try:
            # yoy serve 12 osservazioni in piu', mom e delta ne servono 1: si chiede il margine
            extra = 13 if modo == "yoy" else (2 if modo in ("mom", "delta_k") else 1)
            # ⚠⚠ UMICH VIENE DALLA FONTE PRIMARIA, NON DA FRED, E LO STORICO DEVE SEGUIRLO.
            # FRED distribuisce UMCSENT con 1-2 mesi di RITARDO DI LICENZA — cosa che questa
            # pipeline sapeva gia' (vedi `umich_series`) ma solo per il valore in evidenza.
            # Misurato oggi: la pagina mostra 55,2 di luglio dalla fonte primaria, FRED e' fermo
            # a 49,5 di giugno. Attaccare lo storico FRED sotto quel titolo avrebbe disegnato una
            # DISCESA sotto un numero che dice risalita: non un ritardo, una contraddizione — ed
            # e' testualmente il caso che il commento di `umich_series` chiama "peggio di un dato
            # dichiarato mancante". La regola generale: lo storico esce dalla STESSA fonte del
            # valore, altrimenti la punta del grafico smentisce il titolo.
            if sid.startswith("PRIMARIA:"):
                s = umich_series(quanti + extra)
            else:
                s = fred_series(sid, quanti + extra)
            if not s or len(s) < 3:
                continue
            punti = []
            if modo == "diretta":
                punti = [{"d": d, "v": round(float(v), 2)} for d, v in s]
            # ⚠⚠ v393 — ANCHE QUI L'AGGANCIO E' PER DATA, NON PER POSIZIONE. Lo storico
            # soffriva dello stesso difetto del valore in evidenza (vedi `_var_per_data`): con
            # ottobre 2025 assente da CPIAUCSL, `s[i - 12]` cadeva un mese troppo indietro e
            # NOVE punti consecutivi da novembre 2025 uscivano gonfiati — il grafico sotto la
            # scheda dell'inflazione raccontava una storia che i dati non contengono.
            # ⚠ Dove la base esatta manca il punto NON si disegna: un buco non e' uno zero e
            # non e' nemmeno un valore approssimato (v205). Meglio una linea interrotta di una
            # linea continua che passa per un punto mai osservato.
            elif modo in ("yoy", "mom", "delta_k"):
                indietro = 12 if modo == "yoy" else 1
                per_data = {d: float(v) for d, v in s}
                for d, v in s:
                    prima = per_data.get(_mese_meno(d, indietro))
                    if prima is None:
                        continue
                    if modo == "delta_k":
                        # PAYEMS e' in migliaia di occupati: la variazione mensile E' il dato citato
                        punti.append({"d": d, "v": round(float(v) - prima)})
                    elif prima:
                        punti.append({"d": d, "v": round((float(v) / prima - 1) * 100, 2)})
            if len(punti) >= 3:
                ind["storico"] = punti[-quanti:]
                ind["storico_serie"] = ("sca.isr.umich.edu (fonte primaria)"
                                        if sid.startswith("PRIMARIA:") else sid)
        except Exception as e:  # noqa: BLE001
            print(f"!! storico {chiave} ({sid}): {e}", file=sys.stderr)
    quanti_ok = sum(1 for i in indicators if i.get("storico"))
    print(f"   storico indicatori: {quanti_ok}/{len(indicators)} con serie")

    TASSI_FRED = [
        ("m3",  "DGS3MO", "3 mesi",   0.25),
        ("a2",  "DGS2",   "2 anni",   2),
        ("a5",  "DGS5",   "5 anni",   5),
        ("a10", "DGS10",  "10 anni",  10),
        ("a30", "DGS30",  "30 anni",  30),
    ]
    tassi = {"scadenze": [], "storico": {}, "fonte": "FRED (Federal Reserve Bank of St. Louis)"}
    for chiave, sid, etichetta, anni in TASSI_FRED:
        try:
            s = fred_series(sid, 380)
            if not s:
                continue
            # la CURVA DI OGGI e quella di tre mesi fa: due fotografie vere, non una tendenza
            # ricostruita. Il confronto dice se la curva si e' irripidita o appiattita, ed e'
            # la lettura che un livello da solo non da'.
            ultimo_d, ultimo_v = s[-1]
            prima = next((x for x in reversed(s[:-1])
                          if (datetime.strptime(ultimo_d, "%Y-%m-%d")
                              - datetime.strptime(x[0], "%Y-%m-%d")).days >= 90), None)
            tassi["scadenze"].append({
                "key": chiave, "series_id": sid, "label": etichetta, "anni": anni,
                "value": round(float(ultimo_v), 2),
                "observation_date": ultimo_d,
                "value_3m": round(float(prima[1]), 2) if prima else None,
                "observation_date_3m": prima[0] if prima else None,
            })
            # storico solo per i tre tenori che la pagina gia' cita: 380 punti × 5 serie
            # peserebbero senza aggiungere lettura.
            if chiave in ("a2", "a10", "a30"):
                tassi["storico"][chiave] = [{"d": d, "v": round(float(v), 2)} for d, v in s]
        except Exception as e:  # noqa: BLE001
            print(f"!! tassi {sid}: {e}", file=sys.stderr)
    if tassi["scadenze"]:
        macro["tassi"] = tassi

    # Carry trade USA-Giappone (differenziale rendimenti 10 anni + trend USD/JPY)
    try:
        us10 = float(yf.Ticker("^TNX").fast_info.last_price)
        jp10 = jgb10_yield()
        hj = yf.Ticker("JPY=X").history(period="1mo")["Close"].dropna()
        usdjpy = float(hj.iloc[-1])
        usdjpy_chg_1m = round((usdjpy / float(hj.iloc[0]) - 1) * 100, 2)
        spread = round(us10 - float(jp10), 2)
        # prossime riunioni Bank of Japan: il giorno della decisione, dalla lista ufficiale (BOJ_DECISIONI, v510).
        # ⚠ v396 — le date 2027 erano state tolte perche' "stimate sul calendario tipico BoJ": quelle di oggi le
        #   pubblica la banca. Esaurita la lista, si svuota e la pagina lo dice: nessuna riunione inventata.
        boj = [d for d in BOJ_DECISIONI if d >= datetime.now(timezone.utc).strftime("%Y-%m-%d")][:4]
        # tasso BoJ (overnight call rate) via FRED
        boj_rate_val = None
        boj_rate_date = None
        try:
            # ⚠⚠ v329 — IL VALORE VENIVA PUBBLICATO SENZA LA SUA DATA, e `fred_series` la
            # restituisce: `boj_r[-1][0]`. Senza quella, una serie che la fonte ha smesso di
            # aggiornare continua a produrre un numero che sembra di oggi — e questa e' l'unica
            # riga del pacchetto che parla di unwind del carry. Ora la data viaggia col valore,
            # e oltre i 120 giorni il valore NON si pubblica: un tasso di politica monetaria
            # vecchio di mesi non e' un dato vecchio, e' un dato sbagliato.
            boj_r = fred_series("IRSTCB01JPM156N", 1)
            if boj_r:
                boj_rate_date = boj_r[-1][0]
                eta_g = (datetime.now(timezone.utc).date()
                         - datetime.strptime(boj_rate_date, "%Y-%m-%d").date()).days
                if eta_g <= 120:
                    boj_rate_val = round(boj_r[-1][1], 2)
                else:
                    print(f"!! tasso BoJ scartato: osservazione del {boj_rate_date}, {eta_g} giorni fa",
                          file=sys.stderr)
        except Exception:
            pass
        macro["carry"] = {
            "us10": round(us10, 2), "jp10": round(float(jp10), 2), "spread": spread,
            "usdjpy": round(usdjpy, 2), "usdjpy_chg_1m": usdjpy_chg_1m,
            "boj_rate": boj_rate_val, "boj_rate_date": boj_rate_date,
            "boj_meetings": boj,
            "note": ("Spread ampio e yen debole: carry trade USD/JPY favorevole (capitali verso il dollaro). "
                     "Un rialzo dei tassi BoJ o un rafforzamento dello yen può innescare l'unwind del carry, "
                     "con vendite sui mercati azionari globali." if spread >= 2.5 else
                     "Spread in compressione: il carry trade USD/JPY è meno conveniente; "
                     "attenzione a possibili rientri di capitali verso lo yen."),
        }
    except Exception as e:  # noqa: BLE001
        print(f"!! carry: {e}", file=sys.stderr)

    # Put/Call ratio (volumi sulle prime due scadenze)
    try:
        sym, pc_name = PUTCALL_SYMBOL
        b = yf.Ticker(sym)
        puts = calls = 0
        for exp in b.options[:2]:
            ch = b.option_chain(exp)
            puts += int(ch.puts["volume"].fillna(0).sum())
            calls += int(ch.calls["volume"].fillna(0).sum())
        if puts + calls > 0:
            macro["putcall"] = {
                "symbol": sym, "name": pc_name,
                "ratio": round(puts / max(calls, 1), 2),
                "puts": puts, "calls": calls,
            }
    except Exception as e:  # noqa: BLE001
        print(f"!! putcall: {e}", file=sys.stderr)

    # Sentiment globale risk-on / risk-off (composito 0-100, 100 = risk-on)
    comps = []
    fg_score = macro.get("fear_greed", {}).get("score")
    if fg_score is not None:
        comps.append(("Fear & Greed", fg_score, .35))
    vix_v = macro.get("vix", {}).get("value")
    if vix_v:
        comps.append(("VIX", clamp((35 - vix_v) / 23 * 100), .25))
    pc_r = macro.get("putcall", {}).get("ratio")
    if pc_r:
        comps.append(("Put/Call", clamp((1.3 - pc_r) / 0.6 * 100), .15))
    try:
        hb = yf.Ticker("BTC-USD").history(period="5d")["Close"].dropna()
        btc_chg = (float(hb.iloc[-1]) / float(hb.iloc[-2]) - 1) * 100
        comps.append(("Bitcoin", clamp(50 + btc_chg * 10), .10))
    except Exception as e:  # noqa: BLE001
        print(f"!! risk btc: {e}", file=sys.stderr)
    tnx = next((m for m in markets if m["key"] == "^TNX"), None)
    if tnx:
        comps.append(("Treasury 10A", clamp(50 - tnx["change_pct"] * 300), .15))
    if comps:
        tot_w = sum(w for _, _, w in comps)
        score = round(sum(s * w for _, s, w in comps) / tot_w)
        macro["risk_sentiment"] = {
            "score": score,
            "label": "Risk-On" if score >= 60 else "Risk-Off" if score <= 40 else "Neutrale",
            "components": [{"label": l, "score": round(s)} for l, s, _ in comps],
        }

    # Buffett Indicator (capitalizzazione totale USA / PIL)
    try:
        _w = yf.Ticker("^W5000").history(period="5d")["Close"].dropna()
        w5000 = float(_w.iloc[-1])                                                           # ~ market cap in $B
        _gdp = fred_series("GDP", 1)[-1]
        gdp = _gdp[1]                                                                        # PIL annualizzato $B
        ratio = round(w5000 / gdp * 100, 1)
        # ⚠⚠ v430 — IL RAPPORTO HA DUE DATE, E NON SONO LA STESSA. Il numeratore è la chiusura
        # di ieri, il denominatore è il PIL TRIMESTRALE, che può avere mesi. Pubblicarlo senza
        # dirlo lo fa leggere come una misura di oggi, e viola l'istruzione permanente del CEO
        # ("solo ultimo dato ufficiale con data acquisizione … se non abbiamo queste informazioni
        # dici dato non disponibile"): qui le informazioni ci sono, mancava solo di consegnarle.
        macro["buffett"] = {
            "ratio": ratio,
            "data_borsa": str(_w.index[-1].date()),
            "data_pil": str(_gdp[0])[:10],
            "score": round(clamp(100 - (ratio - 75) / 1.5)),   # alto = sopravvalutato = rosso
            "label": "Sopravvalutato" if ratio >= 150 else "Sottovalutato" if ratio <= 90 else "Equo",
        }
    except Exception as e:  # noqa: BLE001
        print(f"!! buffett: {e}", file=sys.stderr)

    macro["signposts"] = fetch_signposts()
    macro["tilt"] = fetch_sector_tilt()
    macro["witching"] = quadruple_witching()
    _oggi_bc = datetime.now(timezone.utc).date().isoformat()
    macro["banche_centrali"] = {
        "fed": {"decisioni": [d for d in FOMC_DECISIONI if d >= _oggi_bc],
                "fonte": "calendario ufficiale Federal Reserve (FOMC), FOMC_DECISIONI in pipeline"},
        "bce": {"decisioni": [d for d in BCE_DECISIONI if d >= _oggi_bc],
                "fonte": "calendario ufficiale BCE (Governing Council), verificato 2026-12-12"},
        "boe": {"decisioni": [d for d in BOE_DECISIONI if d >= _oggi_bc],
                "fonte": "calendario ufficiale Bank of England (MPC dates), verificato 2026-12-12"},
        "boj": {"decisioni": [d for d in BOJ_DECISIONI if d >= _oggi_bc],
                "fonte": "calendario ufficiale Bank of Japan, " + BOJ_CALENDARIO_URL},
    }

    # Rischio Credito: ICE BofA US High Yield OAS (BAMLH0A0HYM2) — proxy CDS gratuito
    try:
        hy = fred_series("BAMLH0A0HYM2", 260)   # ~1 anno giornaliero
        hy_val = hy[-1][1]
        # OAS HY: <4% = normale, 4-5% = attenzione, 5-7% = stress, >9% = crisi
        # ⚠⚠ v323 — L'ANCORA ERA INVENTATA: 2,5-11,5% e' la scala di una crisi conclamata, e a
        # HY 6,5% — che la legenda stampata accanto chiama "stress" — dava 56/100, cioe'
        # "favorevole" nella scala dei punteggi. Il numero contraddiceva la sua didascalia.
        # Ora si usano le BANDE DICHIARATE, le stesse che il payload stampa sulla riga.
        hy_score = round(_punteggio_da_bande(hy_val, BANDE_HY_OAS))
        macro["credit"] = {
            "spread_hy": round(hy_val, 2),
            "score": hy_score,
            "label": "Crisi" if hy_val > 9 else "Stress elevato" if hy_val > 7 else
                     "Attenzione" if hy_val > 5 else "Normale",
            "date": hy[-1][0],
            "history": [{"d": d, "v": round(v, 2)} for d, v in hy if v is not None],
        }
    except Exception as e:  # noqa: BLE001
        print(f"!! credit: {e}", file=sys.stderr)

    try:
        _ccc = credito_ccc(fred_series("BAMLH0A3HYC", 260))
        if _ccc:
            macro["credit_ccc"] = _ccc
        print(f"   credito CCC: {'ok' if _ccc else 'ko'}")
    except Exception as e:  # noqa: BLE001
        print(f"!! credito CCC: {e}", file=sys.stderr)

    # ═══ v390 — CHI PRESTA, NON SOLO QUANTO COSTA ══════════════════════════════════════
    # Il canale credito e' quello che colpisce PRIMA le partecipate che non si autofinanziano,
    # e fino a qui il sistema lo misurava con il solo spread high yield. Uno spread e' un
    # PREZZO: dice quanto il mercato chiede per prestare, non se le banche stiano prestando.
    # Sono due domande diverse, e nel 2008 e nel 2023 hanno risposto in tempi diversi.
    #
    # DRTSCILM (SLOOS, Senior Loan Officer Opinion Survey): la percentuale NETTA di banche che
    # ha IRRIGIDITO gli standard sui prestiti alle grandi imprese. Trimestrale, dalla Fed.
    # Sopra zero = piu' banche stringono che allentano.
    # NFCI (Chicago Fed National Financial Conditions Index): condizioni finanziarie
    # complessive, settimanale. Zero = media storica; sopra zero = piu' rigide della media.
    #
    # ⚠ Sono INDAGINI e INDICI COMPOSITI, non prezzi: escono con ritardo (SLOOS anche di due
    # mesi) e la riga porta la propria data, come tutte le statistiche ufficiali.
    # ⚠ Il segno di SLOOS non e' intuitivo e va scritto: un valore NEGATIVO significa che le
    # banche stanno ALLENTANDO, cioe' e' la lettura favorevole. Pubblicare "-8,3" senza dirlo
    # e' la classe di difetto del percentile invertito (v316).
    try:
        _sl = fred_series("DRTSCILM", 20)
        _nf = fred_series("NFCI", 60)
        if _sl or _nf:
            macro["credito_banche"] = {}
            if _sl:
                # v511 — la derivazione condivisa con l'analisi, che legge la stessa serie alla fonte (comuni.py)
                macro["credito_banche"]["sloos"] = sloos_da(_sl)
            if _nf:
                macro["credito_banche"]["nfci"] = nfci_da(_nf)                      # v511 — comuni.py
            print(f"   credito banche: SLOOS {'ok' if _sl else 'ko'}, NFCI {'ok' if _nf else 'ko'}")
    except Exception as e:  # noqa: BLE001
        print(f"!! credito banche (SLOOS/NFCI): {e}", file=sys.stderr)

    # ═══ v390 — I TASSI IN EURO, CHE IL SISTEMA NON HA MAI AVUTO ═══════════════════════
    # Il quadro macro e' interamente americano, ma il CEO tiene un BTP da 40.000 euro nominali
    # e vive in euro: il costo del denaro che lo riguarda per quella posizione — e il cambio con
    # cui ogni utile in dollari torna a casa — non erano nel sistema.
    # Fonte: BCE Data Portal (data-api.ecb.europa.eu), pubblica e senza chiave.
    # ⚠ Il tasso sulle operazioni di rifinanziamento principali (MRR_FR) e' il tasso di
    # POLITICA, non il rendimento del BTP: sono due cose diverse e la riga lo dice. Il
    # rendimento del BTP il sistema lo ha gia' dal prezzo di Borsa Italiana.
    try:
        _r = http_get("https://data-api.ecb.europa.eu/service/data/FM/"
                      "D.U2.EUR.4F.KR.MRR_FR.LEV?lastNObservations=1&format=csvdata")
        _righe = [l for l in _r.text.strip().splitlines() if l]
        _intest = _righe[0].split(",")
        _iT, _iV = _intest.index("TIME_PERIOD"), _intest.index("OBS_VALUE")
        _c = _righe[-1].split(",")
        macro["bce"] = {"tasso_rifinanziamento": float(_c[_iV]), "data": _c[_iT],
                        "fonte": "BCE Data Portal, serie FM.D.U2.EUR.4F.KR.MRR_FR.LEV"}
        print(f"   BCE: tasso rifinanziamento {macro['bce']['tasso_rifinanziamento']}% "
              f"al {macro['bce']['data']}")
    except Exception as e:  # noqa: BLE001
        print(f"!! BCE: {e}", file=sys.stderr)

    # Rischio Sistemico & Stress del Credito (CDS proxy): HY OAS + IG OAS + variazione 1 mese +
    # indice di stress finanziario St. Louis Fed. Il credito anticipa l'azionario → allarme preventivo.
    try:
        hy_h = fred_series("BAMLH0A0HYM2", 30)        # HY OAS ~1 mese
        ig_h = fred_series("BAMLC0A0CM", 30)          # IG OAS (corporate investment grade) ~1 mese
        hy_now = hy_h[-1][1] if hy_h else None
        hy_1m = hy_h[0][1] if hy_h else None
        ig_now = ig_h[-1][1] if ig_h else None
        ig_1m = ig_h[0][1] if ig_h else None
        hy_chg = round((hy_now / hy_1m - 1) * 100, 1) if hy_now and hy_1m else None   # % MoM
        ig_chg = round((ig_now / ig_1m - 1) * 100, 1) if ig_now and ig_1m else None
        stl = None
        try:
            stl_d = fred_series("STLFSI4", 5)
            stl = round(stl_d[-1][1], 2) if stl_d else None
        except Exception:  # noqa: BLE001
            pass
        rising = hy_chg is not None and hy_chg > 8        # +8% MoM = brusco allargamento
        easing = hy_chg is not None and hy_chg < -8
        status = ("Credit Stress in Aumento — Rischio Risk-Off" if rising else
                  "Credit Stress elevato" if (hy_now and hy_now > 6) else
                  "Mercato del Credito Rilassato" if (easing or (hy_now and hy_now < 4)) else
                  "Mercato del Credito Stabile")
        # score 0-100 (100 = favorevole: spread bassi e in calo). Penalizza l'allargamento.
        sc = _punteggio_da_bande(hy_now, BANDE_HY_OAS) if hy_now else 50
        if hy_chg:
            sc -= max(0, hy_chg) * 0.8
        if stl is not None:
            sc -= max(0, stl) * 12
        macro["systemic_risk"] = {
            "hy_oas": round(hy_now, 2) if hy_now else None, "hy_chg_1m": hy_chg,
            "ig_oas": round(ig_now, 2) if ig_now else None, "ig_chg_1m": ig_chg,
            "hy_ig": round(hy_now / ig_now, 2) if hy_now and ig_now else None,
            "stlfsi": stl,
            "score": round(clamp(sc)), "status": status, "rising": rising,
        }
    except Exception as e:  # noqa: BLE001
        print(f"!! systemic_risk: {e}", file=sys.stderr)

    # v545 — UNA lettura dell'S&P 500 mensile per i due confronti qui sotto (v161), con due fornitori: vedi
    # `sp500_mensile`. ~5 anni MENSILI (v207: senza `freq` arrivavano le sedute); il PIL ne usa gli ultimi 40.
    try:
        sp_let = sp500_mensile(64)
    except Exception as e:  # noqa: BLE001
        sp_let = None
        print(f"!! S&P 500 mensile: {e}", file=sys.stderr)

    # Disaccoppiamento Macro: S&P 500 vs PIL reale USA (normalizzati a 100)
    try:
        gd = fred_series("GDPC1", 14, freq="q")   # ~3 anni trimestrali
        _dc = blocco_decouple(_lettura_su(sp_let, 40), gd)
        if _dc:
            macro["decouple"] = _dc
        else:
            print("!! decouple: le due serie non hanno una finestra comune, gap non pubblicato",
                  file=sys.stderr)
    except Exception as e:  # noqa: BLE001
        print(f"!! decouple: {e}", file=sys.stderr)

    # S&P 500 + Nasdaq 100 vs Profitti Aziendali Reali USA (Corporate Profits, FRED CP)
    try:
        cp = fred_series("CP", 22, freq="q")       # ~5 anni trimestrali
        ndx_pairs = None
        try:
            ndx_raw = yf.Ticker("^NDX").history(period="5y", interval="1mo",
                                                 auto_adjust=True)["Close"].dropna()
            ndx_pairs = [(str(d.date()), float(v)) for d, v in ndx_raw.items()]
        except Exception as e:  # noqa: BLE001
            print(f"!! corp_profit, Nasdaq 100 non letto: {e}", file=sys.stderr)   # v545: era un `pass` muto
        _cpb = blocco_corp_profit(cp, sp_let, ndx_pairs)
        if _cpb:
            macro["corp_profit"] = _cpb
        else:
            print("!! corp_profit: ne' l'S&P 500 ne' il Nasdaq 100 hanno una finestra comune con i profitti, "
                  "blocco non pubblicato", file=sys.stderr)
    except Exception as e:
        print(f"!! corp_profit: {e}", file=sys.stderr)

    # Fed Funds Rate + S&P 500 (andamento storico tassi vs mercato)
    try:
        ff = fred_series("FEDFUNDS", 60)   # ~5 anni mensili
        sp_ff = fred_series("SP500", 60)   # ~5 anni mensili
        if ff and sp_ff:
            macro["fed_market"] = {
                "fedfunds": [{"d": d, "v": round(v, 2)} for d, v in ff],
                "sp500":    [{"d": d, "v": round(v)} for d, v in sp_ff],
                "current_rate": round(ff[-1][1], 2),
                "rate_date": ff[-1][0],
            }
    except Exception as e:
        print(f"!! fed_market: {e}", file=sys.stderr)

    # --- P/E di mercato: catena di fonti (post-incidente forward_pe/sp500_pe missing) ---
    # WSJ "P/Es & Yields on Major Indexes": tabella HTML aperta con trailing E forward
    # (verificato live lug 2026: S&P trailing 25.4, forward 21.7). Parser condiviso.
    def fetch_pe_wsj():
        """La pagina embedda JSON con campi nominati (verificato lug 2026):
        "S&P 500 Index","priceEarningsRatio":"25.37","priceEarningsRatioEstimate":"21.74"
        → parsing sul JSON, non sull'HTML delle celle (fragile)."""
        try:
            wsj_ua = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}
            h = requests.get("https://www.wsj.com/market-data/stocks/peyields", headers=wsj_ua, timeout=25).text
            out = {}
            for label, key in (('"S&P 500 Index"', "sp"), ('"NASDAQ 100 Index"', "ndx"),
                               ('"Nasdaq 100 Index"', "ndx"), ('"NASDAQ 100"', "ndx")):
                i = h.find(label)
                if i < 0 or (key + "_trail") in out:
                    continue
                win = h[i:i + 500]
                mt = re.search(r'"priceEarningsRatio"\s*:\s*"([\d.]+)"', win)
                mf = re.search(r'"priceEarningsRatioEstimate"\s*:\s*"([\d.]+)"', win)
                if mt:
                    out[key + "_trail"] = float(mt.group(1))
                if mf:
                    out[key + "_fwd"] = float(mf.group(1))
            return out
        except Exception as e:  # noqa: BLE001
            print(f"!! WSJ peyields: {e}", file=sys.stderr)
            return {}
    wsj_pe = fetch_pe_wsj()

    # P/E Ratio corrente S&P 500: multpl → WSJ trailing (+ carry-forward più sotto).
    # NB: "SP500PE" NON è una serie FRED valida (FRED non pubblica il P/E dell'S&P 500): il
    # vecchio tentativo dava HTTP 400 a OGNI run senza mai restituire nulla → rimosso.
    try:
        pe_data = []
        pe_source = "FRED SP500PE"
        if not pe_data:
            cur_alt = None
            try:  # multpl: pagina semplice col valore corrente
                mh = requests.get("https://www.multpl.com/s-p-500-pe-ratio",
                                  headers={"User-Agent": "Mozilla/5.0 (Macintosh) AppleWebKit/537.36"}, timeout=20).text
                mm = re.search(r'Current S&P 500 PE Ratio[^0-9]{0,80}?([\d.]+)', mh)
                cur_alt = float(mm.group(1)) if mm else None
            except Exception as e:  # noqa: BLE001
                print(f"!! multpl: {e}", file=sys.stderr)
            pe_source = "multpl"
            if cur_alt is None:
                cur_alt = wsj_pe.get("sp_trail")
                pe_source = "WSJ"
            if cur_alt is not None:
                # niente storia mensile dalla fonte alternativa: history vuota, media 10A n.d.
                pe_data = [(datetime.now(timezone.utc).strftime("%Y-%m-%d"), float(cur_alt))]
        if pe_data:
            pe_vals = [v for _, v in pe_data if v]
            cur_pe = pe_data[-1][1]
            # media/percentile SOLO con storia vera (>=24 mesi): mai statistiche su 1 punto
            has_hist = len(pe_vals) >= 24
            avg_pe = round(sum(pe_vals) / len(pe_vals), 1) if has_hist else None
            pct_rank = round(sum(1 for v in pe_vals if v < cur_pe) / len(pe_vals) * 100) if has_hist else None
            score = clamp(round(100 - (cur_pe - 10) / 40 * 100))
            # ⚠ v510 — «trailingPE o forwardPE»: il numero usciva senza dire QUALE dei due fosse, e chi lo leggeva
            #   lo affiancava al trailing dell'S&P 500. Due definizioni diverse dell'utile con lo stesso nome: ora il
            #   tipo e la fonte viaggiano col valore
            ndx_pe, ndx_kind, ndx_src = None, None, None
            try:
                qqq_info = yf.Ticker("QQQ").info
                for _chiave, _tipo in (("trailingPE", "trailing"), ("forwardPE", "forward")):
                    if qqq_info.get(_chiave):
                        ndx_pe, ndx_kind, ndx_src = round(float(qqq_info[_chiave]), 1), _tipo, "Yahoo, su QQQ"
                        break
            except Exception:
                pass
            if ndx_pe is None and wsj_pe.get("ndx_trail") is not None:
                ndx_pe, ndx_kind, ndx_src = wsj_pe.get("ndx_trail"), "trailing", "WSJ"   # ripiego per il Nasdaq 100
            macro["sp500_pe"] = {
                "current":  round(cur_pe, 1),
                "avg_10y":  avg_pe,
                "pct_rank": pct_rank,
                "score":    score,
                "history":  [{"d": d, "v": round(v, 1)} for d, v in pe_data if v],
                "label":    "Estrema sopravvalutazione" if cur_pe > 35
                            else "Sopravvalutazione" if cur_pe > 25
                            else "Valutazione elevata" if cur_pe > 20
                            else "Valutazione normale" if cur_pe > 14 else "Sottovalutazione",
                "nasdaq_pe": ndx_pe, "nasdaq_pe_kind": ndx_kind, "nasdaq_pe_source": ndx_src,
                # TRASPARENZA FONTE (anti-allucinazione LLM): trailing e forward vengono da fonti
                # e metodologie DIVERSE — etichettarle evita falsi tassi di crescita impliciti
                "source": pe_source, "kind": "trailing",
                "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            }
    except Exception as e:
        print(f"!! sp500_pe: {e}", file=sys.stderr)

    # Forward P/E S&P 500 (per il termometro di rischio sistemico).
    # FONTE PRIMARIA: WSJ forward estimate (Yahoo ha smesso di esporre forwardPE su SPY —
    # verificato lug 2026: None). Fallback: Yahoo SPY, se mai tornasse.
    # NESSUN fallback fittizio (GIGO): senza dato la metrica resta assente/n.d.
    try:
        raw_fpe = wsj_pe.get("sp_fwd")
        if raw_fpe is None:
            try:
                raw_fpe = (yf.Ticker("SPY").info or {}).get("forwardPE")
            except Exception:  # noqa: BLE001
                raw_fpe = None
        fpe = sane_val(raw_fpe, 5, 100, "S&P forward P/E")     # scarta valori assurdi
        if fpe is not None:
            fpe = round(float(fpe), 1)
            macro["forward_pe"] = {
                "value": fpe,
                # ⚠ v510 — qui c'era "avg_hist": 16.5, «media storica forward P/E S&P 500»: un numero scritto a mano,
                #   senza fonte ne' finestra, stampato nel pacchetto e nella pagina come un fatto (v240). La media
                #   storica della STESSA fonte del valore non e' nei dati: la pagina lo dichiara (v406)
                "label": "Estremo" if fpe > 22 else "Elevato" if fpe > 18 else "Normale" if fpe > 14 else "Conveniente",
                "source": "WSJ (estimate)" if wsj_pe.get("sp_fwd") is not None else "Yahoo SPY",
                "kind": "forward",
                "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            }
    except Exception as e:  # noqa: BLE001
        print(f"!! forward_pe: {e}", file=sys.stderr)

    # Smart Money vs Retail: ora basato su Smart Money Concepts (SMC) di S&P 500 e Nasdaq 100
    # (struttura/BOS, FVG, liquidità, order block calcolati dall'OHLC) + proxy istituzionali
    # (struttura VIX, spread HY/IG, copertura put/call) come contesto secondario.
    try:
        smc_idx = {}
        for sym, key, label in (("^GSPC", "sp500", "S&P 500"), ("^NDX", "nasdaq", "Nasdaq 100")):
            try:
                ih = yf.Ticker(sym).history(period="1y", interval="1d", auto_adjust=True)
                s = smc_analysis(ih)
                if s:
                    s["label_idx"] = label
                    smc_idx[key] = s
            except Exception:  # noqa: BLE001
                pass
        smc_scores = [s["bias"] for s in smc_idx.values()]
        smc_avg = round(sum(smc_scores) / len(smc_scores)) if smc_scores else None

        vix3m_h = yf.Ticker("^VIX3M").history(period="5d")["Close"].dropna()
        vix3m = float(vix3m_h.iloc[-1]) if len(vix3m_h) else None
        ig_data = fred_series("BAMLC0A4CBBB", 1)
        ig_val = ig_data[-1][1] if ig_data else None
        vix_val = macro.get("vix", {}).get("value")
        hy_val = macro.get("credit", {}).get("spread_hy")
        fg_score = macro.get("fear_greed", {}).get("score")
        pc_ratio = macro.get("putcall", {}).get("ratio")
        sm_comps, vix_ts, hy_ig = [], None, None
        if smc_avg is not None:
            sm_comps.append(("Struttura SMC indici (S&P 500 + Nasdaq)", smc_avg))
        if vix_val and vix3m:
            vix_ts = round(vix_val / vix3m, 3)
            sm_comps.append(("Struttura VIX (contango/backw.)", round(clamp(100 - (vix_ts - 0.85) / 0.35 * 100))))
        if hy_val and ig_val and ig_val > 0:
            hy_ig = round(hy_val / ig_val, 2)
            sm_comps.append(("Spread HY/IG (fuga qualità)", round(clamp(100 - (hy_ig - 1.5) / 5 * 100))))
        if pc_ratio:
            sm_comps.append(("Copertura PUT (P/C ratio)", round(clamp(100 - (pc_ratio - 0.6) / 1.2 * 100))))
        if sm_comps:
            # peso: la struttura SMC degli indici conta 3x (è il driver richiesto)
            parts = ([smc_avg] * 3 if smc_avg is not None else []) + [s for l, s in sm_comps if not l.startswith("Struttura SMC")]
            sm_score = round(sum(parts) / len(parts))
            fg_div = round(fg_score - sm_score) if fg_score is not None else None
            macro["smart_money"] = {
                "score": sm_score,
                "label": "Ottimista" if sm_score >= 60 else "Cauto" if sm_score <= 40 else "Neutrale",
                "smc_indices": smc_idx,
                "smc_avg": smc_avg,
                "vix3m": round(vix3m, 1) if vix3m else None,
                "vix_term_ratio": vix_ts,
                "ig_spread": round(ig_val, 2) if ig_val else None,
                "hy_ig_ratio": hy_ig,
                "divergence": fg_div,
                "divergence_label": (
                    "Retail euforia / Smart money cauto" if fg_div and fg_div > 15
                    else "Smart money ottimista / Retail pessimista" if fg_div and fg_div < -15
                    else "Allineati"
                ) if fg_div is not None else None,
                "components": [{"label": l, "score": s} for l, s in sm_comps],
            }
    except Exception as e:  # noqa: BLE001
        print(f"!! smart_money: {e}", file=sys.stderr)

    # MacroQuant (riproduzione trasparente stile BCA): composito del ciclo/risk dai
    # fattori macro disponibili. NON è il dato proprietario BCA Research.
    # v508 — in una funzione che non cade su una componente senza valore (vedi composito_macroquant)
    _mq = composito_macroquant(macro)
    if _mq:
        macro["macroquant"] = _mq

    try:
        macro["seasonality"] = fetch_seasonality()
        # v194 — narrazione temporale: serie lunghe FRED + episodi analoghi. Non blocca il run:
        # se FRED non risponde il payload semplicemente non stampa il blocco.
        try:
            pass          # v203: storia lunga e ciclo semi rimossi (FRED mai verificato da qui)
        except Exception:  # noqa: BLE001
            pass
    except Exception as e:  # noqa: BLE001
        print(f"!! stagionalità: {e}", file=sys.stderr)

    for key, fn in (("liquidity_split", fetch_liquidity_split),
                    ("dollar_ruler", fetch_dollar_ruler),
                    ("momentum", fetch_momentum),
                    ("futures", fetch_futures),          # v125: futures NQ/ES live (leading pre-apertura USA)
                    ("froth", fetch_speculative_froth),  # v126: schiuma speculativa ETF 3x (SOXL/TQQQ)
                    ("breadth", fetch_market_breadth)):  # v126: ampiezza SPY vs RSP (rally megacap-only)
        try:
            macro[key] = fn()
        except Exception as e:  # noqa: BLE001
            print(f"!! {key}: {e}", file=sys.stderr)

    try:
        # PREV_DATA (snapshot del run precedente, settato da main) alimenta il carry-forward
        macro["margin_debt"] = fetch_margin_debt((PREV_DATA.get("macro") or {}).get("margin_debt"))
    except Exception as e:  # noqa: BLE001
        print(f"!! margin debt: {e}", file=sys.stderr)

    # CARRY-FORWARD P/E di mercato: WSJ/multpl funzionano da IP residenziali ma sono bloccati
    # dagli IP datacenter (CI) come FINRA. Il P/E si muove lento: se la fonte è ko in questo
    # run, riporto avanti l'ultimo valore del run precedente (≤45 gg) marcato carried, invece
    # di lasciare un buco che acceca la lettura di leva/valutazioni.
    prev_macro = PREV_DATA.get("macro") or {}
    for key in ("sp500_pe", "forward_pe"):
        if macro.get(key):
            continue
        prev = prev_macro.get(key)
        if not prev:
            continue
        prev_at = prev.get("fetched_at") or prev.get("date")
        try:
            age = (datetime.now(timezone.utc).date() - datetime.fromisoformat(str(prev_at)[:10]).date()).days if prev_at else 999
        except Exception:  # noqa: BLE001
            age = 999
        if age <= 45:
            macro[key] = dict(prev, carried=True)
            print(f"·· {key}: fonte ko, carry-forward del run precedente (età {age}g)", file=sys.stderr)

    # v553 backup macro keyless fonti primarie (dichiarato, mai sostituto silenzioso)
    try:
        macro["backup_primarie"] = _backup_macro_v553()
    except Exception as e:  # noqa: BLE001
        macro["backup_primarie"] = {"errore": str(e)}
    return macro


def fetch_liquidity_split():
    """Liquidità Istituzionali vs Retail — PROXY DICHIARATI (non misure dirette):
    - ISTITUZIONALI: quota AUM parcheggiata in T-Bill ETF (BIL+SHV) vs l'azionario core (SPY).
      È un rapporto REALE tra masse: sale quando gli istituzionali stanno liquidi.
    - RETAIL: FRED RMFNS (retail money market funds, $ mld, mensile): livello + YoY +
      percentile 5 anni. NIENTE percentuale inventata: non esiste un denominatore onesto
      per "il cash del retail è X% del suo portafoglio" — meglio livello e trend veri."""
    out = {}
    try:
        aums = {}
        for sym in ("BIL", "SHV", "SPY"):
            try:
                aums[sym] = float((yf.Ticker(sym).info or {}).get("totalAssets") or 0)
            except Exception:  # noqa: BLE001
                aums[sym] = 0.0
        mm = aums["BIL"] + aums["SHV"]
        if mm > 0 and aums["SPY"] > 0:
            out["inst_cash_pct"] = round(mm / (mm + aums["SPY"]) * 100, 1)
            # ⚠ v414 — la nota nominava le due masse e taceva il denominatore vero (la somma):
            # 68 su 795 fa 8,6%, e il numero pubblicato era 7,9% su 863. Ora la somma e' scritta.
            out["inst_note"] = (f"AUM BIL+SHV ${mm/1e9:.0f}B su ${(mm + aums['SPY'])/1e9:.0f}B "
                                f"di BIL+SHV+SPY (SPY da solo ${aums['SPY']/1e9:.0f}B)")
    except Exception as e:  # noqa: BLE001
        print(f"!! liquidity inst: {e}", file=sys.stderr)
    try:
        rm = fred_series("RMFNS", n=62)          # ~5 anni mensili
        if len(rm) >= 12:
            vals = [v for _, v in rm]
            cur = vals[-1]
            out["retail_mmf_bln"] = round(cur, 1)
            out["retail_yoy_pct"] = round((cur / vals[-13] - 1) * 100, 1) if len(vals) >= 13 and vals[-13] else None
            out["retail_pctile_5y"] = round(sum(1 for v in vals if v < cur) / len(vals) * 100)
            out["retail_date"] = rm[-1][0]
    except Exception as e:  # noqa: BLE001
        print(f"!! liquidity retail RMFNS: {e}", file=sys.stderr)
    out["proxy"] = True
    return out or None


def fetch_dollar_ruler():
    """Righello Dollaro: variazione 3 mesi del Dollar Index (DXY, fallback UUP).
    Dollaro forte = compressione utili esteri delle large cap USA (e viceversa).
    Flag algoritmico: >+5% nel trimestre → COMPRESSIONE; <-5% → BOOST; altrimenti neutro."""
    for sym, src in (("DX-Y.NYB", "DXY"), ("UUP", "UUP (proxy)")):
        try:
            h = yf.Ticker(sym).history(period="4mo", interval="1d", auto_adjust=True)["Close"].dropna()
            if len(h) >= 60:
                cur = float(h.iloc[-1])
                chg = (cur / float(h.iloc[-63]) - 1) * 100      # ~3 mesi di trading
                flag = ("[COMPRESSIONE UTILI VALUTARIA: RIGHELLO ESTESO]" if chg >= 5
                        else "[BOOST UTILI VALUTARIA: RIGHELLO ACCORCIATO]" if chg <= -5 else None)
                return {"value": round(cur, 2), "chg_3m_pct": round(chg, 2), "flag": flag, "src": src}
        except Exception as e:  # noqa: BLE001
            print(f"!! dollar ruler {sym}: {e}", file=sys.stderr)
    return None


def fetch_momentum():
    """Momentum strutturale S&P 500 e Nasdaq 100: distanza % del prezzo dalla SMA125
    (≈ media a 6 mesi). Sopra = trend primario integro; sotto = deterioramento."""
    out = {}
    for sym, key in (("^GSPC", "sp500"), ("^NDX", "ndx")):
        try:
            h = yf.Ticker(sym).history(period="1y", interval="1d", auto_adjust=True)["Close"].dropna()
            if len(h) >= 125:
                px = float(h.iloc[-1]); sma = float(h.rolling(125).mean().iloc[-1])
                out[key] = {"price": round(px, 2), "sma125": round(sma, 2),
                            "dist_pct": round((px / sma - 1) * 100, 2),
                            "asof": bar_asof(h)}          # v261
        except Exception as e:  # noqa: BLE001
            print(f"!! momentum {sym}: {e}", file=sys.stderr)
    return out or None


def fetch_futures():
    """Futures indici USA LIVE (v125) — leading indicator prima dell'apertura di Wall Street:
    Nasdaq 100 (NQ=F) e S&P 500 (ES=F). fast_info dà l'ultimo scambio real-time (i futures
    scambiano ~24/5); variazione vs chiusura precedente. Alimenta anche il MACRO SHOCK ALERT."""
    out = {}
    for sym, key, lab in (("NQ=F", "nasdaq", "Futures Nasdaq 100"), ("ES=F", "sp500", "Futures S&P 500")):
        try:
            fi = yf.Ticker(sym).fast_info
            lp, pc = float(fi.last_price), float(fi.previous_close)
            if _finite_pos(lp) and _finite_pos(pc):
                out[key] = {"symbol": sym, "label": lab, "price": round(lp, 2),
                            "change_pct": round((lp / pc - 1) * 100, 2)}
        except Exception as e:  # noqa: BLE001
            print(f"!! futures {sym}: {e}", file=sys.stderr)
    return out or None


def fetch_speculative_froth():
    """RADAR SCHIUMA SPECULATIVA (v126) — flussi sugli ETF a leva 3x (SOXL semis, TQQQ Nasdaq)
    come proxy dell'euforia retail terminale. Segnale = VOLUME RELATIVO estremo (RVol vs media
    30 sedute) DENTRO un movimento al rialzo a 5 sedute: ondata di volume mentre si sale =
    frenesia d'acquisto. NIENTE RSI: su un 3x è strutturalmente ipercomprato in ogni trend →
    solo falsi positivi. Alert se RVol ≥ 2.5 con prezzo su a 5 sedute su almeno un ETF."""
    out = {}
    for sym, key in (("SOXL", "soxl"), ("TQQQ", "tqqq")):
        try:
            h = drop_void_bars(yf.Ticker(sym).history(period="3mo", interval="1d", auto_adjust=True))
            if len(h) < 35:
                continue
            vols = h["Volume"].dropna()
            # ultima seduta COMPLETA (stessa regola RVol del resto del sistema: il bar di oggi
            # a sessione aperta è parziale e darebbe sempre <1)
            _now = datetime.now(timezone.utc)
            ri = -2 if (len(vols) and vols.index[-1].date() == _now.date() and _now.hour < 21) else -1
            v_last = float(vols.iloc[ri])
            v_avg = float(vols.iloc[ri - 30:ri].mean())
            closes = h["Close"].dropna()
            chg5 = (float(closes.iloc[-1]) / float(closes.iloc[-6]) - 1) * 100 if len(closes) >= 6 else None
            if v_avg > 0:
                out[key] = {"symbol": sym, "rvol": round(v_last / v_avg, 2),
                            "chg_5d_pct": round(chg5, 2) if chg5 is not None else None,
                            "asof": bar_asof(closes)}     # v261
        except Exception as e:  # noqa: BLE001
            print(f"!! froth {sym}: {e}", file=sys.stderr)
    if not out:
        return None
    hot = [v for v in out.values() if v["rvol"] >= 2.5 and (v["chg_5d_pct"] or 0) > 0]
    out["alert"] = bool(hot)
    if hot:
        out["note"] = ("Volume estremo in acquisto sugli ETF a leva 3x (" +
                       ", ".join(f"{v['symbol']} RVol {v['rvol']}× / +{v['chg_5d_pct']}% 5g" for v in hot) +
                       "): euforia retail terminale sul tech/semi.")
    return out


def fetch_market_breadth():
    """PROXY AMPIEZZA DI MERCATO (v126) — S&P 500 capitalizzato (SPY) vs equi-pesato (RSP) a
    21 sedute: se SPY sale mentre RSP arretra, il rally è retto da poche megacap — la fragilità
    a cui un portafoglio concentrato su NVDA/MU/AMD è più esposto. Alert su divergenza:
    SPY positivo con RSP negativo, oppure spread > 4pp."""
    try:
        rets = {}
        for sym in ("SPY", "RSP"):
            h = drop_void_bars(yf.Ticker(sym).history(period="3mo", interval="1d", auto_adjust=True))["Close"].dropna()
            if len(h) < 22:
                return None
            rets[sym] = (float(h.iloc[-1]) / float(h.iloc[-22]) - 1) * 100
            ultima_barra = bar_asof(h)                     # v261: stessa barra per entrambi i simboli
        spread = rets["SPY"] - rets["RSP"]
        alert = (rets["SPY"] > 0 and rets["RSP"] < 0) or spread > 4
        out = {"spy_1m_pct": round(rets["SPY"], 2), "rsp_1m_pct": round(rets["RSP"], 2),
               "divergence_pp": round(spread, 2), "alert": alert,
               "asof": ultima_barra}                       # v261
        if alert:
            out["note"] = (f"SPY {rets['SPY']:+.1f}% vs RSP {rets['RSP']:+.1f}% a 1M "
                           f"(spread {spread:+.1f}pp): il rally è retto dalle megacap, l'azione media non partecipa.")
        return out
    except Exception as e:  # noqa: BLE001
        print(f"!! breadth SPY/RSP: {e}", file=sys.stderr)
        return None


_SHOCK_FALLBACK_OFFSET = {"Asia/Seoul": 9, "America/New_York": -4}   # ore vs UTC se manca tzdata


def _market_date(tz_name, now_utc):
    """Data di CALENDARIO nel fuso del mercato. Con ZoneInfo gestisce la DST; senza tzdata
    (ambiente minimale) ricade su un offset fisso — per Asia/Seoul (UTC+9, niente DST) è
    esatto tutto l'anno, che è il caso che conta per il gate anti-fantasma del KOSPI."""
    if ZoneInfo is not None:
        try:
            return now_utc.astimezone(ZoneInfo(tz_name)).date()
        except Exception:  # noqa: BLE001 — nome fuso non risolvibile: offset fisso
            pass
    return (now_utc + timedelta(hours=_SHOCK_FALLBACK_OFFSET.get(tz_name, 0))).date()


def _seoul_in_session(now_utc=None):
    """Borsa di Seoul in contrattazione (09:00-15:30 KST, UTC+9 fisso, niente DST).

    Serve a distinguere un prezzo VERAMENTE live dal semplice ultimo scambio disponibile:
    fast_info restituisce sempre un valore, anche a mercato chiuso."""
    t = (now_utc or datetime.now(timezone.utc)) + timedelta(hours=9)
    if t.weekday() >= 5:
        return False
    return 540 <= t.hour * 60 + t.minute < 930


def compute_shock_alert(macro, watchlist, now_utc=None):
    """MACRO SHOCK ALERT (v127 session-aware) — riconosce le mattinate di panico: se l'Asia
    (KOSPI) o i futures Nasdaq cedono oltre il -2% mentre Wall Street è chiusa, alza un flag che
    testata/critic/dashboard leggono per SOSPENDERE gli acquisti aggressivi finché non si assesta
    la prima ora. Legge i dati LIVE già raccolti (nessuna chiamata extra).

    ⚠ FIX FANTASMA (v127): il -2% conta SOLO se il crollo appartiene alla SESSIONE CORRENTE del
    suo mercato. Il bug reale: un KOSPI -8,95% restava flaggato per giorni perché, a Asia
    RIAPERTA e prezzo live ~0%, la pipeline ricadeva sulla candela giornaliera STANTIA del giorno
    del crollo (Yahoo può voidare la barra odierna / non averla ancora formata) e ne rileggeva la
    variazione come se fosse di oggi. Discriminante:
      • KOSPI LIVE (`price_live`): il delta è ricalcolato in real-time vs la chiusura più recente
        → è per costruzione la sessione corrente → attendibile (a riapertura piatta dà ~0% da solo).
      • KOSPI a CANDELA (`price_live` falso): vale solo se `price_asof` == data di Seoul di OGGI;
        una candela di una sessione precedente è un FANTASMA → soppressa (loggata su stderr).
      • Futures NQ=F/ES=F: `fast_info.previous_close` rolla al settlement CME (America/New_York),
        quindi il delta è già ancorato alla sessione corrente → live per costruzione.
    """
    THR = -2.0
    now_utc = now_utc or datetime.now(timezone.utc)
    sources, suppressed = [], []
    fut = macro.get("futures") or {}
    for key, lab in (("nasdaq", "Futures Nasdaq 100"), ("sp500", "Futures S&P 500")):
        chg = (fut.get(key) or {}).get("change_pct")
        if chg is not None and chg <= THR:
            sources.append({"src": lab, "chg": chg, "basis": "live"})   # delta vs settlement corrente
    for r in watchlist:
        if r.get("ticker") != "^KS11":
            continue
        chg = r.get("change_pct")
        if chg is None or chg > THR:
            continue
        # v176 — `price_live` dice solo che il prezzo viene da fast_info, NON che la borsa sia
        # aperta: di domenica, con Seoul ferma da venerdì, restava vero e faceva scattare lo shock
        # su un movimento di due giorni prima, già dentro la chiusura USA di venerdì (contato due
        # volte). Il "live" ora vale solo se Seoul è DAVVERO in sessione.
        seoul_today = _market_date("Asia/Seoul", now_utc)
        if r.get("price_live") and _seoul_in_session(now_utc):
            sources.append({"src": "KOSPI (Asia)", "chg": chg, "basis": "live"})
        else:
            asof = r.get("price_asof")
            if asof is not None and str(asof) == seoul_today.isoformat():
                sources.append({"src": "KOSPI (Asia)", "chg": chg, "basis": "candle"})
            else:
                suppressed.append({"src": "KOSPI (Asia)", "chg": chg, "asof": asof, "today": seoul_today.isoformat()})
    for s in suppressed:
        print(f"·· shock alert: KOSPI {s['chg']}% SOPPRESSO (candela sessione precedente = fantasma; "
              f"asof={s['asof']}, oggi Seoul={s['today']})", file=sys.stderr)
    if not sources:
        return None
    worst = min(s["chg"] for s in sources)
    return {"active": True, "threshold": THR, "sources": sources, "worst_chg": worst,
            "note": "Asia/futures Nasdaq oltre -2% con Wall Street chiusa: evidenza macro da valutare, nessuna azione imposta."}


def _margin_vs_gdp(md_millions):
    """Margin debt in % del PIL NOMINALE — la normalizzazione che pct_of_peak non da'.

    Perche' serve: "100% del picco storico" e' SATURO. Sulle 13 rilevazioni a disposizione il
    valore era il nuovo massimo in 11 casi: una metrica che dice 100% quasi sempre non distingue
    niente, e infatti l'etichetta di regime era gia' stata spostata sullo YoY (v-precedente).
    Rapportare la leva al PIL invece non satura e risponde alla domanda vera — quanto e' grande
    questa leva rispetto all'economia, non rispetto a se stessa. Giugno 2026: 4,71%, contro una
    mediana storica intorno al 2,4%. Verificato: FINRA 1.502.072 mln / PIL nominale FRED.

    Ritorna (pct, mediana_storica, percentile) oppure (None, None, None) se la serie manca.
    """
    try:
        gdp = fred_series("GDP", n=320)          # PIL nominale trimestrale, miliardi di $
    except Exception:  # noqa: BLE001
        return (None, None, None)
    if not gdp or not md_millions:
        return (None, None, None)
    cur_gdp = gdp[-1][1]
    if not cur_gdp:
        return (None, None, None)
    pct = round(md_millions / 1000.0 / cur_gdp * 100, 2)
    # mediana storica del rapporto: richiede la serie lunga del margin debt, che qui non c'e'.
    # Si usa il riferimento pubblicato (mediana ~2,38%) SOLO come contesto dichiarato, mai come
    # dato calcolato: e' un numero di fonte esterna e il payload deve dirlo.
    return (pct, 2.38, None)

def _finra_scrape(url):
    """Scrape della tabella FINRA (Mon-YY | debit balances $mln). Ritorna [(iso_date, val)] ordinati.
    HEADER DEDICATO (verificato sul campo, lug 2026): l'Akamai di finra.org risponde 403
    all'UA del modulo ("Chrome/124" + Accept:*/* = fingerprint browser incoerente) e 200
    a un UA generico SENZA Accept — era QUESTA la causa dei fallimenti, anche in CI."""
    MONTHS = {"Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
              "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12}
    html = requests.get(url, headers=FINRA_UA, timeout=25).text
    rows = re.findall(r"<td[^>]*>\s*([A-Z][a-z]{2})-(\d{2})\s*</td>\s*<td[^>]*>\s*\$?([\d,]+)", html)
    fs = []
    for mon, yy, val in rows:
        mnum = MONTHS.get(mon)
        if mnum:
            fs.append((f"20{yy}-{mnum:02d}-01", float(val.replace(",", ""))))
    fs.sort()
    return fs


BANDE_HY_OAS = ((0, 4, 96, 72), (4, 5, 44, 36), (5, 20, 32, 4))


def _punteggio_da_bande(v, bande):
    """Punteggio 0-100 ricavato dalle BANDE DICHIARATE, non da un'ancora scelta a mano.
    Ogni banda e' (da, a, punteggio_minimo, punteggio_massimo): dentro la banda il valore si
    muove, ma non esce MAI dalla fascia che porta il suo nome — cosi' il numero non puo'
    contraddire l'etichetta che gli sta accanto.
    ⚠⚠ QUESTA FUNZIONE DEVE DARE LO STESSO NUMERO DI `punteggioDaZone` IN assets/app.js. La
    prima stesura interpolava in modo diverso e per HY 2,71% dava 69 contro 88: due
    implementazioni della stessa formula che divergono — cioe' il difetto che questa riscrittura
    esiste per chiudere, ricreato nell'atto di chiuderlo. Un gate confronta i due su una griglia
    di valori: se divergono, la CI si rompe."""
    if v is None:
        return 50
    for da, a, s0, s1 in bande:
        if da <= v <= a:
            q = max(0.0, min(1.0, (v - da) / ((a - da) or 1)))
            return clamp(s0 + q * (s1 - s0))
    if v < bande[0][0]:
        return clamp(bande[0][2])
    return clamp(bande[-1][3])


FINRA_UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}
FINRA_PAGINE = ("https://www.finra.org/investors/learn-to-invest/advanced-investing/margin-statistics",
                "https://www.finra.org/rules-guidance/key-topics/margin-accounts/margin-statistics")
# il percorso che la pagina linkava il 17/10/2026: si usa SOLO se la pagina non ne dichiara uno
FINRA_XLSX_RISERVA = "https://www.finra.org/sites/default/files/2021-03/margin-statistics.xlsx"


def _mese_spostato(iso, mesi):
    """'AAAA-MM-01' spostato di `mesi` mesi di calendario (negativi = indietro). Per DATA, mai per
    posizione in una lista (v207, v393): un mese mancante resta un buco, non sposta il confronto."""
    t = int(iso[:4]) * 12 + int(iso[5:7]) - 1 + mesi
    return f"{t // 12:04d}-{t % 12 + 1:02d}-01"


def _finra_xlsx_righe(contenuto):
    """v496 — Le righe del file storico FINRA (margin-statistics.xlsx): [(iso_date, debit balances $ mln)].
    Un xlsx e' uno zip di XML: si legge con la libreria standard, senza dipendenze nuove (openpyxl nel CI
    non c'e'). Le colonne si trovano per INTESTAZIONE ('Year-Month', 'Debit Balances…'), mai per
    posizione: se FINRA le riordina, il parser segue invece di leggere la colonna sbagliata in silenzio
    (C10). Stringhe in linea, condivise o numeri; un mese scritto come data seriale Excel si converte."""
    import zipfile
    z = zipfile.ZipFile(io.BytesIO(contenuto))
    nomi = z.namelist()
    condivise = []
    if "xl/sharedStrings.xml" in nomi:
        ss = z.read("xl/sharedStrings.xml").decode("utf-8")
        condivise = [html.unescape(re.sub(r"<[^>]+>", "", si)) for si in re.findall(r"<si>(.*?)</si>", ss, re.S)]
    fogli = sorted(n for n in nomi if re.match(r"xl/worksheets/sheet\d+\.xml$", n))
    if not fogli:
        raise ValueError("xlsx FINRA senza fogli di lavoro")
    xml = z.read(fogli[0]).decode("utf-8")
    tabella = []
    for riga in re.findall(r"<row\b[^>]*>(.*?)</row>", xml, re.S):
        celle = {}
        for attr, corpo in re.findall(r"<c\b([^>]*?)(?:/>|>(.*?)</c>)", riga, re.S):
            mr = re.search(r'\br="([A-Z]+)\d+"', attr)
            if not mr:
                continue
            if 't="inlineStr"' in attr:
                v = html.unescape(re.sub(r"<[^>]+>", "", corpo or ""))
            elif 't="s"' in attr:
                mv = re.search(r"<v>(\d+)</v>", corpo or "")
                v = condivise[int(mv.group(1))] if mv and int(mv.group(1)) < len(condivise) else None
            else:
                mv = re.search(r"<v>([^<]*)</v>", corpo or "")
                v = mv.group(1) if mv else None
            celle[mr.group(1)] = v.strip() if isinstance(v, str) else v
        tabella.append(celle)
    col_mese = col_debito = None
    for i, celle in enumerate(tabella):
        for col, v in celle.items():
            if isinstance(v, str) and v.lower().startswith("year-month"):
                col_mese = col
            if isinstance(v, str) and v.lower().startswith("debit balances"):
                col_debito = col
        if col_mese and col_debito:
            corpo = tabella[i + 1:]
            break
    else:
        raise ValueError("xlsx FINRA: intestazioni 'Year-Month' / 'Debit Balances' non trovate")
    out = {}
    for celle in corpo:
        m, d = celle.get(col_mese), celle.get(col_debito)
        if m is None or d is None:
            continue
        mm = re.match(r"(\d{4})-(\d{2})$", m)
        if mm:
            iso = f"{mm.group(1)}-{mm.group(2)}-01"
        elif re.match(r"\d{4,6}(\.0+)?$", m):           # data seriale Excel (giorni dal 30/12/1899)
            g = datetime(1899, 12, 30) + timedelta(days=int(float(m)))
            iso = f"{g.year:04d}-{g.month:02d}-01"
        else:
            continue
        try:
            out[iso] = float(d)
        except ValueError:
            continue
    return sorted(out.items())


def _finra_storico(url_pagina):
    """v496 — Lo STORICO DATATO del margin debt: il file che la pagina FINRA linka, dal 1997. La tabella
    della pagina si e' accorciata a 12 mesi nell'ottobre 2026, e con 12 mesi il mese di un anno fa non
    c'e': la variazione annua spariva (v493). Il link si legge DALLA PAGINA — e' la fonte a dichiarare
    dove sta il file —, il percorso noto e' solo la riserva. Stesso UA della tabella: l'Akamai di
    finra.org risponde 403 a un UA da browser con Accept (gotcha gia' documentato)."""
    pagina = requests.get(url_pagina, headers=FINRA_UA, timeout=25).text
    m = (re.search(r'href="([^"]*margin-statistics[^"]*\.xlsx)"', pagina)
         or re.search(r'href="([^"]+\.xlsx)"', pagina))
    url = urllib.parse.urljoin("https://www.finra.org/", html.unescape(m.group(1))) if m else FINRA_XLSX_RISERVA
    r = requests.get(url, headers=FINRA_UA, timeout=30)
    r.raise_for_status()
    return _finra_xlsx_righe(r.content), url


def _unisci_finra(storico, tabella):
    """Una serie per DATA: lo storico del file, e sopra la tabella della pagina (e' cio' che FINRA
    mostra adesso: se il file e' indietro di un mese, la tabella lo completa). I mesi in comune che
    non coincidono si CONTANO e si dichiarano, mai si nascondono (v406)."""
    serie = dict(storico or [])
    discordi = sorted(d for d, v in (tabella or []) if d in serie and abs(serie[d] - v) > 0.5)
    aggiunti = sorted(d for d, _ in (tabella or []) if d not in serie)
    serie.update(dict(tabella or []))
    return sorted(serie.items()), {"mesi_storico": len(storico or []), "mesi_tabella": len(tabella or []),
                                   "dalla_tabella": aggiunti, "discordi": discordi}


def _margin_da_serie(fs, unione, url_storico):
    """Il blocco margin_debt da una serie DATATA [(iso, $ mln)]. Ogni confronto per DATA (v393): la
    variazione annua col mese di un anno prima, la mensile col mese prima — se il mese non c'e' e' un
    buco dichiarato, mai la posizione precedente della lista. Il percentile della variazione annua si
    calcola su tutte le variazioni annue dello storico: senza una distribuzione «+31%» non si colloca."""
    dz = dict(fs)
    data, cur = fs[-1]
    base_a, base_m = _mese_spostato(data, -12), _mese_spostato(data, -1)
    yoy = round((cur / dz[base_a] - 1) * 100, 1) if dz.get(base_a) else None
    mom = round((cur / dz[base_m] - 1) * 100, 1) if dz.get(base_m) else None
    annue = [(d, (v / dz[_mese_spostato(d, -12)] - 1) * 100) for d, v in fs if dz.get(_mese_spostato(d, -12))]
    lunga = len(fs) >= 120          # dieci anni: il massimo si legge dallo storico, non da un pavimento
    if lunga:
        peak_date, peak = max(fs, key=lambda t: t[1])
    else:
        HIST_ATH_FLOOR = 935904.0                   # ATH pre-2026 documentato (ott 2021)
        vals = [v for _, v in fs]
        peak = max(max(vals), HIST_ATH_FLOOR)
        peak_date = max(fs, key=lambda t: t[1])[0] if max(vals) >= HIST_ATH_FLOOR else "2021-10-01"
    rango = _rango_midrank((cur / dz[base_a] - 1) * 100, [y for _, y in annue]) if yoy is not None else None
    mx = max(annue, key=lambda t: t[1]) if annue else None
    _md_gdp = _margin_vs_gdp(cur)     # una sola chiamata: la serie PIL si scarica una volta
    return {
        "value": round(cur), "peak": round(peak),
        "pct_of_peak": round(cur / peak * 100, 1),
        # ⚠ la chiave si chiama "qoq" per ragioni storiche ma contiene la variazione
        # MENSILE (mom): la UI la etichettava "trim." — corretto in v175. Non rinominata
        # per non rompere i data.json già pubblicati che la CI usa in carry-forward.
        "yoy": yoy, "qoq": mom, "date": data, "peak_date": peak_date,
        # v188: leva rapportata al PIL — l'unica delle due che non sia satura
        "pct_of_gdp": _md_gdp[0], "gdp_median_ref": _md_gdp[1],
        "series": "FINRA debit balances (mensile)",
        "history": [round(v) for _, v in fs[-24:]],
        # v496 — lo storico DATATO e la variazione annua con la sua distribuzione
        "storia": [[d, round(v)] for d, v in fs[-36:]],
        "yoy_base": {"date": base_a, "value": round(dz[base_a])} if yoy is not None else None,
        # un arrotondamento solo, dal valore pieno e per eccesso sul mezzo come Math.round di dgPercentile:
        # arrotondare a un decimale e poi all'intero da' 82 in Python e 83 in JS sullo stesso 82,46 (v415)
        "yoy_rango": math.floor(rango + 0.5) if rango is not None else None,
        "yoy_campione": ({"n": len(annue), "dal": annue[0][0], "al": annue[-1][0]} if annue else None),
        "yoy_max": {"value": round(mx[1], 1), "date": mx[0]} if mx else None,
        "storico_mesi": len(fs), "storico_dal": fs[0][0],
        "fonte_storico": url_storico, "unione": unione,
        "fetched_at": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
    }


def fetch_margin_debt(prev_md=None):
    """Margin Debt: leva a credito reale sui conti titoli. CATENA DI FONTI (post-incidente
    "widget congelato a $622 mld Z.1 mentre FINRA stampava $1,42T"):
    1. FINRA, due canali sulla stessa serie: il FILE STORICO (xlsx, dal 1997, v496) che la pagina
       linka, e la TABELLA della pagina (12 mesi dall'ottobre 2026), su DUE URL; si uniscono per data.
       NB: finra.org è dietro Akamai e da IP datacenter (GitHub Actions) può rispondere con
       challenge → per questo esiste il passo 2;
    2. CARRY-FORWARD: se FINRA non risponde ma il run PRECEDENTE aveva un dato FINRA con
       reference date ≤ 90 giorni, quel dato è ANCORA VALIDO (serie mensile con ~1 mese di
       lag di pubblicazione): lo riporto avanti marcato carried=True. Un dato mensile vero
       di 2 mesi batte una serie sbagliata di oggi;
    3. Fed Z.1 (misura DIVERSA e più piccola: conti a margine broker-dealer) SOLO come ultima
       spiaggia, marcata unreliable=True: validate_macro e la UI la trattano come inaffidabile.
    Plausibilità 2026: un valore FINRA < $800 mld = spazzatura → scartato a monte."""
    tabella, storico, url_storico = [], [], None
    for url in FINRA_PAGINE:
        try:
            fs = _finra_scrape(url)
            if len(fs) >= 6 and fs[-1][1] >= 800_000:      # threshold plausibilità 2026 ($ mln)
                tabella = fs
                break
        except Exception as e:  # noqa: BLE001
            print(f"!! margin debt FINRA scrape ({url.split('/')[-2]}): {e}", file=sys.stderr)
    for url in FINRA_PAGINE:
        try:
            st, u = _finra_storico(url)
            if len(st) >= 25 and st[-1][1] >= 800_000:
                storico, url_storico = st, u
                break
            print(f"!! margin debt FINRA storico ({url.split('/')[-2]}): {len(st)} mesi, ultimo "
                  f"{st[-1] if st else None} — scartato", file=sys.stderr)
        except Exception as e:  # noqa: BLE001
            print(f"!! margin debt FINRA storico ({url.split('/')[-2]}): {e}", file=sys.stderr)
    if tabella or storico:
        fs, unione = _unisci_finra(storico, tabella)
        if len(fs) >= 6 and fs[-1][1] >= 800_000:
            if unione["discordi"]:
                print(f"·· margin debt: file e tabella FINRA discordano su {', '.join(unione['discordi'])} "
                      "— vale la tabella, che e' cio' che la pagina mostra adesso", file=sys.stderr)
            return _margin_da_serie(fs, unione, url_storico)

    # 2) carry-forward dell'ultimo FINRA valido (serie mensile: resta attuale ~90 giorni)
    if prev_md and "FINRA" in str(prev_md.get("series", "")) and prev_md.get("date") and prev_md.get("value", 0) >= 800_000:
        try:
            age = (datetime.now(timezone.utc).date() - datetime.fromisoformat(prev_md["date"]).date()).days
            if age <= 90:
                out = dict(prev_md)
                out["carried"] = True                      # dichiarato: riportato dal run precedente
                print(f"·· margin debt: scrape FINRA ko, carry-forward del dato {prev_md['date']} (età {age}g)", file=sys.stderr)
                return out
        except Exception:  # noqa: BLE001
            pass

    # 3) ultima spiaggia: Fed Z.1 — misura diversa, MARCATA inaffidabile per il risk management
    try:
        s = fred_series("BOGZ1FL663067003Q", n=1200)       # tutta la storia disponibile
    except Exception:  # noqa: BLE001
        s = []
    if len(s) < 20:
        return None
    vals = [v for _, v in s]
    cur, peak = vals[-1], max(vals)
    return {
        "value": round(cur), "peak": round(peak),
        "pct_of_peak": round(cur / peak * 100, 1) if peak else None,
        "yoy": round((cur / vals[-5] - 1) * 100, 1) if len(vals) >= 5 and vals[-5] else None,
        "qoq": round((cur / vals[-2] - 1) * 100, 1) if len(vals) >= 2 and vals[-2] else None,
        "date": s[-1][0], "peak_date": max(s, key=lambda t: t[1])[0],
        "series": "Fed Z.1 margin accounts (broker-dealer)",
        "unreliable": True,   # NON è la serie FINRA: misura diversa → la UI/prompt devono urlarlo
        "history": [round(v) for v in vals[-24:]],
    }



# ═══ v465 — LA CREPA SI APRE DALLA FASCIA PEGGIORE ═══════════════════════════════════════
# Lo spread high yield AGGREGATO (BAMLH0A0HYM2) e' una media pesata dove le emittenti migliori
# pesano di piu': quando il credito comincia a cedere, cede prima la fascia CCC, la piu'
# rischiosa. Misurato il 06/10/2026: CCC 12,11% (massimo dei tre anni pubblicati, +2,4 pp sul
# minimo di 60 sedute) con l'aggregato fermo al 3,1%.
# ⚠ Il segnale e' la SALITA dal minimo recente, non il livello: il livello normale della CCC
#   cambia col ciclo e il CSV pubblico di FRED porta solo ~3 anni (licenza ICE), quindi una
#   soglia di livello sarebbe una tacca senza storia (v240). La soglia della salita e' una
#   CONVENZIONE scelta col CEO (memoria/LIBRO.md §1ter), non un dato.
# ═══ v497 — CDS A 5 ANNI: IL CREDITO PREZZATO DAL MERCATO, NOME PER NOME ═══════════════════
# Il CEO ha chiesto (17/10/2026) di monitorare l'andamento dei CDS sulle azioni in portafoglio e
# in watchlist. La v367 aveva risposto che i CDS su singolo nome sono a pagamento — vero per lo
# STORICO e per l'insieme completo dei prezzi Markit — e aveva messo al loro posto i fatti di
# bilancio che lo spread misura. Rimisurato: ICE Clear Credit, la camera di compensazione dei
# CDS, dichiara di pubblicare GRATIS i prezzi di fine giornata dei CDS A 5 ANNI su singolo nome
# e sugli indici. Il 16/10/2026: 690 entita' compensate; dei nostri nomi 4 posizioni (AMD, NVDA,
# CRWV, SK hynix) e 22 sorvegliati, piu' la Repubblica Italiana, emittente del BTP.
# ⚠ IL FATTO E' IL PREZZO: 100 meno i punti pagati in anticipo su una cedola fissa (100 o 500
#   pb). Lo spread in punti base e' una CONVERSIONE, con la convenzione di mercato in forma
#   semplificata (recupero 40%, intensita' di default costante, tasso piatto all'EFFR, proxy
#   della curva SOFR), ed e' dichiarata come tale. Misurata sui 150 contratti in dollari che ICE
#   quota con due cedole: la stessa societa' esce allo stesso spread entro 2,7 pb di mediana. Se
#   il modello o il tasso fossero sbagliati, due cedole darebbero due spread — col Treasury a 5
#   anni lo scarto saliva a 6,9 pb, ed e' per questo che il tasso e' l'EFFR (tasso_cds). Oltre
#   ~30 punti anticipati lo spread dipende dal recupero assunto (scarti da 200 pb sui nomi in
#   dissesto): li' vale il prezzo.
# ⚠ NON C'E' STORICO GRATUITO: ICE pubblica solo l'ultimo giorno e lo storico Markit e' a
#   licenza. La pipeline lo ACCUMULA in data/cds_storia.jsonl, una riga per giorno di
#   compensazione con il contratto standard di ogni entita' in dollari: un giorno non letto e'
#   perso per sempre, ed e' per questo che sta qui, che gira 14-15 volte al giorno, e non in uno
#   strumento di sessione. Tutte le entita' e non solo le nostre: un nome aggiunto domani alla
#   watchlist trova lo storico gia' raccolto.
# ⚠ L'ABBINAMENTO TITOLO → ENTITA' E' SCRITTO, NON INDOVINATO (config/cds_entita.json): per nome
#   un algoritmo dava Super Micro → SUPERVALU e BlackRock → Black & Decker (classe v399, v448).
# ⚠ La diffusione pubblica SEC dei CDS (DTCC) risponde 403 dall'ambiente di sviluppo: non e' la fonte.
#   v498 — e 403 anche dai runner di GitHub (misurato il 17/10/2026 con una sonda su un ramo usa e getta),
#   mentre l'archivio web ha solo due fotografie dell'API di ICE (maggio e luglio 2024): uno storico GRATUITO
#   dei CDS su singolo nome non e' raggiungibile, e quello che serve alla tenuta lo raccoglie questa pipeline.
# ⚠⚠ v508 — ICE PUBBLICA LO STESSO GIORNO A ONDATE, PER AREA, e ogni entita' porta la propria data. Misurato sui run
#   dal 19 al 23/10/2026: verso le 09 UTC l'Asia-Pacifico (51 entita' coi contratti in dollari), fra le 14:20 e le 17:40
#   l'Europa (343), fra le 19:50 e le 21:05 il Nord America con gli indici CDX (697). Fino alla v507 la lettura teneva
#   la sola data piu' recente — per tutta la giornata, la prima ondata — e lo storico scriveva un giorno alla prima
#   lettura e rifiutava le successive («e' la stessa pubblicazione»): dal 19 al 22/10 ha tenuto 51 entita' su ~430 e
#   nessun indice, mentre i run della sera leggevano la pubblicazione intera e la buttavano. Ora ogni entita' porta i
#   contratti della SUA ultima data, lo storico si COMPLETA per data, e le misure di un nome si fanno sullo storico fino
#   alla data del nome. I prezzi di una giornata non cambiano fra le ondate: i 51 delle 09:11 del 23/10 coincidono al
#   centesimo con quelli della sera.
ICE_CDS_NOMI = "https://www.ice.com/api/cds-settlement-prices/icc-single-names"
ICE_CDS_INDICI = "https://www.ice.com/api/cds-settlement-prices/icc-indexes"
CDS_STORIA = ROOT / "data" / "cds_storia.jsonl"
# v512 — i giorni di ICE letti da una sessione d'analisi e non ancora nello storico (scripts/fonti_titoli.py)
CDS_SESSIONE = ROOT / "memoria" / "cds_sessione.jsonl"
CDS_ENTITA = ROOT / "config" / "cds_entita.json"
CDS_RECUPERO = 0.40       # convenzione di mercato per il debito senior non garantito
CDS_PUNTI_MAX = 30.0      # oltre, lo spread equivalente dipende dal recupero assunto: vale il prezzo
CDS_STORIA_MAX = 520      # circa due anni di giorni di compensazione
CDS_SEDUTE_VAR = (5, 21, 63)
CDS_SEDUTE_PROVA = 21     # v498 — la finestra della prova di tenuta: un mese di giorni di compensazione RACCOLTI
CDS_SEDUTE_RAPIDA = 5     # v501 — la finestra del rincaro IMPROVVISO (richiesta del CEO del 18/10/2026): una settimana
CDS_RANGO_MIN = 60        # v501 — sotto, il percentile della settimana fra quelle del nome stesso non dice niente
CDS_FAMIGLIA = {100: "IG", 500: "HY"}   # la cedola dice in che fascia il mercato tratta il nome
CDS_STORIA_MINMAX = 20    # sotto, minimo e massimo dello storico raccolto non dicono niente
CDS_DOC_PREF = ("XR14", "CR14", "MR14", "MM14", "XR", "CR", "MR", "MM")
CDS_RIPIEGO_GIORNI = 5    # v508 — senza ICE, l'ultimo giorno di ogni entita' fra gli ultimi 5 raccolti
CDS_PARZIALE_ETA = 7      # v508 — un giorno raccolto a meta' e non dichiarato suona per una settimana


def _cds_date_standard(t0, scadenza):
    """Le date dei CDS standard (20 marzo, giugno, settembre, dicembre) dalla precedente a t0
    fino alla scadenza. Senza aggiustamento per i festivi: uno o due giorni su cinque anni."""
    out, anno = [], t0.year - 1
    while True:
        for mese in (3, 6, 9, 12):
            d = datetime(anno, mese, 20).date()
            if d > scadenza:
                return out
            out.append(d)
        anno += 1


def _cds_gambe(lam, t0, scadenza, tasso, recupero=CDS_RECUPERO):
    """(valore della protezione, annualita' rischiosa PULITA) per un'intensita' di default lam.
    Pulita = meno il rateo dalla data standard precedente al giorno dopo t0: il prezzo che ICE
    pubblica e' pulito, quindi a prezzo 100 lo spread coincide con la cedola."""
    passo = t0 + timedelta(days=1)
    date_std = _cds_date_standard(t0, scadenza)
    prima = [d for d in date_std if d <= t0]
    if not prima:
        return None
    inizio = prima[-1]

    def anni(d):
        return (d - t0).days / 365.0

    ann, prec = 0.0, inizio
    for d in (x for x in date_std if x > t0):
        fraz = (d - prec).days / 360.0
        ti, tp = anni(d), max(anni(prec), 0.0)
        qi, qp = math.exp(-lam * ti), math.exp(-lam * tp)
        sc = math.exp(-tasso * ti)
        ann += fraz * sc * qi + 0.5 * fraz * sc * (qp - qi)    # rateo pagato al default, a meta' periodo
        prec = d
    ann -= (passo - inizio).days / 360.0
    k = lam + tasso
    prot = (1 - recupero) * lam / k * (math.exp(-k * anni(passo)) - math.exp(-k * anni(scadenza)))
    return prot, ann


def spread_cds(prezzo, cedola_pb, t0, scadenza, tasso, recupero=CDS_RECUPERO):
    """Lo spread equivalente in pb dal prezzo pubblicato (tasso in decimali). None fuori dal
    dominio del modello: un prezzo che nessuna intensita' di default riproduce non e' uno spread."""
    try:
        prezzo, c = float(prezzo), float(cedola_pb) / 1e4
    except (TypeError, ValueError):
        return None
    if tasso is None or not (0 < prezzo < 200) or scadenza <= t0 + timedelta(days=1):
        return None
    u = (100.0 - prezzo) / 100.0

    def f(lam):
        g = _cds_gambe(lam, t0, scadenza, tasso, recupero)
        return g[0] - c * g[1] - u

    lo, hi = 1e-9, 5.0
    try:
        if f(lo) > 0 or f(hi) < 0:
            return None
    except (TypeError, OverflowError):
        return None
    for _ in range(100):
        mid = (lo + hi) / 2
        if f(mid) < 0:
            lo = mid
        else:
            hi = mid
    prot, ann = _cds_gambe((lo + hi) / 2, t0, scadenza, tasso, recupero)
    return prot / ann * 1e4 if ann > 0 else None


def _cds_strumento(nome):
    """'ORCLE.SNRFOR.USD.XR14.100.2031-12-20' → dict; None se la forma non e' quella attesa."""
    p = str(nome or "").split(".")
    if len(p) < 6:
        return None
    try:
        return {"codice": ".".join(p[:-5]), "livello": p[-5], "valuta": p[-4], "clausola": p[-3],
                "cedola": int(p[-2]), "scadenza": datetime.fromisoformat(p[-1]).date()}
    except ValueError:
        return None


def contratto_standard(contratti):
    """Fra i contratti di una entita' quello che il mercato tratta come standard: senior non
    garantito, in dollari, definizioni ISDA del 2014 prima delle precedenti, e fra le cedole
    quella col prezzo piu' vicino a 100, cioe' quella che corrisponde al merito di credito del
    nome. E' una scelta dichiarata, non un dato (v240)."""
    c = [x for x in (contratti or []) if x.get("livello") == "SNRFOR" and x.get("valuta") == "USD"
         and x.get("clausola") in CDS_DOC_PREF and x.get("prezzo") is not None]
    if not c:
        return None
    pref = min(CDS_DOC_PREF.index(x["clausola"]) for x in c)
    c = [x for x in c if CDS_DOC_PREF.index(x["clausola"]) == pref]
    return min(c, key=lambda x: (abs(100.0 - x["prezzo"]), x["cedola"]))


def leggi_cds_ice(get=None):
    """Una lettura di ICE: {'data', 'scadenza', 'scadenze', 'date', 'entita': {codice: {'nome', 'data', 'contratti'}},
    'indici', 'scartati'}. Un errore di rete si PROPAGA al chiamante, che lo dichiara: 'nessun prezzo' e 'ICE non ha
    risposto' si leggono uguali e significano l'opposto (v389).
    v508 — OGNI ENTITA' PORTA LA SUA DATA. ICE pubblica lo stesso giorno a ondate, per area (vedi in testa): fino alla
    v507 qui si teneva la sola data piu' recente, e per tutta la giornata — fino all'ondata nordamericana della sera —
    i nomi americani risultavano «non quotati oggi» mentre ICE pubblicava il loro prezzo del giorno prima. Ora ogni
    entita' tiene i contratti della SUA ultima data: e' l'ultimo dato ufficiale, con la sua data (v396). Dentro una
    entita' un contratto di una data piu' vecchia non entra e si conta fra gli scartati: mescolarli farebbe una
    fotografia mai esistita (classe v186). 'data' e' la data piu' recente letta, 'date' quante entita' porta ciascuna."""
    get = get or (lambda u: http_get(u, tries=2, timeout=40))
    righe = get(ICE_CDS_NOMI).json()
    contr = []
    for x in righe or []:
        s = _cds_strumento(x.get("instrumentName"))
        try:
            pz = float(x.get("eodPrice"))
        except (TypeError, ValueError):
            continue
        if s:
            s.update(prezzo=pz, data=str(x.get("clearingDate") or "")[:10], nome=x.get("name"))
            contr.append(s)
    contr = [s for s in contr if s["data"]]
    if not contr:
        return {"data": None, "scadenza": None, "scadenze": {}, "date": {}, "entita": {}, "indici": {}, "scartati": 0}
    gruppi = collections.defaultdict(list)
    for s in contr:
        gruppi[s["codice"]].append(s)
    entita, scartati = {}, 0
    for cod, lst in sorted(gruppi.items()):
        d = max(s["data"] for s in lst)
        tieni = [s for s in lst if s["data"] == d]
        scartati += len(lst) - len(tieni)
        entita[cod] = {"nome": tieni[0]["nome"], "data": d, "contratti": tieni}
    date = collections.Counter(e["data"] for e in entita.values())
    data = max(date)
    # la scadenza standard di ogni data, la piu' comune fra i suoi contratti: rotola il 20 marzo e il 20 settembre, e
    #   nei giorni a cavallo due ondate possono portarne due diverse
    scadenze = {d: collections.Counter(s["scadenza"] for e in entita.values() if e["data"] == d
                                       for s in e["contratti"]).most_common(1)[0][0] for d in date}
    indici = {}
    try:
        for x in get(ICE_CDS_INDICI).json() or []:
            m = re.match(r"^CDX-NA(IG|HY)S(\d+)V(\d+)-5Y$", str(x.get("instrumentName") or ""))
            dx = str(x.get("clearingDate") or "")[:10]
            if not m or not dx:
                continue
            fam, ser, ver = m.group(1), int(m.group(2)), int(m.group(3))
            try:
                pz = float(x.get("eodPrice"))
            except (TypeError, ValueError):
                continue
            # ⚠ prima la data piu' recente (v508: gli indici arrivano con l'ondata nordamericana, e fino ad allora sono
            #   del giorno prima), poi la serie piu' alta, e dentro la serie la versione piu' alta: la regola sta nella
            #   FORMA del nome, non in un numero di serie scritto qui (v410)
            k = (dx, ser, ver)
            if fam not in indici or k > (indici[fam]["data"], indici[fam]["serie"], indici[fam]["versione"]):
                # cedola del contratto: 100 pb sull'IG, 500 pb sull'HY (specifica dell'indice)
                indici[fam] = {"serie": ser, "versione": ver, "prezzo": pz, "cedola": 100 if fam == "IG" else 500,
                               "data": dx}
    except Exception as e:  # noqa: BLE001 — gli indici sono un contorno: il loro buco si dichiara
        print(f"!! indici CDX non letti: {e}", file=sys.stderr)
    return {"data": data, "scadenza": scadenze[data], "scadenze": scadenze, "date": dict(sorted(date.items())),
            "entita": entita, "indici": indici, "scartati": scartati}


def riga_storia_cds(lettura, tasso_pct, data=None):
    """La riga di UN giorno: per ogni entita' di quel giorno il contratto standard come [cedola, prezzo] (piu' la
    scadenza se diversa da quella del giorno), e gli indici di quel giorno. v508 — una lettura porta piu' date (le
    ondate di ICE): `data` sceglie quale, e senza vale la piu' recente. None se quel giorno non porta niente."""
    if not lettura or not lettura.get("data"):
        return None
    d = data or lettura["data"]
    scad = (lettura.get("scadenze") or {}).get(d) or lettura["scadenza"]
    p = {}
    for cod, e in sorted(lettura["entita"].items()):
        if (e.get("data") or lettura["data"]) != d:
            continue
        c = contratto_standard(e["contratti"])
        if c:
            p[cod] = [c["cedola"], c["prezzo"]] + ([c["scadenza"].isoformat()] if c["scadenza"] != scad else [])
    i = {f: [v["serie"], v["versione"], v["cedola"], v["prezzo"]] for f, v in sorted(lettura["indici"].items())
         if (v.get("data") or lettura["data"]) == d}
    if not p and not i:
        return None
    return {"d": d, "m": scad.isoformat(), "r": tasso_pct, "p": p, "i": i}


def righe_storia_cds(lettura, tasso_pct):
    """v508 — le righe di TUTTI i giorni che una lettura porta, dal piu' vecchio: verso le 09 UTC l'Asia-Pacifico e'
    gia' al giorno nuovo, l'Europa e il Nord America (con gli indici) ancora a quello prima."""
    if not lettura or not lettura.get("data"):
        return []
    date = set(lettura.get("date") or {}) | {v.get("data") for v in (lettura.get("indici") or {}).values() if v.get("data")}
    out = [riga_storia_cds(lettura, tasso_pct, d) for d in sorted(date or {lettura["data"]})]
    return [r for r in out if r]


def leggi_storia_cds(percorso=CDS_STORIA):
    righe = []
    try:
        testo = percorso.read_text(encoding="utf-8")
    except FileNotFoundError:
        return []
    for l in testo.splitlines():
        try:
            r = json.loads(l)
        except ValueError:
            continue
        if isinstance(r, dict) and r.get("d"):
            righe.append(r)
    return sorted(righe, key=lambda r: r["d"])


def unisci_storia_cds(storia, righe, massimo=CDS_STORIA_MAX, inserisci_vecchi=False):
    """v508 — LO STORICO SI COMPONE PER DATA. ICE pubblica lo stesso giorno a ondate: fino alla v507 la prima lettura
    di un giorno ne scriveva la riga e le successive si rifiutavano («e' la stessa pubblicazione»), cosi' dal 19 al
    22/10/2026 lo storico ha tenuto solo l'Asia-Pacifico. Ora una riga si COMPLETA: le entita' e gli indici che mancano
    entrano, quelli gia' raccolti non cambiano — il prezzo di compensazione di un giorno non cambia fra le ondate
    (misurato il 23/10), e se ne arrivasse uno diverso resta il primo e si conta fra i difformi.
    Un giorno NUOVO entra solo se e' piu' recente dell'ultimo raccolto: una data piu' vecchia senza la sua riga sarebbe
    una risposta fuori ordine, e si conta. Il tetto tiene gli ultimi `massimo` giorni.
    Restituisce (storia, esito) con esito = {'nuove', 'completate': {giorno: voci aggiunte}, 'difformi',
    'fuori_ordine', 'cambiato'}."""
    st = list(storia or [])
    per = {r["d"]: k for k, r in enumerate(st)}
    esito = {"nuove": [], "completate": {}, "difformi": 0, "fuori_ordine": [], "inseriti": []}
    for R in sorted((x for x in (righe or []) if x and x.get("d")), key=lambda x: x["d"]):
        d = R["d"]
        if d in per:
            r = st[per[d]]
            p, i, m = dict(r.get("p") or {}), dict(r.get("i") or {}), r.get("m")
            aggiunte = 0
            for cod, v in (R.get("p") or {}).items():
                # la scadenza si riscrive rispetto a quella della RIGA: una riga ha una scadenza di riferimento sola
                scad = v[2] if len(v) > 2 else R.get("m")
                v2 = [v[0], v[1]] + ([scad] if scad != m else [])
                if cod not in p:
                    p[cod] = v2
                    aggiunte += 1
                elif p[cod] != v2:
                    esito["difformi"] += 1
            for f, v in (R.get("i") or {}).items():
                if f not in i:
                    i[f] = v
                    aggiunte += 1
                elif i[f] != v:
                    esito["difformi"] += 1
            if aggiunte:
                st[per[d]] = {**r, "p": dict(sorted(p.items())), "i": dict(sorted(i.items()))}
                esito["completate"][d] = aggiunte
        elif not st or d > st[-1]["d"]:
            st.append(R)
            per[d] = len(st) - 1
            esito["nuove"].append(d)
        elif inserisci_vecchi:
            # v512 — un giorno PIU' VECCHIO dell'ultimo e assente dallo storico: lo porta la lettura di una sessione
            #   d'analisi (memoria/cds_sessione.jsonl), che lo ha letto da ICE quando era l'ultimo pubblicato e la
            #   pipeline non girava. Entra al suo posto PER DATA; una risposta fuori ordine di ICE resta rifiutata
            #   (inserisci_vecchi=False), perche' li' una data vecchia e' un'anomalia della fonte, non un giorno ritrovato
            k = next(i for i, x in enumerate(st) if x["d"] > d)
            st.insert(k, R)
            per = {x["d"]: i for i, x in enumerate(st)}
            esito["inseriti"].append(d)
        else:
            esito["fuori_ordine"].append(d)
    esito["cambiato"] = bool(esito["nuove"] or esito["completate"] or esito["inseriti"])
    return st[-massimo:], esito


def _cds_riga_parziale(r):
    """v508 — un giorno raccolto a meta': DICHIARATO nella riga (i giorni dal 19 al 22/10/2026, ricostruiti dove si
    poteva), oppure senza gli indici CDX, che arrivano con l'ondata nordamericana di ICE. Un nome assente da un giorno
    cosi' non e' «non quotato»: quel giorno non e' stato letto."""
    return bool(r) and (bool(r.get("parziale")) or not r.get("i"))


def _cds_motivo_parziale(r):
    return (r or {}).get("parziale") or "mancano gli indici CDX, che arrivano con l'ultima ondata di ICE"


def lettura_da_storia(storia, giorni=CDS_RIPIEGO_GIORNI):
    """v508 — il ripiego quando ICE non risponde: per ogni entita' e per ogni indice l'ULTIMO giorno raccolto in cui
    compare, fra gli ultimi `giorni` — un giorno raccolto a meta' non cancella i nomi che porta il giorno prima — con la
    sua data (v396). I nomi delle entita' lo storico non li porta: resta il codice."""
    if not storia:
        return None
    ent, ind = {}, {}
    for r in storia[-giorni:]:
        for c, v in (r.get("p") or {}).items():
            ent[c] = {"nome": c, "data": r["d"], "contratti": [{
                "livello": "SNRFOR", "valuta": "USD", "clausola": "XR14", "cedola": v[0], "prezzo": v[1],
                "scadenza": datetime.fromisoformat(v[2] if len(v) > 2 else r["m"]).date()}]}
        for f, v in (r.get("i") or {}).items():
            ind[f] = {"serie": v[0], "versione": v[1], "cedola": v[2], "prezzo": v[3], "data": r["d"]}
    u = storia[-1]
    date = collections.Counter(e["data"] for e in ent.values())
    return {"data": u["d"], "scadenza": datetime.fromisoformat(u["m"]).date(),
            "scadenze": {r["d"]: datetime.fromisoformat(r["m"]).date() for r in storia[-giorni:]},
            "date": dict(sorted(date.items())), "entita": ent, "indici": ind, "scartati": 0}


def riepilogo_storia_cds(storia):
    """v508 — lo storico raccolto, coi giorni raccolti a meta' NOMINATI (v406): «6 giorni» senza dire che quattro
    portano solo l'Asia-Pacifico si legge come sei giorni completi. L'ultimo giorno senza gli indici e senza una
    dichiarazione e' «in corso» (l'ondata nordamericana non e' ancora arrivata), non un buco; quelli non dichiarati
    li sorveglia validate_macro."""
    out = {"giorni": len(storia), "dal": storia[0]["d"] if storia else None}
    parz, nuovi, motivi, ric = [], [], {}, {}
    # le misure guardano al piu' gli ultimi max(CDS_SEDUTE_VAR)+1 giorni raccolti: un giorno a meta' piu' vecchio non
    #   entra piu' in nessuna finestra, e nominarlo ogni giorno per due anni sarebbe un avviso che suona sempre (v421)
    recenti = {r["d"] for r in storia[-(max(CDS_SEDUTE_VAR) + 1):]}
    for k, r in enumerate(storia):
        if not _cds_riga_parziale(r):
            continue
        if k == len(storia) - 1 and not r.get("parziale"):
            out["in_corso"] = r["d"]
            continue
        parz.append(r["d"])
        # il motivo lo porta la riga (una dichiarazione scritta una volta, dove il fatto e' accaduto), non chi la stampa
        motivi[r["d"]] = _cds_motivo_parziale(r)
        if (r.get("ricostruiti") or {}).get("fonte"):
            ric[r["d"]] = r["ricostruiti"]["fonte"]
        if not r.get("parziale"):
            nuovi.append(r["d"])
    if parz:
        out["parziali"] = parz
        out["parziali_motivi"] = motivi
        out["parziali_recenti"] = [d for d in parz if d in recenti]
        out["parziali_vecchi"] = sum(1 for d in parz if d not in recenti)
    if ric:
        out["ricostruiti"] = ric
    if nuovi:
        out["parziali_non_dichiarati"] = nuovi
    return out


def scrivi_storia_cds(storia, percorso=CDS_STORIA):
    percorso.parent.mkdir(parents=True, exist_ok=True)
    tmp = percorso.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in storia),
                   encoding="utf-8")
    tmp.replace(percorso)


def _cds_pb_riga(r, v):
    t0 = datetime.fromisoformat(r["d"]).date()
    scad = datetime.fromisoformat(v[2] if len(v) > 2 else r["m"]).date()
    tasso = r.get("r")
    return spread_cds(v[1], v[0], t0, scad, tasso / 100 if tasso is not None else None)


def serie_cds(storia, codice):
    """[(data, pb)] di una entita', dal prezzo e dal tasso di QUEL giorno. Un giorno in cui
    l'entita' manca e' un buco, non uno zero (v205)."""
    out = []
    for r in storia:
        v = (r.get("p") or {}).get(codice)
        if v:
            out.append((r["d"], _cds_pb_riga(r, v)))
    return out


def serie_indice_cds(storia, fam):
    """[(data, pb, serie)] di un indice CDX: la serie viaggia col numero perche' al cambio di
    serie (marzo e settembre) cambia il paniere, e una variazione a cavallo non e' una variazione."""
    out = []
    for r in storia:
        v = (r.get("i") or {}).get(fam)
        if v:
            out.append((r["d"], _cds_pb_riga(r, [v[2], v[3]]), v[0]))
    return out


def variazioni_cds(storia, serie, sedute=CDS_SEDUTE_VAR):
    """Variazione in pb su n giorni di compensazione RACCOLTI, per DATA (v207): la base e' il
    giorno n posizioni indietro nell'elenco dei giorni, e se l'entita' quel giorno manca la
    variazione e' un buco. La data della base viaggia col numero."""
    giorni = [r["d"] for r in storia]
    per_data = {x[0]: x for x in serie}
    if not giorni or giorni[-1] not in per_data or per_data[giorni[-1]][1] is None:
        return {}
    ult = per_data[giorni[-1]]
    out = {}
    for n in sedute:
        if len(giorni) <= n:
            continue
        b = per_data.get(giorni[-1 - n])
        if b is None or b[1] is None:
            o = {"da": giorni[-1 - n], "pb": None}
            # v508 — un nome assente da un giorno raccolto a meta' non era «non quotato»: quel giorno non e' stato letto
            if b is None and _cds_riga_parziale(storia[-1 - n]):
                o["nota"] = f"il {giorni[-1 - n]} lo storico e' stato raccolto a meta'"
            out[str(n)] = o
        elif len(b) > 2 and b[2] != ult[2]:
            out[str(n)] = {"da": giorni[-1 - n], "pb": None, "nota": "cambio di serie dell'indice"}
        else:
            out[str(n)] = {"da": giorni[-1 - n], "pb": round(ult[1] - b[1], 1)}
    return out


def finestra_cds(storia, codice, cedola, n=CDS_SEDUTE_PROVA):
    """v498 — la misura della prova di tenuta sul CDS (decisione del CEO del 17/10/2026, LIBRO.md §1sexies):
    la variazione dello spread del nome in n giorni di compensazione RACCOLTI, accanto a quella dell'indice
    CDX della stessa cedola sugli STESSI due giorni, e l'ECCESSO del nome sull'indice — il rapporto fra le
    due crescite meno uno. Conta la parte del nome: se si allarga tutto il mercato del credito, e' il semaforo
    a parlare (famiglia credito), e contarlo anche qui sarebbe lo stesso segnale due volte (B3).
    Ogni stato si dichiara, e solo 'misurato' porta i numeri (v406):
    - storico corto: meno di n+1 giorni raccolti — la prova non e' ancora in funzione (lo storico gratuito non
      esiste, lo raccoglie questa pipeline dal primo giorno);
    - buco: il nome non e' quotato in uno dei due giorni (un buco, non uno zero: v205);
    - cambio di scadenza: la scadenza standard a 5 anni rotola il 20 marzo e il 20 settembre, e ICE pubblica
      solo quella corrente — una variazione a cavallo mescolerebbe due scadenze;
    - indice n.d. o cambio di serie: senza lo stesso indice, nella stessa serie e versione, nei due giorni, la
      parte del mercato non si toglie (al cambio di serie cambia il paniere);
    - spread n.d.: prezzo o tasso fuori dal dominio della conversione."""
    st = storia or []
    if len(st) <= n:
        return {"stato": "storico corto", "n": n, "giorni": len(st), "servono": n + 1,
                "dal": st[0]["d"] if st else None,
                # v508 — quanti di quei giorni portano il nome: un giorno raccolto a meta' conta fra i giorni, non per lui
                "giorni_nome": sum(1 for r in st if codice in (r.get("p") or {}))}
    rb, ra = st[-1 - n], st[-1]
    fam = CDS_FAMIGLIA.get(cedola)
    out = {"n": n, "da": rb["d"], "a": ra["d"], "indice": fam}
    vb, va = (rb.get("p") or {}).get(codice), (ra.get("p") or {}).get(codice)
    if vb is None or va is None:
        rr = rb if vb is None else ra
        if _cds_riga_parziale(rr):
            # v508 — non e' la stessa cosa: ICE quel giorno poteva quotarlo, e' la pipeline che non l'ha letto
            return {**out, "stato": "buco", "parziale": True,
                    "perche": f"il {rr['d']} lo storico e' stato raccolto a meta' ({_cds_motivo_parziale(rr)}): il nome "
                              "quel giorno non e' stato letto, e non vuol dire che ICE non lo quotasse"}
        return {**out, "stato": "buco", "perche": f"il nome non e' quotato il {rr['d']}"}
    mb, ma = (vb[2] if len(vb) > 2 else rb.get("m")), (va[2] if len(va) > 2 else ra.get("m"))
    if mb != ma:
        return {**out, "stato": "cambio di scadenza",
                "perche": f"la scadenza standard passa dal {mb} al {ma} (rotazione semestrale): la variazione "
                          "mescolerebbe due scadenze"}
    if fam is None:
        return {**out, "stato": "indice n.d.", "perche": f"cedola di {cedola} pb: nessun indice CDX della stessa cedola"}
    ib, ia = (rb.get("i") or {}).get(fam), (ra.get("i") or {}).get(fam)
    if not ib or not ia:
        rr = rb if not ib else ra
        return {**out, "stato": "indice n.d.", "perche": f"indice CDX {fam} non raccolto il {rr['d']}"
                + (f" (lo storico di quel giorno e' stato raccolto a meta': {rr['parziale']})" if rr.get("parziale") else "")}
    if (ib[0], ib[1]) != (ia[0], ia[1]):
        return {**out, "stato": "cambio di serie",
                "perche": f"l'indice CDX {fam} passa dalla serie {ib[0]} versione {ib[1]} alla {ia[0]} versione "
                          f"{ia[1]}: cambia il paniere"}
    nb, na = _cds_pb_riga(rb, vb), _cds_pb_riga(ra, va)
    xb, xa = _cds_pb_riga(rb, [ib[2], ib[3]]), _cds_pb_riga(ra, [ia[2], ia[3]])
    if None in (nb, na, xb, xa) or nb <= 0 or xb <= 0:
        return {**out, "stato": "spread n.d.", "perche": "spread non calcolabile in uno dei due giorni (tasso o prezzo)"}
    nome, ind = na / nb - 1, xa / xb - 1
    return {**out, "stato": "misurato", "pb_da": round(nb, 1), "pb_a": round(na, 1),
            "indice_da": round(xb, 1), "indice_a": round(xa, 1),
            "nome_pct": round(nome * 100, 1), "indice_pct": round(ind * 100, 1),
            # ⚠ un arrotondamento solo (v496): la tenuta decide su questo numero, ed e' quello che si stampa
            "eccesso_pct": round(((1 + nome) / (1 + ind) - 1) * 100, 1)}


def rango_cds(storia, codice, cedola, n=CDS_SEDUTE_RAPIDA, minimo=CDS_RANGO_MIN):
    """v501 — IL RINCARO CONTRO LE SETTIMANE DEL NOME STESSO. Il CEO chiede un avviso sui rincari "anomali": una soglia
    fissa e' una convenzione (v240), il percentile fra le finestre gia' raccolte del nome e' una misura. Si calcola
    l'eccesso sull'indice di OGNI finestra di n giorni misurabile nello storico (sovrapposte: dichiarato) e la posizione
    (midrank) di quella di oggi. Sotto `minimo` finestre si pubblica solo quante sono: un percentile su poche finestre
    e' una tacca inventata."""
    st = storia or []
    vals = []
    for k in range(n + 1, len(st) + 1):
        f = finestra_cds(st[:k], codice, cedola, n)
        if f.get("stato") == "misurato":
            vals.append(f["eccesso_pct"])
    oggi = finestra_cds(st, codice, cedola, n)
    out = {"finestre": len(vals), "minimo": minimo}
    if len(vals) < minimo or oggi.get("stato") != "misurato":
        return out
    e = oggi["eccesso_pct"]
    sotto = sum(1 for v in vals if v < e)
    pari = sum(1 for v in vals if v == e)
    return {**out, "percentile": round((sotto + 0.5 * pari) / len(vals) * 100)}


def lato_azione(fin, rendimenti, date_rend, mercato, nome_mercato="QQQ"):
    """v501 — IL TITOLO SUGLI STESSI DUE GIORNI DELLA FINESTRA DEL CDS. Richiesta del CEO del 18/10/2026: individuare
    quando il mercato dei CDS prezza un rischio che non si e' ancora riflesso nel prezzo dell'azione. Qui si MISURA il
    lato azionario della domanda; la decisione (divergenza, concordanza) la prende l'analisi (scripts/credito.py), come
    per la prova di tenuta (v498: la pipeline misura, l'analisi decide).
    Il rendimento del titolo e quello del mercato (QQQ, il riferimento del CEO: v474) dalla chiusura del primo giorno
    della finestra a quella dell'ultimo, per DATA (v207), e l'ECCESSO del titolo sul mercato — al netto del mercato come
    il CDS e' al netto dell'indice CDX. rendimenti: i log-rendimenti giornalieri della riga (_ret_series), date_rend le
    loro date; mercato: {data: chiusura}. Ogni assenza si dichiara (v406)."""
    if not fin or fin.get("stato") != "misurato":
        return None
    da, a = fin.get("da"), fin.get("a")
    if not rendimenti or not date_rend or len(rendimenti) != len(date_rend):
        return {"stato": "n.d.", "perche": "serie dei rendimenti del titolo non disponibile in questo run"}
    pos = {d: i for i, d in enumerate(date_rend)}
    if da not in pos or a not in pos:
        return {"stato": "buco", "perche": f"il titolo non ha una chiusura il {da if da not in pos else a}"}
    i0, i1 = pos[da], pos[a]
    if i1 <= i0:
        return {"stato": "n.d.", "perche": "date della finestra non in ordine"}
    if mercato is None:
        return {"stato": "n.d.", "perche": f"serie di {nome_mercato} non disponibile in questo run"}
    m = mercato
    if not m.get(da) or m.get(a) is None:
        return {"stato": "buco", "perche": f"{nome_mercato} non ha una chiusura il {da if not m.get(da) else a}"}
    tit = math.exp(sum(rendimenti[i0 + 1:i1 + 1])) - 1
    mkt = m[a] / m[da] - 1
    return {"stato": "misurato", "mercato": nome_mercato, "titolo_pct": round(tit * 100, 1),
            "mercato_pct": round(mkt * 100, 1),
            # un arrotondamento solo (v496): l'analisi decide su questo numero, ed e' quello che si stampa
            "eccesso_pct": round(((1 + tit) / (1 + mkt) - 1) * 100, 1)}


def _cds_primo_nome(nome):
    t = re.sub(r"[^a-z0-9]+", " ", str(nome or "").lower().replace("'", "")).split()
    t = [w for w in t if w != "the"]
    return t[0] if t else ""


def _cds_storia_entita(storia, serie):
    vals = [(d, pb) for d, pb in serie if pb is not None]
    out = {"giorni": len(vals), "dal": vals[0][0] if vals else None}
    if len(vals) >= CDS_STORIA_MINMAX:
        mn, mx = min(vals, key=lambda x: x[1]), max(vals, key=lambda x: x[1])
        out.update(min_pb=round(mn[1], 1), min_data=mn[0], max_pb=round(mx[1], 1), max_data=mx[0])
    return out


def cds_dei_titoli(righe, lettura, storia, mappa, mercato=None):
    """Attacca r['cds'] a ogni titolo seguito e restituisce il riepilogo per macro['cds'].
    Quattro stati, ciascuno dichiarato (v406): quotato · ASSENTE (nessun CDS compensato a ICE alla
    data della verifica) · non quotato oggi (abbinato, ma ICE oggi non lo pubblica) · NON
    CLASSIFICATO (il titolo manca da config/cds_entita.json: va classificato, non indovinato)."""
    entita_map = (mappa or {}).get("entita") or {}
    note = (mappa or {}).get("note") or {}
    ent = (lettura or {}).get("entita") or {}
    stati = collections.defaultdict(list)
    for r in righe:
        if not isinstance(r, dict):
            continue
        tk = str(r.get("ticker") or "")
        # i riferimenti (indici, cambi, futures, criptovalute) si riconoscono dalla FORMA (v410)
        if not tk or tk.startswith("^") or "=" in tk or tk.endswith("-USD"):
            continue
        if tk not in entita_map:
            r["cds"] = {"stato": "non classificato"}
            stati["non_classificati"].append(tk)
            continue
        cod = entita_map[tk]
        if cod is None:
            x = {"stato": "assente", "verificato": (mappa or {}).get("verificato")}
            # ⚠ un'assenza dichiarata invecchia: se ICE comincia a compensare un nome con lo
            #   stesso PRIMO nome (esatto, almeno 4 lettere) lo si segnala da verificare, senza
            #   abbinarlo — l'abbinamento resta una scelta scritta
            pn = _cds_primo_nome(r.get("name"))
            if len(pn) >= 4:
                cand = sorted({e["nome"] for e in ent.values() if _cds_primo_nome(e["nome"]) == pn})
                if cand:
                    x["candidati"] = cand[:3]
            r["cds"] = x
            stati["assenti"].append(tk)
            continue
        e = ent.get(cod)
        c = contratto_standard(e["contratti"]) if e else None
        if not c:
            r["cds"] = {"stato": "non quotato oggi", "codice": cod}
            stati["non_quotati_oggi"].append(tk)
            continue
        # v508 — la data del NOME: ICE pubblica per area in momenti diversi, e le misure si fanno sullo storico fino a
        #   quel giorno — alle 09 UTC il prezzo di un nome americano e' di ieri, e la sua finestra finisce ieri
        de = e.get("data") or lettura.get("data")
        st_e = [g for g in storia if g["d"] <= de]
        ser = serie_cds(st_e, cod)
        pb = ser[-1][1] if ser and ser[-1][0] == de else None
        punti = round(100.0 - c["prezzo"], 2)
        if st_e and st_e[-1]["d"] == de:
            fin = finestra_cds(st_e, cod, c["cedola"])
            fin5 = finestra_cds(st_e, cod, c["cedola"], n=CDS_SEDUTE_RAPIDA)
            var = variazioni_cds(st_e, ser)
        else:
            # il giorno del prezzo non e' nello storico (una risposta fuori ordine): le misure non si ancorano altrove
            _p = f"il giorno del prezzo ({de}) non e' nello storico raccolto"
            fin = {"stato": "buco", "n": CDS_SEDUTE_PROVA, "perche": _p}
            fin5 = {"stato": "buco", "n": CDS_SEDUTE_RAPIDA, "perche": _p}
            var = {}
        x = {"stato": "quotato", "codice": cod, "entita": e["nome"],
             "contratto": f'{c["livello"]}.{c["valuta"]}.{c["clausola"]}', "cedola_pb": c["cedola"],
             "prezzo": c["prezzo"], "punti": punti, "pb": round(pb, 1) if pb is not None else None,
             "indicativo": abs(punti) > CDS_PUNTI_MAX, "data": de,
             "scadenza": c["scadenza"].isoformat(), "var": var,
             "storia": _cds_storia_entita(st_e, ser), "indice": CDS_FAMIGLIA.get(c["cedola"]),
             # v498 — la misura della prova di tenuta: un mese, al netto dell'indice della stessa cedola
             "finestra": fin,
             # v501 — il rincaro IMPROVVISO: una settimana, con la stessa misura
             "finestra5": fin5}
        if de != lettura.get("data"):
            # v508 — ICE ha gia' pubblicato un giorno piu' recente per altre aree: questo nome non ancora
            x["ultima_ice"] = lettura.get("data")
        if pb is None:
            x["pb_perche"] = _cds_perche_pb(st_e, de, cod)
        # v501 — accanto alle misure, MAI dentro: la finestra resta il risultato di finestra_cds, e chi la ricalcola la
        #   ritrova uguale (il gate v498 lo confronta). Il rango della settimana fra quelle del nome, e il lato azionario
        #   sugli stessi due giorni di ciascuna finestra (la divergenza la decide l'analisi)
        if x["finestra5"].get("stato") == "misurato":
            x["rango5"] = rango_cds(st_e, cod, c["cedola"])
        _az = {}
        for _f in ("finestra", "finestra5"):
            _la = lato_azione(x[_f], r.get("_ret_series"), r.get("_ret_dates"), mercato)
            if _la is not None:
                _az[_f] = _la
        if _az:
            x["azione"] = _az
        if note.get(tk):
            x["nota"] = note[tk]
        r["cds"] = x
        stati["quotati"].append(tk)
    indici = {}
    for fam, v in sorted(((lettura or {}).get("indici") or {}).items()):
        # v508 — anche l'indice ha la sua data: arriva con l'ondata nordamericana
        di = v.get("data") or (lettura or {}).get("data")
        st_i = [g for g in storia if g["d"] <= di]
        si = serie_indice_cds(st_i, fam)
        pb = si[-1][1] if si and si[-1][0] == di else None
        indici[fam] = {**v, "data": di, "pb": round(pb, 1) if pb is not None else None,
                       "var": variazioni_cds(st_i, si)}
    return {k: sorted(v) for k, v in stati.items()}, indici


def _cds_perche_pb(storia, data, codice):
    """v508 — perche' lo spread manca, con la causa VERA. Fino alla v507 le righe scrivevano «nel run mancava il
    tasso» anche quando il tasso c'era e mancava il nome nella riga del giorno (Repubblica Italiana, 23/10/2026)."""
    r = storia[-1] if storia and storia[-1]["d"] == data else None
    if r is None or codice not in (r.get("p") or {}):
        return f"il giorno del prezzo ({data}) non e' nello storico raccolto"
    if r.get("r") is None:
        return "nel giorno raccolto mancava il tasso della conversione"
    return "prezzo fuori dal dominio della conversione: nessuna intensita' di default lo riproduce"


def tasso_cds(macro, storia):
    """Il tasso piatto della conversione: l'EFFR del giorno (NY Fed, pubblicato dalla pipeline con
    FedWatch), proxy della curva SOFR su cui sconta la convenzione ISDA. NON il Treasury a 5 anni, e
    la ragione e' MISURATA (17/10/2026) sui 150 contratti in dollari che ICE quota con due cedole:
    col Treasury (4,91%) la stessa societa' usciva con due spread distanti 6,9 pb di mediana, con
    l'EFFR (3,88%) 2,7 pb. Se il tasso e' quello sbagliato, due cedole danno due spread.
    Senza EFFR, quello del giorno raccolto prima, DICHIARATO; senza nemmeno quello, niente spread (i
    prezzi restano: il fatto e' il prezzo)."""
    e = (((macro or {}).get("fedwatch") or {}).get("effr")) or {}
    if e.get("valore") is not None:
        return float(e["valore"]), (f"EFFR del {e.get('data') or 'n.d.'} ({e.get('fonte') or 'fonte n.d.'}), "
                                    "proxy della curva SOFR della convenzione ISDA")
    for r in reversed(storia or []):
        if r.get("r") is not None:
            return float(r["r"]), f"tasso del giorno raccolto prima ({r['d']}): nel run mancava l'EFFR"
    return None, "nessun tasso disponibile: spread non calcolati, restano i prezzi"


def aggiorna_cds(righe, macro, get=None, percorso_storia=CDS_STORIA, percorso_mappa=CDS_ENTITA, mercato=None,
                 percorso_sessione=None):
    """Lettura → storico → titoli. Se ICE non risponde, i titoli si leggono dall'ULTIMO giorno
    raccolto, e il riepilogo lo dichiara con la data: un dato vecchio e detto e' meglio di un
    buco muto, e la sorveglianza (validate_macro) ne misura l'eta'.
    v512 — percorso_sessione: i giorni che una sessione d'analisi ha letto da ICE e lo storico non ha (scripts/
    fonti_titoli.py li scrive in memoria/cds_sessione.jsonl) si uniscono PRIMA della lettura di adesso: ICE pubblica
    solo l'ultimo giorno, e un giorno in cui la pipeline non gira la sera sarebbe perso per sempre (il 21/10/2026).
    Un prezzo gia' raccolto non cambia: valgono le regole di unisci_storia_cds."""
    storia = leggi_storia_cds(percorso_storia)
    sessione = {}
    if percorso_sessione is not None:
        storia, sessione = unisci_storia_cds(storia, leggi_storia_cds(Path(percorso_sessione)), inserisci_vecchi=True)
    try:
        mappa = json.loads(Path(percorso_mappa).read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        mappa = {}
        print(f"!! CDS: abbinamenti non letti ({e})", file=sys.stderr)
    tasso, tasso_fonte = tasso_cds(macro, storia)
    lettura, errore = None, None
    try:
        lettura = leggi_cds_ice(get)
    except Exception as e:  # noqa: BLE001
        errore = str(e)[:160]
    letto = bool(lettura and lettura.get("data"))
    esito = {}
    if letto:
        # v508 — tutti i giorni che la lettura porta, e un giorno gia' raccolto si COMPLETA
        storia, esito = unisci_storia_cds(storia, righe_storia_cds(lettura, tasso))
        if esito["cambiato"] or sessione.get("cambiato"):
            scrivi_storia_cds(storia, percorso_storia)
        if esito["difformi"]:
            print(f"!! CDS: {esito['difformi']} prezzi diversi da quelli gia' raccolti per lo stesso giorno: resta il primo",
                  file=sys.stderr)
    elif storia:
        # ⚠ ripiego dichiarato: per ogni entita' l'ultimo giorno raccolto in cui compare, con la sua data (v508)
        lettura = lettura_da_storia(storia)
        if sessione.get("cambiato"):
            scrivi_storia_cds(storia, percorso_storia)
    stati, indici = cds_dei_titoli(righe, lettura or {}, storia, mappa, mercato)
    return {"fonte": "ICE Clear Credit — prezzi di fine giornata dei CDS a 5 anni (pubblici, gratuiti)",
            "url": ICE_CDS_NOMI, "letto": letto, "errore": errore,
            "data": (lettura or {}).get("data"),
            # v508 — quante entita' porta ciascuna data: ICE pubblica per area in momenti diversi, e ogni nome ha la sua
            "date": (lettura or {}).get("date") or {},
            "scadenza": (lettura or {}).get("scadenza").isoformat() if (lettura or {}).get("scadenza") else None,
            "entita_ice": len((lettura or {}).get("entita") or {}) if letto else None,
            "tasso_pct": tasso, "tasso_fonte": tasso_fonte, "recupero": CDS_RECUPERO,
            "punti_max": CDS_PUNTI_MAX, "indici": indici,
            "storia": riepilogo_storia_cds(storia),
            "unione": {k: esito.get(k) for k in ("nuove", "completate", "difformi", "fuori_ordine")} if esito else None,
            "verificato": mappa.get("verificato"),
            # v512 — i giorni ritrovati dalla sessione d'analisi, nominati (v406)
            "sessione": ({k: sessione.get(k) for k in ("nuove", "completate", "inseriti")}
                         if sessione.get("cambiato") else None), **stati}


# ═══ v506 — VENDITE ALLO SCOPERTO: LE POSIZIONI CORTE APERTE DI OGNI TITOLO (FINRA, short interest) ═════════════
# Richiesta del CEO del 19/10/2026, testuale: "Analizza anche azioni allo scoperto ovvero attività short in % sui
# titoli qualora tu non lo faccia già e rendila strutturale". Il sistema lo faceva a meta', con due grandezze che non
# rispondevano alla domanda:
#   · stats.short_float — la quota del flottante di Yahoo, SENZA la data della rilevazione (v396) e, sui certificati
#     americani e sui titoli a piu' classi, su una base sbagliata: misurato il 23/10, TSM 0,08% contro 0,63% e GOOGL la
#     meta', perche' le azioni corte sono di una specie e il flottante di un'altra;
#   · short_flusso — la quota del volume di OGNI GIORNO venduta allo scoperto (FINRA Reg SHO): un FLUSSO che comprende i
#     market maker, non la posizione aperta, ed e' la stessa grandezza del DPI del dark pool (posizionamento.py).
# Le posizioni corte APERTE le pubblica FINRA due volte al mese, gratis, con la data di regolamento, e il calendario
# delle pubblicazioni e' ufficiale: e' la misura che la domanda chiede. Una richiesta sola per tutti i titoli e un anno
# di regolamenti (~1 s il 23/10). La pipeline MISURA, l'analisi legge (v498): bande e lettura in schede_progetto.py.
SI_URL = "https://api.finra.org/data/group/otcMarket/name/consolidatedShortInterest"
SI_CALENDARIO = "https://www.finra.org/filing-reporting/regulatory-filing-systems/short-interest"
SI_REGOLAMENTI = 24      # un anno di regolamenti: due al mese
SI_GIORNI = 400          # la finestra chiesta all'API, con margine sui 24 regolamenti
SI_RANGO_MIN = 12        # sotto sei mesi di regolamenti il percentile dell'anno non si pubblica
SI_TRIMESTRE = 6         # sei regolamenti: circa tre mesi
SI_PAGINA = 5000
SI_ETA_MAX = 31          # giorni: fra un regolamento e la pubblicazione del successivo ne passano al piu' ~27
_SI_CERTIFICATI = re.compile(r"(?i)american deposit|\bADRS?\b|\bADS\b|new york reg")
_SI_MESI = {m: i for i, m in enumerate(("january", "february", "march", "april", "may", "june", "july", "august",
                                         "september", "october", "november", "december"), 1)}


def leggi_short_interest(simboli, post=None, oggi=None):
    """Le posizioni corte aperte di tutti i simboli in UNA richiesta (filtro di dominio sul simbolo) e un anno di
    regolamenti. Restituisce {simbolo: [righe di FINRA]}; solleva se FINRA non risponde, e il chiamante lo dichiara."""
    post = post or requests.post
    oggi = oggi or datetime.now(timezone.utc).date()
    corpo = {"limit": SI_PAGINA, "offset": 0,
             "domainFilters": [{"fieldName": "symbolCode", "values": sorted(set(simboli))}],
             "dateRangeFilters": [{"fieldName": "settlementDate",
                                   "startDate": (oggi - timedelta(days=SI_GIORNI)).isoformat(),
                                   "endDate": oggi.isoformat()}]}
    righe = []
    for _ in range(20):
        r = post(SI_URL, json=dict(corpo), headers={**UA_ONESTO, "Accept": "application/json"}, timeout=40)
        if r.status_code != 200:
            raise RuntimeError(f"FINRA ha risposto {r.status_code}")
        pagina = r.json()
        if not isinstance(pagina, list):
            raise RuntimeError("FINRA: la risposta non e' un elenco")
        righe.extend(pagina)
        if len(pagina) < SI_PAGINA:
            break
        corpo["offset"] += len(pagina)
    per = collections.defaultdict(list)
    for x in righe:
        if isinstance(x, dict) and x.get("symbolCode"):
            per[str(x["symbolCode"])].append(x)
    return dict(per)


def serie_short(righe):
    """La serie di un simbolo in ordine di regolamento, tagliata dove le azioni smettono di essere confrontabili:
      · al cambio del NOME dell'emittente: lo stesso simbolo puo' essere stato di un'altra societa' — SPCX era «The SPAC
        and New Issue ETF» fino a giugno 2026 (misurato il 23/10), la classe del veicolo di quotazione (v492);
      · al FRAZIONAMENTO: FINRA lo segna sul primo regolamento DOPO, e il precedente e' contato nella base vecchia (NFLX
        il 28/11/2025: 75,2 milioni contro 14,7 — «+413%» che non e' un aumento).
    Ogni taglio si dichiara (v406). Un regolamento senza quantita' non entra: un buco non e' uno zero (v205).
    Restituisce (serie, tagli, nome dell'emittente)."""
    rs = sorted((x for x in (righe or []) if x.get("settlementDate") and x.get("currentShortPositionQuantity") is not None),
                key=lambda x: str(x["settlementDate"]))
    tagli = []
    if rs:
        nome = rs[-1].get("issueName")
        i = len(rs) - 1
        while i > 0 and rs[i - 1].get("issueName") == nome:
            i -= 1
        if i > 0:
            tagli.append({"motivo": "nome", "dal": str(rs[i]["settlementDate"])[:10], "prima": rs[i - 1].get("issueName")})
            rs = rs[i:]
        fr = [k for k, x in enumerate(rs) if x.get("stockSplitFlag")]
        if fr and fr[-1] > 0:
            tagli.append({"motivo": "frazionamento", "dal": str(rs[fr[-1]]["settlementDate"])[:10]})
            rs = rs[fr[-1]:]
    serie = []
    for x in rs[-SI_REGOLAMENTI:]:
        adv = x.get("averageDailyVolumeQuantity")
        serie.append({"d": str(x["settlementDate"])[:10], "q": int(x["currentShortPositionQuantity"]),
                      "adv": int(adv) if adv else None, **({"rev": True} if x.get("revisionFlag") else {})})
    return serie, tagli, (rs[-1].get("issueName") if rs else None)


def titolo_fra(rendimenti, date_rend, da, a):
    """Il rendimento del titolo dalla chiusura al regolamento `da` a quella al regolamento `a`, per DATA (v207), dai
    log-rendimenti della riga (_ret_series). Un regolamento senza seduta del titolo usa la chiusura PRECEDENTE, mai la
    successiva, che quel giorno non era ancora nota. None se una delle due date cade prima della serie."""
    if not rendimenti or not date_rend or len(rendimenti) != len(date_rend):
        return None
    i0 = i1 = None
    for i, d in enumerate(date_rend):
        if d <= da:
            i0 = i
        if d <= a:
            i1 = i
    if i0 is None or i1 is None or i1 <= i0:
        return None
    return round((math.exp(sum(rendimenti[i0 + 1:i1 + 1])) - 1) * 100, 1)


def misure_short(serie, tagli=None, nome=None, stats=None, rendimenti=None, date_rend=None):
    """Le misure sulla serie di un titolo. Nessuna soglia: bande e lettura le decide l'analisi (v498)."""
    if not serie:
        return None
    u = serie[-1]
    out = {"stato": "misurato", "data": u["d"], "q": u["q"], "adv": u["adv"], "regolamenti": len(serie),
           "dal": serie[0]["d"]}
    if tagli:
        out["tagli"] = tagli
    if nome:
        out["nome"] = nome
    # ⚠ i giorni per ricoprire si CALCOLANO dai due numeri che FINRA pubblica: il suo daysToCoverQuantity vale 1 anche
    #   sotto un giorno (MU il 15/06/2026: 41,6 milioni di azioni su 53,2 di volume medio = 0,78, pubblicato «1»)
    out["giorni"] = round(u["q"] / u["adv"], 2) if u.get("adv") else None
    # la quota del flottante: azioni corte e flottante devono essere della STESSA specie
    st = stats or {}
    fl, sh = st.get("float_shares"), st.get("shares")
    if _SI_CERTIFICATI.search(nome or ""):
        out["flottante_nd"] = "certificati"
    elif not fl or fl <= 0:
        out["flottante_nd"] = "assente"
    elif sh and fl > sh * 1.02:
        out["flottante_nd"] = "classi"
    else:
        out["pct_flottante"] = round(u["q"] / fl * 100, 2)
        if st.get("short_float") is not None:
            out["pct_yahoo"] = round(st["short_float"] * 100, 2)
    # le variazioni per POSIZIONE nella serie gia' tagliata — le date sono quelle dei regolamenti — col titolo negli
    #   stessi giorni, per data
    for k, n in (("var1", 1), ("var3m", SI_TRIMESTRE)):
        if len(serie) > n and serie[-1 - n]["q"] > 0:
            b = serie[-1 - n]
            out[k] = {"da": b["d"], "pct": round((u["q"] / b["q"] - 1) * 100, 1),
                      "titolo_pct": titolo_fra(rendimenti, date_rend, b["d"], u["d"])}
    if len(serie) >= SI_RANGO_MIN:
        qs = [x["q"] for x in serie]
        p = (sum(1 for v in qs if v < u["q"]) + 0.5 * sum(1 for v in qs if v == u["q"])) / len(qs) * 100
        out["rango"] = int(math.floor(p + 0.5))        # midrank, intero per eccesso sul mezzo (v496)
        mn, mx = min(serie, key=lambda x: x["q"]), max(serie, key=lambda x: x["q"])
        out["min"], out["max"] = {"q": mn["q"], "d": mn["d"]}, {"q": mx["q"], "d": mx["d"]}
    else:
        out["rango_min"] = SI_RANGO_MIN       # la soglia viaggia col dato: la resa non la riscrive (v474)
    return out


def leggi_calendario_short(testo):
    """Il calendario UFFICIALE delle pubblicazioni di FINRA, dalla sua pagina: per ogni anno una tabella con tre date
    per regolamento — regolamento, scadenza delle segnalazioni, pubblicazione — scritte «Month Day». L'anno e' quello
    della tabella; una data di un mese PRECEDENTE a quello del regolamento e' dell'anno dopo (il regolamento del 31/12
    si pubblica a gennaio). Nessuna data proiettata (v396): se una terna non e' in ordine il formato e' cambiato, e la
    funzione non indovina — restituisce None, e il prossimo aggiornamento e' «dato non disponibile».
    ⚠ Dopo le tabelle la pagina ha altre date, ma CON l'anno («October 27, 2022», gli avvisi collegati): una data
      della tabella non lo porta mai, e quelle righe non entrano (misurato il 23/10: la prima stesura le leggeva come
      una terna e restituiva None). La nota a piè di tabella («1. All referenced times…») chiude la lettura."""
    t = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", testo or "")
    t = re.sub(r"<[^>]+>", "\n", t).replace("&nbsp;", " ")
    anno, buf, out = None, [], []
    for riga in t.splitlines():
        riga = " ".join(riga.split())
        if not riga:
            continue
        m = re.match(r"^(\d{4}) Short Interest Reporting Dates$", riga)
        if m:
            if buf:
                return None
            anno, buf = int(m.group(1)), []
            continue
        if anno is None:
            continue
        if riga.startswith("1. "):
            anno = None
            continue
        m = re.match(r"^([A-Za-z]+) (\d{1,2})\b", riga)
        if not m or m.group(1).lower() not in _SI_MESI or re.search(r"\b(?:19|20)\d{2}\b", riga):
            continue
        buf.append((_SI_MESI[m.group(1).lower()], int(m.group(2))))
        if len(buf) == 3:
            (ms, gs), terna = buf[0], []
            try:
                for mm, gg in buf:
                    terna.append(datetime(anno + (1 if mm < ms else 0), mm, gg).date())
            except ValueError:
                return None
            reg, _, pub = terna
            if not (terna[0] < terna[1] < terna[2]) or (pub - reg).days > 25:
                return None
            out.append({"regolamento": reg.isoformat(), "pubblicazione": pub.isoformat()})
            buf = []
    if buf or not out:
        return None
    return sorted(out, key=lambda x: x["regolamento"])


def pubblicazioni_short(calendario, regolamento):
    """Dal calendario ufficiale: la pubblicazione del regolamento che i dati portano, e il prossimo regolamento con la
    sua pubblicazione. Fuori dal calendario letto, None: non si stima."""
    if not calendario or not regolamento:
        return None, None
    pub = next((x["pubblicazione"] for x in calendario if x["regolamento"] == regolamento), None)
    pros = next((dict(x) for x in calendario if x["regolamento"] > regolamento), None)
    return pub, pros


def aggiorna_short(righe, precedenti=None, post=None, get=None, oggi=None):
    """Attacca r['short_interest'] a ogni titolo seguito e restituisce il riepilogo per macro['short_interest'].
    Tre esiti per titolo, distinti (v389): misurato · NESSUN DATO (FINRA ha risposto e il simbolo non c'e') · NON LETTO
    (FINRA non ha risposto: vale la misura del run precedente, DICHIARATA, se c'era). I riferimenti (indici, cambi,
    future, criptovalute) si riconoscono dalla FORMA del simbolo (v410) e non entrano."""
    oggi = oggi or datetime.now(timezone.utc).date()
    get = get or (lambda u: requests.get(u, headers=UA_ONESTO, timeout=30))
    titoli = [r for r in righe if isinstance(r, dict) and r.get("ticker")
              and not (str(r["ticker"]).startswith("^") or "=" in str(r["ticker"]) or str(r["ticker"]).endswith("-USD"))]
    letti, errore = None, None
    try:
        letti = leggi_short_interest([r["ticker"] for r in titoli], post=post, oggi=oggi)
    except Exception as e:  # noqa: BLE001
        errore = f"{type(e).__name__}: {str(e)[:140]}"
    calendario, err_cal = None, None
    try:
        rc = get(SI_CALENDARIO)
        if getattr(rc, "status_code", 200) != 200:
            raise RuntimeError(f"HTTP {rc.status_code}")
        calendario = leggi_calendario_short(rc.text)
        if calendario is None:
            err_cal = "la pagina non ha il formato atteso"
    except Exception as e:  # noqa: BLE001
        err_cal = f"{type(e).__name__}: {str(e)[:100]}"
    stati = collections.defaultdict(list)
    prec = precedenti or {}
    for r in titoli:
        tk = r["ticker"]
        if letti is None:
            p = prec.get(tk)
            if isinstance(p, dict) and p.get("stato") == "misurato":
                r["short_interest"] = {**p, "riportato": True}
                stati["riportati"].append(tk)
            else:
                r["short_interest"] = {"stato": "non letto"}
                stati["non_letti"].append(tk)
            continue
        serie, tagli, nome = serie_short(letti.get(tk))
        m = misure_short(serie, tagli, nome, r.get("stats"), r.get("_ret_series"), r.get("_ret_dates"))
        if m is None:
            r["short_interest"] = {"stato": "nessun dato"}
            stati["senza_dati"].append(tk)
        else:
            r["short_interest"] = m
            stati["misurati"].append(tk)
    date = [r["short_interest"]["data"] for r in titoli if (r.get("short_interest") or {}).get("data")]
    reg = max(date) if date else None
    pub, pros = pubblicazioni_short(calendario, reg)
    return {"fonte": "FINRA — short interest consolidato: posizioni corte aperte, due regolamenti al mese",
            "url": SI_URL, "letto": letti is not None, "errore": errore, "regolamento": reg, "pubblicato": pub,
            "prossimo": pros, "calendario": "letto" if calendario else "non letto", "errore_calendario": err_cal,
            "calendario_url": SI_CALENDARIO, **{k: sorted(v) for k, v in stati.items()}}


def ultima_seduta_memoria(path):
    """v569 (BUG-08b) — ultima seduta con dato vero in una memoria .jsonl (righe
    {"assente": 403} escluse). None se file assente/illeggibile/nessuna riga utile:
    l'assenza si dichiara nel check, non diventa una data inventata."""
    try:
        righe = Path(path).read_text(encoding="utf-8").splitlines()
    except Exception:  # noqa: BLE001
        return None
    date = []
    for r in righe:
        try:
            d = json.loads(r)
        except Exception:  # noqa: BLE001
            continue
        if isinstance(d, dict) and d.get("azioni") is not None and isinstance(d.get("data"), str):
            date.append(d["data"][:10])
    return max(date) if date else None


def ultima_riga_memoria(path):
    """v571 — ultima riga UTILE (non assenza) di una memoria .jsonl, intera:
    la completezza delle chiavi si giudica sulla riga, non sulla sola data."""
    try:
        righe = Path(path).read_text(encoding="utf-8").splitlines()
    except Exception:  # noqa: BLE001
        return None
    utili = []
    for r in righe:
        try:
            d = json.loads(r)
        except Exception:  # noqa: BLE001
            continue
        if isinstance(d, dict) and not d.get("assente") and isinstance(d.get("data"), str):
            utili.append(d)
    return max(utili, key=lambda d: d["data"][:10]) if utili else None


def parita_lotti(posizioni, lotti, righe=None):
    """v571 — parita' TUTTE le posizioni (13 azionarie), quantita' E PMC,
    BIDIREZIONALE. Prima si confrontavano solo i 4 ticker con incrementi da
    documentare: una variazione di quantita'/PMC su uno degli altri 9 (MU,
    NVDA, ...) passava in silenzio.
    Registro atteso = posizioni ({tk: qty} o {tk: {qta, pmc}}) aggiornato dai
    lotti fiscali: incrementi_da_documentare (qty_totale/pmc_usd_totale) ed
    eventuali voci complete lotti["posizioni"]/lotti["lotti"] ({ticker,
    qty_totale|qta, pmc_usd_totale|pmc}) se il registro le portera'.
    Confronto: con `righe` (le righe pubblicate, {tk:{qta,pmc}} o lista di
    dict con ticker/qta/pmc) registro vs righe in entrambe le direzioni —
    manca da un lato, qty diversa o PMC diverso = disallineamento. Senza
    righe: registro lotti vs posizioni, entrambe le direzioni.
    Ritorna [(ticker, campo, atteso, trovato)], campo in qty/pmc/presenza.
    Nessuna tranche inventata: qui si confronta, non si ricostruisce."""
    def _norm(v):
        if isinstance(v, dict):
            return {"qty": v.get("qta", v.get("qty", v.get("qty_totale"))),
                    "pmc": v.get("pmc", v.get("pmc_usd_totale"))}
        return {"qty": v, "pmc": None}
    pos = {str(tk).upper(): _norm(v) for tk, v in (posizioni or {}).items()}
    registro = {tk: dict(v) for tk, v in pos.items()}
    da_lotti = {}
    for chiave in ("incrementi_da_documentare", "posizioni", "lotti"):
        for voce in (lotti or {}).get(chiave) or []:
            if not isinstance(voce, dict) or not voce.get("ticker"):
                continue
            tk = str(voce["ticker"]).upper()
            n = _norm(voce)
            da_lotti[tk] = n
            base = registro.setdefault(tk, {"qty": None, "pmc": None})
            if n["qty"] is not None:
                base["qty"] = n["qty"]
            if n["pmc"] is not None:
                base["pmc"] = n["pmc"]
    if righe is not None:
        if isinstance(righe, dict):
            trovato = {str(tk).upper(): _norm(v) for tk, v in righe.items()}
        else:
            trovato = {str(r["ticker"]).upper(): _norm(r) for r in righe
                       if isinstance(r, dict) and r.get("ticker")
                       and (r.get("qta") is not None or r.get("qty") is not None)}
        atteso, etichetta = registro, "righe"
    else:
        atteso, trovato, etichetta = da_lotti, pos, "posizioni"
    out = []
    for tk in sorted(set(atteso) | set(trovato)):
        if tk not in trovato:
            out.append((tk, "presenza", "nel registro", f"assente in {etichetta}"))
            continue
        if tk not in atteso:
            out.append((tk, "presenza", "assente nel registro", f"presente in {etichetta}"))
            continue
        for campo in ("qty", "pmc"):
            a, b = atteso[tk].get(campo), trovato[tk].get(campo)
            if a is None or b is None:
                continue
            tol = 1e-9 if campo == "qty" else max(1e-6, abs(float(a)) * 1e-9)
            if abs(float(a) - float(b)) > tol:
                out.append((tk, campo, a, b))
    return out


EURUSD_FALLBACK = 1.08
EURUSD_RANGE = (0.5, 2.5)   # plausibilita' larga: fuori di qui e' spazzatura API, non un cambio


def _timestamp_iso(valore):
    """Timestamp sorgente -> (ISO UTC, data ISO) o (None, None). Accetta epoch
    (secondi, Yahoo regularMarketTime), datetime e stringhe ISO/data. Un
    timestamp illeggibile NON diventa la data del run: resta assente e
    dichiarato, perche' un FX datato col giorno di lettura ma spacciato per
    data di mercato e' esattamente il falso fresco da evitare."""
    if valore is None or isinstance(valore, bool):
        return None, None
    try:
        if isinstance(valore, (int, float)):
            if not math.isfinite(valore) or valore <= 0:
                return None, None
            dt = datetime.fromtimestamp(float(valore), timezone.utc)
        elif isinstance(valore, datetime):
            dt = valore if valore.tzinfo else valore.replace(tzinfo=timezone.utc)
            dt = dt.astimezone(timezone.utc)
        else:
            s = str(valore).strip()
            if not s:
                return None, None
            if len(s) == 10:
                d = datetime.fromisoformat(s).date()
                return None, d.isoformat()   # solo data: nessun orario inventato
            dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            dt = dt.astimezone(timezone.utc)
    except Exception:  # noqa: BLE001
        return None, None
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ"), dt.date().isoformat()


def _data_iso(valore):
    """Prima data ISO valida in un campo asof/data/timestamp, o None."""
    _ts, d = _timestamp_iso(valore)
    return d


def sedute_tra(data_a, data_b):
    """Sedute (giorni feriali) fra due date ISO: venerdi'->lunedi' = 1,
    venerdi'->martedi' = 2, stessa data = 0. Festivita' ignorate e
    dichiarato: e' un'approssimazione per il flag di divergenza VIX/VXN
    (>1 seduta), non un calendario di borsa. None se una data manca."""
    da, db = _data_iso(data_a), _data_iso(data_b)
    if not da or not db:
        return None
    from datetime import date as _date, timedelta as _td
    lo = _date.fromisoformat(min(da, db))
    hi = _date.fromisoformat(max(da, db))
    n, d = 0, lo
    while d < hi:
        d += _td(days=1)
        if d.weekday() < 5:
            n += 1
    return n


def leggi_eurusd(leggi=None, adesso=None):
    """EUR/USD per le conversioni in euro: MAI muto e MAI senza data. Prima
    un'eccezione Yahoo diventava 1.08 in silenzio e totali EUR, VaR/ES in
    euro e tax_est uscivano come se il cambio fosse di mercato; e anche il
    cambio letto non portava nessuna data, quindi un valore congelato dalla
    fonte era indistinguibile da uno fresco. Ora il ripiego resta (la
    pipeline non muore per un cambio), ma porta fonte, flag, errore e
    `eurusd_letto_il` (istante di lettura); se la fonte espone il suo
    timestamp (Yahoo regularMarketTime, best-effort: fast_info non lo ha)
    escono anche `eurusd_source_timestamp` ed `eurusd_data`, altrimenti
    restano None DICHIARATI nella fonte, mai sostituiti dalla data del run.
    `leggi` si sostituisce nei test e puo' ritornare un numero, una coppia
    (valore, timestamp) o un dict {valore, timestamp|regularMarketTime|data}.
    Ritorna {valore, eurusd_fonte, eurusd_fallback, eurusd_errore,
    eurusd_data, eurusd_source_timestamp, eurusd_letto_il}."""
    letto_il = (adesso or datetime.now(timezone.utc)).astimezone(timezone.utc)
    letto_il = letto_il.strftime("%Y-%m-%dT%H:%M:%SZ")
    if leggi is None:
        def leggi():
            t = yf.Ticker("EURUSD=X")
            prezzo = t.fast_info.last_price
            ts = None
            try:   # best-effort: se info non risponde il prezzo resta, il ts no
                ts = (t.info or {}).get("regularMarketTime")
            except Exception:  # noqa: BLE001
                ts = None
            return {"valore": prezzo, "timestamp": ts}
    try:
        grezzo = leggi()
        ts_grezzo = None
        if isinstance(grezzo, dict):
            ts_grezzo = next((grezzo[k] for k in
                              ("timestamp", "source_timestamp", "regularMarketTime",
                               "eurusd_source_timestamp", "data", "eurusd_data", "asof")
                              if grezzo.get(k) is not None), None)
            grezzo = next((grezzo[k] for k in
                           ("valore", "value", "last_price", "price", "eurusd")
                           if grezzo.get(k) is not None), None)
        elif isinstance(grezzo, (tuple, list)) and len(grezzo) == 2:
            grezzo, ts_grezzo = grezzo
        if isinstance(grezzo, bool):
            raise ValueError(f"EUR/USD booleano, non una misura: {grezzo}")
        v = float(grezzo)
        if not math.isfinite(v) or not EURUSD_RANGE[0] <= v <= EURUSD_RANGE[1]:
            raise ValueError(f"EUR/USD implausibile: {v}")
    except Exception as e:  # noqa: BLE001
        return {"valore": EURUSD_FALLBACK,
                "eurusd_fonte": f"fallback costante {EURUSD_FALLBACK} (Yahoo EURUSD=X non letto)",
                "eurusd_fallback": True,
                "eurusd_errore": f"{type(e).__name__}: {e}"[:160],
                "eurusd_data": None, "eurusd_source_timestamp": None,
                "eurusd_letto_il": letto_il}
    ts_iso, data_iso = _timestamp_iso(ts_grezzo)
    fonte = "yahoo:EURUSD=X fast_info.last_price"
    fonte += (f"; source_timestamp {ts_iso or data_iso}" if (ts_iso or data_iso)
              else "; timestamp sorgente non disponibile dalla fonte "
                   "(fast_info senza orario, regularMarketTime non letto): "
                   "data di mercato non dichiarata, vale eurusd_letto_il")
    return {"valore": v, "eurusd_fonte": fonte,
            "eurusd_fallback": False, "eurusd_errore": None,
            "eurusd_data": data_iso, "eurusd_source_timestamp": ts_iso,
            "eurusd_letto_il": letto_il}


def validate_macro(macro, righe=None):
    """DATA ASSERTIONS (post-incidente margin debt congelato): valida il macro PRIMA che
    finisca nel payload AI. Due famiglie di regole:
    - AGE CHECK: età del reference date vs la cadenza attesa della serie (un CPI di 65
      giorni è fisiologico, un margin debt FINRA di 6 mesi no);
    - THRESHOLD CHECK: range di plausibilità 2026 (margin debt FINRA < $800 mld, CPI 0%,
      VIX 0 = l'API sta restituendo spazzatura → il valore viene NULLATO, mai iniettato).
    Ritorna data_quality = {"checks": [...], "alerts": [...]} serializzato nel JSON:
    la UI (validateMacroData) e audit_data.py ci costruiscono sopra banner e gate CI."""
    today = datetime.now(timezone.utc).date()
    checks, alerts = [], []

    def age_of(ds):
        try:
            return (today - datetime.fromisoformat(str(ds)[:10]).date()).days
        except Exception:  # noqa: BLE001
            return None

    def add(key, date, max_age, status, note=""):
        checks.append({"key": key, "date": str(date)[:10] if date else None,
                       "age_days": age_of(date), "max_age": max_age, "status": status, "note": note})
        if status != "ok":
            alerts.append(f"{key}: {status}{' — ' + note if note else ''}")

    def _num(v):
        # bool e' sottoclasse di int: True passava come EUR/USD 1.0, fedfunds
        # 1%, score 1 e usciva "ok" (audit Antigravity). Un bool, un NaN o un
        # infinito non sono una misura: fuori dai gate numerici, come _finite_pos.
        return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)

    # --- margin debt: fonte giusta + fresco + plausibile ---
    md = macro.get("margin_debt")
    if not md:
        add("margin_debt", None, 90, "missing", "nessuna fonte disponibile")
    elif md.get("unreliable"):
        add("margin_debt", md.get("date"), 90, "unreliable",
            f"serie {md.get('series')} ≠ FINRA (misura diversa): NON usare per decisioni di leva")
    elif not _num(md.get("value")) or md["value"] < 800_000:
        md["unreliable"] = True
        add("margin_debt", md.get("date"), 90, "implausible",
            f"valore {md.get('value')!r} non numerico o < $800 mld nel 2026 = dato spazzatura")
    else:
        a = age_of(md.get("date"))
        add("margin_debt", md.get("date"), 90,
            "ok" if (a is not None and a <= 90) else "stale",
            "carry-forward dal run precedente (scrape FINRA ko)" if md.get("carried") else "")
        # v496 — la variazione annua e la sua distribuzione vengono dal FILE STORICO FINRA (xlsx): la
        # tabella della pagina copre 12 mesi e non le permette. Se il file non e' stato letto il buco
        # deve suonare, non sparire (v389: un try/except per-fonte spegne una funzionalita' in silenzio).
        _st_ok = _num(md.get("yoy")) and _num(md.get("yoy_rango"))
        add("margin_debt_storico", md.get("date"), 90, "ok" if _st_ok else "missing",
            "" if _st_ok else "variazione annua o sua distribuzione non calcolabili: storico FINRA (xlsx) non letto")

    # --- indicatori mensili/trimestrali: età massima per cadenza (reference date) ---
    # SOGLIE CALIBRATE SUL CALENDARIO DI PUBBLICAZIONE REALE (v137 — fix "banner che grida al
    # lupo"): l'età è quella del REFERENCE date, e il dato più fresco AL MONDO può essere
    # legittimamente vecchio fino a: NFP/disocc. (ref M-01, esce il 1° venerdì di M+1, il
    # successivo ~35g dopo) → worst-case ~67g; CPI (esce metà M+1) → ~75g; retail (metà M+1)
    # → ~75g; PCE (esce FINE M+1: il ref M-01 resta il più recente fino a ~fine M+2) → ~91g;
    # UMich: FRED pubblica UMCSENT con 1-2 mesi di ritardo di licenza (il sito UMich è avanti
    # ma non abbiamo una fonte scrapabile stabile) → ~85g. Soglia = worst-case + margine:
    # così il flag scatta SOLO quando il dato è più vecchio di quanto il calendario permetta
    # (vera anomalia di fetch), non sull'attesa fisiologica della prossima release.
    MAX_AGE = {"cpi": 80, "pce": 95, "nfp": 70, "unemp": 70, "umich": 85, "retail": 80, "gdp": 210}
    for i in macro.get("indicators", []):
        k = i.get("key")
        if k not in MAX_AGE:
            continue
        a = age_of(i.get("date"))
        # threshold: un'inflazione a 0% o un PMI fuori [25,75] = spazzatura API → nullo
        num = None
        if not isinstance(i.get("value"), bool):
            try:
                num = float(re.sub(r"[^\d.\-]", "", str(i.get("value"))))
            except Exception:  # noqa: BLE001
                pass
        if isinstance(i.get("value"), bool):
            i["value"] = "n.d."
            add(k, i.get("date"), MAX_AGE[k], "implausible", "valore booleano, non una misura: nullato")
        elif k in ("cpi", "pce") and num == 0:
            i["value"] = "n.d."
            add(k, i.get("date"), MAX_AGE[k], "implausible", "inflazione 0% = spazzatura API, valore nullato")
        elif k == "umich" and num is not None and not 30 <= num <= 120:
            i["value"] = "n.d."
            add(k, i.get("date"), MAX_AGE[k], "implausible", f"UMich {num} fuori range [30,120], nullato")
        else:
            add(k, i.get("date"), MAX_AGE[k], "ok" if (a is not None and a <= MAX_AGE[k]) else "stale")

    # --- EUR/USD: il cambio delle conversioni in euro, col suo fallback dichiarato ---
    # Un 1.08 muto (eccezione Yahoo ingoiata) faceva sembrare di mercato totali EUR,
    # VaR/ES in euro e tax_est calcolati su una costante: ora il fallback e' un alert.
    # E il cambio letto deve essere DATATO: prima il check timbrava `today`
    # qualunque fosse la data vera del cambio, quindi un FX congelato dalla
    # fonte usciva fresco per costruzione. Ora la data del check e' quella
    # sorgente (eurusd_data/source_timestamp) se la fonte la espone, altrimenti
    # l'istante di lettura dichiarato (eurusd_letto_il) con l'assenza del
    # timestamp sorgente scritta nella nota; senza nessuna delle due, missing.
    _fx_v, _fx_fonte = macro.get("eurusd"), macro.get("eurusd_fonte")
    _fx_fb = macro.get("eurusd_fallback")
    _fx_ts = macro.get("eurusd_source_timestamp")
    _fx_data = _data_iso(macro.get("eurusd_data")) or _data_iso(_fx_ts)
    _fx_letto = macro.get("eurusd_letto_il")
    _fx_letto_data = _data_iso(_fx_letto)
    if _fx_fb:
        add("eurusd", _fx_letto_data, None, "degraded",
            f"fallback EUR/USD {_fx_v}: cambio NON letto ({macro.get('eurusd_errore') or _fx_fonte}); "
            "costante di ripiego usata per totali EUR, VaR/ES in euro e tax_est — "
            f"valori in euro condizionali, non di mercato; tentativo letto_il {_fx_letto or 'n.d.'}")
    elif _fx_v is None or not _fx_fonte or _fx_fb is None:
        add("eurusd", None, None, "missing",
            "eurusd/eurusd_fonte/eurusd_fallback non dichiarati in macro: "
            "conversione in euro senza provenienza")
    elif not _num(_fx_v) or not EURUSD_RANGE[0] <= _fx_v <= EURUSD_RANGE[1]:
        add("eurusd", _fx_data or _fx_letto_data, None, "implausible",
            f"EUR/USD {_fx_v} fuori range {EURUSD_RANGE} (fonte {_fx_fonte})")
    elif _fx_data:
        _fx_age = age_of(_fx_data)
        _fx_sedute = sedute_tra(_fx_data, today.isoformat())
        _fx_futuro = _fx_data > today.isoformat()
        add("eurusd", _fx_data, 4,
            "degraded" if _fx_futuro else
            "ok" if (_fx_sedute is not None and _fx_sedute <= 1) else "stale",
            f"fonte {_fx_fonte}; eurusd_data {_fx_data}"
            + (f", source_timestamp {_fx_ts}" if _fx_ts else
               ", source_timestamp non disponibile (solo data sorgente)")
            + f", letto_il {_fx_letto or 'n.d.'}"
            + (f"; data sorgente FUTURA rispetto al run ({today.isoformat()}): "
               "timestamp incoerente, cambio non databile" if _fx_futuro else
               f"; eta' sorgente {_fx_age} giorni / {_fx_sedute} sedute"
               + ("" if (_fx_sedute is not None and _fx_sedute <= 1) else
                  ": cambio fermo a oltre 1 seduta, conversioni EUR su FX datato")))
    elif _fx_letto_data:
        _fx_letto_sedute = sedute_tra(_fx_letto_data, today.isoformat())
        add("eurusd", _fx_letto_data, 4,
            "degraded" if _fx_letto_data > today.isoformat() else
            "ok" if (_fx_letto_sedute is not None and _fx_letto_sedute <= 1) else "stale",
            f"fonte {_fx_fonte}; eurusd_data/source_timestamp non disponibili dalla "
            f"fonte (dichiarato, non inventati): cambio datato solo dall'istante di "
            f"lettura eurusd_letto_il {_fx_letto} ({_fx_letto_sedute} sedute fa), "
            "freschezza di mercato non verificabile")
    else:
        add("eurusd", None, None, "missing",
            f"EUR/USD {_fx_v} senza data: eurusd_data, eurusd_source_timestamp ed "
            f"eurusd_letto_il assenti (fonte {_fx_fonte}): conversione in euro "
            "non databile, un cambio congelato sarebbe indistinguibile da uno fresco")

    # --- VIX/VXN: alta frequenza, plausibili e DATATI dalla loro barra ---
    # Prima il check VIX timbrava `today` e usciva ok con qualunque asof:
    # un VIX fermo da una settimana e un VXN di un'altra seduta si leggevano
    # come una coppia coerente di oggi (date miste). Ora ogni indice porta
    # la data della sua barra, l'eta' si misura in sedute (venerdi' letto
    # lunedi' = 1, fisiologico; oltre = stale) e la coppia ha un check suo:
    # divergenza >1 seduta fra VIX e VXN = degraded dichiarato.
    _vol_date = {}
    for _nome, _chiave in (("VIX", "vix"), ("VXN", "vxn")):
        _blocco = macro.get(_chiave) if isinstance(macro.get(_chiave), dict) else {}
        _val = _blocco.get("value")
        _asof = _data_iso(_blocco.get("asof") or _blocco.get("data")
                          or _blocco.get("date"))
        _vol_date[_chiave] = _asof
        if _val is None:
            add(_chiave, _asof, 4, "missing",
                f"{_nome} non letto in questo run: assenza dichiarata, non volatilita' neutrale")
        elif not _num(_val) or not 5 <= _val <= 150:
            _blocco["value"] = None
            add(_chiave, _asof, 4, "implausible",
                f"{_nome} {_val} fuori range [5,150], nullato")
        elif not _asof:
            add(_chiave, None, 4, "stale",
                f"{_nome} {_val} senza data della barra (asof assente): "
                "non databile, non e' un valore di oggi per costruzione")
        elif _asof > today.isoformat():
            add(_chiave, _asof, 4, "degraded",
                f"{_nome} {_val} con asof {_asof} FUTURO rispetto al run "
                f"({today.isoformat()}): data incoerente")
        else:
            _eta_sedute = sedute_tra(_asof, today.isoformat())
            add(_chiave, _asof, 4,
                "ok" if (_eta_sedute is not None and _eta_sedute <= 1) else "stale",
                f"{_nome} {_val} asof {_asof} ({_eta_sedute} sedute fa, "
                f"fonte {_blocco.get('fonte') or _blocco.get('source') or 'n.d.'})"
                + ("" if (_eta_sedute is not None and _eta_sedute <= 1) else
                   ": barra ferma a oltre 1 seduta"))
    _div_vol = sedute_tra(_vol_date.get("vix"), _vol_date.get("vxn"))
    if _div_vol is None:
        add("vix_vxn_date", _vol_date.get("vix") or _vol_date.get("vxn"), None,
            "missing",
            f"coerenza date VIX/VXN non verificabile: VIX asof "
            f"{_vol_date.get('vix') or 'n.d.'}, VXN asof {_vol_date.get('vxn') or 'n.d.'} "
            "— la coppia non va letta come stessa seduta")
    else:
        add("vix_vxn_date", max(_vol_date["vix"], _vol_date["vxn"]), None,
            "ok" if _div_vol <= 1 else "degraded",
            f"VIX asof {_vol_date['vix']}, VXN asof {_vol_date['vxn']}: "
            f"divergenza {_div_vol} sedute"
            + (" (entro 1 seduta)" if _div_vol <= 1 else
               " (>1 seduta: date miste, VIX e VXN non descrivono la stessa "
               "seduta e il loro confronto/ratio e' condizionale)"))

    # --- Fed Funds: il tasso resta valido fino al prossimo FOMC, ma la rilevazione dev'esserci ---
    fm = macro.get("fed_market") or {}
    r = fm.get("current_rate")
    if r is None:
        add("fedfunds", fm.get("rate_date"), 60, "missing")
    elif not _num(r) or not 0 < r < 10:
        fm["current_rate"] = None
        add("fedfunds", fm.get("rate_date"), 60, "implausible", f"tasso {r}% fuori range, nullato")
    else:
        add("fedfunds", fm.get("rate_date"), 60, "ok")

    # --- v477 — FedWatch: la catena poggia sull'EFFR del GIORNO e sui contratti per esteso ---
    # Una fonte nuova nasce sorvegliata (v390): senza questo check un contratto che Yahoo smette
    # di servire lascerebbe le riunioni "non prezzate" per sempre, e "non prezzata" si legge
    # come un fatto sul mercato invece che come un guasto (v389).
    fwq = macro.get("fedwatch")
    if not fwq:
        add("fedwatch", None, 5, "missing", "blocco assente: contratto del mese in corso non letto")
    else:
        efq = fwq.get("effr") or {}
        persi = [c.get("simbolo") for c in (fwq.get("contratti") or []) if not _num(c.get("prezzo"))]
        if not _num(efq.get("valore")):
            add("fedwatch", None, 5, "missing", "EFFR giornaliero non letto (NY Fed e FRED): la catena non si calcola")
        else:
            aq = age_of(efq.get("data"))
            add("fedwatch", efq.get("data"), 5, "ok" if (aq is not None and aq <= 5 and not persi) else "stale",
                ("contratti non letti: " + ", ".join(str(x) for x in persi)) if persi else "")

    # --- v509 — le proiezioni del FOMC nascono sorvegliate (v390): un dot plot non riletto non deve
    #   passare per l'ultimo uscito, e il calendario scritto a mano deve suonare PRIMA di finire ---
    pzq = macro.get("proiezioni_fomc") or {}
    if pzq.get("stato") not in ("letto", "riportato"):
        add("proiezioni_fomc", None, SEP_MAX_GIORNI, "missing",
            f"proiezioni del FOMC non lette dalla Fed: {pzq.get('errore') or 'blocco assente'}")
    else:
        aq = age_of(pzq.get("riunione"))
        recenti = aq is not None and aq <= SEP_MAX_GIORNI
        nota = (f"non rilette in questo run ({pzq.get('errore')}): sono quelle della riunione del {pzq.get('riunione')}"
                if pzq["stato"] == "riportato" else
                "" if recenti else
                f"la tabella piu' recente linkata dalla Fed e' del {pzq.get('riunione')}, oltre {SEP_MAX_GIORNI} giorni")
        add("proiezioni_fomc", pzq.get("riunione"), SEP_MAX_GIORNI,
            "ok" if (pzq["stato"] == "letto" and recenti) else "stale", nota)
    _futuri = [d for d in FOMC_DECISIONI if d >= today.isoformat()]
    add("fomc_calendario", _futuri[0] if _futuri else FOMC_DECISIONI[-1], None,
        "ok" if len(_futuri) >= 2 else "stale",
        "" if len(_futuri) >= 2 else
        (f"riunioni future nel calendario FOMC scritto nella pipeline: {len(_futuri)} (l'ultima e' il "
         f"{FOMC_DECISIONI[-1]}); l'anno nuovo e' nella pagina della Fed, {FED_CALENDARIO_URL}"))
    # v510 — IL FEAR & GREED NON ERA SORVEGLIATO: un blocco che il pacchetto pubblica e nessun check guarda (v390).
    #   Massimo 5 giorni dalla rilevazione (convenzione: un venerdi' letto il mercoledi' dopo, o un fine settimana lungo)
    _fg = macro.get("fear_greed") or {}
    if not _num(_fg.get("score")):
        add("fear_greed", None, 5, "missing", "CNN non letta in questo run: il sentiment manca, non e' neutrale")
    else:
        _a_fg = age_of(_fg.get("asof"))
        add("fear_greed", _fg.get("asof"), 5, "ok" if (_a_fg is not None and _a_fg <= 5) else "stale",
            "" if (_a_fg is not None and _a_fg <= 5) else
            ("la fonte non dichiara la data della rilevazione" if not _fg.get("asof") else
             f"rilevazione di {_a_fg} giorni fa"))
    # v510 — la stessa sorveglianza per la Bank of Japan: una lista scritta a mano suona PRIMA di finire
    _futuri_boj = [d for d in BOJ_DECISIONI if d >= today.isoformat()]
    add("boj_calendario", _futuri_boj[0] if _futuri_boj else BOJ_DECISIONI[-1], None,
        "ok" if len(_futuri_boj) >= 2 else "stale",
        "" if len(_futuri_boj) >= 2 else
        (f"riunioni future nel calendario Bank of Japan scritto nella pipeline: {len(_futuri_boj)} (l'ultima e' il "
         f"{BOJ_DECISIONI[-1]}); l'anno nuovo e' nella pagina della banca, {BOJ_CALENDARIO_URL}"))
    for _bc_nome, _bc_lista in (("bce", BCE_DECISIONI), ("boe", BOE_DECISIONI)):
        _futuri_bc = [d for d in _bc_lista if d >= today.isoformat()]
        add(f"{_bc_nome}_calendario", _futuri_bc[0] if _futuri_bc else _bc_lista[-1], None,
            "ok" if len(_futuri_bc) >= 2 else "stale",
            "" if len(_futuri_bc) >= 2 else
            f"decisioni future nel calendario {_bc_nome.upper()} scritto nella pipeline: {len(_futuri_bc)} "
            f"(l'ultima e' il {_bc_lista[-1]}); aggiornare la lista dal calendario ufficiale della banca")

    # --- valutazione mercato (forward P/E, S&P P/E): se mancano il quadro leva è monco ---
    for k, obj in (("forward_pe", macro.get("forward_pe")), ("sp500_pe", macro.get("sp500_pe"))):
        val = next((x for x in ((obj or {}).get("value"), (obj or {}).get("current"))
                    if _num(x) and x), None)
        # v164: si timbrava today.isoformat() a prescindere → age_days sempre 0 e max_age=40 MAI
        # attivabile: un valore carry-forward fino a 45 giorni passava come "rilevato oggi, ok" e
        # guidava l'escalation "RISCHIO SISTEMICO ELEVATO". Ora si usa la data REALE del dato.
        _asof = (obj or {}).get("fetched_at") or (obj or {}).get("date") or today.isoformat()
        add(k, str(_asof)[:10], 40, "ok" if val is not None else "missing",
            "" if val is not None else "fonte ko in questo run: conferma leva/valutazioni impossibile")

    # --- news macro: LA FONTE CHE NESSUNO SORVEGLIAVA ---------------------------------
    # ⚠⚠ v389 — QUESTO CHECK NASCE DA UN GUASTO DURATO QUANTO LA FUNZIONALITA'. `import html`
    # mancava in questo file: tutte e tre le fonti RSS morivano con NameError dentro il loro
    # try/except per-fonte, `macro["news"]` non veniva MAI scritto, e il pacchetto per l'LLM —
    # che pubblica quel blocco solo se la chiave esiste — TACEVA. Non "nessuna notizia":
    # proprio nessuna riga sull'argomento.
    # Il CI lo stampava a ogni run ("!! news CNBC Economia: name 'html' is not defined") e
    # nessuno lo leggeva, perche' la pipeline usciva 0 e i dodici check di qualita' guardavano
    # tutti altrove. Dodici sorveglianti e una fonte scoperta: il guasto e' durato li'.
    # ⚠ La soglia e' sulle 48 ORE e non sulle 8 della finestra del pacchetto, ed e' deliberato:
    # la macro non esce di continuo e nel fine settimana non esce affatto, quindi zero notizie
    # in 8 ore e' un FATTO SUL MONDO. Zero in due giorni, invece, e' quasi sempre la fonte.
    nw = macro.get("news") or {}
    voci = nw.get("voci") or []
    if not voci:
        add("news_macro", None, 2, "missing",
            "nessuna voce raccolta in questo run: il pacchetto non potra' pubblicare titoli macro")
    else:
        piu_recente = None
        for v in voci:
            try:
                q = datetime.fromisoformat(str(v.get("quando")).replace("Z", "+00:00"))
                ore = (datetime.now(timezone.utc) - q).total_seconds() / 3600
                if piu_recente is None or ore < piu_recente:
                    piu_recente = ore
            except Exception:  # noqa: BLE001
                continue
        if piu_recente is None:
            add("news_macro", None, 2, "implausible", "nessuna voce con data leggibile")
        else:
            add("news_macro", str(today), 2,
                "ok" if piu_recente <= 48 else "stale",
                f"{len(voci)} voci, la piu' recente di {piu_recente:.0f} ore"
                + ("" if piu_recente <= 48 else " — oltre due giorni: sospetta una fonte caduta"))

    # ⚠⚠ v421 — IL CHECK SOPRA GUARDA L'ETA' AGGREGATA, E QUINDI NON VEDE UNA FONTE MORTA.
    # Due fonti vive su tre tengono la piu' recente dentro le 48 ore: la terza puo' smettere di
    # rispondere per sempre senza che nessun allarme suoni. E' la "dodici sorveglianti e una
    # fonte scoperta" della v389 un livello piu' sotto — la' era scoperta la funzionalita',
    # qui la singola fonte dentro una funzionalita' sorvegliata.
    # ⚠ Una fonte MUTA non e' un allarme: puo' non avere avuto notizie macro in questo run, ed
    # e' il caso normale di MarketWatch. Una fonte NON LETTA si': ha alzato un'eccezione, cioe'
    # la richiesta e' fallita.
    non_lette = nw.get("fonti_non_lette") or []
    if non_lette:
        add("news_fonti", str(today), 2, "missing",
            f"{len(non_lette)} fonte/i non raggiunta/e in questo run: {', '.join(map(str, non_lette))}"
            + " — le voci mancanti non sono 'nessuna notizia', sono una fonte caduta")

    # --- fonti v390: ognuna nasce sorvegliata, non dopo il primo guasto -----------------
    # ⚠ La lezione delle news e' costata la vita intera della funzionalita': una fonte che
    # nessun check guarda puo' morire il giorno in cui nasce e nessuno se ne accorge. Queste
    # tre entrano nel gate insieme al codice che le scarica, non dopo.
    sc = macro.get("sec_calendario") or {}
    if not sc.get("per_titolo"):
        add("sec_calendario", None, 7, "missing",
            "EDGAR non ha risposto: le date delle trimestrali restano solo stime di yfinance")
    else:
        add("sec_calendario", str(today), 7, "ok",
            f"{len(sc['per_titolo'])} titoli con deposito reale"
            + (f", {len(sc.get('senza_8k') or [])} emittenti esteri senza 8-K" if sc.get("senza_8k") else ""))

    cb = macro.get("credito_banche") or {}
    for _k, _max in (("sloos", 200), ("nfci", 30)):   # SLOOS e' trimestrale, NFCI settimanale
        _v = cb.get(_k)
        if not isinstance(_v, dict) or not _num(_v.get("valore")):
            add(f"credito_{_k}", None, _max, "missing", "serie non disponibile in questo run")
        else:
            _a = age_of(_v.get("data"))
            add(f"credito_{_k}", _v.get("data"), _max,
                "ok" if (_a is not None and _a <= _max) else "stale")

    # v465 — la fonte nasce sorvegliata (v390): giornaliera, 5 giorni coprono un ponte festivo
    _cc = macro.get("credit_ccc")
    if not isinstance(_cc, dict) or not _num(_cc.get("valore")):
        add("credito_ccc", None, 5, "missing", "spread CCC non disponibile in questo run")
    else:
        _a = age_of(_cc.get("data"))
        add("credito_ccc", _cc.get("data"), 5, "ok" if (_a is not None and _a <= 5) else "stale")

    # v497 — i CDS nascono sorvegliati (v390): giornalieri, 5 giorni coprono un ponte festivo.
    # ⚠ "letto" separa il dato di oggi da quello dell'ultimo giorno raccolto: il secondo e' un
    #   ripiego dichiarato, e se ICE smette di rispondere la sua eta' cresce fino a suonare.
    _cds = macro.get("cds") or {}
    if not _cds.get("data"):
        add("cds_ice", None, 5, "missing", "prezzi dei CDS a 5 anni (ICE) non letti e nessuno storico raccolto")
    else:
        _a = age_of(_cds.get("data"))
        _ok = _a is not None and _a <= 5
        add("cds_ice", _cds.get("data"), 5, "ok" if _ok else "stale",
            "" if _cds.get("letto") else f"ICE non letto in questo run ({_cds.get('errore') or 'motivo n.d.'}): "
                                          f"vale l'ultimo giorno raccolto")
    if _cds.get("non_classificati"):
        add("cds_abbinamenti", _cds.get("data"), 5, "missing",
            f"titoli seguiti senza classificazione in config/cds_entita.json: {', '.join(_cds['non_classificati'])}")
    # v508 — lo storico che si scrive a meta' deve suonare: dal 19 al 22/10/2026 ha tenuto solo l'Asia-Pacifico per
    #   quattro giorni e nessun gate lo vedeva. Un giorno senza gli indici, non dichiarato, che non e' l'ultimo (quello
    #   puo' aspettare l'ondata della sera), suona per CDS_PARZIALE_ETA giorni: dopo resta nominato nel riepilogo.
    _pnd = [d for d in ((_cds.get("storia") or {}).get("parziali_non_dichiarati") or [])
            if (age_of(d) is not None and age_of(d) <= CDS_PARZIALE_ETA)]
    if _pnd:
        add("cds_storia", _pnd[-1], CDS_PARZIALE_ETA, "stale",
            f"storico dei CDS raccolto a meta' il {', '.join(_pnd)} (senza gli indici CDX): l'ondata nordamericana di ICE "
            "non e' stata letta, oppure ICE quel giorno non l'ha pubblicata (festivita' negli Stati Uniti)")

    # v506 — le posizioni corte aperte nascono sorvegliate (v390). Due regolamenti al mese, pubblicati ~7 giorni
    #   lavorativi dopo: fra un regolamento e la pubblicazione del successivo passano al piu' ~27 giorni, e oltre
    #   SI_ETA_MAX il dato e' fermo. E se il calendario UFFICIALE dice che il regolamento successivo e' gia' stato
    #   pubblicato — prima di oggi — e i dati non lo portano, la lettura e' rimasta indietro anche con un'eta' normale.
    _si = macro.get("short_interest")
    if not _si or not _si.get("regolamento"):
        add("short_interest", None, SI_ETA_MAX, "missing", "posizioni corte aperte (FINRA) non lette in questo run"
            + (f" — {_si.get('errore')}" if _si and _si.get("errore") else ""))
    else:
        _a = age_of(_si["regolamento"])
        _pr = _si.get("prossimo") or {}
        _indietro = bool(_pr.get("pubblicazione") and _pr["pubblicazione"] < today.isoformat())
        add("short_interest", _si["regolamento"], SI_ETA_MAX,
            "ok" if (_a is not None and _a <= SI_ETA_MAX and not _indietro) else "stale",
            (f"il regolamento del {_pr.get('regolamento')} e' pubblicato dal {_pr.get('pubblicazione')} e i dati non "
             f"lo portano" if _indietro else "")
            + ("" if _si.get("letto") else f"FINRA non letto in questo run ({_si.get('errore') or 'motivo n.d.'}): "
                                            f"vale la misura del run precedente"))

    # v501 — il debito dai bilanci SEC nasce sorvegliato (v390). L'eta' non e' il segnale giusto (un 10-Q esce ogni
    # tre mesi): lo sono l'ASSENZA del blocco, un archivio vuoto e gli errori di lettura di questo run. I nomi in attesa
    # del budget non suonano: e' il riempimento previsto, e lo dice la nota.
    _dsec = macro.get("debito_sec")
    if not _dsec:
        add("debito_sec", None, 7, "missing", "debito dai bilanci SEC (XBRL) non letto in questo run")
    elif not _dsec.get("per_titolo"):
        add("debito_sec", None, 7, "missing", "archivio del debito SEC vuoto"
            + (f" — errori: {', '.join(sorted(_dsec.get('errori') or {}))}" if _dsec.get("errori") else ""))
    else:
        _er = sorted(_dsec.get("errori") or {})
        add("debito_sec", datetime.now(timezone.utc).date().isoformat(), 7, "stale" if _er else "ok",
            (f"companyfacts non letto per {', '.join(_er)}: vale la lettura precedente, se c'e'" if _er else "")
            + (f"{' · ' if _er else ''}{len(_dsec.get('in_attesa') or [])} nomi in attesa del budget per run"
               if _dsec.get("in_attesa") else ""))

    bce = macro.get("bce") or {}
    if not _num(bce.get("tasso_rifinanziamento")) or not bce["tasso_rifinanziamento"]:
        add("bce", None, 10, "missing", "BCE non raggiungibile: nessun tasso in euro in questo run")
    else:
        _a = age_of(bce.get("data"))
        # ⚠ il tasso BCE cambia solo alle riunioni, ma la serie e' GIORNALIERA: se smette di
        # aggiornarsi il valore resta plausibile e non si nota. L'eta' e' l'unico segnale.
        add("bce", bce.get("data"), 10, "ok" if (_a is not None and _a <= 10) else "stale")

    # --- v395: il calendario ufficiale delle uscite ------------------------------------
    # ⚠ Il modo in cui questa fonte muore e' SILENZIOSO per costruzione: se FRED non risponde
    # il pacchetto continua a pubblicare le date, solo tornano a essere stime — nessuna riga
    # sparisce, nessun numero diventa assurdo. E' la forma di guasto peggiore di questo
    # progetto (la seduta persa, le news morte alla nascita): un run degradato che si presenta
    # come riuscito. L'unico segnale e' l'assenza, quindi va guardata l'assenza.
    cu = macro.get("calendario_uscite") or {}
    _pc = cu.get("per_chiave") or {}
    if not _pc:
        add("calendario_uscite", None, 2, "missing",
            "FRED non ha dato il calendario: le prossime uscite macro sono 'dato non disponibile' — nessuna data "
            "proiettata (v396)")
    else:
        # una data nel passato significa calendario fermo: le uscite si consumano da sole.
        _fut = [k for k, v in _pc.items()
                if (v.get("prossime") or [""])[0] >= str(today)]
        add("calendario_uscite", cu.get("letto_il"), 2,
            "ok" if _fut else "stale",
            f"{len(_pc)} indicatori con data confermata, {len(_fut)} con la prossima ancora futura"
            + ("" if _fut else " — nessuna data futura: calendario fermo o finestra esaurita"))

    # --- v398: le notizie per titolo, sorvegliate dal giorno in cui nascono -------------
    # ⚠ Questa fonte si guasta in modo SILENZIOSO e prevedibile: Yahoo assegna una quota per IP
    # e in CI la pipeline la consuma gia' coi prezzi. Se le richieste vengono strozzate, il
    # pacchetto non mostra notizie — che si legge come "non e' successo niente". E' esattamente
    # la forma di guasto che ha ucciso le news macro per un anno intero (v389), e qui va
    # guardata l'ASSENZA, non la presenza.
    ntt = macro.get("_news_titoli") if isinstance(macro.get("_news_titoli"), dict) else None
    if ntt is not None:
        _con = len(ntt.get("per_titolo") or {})
        _stroz = len(ntt.get("non_letti") or [])
        _tot = _con + len(ntt.get("senza_notizie") or []) + _stroz
        if not _tot:
            add("news_titoli", None, 1, "missing",
                "nessun titolo interrogato: la raccolta non e' partita")
        elif _stroz and _stroz >= _tot / 2:
            add("news_titoli", ntt.get("letto_il"), 1, "stale",
                f"{_stroz} titoli su {_tot} NON letti (HTTP 429): per loro l'assenza di notizie "
                "nel pacchetto non e' un'informazione")
        else:
            add("news_titoli", ntt.get("letto_il"), 1, "ok",
                f"{_con} titoli con voci su {_tot}"
                + (f", {_stroz} strozzati" if _stroz else ""))

    # --- freschezza per blocco prezzi/trimestrali (righe titoli, se passate da main) ---
    if righe:
        from collections import Counter as _Counter
        _sedute = _Counter(str(r.get("price_asof"))[:10] for r in righe
                           if r.get("price_asof") and str(r.get("price_asof"))[:4].isdigit())
        _fonti = _Counter(str(r.get("price_src") or "n.d.") for r in righe)
        if not _sedute:
            add("prezzi_seduta", None, 4, "missing", "nessuna riga porta price_asof")
        else:
            _mag, _n = _sedute.most_common(1)[0]
            _a = age_of(_mag)
            _arr = [f"{r.get('ticker')} ({str(r.get('price_asof'))[:10]}, "
                    f"attesa {str(r.get('price_asof_arretrata_da'))[:10]})"
                    for r in righe if r.get("price_asof_arretrata_da")]
            add("prezzi_seduta", _mag, 4,
                "ok" if (_a is not None and _a <= 4 and not _arr) else "stale",
                f"seduta di maggioranza {_n}/{sum(_sedute.values())} righe; fonti: "
                + ", ".join(f"{k} {v}" for k, v in _fonti.most_common())
                + (f"; seduta arretrata: {', '.join(map(str, _arr))}" if _arr else ""))
        _pos = [r for r in righe if r.get("qta") or r.get("qty")]
        _dichiarati = set((macro.get("sec_calendario") or {}).get("senza_8k") or [])
        _senza = [r.get("ticker") for r in _pos
                  if not r.get("earnings_date") and r.get("ticker") not in _dichiarati]
        _senza_dich = [r.get("ticker") for r in _pos
                       if not r.get("earnings_date") and r.get("ticker") in _dichiarati]
        _passate_conf = [r.get("ticker") for r in _pos
                         if r.get("earnings_date") and str(r["earnings_date"])[:10] < today.isoformat()
                         and str(r.get("earnings_src") or "").startswith("confermata IR")]
        _passate = [r.get("ticker") for r in _pos
                    if r.get("earnings_date") and str(r["earnings_date"])[:10] < today.isoformat()
                    and r.get("ticker") not in _passate_conf]
        add("trimestrali_posizioni", today.isoformat(), None,
            "stale" if (_senza or _passate) else "ok",
            (f"senza data attesa: {', '.join(map(str, _senza))}; " if _senza else "")
            + (f"senza data attesa, assenza dichiarata (emittente senza 8-K): {', '.join(map(str, _senza_dich))}; " if _senza_dich else "")
            + (f"pubblicate ex post (evento chiuso, prossima data n.d.): {', '.join(map(str, _passate_conf))}; " if _passate_conf else "")
            + (f"data attesa non confermata gia' passata: {', '.join(map(str, _passate))}; " if _passate else "")
            + "fonte: config IR/Yahoo-calendar dichiarata per riga; incrocio Investing free/SEC 8-K")
        _fo = macro.get("fonti_operative") or {}
        _prim_righe = _fonti.get("twelvedata", 0) + _fonti.get("tiingo", 0)
        # v571/v572: copertura primaria sui soli simboli USD servibili
        # dalla primaria (stesso perimetro di fetch_symbol.riserva_possibile),
        # ma il denominatore sono le chiamate ATTESE: simboli USD meno le
        # chiamate risparmiate dal gate quota (chiusura definitiva gia' in
        # PREV_DATA, Yahoo dichiarato). Prima _risparmiate era un booleano:
        # 1 risparmio scusava 62 fallimenti e 0 righe primarie uscivano
        # «ok». Ora: risparmiate=1 e primarie=0 su 63 -> attese 62,
        # copertura 0/62 -> degraded. Domenica risparmiate=63, attese 0,
        # chiamate 0 -> ok dichiarato, non degraded.
        _usd = [r for r in righe if str(r.get("currency") or "USD") == "USD"
                and not re.search(r"[\^=]|\-", str(r.get("ticker") or ""))]
        _prim_usd = sum(1 for r in _usd if r.get("price_src") in ("twelvedata", "tiingo"))
        _configurata = bool(_fo.get("twelvedata_configurata") or _fo.get("tiingo_configurata"))
        # v579 — Twelve a zero righe con Yahoo effettiva NON e' ok per il solo
        # fatto che il gate quota dichiari risparmi: attese=0 scusa solo se e'
        # DICHIARATO esplicitamente (twelvedata_chiamate_attese=0 in
        # fonti_operative, scritto da main) E i contatori sono coerenti con
        # quel risparmio totale (risparmiate == simboli USD, chiamate/
        # successi/fallimenti tutti 0). Prima attese=0 era solo DERIVATO da
        # risparmiate>=simboli: un contatore gonfiato, chiamate fallite o la
        # dichiarazione assente uscivano comunque «ok» con Yahoo totale.
        def _contatore(_k):
            _v = _fo.get(_k)
            return int(_v) if (_num(_v) and float(_v).is_integer()) else None
        _chiamate = _contatore("twelvedata_chiamate")
        _successi = _contatore("twelvedata_successi")
        _fallimenti = _contatore("twelvedata_fallimenti")
        _attese_dich = _contatore("twelvedata_chiamate_attese")
        _risp_quota = _contatore("twelvedata_risparmiate_gate_quota")
        _risp_intra = _contatore("twelvedata_risparmiate_gate_intraday")
        _risparmiate = _risp_quota if _risp_quota is not None else (
            _risp_intra if _risp_intra is not None else 0)
        _attese = max(len(_usd) - min(max(_risparmiate, 0), len(_usd)), 0)
        _copertura = (_prim_usd / _attese) if _attese else None
        _zero_dichiarato = (_attese_dich == 0 and _risparmiate == len(_usd)
                            and _chiamate == 0 and _successi == 0
                            and _fallimenti == 0)
        _incoerenze = []
        if (_risp_quota is not None and _risp_intra is not None
                and _risp_quota != _risp_intra):
            _incoerenze.append(f"risparmiate quota {_risp_quota} != intraday {_risp_intra}")
        if _risparmiate < 0 or _risparmiate > len(_usd):
            _incoerenze.append(f"risparmiate {_risparmiate} fuori dal perimetro "
                               f"di {len(_usd)} simboli USD")
        if _attese_dich is not None and _attese_dich != _attese:
            _incoerenze.append(f"chiamate attese dichiarate {_attese_dich} != "
                               f"attese calcolate {_attese}")
        if any(_c is not None and _c < 0 for _c in (_chiamate, _successi, _fallimenti)):
            _incoerenze.append("contatori Twelve negativi")
        if (None not in (_chiamate, _successi, _fallimenti)
                and _successi + _fallimenti > _chiamate):
            _incoerenze.append(f"successi+fallimenti {_successi}+{_fallimenti} "
                               f"> chiamate {_chiamate}")
        if not _attese and len(_usd) and not _zero_dichiarato:
            _incoerenze.append(
                "attese=0 NON dichiarato/coerente (serve "
                "twelvedata_chiamate_attese=0 con risparmiate=simboli USD e "
                f"chiamate/successi/fallimenti=0; qui attese_dichiarate="
                f"{_attese_dich if _attese_dich is not None else 'n.d.'}, "
                f"risparmiate={_risparmiate}/{len(_usd)}, chiamate="
                f"{_chiamate if _chiamate is not None else 'n.d.'}, successi="
                f"{_successi if _successi is not None else 'n.d.'}, fallimenti="
                f"{_fallimenti if _fallimenti is not None else 'n.d.'})")
        _twelve_zero_yahoo = (_fonti.get("twelvedata", 0) == 0
                              and _fonti.get("yahoo", 0) > 0)
        if _incoerenze:
            _stato_fp = "degraded"
        elif _attese and _copertura is not None and _copertura < 0.8:
            _stato_fp = "degraded"
        elif not _attese and _zero_dichiarato:
            _stato_fp = "ok"
        elif _attese and _copertura is not None and _copertura >= 0.8:
            _stato_fp = "ok"
        elif _twelve_zero_yahoo and len(_usd):
            _stato_fp = "degraded"
        else:
            _stato_fp = "stale"
        add("fonti_prezzi", today.isoformat(), None, _stato_fp,
            f"Twelve Data righe {_fonti.get('twelvedata', 0)} configurata={bool(_fo.get('twelvedata_configurata'))} "
            f"chiamate={_fo.get('twelvedata_chiamate', 'n.d.')} successi={_fo.get('twelvedata_successi', 'n.d.')} "
            f"fallimenti={_fo.get('twelvedata_fallimenti', 'n.d.')} "
            f"risparmiate_gate_quota={_risparmiate} "
            f"chiamate_attese_dichiarate={_attese_dich if _attese_dich is not None else 'n.d.'}; "
            f"Tiingo righe {_fonti.get('tiingo', 0)} configurata={bool(_fo.get('tiingo_configurata'))}; "
            f"Yahoo righe {_fonti.get('yahoo', 0)}; "
            f"copertura primaria {_prim_usd}/{_attese} chiamate attese "
            f"({len(_usd)} simboli USD, {_risparmiate} risparmiate dal gate quota)"
            + (f" ({_copertura*100:.0f}%)" if _copertura is not None else "")
            + (f"; DEGRADED: incoerenza fonti_prezzi — {'; '.join(_incoerenze)}"
               + ("; Twelve Data zero righe e Yahoo fonte effettiva: il risparmio "
                  "gate quota da solo non basta a dichiarare ok"
                  if _twelve_zero_yahoo else "")
               if _incoerenze else
               "; DEGRADED: copertura primaria <80% delle chiamate attese, Yahoo effettiva sulla maggioranza"
               if _stato_fp == "degraded" else
               "; attese=0 dichiarato e coerente: risparmio quota totale "
               "(chiusura definitiva in PREV_DATA), nessuna chiamata attesa, "
               "Yahoo dichiarato" if not _attese and _zero_dichiarato else
               "; fonte primaria operativa" if _prim_righe else
               "; nessuna primaria operativa in questo snapshot: Yahoo e' la fonte effettiva/fallback dichiarato"))

    # v553 — blocchi options/predictions/futures sorvegliati: timestamp reale di lettura,
    # assenza dichiarata (mai silenzio). macro["blocchi_freschezza"] e' scritto da main.
    for _k, _max in (("options", 4), ("predictions", 2), ("futures", 4)):
        _b = (macro.get("blocchi_freschezza") or {}).get(_k) or {}
        if not _b.get("presente"):
            add(f"blocco_{_k}", None, _max, "missing",
                f"blocco {_k} assente in questo run: assenza dichiarata, non dato neutrale")
        else:
            _a = age_of(_b.get("letto_il"))
            add(f"blocco_{_k}", str(_b.get("letto_il"))[:10], _max,
                "ok" if (_a is not None and _a <= _max) else "stale",
                f"{_b.get('conteggio', 0)} elementi letti il {_b.get('letto_il')}")
    # v553 dead-man in repo: eta' snapshot dichiarata nel payload; il watchdog workflow
    # (file per il CEO, docs/WORKFLOW_WATCHDOG_V553.md) allarma se nessun run parte.
    add("snapshot_eta", today.isoformat(), 2, "ok",
        "snapshot generato in questo run; se updated_at supera 36h senza nuovi run, watchdog Issue")
    # v569 (BUG-08b) — eta' della memoria CBOE put/call dichiarata (max 5 giorni);
    # v570 la pipeline la aggiorna best-effort a ogni run (cboe_putcall.py).
    _cboe = ultima_seduta_memoria(ROOT / "memoria" / "cboe_putcall.jsonl")
    if not _cboe:
        add("cboe_putcall_memoria", None, 5, "missing",
            "memoria CBOE put/call assente o senza righe utili")
    else:
        _a = age_of(_cboe)
        # v571 completezza chiavi attese sull'ultima riga utile: una riga con
        # la sola azioni era «fresca» e spx/indici/vix sparivano in silenzio
        # (matching nomi CBOE rotto). Chiavi mancanti = degrado PARZIALE
        # dichiarato, distinto da stale/missing.
        _riga_cboe = ultima_riga_memoria(ROOT / "memoria" / "cboe_putcall.jsonl") or {}
        _mancanti = [k for k in ("spx", "indici", "vix", "azioni")
                     if _riga_cboe.get(k) is None]
        if _mancanti:
            add("cboe_putcall_memoria", _cboe, 5, "parziale",
                f"ultima seduta {_cboe} incompleta: chiavi attese mancanti "
                f"{', '.join(_mancanti)} su spx/indici/vix/azioni — degrado parziale "
                f"dichiarato, le serie mancanti sono ferme a prima di questa seduta")
        else:
            add("cboe_putcall_memoria", _cboe, 5,
                "ok" if (_a is not None and _a <= 5) else "stale",
                "memoria CBOE aggiornata dalla pipeline (v570, best-effort) e dal giro analisi: "
                "percentile put/call fermo a questa seduta se la fonte non ha risposto; "
                "chiavi spx/indici/vix/azioni complete sull'ultima riga")
    # v569 (BUG-08c) — parita' lotti fiscali vs posizioni: MSTR 263 vs 318 in
    # silenzio. Status "disallineato": alert nel pacchetto, nessun banner datato.
    try:
        _lotti = json.loads((ROOT / "config" / "lotti_fiscali.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        _lotti = None
    # v571: registro atteso da config/posizioni.json (tutte le 13 azionarie,
    # BTP escluso: non e' un lotto fiscale azionario) aggiornato dai lotti
    # fiscali, confrontato qty+PMC bidirezionale con le righe pubblicate.
    try:
        _pos_raw = json.loads((ROOT / "config" / "posizioni.json").read_text(encoding="utf-8"))
        _posizioni = {str(r["ticker"]).upper(): {"qta": r.get("qta"), "pmc": r.get("pmc")}
                      for r in (_pos_raw.get("posizioni") or [])
                      if isinstance(r, dict) and r.get("ticker")
                      and not str(r["ticker"]).startswith(("BTP", "BOT", "CCT"))}
    except Exception:  # noqa: BLE001
        _posizioni = {}
    _righe_pos = [r for r in (righe or []) if isinstance(r, dict) and r.get("ticker")
                  and (r.get("qta") is not None or r.get("qty") is not None)
                  and not str(r["ticker"]).startswith(("BTP", "BOT", "CCT"))]
    if not _lotti or not _posizioni or not _righe_pos:
        add("lotti_fiscali", None, None, "missing",
            "registro lotti fiscali, posizioni o righe pubblicate non disponibili: "
            "parita' non verificabile")
    else:
        _mm = parita_lotti(_posizioni, _lotti, righe=_righe_pos)
        if _mm:
            add("lotti_fiscali", today.isoformat(), None, "disallineato",
                "; ".join(f"{tk} presenza: {a}, {b}" if campo == "presenza"
                          else f"{tk} {campo}: registro {a} vs righe {b}"
                          for tk, campo, a, b in _mm)
                + f" — parita' quantita/prezzo medio su {len(_posizioni)} posizioni bidirezionale; "
                  "tranche incrementi da documentare da nota broker, nessuna tranche "
                  "inventata; conseguenze fiscali condizionali")
        else:
            add("lotti_fiscali", today.isoformat(), None, "ok",
                f"quantita/prezzo medio allineati su {len(_posizioni)} posizioni (registro lotti/posizioni vs righe)")
    return {"checks": checks, "alerts": alerts,
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}


def seasonality_score(avg_pct, pos_pct):
    """Mappa rendimento medio mensile + % mesi positivi su 0-100 (alto = stagione favorevole)."""
    return round(clamp(50 + (pos_pct - 55) * 1.4 + avg_pct * 10))


def fetch_seasonality(storia=None, adesso=None):
    """Stagionalità mensile storica di S&P 500 e Nasdaq 100: rendimento medio e % mesi positivi
    per ciascun mese del calendario. Alimenta il tachimetro del mese corrente e il grafico nel popup.
    ⚠⚠ v512 — CONTAVA IL MESE IN CORSO FRA QUELLI CONCLUSI: la barra mensile di ottobre 2026, a meta' mese, entrava fra
    gli «ottobre» della storia e nel punteggio del mese corrente — la classe dell'errore di stagionalita' della v511, qui
    rimasta. Ora i mesi dal corrente in poi restano fuori (mesi_conclusi, la regola del titolo).
    storia: {simbolo: serie mensile} per le suite; senza, la lettura di yfinance."""
    out = {}
    for key, sym in (("sp500", "^GSPC"), ("ndx", "^NDX")):
        try:
            h = (storia or {}).get(sym)
            if h is None:
                h = yf.Ticker(sym).history(period="max", interval="1mo")["Close"].dropna()
            h = mesi_conclusi(h, adesso)
            ret = h.pct_change().dropna()
            buckets = {m: [] for m in range(1, 13)}
            for dt, r in ret.items():
                buckets[dt.month].append(float(r) * 100)
            months = []
            for m in range(1, 13):
                vals = buckets[m]
                if vals:
                    avg = sum(vals) / len(vals)
                    pos = sum(1 for v in vals if v > 0) / len(vals) * 100
                    months.append({"m": m, "avg": round(avg, 2), "pos": round(pos, 1),
                                   "n": len(vals), "score": seasonality_score(avg, pos)})
                else:
                    months.append({"m": m, "avg": None, "pos": None, "n": 0, "score": 50})
            out[key] = months
        except Exception as e:  # noqa: BLE001
            print(f"!! stagionalità {sym}: {e}", file=sys.stderr)
    _ny = (adesso or datetime.now(timezone.utc))
    cur_m = (_ny.astimezone(ZoneInfo("America/New_York")) if ZoneInfo is not None else _ny).month
    sp_cur = next((x for x in out.get("sp500", []) if x["m"] == cur_m), None)
    ndx_cur = next((x for x in out.get("ndx", []) if x["m"] == cur_m), None)
    scores = [x["score"] for x in (sp_cur, ndx_cur) if x]
    blended = round(sum(scores) / len(scores)) if scores else 50
    label = "Favorevole" if blended >= 60 else "Sfavorevole" if blended <= 40 else "Neutrale"
    return {
        **out,
        "current_month": cur_m,
        "sp_score": sp_cur["score"] if sp_cur else None,
        "ndx_score": ndx_cur["score"] if ndx_cur else None,
        "score": blended,
        "label": label,
    }


# (ticker, nome, gruppo) — settori SPDR + principali ETF tematici per la heatmap
SECTOR_ETF = {
    "XLK": ("Tecnologia", "Settori"), "XLF": ("Finanziari", "Settori"),
    "XLE": ("Energia", "Settori"), "XLV": ("Salute", "Settori"),
    "XLY": ("Consumi discr.", "Settori"), "XLP": ("Consumi difens.", "Settori"),
    "XLI": ("Industriali", "Settori"), "XLU": ("Utilities", "Settori"),
    "XLB": ("Materiali", "Settori"), "XLRE": ("Immobiliare", "Settori"),
    "XLC": ("Comunicazioni", "Settori"),
    "SMH": ("Semiconduttori", "Tematici"), "IGV": ("Software", "Tematici"),
    "SKYY": ("Cloud", "Tematici"), "ARKK": ("Innovazione", "Tematici"),
    "TAN": ("Solare", "Tematici"), "XBI": ("Biotech", "Tematici"),
    "ITA": ("Difesa/Aerospazio", "Tematici"), "IBB": ("Pharma/Bio", "Tematici"),
    "GLD": ("Oro", "Materie prime"), "IYT": ("Trasporti", "Tematici"),
}


def _opt_rows(df, n_each, atm_idx):
    """Riduce un DataFrame di opzioni a una finestra di strike attorno all'ATM."""
    lo = max(0, atm_idx - n_each)
    hi = atm_idx + n_each + 1
    out = []
    for _, o in df.iloc[lo:hi].iterrows():
        out.append({
            "strike": round(float(o["strike"]), 2),
            "bid": None if pd.isna(o["bid"]) else round(float(o["bid"]), 2),
            "ask": None if pd.isna(o["ask"]) else round(float(o["ask"]), 2),
            # IV: 0.0 è un glitch del feed, non un dato — meglio n.d. che uno zero che distorce il pricing
            "iv": (round(float(o["impliedVolatility"]) * 100, 1)
                   if not pd.isna(o.get("impliedVolatility")) and float(o["impliedVolatility"]) > 0.001 else None),
            "vol": int(o["volume"]) if not pd.isna(o["volume"]) else 0,
            "oi": int(o["openInterest"]) if not pd.isna(o["openInterest"]) else 0,
        })
    return out


def fetch_options_chain(symbols, n_strikes=12, n_expiries=3):
    """Catena opzioni reale (Yahoo via yfinance, gestisce crumb/cookie lato server).
    Per ogni titolo: spot, volume medio, e per le prossime scadenze una finestra di
    strike attorno all'ATM con bid/ask/IV/volume/open interest, più Call/Put Wall e
    l'impatto delle opzioni (volume opzioni in azioni equivalenti vs volume medio)."""
    out = {}
    for raw in symbols:
        sym = TICKER_ALIAS.get(raw.strip().upper(), raw.strip())
        try:
            t = yf.Ticker(sym)
            exps = list(getattr(t, "options", []) or [])
            if not exps:
                continue
            hist = t.history(period="1mo", interval="1d", auto_adjust=True)
            spot = float(hist["Close"].dropna().iloc[-1]) if not hist.empty else None
            avg_vol = float(hist["Volume"].dropna().tail(20).mean()) if not hist.empty else None
            expiries = []
            today_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            for ed in exps[:n_expiries + 1]:
                # 0DTE (scadenza odierna): chain instabile/degenere a ridosso della chiusura —
                # i "wall" che ne escono sono rumore (visto AMD spot $546 con wall $40). Salto.
                if ed <= today_iso:
                    continue
                if len(expiries) >= n_expiries:
                    break
                try:
                    ch = t.option_chain(ed)
                except Exception:  # noqa: BLE001
                    continue
                calls = ch.calls.sort_values("strike").reset_index(drop=True)
                puts = ch.puts.sort_values("strike").reset_index(drop=True)
                if calls.empty and puts.empty:
                    continue
                ref = spot if spot else float(calls["strike"].median())
                atm_c = int((calls["strike"] - ref).abs().idxmin()) if not calls.empty else 0
                atm_p = int((puts["strike"] - ref).abs().idxmin()) if not puts.empty else 0
                # WALL SANITY: il max-OI va cercato SOLO tra strike plausibili (0.5×–2× lo spot).
                # Gli strike-relitto (adjusted options post split/eventi) hanno OI residuo su
                # livelli assurdi e senza filtro "vincono" producendo muri fuori dal mondo.
                # finestra LATO-SPECIFICA: il CALL WALL è resistenza (strike ≳ spot), il PUT WALL
                # è supporto (strike ≲ spot). La vecchia banda simmetrica [0,5×–2×] lasciava
                # passare mostri come SNDK PW $2650 su spot $1411 (put wall SOPRA lo spot) o CW $930
                # SOTTO: relitti/adjusted options, non livelli di mercato. ±5% attorno allo spot
                # per tollerare i wall ATM.
                def _wall(df, above):
                    if df.empty or not df["openInterest"].notna().any():
                        return None
                    if ref:
                        win = df[(df["strike"] >= ref * 0.95) & (df["strike"] <= ref * 2.0)] if above \
                            else df[(df["strike"] >= ref * 0.5) & (df["strike"] <= ref * 1.05)]
                    else:
                        win = df
                    if win.empty or not win["openInterest"].notna().any():
                        return None
                    return float(win.loc[win["openInterest"].idxmax(), "strike"])
                call_wall = _wall(calls, True)
                put_wall = _wall(puts, False)
                # firma di chain artefatta: max-OI di call E put sullo STESSO strike lontano
                # dallo spot (>25%) = relitto/adjusted options, non un livello di mercato
                if (call_wall is not None and call_wall == put_wall and ref
                        and abs(call_wall / ref - 1) > 0.25):
                    call_wall = put_wall = None
                opt_vol = int(pd.concat([calls["volume"], puts["volume"]]).fillna(0).sum())
                expiries.append({
                    "date": ed,
                    "calls": _opt_rows(calls, n_strikes, atm_c),
                    "puts": _opt_rows(puts, n_strikes, atm_p),
                    "call_wall": round(call_wall, 2) if call_wall else None,
                    "put_wall": round(put_wall, 2) if put_wall else None,
                    "opt_volume": opt_vol,
                })
            if expiries:
                out[sym] = {"spot": round(spot, 2) if spot else None,
                            "avg_volume": int(avg_vol) if avg_vol else None,
                            "expiries": expiries}
        except Exception as e:  # noqa: BLE001
            print(f"!! opzioni {sym}: {e}", file=sys.stderr)
        time.sleep(0.3)
    return out


def prime_etf(sym, ticker=None):
    """v522 — le prime cinque partecipazioni dell'ETF, come l'emittente le dichiara (v298), col loro peso: [{tk, nome,
    peso}]. [] se il fornitore non le da': meglio niente che cinque nomi vecchi presentati come attuali. Una funzione
    sola per la pipeline (fetch_sector_tilt) e per la sessione (scripts/fonti_titoli.py, v161); `ticker` si sostituisce
    nei gate."""
    prime = []
    try:
        th = getattr(getattr((ticker or yf.Ticker)(sym), "funds_data", None), "top_holdings", None)
        if th is not None and len(th):
            for tk_h, riga in th.head(5).iterrows():
                peso = riga.get("Holding Percent")
                prime.append({"tk": str(tk_h),
                              "nome": str(riga.get("Name") or tk_h)[:38],
                              "peso": round(float(peso) * 100, 1) if peso is not None else None})
    except Exception:  # noqa: BLE001
        return []
    return prime


def fetch_sector_tilt():
    """Rotazione settoriale/tematica USA: momentum 1M e 3M degli ETF.
    I primi in classifica sono quelli su cui ruotare (overweight)."""
    rows = []
    try:
        # ⚠ v305 — TRE ANNI, NON SEI MESI. Con 126 barre non si calcola una media a 200
        # sedute ne' si misura un ciclo di settore: servono per l'"anatomia" — dove sta il
        # prezzo rispetto alle sue medie e se quelle medie salgono o scendono. Sei mesi
        # bastavano al momentum 1M/3M, non a dire se una corsa e' ancora viva.
        data = yf.download(list(SECTOR_ETF) + ["SPY", "QQQ"], period="6y", interval="1d",
                           auto_adjust=True, progress=False)["Close"]
        for sym, (name, group) in SECTOR_ETF.items():
            try:
                s = data[sym].dropna()
                last = float(s.iloc[-1])
                m1 = (last / float(s.iloc[-22]) - 1) * 100
                m3 = (last / float(s.iloc[-66]) - 1) * 100
                d1 = (last / float(s.iloc[-2]) - 1) * 100
                # ⚠ v298 — LE PRIME CINQUE DEL COMPARTO, richiesta del CEO: "quando passo il
                # mouse sopra ad una barra mostrami le prime 5 azioni di rilevanza del comparto".
                # Sono le PARTECIPAZIONI VERE dell'ETF col loro peso, non un elenco scritto a
                # mano: un registro di titoli compilato da me invecchierebbe da solo alla prima
                # ribilanciata del fondo — la classe C10 / red team I6, gia' pagata piu' volte.
                # Se il fornitore non le da', il campo resta assente e il tooltip tace: meglio
                # niente che cinque nomi vecchi presentati come attuali.
                prime = prime_etf(sym)      # v522 — una funzione sola, la chiama anche la sessione
                # ═══ v305 — L'ANATOMIA DEL CICLO DI SETTORE ═══════════════════════════
                # Dall'analisi che il CEO ha portato: per capire se una corsa di settore e'
                # finita servono DUE ingredienti, e uno solo e' misurabile con dati gratuiti.
                #   (a) chi possiede le azioni — istituzionali o retail. NON lo abbiamo: i
                #       flussi retail negli ETF non hanno una fonte gratuita affidabile e i
                #       13F sono trimestrali e in ritardo. Resta DICHIARATO come mancante.
                #   (b) il MOMENTUM — dove sta il prezzo rispetto alle sue medie e se quelle
                #       medie salgono. Questo si calcola esattamente, ed e' cio' che
                #       distingue il 1998 (scossone del 20% con le medie ancora in salita,
                #       poi +300%) dal 2000 (medie girate, e li' e' finita).
                # ⚠ SI CALCOLA SOLO CIO' CHE LE BARRE PERMETTONO: con meno barre di quante
                # ne chiede una media, la media NON si pubblica. Una MA200 su 150 barre e'
                # un numero che sembra piu' solido di quanto e'.
                medie = {}
                for n_ma in (20, 50, 100, 200):
                    if len(s) >= n_ma + 21:
                        m_ora = float(s.iloc[-n_ma:].mean())
                        m_prima = float(s.iloc[-n_ma - 21:-21].mean())   # ~un mese fa
                        medie[f"ma{n_ma}"] = {
                            "valore": round(m_ora, 2),
                            "dist_pct": round((last / m_ora - 1) * 100, 1),
                            # la PENDENZA e' il segnale del video: media che sale = musica che suona
                            "pendenza_pct": round((m_ora / m_prima - 1) * 100, 2),
                        }
                # forza relativa contro il mercato e contro il Nasdaq, sugli orizzonti che
                # contano per un ciclo di settore (il video confronta +200% contro +35%)
                rel = {}
                for et, n_g in (("m6", 126), ("a1", 252), ("a2", 504), ("a5", 1260)):
                    if len(s) > n_g:
                        r_et = (last / float(s.iloc[-n_g]) - 1) * 100
                        voci = {"settore": round(r_et, 1)}
                        for bench, chiave in (("SPY", "spy"), ("QQQ", "qqq")):
                            try:
                                b = data[bench].dropna()
                                if len(b) > n_g:
                                    voci[chiave] = round((float(b.iloc[-1]) / float(b.iloc[-n_g]) - 1) * 100, 1)
                            except Exception:  # noqa: BLE001
                                pass
                        rel[et] = voci
                # ⚠ le azioni in circolazione di un ETF cambiano con creazioni e riscatti:
                # la loro VARIAZIONE e' il flusso netto. Il livello assoluto qui NON e'
                # affidabile (yfinance dava 11,7M azioni x 584 NAV = 6,8 mld contro
                # `totalAssets` 68 mld: dieci volte di scarto), quindi si registra e basta.
                # Diventera' un flusso quando ci sara' abbastanza storia per misurarlo — non
                # si pubblica un numero prima di poterlo verificare.
                azioni = None
                try:
                    azioni = (yf.Ticker(sym).get_info() or {}).get("sharesOutstanding")
                except Exception:  # noqa: BLE001
                    pass
                rows.append({"ticker": sym, "name": name, "group": group,
                             "medie": medie or None, "relativa": rel or None,
                             "azioni_in_circolazione": azioni,
                             "asof": bar_asof(s),         # v261: la barra della rotazione
                             "price": round(last, 2), "d1": round(d1, 2),
                             "m1": round(m1, 1), "m3": round(m3, 1),
                             "prime": prime,
                             "score": round(clamp(50 + (m1 * 0.6 + m3 * 0.4) * 2.5))})
            except Exception:  # noqa: BLE001
                continue
        rows.sort(key=lambda x: x["m1"] + x["m3"], reverse=True)
    except Exception as e:  # noqa: BLE001
        print(f"!! sector tilt: {e}", file=sys.stderr)
    return rows


def quadruple_witching():
    """Le 'quattro streghe': 3° venerdì di mar/giu/set/dic (scadenza simultanea di
    opzioni e futures su indici e su singole azioni)."""
    def third_friday(y, m):
        d = datetime(y, m, 1)
        # primo venerdì
        d += timedelta(days=(4 - d.weekday()) % 7)
        return d + timedelta(days=14)
    today = datetime.now(timezone.utc).replace(tzinfo=None)
    dates = []
    for y in (today.year, today.year + 1):
        for m in (3, 6, 9, 12):
            tf = third_friday(y, m)
            if tf >= today:
                dates.append(tf.strftime("%Y-%m-%d"))
    nxt = dates[0] if dates else None
    days = (datetime.strptime(nxt, "%Y-%m-%d") - today).days if nxt else None
    return {
        "next": nxt, "days": days, "upcoming": dates[:4],
        "contracts": ["Opzioni su indici azionari", "Futures su indici azionari",
                      "Opzioni su singole azioni", "Futures su singole azioni"],
    }


# BofA "Bear Market Signposts" — baseline maggio 2026; i derivabili si aggiornano da FRED
SIGNPOSTS_BASE = [
    ("Fiducia consumatori > 100", "Sentiment", False, "Consumer confidence >100", "FRED UMCSENT"),
    ("Aspettative sui prezzi azionari", "Sentiment", True, "Stock price expectations", "BofA Sentiment"),
    ("Sell-Side Indicator BofA", "Sentiment", False, "Indicatore contrarian BofA", "BofA SSI"),
    ("Aspettative crescita utili LT", "Sentiment", True, "Long-term growth expectations", "S&P 500 Growth"),
    ("Volume operazioni M&A", "Sentiment", True, "Number of M&A deals", "TradingEconomics"),
    ("Regola del 20 (P/E + CPI)", "Valutazione", True, "P/E + inflazione", "Current Mkt Valuation"),
    ("Divario titoli costosi/economici", "Valutazione", True, "Cheap vs expensive stocks", "Growth vs Value"),
    ("Curva dei rendimenti invertita", "Macro", False, "Inverted yield curve", "FRED T10Y2Y"),
    ("Stress sul credito", "Macro", True, "Credit stress indicator", "FRED STLFSI3"),
    ("Inasprimento criteri di prestito", "Macro", True, "Tightening lending standards", "FRED SLOOS"),
]


def fetch_signposts():
    """10 segnali BofA: aggiorna da FRED quelli calcolabili, mantiene la baseline per gli altri."""
    items = [{"name": n, "category": c, "status": s, "desc": d, "source": src}
             for n, c, s, d, src in SIGNPOSTS_BASE]
    def setstatus(name, val):
        """Marca la voce come CALCOLATA: e' l'unico modo per distinguerla da una costante."""
        for it in items:
            if it["name"] == name:
                it["status"] = bool(val)
                it["calcolato"] = True
    try:  # fiducia consumatori > 100
        setstatus("Fiducia consumatori > 100", fred_series("UMCSENT", 1)[-1][1] > 100)
    except Exception:  # noqa: BLE001
        pass
    try:  # curva invertita (10A-2A < 0)
        setstatus("Curva dei rendimenti invertita", fred_series("T10Y2Y", 1)[-1][1] < 0)
    except Exception:  # noqa: BLE001
        pass
    try:  # stress sul credito (St. Louis Fed Financial Stress > 0)
        setstatus("Stress sul credito", fred_series("STLFSI4", 1)[-1][1] > 0)
    except Exception:  # noqa: BLE001
        try:
            setstatus("Stress sul credito", fred_series("STLFSI3", 1)[-1][1] > 0)
        except Exception:  # noqa: BLE001
            pass
    try:  # banche che inaspriscono i criteri (SLOOS > 0)
        setstatus("Inasprimento criteri di prestito", fred_series("DRTSCILM", 1)[-1][1] > 0)
    except Exception:  # noqa: BLE001
        pass
    # ⚠⚠ v329 — "5/10 ACCESI" NON ERA UN CONTEGGIO, ERA UN PAVIMENTO. Solo QUATTRO voci si
    # calcolano da FRED (fiducia, curva, stress credito, criteri di prestito) e oggi sono tutte
    # e quattro SPENTE; le altre sei sono costanti di baseline, di cui cinque accese. Il numero
    # pubblicato non poteva scendere sotto cinque qualunque cosa facesse il mercato, e veniva
    # presentato come una misura. Ora ogni voce dichiara se e' calcolata, e il conteggio che
    # conta e' quello sulle calcolabili.
    calcolabili = sum(1 for it in items if it.get("calcolato"))
    accesi_calc = sum(1 for it in items if it.get("calcolato") and it["status"])
    active = sum(1 for it in items if it["status"])
    return {"items": items, "active": active, "total": len(items),
            "calcolabili": calcolabili, "accesi_calcolabili": accesi_calc,
            "pct": round(accesi_calc / calcolabili * 100) if calcolabili else None}


def translate_it(text):
    """Traduzione gratuita via endpoint pubblico di Google Translate."""
    try:
        url = ("https://translate.googleapis.com/translate_a/single"
               "?client=gtx&sl=auto&tl=it&dt=t&q=" + urllib.parse.quote(text))
        seg = http_get(url, tries=1, timeout=10).json()[0]
        out = "".join(s[0] for s in seg if s and s[0]).strip()
        return out or None
    except Exception:  # noqa: BLE001
        return None


def fetch_portfolio_history(btp_value_eur):
    """Valore del portafoglio (EUR) nel tempo, a composizione attuale, con benchmark
    Nasdaq sovrapponibile. Serie: 1S / 1M / 3M / 12M / 5A / Max."""
    tickers = [p["ticker"] for p in PORTFOLIO]
    qty = {p["ticker"]: p["qty"] for p in PORTFOLIO}
    benches = {"nasdaq": "^IXIC", "ndx": "^NDX", "sp500": "^GSPC", "russell": "^RUT"}
    try:
        data = yf.download(tickers + list(benches.values()), period="5y", interval="1d",
                           auto_adjust=True, progress=False)["Close"]
        if isinstance(data, pd.Series):
            data = data.to_frame()
        fx = yf.Ticker("EURUSD=X").history(period="5y")["Close"]
        fx.index = fx.index.tz_localize(None)
        data.index = pd.to_datetime(data.index).tz_localize(None)
        bench_series = {k: data[sym] for k, sym in benches.items() if sym in data.columns}
        df = data[tickers].dropna()              # parte da quando tutti i titoli esistono
        if df.empty:
            return None
        eur = fx.reindex(df.index, method="ffill").bfill()
        usd_val = sum(df[t] * qty[t] for t in tickers if t in df.columns)
        total = (usd_val / eur + btp_value_eur).dropna()

        def series(window):
            s = total if window is None else total.tail(window)
            step = max(1, len(s) // 120)
            s = s.iloc[::step]
            out = {"dates": [d.strftime("%Y-%m-%d") for d in s.index],
                   "values": [round(float(v)) for v in s.values]}
            base_p = float(s.iloc[0])
            for k, ser in bench_series.items():   # indici riscalati al valore iniziale del periodo
                n = ser.reindex(s.index, method="ffill")
                if len(n) and n.iloc[0]:
                    out[k] = [round(float(x) / float(n.iloc[0]) * base_p) for x in n.values]
            return out

        out = {"w1": series(5), "m1": series(22), "m3": series(66),
               "y1": series(252), "y5": series(None), "all": series(None)}
        # àncora la curva al controvalore reale degli investimenti (l'ultimo punto = valore reale, liquidità esclusa)
        if BROKER and (BROKER.get("controvalore_investimenti") or BROKER.get("controvalore_totale")):
            real = float(BROKER.get("controvalore_investimenti") or BROKER["controvalore_totale"])
            for s in out.values():
                if s["values"]:
                    k = real / s["values"][-1]
                    s["values"] = [round(v * k) for v in s["values"]]
                    for bk in ("nasdaq", "ndx", "sp500", "russell"):
                        if bk in s:
                            s[bk] = [round(v * k) for v in s[bk]]
        # benchmark ALLINEATO alla curva reale del broker (vista Max stitchata lato frontend):
        # i titoli di nuova quotazione (es. IPO recenti) accorciano la storia del portafoglio,
        # ma gli indici esistono da anni → li riscaliamo sulle date reali del broker.
        if BROKER and BROKER.get("equity_curve"):
            ec = BROKER["equity_curve"]
            ec_dates = pd.to_datetime([p["d"] for p in ec])
            base_v = float(ec[0]["v"])
            bb = {"dates": [p["d"] for p in ec]}
            for k, ser in bench_series.items():
                n = ser.reindex(ec_dates, method="ffill").ffill().bfill()
                if len(n) and float(n.iloc[0]):
                    bb[k] = [round(float(x) / float(n.iloc[0]) * base_v) for x in n.values]
            out["broker_bench"] = bb
        return out
    except Exception as e:  # noqa: BLE001
        print(f"!! storico portafoglio: {e}", file=sys.stderr)
        return None








def fetch_predictions(limit=6):
    """Mercati di previsione Polymarket su temi macro/finanza (sezione separata)."""
    ms = []
    for order in ("volume24hr", "volumeNum"):   # i più attivi oggi sono i macro reali
        try:
            ms += http_get("https://gamma-api.polymarket.com/markets"
                           f"?closed=false&active=true&order={order}&ascending=false&limit=150").json()
        except Exception as e:  # noqa: BLE001
            print(f"!! polymarket ({order}): {e}", file=sys.stderr)
    # macro/finanza puri (Fed, inflazione, recessione, mercati, crypto)
    pat = re.compile(r"\bfed\b|rate cut|interest rate|\binflation\b|recession|s&p|nasdaq|"
                     r"\bbitcoin\b|ethereum|\bgdp\b|tariff|powell|shutdown|\bcpi\b|jobs report|"
                     r"debt ceiling|stock market|\bnvidia\b|\btesla\b|\beconomy\b|jerome", re.I)
    skip = re.compile(r"world cup|fifa|super bowl|oscar|grammy|nba|nfl|soccer|jesus|"
                      r"oprah|taylor swift|champions league|lebron|movie|album|"
                      r"\bufc\b|tennis|olympic|nobel|miss universe|grand slam", re.I)
    out, seen = [], set()
    for m in ms:
        q = (m.get("question") or "").strip()
        if not q or q in seen or not pat.search(q) or skip.search(q):
            continue
        try:
            pr = m.get("outcomePrices")
            pr = json.loads(pr) if isinstance(pr, str) else pr
            yes = round(float(pr[0]) * 100)
        except Exception:  # noqa: BLE001
            continue
        if yes < 2:                             # scarta solo i mercati quasi impossibili
            continue
        seen.add(q)
        slug = m.get("slug", "")
        out.append({"question": q, "yes": yes,
                    "link": f"https://polymarket.com/event/{slug}" if slug else "https://polymarket.com"})
        if len(out) >= limit:
            break
    return out


# lessico per il sentiment rule-based delle news (mercato)
BULL_WORDS = re.compile(r"\b(surge|soar|rally|jump|beat|beats|record|高|gain|gains|upgrade|"
                        r"bullish|outperform|tops|wins|approval|breakthrough|strong|boost|"
                        r"rises?|climb|optimis|profit|growth|cut rates?)\b", re.I)
BEAR_WORDS = re.compile(r"\b(plunge|slump|crash|fall|falls|drop|drops|miss|misses|downgrade|"
                        r"bearish|underperform|warning|warns|lawsuit|probe|recall|cut[s]? guidance|"
                        r"layoff|tariff|sanction|war|conflict|fear|selloff|loss|losses|weak|slowdown|ban)\b", re.I)








STOPWORDS = set("the a an of to in on for and or with at by from is are be as has have new "
                "il lo la i gli le di a da in con su per tra fra e o un una che è ha "
                "after before says will would could after amid over into out up down "
                "us usa dopo prima oltre verso più meno come".split())


def topic_key(title):
    """Parole significative del titolo, per riconoscere notizie sullo stesso argomento."""
    words = re.findall(r"[a-zàèéìòù0-9]{4,}", title.lower())
    return {w for w in words if w not in STOPWORDS}


def is_duplicate_topic(key, kept_keys):
    for k in kept_keys:
        union = key | k
        if union and len(key & k) / len(union) >= 0.5:   # >=50% di parole in comune
            return True
    return False




def clean_nan(obj):
    """Converte ricorsivamente NaN/Infinity in None (JSON valido per il browser)."""
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, dict):
        return {k: clean_nan(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [clean_nan(v) for v in obj]
    return obj


def titles_metrics_history(righe):
    """v572 — titles per metrics_history dalle POSIZIONI vere (con_posizione:
    qta/qty e controvalore), non da `equities`: da quando le azioni vivono
    in watchlist con `qta` (non `qty`) quel perimetro e' vuoto e i titles
    uscivano {} a ogni run (175 punti, ultimo titles=0). Dedup per ticker;
    una posizione senza rs ne' mcr non entra: assenza dichiarata, non uno
    zero finto."""
    out = {}
    for r in righe or []:
        if not isinstance(r, dict):
            continue
        tk = str(r.get("ticker") or "").upper()
        if not tk or tk in out or not (r.get("qta") or r.get("qty")):
            continue
        if r.get("rs_ndx_1m") is None and r.get("risk_contrib_pct") is None:
            continue
        out[tk] = {"rs": r.get("rs_ndx_1m"), "mcr": r.get("risk_contrib_pct")}
    return out


def _macro_scores(macro):
    """Punteggi 0-100 di ogni indicatore macro, per accumularne lo storico (v224).

    Le chiavi coincidono con quelle usate dalla dashboard (`in:<key>` per gli indicatori USA,
    `mk:<key>` per i mercati, il nome nudo per i compositi), cosi' la UI li ritrova senza una
    seconda tabella di corrispondenze da tenere allineata — il tipo di registro che in questo
    progetto e' gia' costato caro (C10).
    """
    out = {}
    for k in ("fear_greed", "risk_sentiment", "credit", "systemic_risk", "corp_profit",
              "sp500_pe", "smart_money", "macroquant", "seasonality", "thermometer"):
        v = (macro.get(k) or {}).get("score")
        if isinstance(v, (int, float)):
            out[k] = round(float(v))
    for i in macro.get("indicators") or []:
        if isinstance(i.get("impact"), (int, float)):
            out["in:" + i["key"]] = round(float(i["impact"]))
    sp = macro.get("signposts") or {}
    if isinstance(sp.get("pct"), (int, float)):
        out["signposts"] = round(100 - float(sp["pct"]))
    return out


def compute_risk_metrics(rows, watch_rows=None):
    """Motore di rischio istituzionale sul pannello dei LOG-rendimenti giornalieri allineati (12M).
    v571 RISCHIO UNIFICATO con analisi_libro.misura: contributo/Sharpe/Sortino/VaR
    dal NAV a QUOTE COSTANTI NAV_t = Σ q_i·P_i,t (q_i ricavate dal controvalore
    attuale, q_i ∝ w_i/P_i,T; i livelli relativi P_i,t/P_i,T si ricostruiscono
    dai log-rendimenti del pannello), niente pesi finali ribilanciati ogni
    giorno sulla storia. Beta/correlazioni restano sul pannello log.
    Differenza residua dichiarata: fonti prezzo (qui Twelve Data primaria,
    in analisi_libro Yahoo indipendente) — coherence_check C18 sorveglia la
    divergenza del contributo libro.json vs data.json oltre 0,1pp.
    Pesi = controvalore ATTUALE mark-to-market (mai il costo storico). Calcola e annota:
    - Sharpe di portafoglio (media/covarianza dei log-return, Rf in spazio log);
    - beta vs Nasdaq 100 per titolo via regressione OLS (cov/var sui log-return), NON il
      beta 5A-mensile-vs-S&P ereditato dalle API Yahoo;
    - beta di portafoglio = Σ w_i·beta_i (pesi MTM);
    - matrice di correlazione: per ogni titolo correlazione MEDIA e MASSIMA vs il resto
      del portafoglio (per la watchlist: vs le posizioni possedute → filtro d'ingresso);
    - MCR: contributo Euler al rischio, quota % della varianza del NAV a quote
      costanti attribuibile a ogni posizione (Cov(c_i, r_NAV)/Var(r_NAV)).
    Ritorna {"sharpe", "portfolio_beta_ndx", "avg_pairwise_corr", ...} e annota le row
    in place. La BASE esce sempre col numero (denominatore non dichiarato = numero
    non interpretabile): n_nomi/nomi_inclusi/nomi_esclusi col motivo, denominatore
    (controvalore MTM dei soli inclusi; BTP, liquidita' ed esclusi fuori), finestra
    (intersezione delle date) e copertura del beta. Se il calcolo non parte ritorna
    comunque la base con le metriche a None e il motivo, mai un None muto."""
    series, weights, esclusi = {}, {}, []
    for r in rows or []:
        tk = r.get("ticker")
        rs, ds = r.get("_ret_series"), r.get("_ret_dates")
        val = r.get("value") if r.get("value") is not None else r.get("controvalore")
        try:
            val = float(val) if val is not None else None
        except (TypeError, ValueError):
            val = None
        if not (rs and ds and len(rs) == len(ds) and len(rs) >= 60):
            esclusi.append({"ticker": tk, "motivo": "serie log-rendimenti assente, "
                            "date non allineate o <60 sedute"})
        elif not val or val <= 0 or not math.isfinite(val):
            esclusi.append({"ticker": tk, "motivo": "controvalore assente o non positivo"})
        else:
            if tk in series:
                esclusi.append({"ticker": tk, "motivo": "riga duplicata: resta l'ultima"})
            series[tk] = pd.Series(rs, index=pd.to_datetime(ds))
            weights[tk] = val

    def _base(inclusi, df=None, motivo=None):
        fin = {"finestra_sedute": int(df.shape[0]) if df is not None and df.shape[0] else None,
               "finestra_da": str(df.index[0].date()) if df is not None and df.shape[0] else None,
               "finestra_a": str(df.index[-1].date()) if df is not None and df.shape[0] else None}
        base = {"denominatore": "controvalore MTM corrente delle sole posizioni incluse "
                                "(pesi normalizzati a 100% sugli inclusi); BTP, liquidita' "
                                "e nomi esclusi fuori dal denominatore; VaR/ES % su questo "
                                "comparto, conversione EUR in totals sull'azionario USD totale",
                "denominatore_valore_incluso": round(sum(weights[t] for t in inclusi), 2) if inclusi else None,
                "n_nomi": len(inclusi), "nomi_inclusi": list(inclusi),
                "n_esclusi": len(esclusi), "nomi_esclusi": list(esclusi),
                **fin,
                "finestra_definizione": "intersezione delle date dei log-rendimenti dei nomi "
                                        "inclusi, minimo 60 sedute"}
        if motivo:
            base["motivo_non_calcolato"] = motivo
        return base

    def _non_calcolato(inclusi, df, motivo):
        base = _base(inclusi, df, motivo)
        return {"sharpe": None, "sortino": None, "portfolio_beta_ndx": None,
                "avg_pairwise_corr": None, "var95_1d_pct": None, "es95_1d_pct": None,
                "var95_hist_pct": None, "es95_hist_pct": None,
                "metodo_rischio": None, "base_rischio": base,
                **{k: base[k] for k in
                   ("denominatore", "denominatore_valore_incluso", "n_nomi", "nomi_inclusi",
                    "n_esclusi", "nomi_esclusi", "finestra_sedute", "finestra_da", "finestra_a")}}

    if not series:
        return _non_calcolato([], None, "nessuna posizione con serie >=60 sedute e controvalore")
    df = pd.DataFrame(series).dropna()
    if df.shape[0] < 60 or df.shape[1] < 1:
        return _non_calcolato(list(series), df,
                              f"intersezione delle serie {df.shape[0]} sedute (<60): rischio non calcolato")
    tickers = list(df.columns)
    w = np.array([weights[t] for t in tickers], dtype=float)
    if w.sum() <= 0:
        return _non_calcolato(tickers, df, "controvalore incluso non positivo")
    w = w / w.sum()

    def _naive(ix):
        """DatetimeIndex normalizzato e senza timezone (yfinance è tz-aware, le serie interne no)."""
        ix = pd.to_datetime(ix)
        if getattr(ix, "tz", None) is not None:
            ix = ix.tz_localize(None)
        return ix.normalize()

    # --- benchmark NDX: log-rendimenti giornalieri 12 mesi per il beta di regressione ---
    ndx_ret = None
    try:
        nh = yf.Ticker("^NDX").history(period="1y", interval="1d", auto_adjust=True)["Close"].dropna()
        ndx_ret = np.log(nh / nh.shift(1)).replace([np.inf, -np.inf], np.nan).dropna()
        ndx_ret.index = _naive(ndx_ret.index)
    except Exception as e:  # noqa: BLE001
        print(f"!! NDX per beta: {e}", file=sys.stderr)

    def beta_vs_ndx(s):
        if ndx_ret is None or len(ndx_ret) < 60:
            return None
        si = s.copy()
        si.index = _naive(si.index)
        pair = pd.concat([si, ndx_ret], axis=1, join="inner").dropna()
        if pair.shape[0] < 60:
            return None
        var_b = float(pair.iloc[:, 1].var(ddof=1))
        if var_b <= 0:
            return None
        return round(float(pair.iloc[:, 0].cov(pair.iloc[:, 1])) / var_b, 2)

    # --- beta NDX per titolo del portafoglio + beta pesato MTM ---
    betas = {}
    for t in tickers:
        betas[t] = beta_vs_ndx(df[t])
    port_beta = None
    known = [(w[i], betas[t]) for i, t in enumerate(tickers) if betas[t] is not None]
    if known:
        wk = sum(x[0] for x in known)
        if wk > 0:
            port_beta = round(sum(x[0] * x[1] for x in known) / wk, 2)

    # --- correlazioni: media e massima di ogni titolo vs il RESTO del portafoglio ---
    corr = df.corr()
    avg_pairwise = None
    if len(tickers) >= 2:
        off = corr.values[np.triu_indices(len(tickers), k=1)]
        avg_pairwise = round(float(np.nanmean(off)), 2) if off.size else None
    corr_notes = {}
    for t in tickers:
        others = [o for o in tickers if o != t]
        if not others:
            continue
        vals = corr.loc[t, others]
        corr_notes[t] = {"avg_corr": round(float(vals.mean()), 2),
                         "max_corr": round(float(vals.max()), 2),
                         "max_corr_with": str(vals.idxmax())}

    # --- NAV a quote costanti (v571, stesso metodo di analisi_libro) ---
    # livelli relativi P_i,t/P_i,T dai log-rendimenti: exp(cumsum - totale).
    # h_i,t-1 = w_i · P_i,t-1/P_i,T (controvalore a meno di scala); componente
    # c_i,t = h_i,t-1·(exp(r_i,t)-1)/NAV_{t-1}; r_NAV = Σ c_i,t (semplice).
    cum = df.cumsum().values
    rel_prev = np.exp(cum - df.values - cum[-1])               # P_i,t-1/P_i,T
    h_prev = rel_prev * w
    nav_prev = h_prev.sum(axis=1)
    comp = h_prev * np.expm1(df.values) / nav_prev[:, None]
    port_ret_d = comp.sum(axis=1)                              # rendimenti NAV semplici
    port_var_d = float(np.var(port_ret_d, ddof=1)) if len(port_ret_d) > 1 else 0.0

    # --- MCR Euler: quota % della varianza del NAV attribuibile a ogni posizione ---
    mcr = {}
    if port_var_d > 0:
        cov_comp = np.array([np.cov(comp[:, i], port_ret_d, ddof=1)[0, 1]
                             for i in range(len(tickers))])
        contrib = cov_comp / port_var_d * 100                  # somma = 100%
        mcr = {t: round(float(c), 1) for t, c in zip(tickers, contrib)}

    # --- Sharpe di portafoglio sui rendimenti NAV semplici (Rf annuo semplice) ---
    port_mean_annual = float(np.mean(port_ret_d)) * TRADING_DAYS
    port_sigma = (port_var_d * TRADING_DAYS) ** 0.5
    sharpe = round((port_mean_annual - RISK_FREE_RATE) / port_sigma, 2) if port_sigma > 0 else None

    # --- Sortino: come lo Sharpe ma col solo rischio NEGATIVO (downside deviation).
    # Su un portafoglio growth lo Sharpe punisce anche i rally; il Sortino separa la
    # varianza "cattiva" (perdite sotto Rf) da quella buona. Stessa serie NAV. ---
    sortino = None
    downside = np.minimum(port_ret_d - RISK_FREE_RATE / TRADING_DAYS, 0.0)
    dd_annual = float(np.sqrt(np.mean(downside ** 2)) * (TRADING_DAYS ** 0.5))
    if dd_annual > 0:
        sortino = round((port_mean_annual - RISK_FREE_RATE) / dd_annual, 2)

    # --- VaR/ES 1 giorno al 95%: % del controvalore azionario a rischio nel 5% dei
    # giorni peggiori; l'Expected Shortfall è la perdita MEDIA quando il VaR viene
    # superato. Due stime: STORICA (percentile empirico della serie di portafoglio —
    # onesta sulle code grasse dei titoli volatili, è quella primaria) e parametrica
    # normale (media 0 per prudenza — sottostima le code by design, resta come confronto).
    # In € li converte main(). ---
    sigma_1d = port_var_d ** 0.5
    var95_1d_pct = round(1.645 * sigma_1d * 100, 2)
    es95_1d_pct = round(2.063 * sigma_1d * 100, 2)
    var95_hist_pct = es95_hist_pct = None
    if len(port_ret_d) >= 100:
        q05 = float(np.quantile(port_ret_d, 0.05))
        tail = port_ret_d[port_ret_d <= q05]
        if q05 < 0:
            var95_hist_pct = round(-q05 * 100, 2)
            if len(tail):
                es95_hist_pct = round(-float(np.mean(tail)) * 100, 2)

    # --- annota le row del portafoglio ---
    for r in rows:
        t = r["ticker"]
        if t in betas and betas[t] is not None:
            r["beta_ndx"] = betas[t]
        if t in corr_notes:
            r.update(corr_notes[t])
        if t in mcr:
            r["risk_contrib_pct"] = mcr[t]

    # --- watchlist: correlazione e beta NDX vs le posizioni POSSEDUTE (filtro d'ingresso) ---
    for r in (watch_rows or []):
        rs, ds = r.get("_ret_series"), r.get("_ret_dates")
        if not (rs and ds and len(rs) == len(ds) and len(rs) >= 60):
            continue
        s = pd.Series(rs, index=pd.to_datetime(ds))
        b = beta_vs_ndx(s)
        if b is not None:
            r["beta_ndx"] = b
        joined = pd.concat([s.rename("_wl"), df], axis=1, join="inner").dropna()
        if joined.shape[0] >= 60 and len(tickers) >= 1:
            cvals = joined.corr().loc["_wl", tickers]
            r["avg_corr"] = round(float(cvals.mean()), 2)
            r["max_corr"] = round(float(cvals.max()), 2)
            r["max_corr_with"] = str(cvals.idxmax())

    # ⚠⚠ v430 — LA FINESTRA E' PARTE DEL NUMERO. Sharpe, Sortino, VaR, ES, beta e correlazione
    # media escono TUTTI da questo `df`, cioè dall'intersezione delle serie: quante sedute siano
    # non era pubblicato da nessuna parte, mentre il blocco del drawdown nel pacchetto dichiara
    # le proprie "~125 sedute". Due misure di rischio dello stesso libro, affiancate, su finestre
    # diverse e una sola dichiarata: è la classe "denominatori non dichiarati" fra due blocchi.
    # base esplicita: chi e' dentro il denominatore, chi ne e' fuori e perche',
    # su quale finestra; il beta di portafoglio si rinormalizza sui soli beta noti,
    # quindi anche la sua copertura in peso/nomi va dichiarata, non assorbita.
    base = _base(tickers, df)
    base["beta_n_nomi"] = len(known)
    base["beta_nomi_esclusi"] = [t for t in tickers if betas.get(t) is None]
    base["beta_copertura_peso_pct"] = round(sum(x[0] for x in known) * 100, 2) if known else None
    base["corr_n_coppie"] = len(tickers) * (len(tickers) - 1) // 2
    return {"sharpe": sharpe, "sortino": sortino, "portfolio_beta_ndx": port_beta,
            "avg_pairwise_corr": avg_pairwise,
            "finestra_sedute": base["finestra_sedute"],
            "finestra_da": base["finestra_da"], "finestra_a": base["finestra_a"],
            "denominatore": base["denominatore"],
            "denominatore_valore_incluso": base["denominatore_valore_incluso"],
            "n_nomi": base["n_nomi"], "nomi_inclusi": base["nomi_inclusi"],
            "n_esclusi": base["n_esclusi"], "nomi_esclusi": base["nomi_esclusi"],
            "beta_n_nomi": base["beta_n_nomi"],
            "beta_nomi_esclusi": base["beta_nomi_esclusi"],
            "beta_copertura_peso_pct": base["beta_copertura_peso_pct"],
            "corr_n_coppie": base["corr_n_coppie"],
            "base_rischio": base,
            "var95_1d_pct": var95_1d_pct, "es95_1d_pct": es95_1d_pct,
            "var95_hist_pct": var95_hist_pct, "es95_hist_pct": es95_hist_pct,
            "metodo_rischio": "NAV quote costanti Σq_i·P_i,t; log-rendimenti intersezione "
                              "sedute; fonti Twelve Data primaria/Yahoo fallback "
                              "(analisi_libro: Yahoo indipendente, C18 >0,1pp)"}


def strip_private(rows):
    """Rimuove le chiavi interne (prefisso _) prima della serializzazione JSON."""
    for r in rows:
        for k in [k for k in list(r.keys()) if k.startswith("_")]:
            r.pop(k, None)


# ═══ SCREENER IDEE DI ROTAZIONE (v144) ═══
# Universo curato di compounder di QUALITÀ ESTERNI alla concentrazione tech/semi del fondo:
# è la "materia prima positiva" che mancava all'analisi — senza, l'LLM può solo difendere il
# libro esistente. Ogni nome è mappato al suo ETF settoriale per correlarlo alla rotazione reale.
SCREENER_UNIVERSE = {
    "LLY": "XLV", "UNH": "XLV", "ABBV": "XLV", "ISRG": "XLV", "MRK": "XLV",
    "AMGN": "IBB", "VRTX": "XBI",
    "JPM": "XLF", "V": "XLF", "MA": "XLF", "BRK-B": "XLF",
    "XOM": "XLE", "CVX": "XLE",
    "CAT": "XLI", "GE": "XLI", "HON": "XLI",
    "COST": "XLP", "WMT": "XLP",
}




def _carico_fiscale_coerente(p):
    """v582: se PMC/cambio medio fiscale Sella presenti, carico_eur deve
    approssimare qta*pmc_fiscale/cambio (PDF arrotonda cambio a 3 decimali,
    tolleranza 1%). Assenti = guardia storica invariata."""
    try:
        pf, cf = p.get("carico_pmc_fiscale"), p.get("carico_cambio_medio_fiscale")
        if pf is None and cf is None:
            return True
        atteso = float(p["carico_qta"]) * float(pf) / float(cf) / (100 if p.get("valuta") == "EUR" else 1)
        return atteso > 0 and abs(atteso - float(p["carico_eur"])) <= 0.01 * float(p["carico_eur"])
    except (TypeError, ValueError, KeyError, ZeroDivisionError):
        return False


def carico_riconciliato(p):
    """v578: carico_eur utilizzabile solo se tipo noto e qta/pmc coincidono col registro.
    Un trade successivo rende il carico stale: mai P&L fiscale silenziosamente falso."""
    try:
        return (float(p["carico_eur"]) > 0 and p.get("carico_data") and p.get("carico_fonte")
                and p.get("carico_tipo") in ("sella_contabile", "stima_bce")
                and abs(float(p["qta"]) - float(p["carico_qta"])) < 1e-6
                and abs(float(p["pmc"]) - float(p["carico_pmc"])) <= 1e-4
                and _carico_fiscale_coerente(p))
    except (TypeError, ValueError, KeyError):
        return False


def tax_est_posizioni(righe, eurusd, btp):
    """v578: imposta stimata per posizione su carico Sella riconciliato, solo plus
    (minus assenti dichiarate, nessuna compensazione aggregata). Stime/spot esclusi."""
    tax = 0.0; coperte = []
    for r, val_usd, _q in righe:
        if r.get("carico_tipo") == "sella_contabile" and carico_riconciliato({**r, "qta": r.get("qta") or _q}):
            gain = val_usd / eurusd - float(r["carico_eur"])
            if gain > 0:
                tax += TAX_STOCK * gain
            coperte.append(r.get("ticker"))
    if isinstance(btp, dict) and btp.get("carico_tipo") == "sella_contabile" and carico_riconciliato(btp):
        gain = float(btp["value"]) - float(btp["carico_eur"])
        if gain > 0:
            tax += TAX_BTP * gain
        coperte.append(btp.get("ticker"))
    return tax, coperte


def main():
    # snapshot del run PRECEDENTE (ratchet stop, carry-forward margin debt, metrics_history)
    global PREV_DATA
    prev_data = {}
    try:
        if OUT.exists():
            prev_data = json.loads(OUT.read_text())
    except Exception:  # noqa: BLE001
        prev_data = {}
    PREV_DATA = prev_data

    # v570 — memoria CBOE put/call aggiornata dalla pipeline (best-effort dichiarato):
    # prima la scriveva solo il giro manuale di analisi e restava ferma in silenzio.
    # Se la fonte tace, niente valori inventati: il check cboe_putcall_memoria dichiara lo stale.
    try:
        import cboe_putcall as _cboe_pc
        _agg_pc = _cboe_pc.aggiorna_memoria()
        print(f"   cboe put/call: +{_agg_pc['nuove']} sedute, {_agg_pc['assenti']} assenze, "
              f"{len(_agg_pc.get('riparate') or [])} riparate, "
              f"{len(_agg_pc.get('parziali') or [])} parziali residue, "
              f"{len(_agg_pc['non_lette'])} non lette, ultima seduta {_agg_pc['ultima_seduta']}")
    except Exception as e:  # noqa: BLE001
        print(f"!! cboe put/call: {e}", file=sys.stderr)

    equities = fetch_equities()
    btp = fetch_btp(next((r for r in (PREV_DATA.get("portfolio") or []) if isinstance(r, dict)
                          and str(r.get("ticker", "")).startswith("BTP")), None))    # v521
    watchlist = fetch_watchlist()
    macro = fetch_macro()
    # ═══ v307 — LE POSIZIONI DEL CEO, COME SOVRAPPOSIZIONE ═══════════════════════════════
    # Il CEO ha dato il suo estratto e ha chiesto di inserirlo. NON si resuscita
    # `holdings.json`: v274 lo cancello' di proposito perche' "un ripiego verso un file morto
    # non e' una rete di sicurezza, e' una strada che riporta indietro" — quel file portava con
    # se' 37 simboli e un universo diverso.
    # ⚠ QUI E' UNA SOVRAPPOSIZIONE: `config/posizioni.json` non contiene simboli propri, dice
    # solo quante quote e a che prezzo medio per titoli che la watchlist GIA' segue. Una
    # posizione su un titolo non seguito viene IGNORATA e il fatto stampato: senza prezzo non
    # se ne puo' dire niente, e inventarlo sarebbe peggio che ometterlo.
    # ⚠⚠ NIENTE TOTALI IN EURO. Il progetto ha gia' pagato `eur_value` con un break di
    # definizione, e il gate valuta esiste per quello. Qui si pubblicano il controvalore nella
    # valuta NATIVA e il guadagno in PERCENTUALE, che e' invariante al cambio: cosi' non c'e'
    # nessun importo in euro da tenere allineato.
    # ⚠ STA QUI E NON PIU' SU, e la prima stesura era sbagliata: l'avevo messo dove `watchlist`
    # non esiste ancora, quindi sarebbe fallito dentro il `try` senza dire niente. Un blocco che
    # non gira e non protesta e' la classe di difetto peggiore.
    try:
        pos_file = ROOT / "config" / "posizioni.json"
        if pos_file.exists():
            pos_raw = json.loads(pos_file.read_text())
            per_tk = {}
            for p in (pos_raw.get("posizioni") or []):
                tk = str(p.get("ticker") or "").strip().upper()
                if tk and p.get("qta") and p.get("pmc"):
                    per_tk[tk] = p
            attaccate = 0
            senza_prezzo = []
            for r in watchlist:
                p = per_tk.pop(str(r.get("ticker") or "").upper(), None)
                if not p:
                    continue
                r["qta"] = p["qta"]
                r["pmc"] = float(p["pmc"])   # v549: piena precisione dell'estratto, niente arrotondamento
                # v577: carico fiscale EUR reale (fotografia Sella/LIBRO.md) quando noto;
                # assente per ANT/CRWV/MRVL/MSTR finche' le tranche non sono documentate.
                if p.get("cluster"):
                    r["cluster"] = p["cluster"]
                if carico_riconciliato(p):
                    r["carico_eur"] = float(p["carico_eur"])
                    r["carico_fonte"] = p.get("carico_fonte")
                    r["carico_tipo"] = p.get("carico_tipo")
                    r["carico_data"] = p.get("carico_data")
                    r["carico_qta"] = p.get("carico_qta")
                    r["carico_pmc"] = p.get("carico_pmc")
                    r["carico_pmc_fiscale"] = p.get("carico_pmc_fiscale")
                    r["carico_cambio_medio_fiscale"] = p.get("carico_cambio_medio_fiscale")
                elif p.get("carico_eur") is not None:
                    r["carico_stale"] = True
                prezzo = r.get("price")
                if not prezzo:
                    # seguita ma non quotabile: quasi sempre un simbolo inesistente (refuso)
                    senza_prezzo.append(str(r.get("ticker") or ""))
                    continue
                r["controvalore"] = round(float(prezzo) * float(p["qta"]), 2)
                r["gain_pct_pos"] = round((float(prezzo) / float(p["pmc"]) - 1) * 100, 2)
                attaccate += 1
            # ⚠ il BTP non e' nella watchlist (ha la sua funzione, fetch_btp): si aggancia li'
            btp_pos = per_tk.pop("BTP-V28", None)
            if btp_pos and isinstance(btp, dict):
                btp["qta"] = btp_pos["qta"]
                btp["pmc"] = float(btp_pos["pmc"])   # v549: come sopra
                if carico_riconciliato(btp_pos):
                    btp["carico_eur"] = float(btp_pos["carico_eur"])
                    btp["carico_fonte"] = btp_pos.get("carico_fonte")
                    btp["carico_tipo"] = btp_pos.get("carico_tipo")
                    btp["carico_data"] = btp_pos.get("carico_data")
                    btp["carico_qta"] = btp_pos.get("carico_qta")
                    btp["carico_pmc"] = btp_pos.get("carico_pmc")
                    btp["carico_pmc_fiscale"] = btp_pos.get("carico_pmc_fiscale")
                    btp["carico_cambio_medio_fiscale"] = btp_pos.get("carico_cambio_medio_fiscale")
                elif btp_pos.get("carico_eur") is not None:
                    btp["carico_stale"] = True
                if btp.get("carico_tipo") == "sella_contabile" and btp.get("carico_eur") is not None and btp.get("value") is not None:
                    btp["gain_fiscale_eur"] = round(float(btp["value"]) - float(btp["carico_eur"]), 2)
                pz = btp.get("price") or btp.get("prezzo")
                if pz:
                    btp["gain_pct_pos"] = round((float(pz) / float(btp_pos["pmc"]) - 1) * 100, 2)
                attaccate += 1
            orfane = sorted(per_tk.keys())
            _carico_stale = sorted({str(r.get("ticker")) for r in watchlist + ([btp] if isinstance(btp, dict) else []) if isinstance(r, dict) and r.get("carico_stale")})
            macro["posizioni"] = {
                "quante": attaccate,
                "aggiornato": pos_raw.get("aggiornato"),
                "fonte": pos_raw.get("_fonte"),
                "non_seguite": orfane,
                "carico_stale": _carico_stale,
                # ⚠ v350 — seguite ma senza prezzo: il caso del simbolo inesistente. Vanno
                # dichiarate a valle o la posizione sparisce senza che nulla protesti.
                "senza_prezzo": sorted(senza_prezzo),
            }
            print(f"   posizioni: {attaccate} attaccate"
                  + (f", {len(orfane)} su titoli NON seguiti (ignorate): {orfane}" if orfane else "")
                  + (f", {len(senza_prezzo)} SEGUITE MA SENZA PREZZO (simbolo inesistente?): "
                     f"{sorted(senza_prezzo)}" if senza_prezzo else ""))
    except Exception as e:  # noqa: BLE001
        print(f"!! posizioni: {e}", file=sys.stderr)

    # v497 — CDS a 5 anni da ICE: dopo le posizioni, perche' le righe sono tutte qui (posizioni e
    # sorvegliati), e prima del riepilogo dei rischi. Il BTP sta nella sua funzione: entra a parte.
    try:
        # v501 — QQQ con le sue date, per il lato azionario della divergenza: lo stesso strumento del canale
        #   'mercato' delle sensibilita' (canali_macro), gia' scaricato dal giro dei titoli
        _qqq = None
        try:
            _m = (canali_macro() or {}).get("mercato")
            if _m and _m[2] is not None and len(_m[2]):
                _qqq = {d.strftime("%Y-%m-%d"): float(v) for d, v in _m[2].items() if v == v}
        except Exception as e:  # noqa: BLE001
            print(f"!! CDS: serie di QQQ per il lato azionario non disponibile ({e})", file=sys.stderr)
        macro["cds"] = aggiorna_cds(watchlist + ([btp] if isinstance(btp, dict) else []), macro, mercato=_qqq,
                                    percorso_sessione=CDS_SESSIONE)
        _c = macro["cds"]
        print(f"   CDS (ICE): {'letto' if _c['letto'] else 'NON letto — ' + str(_c.get('errore'))} · giorno "
              f"{_c.get('data')} · {len(_c.get('quotati') or [])} quotati, {len(_c.get('assenti') or [])} senza CDS"
              + (f", NON CLASSIFICATI: {_c['non_classificati']}" if _c.get("non_classificati") else "")
              + f" · date {', '.join(f'{_d}: {_k}' for _d, _k in (_c.get('date') or {}).items()) or 'n.d.'}"
              + f" · storico {_c['storia']['giorni']} giorni"
              + (f", a meta': {', '.join(_c['storia']['parziali'])}" if _c['storia'].get('parziali') else "")
              + (f" · unione: {_c['unione']}" if _c.get("unione") else ""))
    except Exception as e:  # noqa: BLE001
        print(f"!! CDS: {e}", file=sys.stderr)

    # v506 — le posizioni corte aperte (FINRA): dopo le posizioni e PRIMA di strip_private, perche' il titolo negli
    #   stessi giorni dei regolamenti si misura sui suoi rendimenti datati (_ret_series). Se FINRA non risponde vale la
    #   misura del run precedente, dichiarata.
    try:
        _prec_si = {r.get("ticker"): r.get("short_interest") for r in (prev_data.get("watchlist") or [])
                    if isinstance(r, dict) and r.get("short_interest")}
        macro["short_interest"] = aggiorna_short(watchlist, _prec_si)
        _si = macro["short_interest"]
        print(f"   short interest (FINRA): {'letto' if _si['letto'] else 'NON letto — ' + str(_si.get('errore'))} · "
              f"regolamento {_si.get('regolamento')} · {len(_si.get('misurati') or [])} misurati"
              + (f", senza dati: {_si['senza_dati']}" if _si.get("senza_dati") else "")
              + f" · calendario {_si['calendario']}")
    except Exception as e:  # noqa: BLE001
        print(f"!! short interest: {e}", file=sys.stderr)

    # MACRO SHOCK ALERT v125: incrocia futures Nasdaq (macro) e KOSPI live (watchlist) → flag panico
    shock = compute_shock_alert(macro, watchlist)
    if shock:
        macro["shock_alert"] = shock
        print(f"!! [MACRO SHOCK ALERT] {shock['worst_chg']}% — {[s['src'] for s in shock['sources']]}", file=sys.stderr)

    # Metriche di rischio (Sharpe, beta NDX, correlazioni, MCR) PRIMA di rimuovere le serie interne
    # ⚠ v355 — il portafoglio ai fini del rischio e' CHI HA UNA POSIZIONE, non chi sta
    # nell'array PORTFOLIO: dopo la migrazione delle azioni in watchlist quell'array ha il solo
    # BTP, e il motore restituiva None (tutti i campi di rischio a null in data.json).
    con_posizione = [r for r in (equities + watchlist)
                     if (r.get("qta") or r.get("qty")) and (r.get("value") or r.get("controvalore"))]
    senza_posizione = [r for r in watchlist if r not in con_posizione]
    print(f"   rischio di portafoglio: {len(con_posizione)} posizioni nel calcolo, "
          f"{len(senza_posizione)} titoli seguiti fuori", file=sys.stderr)
    risk = compute_risk_metrics(con_posizione, senza_posizione) or {}
    portfolio_sharpe = risk.get("sharpe")
    strip_private(equities)
    strip_private(watchlist)

    # v551: stop ratchet rimosso; ATR/supporti restano misure descrittive.


    # EUR/USD mai muto: il fallback 1.08 resta solo dichiarato (macro + alert qualita')
    _fx = leggi_eurusd()
    eurusd = _fx["valore"]
    macro["eurusd"] = round(eurusd, 4)
    macro["eurusd_fonte"] = _fx["eurusd_fonte"]
    macro["eurusd_fallback"] = _fx["eurusd_fallback"]
    macro["eurusd_errore"] = _fx["eurusd_errore"]
    macro["eurusd_data"] = _fx["eurusd_data"]
    macro["eurusd_source_timestamp"] = _fx["eurusd_source_timestamp"]
    macro["eurusd_letto_il"] = _fx["eurusd_letto_il"]
    if _fx["eurusd_fallback"]:
        print(f"!! EUR/USD fallback {eurusd}: {_fx['eurusd_errore']} — conversioni EUR condizionali",
              file=sys.stderr)

    # ═══ v549 — I TOTALI SUL PERIMETRO VERO ═════════════════════════════════════════════
    # `equities` e' vuoto da quando le azioni vivono in watchlist con qta/pmc/controvalore
    # (sovrapposizione v307): usd_value/usd_cost/allocation sommati su `equities` pubblicavano
    # zero e il solo BTP, e i VaR/ES in euro restavano None pur avendo la percentuale.
    # Controvalore in valuta NATIVA (controvalore della sovrapposizione, o value/prezzo x
    # quantita'), conversione in euro una volta sola; BTP nominale x PMC /100 (v307).
    # Deduplicate per ticker, come posizioniDelLibro() lato pagina: una derivazione sola
    # per superficie, stessa definizione.
    _pos_usd, _visti = [], set()
    for r in list(equities) + list(watchlist):
        tk = str(r.get("ticker") or "").upper()
        q = r.get("qta") or r.get("qty")
        if not q or r.get("currency") != "USD" or not tk or tk in _visti:
            continue
        val = r.get("controvalore")
        if val is None:
            val = r.get("value")
        if val is None and r.get("price"):
            val = float(r["price"]) * float(q)
        if val is None:
            continue
        _visti.add(tk)
        _pos_usd.append((r, float(val), float(q)))
    usd_value = sum(v for _r, v, _q in _pos_usd)
    usd_cost = sum(float(r.get("pmc") or 0) * q for r, _v, q in _pos_usd)
    _btp_qta = float(btp.get("qta") or BTP["nominal"])
    _btp_pmc = float(btp.get("pmc") or BTP["pmc"])
    total_eur = usd_value / eurusd + btp["value"]
    _btp_carico = float(btp["carico_eur"]) if btp.get("carico_tipo") == "sella_contabile" and btp.get("carico_eur") is not None else _btp_qta * _btp_pmc / 100
    cost_eur = usd_cost / eurusd + _btp_carico

    # v578: stima tasse per posizione su carico fiscale riconciliato (no compensazione)
    tax, _tax_coperte = tax_est_posizioni(_pos_usd, eurusd, btp)
    eur_gain = total_eur - cost_eur

    # asset allocation dettagliata (valore in EUR per posizione, con settore)
    allocation = [{"ticker": r["ticker"], "name": r.get("name"),
                   "value_eur": round(v / eurusd, 2),
                   "sector": r.get("sector") or "Altro"} for r, v, _q in _pos_usd]
    allocation.append({"ticker": btp["ticker"], "name": btp["name"],
                       "value_eur": round(btp["value"], 2), "sector": "Obbligazioni"})
    allocation.sort(key=lambda x: x["value_eur"], reverse=True)

    # opzioni: solo azioni/ETF USA (no indici PTS, no cripto/futures con '-','=','^')
    opt_syms = [r["ticker"] for r in equities
                if r.get("currency") == "USD" and not re.search(r"[\^=]|-", r["ticker"])]
    opt_syms += [r["ticker"] for r in watchlist
                 if r.get("currency") == "USD" and not re.search(r"[\^=]|-", r["ticker"])]
    options = fetch_options_chain(sorted(set(opt_syms)))

    # storico metriche (1 punto per giorno): Sharpe e performance per i mini-trend in dashboard
    # + CINEMATICA v113: RS vs NDX e MCR per titolo, VIX e term structure — servono al blocco
    # "DELTA" del prompt (velocità dei segnali vs 7/30 giorni fa, non solo la fotografia).
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    prev_hist = prev_data.get("metrics_history") or []
    point = {
        "date": today,
        "sharpe": portfolio_sharpe,
        # v279 — stessa protezione del blocco totals: costo nullo → il rendimento non esiste
        "gain_pct": round((total_eur / cost_eur - 1) * 100, 2) if cost_eur else None,
        "eur_value": round(total_eur, 2),
        "vix": (macro.get("vix") or {}).get("value"),
        "vix_term": (macro.get("smart_money") or {}).get("vix_term_ratio"),
        # v572: con_posizione/qta (13 posizioni), non equities/qty (vuoto)
        "titles": titles_metrics_history(con_posizione),
        # v224 — STORICO DEGLI INDICATORI MACRO. La dashboard mostra ogni indicatore come una
        # tessera con la sua linea nel tempo, ma per la maggior parte (CPI, PCE, NFP, UMich,
        # i mercati, i compositi) data.json porta SOLO il valore di oggi: una linea da un punto
        # non si disegna, e fingerla sarebbe peggio che non averla. Da qui in avanti il punteggio
        # di ogni indicatore viene salvato giorno per giorno insieme al resto: appena ci sono due
        # rilevazioni la linea compare da sola, senza toccare la UI.
        "macro_scores": _macro_scores(macro),
    }
    # ═══ v398 — LE NOTIZIE DEI TITOLI CHE IL CEO POSSIEDE ═════════════════════════════════
    # Solo le POSIZIONI, non tutta la watchlist: e' li' che il collegamento col fattore ha un
    # senso, ed e' il motivo per cui questo blocco esiste (l'LLM cerca sul titolo, non sul
    # libro). Sui titoli soltanto seguiti il pacchetto continua a dire che le notizie sono
    # compito di chi legge, come ha sempre fatto.
    # ⚠ STA IN FONDO AL RUN, DOPO I PREZZI, ed e' deliberato: Yahoo assegna una quota per IP e
    # se la esaurisce questo blocco, a rimetterci sarebbero i prezzi — che sono il dato per cui
    # la pipeline esiste. Un blocco accessorio non deve poter danneggiare quello portante.
    news_tit = {"per_titolo": {}, "senza_notizie": [], "non_letti": [], "fonte": None}
    try:
        _tk_pos = sorted({str(r.get("ticker") or "").upper() for r in watchlist
                          if r.get("qta") and str(r.get("ticker") or "").upper()})
        if _tk_pos:
            news_tit = news_titoli(_tk_pos)
            # ⚠ si appende a `macro` con un nome interno perche' validate_macro riceve SOLO
            # quello: una fonte che il gate non puo' vedere e' una fonte non sorvegliata, ed e'
            # la condizione in cui le news macro sono morte per un anno.
            macro["_news_titoli"] = news_tit
    except Exception as e:  # noqa: BLE001
        print(f"!! news per titolo: {e}", file=sys.stderr)

    _predictions = fetch_predictions()
    _ora_run = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    # v579: attese DICHIARATE, stesso perimetro USD di validate_macro
    # (fetch_symbol.riserva_possibile): senza questa dichiarazione un
    # Twelve a zero righe con Yahoo totale non puo' uscire ok dal solo
    # risparmio gate quota; attese=0 dichiarato+coerente e' l'unica scusa.
    _simboli_usd = sum(1 for r in list(watchlist) + list(equities)
                       if str(r.get("currency") or "USD") == "USD"
                       and not re.search(r"[\^=]|\-", str(r.get("ticker") or "")))
    _chiamate_attese = max(_simboli_usd - min(max(_TD_RISPARMIATE[0], 0),
                                              _simboli_usd), 0)
    macro["fonti_operative"] = {
        "twelvedata_configurata": bool(os.environ.get("TWELVE_DATA_API_KEY")),
        "twelvedata_chiamate": _TD_CALLS[0], "twelvedata_successi": _TD_OK[0],
        "twelvedata_fallimenti": _TD_FAIL[0],
        "twelvedata_risparmiate_gate_quota": _TD_RISPARMIATE[0],
        "twelvedata_risparmiate_gate_intraday": _TD_RISPARMIATE[0],
        "twelvedata_simboli_usd": _simboli_usd,
        "twelvedata_chiamate_attese": _chiamate_attese,
        "twelvedata_nota_quota": ("v572: chiamata risparmiata quando PREV_DATA ha gia' la "
                                  "chiusura dell'ultima seduta completa (intraday, pre/post, "
                                  "weekend); copertura sulle chiamate attese, risparmio qui"),
        "tiingo_configurata": bool(os.environ.get("TIINGO_API_KEY")),
        "tiingo_chiamate": _TIINGO_CALLS[0], "tiingo_successi": _TIINGO_OK[0],
        "tiingo_fallimenti": _TIINGO_FAIL[0],
        "nota": "primaria solo se righe price_src twelvedata/tiingo > 0; altrimenti Yahoo effettiva/fallback dichiarato",
    }
    macro["blocchi_freschezza"] = {
        "options": {"presente": bool(options), "conteggio": len(options or {}), "letto_il": _ora_run},
        "predictions": {"presente": bool(_predictions), "conteggio": len(_predictions or []), "letto_il": _ora_run},
        "futures": {"presente": bool(macro.get("futures")), "conteggio": len(macro.get("futures") or {}), "letto_il": _ora_run},
        "fonti": "memoria/FONTI.md (registro v553: licenza, ritardo, stato)",
    }
    metrics_history = [p for p in prev_hist if p.get("date") != today]
    metrics_history.append(point)
    metrics_history = metrics_history[-180:]   # ~6 mesi di storico giornaliero

    try:
        _ps = json.loads((ROOT / "config" / "portfolio_state.json").read_text(encoding="utf-8"))
        _portfolio_state = {"cash": _ps.get("cash"), "btp": _ps.get("btp")}
    except Exception:
        _portfolio_state = None
    _cash_eur = ((_portfolio_state or {}).get("cash") or {}).get("v")
    # v574 — termometro volatilita/tail NDX (ciclo2): pesi statici config/termometro.json,
    # fonti EOD gratuite CBOE+Yahoo, best-effort dichiarato come cboe_putcall: se una
    # fonte tace il blocco dichiara l'errore, mai probabilita' inventate o stantie spacciate.
    try:
        import termometro_vol as _term
        _termometro = _term.blocco_termometro()
        print(f"   termometro vol: asof {_termometro['asof']} P(RV5>30%)={_termometro['p_rv5']['p']:.1%} "
              f"P(RV20>30%)={_termometro['p_rv20']['p']:.1%} P(MaxDD5<=-4%)={_termometro['p_dd5']['p']:.1%}")
    except Exception as e:  # noqa: BLE001
        _termometro = {"errore": str(e), "nota": "termometro non calcolato in questo run: fonte EOD non letta, nessuna probabilita' pubblicata"}
        print(f"!! termometro vol: {e}", file=sys.stderr)

    data = {
        "termometro": _termometro,
        "portfolio_state": _portfolio_state,
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "eurusd": round(eurusd, 4),
        "eurusd_fonte": _fx["eurusd_fonte"],
        "eurusd_fallback": _fx["eurusd_fallback"],
        "eurusd_data": _fx["eurusd_data"],
        "eurusd_source_timestamp": _fx["eurusd_source_timestamp"],
        "eurusd_letto_il": _fx["eurusd_letto_il"],
        "totals": {
            "usd_value": round(usd_value, 2),
            "usd_gain": round(usd_value - usd_cost, 2),
            # ⚠ v279 — DIVISIONE PER ZERO SU PORTAFOGLIO VUOTO. Da v272 la pipeline non
            # calcola piu' posizioni (il CEO ha chiuso il portafoglio in v256), quindi
            # `usd_cost` e `cost_eur` valgono ZERO e queste due righe facevano morire il run
            # con ZeroDivisionError. Sarebbe morto il primo cron dopo la push — la stessa
            # famiglia del KeyError che fermo' la pipeline per un giorno.
            # ⚠ Nessun gate l'ha presa: nessuno ESEGUE la pipeline (serve la rete). L'ho
            # trovata solo lanciandola a mano prima di lasciarla andare in produzione.
            # Un rendimento percentuale su un costo nullo non e' zero: NON ESISTE, e si scrive
            # None — che la pagina disegna come trattino invece che come "0,00%".
            "usd_gain_pct": round((usd_value / usd_cost - 1) * 100, 2) if usd_cost else None,
            "eur_value": round(total_eur, 2),
            "denominatori": {
                "azionario_eur": round(usd_value / eurusd, 2),
                "btp_eur": round(btp["value"], 2),
                "liquidita_eur": _cash_eur,
                "patrimonio_eur": round(total_eur + _cash_eur, 2) if isinstance(_cash_eur, (int, float)) else None,
                "definizione": "patrimonio = azionario + BTP a mercato + liquidita' dichiarata; eur_value = azionario+BTP (cash esclusa)",
            },
            "eur_gain": round(eur_gain, 2),
            "eur_gain_pct": round((total_eur / cost_eur - 1) * 100, 2) if cost_eur else None,
            "tax_est": round(tax, 2),
            "tax_est_copertura": _tax_coperte,
            "tax_est_nota": "per posizione su carico Sella riconciliato, solo plus; stime BCE/spot escluse; eur_gain resta a costo spot (perimetro misto, non fiscale)",
            "eur_gain_net": round(eur_gain - tax, 2),
            "portfolio_sharpe_ratio": portfolio_sharpe,
            # Sortino = Sharpe con la sola downside deviation (rischio "vero")
            "portfolio_sortino_ratio": risk.get("sortino"),
            "risk_free_rate": RISK_FREE_RATE,
            # beta di portafoglio da regressione log-return vs ^NDX, pesi mark-to-market
            "portfolio_beta_ndx": risk.get("portfolio_beta_ndx"),
            # freschezza/provenienza rischio: compute_risk_metrics calcola la finestra (v430)
            # ma main non la copiava: finestraRischio() in app.js dichiarava sempre "non nota"
            "finestra_sedute": risk.get("finestra_sedute"),
            "finestra_da": risk.get("finestra_da"), "finestra_a": risk.get("finestra_a"),
            "metodo_rischio": risk.get("metodo_rischio"),
            # base del rischio pubblicata col numero: denominatore, n nomi,
            # esclusi col motivo, finestra, copertura beta (compute_risk_metrics)
            "base_rischio": risk.get("base_rischio"),
            "rischio_n_nomi": risk.get("n_nomi"),
            "rischio_nomi_esclusi": risk.get("nomi_esclusi"),
            "rischio_denominatore": risk.get("denominatore"),
            # correlazione media tra le coppie di posizioni (diversificazione interna)
            "avg_pairwise_corr": risk.get("avg_pairwise_corr"),
            # VaR/ES parametrici 1g 95% sul comparto azionario (il BTP non ha serie):
            # % del controvalore azionario + conversione in € ai pesi MTM correnti
            "var95_1d_pct": risk.get("var95_1d_pct"),
            "es95_1d_pct": risk.get("es95_1d_pct"),
            "var95_1d_eur": round(usd_value / eurusd * risk["var95_1d_pct"] / 100) if (risk.get("var95_1d_pct") and usd_value) else None,
            "es95_1d_eur": round(usd_value / eurusd * risk["es95_1d_pct"] / 100) if (risk.get("es95_1d_pct") and usd_value) else None,
            # variante STORICA (percentili empirici — primaria: onesta sulle code grasse)
            "var95_hist_pct": risk.get("var95_hist_pct"),
            "es95_hist_pct": risk.get("es95_hist_pct"),
            "var95_hist_eur": round(usd_value / eurusd * risk["var95_hist_pct"] / 100) if (risk.get("var95_hist_pct") and usd_value) else None,
            "es95_hist_eur": round(usd_value / eurusd * risk["es95_hist_pct"] / 100) if (risk.get("es95_hist_pct") and usd_value) else None,
        },
        "portfolio": equities + [btp],
        "watchlist": watchlist,
        "allocation": allocation,
        "history": fetch_portfolio_history(btp["value"]),
        "macro": macro,
        "broker": BROKER,
        # ═══ v269 — QUATTRO BLOCCHI CHE NESSUNO LEGGEVA PIU' ═══════════════════════════
        # Il CEO ha chiesto di alleggerire la pipeline. Misurato su data.json (1,33 MB, che
        # gzippato fa 168 KB e il browser scarica a ogni apertura):
        #   top_etfs  121.518 caratteri (9,1%)   news  28.983 (2,2%)
        #   screener    1.677                    top_caps  861
        # In assets/app.js i riferimenti VERI a questi blocchi sono ZERO: quelli che restavano
        # erano commenti ed etichette rimasti dopo v256, quando il CEO ha chiuso portafoglio,
        # watchlist e news. Nessun gate li legge — verificato su test_app, redteam,
        # coherence_check, audit_data, test_update_data e fx_check.
        # ⚠ IL RISPARMIO VERO NON E' IL PESO, E' IL TEMPO. build_feeds() metteva insieme una
        # VENTINA di feed fissi PIU' uno per ogni titolo in portafoglio e watchlist: circa 57
        # richieste RSS a ogni run, per riempire un blocco che nessuno apriva.
        # `predictions` RESTA: e' Polymarket, e le sue righe finiscono davvero nel pacchetto
        # macro (buildPrompt legge DATA.predictions per le probabilita' sulla Fed).
        "news_titoli": news_tit,
        "predictions": _predictions,
        "options": options,
        "metrics_history": metrics_history,
        "sanity_filtered": SANITY_FILTERED,   # anomalie API scartate dal sanity check in questo run
        # DATA ASSERTIONS: esito della validazione age+threshold sul macro (per UI e gate CI)
        "data_quality": validate_macro(macro, righe=watchlist + equities),
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    # NaN/Infinity non sono JSON validi per il browser → li converto in null prima di scrivere
    OUT.write_text(json.dumps(clean_nan(data), ensure_ascii=False, indent=1))
    # ⚠ IL RIASSUNTO VA IN FONDO, dove il log del CI lo mostra senza scorrere, e va stampato
    #   ANCHE quando il run è riuscito: un run che scrive data.json dopo 200 rifiuti di Yahoo
    #   è riuscito a metà, e prima non c'era modo di saperlo.
    if _RUMORE_YF.righe:
        print(f"⚠ yfinance ha protestato {len(_RUMORE_YF.righe)} volte in questo run:")
        for _r in _RUMORE_YF.riassunto():
            print(f"   causa: {_r}")
    print(f"OK -> {OUT} ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
