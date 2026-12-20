#!/usr/bin/env python3
"""v571 — unione di due file JSONL in conflitto di rebase (memoria/*.jsonl,
config/verdict_history.jsonl).

Prima il workflow faceva `{ git show :2; git show :3; } | sort -u`: se un lato
non finiva con newline, l'ultima riga di un file si saldava con la prima
dell'altro (JSON corrotto in silenzio), e due righe con la STESSA data ma
contenuto diverso restavano entrambe (il lettore prendeva l'ultima a caso).

Qui l'unione e' per CHIAVE data/date (la prima presente nella riga):
- chiave presente in entrambi: vince THEIRS (in rebase, il commit fresco
  della pipeline: e' la rilevazione piu' recente di quella data);
- righe senza chiave data/date o non JSON: tenute verbatim, deduplicate
  per testo esatto — mai buttare una riga che non si sa classificare;
- uscita ordinata per chiave (poi testo), OGNI riga con newline finale
  garantita, anche se un input non ce l'aveva.
Uso: merge_jsonl.py OURS THEIRS OUT — exit 1 solo se un input non si legge,
cosi' il workflow ripiega su `git checkout --ours` dichiarato.
"""
import json
import sys
from pathlib import Path

CHIAVI_DATA = ("data", "date")


def _chiave(riga):
    try:
        d = json.loads(riga)
    except ValueError:
        return None
    if isinstance(d, dict):
        for k in CHIAVI_DATA:
            v = d.get(k)
            if isinstance(v, str) and v:
                return v[:10]
    return None


def unisci(testo_ours, testo_theirs):
    """Testo JSONL unito: una riga per chiave data/date, newline garantita."""
    per_chiave = {}
    senza_chiave = []
    visti = set()
    for testo in (testo_ours, testo_theirs):   # theirs per secondo: vince lui
        for riga in (testo or "").splitlines():
            riga = riga.strip()
            if not riga:
                continue
            k = _chiave(riga)
            if k is not None:
                per_chiave[k] = riga
            elif riga not in visti:
                visti.add(riga)
                senza_chiave.append(riga)
    righe = [per_chiave[k] for k in sorted(per_chiave)] + sorted(senza_chiave)
    return "".join(r + "\n" for r in righe)


def main(argv):
    if len(argv) != 4:
        print("uso: merge_jsonl.py OURS THEIRS OUT", file=sys.stderr)
        return 2
    try:
        ours = Path(argv[1]).read_text(encoding="utf-8")
        theirs = Path(argv[2]).read_text(encoding="utf-8")
    except OSError as e:
        print(f"merge_jsonl: input non leggibile ({e})", file=sys.stderr)
        return 1
    Path(argv[3]).write_text(unisci(ours, theirs), encoding="utf-8")
    return 0


def verifiche():
    V = []
    ours = '{"data": "2026-12-18", "azioni": 0.7}\n{"data": "2026-12-16", "azioni": 0.6}'  # niente newline finale
    theirs = '{"data": "2026-12-19", "azioni": 0.8}\n{"data": "2026-12-18", "azioni": 0.71}\n'
    out = unisci(ours, theirs)
    righe = [json.loads(r) for r in out.splitlines()]
    V.append(("date diverse di entrambi i lati presenti, ordinate, newline finale garantita",
              [r["data"] for r in righe] == ["2026-12-16", "2026-12-18", "2026-12-19"]
              and out.endswith("\n") and not out.endswith("\n\n"), repr(out)))
    V.append(("stessa data: vince theirs (commit fresco), una riga sola per chiave",
              [r["azioni"] for r in righe if r["data"] == "2026-12-18"] == [0.71], repr(out)))
    out2 = unisci('{"date":"2026-12-18","label":"A"}', '{"date":"2026-12-19","label":"B"}')
    V.append(("chiave date (verdict_history) unita come data, senza saldature fra righe",
              [json.loads(r)["date"] for r in out2.splitlines()] == ["2026-12-18", "2026-12-19"],
              repr(out2)))
    out3 = unisci('riga non json\n{"x": 1}\n', 'riga non json\n{"data": "2026-12-18"}\n')
    V.append(("righe senza chiave/non JSON tenute verbatim una volta sola",
              out3.count("riga non json") == 1 and '{"x": 1}' in out3
              and len(out3.splitlines()) == 3, repr(out3)))
    return V


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "--verifiche":
        ok = True
        for nome, esito, dettaglio in verifiche():
            print(("PASS  " if esito else "FAIL  ") + nome + (f" — {dettaglio}" if dettaglio else ""))
            ok &= bool(esito)
        sys.exit(0 if ok else 1)
    sys.exit(main(sys.argv))
