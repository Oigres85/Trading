#!/usr/bin/env python3
"""v569 (BUG-01) — unione di due config/alert_state.json in conflitto di rebase.

Nel workflow update-data, se mentre la pipeline gira un altro run committa su
main, il rebase del commit fresco puo' confliggere su alert_state.json: entrambi
i run hanno DAVVERO inviato i loro alert, quindi nessuno dei due stati puo'
vincere intero (l'altro rimanderebbe duplicati). Unione per chiave:
- last_alerted: quello del file con `updated` MASSIMO (v571): unire stati di
  istanti diversi resuscita alert gia' rientrati (ours T1 dq=[x], theirs T2
  dq=[] -> []: a T2 l'alert era rientrato e l'unione lo rimandava). Unione
  per chiave SOLO a parita' di updated (stesso istante, due invii veri);
- updated: il massimo ISO dei due;
- last_custom (v572, per fonte {fonte: {sig, run}}): UNIONE per fonte —
  due run concorrenti possono aver allertato fonti diverse (red team vs
  coherence) e scegliere un file intero perdeva la firma dell'altra fonte,
  che rispediva. Per la stessa fonte vince la sig piu' recente (data in
  testa), a parita' theirs. Eccezione rientro: last_custom == {} esplicito
  nel file con updated maggiore = run verde piu' recente, le firme vecchie
  NON si resuscitano (altrimenti una ricaduta lo stesso giorno resterebbe
  soppressa dal dedup). A parita' di updated {} vs firme: unione (dedup
  conservativo). Forma legacy stringa globale: preservata tale e quale se
  l'altro lato non ha un dict per fonte; con un dict, migra a entry della
  sua fonte (intestazione del testo, stessa regola di notify_alerts).
Uso: merge_alert_state.py OURS THEIRS OUT — exit 1 se un input non e' JSON
valido, cosi' il workflow ripiega su `git checkout --ours` dichiarato.
"""
import json
import sys
from pathlib import Path


def _fonte_custom(text):
    """Stessa regola di notify_alerts._fonte_custom (duplicata: i due script
    girano standalone in CI, niente import incrociato)."""
    t = " ".join(str(text).split())
    for sep in (" FALLITO", " —", " - ", ":"):
        if sep in t:
            testa = t.split(sep, 1)[0].strip()
            if len(testa) >= 2:
                return testa[:60].upper()
    return (" ".join(t.split()[:3]) or "CUSTOM")[:60].upper()


def _per_fonte(lc):
    """Normalizza last_custom a {fonte: {sig, run}} (legacy stringa inclusa)."""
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


def _unisci_custom(a, b, ua, ub):
    ca, cb = a.get("last_custom"), b.get("last_custom")
    # rientro esplicito ({}) nel file piu' recente: vince, niente resurrezione
    if ca == {} and ua > ub:
        return {}
    if cb == {} and ub > ua:
        return {}
    # legacy stringa senza dict dall'altra parte: forma storica preservata
    if isinstance(ca, str) and ca and not isinstance(cb, dict):
        if isinstance(cb, str) and cb and cb != ca:
            pass  # due legacy diverse: unione per fonte sotto
        else:
            return ca
    if isinstance(cb, str) and cb and not isinstance(ca, dict):
        return cb
    pa, pb = _per_fonte(ca), _per_fonte(cb)
    unione = dict(pa)
    for fonte, entry in pb.items():
        # stessa fonte: sig piu' recente (data in testa); a parita' theirs (b)
        if fonte not in unione or entry["sig"] >= unione[fonte]["sig"]:
            unione[fonte] = entry
    if unione:
        return unione
    if ca == {} or cb == {}:
        return {}
    return None


def unisci(a, b):
    a = a if isinstance(a, dict) else {}
    b = b if isinstance(b, dict) else {}
    ua, ub = str(a.get("updated") or ""), str(b.get("updated") or "")
    # v571: la base e' il file piu' recente (a parita' b=theirs/fresco): le
    # chiavi extra di uno stato vecchio non devono sovrascrivere il nuovo.
    out = dict(b if ub >= ua else a)
    la, lb = a.get("last_alerted") or {}, b.get("last_alerted") or {}
    if ua == ub:
        unione = {}
        for k in list(la) + [k for k in lb if k not in la]:
            va, vb = la.get(k), lb.get(k)
            if isinstance(va, list) and isinstance(vb, list):
                unione[k] = va + [x for x in vb if x not in va]
            else:
                unione[k] = vb if vb is not None else va
        out["last_alerted"] = unione
    else:
        # updated diverso: vince intero il piu' recente, rientri compresi.
        out["last_alerted"] = dict(lb if ub > ua else la)
    out["updated"] = max(ua, ub) or None
    custom = _unisci_custom(a, b, ua, ub)
    if custom is None:
        out.pop("last_custom", None)
    else:
        out["last_custom"] = custom
    return out


def main(argv):
    if len(argv) != 4:
        print("uso: merge_alert_state.py OURS THEIRS OUT", file=sys.stderr)
        return 2
    try:
        a = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        b = json.loads(Path(argv[2]).read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        print(f"merge_alert_state: input non valido ({e})", file=sys.stderr)
        return 1
    Path(argv[3]).write_text(json.dumps(unisci(a, b), indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
