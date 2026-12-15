#!/usr/bin/env python3
"""Misure senior-analyst sul libro: solo fatti, misure e assenze dichiarate.

Modulo puro e offline (solo stdlib). Legge, senza modificarli:

- ``data/data.json``               snapshot pipeline (prezzi, analisti, credito,
                                   CDS, short interest, opzioni)
- ``config/posizioni.json``        quantita' e prezzo medio di carico (pmc)
- ``config/portfolio_state.json``  liquidita' dichiarata (``cash.v``)
- ``config/senior_analyst.json``   OPZIONALE: puo' non esistere. Se assente,
                                   ogni campo che ne dipende resta ``None``
                                   e l'assenza e' dichiarata, mai riempita.

Schema atteso (tutto opzionale) di ``config/senior_analyst.json``::

    {
      "guidance":     {"MU": {"periodo": "...", "ricavi_min": ..., ...}},
      "scenari":      {"MU": [{"nome": "...", "probabilita": 0.5,
                                "rendimento_pct": 10.0}, ...]},
      "debito_extra": {"MU": {"scadenze": ..., "covenant": ...}},
      "insider":      {"MU": ...},
      "flussi_etf":   {"MU": ...}
    }

In alternativa le stesse sezioni possono stare sotto ``titoli.<TICKER>.<sezione>``
oppure in ``titoli`` come lista di voci ``{"ticker": ..., "<sezione>": ...}``
(schema reale v554: ``scenari`` e' un dict bear/base/bull con
``probabilita``/``rendimento_pct`` null finche' non assegnati esplicitamente).

Regole del modulo:
- nessuna etichetta di giudizio su nessun nome (ANT inclusa): solo fatti e
  misure; il target degli analisti e' riportato come opinione di terzi;
- nessuna soglia imposta: gli alert materiali sono definiti come cambio di
  un fatto rispetto alla rilevazione precedente, non come livello;
- nessun numero inventato: dato assente -> ``None`` + assenza dichiarata;
- denominatori sempre espliciti: patrimonio = azionario + BTP + liquidita'
  dichiarata; azionario = sole posizioni azionarie valorizzate.

Uso CLI: ``python3 scripts/senior_analyst.py [--radice PATH]``
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

RADICE_DEFAULT = Path(__file__).resolve().parent.parent

UNITA_CAPITALE_EUR = (1000.0, 2500.0, 5000.0)
ALIQUOTA_ILLUSTRATIVA = 0.26  # stima illustrativa dichiarata, non consulenza fiscale

# Schema del guidance bridge: sempre presente, campi None se non forniti.
CAMPI_GUIDANCE_BRIDGE = (
    "periodo",
    "data_pubblicazione",
    "fonte",
    "valuta",
    "ricavi_min",
    "ricavi_max",
    "ricavi_mid",
    "ricavi_consenso",
    "eps_min",
    "eps_max",
    "eps_mid",
    "eps_consenso",
    "margine_operativo_pct",
    "capex",
    "note",
)

# Definizioni di alert materiale: materialita' = cambio del fatto rispetto
# alla rilevazione precedente. Nessuna soglia di livello imposta.
ALERT_MATERIALI = [
    {
        "categoria": "guidance",
        "evento": "pubblicazione o modifica della guidance societaria "
        "(ricavi, EPS, margine, capex) o ritiro della guidance",
        "campi_da_confrontare": list(CAMPI_GUIDANCE_BRIDGE),
        "nota": "materialita' = cambio del fatto; nessuna soglia imposta",
    },
    {
        "categoria": "revisioni_analisti",
        "evento": "cambio delle stime di consenso (EPS ora vs 7g/90g fa), "
        "del conteggio revisioni su/giu' 30g o del target mediana",
        "campi_da_confrontare": [
            "revisione_7g_pct",
            "revisione_90g_pct",
            "su_30g",
            "giu_30g",
            "target_mediana",
        ],
        "nota": "opinione di terzi; materialita' = cambio del fatto; "
        "nessuna soglia imposta",
    },
    {
        "categoria": "debito_cds",
        "evento": "nuovo deposito con debito corrente/lungo, oneri o copertura "
        "diversi dalla rilevazione precedente; emissione/rimborsi; "
        "CDS quotato che cambia o che compare/scompare",
        "campi_da_confrontare": [
            "debito_corrente",
            "debito_lungo",
            "oneri_ttm",
            "copertura",
            "conto_al",
            "cds_pb",
            "scadenze",
            "covenant",
            "fcf_ttm",
        ],
        "nota": "materialita' = cambio del fatto; nessuna soglia imposta",
    },
    {
        "categoria": "kpi_tesi",
        "evento": "pubblicazione di un KPI della tesi del nome con valore "
        "diverso dalla rilevazione precedente, o cambio della definizione "
        "del KPI",
        "campi_da_confrontare": ["kpi", "valore", "periodo", "fonte"],
        "nota": "KPI da definire per nome in config/senior_analyst.json; "
        "materialita' = cambio del fatto; nessuna soglia imposta",
    },
    {
        "categoria": "macro",
        "evento": "rilascio o revisione di un dato macro (tassi, inflazione, "
        "occupazione, PIL) o decisione di banca centrale diversa dal "
        "fatto precedentemente rilevato",
        "campi_da_confrontare": ["indicatore", "valore", "periodo", "revisione"],
        "nota": "materialita' = cambio del fatto; nessuna soglia imposta",
    },
]


# --------------------------------------------------------------------------
# Helper puri
# --------------------------------------------------------------------------

def _num(valore):
    """float se numero finito (bool escluso), altrimenti None."""
    if isinstance(valore, bool) or not isinstance(valore, (int, float)):
        return None
    valore = float(valore)
    return valore if math.isfinite(valore) else None


def _dict(valore):
    return valore if isinstance(valore, dict) else {}


def _pct(parte, tutto):
    if parte is None or tutto in (None, 0):
        return None
    return parte / tutto * 100.0


def _is_btp(ticker):
    return isinstance(ticker, str) and ticker.upper().startswith("BTP")


def carica_json(percorso):
    """(oggetto, presente). File assente o illeggibile -> (None, False)."""
    try:
        return json.loads(Path(percorso).read_text(encoding="utf-8")), True
    except (OSError, ValueError):
        return None, False


def carica_input(radice=RADICE_DEFAULT):
    """Legge i quattro input; dichiara le assenze, non solleva per file mancanti."""
    radice = Path(radice)
    data, ok_data = carica_json(radice / "data" / "data.json")
    senior, ok_senior = carica_json(radice / "config" / "senior_analyst.json")
    posizioni, ok_pos = carica_json(radice / "config" / "posizioni.json")
    stato, ok_stato = carica_json(radice / "config" / "portfolio_state.json")
    assenze = []
    if not ok_data:
        assenze.append("data/data.json assente o illeggibile")
    if not ok_senior:
        assenze.append(
            "config/senior_analyst.json assente: guidance, scenari, "
            "scadenze/covenant, insider e flussi ETF restano null dichiarati"
        )
    if not ok_pos:
        assenze.append("config/posizioni.json assente o illeggibile")
    if not ok_stato:
        assenze.append("config/portfolio_state.json assente o illeggibile")
    return {
        "radice": str(radice),
        "data": _dict(data),
        "config_senior": senior if isinstance(senior, dict) else None,
        "posizioni_cfg": _dict(posizioni),
        "portfolio_state": _dict(stato),
        "assenze": assenze,
    }


def _config_sezione(config, sezione, ticker):
    """config[sezione][ticker], config['titoli'][ticker][sezione] oppure
    voce {"ticker": ticker, sezione: ...} nella lista config['titoli']."""
    if not isinstance(config, dict):
        return None
    diretto = _dict(config.get(sezione)).get(ticker)
    if diretto is not None:
        return diretto
    titoli = config.get("titoli")
    if isinstance(titoli, dict):
        return _dict(titoli.get(ticker)).get(sezione)
    if isinstance(titoli, list):
        for voce in titoli:
            if isinstance(voce, dict) and voce.get("ticker") == ticker:
                return voce.get(sezione)
    return None


def _entry_per_ticker(data):
    """Voce snapshot per ticker: watchlist sopra portfolio (BTP solo li')."""
    voci = {}
    for lista in ("portfolio", "watchlist"):
        for voce in data.get(lista) or []:
            if isinstance(voce, dict) and voce.get("ticker"):
                voci[voce["ticker"]] = {**voci.get(voce["ticker"], {}), **voce}
    return voci


def _posizioni_cfg(posizioni_cfg, data):
    righe = posizioni_cfg.get("posizioni")
    if isinstance(righe, list) and righe:
        return [r for r in righe if isinstance(r, dict) and r.get("ticker")]
    # Ripiego dichiarato: quantita' gia' nello snapshot pipeline.
    return [
        {"ticker": v["ticker"], "qta": v.get("qta"), "pmc": v.get("pmc"),
         "valuta": v.get("currency")}
        for v in _entry_per_ticker(data).values()
        if _num(v.get("qta")) is not None
    ]


def _liquidita_dichiarata(portfolio_state):
    cash = portfolio_state.get("cash")
    if isinstance(cash, dict):
        return _num(cash.get("v")), cash.get("at")
    for chiave in ("cash", "liquidita_eur", "liquidita", "cassa_eur"):
        valore = _num(portfolio_state.get(chiave))
        if valore is not None:
            return valore, None
    return None, None


# --------------------------------------------------------------------------
# Tabella posizioni
# --------------------------------------------------------------------------

def tabella_posizioni(data, posizioni_cfg, portfolio_state):
    """Valori EUR, pesi su patrimonio/azionario, rischio pipeline, impatti.

    Valore azionario USD: quantita' * prezzo / eurusd.
    Valore BTP EUR: nominale * prezzo / 100 (rateo escluso, dichiarato).
    Impatto punti patrimonio: impatto EUR / patrimonio * 100.
    """
    data = _dict(data)
    eurusd = _num(data.get("eurusd"))
    if eurusd is not None and eurusd <= 0:
        eurusd = None
    voci = _entry_per_ticker(data)
    liquidita, liquidita_al = _liquidita_dichiarata(_dict(portfolio_state))
    assenze = []
    if eurusd is None:
        assenze.append("eurusd assente/non valido: valori USD in EUR null")
    if liquidita is None:
        assenze.append(
            "liquidita' dichiarata assente: patrimonio e pesi patrimonio null"
        )

    righe = []
    for pos in _posizioni_cfg(_dict(posizioni_cfg), data):
        ticker = pos["ticker"]
        voce = voci.get(ticker, {})
        if not voce:
            assenze.append(f"{ticker}: assente nello snapshot data.json")
        qta = _num(pos.get("qta", pos.get("qty")))
        if qta is None:
            qta = _num(voce.get("qta", voce.get("qty")))
        pmc = _num(pos.get("pmc"))
        if pmc is None:
            pmc = _num(voce.get("pmc"))
        prezzo = _num(voce.get("price"))
        valuta = pos.get("valuta") or voce.get("currency")
        btp = _is_btp(ticker)

        controvalore = None
        valore_eur = None
        guadagno_latente_eur = None
        if qta is not None and prezzo is not None:
            if btp:
                valore_eur = qta * prezzo / 100.0
                if pmc is not None:
                    guadagno_latente_eur = qta * (prezzo - pmc) / 100.0
            elif valuta == "EUR":
                controvalore = qta * prezzo
                valore_eur = controvalore
                if pmc is not None:
                    guadagno_latente_eur = qta * (prezzo - pmc)
            elif valuta == "USD":
                controvalore = qta * prezzo
                if eurusd is not None:
                    valore_eur = controvalore / eurusd
                    if pmc is not None:
                        guadagno_latente_eur = qta * (prezzo - pmc) / eurusd
            else:
                assenze.append(
                    f"{ticker}: valuta {valuta!r} senza cambio nel modulo, "
                    "valore EUR null"
                )
        if valore_eur is None:
            assenze.append(f"{ticker}: valore EUR null (prezzo/quantita'/cambio)")

        gain_pct_pos = _num(voce.get("gain_pct_pos"))
        if gain_pct_pos is None and prezzo is not None and pmc not in (None, 0):
            gain_pct_pos = (prezzo / pmc - 1.0) * 100.0

        righe.append({
            "ticker": ticker,
            "tipo": "btp" if btp else "azionario",
            "qta": qta,
            "pmc": pmc,
            "prezzo": prezzo,
            "prezzo_al": voce.get("price_asof"),
            "valuta": valuta,
            "controvalore": controvalore,
            "valore_eur": valore_eur,
            "guadagno_latente_eur": guadagno_latente_eur,
            "gain_pct_pos": gain_pct_pos,
            "contributo_rischio_pct": _num(voce.get("risk_contrib_pct")),
            "beta_ndx": _num(voce.get("beta_ndx")),
            "avg_corr": _num(voce.get("avg_corr")),
            "earnings_date": voce.get("earnings_date"),
        })

    azionario = sum(r["valore_eur"] for r in righe
                    if r["tipo"] == "azionario" and r["valore_eur"] is not None)
    btp_eur = sum(r["valore_eur"] for r in righe
                  if r["tipo"] == "btp" and r["valore_eur"] is not None)
    n_az_senza_valore = sum(1 for r in righe
                            if r["tipo"] == "azionario" and r["valore_eur"] is None)
    if n_az_senza_valore:
        assenze.append(
            f"denominatore azionario parziale: {n_az_senza_valore} posizioni "
            "senza valore EUR escluse dalla somma"
        )
    patrimonio = None
    if liquidita is not None:
        patrimonio = azionario + btp_eur + liquidita

    for r in righe:
        r["peso_patrimonio_pct"] = _pct(r["valore_eur"], patrimonio)
        r["peso_azionario_pct"] = (
            None if r["tipo"] == "btp" else _pct(r["valore_eur"], azionario)
        )
        impatto = {}
        for variazione in (10.0, -10.0, 20.0, -20.0):
            eur = (None if r["valore_eur"] is None
                   else r["valore_eur"] * variazione / 100.0)
            impatto[f"{variazione:+.0f}%"] = {
                "eur": eur,
                "punti_patrimonio": _pct(eur, patrimonio),
            }
        r["impatto"] = impatto

    return {
        "snapshot_al": data.get("updated_at"),
        "denominatori": {
            "azionario_eur": azionario,
            "btp_eur": btp_eur,
            "liquidita_eur": liquidita,
            "liquidita_al": liquidita_al,
            "patrimonio_eur": patrimonio,
            "eurusd": eurusd,
            "definizione_patrimonio": "azionario + BTP + liquidita' dichiarata",
            "nota_btp": "nominale * prezzo / 100, rateo escluso",
        },
        "righe": righe,
        "assenze": assenze,
    }


# --------------------------------------------------------------------------
# Revisioni analisti + guidance bridge
# --------------------------------------------------------------------------

def guidance_bridge(config, ticker):
    """Schema fisso; campi None se la config non li fornisce. Mai inventati."""
    fornita = _dict(_config_sezione(config, "guidance", ticker))
    bridge = {campo: fornita.get(campo) for campo in CAMPI_GUIDANCE_BRIDGE}
    for prefisso in ("ricavi", "eps"):
        if bridge[f"{prefisso}_mid"] is None:
            lo, hi = _num(bridge[f"{prefisso}_min"]), _num(bridge[f"{prefisso}_max"])
            if lo is not None and hi is not None:
                bridge[f"{prefisso}_mid"] = (lo + hi) / 2.0
    bridge["stato"] = "fornita in config" if fornita else "assente dichiarata"
    return bridge


def revisioni(data, tickers, config=None):
    """Revisioni consenso e target mediana: opinione di terzi, non fatto."""
    voci = _entry_per_ticker(_dict(data))
    righe = []
    for ticker in tickers:
        voce = voci.get(ticker, {})
        analisti = _dict(voce.get("analisti"))
        prezzo = _num(voce.get("price"))
        target = _num(analisti.get("target_mediana"))
        rev7 = _num(analisti.get("revisione_7g_pct"))
        rev90 = _num(analisti.get("revisione_90g_pct"))
        movimenti = (analisti.get("su_30g") or 0) + (analisti.get("giu_30g") or 0)
        flag = list(analisti.get("affidabilita") or [])
        if (rev7 is not None or rev90 is not None) and (
                movimenti == 0 or (analisti.get("eps_n") is not None and analisti["eps_n"] < 3)
                or abs(rev7 or 0) > 50 or abs(rev90 or 0) > 100):
            rev7 = rev90 = None
            if not any("revisioni EPS" in x for x in flag):
                flag.append("revisioni EPS n.d.: base analisti/movimenti insufficiente o variazione anomala")
        if target is not None and prezzo not in (None, 0) and (target / prezzo > 3 or target / prezzo < 1 / 3):
            flag.append("target mediana anomala rispetto al prezzo: opinion da verificare su Investing free")
        righe.append({
            "ticker": ticker,
            "revisione_7g_pct": rev7,
            "revisione_90g_pct": rev90,
            "affidabilita": flag,
            "su_30g": analisti.get("su_30g"),
            "giu_30g": analisti.get("giu_30g"),
            "eps_n": analisti.get("eps_n"),
            "target_mediana": target,
            "prezzo": prezzo,
            "target_vs_prezzo_pct": (
                None if target is None or prezzo in (None, 0)
                else (target / prezzo - 1.0) * 100.0
            ),
            "natura_target": "opinion di terzi (consenso analisti), "
                             "non fatto ne' previsione propria",
            "guidance_bridge": guidance_bridge(config, ticker),
        })
    return righe


# --------------------------------------------------------------------------
# Debito / credito / CDS
# --------------------------------------------------------------------------

def debito(data, tickers, config=None):
    """Credito pipeline + CDS; scadenze/covenant/FCF null dichiarati se assenti."""
    voci = _entry_per_ticker(_dict(data))
    righe = []
    for ticker in tickers:
        voce = voci.get(ticker, {})
        credito = _dict(voce.get("credito"))
        combustione = _dict(voce.get("combustione"))
        cds = _dict(voce.get("cds"))
        extra = _dict(_config_sezione(config, "debito_extra", ticker))

        cds_pb = _num(cds.get("pb")) if cds.get("stato") == "quotato" else None
        if cds_pb is not None:
            cds_stato = "quotato"
        elif cds.get("stato") == "assente":
            cds_stato = "assente dichiarato"
        else:
            cds_stato = "non presente nello snapshot, null dichiarato"

        scadenze = extra.get("scadenze", credito.get("scadenze"))
        covenant = extra.get("covenant", credito.get("covenant"))
        fcf = _num(combustione.get("fcf_ttm"))
        if fcf is None:
            fcf = _num(extra.get("fcf_ttm"))

        righe.append({
            "ticker": ticker,
            "debito_corrente": _num(credito.get("debito_corrente")),
            "debito_lungo": _num(credito.get("debito_lungo")),
            "oneri_ttm": _num(credito.get("oneri_ttm")),
            "ebit_ttm": _num(credito.get("ebit_ttm")),
            "copertura": _num(credito.get("copertura")),
            "conto_al": credito.get("conto_al"),
            "valuta": credito.get("valuta") or combustione.get("valuta"),
            "cds_pb": cds_pb,
            "cds_stato": cds_stato,
            "cds_data": cds.get("data") or cds.get("verificato"),
            "scadenze": scadenze,
            "scadenze_stato": "fornite" if scadenze is not None
                              else "assenti dichiarate, null",
            "covenant": covenant,
            "covenant_stato": "forniti" if covenant is not None
                              else "assenti dichiarati, null",
            "fcf_ttm": fcf,
            "fcf_al": combustione.get("cashflow_al"),
            "fcf_stato": "presente nello snapshot" if fcf is not None
                         else "assente dichiarato, null",
        })
    return righe


# --------------------------------------------------------------------------
# Posizionamento: short interest, opzioni, insider/flussi
# --------------------------------------------------------------------------

def _mid(contratto):
    bid, ask = _num(_dict(contratto).get("bid")), _num(_dict(contratto).get("ask"))
    if bid is None or ask is None or ask <= 0 or bid < 0 or ask < bid:
        return None
    mid = (bid + ask) / 2.0
    return mid if mid > 0 else None


def opzioni_post_earnings(opzioni_ticker, earnings_date):
    """Implied move da straddle ATM e skew IV sulla scadenza post-earnings.

    Scadenza: la piu' vicina con data strettamente successiva a
    ``earnings_date``. Senza data earnings o senza scadenza successiva:
    tutto None dichiarato (nessun ripiego su scadenze precedenti).
    Implied move % = (mid call ATM + mid put ATM) / spot * 100, strike ATM =
    strike presente su entrambi i lati piu' vicino allo spot.
    Skew = IV put OTM (strike < spot piu' vicino a 0,95*spot) meno IV call
    OTM (strike > spot piu' vicino a 1,05*spot), in punti di IV.
    """
    vuoto = {
        "scadenza": None, "spot": None, "strike_atm": None,
        "mid_call_atm": None, "mid_put_atm": None,
        "implied_move_pct": None,
        "skew_iv_put_meno_call": None,
        "skew_strike_put": None, "skew_iv_put": None,
        "skew_strike_call": None, "skew_iv_call": None,
        "stato": None,
    }
    opzioni = _dict(opzioni_ticker)
    spot = _num(opzioni.get("spot"))
    vuoto["spot"] = spot
    if not earnings_date:
        vuoto["stato"] = ("data earnings assente: scadenza post-earnings "
                          "non definibile, implied move e skew null dichiarati")
        return vuoto
    candidate = [e for e in opzioni.get("expiries") or []
                 if isinstance(e, dict) and isinstance(e.get("date"), str)
                 and e["date"] > str(earnings_date)]
    if not candidate:
        vuoto["stato"] = ("nessuna scadenza opzioni successiva alla data "
                          "earnings nello snapshot, null dichiarato")
        return vuoto
    if spot is None or spot <= 0:
        vuoto["stato"] = "spot opzioni assente/non valido, null dichiarato"
        return vuoto
    scadenza = min(candidate, key=lambda e: e["date"])
    vuoto["scadenza"] = scadenza["date"]
    calls = {c["strike"]: c for c in scadenza.get("calls") or []
             if isinstance(c, dict) and _num(c.get("strike")) is not None}
    puts = {p["strike"]: p for p in scadenza.get("puts") or []
            if isinstance(p, dict) and _num(p.get("strike")) is not None}

    comuni = sorted(set(calls) & set(puts), key=lambda k: abs(k - spot))
    for strike in comuni:
        mid_call, mid_put = _mid(calls[strike]), _mid(puts[strike])
        if mid_call is not None and mid_put is not None:
            vuoto.update({
                "strike_atm": strike,
                "mid_call_atm": mid_call,
                "mid_put_atm": mid_put,
                "implied_move_pct": (mid_call + mid_put) / spot * 100.0,
            })
            break
    if vuoto["implied_move_pct"] is None:
        vuoto["stato"] = ("nessuno strike con mid call e put validi sulla "
                          "scadenza post-earnings, implied move null dichiarato")

    def _iv_otm(contratti, obiettivo, lato):
        scelte = []
        for strike, contratto in contratti.items():
            if lato == "put" and not strike < spot:
                continue
            if lato == "call" and not strike > spot:
                continue
            iv = _num(contratto.get("iv"))
            if iv is not None and iv > 0:
                scelte.append((abs(strike - obiettivo), strike, iv))
        if not scelte:
            return None, None
        _, strike, iv = min(scelte)
        return strike, iv

    strike_put, iv_put = _iv_otm(puts, 0.95 * spot, "put")
    strike_call, iv_call = _iv_otm(calls, 1.05 * spot, "call")
    vuoto.update({
        "skew_strike_put": strike_put, "skew_iv_put": iv_put,
        "skew_strike_call": strike_call, "skew_iv_call": iv_call,
    })
    if iv_put is not None and iv_call is not None:
        vuoto["skew_iv_put_meno_call"] = iv_put - iv_call
    if vuoto["stato"] is None:
        vuoto["stato"] = "calcolato da snapshot opzioni"
        if vuoto["skew_iv_put_meno_call"] is None:
            vuoto["stato"] += "; skew non calcolabile (IV OTM assente), null"
    return vuoto


def posizionamento(data, tickers, config=None):
    data = _dict(data)
    voci = _entry_per_ticker(data)
    opzioni = _dict(data.get("options"))
    righe = []
    for ticker in tickers:
        voce = voci.get(ticker, {})
        short = _dict(voce.get("short_interest"))
        insider = _config_sezione(config, "insider", ticker)
        flussi = _config_sezione(config, "flussi_etf", ticker)
        righe.append({
            "ticker": ticker,
            "short_interest_pct": _num(short.get("pct_flottante")),
            "short_interest_pct_yahoo": _num(short.get("pct_yahoo")),
            "short_interest_giorni": _num(short.get("giorni")),
            "short_interest_data": short.get("data"),
            "short_interest_stato": short.get("stato")
                or "non presente nello snapshot, null dichiarato",
            "opzioni": opzioni_post_earnings(
                opzioni.get(ticker), voce.get("earnings_date")),
            "insider": insider,
            "insider_stato": "fornito in config" if insider is not None
                             else "assente dichiarato, null",
            "flussi_etf": flussi,
            "flussi_etf_stato": "forniti in config" if flussi is not None
                                else "assenti dichiarati, null",
        })
    return righe


# --------------------------------------------------------------------------
# Scenari: valore atteso, mai inventato
# --------------------------------------------------------------------------

def valore_atteso(scenari, tolleranza=1e-6):
    """EV in punti percentuali da scenari [{probabilita, rendimento_pct}].

    Ritorna None se: lista vuota/assente, una probabilita' o un rendimento
    e' null o non numerico, una probabilita' e' fuori da [0, 1], oppure la
    somma delle probabilita' differisce da 1 oltre ``tolleranza``.
    Nessuna normalizzazione, nessuna probabilita' inventata.
    Accetta anche tuple (probabilita, rendimento_pct), le chiavi
    ``probability``/``p`` e ``rendimento``/``return_pct``, e un dict di
    scenari nominati ``{"bear": {...}, "base": {...}, "bull": {...}}``.
    """
    if isinstance(scenari, dict):
        scenari = list(scenari.values())
    if not scenari:
        return None
    totale_prob = 0.0
    ev = 0.0
    for scenario in scenari:
        if isinstance(scenario, (list, tuple)) and len(scenario) == 2:
            prob, rendimento = scenario
        elif isinstance(scenario, dict):
            prob = next((scenario[k] for k in ("probabilita", "probability", "p")
                         if k in scenario), None)
            rendimento = next(
                (scenario[k] for k in ("rendimento_pct", "rendimento", "return_pct")
                 if k in scenario), None)
        else:
            return None
        prob, rendimento = _num(prob), _num(rendimento)
        if prob is None or rendimento is None or not 0.0 <= prob <= 1.0:
            return None
        totale_prob += prob
        ev += prob * rendimento
    if abs(totale_prob - 1.0) > tolleranza:
        return None
    return ev


def scenari_ev(tickers, config=None):
    righe = []
    for ticker in tickers:
        scenari = _config_sezione(config, "scenari", ticker)
        ev = valore_atteso(scenari) if scenari else None
        if ev is not None:
            stato = "calcolato da scenari in config"
        elif scenari:
            stato = ("scenari in config con probabilita'/rendimenti null o "
                     "somma != 1: EV null, mai inventato")
        else:
            stato = "scenari assenti: EV null, mai inventato"
        righe.append({
            "ticker": ticker,
            "scenari": scenari,
            "valore_atteso_pct": ev,
            "stato": stato,
        })
    return righe


# --------------------------------------------------------------------------
# Capitale: fonti e unita' aritmetiche
# --------------------------------------------------------------------------

def capitale(tabella):
    """Fonti (liquidita', BTP, guadagni latenti positivi) e unita' 1k/2,5k/5k.

    Imposta stimata 26% dichiarata illustrativa sui soli guadagni latenti
    positivi azionari; minus assente dichiarato, quindi nessuna compensazione
    con perdite latenti; commissioni, cambio e registro fiscale esclusi.
    Il BTP e' fonte al suo valore; il suo guadagno non entra nella stima 26%.
    """
    denominatori = tabella["denominatori"]
    patrimonio = denominatori["patrimonio_eur"]
    liquidita = denominatori["liquidita_eur"]

    positivi, perdite = [], []
    for r in tabella["righe"]:
        guadagno = r["guadagno_latente_eur"]
        if guadagno is None or r["tipo"] == "btp":
            continue
        if guadagno > 0:
            imposta = guadagno * ALIQUOTA_ILLUSTRATIVA
            positivi.append({
                "ticker": r["ticker"],
                "guadagno_latente_eur": guadagno,
                "imposta_stimata_eur": imposta,
                "netto_stimato_eur": guadagno - imposta,
            })
        elif guadagno < 0:
            perdite.append({"ticker": r["ticker"],
                            "perdita_latente_eur": guadagno})

    unita = []
    for importo in UNITA_CAPITALE_EUR:
        unita.append({
            "unita_eur": importo,
            "quota_liquidita_pct": _pct(importo, liquidita),
            "quota_patrimonio_pct": _pct(importo, patrimonio),
            "impatto": {
                f"{v:+.0f}%": {
                    "eur": importo * v / 100.0,
                    "punti_patrimonio": _pct(importo * v / 100.0, patrimonio),
                }
                for v in (10.0, -10.0, 20.0, -20.0)
            },
        })

    return {
        "fonti": {
            "liquidita_eur": liquidita,
            "btp_eur": denominatori["btp_eur"],
            "guadagni_latenti_positivi": positivi,
            "guadagni_latenti_positivi_totale_eur":
                sum(p["guadagno_latente_eur"] for p in positivi),
            "netto_stimato_totale_eur":
                sum(p["netto_stimato_eur"] for p in positivi),
            "perdite_latenti_non_compensate": perdite,
        },
        "unita": unita,
        "note": [
            "imposta 26% stima illustrativa dichiarata sui soli guadagni "
            "latenti positivi azionari",
            "minus assente dichiarato: nessuna compensazione con perdite "
            "latenti in questa aritmetica",
            "commissioni, margine di cambio e registro fiscale esclusi",
            "BTP conteggiato come fonte al valore (nominale*prezzo/100, "
            "rateo escluso); guadagno BTP fuori dalla stima 26%",
            "unita' 1.000/2.500/5.000 EUR: aritmetica delle conseguenze, "
            "nessuna quantita' imposta",
        ],
    }


# --------------------------------------------------------------------------
# Attribuzione da due snapshot registro_performance-like
# --------------------------------------------------------------------------

def _snapshot_valori(snapshot):
    """Valori EUR per nome e patrimonio da uno snapshot registro-like.

    Formato atteso: posizioni {ticker: qta}, prezzi {ticker: prezzo USD},
    eurusd, cassa_eur, obbligazioni {ticker: nominale},
    prezzi_obbligazioni {ticker: prezzo | {prezzo: ...}}, seduta/data.
    """
    snapshot = _dict(snapshot)
    eurusd = _num(snapshot.get("eurusd"))
    if eurusd is not None and eurusd <= 0:
        eurusd = None
    valori = {}
    for ticker, qta in _dict(snapshot.get("posizioni")).items():
        qta = _num(qta)
        prezzo = _num(_dict(snapshot.get("prezzi")).get(ticker))
        valori[ticker] = (None if qta is None or prezzo is None or eurusd is None
                          else qta * prezzo / eurusd)
    btp = {}
    for ticker, nominale in _dict(snapshot.get("obbligazioni")).items():
        nominale = _num(nominale)
        voce = _dict(snapshot.get("prezzi_obbligazioni")).get(ticker)
        prezzo = _num(voce.get("prezzo")) if isinstance(voce, dict) else _num(voce)
        btp[ticker] = (None if nominale is None or prezzo is None
                       else nominale * prezzo / 100.0)
    cassa = _num(snapshot.get("cassa_eur", snapshot.get("liquidita_eur")))
    azionario = sum(v for v in valori.values() if v is not None)
    btp_totale = sum(v for v in btp.values() if v is not None)
    patrimonio = None if cassa is None else azionario + btp_totale + cassa
    return {
        "data": snapshot.get("seduta") or snapshot.get("data"),
        "eurusd": eurusd,
        "valori_eur": valori,
        "btp_eur": btp,
        "azionario_eur": azionario,
        "btp_totale_eur": btp_totale,
        "cassa_eur": cassa,
        "patrimonio_eur": patrimonio,
    }


def attribuzione(snapshot_iniziale, snapshot_finale, benchmark=None):
    """Rendimento prezzi delle posizioni vs benchmark forniti, con limiti.

    ``benchmark``: {nome: {"inizio": x, "fine": y}} oppure
    {nome: {"rendimento_pct": r}}; se None si cercano chiavi numeriche
    qqq/ndx/sp500/sox in entrambi gli snapshot. Benchmark assente ->
    confronto null e limite dichiarato, mai sostituito.

    Il rendimento azionario a prezzi e' ponderato sui pesi iniziali
    (quantita' iniziali tenute ferme: controfattuale aritmetico). Le
    variazioni di valore includono eventuali operazioni tra gli snapshot.
    """
    ini = _snapshot_valori(snapshot_iniziale)
    fin = _snapshot_valori(snapshot_finale)
    limiti = [
        "operazioni, versamenti/prelievi, commissioni, imposte e dividendi "
        "tra i due snapshot non sono separabili dai soli snapshot",
        "rendimento prezzi ponderato sui pesi iniziali: quantita' iniziali "
        "tenute ferme, controfattuale aritmetico",
    ]

    righe = []
    rendimento_prezzi = 0.0
    peso_coperto = 0.0
    tickers = sorted(set(ini["valori_eur"]) | set(fin["valori_eur"]))
    qta_ini = _dict(_dict(snapshot_iniziale).get("posizioni"))
    qta_fin = _dict(_dict(snapshot_finale).get("posizioni"))
    prezzi_ini = _dict(_dict(snapshot_iniziale).get("prezzi"))
    prezzi_fin = _dict(_dict(snapshot_finale).get("prezzi"))
    for ticker in tickers:
        v_ini, v_fin = ini["valori_eur"].get(ticker), fin["valori_eur"].get(ticker)
        p_ini, p_fin = _num(prezzi_ini.get(ticker)), _num(prezzi_fin.get(ticker))
        rendimento = None
        if (p_ini not in (None, 0) and p_fin is not None
                and ini["eurusd"] and fin["eurusd"]):
            rendimento = ((p_fin / fin["eurusd"]) / (p_ini / ini["eurusd"])
                          - 1.0) * 100.0
        peso_ini = _pct(v_ini, ini["azionario_eur"])
        if rendimento is not None and peso_ini is not None:
            rendimento_prezzi += peso_ini / 100.0 * rendimento
            peso_coperto += peso_ini
        variazione = (None if v_ini is None or v_fin is None else v_fin - v_ini)
        righe.append({
            "ticker": ticker,
            "valore_iniziale_eur": v_ini,
            "valore_finale_eur": v_fin,
            "variazione_eur": variazione,
            "rendimento_prezzo_eur_pct": rendimento,
            "peso_azionario_iniziale_pct": peso_ini,
            "contributo_punti_patrimonio_iniziale":
                _pct(variazione, ini["patrimonio_eur"]),
            "quantita_cambiata": _num(qta_ini.get(ticker)) != _num(qta_fin.get(ticker)),
        })
    if any(r["quantita_cambiata"] for r in righe):
        limiti.append(
            "quantita' cambiate tra gli snapshot: la variazione di valore e "
            "il contributo in punti includono le operazioni, non solo i prezzi"
        )
    if peso_coperto < 99.999:
        limiti.append(
            f"rendimento prezzi calcolato sul {peso_coperto:.1f}% del peso "
            "azionario iniziale (prezzi mancanti sul resto)"
        )

    confronti = {}
    forniti = benchmark
    if forniti is None:
        forniti = {}
        for chiave in ("qqq", "ndx", "sp500", "sox"):
            a = _num(_dict(snapshot_iniziale).get(chiave))
            b = _num(_dict(snapshot_finale).get(chiave))
            if a is not None and b is not None:
                forniti[chiave] = {"inizio": a, "fine": b}
    for nome, valori in _dict(forniti).items():
        valori = _dict(valori)
        rendimento_b = _num(valori.get("rendimento_pct"))
        if rendimento_b is None:
            a, b = _num(valori.get("inizio")), _num(valori.get("fine"))
            if a not in (None, 0) and b is not None:
                rendimento_b = (b / a - 1.0) * 100.0
        confronti[nome] = {
            "rendimento_pct": rendimento_b,
            "differenza_punti_vs_azionario_prezzi": (
                None if rendimento_b is None
                else rendimento_prezzi - rendimento_b
            ),
        }
    if not confronti or all(c["rendimento_pct"] is None
                            for c in confronti.values()):
        confronti = confronti or None
        limiti.append(
            "benchmark assente o incompleto: confronto null dichiarato, "
            "nessun benchmark sostituito"
        )

    variazione_patrimonio = None
    if ini["patrimonio_eur"] is not None and fin["patrimonio_eur"] is not None:
        variazione_patrimonio = fin["patrimonio_eur"] - ini["patrimonio_eur"]
    return {
        "da": ini["data"],
        "a": fin["data"],
        "patrimonio_iniziale_eur": ini["patrimonio_eur"],
        "patrimonio_finale_eur": fin["patrimonio_eur"],
        "variazione_patrimonio_eur": variazione_patrimonio,
        "variazione_patrimonio_pct":
            _pct(variazione_patrimonio, ini["patrimonio_eur"]),
        "rendimento_azionario_prezzi_pct": rendimento_prezzi,
        "peso_azionario_coperto_pct": peso_coperto,
        "righe": righe,
        "benchmark": confronti,
        "limiti": limiti,
    }


# --------------------------------------------------------------------------
# Aggregato + CLI testo italiano
# --------------------------------------------------------------------------

def analizza(radice=RADICE_DEFAULT):
    ingressi = carica_input(radice)
    data = ingressi["data"]
    config = ingressi["config_senior"]
    tabella = tabella_posizioni(
        data, ingressi["posizioni_cfg"], ingressi["portfolio_state"])
    tickers = [r["ticker"] for r in tabella["righe"]]
    return {
        "snapshot_al": tabella["snapshot_al"],
        "config_senior_presente": config is not None,
        "tabella_posizioni": tabella,
        "revisioni": revisioni(data, tickers, config),
        "debito": debito(data, tickers, config),
        "posizionamento": posizionamento(data, tickers, config),
        "scenari_ev": scenari_ev(tickers, config),
        "capitale": capitale(tabella),
        "alert_materiali": ALERT_MATERIALI,
        "attribuzione": None,
        "attribuzione_nota": "servono due snapshot registro_performance-like: "
                             "funzione attribuzione(ini, fin, benchmark)",
        "assenze": ingressi["assenze"] + tabella["assenze"],
    }


def _fmt(valore, decimali=2):
    if valore is None:
        return "n.d."
    testo = f"{valore:,.{decimali}f}"
    return testo.replace(",", "X").replace(".", ",").replace("X", ".")


def _fmt_mln(valore):
    return "n.d." if valore is None else _fmt(valore / 1e6, 1) + " mln"


def formatta_testo(report):
    tabella = report["tabella_posizioni"]
    den = tabella["denominatori"]
    righe = []
    righe.append("MISURE DEL LIBRO — fatti, misure, assenze dichiarate")
    righe.append(f"Snapshot data.json: {report['snapshot_al'] or 'n.d.'} | "
                 f"config senior_analyst.json: "
                 f"{'presente' if report['config_senior_presente'] else 'assente'}")
    righe.append(
        "Denominatori EUR: azionario "
        f"{_fmt(den['azionario_eur'], 0)} + BTP {_fmt(den['btp_eur'], 0)} "
        f"({den['nota_btp']}) + liquidita' dichiarata "
        f"{_fmt(den['liquidita_eur'], 0)}"
        f"{' al ' + str(den['liquidita_al']) if den['liquidita_al'] else ''} "
        f"= patrimonio {_fmt(den['patrimonio_eur'], 0)} "
        f"({den['definizione_patrimonio']}); EUR/USD {_fmt(den['eurusd'], 4)}"
    )

    righe.append("")
    righe.append("POSIZIONI (peso patr. su patrimonio, peso az. su azionario; "
                 "impatto EUR e punti patrimonio)")
    righe.append(f"{'ticker':<8}{'valore EUR':>13}{'peso patr%':>11}"
                 f"{'peso az%':>9}{'rischio%':>9}{'betaNDX':>8}{'avgCorr':>8}"
                 f"{'gain%pos':>10}  impatto +10% / -10% / +20% / -20% (EUR; punti)")
    for r in tabella["righe"]:
        impatti = " / ".join(
            f"{_fmt(r['impatto'][k]['eur'], 0)}; "
            f"{_fmt(r['impatto'][k]['punti_patrimonio'])}"
            for k in ("+10%", "-10%", "+20%", "-20%")
        )
        righe.append(
            f"{r['ticker']:<8}{_fmt(r['valore_eur'], 0):>13}"
            f"{_fmt(r['peso_patrimonio_pct']):>11}"
            f"{_fmt(r['peso_azionario_pct']):>9}"
            f"{_fmt(r['contributo_rischio_pct'], 1):>9}"
            f"{_fmt(r['beta_ndx']):>8}{_fmt(r['avg_corr']):>8}"
            f"{_fmt(r['gain_pct_pos'], 1):>10}  {impatti}"
        )
    righe.append("contributo rischio, beta_ndx, avg_corr: misure pipeline, "
                 "n.d. se assenti nello snapshot; BTP fuori dal denominatore "
                 "azionario (peso az. n.d.)")

    righe.append("")
    righe.append("REVISIONI ANALISTI (target mediana: opinion di terzi, "
                 "non fatto ne' previsione propria)")
    righe.append(f"{'ticker':<8}{'rev7g%':>9}{'rev90g%':>9}{'su30g':>7}"
                 f"{'giu30g':>7}{'targetMed':>11}{'prezzo':>10}"
                 f"{'target vs prezzo%':>18}  guidance bridge")
    for r in report["revisioni"]:
        righe.append(
            f"{r['ticker']:<8}{_fmt(r['revisione_7g_pct']):>9}"
            f"{_fmt(r['revisione_90g_pct']):>9}"
            f"{str(r['su_30g']) if r['su_30g'] is not None else 'n.d.':>7}"
            f"{str(r['giu_30g']) if r['giu_30g'] is not None else 'n.d.':>7}"
            f"{_fmt(r['target_mediana']):>11}{_fmt(r['prezzo']):>10}"
            f"{_fmt(r['target_vs_prezzo_pct'], 1):>18}  "
            f"{r['guidance_bridge']['stato']} (campi null se assenti)"
            f"{' · ' + '; '.join(r.get('affidabilita') or []) if r.get('affidabilita') else ''}"
        )

    righe.append("")
    righe.append("DEBITO / CREDITO / CDS (importi in valuta di bilancio; "
                 "scadenze/covenant/FCF null dichiarati se assenti)")
    righe.append(f"{'ticker':<8}{'deb.corr.':>16}{'deb.lungo':>16}"
                 f"{'oneriTTM':>14}{'copertura':>10}{'conto_al':>12}"
                 f"{'CDS pb':>9}  CDS stato; FCF TTM; scadenze; covenant")
    for r in report["debito"]:
        righe.append(
            f"{r['ticker']:<8}{_fmt_mln(r['debito_corrente']):>16}"
            f"{_fmt_mln(r['debito_lungo']):>16}"
            f"{_fmt_mln(r['oneri_ttm']):>14}"
            f"{_fmt(r['copertura']):>10}"
            f"{str(r['conto_al'] or 'n.d.'):>12}"
            f"{_fmt(r['cds_pb'], 1):>9}  {r['cds_stato']}"
            f"{' ' + str(r['cds_data']) if r['cds_data'] else ''}; "
            f"FCF {_fmt_mln(r['fcf_ttm'])} {r['valuta'] or ''} "
            f"({r['fcf_stato']}); scadenze {r['scadenze_stato']}; "
            f"covenant {r['covenant_stato']}"
        )

    righe.append("")
    righe.append("POSIZIONAMENTO (short interest; opzioni post-earnings: "
                 "straddle ATM scadenza piu' vicina dopo earnings; "
                 "skew IV put OTM - call OTM in punti IV)")
    righe.append(f"{'ticker':<8}{'short%':>8}{'giorni':>8}{'data short':>12}"
                 f"{'impl.move%':>11}{'scad.opz.':>12}{'skewIV':>8}"
                 "  insider; flussi ETF")
    for r in report["posizionamento"]:
        opz = r["opzioni"]
        righe.append(
            f"{r['ticker']:<8}{_fmt(r['short_interest_pct']):>8}"
            f"{_fmt(r['short_interest_giorni']):>8}"
            f"{str(r['short_interest_data'] or 'n.d.'):>12}"
            f"{_fmt(opz['implied_move_pct'], 1):>11}"
            f"{str(opz['scadenza'] or 'n.d.'):>12}"
            f"{_fmt(opz['skew_iv_put_meno_call'], 1):>8}  "
            f"insider {r['insider_stato']}; flussi ETF {r['flussi_etf_stato']}"
            f" | opzioni: {opz['stato']}"
        )

    righe.append("")
    righe.append("SCENARI EV (null se probabilita'/rendimenti assenti o "
                 "somma probabilita' != 1; mai inventati)")
    for r in report["scenari_ev"]:
        righe.append(f"{r['ticker']:<8}EV {_fmt(r['valore_atteso_pct'])}%  "
                     f"{r['stato']}")

    cap = report["capitale"]
    fonti = cap["fonti"]
    righe.append("")
    righe.append("CAPITALE — fonti e unita' aritmetiche")
    righe.append(f"liquidita' {_fmt(fonti['liquidita_eur'], 0)} EUR; "
                 f"BTP {_fmt(fonti['btp_eur'], 0)} EUR; guadagni latenti "
                 f"positivi azionari {_fmt(fonti['guadagni_latenti_positivi_totale_eur'], 0)} EUR, "
                 f"netto stimato {_fmt(fonti['netto_stimato_totale_eur'], 0)} EUR")
    for p in fonti["guadagni_latenti_positivi"]:
        righe.append(f"  {p['ticker']:<8}guadagno latente "
                     f"{_fmt(p['guadagno_latente_eur'], 0)} EUR; imposta "
                     f"stimata 26% {_fmt(p['imposta_stimata_eur'], 0)} EUR; "
                     f"netto stimato {_fmt(p['netto_stimato_eur'], 0)} EUR")
    for nota in cap["note"]:
        righe.append(f"  nota: {nota}")
    for u in cap["unita"]:
        impatti = " / ".join(
            f"{k} {_fmt(u['impatto'][k]['eur'], 0)} EUR "
            f"({_fmt(u['impatto'][k]['punti_patrimonio'])} punti patr.)"
            for k in ("+10%", "-10%", "+20%", "-20%")
        )
        righe.append(f"  unita' {_fmt(u['unita_eur'], 0)} EUR = "
                     f"{_fmt(u['quota_liquidita_pct'], 1)}% liquidita', "
                     f"{_fmt(u['quota_patrimonio_pct'])}% patrimonio; {impatti}")

    righe.append("")
    righe.append("ALERT MATERIALI — definizioni (materialita' = cambio del "
                 "fatto, nessuna soglia imposta)")
    for a in report["alert_materiali"]:
        righe.append(f"  {a['categoria']}: {a['evento']} [{a['nota']}]")

    righe.append("")
    righe.append(f"ATTRIBUZIONE: {report['attribuzione_nota']}")
    righe.append("")
    righe.append("ASSENZE DICHIARATE")
    if report["assenze"]:
        righe.extend(f"  - {a}" for a in report["assenze"])
    else:
        righe.append("  - nessuna")
    return "\n".join(righe)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Misure senior-analyst sul libro (offline, sola lettura)")
    parser.add_argument("--radice", default=str(RADICE_DEFAULT),
                        help="radice del repo (default: genitore di scripts/)")
    args = parser.parse_args(argv)
    print(formatta_testo(analizza(args.radice)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
