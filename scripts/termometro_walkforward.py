#!/usr/bin/env python3
"""Walk-forward riproducibile del termometro volatilita'/tail (solo stdlib).

Perche' esiste: i pesi statici in config/termometro.json vengono da un
esperimento walk-forward eseguito fuori dal repo; il refit trimestrale manuale
dichiarato li' richiede di rieseguire quell'esperimento. Questo script lo rende
rieseguibile e auditabile senza rete e senza dipendenze (niente numpy/sklearn):
legge un CSV LOCALE, ricostruisce le stesse 9 feature di termometro_vol.py,
definisce i target forward in modo dichiarato e valuta out-of-sample con
finestra expanding e purge.

Input CSV (header obbligatorio, date ISO crescenti o riordinate qui):
    date,close,vix[,vxn][,vix3m]
  - close: chiusura indice (es. ^NDX), vix/vxn/vix3m: chiusure indici vol.
  - vxn assente -> proxy VIX (come termometro_vol, dichiarato in output);
    vix3m assente -> vix_ratio=1 e ratio_missing=1 (come termometro_vol).
  - buchi (celle vuote vix/vxn/vix3m): forward-fill dell'ultimo valore noto
    per al massimo 5 sedute, stessa _ffill di termometro_vol; oltre, il
    valore torna assente (proxy/missing, e la riga esce se manca il VIX).
  - nan/inf in qualunque colonna numerica: errore, mai feature silenziose.
  Nessun download: chi fornisce il CSV dichiara la fonte. --selftest usa una
  fixture sintetica deterministica generata in memoria: nessuna rete, mai.

Feature (identiche a termometro_vol.calcola_feature, qui su tutta la serie):
  logrv5, logsemineg/logsemipos (semivarianze EWMA emivita 12, min 20 rend.),
  negr5, dd252, logvxn, vrp, vix_ratio, ratio_missing. Prima riga utile:
  indice 252 (serve la finestra dd252).

Target forward DICHIARATI qui (se differiscono da quelli dell'esperimento
originale, le metriche NON sono confrontabili con gli `oos` in config):
  rv5 : RV annualizzata dei prossimi 5 rendimenti log (std ddof=1) > 30%
  rv20: RV annualizzata dei prossimi 20 rendimenti log > 30%
  dd5 : min(close[t+1..t+5]) / close[t] - 1 <= -4%
  Nessun target di direzione, come nel termometro live.

Protocollo walk-forward:
  - expanding: il train cresce, il test e' il blocco successivo (default
    126 sedute), mai il contrario; scaler (media/dev.std) stimato SOLO sul
    train di ciascun fold.
  - purge = orizzonte del target: dal train si scartano le ultime `orizzonte`
    righe prima del test, cosi' nessuna label del train usa prezzi dentro il
    periodo di test (label train con fine < inizio test, verificato).
  - modello: logistica L2 (Newton/IRLS, deterministica), penalita'
    lambda = 1/(C * n_train) sulla media delle perdite, intercetta libera:
    e' la parametrizzazione sklearn con C (default 0.01, come in config),
    riscritta in stdlib. Warm-start dai coefficienti del fold precedente
    (solo passato: nessun leakage).
  - baseline sullo stesso test: climatologia espandente (base rate del train
    purgato) e logistica sulla sola logvxn (come `vxn_solo` in config).
  - metriche pooled OOS: n, base rate, Brier, log-loss, ECE (10 bin di
    ampiezza uguale su [0,1], in unita' di probabilita': 0.01 = 1pp).

Uso:
  python3 scripts/termometro_walkforward.py dati.csv [--target rv5|rv20|dd5|all]
      [--min-train 1000] [--block 126] [--C 0.01] [--C-vxn 10.0] [--json]
  --C-vxn: C della baseline solo-VXN (default: --C; in config/termometro.json
  il vxn_solo di dd5 ha C=10.0 contro C=0.01 del modello).
  python3 scripts/termometro_walkforward.py --selftest [--json]
"""
import argparse
import csv
import json
import math
import random
import sys
from datetime import date, timedelta
from pathlib import Path

FEATURES = ["logrv5", "logsemineg", "logsemipos", "negr5", "dd252",
            "logvxn", "vrp", "vix_ratio", "ratio_missing"]
TARGETS = {"rv5": 5, "rv20": 20, "dd5": 5}   # nome -> orizzonte (purge)
SOGLIA_RV = 30.0                              # % annualizzata
SOGLIA_DD5 = -0.04


# ---------------------------------------------------------------- input ----
def leggi_csv(path):
    """CSV locale -> righe [{date, close, vix, vxn, vix3m}] ordinate per data.

    Solleva ValueError con la riga incriminata: un CSV malformato deve
    fermare la valutazione, non produrre metriche silenziose su dati sbagliati.
    """
    righe = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        lettore = csv.DictReader(f)
        campi = {(c or "").strip().lower() for c in (lettore.fieldnames or [])}
        mancanti = {"date", "close", "vix"} - campi
        if mancanti:
            raise ValueError(f"CSV senza colonne obbligatorie: {sorted(mancanti)}")
        for n, raw in enumerate(lettore, start=2):
            row = {(k or "").strip().lower(): (v or "").strip()
                   for k, v in raw.items()}
            if not row.get("date"):
                continue
            try:
                d = date.fromisoformat(row["date"][:10]).isoformat()
                close = float(row["close"])
                # cella vuota = buco nella serie vol (ffill limite 5, come live)
                vix = float(row["vix"]) if row.get("vix") else None
                vxn = float(row["vxn"]) if row.get("vxn") else None
                vix3m = float(row["vix3m"]) if row.get("vix3m") else None
            except ValueError as e:
                raise ValueError(f"riga {n} non valida: {e}") from e
            # float() accetta nan/inf: nan<=0 e' False e inf>0 e' True, quindi
            # senza isfinite passavano e avvelenavano feature e metriche.
            if not all(math.isfinite(x) and x > 0
                       for x in (close, vix, vxn, vix3m) if x is not None):
                raise ValueError(
                    f"riga {n}: prezzi/indici vol devono essere finiti e > 0")
            righe.append({"date": d, "close": close, "vix": vix,
                          "vxn": vxn, "vix3m": vix3m})
    righe.sort(key=lambda r: r["date"])
    for a, b in zip(righe, righe[1:]):
        if a["date"] == b["date"]:
            raise ValueError(f"data duplicata nel CSV: {a['date']}")
    if len(righe) < 300:
        raise ValueError(f"storia insufficiente: {len(righe)} righe (min 300)")
    return righe


def fixture_sintetica(n=1600, seed=20261222):
    """Serie sintetica deterministica con clustering di volatilita'.

    Due regimi (calma/stress) con persistenza: la vol di domani dipende da
    quella di oggi, quindi un modello sulle feature deve battere la
    climatologia se il protocollo e' corretto. Solo per --selftest/test:
    nessun numero qui dentro descrive un mercato vero.
    """
    rng = random.Random(seed)
    righe, px, stress = [], 10000.0, False
    d = date(2018, 1, 2)
    for _ in range(n):
        while d.weekday() >= 5:
            d += timedelta(days=1)
        if rng.random() < (0.03 if stress else 0.015):
            stress = not stress
        sigma = 0.022 if stress else 0.008
        r = rng.gauss(-0.0006 if stress else 0.0004, sigma)
        px *= math.exp(r)
        vol = sigma * math.sqrt(252) * 100
        vix = max(9.0, vol * rng.uniform(0.95, 1.25))
        righe.append({"date": d.isoformat(), "close": px, "vix": vix,
                      "vxn": vix * rng.uniform(1.02, 1.12),
                      "vix3m": vix * rng.uniform(0.98, 1.10)})
        d += timedelta(days=1)
    return righe


# ------------------------------------------------------- feature/target ----
def _rv(rendimenti):
    """RV annualizzata % di una finestra di rendimenti log (std ddof=1)."""
    m = sum(rendimenti) / len(rendimenti)
    var = sum((x - m) ** 2 for x in rendimenti) / (len(rendimenti) - 1)
    return math.sqrt(var) * math.sqrt(252) * 100


def _ffill(valori, limite=5):
    """Ultimo valore noto a t, indietro al massimo `limite` sedute.

    Stessa semantica di termometro_vol._ffill (li' su dict {data: valore},
    qui sulla lista allineata alle righe): il valore noto copre le 5 sedute
    di buco successive, alla sesta torna None. Senza questo, un buco di un
    giorno in VXN/VIX3M qui diventava proxy/missing mentre nel live la
    feature usava il valore portato avanti: feature diverse, stesso nome.
    """
    out, ultimo, eta = [], None, limite + 1
    for v in valori:
        if v is not None:
            ultimo, eta = v, 0
        else:
            eta += 1
        out.append(ultimo if eta <= limite else None)
    return out


def costruisci_dataset(righe):
    """Righe grezze -> [{date, x:[9 feature], y:{target:0/1|None}}].

    y e' None quando la finestra forward esce dalla serie: quelle righe non
    entrano ne' in train ne' in test per quel target (niente label inventate).
    Le feature replicano termometro_vol.calcola_feature riga per riga.
    """
    for r in righe:
        for campo in ("close", "vix", "vxn", "vix3m"):
            v = r.get(campo)
            if v is None and campo != "close":
                continue
            if isinstance(v, bool) or not isinstance(v, (int, float)) \
                    or not math.isfinite(v) or v <= 0:
                raise ValueError(f"{r.get('date')}: {campo}={v!r} non finito/positivo")
    chiusure = [r["close"] for r in righe]
    vix_s = _ffill([r.get("vix") for r in righe])
    vxn_s = _ffill([r.get("vxn") for r in righe])
    vix3m_s = _ffill([r.get("vix3m") for r in righe])
    rend = [None] + [math.log(chiusure[i] / chiusure[i - 1])
                     for i in range(1, len(righe))]
    alpha = 1 - 0.5 ** (1 / 12)
    semi = {}
    for nome, segno in (("semineg", -1), ("semipos", 1)):
        var, valori = None, []
        for i, x in enumerate(rend):
            if x is None:
                valori.append(None)
                continue
            parte = min(x, 0.0) if segno < 0 else max(x, 0.0)
            var = parte ** 2 if var is None else alpha * parte ** 2 + (1 - alpha) * var
            valori.append(math.sqrt(var * 252) * 100 if i >= 20 else None)
        semi[nome] = valori

    out = []
    for i in range(252, len(righe)):
        # come calcola_feature live: senza VIX (buco oltre il ffill) la
        # seduta non ha feature complete e non entra nel dataset
        if semi["semineg"][i] is None or vix_s[i] is None:
            continue
        ultimi5 = rend[i - 4:i + 1]
        vxn_eff = vxn_s[i] if vxn_s[i] is not None else vix_s[i]
        rv_ewma = math.sqrt(semi["semineg"][i] ** 2 + semi["semipos"][i] ** 2)
        ratio = (vix_s[i] / vix3m_s[i]) if vix3m_s[i] else None
        x = [
            math.log(max(_rv(ultimi5), 1.0)),
            math.log(max(semi["semineg"][i], 0.5)),
            math.log(max(semi["semipos"][i], 0.5)),
            min(0.0, sum(ultimi5)),
            chiusure[i] / max(chiusure[i - 251:i + 1]) - 1,
            math.log(vxn_eff),
            (vxn_eff ** 2 - rv_ewma ** 2) / 100.0,
            ratio if ratio is not None else 1.0,
            0.0 if ratio is not None else 1.0,
        ]
        y = {}
        for nome, orizzonte in TARGETS.items():
            if i + orizzonte >= len(righe):
                y[nome] = None
            elif nome == "dd5":
                y[nome] = int(min(chiusure[i + 1:i + 6]) / chiusure[i] - 1 <= SOGLIA_DD5)
            else:
                y[nome] = int(_rv(rend[i + 1:i + 1 + orizzonte]) > SOGLIA_RV)
        out.append({"date": righe[i]["date"], "idx": i, "x": x, "y": y})
    return out


# ------------------------------------------------------------- logistica ----
def _sigmoide(z):
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-min(z, 40.0)))
    e = math.exp(max(z, -40.0))
    return e / (1.0 + e)


def _risolvi(A, b):
    """Sistema lineare piccolo (<=10x10) con pivot parziale (Gauss)."""
    n = len(b)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(M[r][col]))
        if abs(M[piv][col]) < 1e-12:
            M[piv][col] = 1e-12
        M[col], M[piv] = M[piv], M[col]
        for r in range(n):
            if r != col and M[r][col]:
                f = M[r][col] / M[col][col]
                for c in range(col, n + 1):
                    M[r][c] -= f * M[col][c]
    return [M[i][n] / M[i][i] for i in range(n)]


def _valida_C(C, nome="C"):
    """C finito e > 0: nan/inf/bool non sono una penalita' (lambda=1/(C*n)
    diventava nan/0 in silenzio e il fit usciva comunque)."""
    if isinstance(C, bool) or not isinstance(C, (int, float)) \
            or not math.isfinite(C) or C <= 0:
        raise ValueError(f"--{nome} deve essere finito e > 0, non {C!r}")
    return float(C)


def fit_logistica(X, y, C=0.01, w0=None, max_iter=50, tol=1e-9):
    """Logistica L2 via Newton/IRLS su feature GIA' standardizzate.

    Obiettivo: media log-loss + (lambda/2)||w||^2, lambda=1/(C*n), intercetta
    non penalizzata (parametrizzazione sklearn). Ritorna [intercetta, *coef].
    """
    C = _valida_C(C)
    n, d = len(X), len(X[0])
    lam = 1.0 / (C * n)
    w = list(w0) if w0 and len(w0) == d + 1 else [0.0] * (d + 1)
    for _ in range(max_iter):
        grad = [0.0] * (d + 1)
        hess = [[0.0] * (d + 1) for _ in range(d + 1)]
        for xi, yi in zip(X, y):
            z = w[0] + sum(wj * xj for wj, xj in zip(w[1:], xi))
            p = _sigmoide(z)
            diff, peso = p - yi, max(p * (1 - p), 1e-9)
            riga = [1.0] + xi
            for a in range(d + 1):
                grad[a] += diff * riga[a]
                ha = hess[a]
                pa = peso * riga[a]
                for bcol in range(a, d + 1):
                    ha[bcol] += pa * riga[bcol]
        for a in range(d + 1):
            grad[a] /= n
            for bcol in range(a, d + 1):
                hess[a][bcol] /= n
                hess[bcol][a] = hess[a][bcol]
            if a > 0:
                grad[a] += lam * w[a]
                hess[a][a] += lam
        passo = _risolvi(hess, grad)
        w = [wj - pj for wj, pj in zip(w, passo)]
        if max(abs(pj) for pj in passo) < tol:
            break
    return w


def _predici(w, X):
    return [_sigmoide(w[0] + sum(wj * xj for wj, xj in zip(w[1:], xi)))
            for xi in X]


def _standardizza(train_X, *altri):
    """Scaler stimato sul solo train; applicato a train e agli altri blocchi."""
    n, d = len(train_X), len(train_X[0])
    mean = [sum(r[j] for r in train_X) / n for j in range(d)]
    scale = []
    for j in range(d):
        var = sum((r[j] - mean[j]) ** 2 for r in train_X) / n
        scale.append(math.sqrt(var) if var > 1e-18 else 1.0)
    def trasforma(X):
        return [[(r[j] - mean[j]) / scale[j] for j in range(d)] for r in X]
    return (trasforma(train_X),) + tuple(trasforma(X) for X in altri)


# -------------------------------------------------------------- metriche ----
def brier(p, y):
    return sum((pi - yi) ** 2 for pi, yi in zip(p, y)) / len(y)


def logloss(p, y, eps=1e-15):
    return -sum(yi * math.log(max(pi, eps)) + (1 - yi) * math.log(max(1 - pi, eps))
                for pi, yi in zip(p, y)) / len(y)


def ece(p, y, bin_n=10):
    """Expected Calibration Error: media pesata |p media - frequenza| per bin."""
    totale = 0.0
    for b in range(bin_n):
        lo, hi = b / bin_n, (b + 1) / bin_n
        coppie = [(pi, yi) for pi, yi in zip(p, y)
                  if lo <= pi < hi or (b == bin_n - 1 and pi == 1.0)]
        if coppie:
            totale += len(coppie) / len(y) * abs(
                sum(pi for pi, _ in coppie) / len(coppie)
                - sum(yi for _, yi in coppie) / len(coppie))
    return totale


def _metriche(p, y):
    return {"brier": round(brier(p, y), 6), "logloss": round(logloss(p, y), 6),
            "ece": round(ece(p, y), 6)}


# ----------------------------------------------------------- walk-forward ----
def walk_forward(dataset, target, min_train=1000, block=126, C=0.01, C_vxn=None):
    """Expanding WF con purge=orizzonte. Ritorna metriche pooled OOS + fold.

    C_vxn: penalita' della baseline solo-VXN, separata da quella del modello
    (in config il vxn_solo di dd5 ha C=10.0, il modello 0.01); None = C.
    """
    C = _valida_C(C)
    C_vxn = C if C_vxn is None else _valida_C(C_vxn, "C-vxn")
    orizzonte = TARGETS[target]
    dati = [r for r in dataset if r["y"][target] is not None]
    if len(dati) < min_train + orizzonte + 1:
        raise ValueError(
            f"{target}: {len(dati)} righe etichettate, servono > "
            f"min_train({min_train})+purge({orizzonte}): abbassa --min-train")
    p_mod, p_clim, p_vxn, y_test, folds = [], [], [], [], []
    w_mod = w_vxn = None
    inizio_test = min_train + orizzonte
    while inizio_test < len(dati):
        fine_test = min(inizio_test + block, len(dati))
        # purge: le ultime `orizzonte` righe prima del test restano fuori dal
        # train, cosi' la label piu' recente del train finisce prima del test.
        train = dati[:inizio_test - orizzonte]
        test = dati[inizio_test:fine_test]
        assert train[-1]["idx"] + orizzonte < test[0]["idx"], "purge violata"
        y_train = [r["y"][target] for r in train]
        y_t = [r["y"][target] for r in test]

        Xtr, Xte = _standardizza([r["x"] for r in train], [r["x"] for r in test])
        w_mod = fit_logistica(Xtr, y_train, C=C, w0=w_mod)
        p_mod += _predici(w_mod, Xte)

        j = FEATURES.index("logvxn")
        Xtr1, Xte1 = _standardizza([[r["x"][j]] for r in train],
                                   [[r["x"][j]] for r in test])
        w_vxn = fit_logistica(Xtr1, y_train, C=C_vxn, w0=w_vxn)
        p_vxn += _predici(w_vxn, Xte1)

        base_train = sum(y_train) / len(y_train)
        p_clim += [base_train] * len(test)
        y_test += y_t
        folds.append({"test_da": test[0]["date"], "test_a": test[-1]["date"],
                      "n_train_purgato": len(train), "n_test": len(test),
                      "base_train": round(base_train, 4)})
        inizio_test = fine_test
    return {
        "target": target, "orizzonte_purge": orizzonte, "C": C, "C_vxn": C_vxn,
        "n_oos": len(y_test), "base_oos": round(sum(y_test) / len(y_test), 4),
        "modello": _metriche(p_mod, y_test),
        "climatologia": _metriche(p_clim, y_test),
        "solo_vxn": _metriche(p_vxn, y_test),
        "folds": folds,
    }


def valuta(righe, targets, min_train=1000, block=126, C=0.01, C_vxn=None):
    C = _valida_C(C)
    C_vxn = C if C_vxn is None else _valida_C(C_vxn, "C-vxn")
    dataset = costruisci_dataset(righe)
    # proxy/assenza DOPO il ffill limite 5 e sulle sole righe del dataset:
    # un buco coperto dal carry-forward non e' un proxy e non va dichiarato tale
    vxn_s = _ffill([r.get("vxn") for r in righe])
    return {
        "righe_input": len(righe),
        "periodo": [righe[0]["date"], righe[-1]["date"]],
        "vxn_proxy_vix": any(vxn_s[r["idx"]] is None for r in dataset),
        "vix3m_assente": any(r["x"][FEATURES.index("ratio_missing")] for r in dataset),
        "protocollo": {"expanding": True, "purge": "orizzonte target",
                       "min_train": min_train, "block": block, "C": C,
                       "C_vxn": C_vxn, "scaler": "solo train di fold"},
        "risultati": [walk_forward(dataset, t, min_train, block, C, C_vxn)
                      for t in targets],
    }


def _stampa(report):
    print(f"input: {report['righe_input']} righe {report['periodo'][0]}.."
          f"{report['periodo'][1]}"
          f"{' (VXN proxy VIX)' if report['vxn_proxy_vix'] else ''}"
          f"{' (VIX3M assente)' if report['vix3m_assente'] else ''}")
    for r in report["risultati"]:
        print(f"\n{r['target']} (purge {r['orizzonte_purge']}, C={r['C']}, "
              f"C_vxn={r.get('C_vxn', r['C'])}): "
              f"OOS n={r['n_oos']} base={r['base_oos']:.3f} "
              f"fold={len(r['folds'])}")
        for nome in ("modello", "climatologia", "solo_vxn"):
            m = r[nome]
            print(f"  {nome:<14} Brier {m['brier']:.4f}  "
                  f"log-loss {m['logloss']:.4f}  ECE {m['ece'] * 100:.2f}pp")


def selftest(C=0.01, C_vxn=None):
    """Fixture sintetica in memoria: nessuna rete, esito deterministico."""
    righe = fixture_sintetica()
    report = valuta(righe, list(TARGETS), min_train=400, block=63, C=C, C_vxn=C_vxn)
    for r in report["risultati"]:
        assert r["n_oos"] > 0 and r["folds"], r
        for nome in ("modello", "climatologia", "solo_vxn"):
            m = r[nome]
            assert 0.0 <= m["brier"] <= 1.0 and 0.0 <= m["ece"] <= 1.0, m
            assert math.isfinite(m["logloss"]), m
        # expanding: il train purgato cresce strettamente a ogni fold
        treni = [f["n_train_purgato"] for f in r["folds"]]
        assert treni == sorted(treni) and len(set(treni)) == len(treni), treni
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("csv", nargs="?", help="CSV locale date,close,vix[,vxn][,vix3m]")
    ap.add_argument("--selftest", action="store_true",
                    help="fixture sintetica deterministica, nessuna rete")
    ap.add_argument("--target", choices=[*TARGETS, "all"], default="all")
    ap.add_argument("--min-train", type=int, default=1000)
    ap.add_argument("--block", type=int, default=126)
    ap.add_argument("--C", type=float, default=0.01)
    ap.add_argument("--C-vxn", type=float, default=None,
                    help="C della baseline solo-VXN (default: --C; "
                         "config dd5 vxn_solo C=10.0)")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest == bool(args.csv):
        ap.error("serve esattamente uno tra CSV locale e --selftest")
    if args.min_train < 50 or args.block < 1:
        ap.error("--min-train>=50, --block>=1")
    for _nome, _val in (("C", args.C), ("C-vxn", args.C_vxn)):
        if _val is not None and (not math.isfinite(_val) or _val <= 0):
            ap.error(f"--{_nome} deve essere finito e > 0, non {_val!r}")
    try:
        if args.selftest:
            report = selftest(C=args.C, C_vxn=args.C_vxn)
            report["fonte"] = "fixture sintetica --selftest (nessuna rete)"
        else:
            targets = list(TARGETS) if args.target == "all" else [args.target]
            report = valuta(leggi_csv(Path(args.csv)), targets,
                            args.min_train, args.block, args.C, args.C_vxn)
            report["fonte"] = f"CSV locale: {args.csv}"
    except (ValueError, OSError) as e:
        print(f"errore: {e}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=1))
    else:
        print(report["fonte"])
        _stampa(report)
        if args.selftest:
            print("\nselftest OK (fixture sintetica: valida il protocollo, "
                  "non descrive un mercato)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
