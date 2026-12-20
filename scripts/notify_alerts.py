#!/usr/bin/env python3
"""NOTIFICHE ALERT (v113) — best-effort, ANTI-FRAGILE: qualunque cosa succeda qui dentro
(token scaduto, rete assente) lo script logga e esce SEMPRE 0 — la pipeline dati non deve
mai fallire per colpa di una notifica.

Cosa notifica (solo VARIAZIONI rispetto all'ultimo alert inviato, dedup via
config/alert_state.json committato dal CI):
  - stop trailing VIOLATI su posizioni (critico: richiede decisione oggi);
  - alert di data quality nuovi (dato macro stale/unreliable);
  - nuovi setup [TURNAROUND SQUEEZE RISK] in watchlist (opportunità speculativa).

Canale UNICO: GitHub Issue sul repo (GITHUB_TOKEN nativo del workflow, zero secret) → GitHub
manda la sua notifica app/email all'owner. WhatsApp/CallMeBot ed email SMTP RIMOSSI per
decisione del CEO (lug 2026 — non reintrodurli).

Lo stato dedup viene aggiornato SOLO se il canale va a buon fine: se fallisce, si ritenta
al run successivo."""
import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "data.json"
STATE = ROOT / "config" / "alert_state.json"


def collect_alerts(data):
    """Estrae le tre famiglie di alert correnti da data.json (liste ordinate → firma stabile).
    La condizione squeeze DUPLICA volutamente squeezeSetup() di app.js (stessa coppia
    pipeline/JS di validate_macro/validateMacroData): short ≥20% + RVol >2 + sopra SMA50."""
    stops = []  # v551: stop ratchet rimosso
    dq_raw = sorted(data.get("data_quality", {}).get("alerts") or [])
    # v558 firma stabile per famiglia/chiave: il dettaglio (percentuali, date) puo'
    # cambiare a ogni run senza creare una nuova issue per lo stesso evento.
    dq = sorted({str(x).split(":")[0].strip() for x in dq_raw})
    squeeze = sorted(
        r["ticker"] for r in data.get("watchlist", [])
        if ((r.get("stats") or {}).get("short_float") or 0) >= 0.20
        and (r.get("vol_ratio") or 0) > 2.0
        and (r.get("sma50_dist_pct") or 0) > 0
    )
    # MACRO SHOCK ALERT v125: firma = elenco fonti oltre -2% (dedup: se non cambia, niente doppio invio)
    sh = (data.get("macro", {}) or {}).get("shock_alert") or {}
    shock = sorted(str(s.get("src")) for s in sh.get("sources", [])) if sh.get("active") else []
    shock_dettaglio = sorted(f"{s['src']} {s['chg']}%" for s in sh.get("sources", [])) if sh.get("active") else []
    return {"stops": stops, "dq": dq, "dq_dettaglio": dq_raw, "squeeze": squeeze,
            "shock": shock, "shock_dettaglio": shock_dettaglio}


def diff_alerts(current, previous):
    """Solo le NOVITÀ (presenti ora, assenti nell'ultimo alert inviato)."""
    prev = previous or {}
    # compatibilita' stato pre-v558: shock/dq contenevano dettaglio variabile.
    prev_norm = dict(prev)
    if prev.get("shock"):
        prev_norm["shock"] = sorted({str(x).rsplit(" ", 1)[0] if str(x).endswith("%") else str(x) for x in prev["shock"]})
    if prev.get("dq"):
        prev_norm["dq"] = sorted({str(x).split(":")[0].strip() for x in prev["dq"]})
    return {k: sorted(set(current.get(k, [])) - set(prev_norm.get(k, [])))
            for k in ("stops", "dq", "squeeze", "shock")}


FAMIGLIE = {
    "shock": "alert-macro-shock",
    "dq": "alert-data-quality",
    "squeeze": "alert-squeeze",
    "custom": "alert-pipeline",
}

def famiglia_alert(new):
    for k in ("shock", "dq", "squeeze"):
        if new.get(k):
            return FAMIGLIE[k]
    return "alert-data-quality"

def build_message(new, data, current=None, famiglia=None):
    """v571: con `famiglia`, il messaggio porta SOLO quella famiglia: ogni
    famiglia ha la sua Issue (label distinta), cosi' la chiusura/rientro di
    una non chiude ne' nasconde l'altra. Senza famiglia: forma storica."""
    parts = []
    current = current or {}
    if famiglia is not None:
        new = {k: (v if k == famiglia else []) for k, v in new.items()}
    if new.get("shock"):
        dettaglio = current.get("shock_dettaglio") or new["shock"]
        parts.append("🚨 MACRO SHOCK ALERT: " + " · ".join(dettaglio)
                     + " (Asia/futures oltre -2% con Wall Street chiusa) → evidenza macro da valutare, nessuna azione imposta.")
    if new.get("squeeze"):
        parts.append("⚡ TURNAROUND SQUEEZE setup: " + ", ".join(new["squeeze"])
                     + " (short≥20% + volumi anomali + sopra SMA50) — evidenza descrittiva, nessuna azione imposta.")
    if new.get("dq"):
        dettaglio = current.get("dq_dettaglio") or new["dq"]
        parts.append("🟡 Data quality: " + ", ".join(dettaglio))
    if not parts:
        return None
    return "Trading Dashboard — alert " + data.get("updated_at", "") + "\n" + "\n".join(parts) \
        + "\nhttps://oigres85.github.io/Trading/"


def _api(path, method="GET", payload=None):
    token = os.environ.get("GITHUB_TOKEN")
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not (token and repo):
        return None
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}{path}",
        data=json.dumps(payload).encode() if payload is not None else None,
        method=method,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}

def assicura_label(label):
    try:
        _api("/labels", "POST", {"name": label, "color": "B60205",
                                 "description": f"Trading {label}"})
    except Exception:
        pass  # esiste gia' o best-effort: la creazione issue resta il segnale

def chiudi_superate(label, conserva_numero=None):
    """Chiude best-effort le issue alert vecchie della SOLA famiglia `label`
    (v571: niente piu' sweep sulla label generica `alert` — una Issue storica
    generica puo' portare un'altra famiglia ancora attiva, e chiuderla dal
    rientro di questa la nascondeva; le generiche restano da chiudere a mano,
    dichiarate). Mai chiude freshness/pipeline dedicate."""
    try:
        labels = [label] if label != "alert" else []
        visti = set()
        for lab in labels:
            q = urllib.parse.quote(lab)
            # v559: chiudendo mentre si pagina, la lista si accorcia e la pagina 2
            # salta 100 issue (208 -> 98 al primo run v558). Si rilegge sempre la
            # prima pagina finche' non restano issue chiudibili.
            for _ in range(20):
                issues = _api(f"/issues?state=open&labels={q}&per_page=100&page=1") or []
                chiudibili = [i for i in issues
                              if i.get("number") and i.get("number") not in visti
                              and i.get("number") != conserva_numero
                              and not i.get("pull_request")]
                if not chiudibili:
                    break
                for issue in chiudibili:
                    n = issue.get("number")
                    visti.add(n)
                    _api(f"/issues/{n}", "PATCH", {"state": "closed", "state_reason": "not_planned"})
    except Exception as e:  # noqa: BLE001
        print(f"!! notify chiusura superate: {e}", file=sys.stderr)


def send_test():
    """Modalità --test (diagnostica): apre una Issue di prova (bypassa dedup e soglie).
    Utile solo in Actions, dove GITHUB_TOKEN e GITHUB_REPOSITORY sono automatici."""
    msg = ("✅ Trading Dashboard — TEST NOTIFICHE "
           + datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
           + "\nSe vedi questa Issue, il canale di notifica è configurato bene.")
    try:
        ok = bool(send_github_issue(msg))
    except Exception as e:  # noqa: BLE001
        ok = False
        print(f"!! notify --test: {e}", file=sys.stderr)
    if not ok:
        print("!! notify --test: Issue non creata (GITHUB_TOKEN/GITHUB_REPOSITORY presenti "
              "solo in Actions).", file=sys.stderr)
    return ok


def send_github_issue(msg, label="alert-data-quality"):
    token = os.environ.get("GITHUB_TOKEN")
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not (token and repo):
        return False
    assicura_label(label)
    titolo = "⚠ Alert dashboard — " + str(msg.splitlines()[0]).replace("Trading Dashboard — alert ", "")[:80]
    body = json.dumps({"title": titolo, "body": msg, "labels": [label]}).encode()
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/issues", data=body, method="POST",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        ok = r.status in (200, 201)
        numero = None
        if ok:
            try:
                numero = json.loads(r.read() or b"{}").get("number")
            except Exception:
                numero = None
    print("notify: GitHub Issue", "creata" if ok else f"HTTP {r.status}")
    # v559: restituisce il numero, cosi' la pulizia delle superate conserva la nuova.
    return numero if ok else None


def _load_state():
    if STATE.exists():
        try:
            return json.loads(STATE.read_text())
        except Exception:  # noqa: BLE001 — stato corrotto: si riparte da zero
            return {}
    return {}


def send_custom(text):
    """Modalità --custom (v116): messaggio diretto in cascata canali, usata dal RED TEAM
    in CI quando gli invarianti del motore falliscono su dati freschi. Dedup per
    giorno+testo: un workflow rotto che gira ogni ora non deve spammare notifiche."""
    state = _load_state()
    sig = datetime.now(timezone.utc).strftime("%Y-%m-%d") + "|" + text[:120]
    if state.get("last_custom") == sig:
        print("notify: custom già inviato oggi (dedup)")
        return
    msg = "⚠ TRADING DASHBOARD — RED TEAM\n" + text
    try:
        numero = send_github_issue(msg, "alert-pipeline")
        if numero:
            chiudi_superate("alert-pipeline", conserva_numero=numero)
            state["last_custom"] = sig
            STATE.write_text(json.dumps(state, indent=1))
            return
    except Exception as e:  # noqa: BLE001
        print(f"!! notify custom: {e}", file=sys.stderr)
    print("!! notify custom: Issue non creata", file=sys.stderr)


def verifiche():
    """Prove senza rete (v568, BUG-09): main() non deve cancellare last_custom da STATE,
    in nessuno dei due rami (nessuna novita' / alert inviato). STATE e DATA puntano a
    file temporanei; send_github_issue e chiudi_superate sono sostituiti in memoria."""
    import tempfile
    V = []
    g = globals()
    salva = {k: g[k] for k in ("STATE", "DATA", "send_github_issue", "chiudi_superate", "_api")}
    argv_salva = sys.argv
    chiudi_orig = chiudi_superate   # i rami sopra la sostituiscono in globals()
    try:
        with tempfile.TemporaryDirectory() as td:
            g["STATE"] = Path(td) / "alert_state.json"
            g["DATA"] = Path(td) / "data.json"
            g["chiudi_superate"] = lambda *a, **k: None
            sys.argv = ["notify_alerts.py"]
            # ramo 1: nessuna novita' (data vuota, nessun alert corrente)
            g["STATE"].write_text(json.dumps({"last_custom": "2026-12-20|redteam",
                                              "last_alerted": {}, "updated": "x"}))
            g["DATA"].write_text(json.dumps({"updated_at": "2026-12-20T00:00:00Z"}))
            main()
            s1 = json.loads(g["STATE"].read_text())
            V.append(("main senza novita': last_custom preservato in STATE",
                      s1.get("last_custom") == "2026-12-20|redteam" and "last_alerted" in s1,
                      str(sorted(s1))))
            # ramo 2: alert nuovo e invio riuscito (issue finta, nessuna rete)
            g["send_github_issue"] = lambda msg, label="alert-data-quality": 123
            g["STATE"].write_text(json.dumps({"last_custom": "2026-12-20|redteam",
                                              "last_alerted": {}, "updated": "x"}))
            g["DATA"].write_text(json.dumps({"updated_at": "2026-12-20T01:00:00Z",
                                             "data_quality": {"alerts": ["prezzi_seduta: stale"]}}))
            main()
            s2 = json.loads(g["STATE"].read_text())
            V.append(("main con alert inviato: last_custom preservato in STATE",
                      s2.get("last_custom") == "2026-12-20|redteam"
                      and s2.get("last_alerted", {}).get("dq") == ["prezzi_seduta"],
                      str(sorted(s2))))
            # ramo 3 (v571): shock+dq nuovi insieme -> DUE Issue, label distinte,
            # messaggi separati; la chiusura superate e' per sola famiglia.
            inviate3, chiuse3 = [], []
            def _send3(msg, label="alert-data-quality"):
                inviate3.append((label, msg))
                return 200 + len(inviate3)
            g["send_github_issue"] = _send3
            g["chiudi_superate"] = lambda label, conserva_numero=None: chiuse3.append(label)
            g["STATE"].write_text(json.dumps({"last_custom": "2026-12-20|redteam",
                                              "last_alerted": {}, "updated": "x"}))
            g["DATA"].write_text(json.dumps({
                "updated_at": "2026-12-20T02:00:00Z",
                "data_quality": {"alerts": ["prezzi_seduta: stale"]},
                "macro": {"shock_alert": {"active": True,
                                          "sources": [{"src": "KOSPI", "chg": -3.1}]}}}))
            main()
            V.append(("shock+dq nuovi: una Issue per famiglia, label e messaggi distinti",
                      [l for l, _ in inviate3] == ["alert-macro-shock", "alert-data-quality"]
                      and "MACRO SHOCK" in inviate3[0][1] and "Data quality" not in inviate3[0][1]
                      and "Data quality" in inviate3[1][1] and "MACRO SHOCK" not in inviate3[1][1]
                      and chiuse3 == ["alert-macro-shock", "alert-data-quality"],
                      str([(l, m.splitlines()[1][:40]) for l, m in inviate3])))
            # ramo 4 (v571): shock rientra, dq resta -> si chiude SOLO shock.
            chiuse4 = []
            g["chiudi_superate"] = lambda label, conserva_numero=None: chiuse4.append(label)
            g["DATA"].write_text(json.dumps({
                "updated_at": "2026-12-20T03:00:00Z",
                "data_quality": {"alerts": ["prezzi_seduta: stale"]}}))
            main()
            V.append(("rientro shock con dq attiva: chiusura della sola famiglia shock",
                      chiuse4 == ["alert-macro-shock", "alert-squeeze"]
                      and "alert-data-quality" not in chiuse4, str(chiuse4)))
            # ramo 5 (v571): chiudi_superate vera (API finta) non tocca altre label.
            chiamate5 = []
            salva_api = g["_api"]
            def _api5(path, method="GET", payload=None):
                chiamate5.append((method, path))
                if method == "GET" and "labels=alert-macro-shock" in path:
                    return [{"number": 11}] if not any(m == "PATCH" for m, _ in chiamate5) else []
                return []
            g["_api"] = _api5
            try:
                chiudi_orig("alert-macro-shock")
            finally:
                g["_api"] = salva_api
            V.append(("chiudi_superate(shock): interroga e chiude solo label shock, mai dq/generica",
                      any("labels=alert-macro-shock" in pth for _, pth in chiamate5)
                      and not any("alert-data-quality" in pth or "labels=alert&" in pth
                                  for _, pth in chiamate5)
                      and ("PATCH", "/issues/11") in chiamate5, str(chiamate5)))
    finally:
        g.update(salva)
        sys.argv = argv_salva
    return V


def main():
    if len(sys.argv) >= 2 and sys.argv[1] == "--verifiche":
        ok = True
        for nome, esito, dettaglio in verifiche():
            print(("PASS  " if esito else "FAIL  ") + nome + (f" — {dettaglio}" if dettaglio else ""))
            ok &= bool(esito)
        if not ok:
            raise SystemExit(1)
        return
    if len(sys.argv) >= 2 and sys.argv[1] == "--test":
        send_test()
        return
    if len(sys.argv) >= 3 and sys.argv[1] == "--custom":
        send_custom(sys.argv[2])
        return
    data = json.loads(DATA.read_text())
    state = _load_state()
    current = collect_alerts(data)
    new = diff_alerts(current, state.get("last_alerted"))
    msg = build_message(new, data, current)
    if not msg:
        # niente novità: aggiorna stato; se una famiglia e' rientrata, chiudi le sue
        # issue superate. Le storiche label=alert vengono ripulite alla prima famiglia attiva/rientrata.
        # v568 (BUG-09): preserva le chiavi esistenti (last_custom di send_custom):
        # riscrivere STATE con sole last_alerted/updated cancellava il dedup custom.
        state.update({"last_alerted": current, "updated": data.get("updated_at")})
        STATE.write_text(json.dumps(state, indent=1))
        for chiave, label in FAMIGLIE.items():
            if chiave in current and not current.get(chiave):
                chiudi_superate(label)
        print("notify: nessuna novità")
        return
    # v571 — UNA ISSUE PER FAMIGLIA: prima shock+dq nuovi finivano in una sola
    # Issue etichettata con la prima famiglia; al rientro di quella, la
    # chiusura chiudeva anche l'altra ancora attiva (e viceversa la pulizia
    # delle superate). Ora ogni famiglia viaggia, si chiude e si ritenta da
    # sola: lo stato dedup avanza solo per le famiglie davvero inviate.
    famiglie_new = [k for k in ("shock", "dq", "squeeze") if new.get(k)]
    inviate, fallite = [], []
    for fam in famiglie_new:
        try:
            msg_fam = build_message(new, data, current, famiglia=fam)
            numero = send_github_issue(msg_fam, FAMIGLIE[fam]) if msg_fam else None
            if numero:
                chiudi_superate(FAMIGLIE[fam], conserva_numero=numero)
                inviate.append(fam)
            else:
                fallite.append(fam)
        except Exception as e:  # noqa: BLE001
            print(f"!! notify {fam}: {e}", file=sys.stderr)
            fallite.append(fam)
    if inviate:
        # v568 (BUG-09): preserva le chiavi esistenti (last_custom di send_custom).
        # v571: last_alerted avanza per le sole famiglie inviate (e per quelle
        # senza novita'); una famiglia fallita resta al valore precedente e
        # viene ritentata al prossimo run, senza duplicare le altre.
        prev = state.get("last_alerted") or {}
        nuovo_stato = dict(current)
        for fam in fallite:
            nuovo_stato[fam] = prev.get(fam, [])
        state.update({"last_alerted": nuovo_stato, "updated": data.get("updated_at")})
        STATE.write_text(json.dumps(state, indent=1))
    if fallite:
        print(f"!! notify: Issue non create per {', '.join(fallite)} — si ritenta al prossimo run",
              file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001 — ANTI-FRAGILE: mai bloccare la pipeline
        print(f"!! notify_alerts (best-effort, pipeline NON bloccata): {e}", file=sys.stderr)
    sys.exit(0)
