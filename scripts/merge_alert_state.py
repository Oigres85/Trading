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
- last_custom: quello del file con updated piu' recente che lo porta
  (a parita', il secondo = theirs = commit fresco della pipeline).
Uso: merge_alert_state.py OURS THEIRS OUT — exit 1 se un input non e' JSON
valido, cosi' il workflow ripiega su `git checkout --ours` dichiarato.
"""
import json
import sys
from pathlib import Path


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
    # last_custom: dal piu' recente che lo porta; a parita' vince b (theirs/fresco)
    sorgenti = [(ua, 0, a), (ub, 1, b)]
    con_custom = [s for s in sorgenti if s[2].get("last_custom") is not None]
    if con_custom:
        out["last_custom"] = max(con_custom)[2]["last_custom"]
    else:
        out.pop("last_custom", None)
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
