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
        # v572: nel corpo Issue (pubblica) SOLO le chiavi dq, mai il dettaglio
        # grezzo: puo' portare valori di carico (qty lotti, PMC) del libro.
        # Il dettaglio resta in dashboard/data.json. Difensivo: anche se un
        # chiamante passa stringhe "chiave: dettaglio", qui si taglia al ':'.
        chiavi = sorted({str(x).split(":")[0].strip() for x in new["dq"]})
        parts.append("🟡 Data quality: " + ", ".join(chiavi)
                     + " (dettaglio in dashboard, non in Issue pubblica)")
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


def _fonte_custom(text):
    """v572: sorgente di un --custom dall'intestazione del testo (il workflow
    non passa un id fonte e qui non si tocca il workflow): 'RED TEAM FALLITO
    — ...' -> 'RED TEAM', 'COHERENCE CHECK FALLITO ...' -> 'COHERENCE CHECK',
    'EMIT MACRO PACK FALLITO ...' -> 'EMIT MACRO PACK'. Generico: testa prima
    di FALLITO / ' —' / ' - ' / ':', altrimenti le prime tre parole."""
    t = " ".join(str(text).split())
    for sep in (" FALLITO", " —", " - ", ":"):
        if sep in t:
            testa = t.split(sep, 1)[0].strip()
            if len(testa) >= 2:
                return testa[:60].upper()
    return (" ".join(t.split()[:3]) or "CUSTOM")[:60].upper()


def _run_corrente():
    """Identita' del run CI (id+attempt): distingue un custom inviato in
    QUESTO run (alert ancora attivo: main non deve chiuderlo) da uno di un
    run precedente (se main gira e nessun custom e' partito in questo run,
    i controlli a monte sono passati: rientro). None fuori da Actions."""
    rid = os.environ.get("GITHUB_RUN_ID")
    if not rid:
        return None
    return f"{rid}.{os.environ.get('GITHUB_RUN_ATTEMPT') or '1'}"


def _custom_per_fonte(state):
    """Normalizza last_custom a {fonte: {sig, run}}. Forme storiche: stringa
    globale 'data|testo' (pre-v572: la fonte si ricava dal testo, run ignoto)
    e dict fonte->stringa. {} = rientro esplicito registrato da main()."""
    lc = (state or {}).get("last_custom")
    if isinstance(lc, dict):
        out = {}
        for fonte, v in lc.items():
            if isinstance(v, dict):
                out[str(fonte)] = {"sig": str(v.get("sig") or ""), "run": v.get("run")}
            elif v is not None:
                out[str(fonte)] = {"sig": str(v), "run": None}
        return out
    if isinstance(lc, str) and lc:
        testo = lc.split("|", 1)[1] if "|" in lc else lc
        return {_fonte_custom(testo): {"sig": lc, "run": None}}
    return {}


def send_custom(text):
    """Modalità --custom (v116): allarme diretto, usato in CI quando un
    controllo a monte fallisce (red team, coherence, emit). v572: dedup
    PER FONTE — last_custom e' {fonte: {sig, run}}, non una firma globale:
    prima l'invio della fonte B sovrascriveva la firma di A e A, ancora
    rotta lo stesso giorno, rispediva a ogni run. Dedup per fonte+giorno+
    testo: un workflow rotto che gira ogni ora non deve spammare."""
    state = _load_state()
    fonte = _fonte_custom(text)
    sig = datetime.now(timezone.utc).strftime("%Y-%m-%d") + "|" + text[:120]
    per_fonte = _custom_per_fonte(state)
    if per_fonte.get(fonte, {}).get("sig") == sig:
        print(f"notify: custom {fonte} già inviato oggi (dedup per fonte)")
        return
    msg = "⚠ TRADING DASHBOARD — RED TEAM\n" + text
    try:
        numero = send_github_issue(msg, "alert-pipeline")
        if numero:
            chiudi_superate("alert-pipeline", conserva_numero=numero)
            per_fonte[fonte] = {"sig": sig, "run": _run_corrente()}
            state["last_custom"] = per_fonte
            STATE.write_text(json.dumps(state, indent=1))
            return
    except Exception as e:  # noqa: BLE001
        print(f"!! notify custom: {e}", file=sys.stderr)
    print("!! notify custom: Issue non creata", file=sys.stderr)


def _stato_alerted(current):
    """last_alerted da committare: senza dq_dettaglio (v572: il dettaglio
    grezzo puo' portare qty/PMC del libro e alert_state.json e' nel repo
    pubblico; al dedup servono solo le chiavi)."""
    return {k: v for k, v in current.items() if k != "dq_dettaglio"}


def _chiudi_rientrate(current, state):
    """v572: chiusura delle famiglie rientrate in ENTRAMBI i rami di main()
    (prima solo nel ramo senza novita': shock rientrato mentre una dq nuova
    veniva inviata restava aperto) + chiusura alert-pipeline a run verde.
    main() gira nel workflow DOPO emit/coherence/redteam: se nessun custom
    e' partito in questo run, quei controlli sono passati e l'alert
    pipeline e' rientrato -> chiudi e azzera il dedup per fonte ({} =
    rientro esplicito, cosi' una ricaduta lo stesso giorno riallerta e il
    merge di rebase non resuscita le firme vecchie). Se un custom e' partito
    in questo stesso run, non si tocca nulla (BUG-09: preservato)."""
    for chiave in ("shock", "dq", "squeeze"):
        if not current.get(chiave):
            chiudi_superate(FAMIGLIE[chiave])
    run = _run_corrente()
    per_fonte = _custom_per_fonte(state)
    if run is not None and any(v.get("run") == run for v in per_fonte.values()):
        return
    chiudi_superate(FAMIGLIE["custom"])
    state["last_custom"] = {}


def verifiche():
    """Prove senza rete. v568/BUG-09: main() non cancella un custom partito
    in QUESTO run; v572: last_custom per fonte, rientro custom a run verde
    chiude alert-pipeline e azzera il dedup, famiglie rientrate chiuse anche
    nel ramo inviate, corpo Issue dq senza dettaglio/valori di carico.
    STATE e DATA temporanei; send_github_issue/chiudi_superate sostituiti."""
    import tempfile
    V = []
    g = globals()
    salva = {k: g[k] for k in ("STATE", "DATA", "send_github_issue", "chiudi_superate", "_api")}
    argv_salva = sys.argv
    env_salva = {k: os.environ.get(k) for k in ("GITHUB_RUN_ID", "GITHUB_RUN_ATTEMPT")}
    chiudi_orig = chiudi_superate   # i rami sotto la sostituiscono in globals()
    # custom partito in questo run (run 999.1): da preservare, mai chiudere
    custom_questo_run = {"RED TEAM": {"sig": "2026-12-20|RED TEAM FALLITO x",
                                      "run": "999.1"}}
    try:
        os.environ["GITHUB_RUN_ID"] = "999"
        os.environ["GITHUB_RUN_ATTEMPT"] = "1"
        with tempfile.TemporaryDirectory() as td:
            g["STATE"] = Path(td) / "alert_state.json"
            g["DATA"] = Path(td) / "data.json"
            chiuse = []
            g["chiudi_superate"] = lambda label, conserva_numero=None: chiuse.append(label)
            sys.argv = ["notify_alerts.py"]
            # ramo 1: nessuna novita', custom di QUESTO run -> preservato,
            # alert-pipeline NON chiusa (il controllo a monte e' fallito ora)
            chiuse.clear()
            g["STATE"].write_text(json.dumps({"last_custom": custom_questo_run,
                                              "last_alerted": {}, "updated": "x"}))
            g["DATA"].write_text(json.dumps({"updated_at": "2026-12-20T00:00:00Z"}))
            main()
            s1 = json.loads(g["STATE"].read_text())
            V.append(("main senza novita': custom di questo run preservato, pipeline non chiusa",
                      s1.get("last_custom") == custom_questo_run and "last_alerted" in s1
                      and "alert-pipeline" not in chiuse,
                      f"{sorted(s1)} chiuse={chiuse}"))
            # ramo 2: alert nuovo inviato, custom di questo run preservato
            chiuse.clear()
            g["send_github_issue"] = lambda msg, label="alert-data-quality": 123
            g["STATE"].write_text(json.dumps({"last_custom": custom_questo_run,
                                              "last_alerted": {}, "updated": "x"}))
            g["DATA"].write_text(json.dumps({"updated_at": "2026-12-20T01:00:00Z",
                                             "data_quality": {"alerts": ["prezzi_seduta: stale"]}}))
            main()
            s2 = json.loads(g["STATE"].read_text())
            V.append(("main con alert inviato: custom di questo run preservato, pipeline non chiusa",
                      s2.get("last_custom") == custom_questo_run
                      and s2.get("last_alerted", {}).get("dq") == ["prezzi_seduta"]
                      and "alert-pipeline" not in chiuse,
                      f"{sorted(s2)} chiuse={chiuse}"))
            # ramo 3 (v571): shock+dq nuovi insieme -> DUE Issue, label distinte,
            # messaggi separati; poi chiusure rientrate (squeeze vuota, pipeline
            # verde: nessun custom in questo run, last_custom legacy azzerato).
            inviate3, chiuse3 = [], []
            def _send3(msg, label="alert-data-quality"):
                inviate3.append((label, msg))
                return 200 + len(inviate3)
            g["send_github_issue"] = _send3
            g["chiudi_superate"] = lambda label, conserva_numero=None: chiuse3.append(label)
            g["STATE"].write_text(json.dumps({"last_custom": "2026-12-19|RED TEAM FALLITO x",
                                              "last_alerted": {}, "updated": "x"}))
            g["DATA"].write_text(json.dumps({
                "updated_at": "2026-12-20T02:00:00Z",
                "data_quality": {"alerts": ["prezzi_seduta: stale"]},
                "macro": {"shock_alert": {"active": True,
                                          "sources": [{"src": "KOSPI", "chg": -3.1}]}}}))
            main()
            s3 = json.loads(g["STATE"].read_text())
            V.append(("shock+dq nuovi: una Issue per famiglia, label e messaggi distinti",
                      [l for l, _ in inviate3] == ["alert-macro-shock", "alert-data-quality"]
                      and "MACRO SHOCK" in inviate3[0][1] and "Data quality" not in inviate3[0][1]
                      and "Data quality" in inviate3[1][1] and "MACRO SHOCK" not in inviate3[1][1]
                      and chiuse3 == ["alert-macro-shock", "alert-data-quality",
                                      "alert-squeeze", "alert-pipeline"]
                      and s3.get("last_custom") == {},
                      str([(l, m.splitlines()[1][:40]) for l, m in inviate3])
                      + f" chiuse={chiuse3}"))
            # ramo 4 (v571+v572): shock rientra, dq resta -> chiude shock (e
            # squeeze vuota, pipeline verde), MAI dq ancora attiva.
            chiuse4 = []
            g["chiudi_superate"] = lambda label, conserva_numero=None: chiuse4.append(label)
            g["DATA"].write_text(json.dumps({
                "updated_at": "2026-12-20T03:00:00Z",
                "data_quality": {"alerts": ["prezzi_seduta: stale"]}}))
            main()
            V.append(("rientro shock con dq attiva: chiude shock, mai dq attiva",
                      chiuse4 == ["alert-macro-shock", "alert-squeeze", "alert-pipeline"]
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
            # ramo 6 (v572): due sorgenti custom indipendenti. A poi B poi di
            # nuovo A e B lo stesso giorno: solo 2 Issue (con la firma globale
            # B sovrascriveva A e A rispediva). Legacy stringa: dedup della
            # sua fonte preservato e migrato a dict senza perdere le altre.
            inviate6 = []
            g["send_github_issue"] = lambda msg, label="alert-pipeline": (
                inviate6.append((label, msg)), 300 + len(inviate6))[1]
            g["chiudi_superate"] = lambda label, conserva_numero=None: None
            oggi = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            g["STATE"].write_text(json.dumps(
                {"last_custom": f"{oggi}|EMIT MACRO PACK FALLITO — pacchetto vecchio",
                 "last_alerted": {}, "updated": "x"}))
            send_custom("EMIT MACRO PACK FALLITO — pacchetto vecchio")   # legacy dedup
            send_custom("RED TEAM FALLITO — invarianti violati")          # fonte A
            send_custom("COHERENCE CHECK FALLITO — C18 oltre soglia")     # fonte B
            send_custom("RED TEAM FALLITO — invarianti violati")          # A di nuovo
            send_custom("COHERENCE CHECK FALLITO — C18 oltre soglia")     # B di nuovo
            s6 = json.loads(g["STATE"].read_text())
            V.append(("due sorgenti custom indipendenti: A,B,A,B = 2 Issue, firme per fonte",
                      len(inviate6) == 2
                      and sorted(s6.get("last_custom", {}))
                          == ["COHERENCE CHECK", "EMIT MACRO PACK", "RED TEAM"]
                      and s6["last_custom"]["RED TEAM"]["run"] == "999.1",
                      f"inviate={len(inviate6)} fonti={sorted(s6.get('last_custom', {}))}"))
            # ramo 7 (v572): rientro custom a run verde: custom di un run
            # precedente + main senza custom in questo run -> chiude
            # alert-pipeline, azzera dedup, e una ricaduta lo stesso giorno
            # riallerta (non soppressa dalla firma vecchia).
            chiuse7, inviate7 = [], []
            g["chiudi_superate"] = lambda label, conserva_numero=None: chiuse7.append(label)
            g["send_github_issue"] = lambda msg, label="alert-pipeline": (
                inviate7.append((label, msg)), 400 + len(inviate7))[1]
            os.environ["GITHUB_RUN_ID"] = "1000"   # run successivo, verde
            g["STATE"].write_text(json.dumps(
                {"last_custom": {"RED TEAM": {"sig": f"{oggi}|RED TEAM FALLITO — invarianti violati",
                                              "run": "999.1"}},
                 "last_alerted": {}, "updated": "x"}))
            g["DATA"].write_text(json.dumps({"updated_at": "2026-12-20T04:00:00Z"}))
            main()
            s7 = json.loads(g["STATE"].read_text())
            send_custom("RED TEAM FALLITO — invarianti violati")   # ricaduta stesso giorno
            V.append(("rientro custom a run verde: chiude alert-pipeline, dedup azzerato, ricaduta riallerta",
                      "alert-pipeline" in chiuse7 and s7.get("last_custom") == {}
                      and len(inviate7) == 1,
                      f"chiuse={chiuse7} last_custom={s7.get('last_custom')} ricaduta={len(inviate7)}"))
            # ramo 8 (v572): shock rientrato + dq NUOVA inviata (ramo inviate):
            # la Issue shock si chiude comunque; corpo dq senza PMC/valori.
            chiuse8, inviate8 = [], []
            g["chiudi_superate"] = lambda label, conserva_numero=None: chiuse8.append(label)
            g["send_github_issue"] = lambda msg, label="alert-data-quality": (
                inviate8.append((label, msg)), 500 + len(inviate8))[1]
            g["STATE"].write_text(json.dumps(
                {"last_custom": {}, "updated": "x",
                 "last_alerted": {"stops": [], "dq": [], "squeeze": [],
                                  "shock": ["KOSPI"]}}))
            g["DATA"].write_text(json.dumps({
                "updated_at": "2026-12-20T05:00:00Z",
                "data_quality": {"alerts": [
                    "lotti_fiscali: MSTR lotti 263 vs posizioni 318, PMC 124,99"]}}))
            main()
            s8 = json.loads(g["STATE"].read_text())
            corpo8 = inviate8[0][1] if inviate8 else ""
            V.append(("shock rientrato + dq nuova (ramo inviate): chiude shock, invia dq",
                      [l for l, _ in inviate8] == ["alert-data-quality"]
                      and "alert-macro-shock" in chiuse8
                      and s8.get("last_alerted", {}).get("shock") == []
                      and s8.get("last_alerted", {}).get("dq") == ["lotti_fiscali"],
                      f"inviate={[l for l, _ in inviate8]} chiuse={chiuse8}"))
            V.append(("Issue dq senza PMC/valori carico: solo chiave, dettaglio fuori da corpo e stato",
                      "lotti_fiscali" in corpo8 and "PMC" not in corpo8
                      and "263" not in corpo8 and "318" not in corpo8
                      and "124,99" not in corpo8
                      and "dq_dettaglio" not in s8.get("last_alerted", {}),
                      corpo8.replace(chr(10), " | ")[:160]))
            # ramo 9 (v572): merge di rebase — unione per fonte, rientro
            # esplicito piu' recente non resuscitato, legacy preservata.
            import importlib.util
            spec = importlib.util.spec_from_file_location(
                "merge_alert_state", Path(__file__).resolve().parent / "merge_alert_state.py")
            mas = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mas)
            u1 = mas.unisci(
                {"updated": "2026-12-20T08:00", "last_alerted": {},
                 "last_custom": {"RED TEAM": {"sig": "2026-12-20|RED TEAM FALLITO a", "run": "1.1"}}},
                {"updated": "2026-12-20T09:00", "last_alerted": {},
                 "last_custom": {"COHERENCE CHECK": {"sig": "2026-12-20|COHERENCE CHECK FALLITO b", "run": "2.1"}}})
            u2 = mas.unisci(
                {"updated": "2026-12-20T08:00", "last_alerted": {},
                 "last_custom": {"RED TEAM": {"sig": "2026-12-20|RED TEAM FALLITO a", "run": "1.1"}}},
                {"updated": "2026-12-20T09:00", "last_alerted": {}, "last_custom": {}})
            u3 = mas.unisci(
                {"updated": "2026-12-20T08:00", "last_alerted": {}, "last_custom": "x"},
                {"updated": "2026-12-20T09:00", "last_alerted": {}})
            V.append(("merge last_custom: unione per fonte, rientro recente vince, legacy preservata",
                      sorted(u1.get("last_custom", {})) == ["COHERENCE CHECK", "RED TEAM"]
                      and u2.get("last_custom") == {} and u3.get("last_custom") == "x",
                      f"u1={sorted(u1.get('last_custom', {}))} u2={u2.get('last_custom')} u3={u3.get('last_custom')}"))
    finally:
        g.update(salva)
        sys.argv = argv_salva
        for k, v in env_salva.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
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
        # niente novità: aggiorna stato e chiudi le famiglie rientrate +
        # alert-pipeline a run verde (v572, _chiudi_rientrate). BUG-09 resta:
        # un custom partito in questo run non viene ne' chiuso ne' azzerato.
        state.update({"last_alerted": _stato_alerted(current),
                      "updated": data.get("updated_at")})
        _chiudi_rientrate(current, state)
        STATE.write_text(json.dumps(state, indent=1))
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
    # v571: last_alerted avanza per le sole famiglie inviate (e per quelle
    # senza novita'); una famiglia fallita resta al valore precedente e
    # viene ritentata al prossimo run, senza duplicare le altre.
    # v572: lo stato si scrive anche se tutte le inviate sono fallite (i
    # rientri e l'azzeramento custom sono fatti veri da registrare), e le
    # famiglie rientrate si chiudono anche in questo ramo: prima shock
    # rientrato + dq nuova inviata lasciava aperta la Issue shock.
    prev = state.get("last_alerted") or {}
    nuovo_stato = _stato_alerted(current)
    for fam in fallite:
        nuovo_stato[fam] = prev.get(fam, [])
    state.update({"last_alerted": nuovo_stato, "updated": data.get("updated_at")})
    _chiudi_rientrate(current, state)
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
