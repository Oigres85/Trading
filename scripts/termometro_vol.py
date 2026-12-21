#!/usr/bin/env python3
"""v574 — Termometro volatilita/tail Nasdaq-100 (ciclo2, audit Gemini 21/12/2026).

Scarica EOD gratuiti (CBOE VIX/VXN/VIX3M CSV, Yahoo ^NDX chart), calcola le feature
semivarianza EWMA dichiarate a priori e applica i pesi STATICI di config/termometro.json
(fit finale su storia completa documentato li'; refit trimestrale manuale, mai in pipeline).
Nessun raw CSV committato: tutto in memoria, cache effimera del run.
Pubblica P(RV5>30%) primaria, P(RV20>30%) e P(MaxDD5<=-4%) secondarie con caveat
calibrazione stress; DD20 assente (gate calibrazione stress non superato); nessuna
probabilita' di direzione. Best-effort dichiarato: se una fonte tace, blocco assente
con errore, mai valori inventati.
"""
import csv
import io
import json
import math
import urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config" / "termometro.json"
CBOE = "https://cdn.cboe.com/api/global/us_indices/daily_prices/{}_History.csv"
YAHOO_NDX = ("https://query1.finance.yahoo.com/v8/finance/chart/%5ENDX"
             "?range=10y&interval=1d")
FEATURES = ["logrv5", "logsemineg", "logsemipos", "negr5", "dd252",
            "logvxn", "vrp", "vix_ratio", "ratio_missing"]


def _get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def parse_cboe(testo):
    """CSV CBOE DATE,OPEN,HIGH,LOW,CLOSE (date MM/DD/YYYY) -> {iso: close}."""
    out = {}
    for row in csv.DictReader(io.StringIO(testo)):
        row = {(k or "").strip().upper(): v for k, v in row.items()}
        try:
            d = datetime.strptime(row["DATE"].strip(), "%m/%d/%Y").strftime("%Y-%m-%d")
            out[d] = float(row["CLOSE"])
        except (KeyError, ValueError, AttributeError):
            continue
    return out


def parse_yahoo_ndx(payload):
    """JSON chart Yahoo -> {iso: close}."""
    r = payload["chart"]["result"][0]
    out = {}
    for ts, close in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]):
        if close is None:
            continue
        d = datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d")
        out[d] = float(close)
    return out


def _ffill(serie, date, limite=5):
    """Ultimo valore noto a t, indietro al massimo `limite` sedute (come build2)."""
    out, ultimo, eta = [], None, limite + 1
    for d in date:
        if d in serie:
            ultimo, eta = serie[d], 0
        else:
            eta += 1
        out.append(ultimo if eta <= limite else None)
    return out


def calcola_feature(px, vix, vxn, vix3m):
    """Serie {iso: valore} -> (asof, feature dict, contesto) sull'ultima seduta utile.

    Replica build2 del ciclo2: rendimenti log, RV5, semivarianze EWMA emivita 12
    (alpha=1-0.5^(1/12), min_periods 20), negr5, dd252, logVXN (proxy VIX se VXN
    assente, dichiarato), VRP vs RV EWMA totale, VIX/VIX3M + indicatore mancante.
    """
    date = sorted(px)
    if len(date) < 300:
        raise ValueError(f"storia NDX insufficiente: {len(date)} sedute")
    chiusure = [px[d] for d in date]
    r = [None] + [math.log(chiusure[i] / chiusure[i - 1]) for i in range(1, len(date))]
    alpha = 1 - 0.5 ** (1 / 12)
    semi = {}
    for nome, segno in (("semineg", -1), ("semipos", 1)):
        var, valori = None, []
        for i, x in enumerate(r):
            if x is None:
                valori.append(None)
                continue
            parte = min(x, 0.0) if segno < 0 else max(x, 0.0)
            var = parte ** 2 if var is None else alpha * parte ** 2 + (1 - alpha) * var
            valori.append(math.sqrt(var * 252) * 100 if i >= 20 else None)
        semi[nome] = valori
    vix_s = _ffill(vix, date)
    vxn_s = _ffill(vxn, date)
    vix3m_s = _ffill(vix3m, date)
    for i in range(len(date) - 1, 251, -1):
        if vix_s[i] is None or semi["semineg"][i] is None:
            continue
        ultimi5 = r[i - 4:i + 1]
        if any(x is None for x in ultimi5):
            continue
        media = sum(ultimi5) / 5
        rv5 = math.sqrt(sum((x - media) ** 2 for x in ultimi5) / 4) * math.sqrt(252) * 100
        vxn_eff = vxn_s[i] if vxn_s[i] is not None else vix_s[i]
        rv_ewma = math.sqrt(semi["semineg"][i] ** 2 + semi["semipos"][i] ** 2)
        ratio = (vix_s[i] / vix3m_s[i]) if vix3m_s[i] else None
        sma200 = sum(chiusure[i - 199:i + 1]) / 200
        feat = {
            "logrv5": math.log(max(rv5, 1.0)),
            "logsemineg": math.log(max(semi["semineg"][i], 0.5)),
            "logsemipos": math.log(max(semi["semipos"][i], 0.5)),
            "negr5": min(0.0, sum(ultimi5)),
            "dd252": chiusure[i] / max(chiusure[i - 251:i + 1]) - 1,
            "logvxn": math.log(vxn_eff),
            "vrp": (vxn_eff ** 2 - rv_ewma ** 2) / 100.0,
            "vix_ratio": ratio if ratio is not None else 1.0,
            "ratio_missing": 0.0 if ratio is not None else 1.0,
        }
        contesto = {
            "ndx": round(chiusure[i], 2), "vix": vix_s[i], "vxn": vxn_eff,
            "vxn_proxy_vix": vxn_s[i] is None,
            "semineg": round(semi["semineg"][i], 1),
            "semipos": round(semi["semipos"][i], 1), "rv5": round(rv5, 1),
            "stress": bool(vix_s[i] > 25 or chiusure[i] < sma200),
        }
        return date[i], feat, contesto
    raise ValueError("nessuna seduta con feature complete")


def _sigmoide(z):
    return 1.0 / (1.0 + math.exp(-max(-40.0, min(40.0, z))))


def inferenza(feat, config):
    """Probabilita' modello + ancore base storica e solo-VXN per target."""
    out = {}
    for chiave, t in config["targets"].items():
        z = t["intercept"] + sum(
            c * (feat[f] - m) / s
            for f, c, m, s in zip(config["features"], t["coef"], t["mean"], t["scale"]))
        b = t["vxn_solo"]
        zb = b["intercept"] + b["coef"] * (feat["logvxn"] - b["mean"]) / b["scale"]
        out[chiave] = {
            "p": round(_sigmoide(z), 4),
            "base_storica": round(t["base_storica"], 4),
            "solo_vxn": round(_sigmoide(zb), 4),
            "oos": t["oos"],
        }
    return out


def ultima_seduta_chiusa(ora=None):
    """Ultima data USA con chiusura definitiva: prima delle 16:05 ET la barra
    odierna Yahoo/CBOE e' intraday e va esclusa (v575, snapshot 20:04 CET)."""
    et = (ora or datetime.now(timezone.utc)).astimezone(ZoneInfo("America/New_York"))
    d = et.date()
    if (et.hour, et.minute) < (16, 5):
        d -= timedelta(days=1)
    return d.isoformat()


def _solo_chiuse(serie, limite):
    return {d: v for d, v in serie.items() if d <= limite}


def blocco_termometro(get=_get, config=None, ora=None):
    """Blocco per data.json; solleva se una fonte manca (il chiamante dichiara)."""
    if config is None:
        config = json.loads(CONFIG.read_text(encoding="utf-8"))
    limite = ultima_seduta_chiusa(ora)
    px = _solo_chiuse(parse_yahoo_ndx(json.loads(get(YAHOO_NDX))), limite)
    vix = _solo_chiuse(parse_cboe(get(CBOE.format("VIX")).decode("utf-8", "replace")), limite)
    vxn = _solo_chiuse(parse_cboe(get(CBOE.format("VXN")).decode("utf-8", "replace")), limite)
    vix3m = _solo_chiuse(parse_cboe(get(CBOE.format("VIX3M")).decode("utf-8", "replace")), limite)
    asof, feat, contesto = calcola_feature(px, vix, vxn, vix3m)
    prob = inferenza(feat, config)
    return {
        "asof": asof,
        "p_rv5": prob["rv5"], "p_rv20": prob["rv20"], "p_dd5": prob["dd5"],
        "feature": {k: round(v, 4) for k, v in feat.items()},
        "contesto": contesto,
        "caveat_stress": config["caveat_stress"],
        "fit_il": config["fit_il"], "refit": config["refit"],
        "nota": ("Probabilita' di volatilita'/coda Nasdaq-100, NON di direzione. "
                 "DD20 assente: calibrazione stress fuori gate. Pesi statici "
                 "config/termometro.json, metriche OOS walk-forward 2000-2026 in oos."),
        "fonti": "CBOE VIX/VXN/VIX3M EOD + Yahoo ^NDX chart (gratuite, cache effimera)",
    }


if __name__ == "__main__":
    print(json.dumps(blocco_termometro(), ensure_ascii=False, indent=1))
