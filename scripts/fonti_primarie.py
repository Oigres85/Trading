#!/usr/bin/env python3
"""v553 — backup macro keyless da fonti primarie + registro fonti.

Parser puri (testabili senza rete) e fetch best-effort iniettabile: mai eccezioni fuori.
FRED resta aggregatore con secret; questi sono controlli/backup dichiarati, non sostituti
silenziosi: ogni valore porta fonte, url e data della serie.
"""
import csv
import io
import json
import re
import xml.etree.ElementTree as ET

FONTI_V553 = [
    {"blocco": "prezzi USA", "fonte": "Tiingo (secret CI)", "stato": "primaria", "ritardo": "EOD", "licenza": "free tier, uso personale; limiti 50/ora 1000/giorno"},
    {"blocco": "prezzi USA", "fonte": "Yahoo/yfinance", "stato": "cross-check/fallback non bloccante", "ritardo": "variabile", "licenza": "API non ufficiale"},
    {"blocco": "debito/fondamentali/eventi realizzati", "fonte": "SEC EDGAR 8-K 2.02 + XBRL", "stato": "primaria", "ritardo": "deposito", "licenza": "pubblica, User-Agent dichiarata, throttle"},
    {"blocco": "macro", "fonte": "FRED (secret CI)", "stato": "aggregatore", "ritardo": "cadenza serie", "licenza": "API key gratuita"},
    {"blocco": "macro backup", "fonte": "Treasury XML / BCE SDMX / BoJ / BLS v1", "stato": "backup keyless", "ritardo": "cadenza serie", "licenza": "pubblica"},
    {"blocco": "trimestrali future", "fonte": "config IR confermata/stimata + EDGAR ex post", "stato": "dichiarata", "ritardo": "annuncio societario", "licenza": "comunicati societari"},
    {"blocco": "BTP Italia 2028", "fonte": "manuale datato / broker", "stato": "non disponibile automatico lecito gratuito", "ritardo": "manuale", "licenza": "feed Euronext a licenza"},
    {"blocco": "consenso analisti / CDS single-name", "fonte": "Investing controllo manuale datato", "stato": "non disponibile gratuito affidabile", "ritardo": "manuale", "licenza": "niente scraping"},
    {"blocco": "respinte", "fonte": "Investing scraping, Nasdaq API non documentata, Stooq, proxy critici, Borsa Italiana scraping", "stato": "respinte v553", "ritardo": "-", "licenza": "ToS/stabilita' inadeguati"},
]

def parse_treasury_xml(text):
    """Daily Treasury Par Yield Curve XML -> {data, curve:{tenor:yield}} ultima riga."""
    root = ET.fromstring(text)
    rows = []
    for e in root.iter():
        if e.tag.endswith("properties"):
            d = {c.tag.split("}")[-1]: (c.text or "").strip() for c in e}
            if d.get("NEW_DATE"):
                rows.append(d)
    if not rows:
        return None
    r = sorted(rows, key=lambda x: x["NEW_DATE"])[-1]
    curve = {}
    for k, v in r.items():
        if k.startswith("BC_") and v:
            try:
                curve[k[3:]] = float(v)
            except ValueError:
                pass
    return {"data": r["NEW_DATE"][:10], "curve": curve,
            "fonte": "U.S. Treasury Daily Par Yield Curve XML",
            "url": "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve"}

def parse_bce_sdmx_csv(text):
    """BCE SDMX CSV -> ultimo {data,valore}."""
    rows = list(csv.DictReader(io.StringIO(text)))
    vals = []
    for r in rows:
        data = r.get("TIME_PERIOD") or r.get("time_period")
        val = r.get("OBS_VALUE") or r.get("obs_value")
        if data and val not in (None, ""):
            try:
                vals.append((str(data)[:10], float(val)))
            except ValueError:
                pass
    if not vals:
        return None
    data, valore = sorted(vals)[-1]
    return {"data": data, "valore": valore, "fonte": "BCE SDMX", "url": "https://data-api.ecb.europa.eu/"}

def parse_boj(text):
    """BoJ: accetta CSV (date,value) o JSON lista; dichiarato generico."""
    text = (text or "").strip()
    if text.startswith(("{", "[")):
        data = json.loads(text)
        rows = data if isinstance(data, list) else data.get("data", [])
        vals = [(str(r.get("date"))[:10], float(r["value"])) for r in rows
                if isinstance(r, dict) and r.get("date") and r.get("value") is not None]
    else:
        vals = []
        for r in csv.DictReader(io.StringIO(text)):
            keys = {k.lower(): v for k, v in r.items() if k}
            d = keys.get("date") or keys.get("time_period")
            v = keys.get("value") or keys.get("obs_value")
            if d and v:
                try:
                    vals.append((str(d)[:10], float(v)))
                except ValueError:
                    pass
    if not vals:
        return None
    data, valore = sorted(vals)[-1]
    return {"data": data, "valore": valore, "fonte": "Bank of Japan", "url": "https://www.boj.or.jp/en/statistics/"}

def parse_bls_v1(payload):
    """BLS public API v1 JSON -> {series_id:{data,valore}} ultimo."""
    if isinstance(payload, str):
        payload = json.loads(payload)
    out = {}
    for s in ((payload.get("Results") or {}).get("series") or []):
        sid = s.get("seriesID")
        rows = [r for r in s.get("data", []) if r.get("value") not in (None, "-")]
        if sid and rows:
            r = rows[0]
            mese = re.sub(r"\D", "", str(r.get("period", ""))) or "01"
            out[sid] = {"data": f"{r.get('year')}-{int(mese):02d}-01",
                        "valore": float(r["value"]), "fonte": "BLS public API v1",
                        "url": "https://api.bls.gov/publicAPI/v1/timeseries/data/"}
    return out or None

def backup_macro(get=None):
    """Best-effort keyless. get(url)->text iniettabile. Mai eccezioni fuori."""
    if get is None:
        import requests
        def get(url):  # noqa: ANN001
            return requests.get(url, timeout=20, headers={"User-Agent": "Trading-dashboard/553 (uso personale)"}).text
    out = {"fonti": FONTI_V553}
    tentativi = [
        ("treasury_curve", "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v2/accounting/od/avg_interest_rates?format=json&page[size]=1", None),
    ]
    # Treasury XML ufficiale (endpoint TextView XML)
    try:
        out["treasury_curve"] = parse_treasury_xml(get(
            "https://home.treasury.gov/sites/default/files/interest-rates/yield.xml"))
    except Exception as e:  # noqa: BLE001
        out["treasury_curve"] = {"errore": str(e), "fonte": "U.S. Treasury XML"}
    try:
        out["bce_eurusd"] = parse_bce_sdmx_csv(get(
            "https://data-api.ecb.europa.eu/service/data/FM/D.U2.EUR.4F.G_N_A.SV_C_YM?format=csvdata&lastNObservations=5"))
    except Exception as e:  # noqa: BLE001
        out["bce_eurusd"] = {"errore": str(e), "fonte": "BCE SDMX"}
    try:
        out["bls"] = parse_bls_v1(get(
            "https://api.bls.gov/publicAPI/v1/timeseries/data/CUUR0000SA0,PAYEMS?latest=true"))
    except Exception as e:  # noqa: BLE001
        out["bls"] = {"errore": str(e), "fonte": "BLS public API v1"}
    out["boj"] = {"stato": "parser pronto, serie mirata da collegare", "fonte": "Bank of Japan"}
    return out
