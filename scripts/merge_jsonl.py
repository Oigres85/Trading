#!/usr/bin/env python3
"""v571 — unione di due file JSONL in conflitto di rebase (memoria/*.jsonl,
config/verdict_history.jsonl).

Prima il workflow faceva `{ git show :2; git show :3; } | sort -u`: se un lato
non finiva con newline, l'ultima riga di un file si saldava con la prima
dell'altro (JSON corrotto in silenzio), e due righe con la STESSA data ma
contenuto diverso restavano entrambe (il lettore prendeva l'ultima a caso).

Qui l'unione e' per CHIAVE COMPOSITA (ciclo 3: la sola data collassava
memoria/opzioni_titoli.jsonl da 77 righe a 5 — una per data, 13-17 titoli
per data persi in silenzio a ogni rebase in conflitto):
1. `id` presente (previsioni, registro_decisioni): l'identita' della riga,
   anche se porta pure data/tk — id diversi stessa data restano entrambi,
   stesso id aggiornato (esito risolto) non si sdoppia;
2. altrimenti (data|date, tk) se `tk` presente (opzioni_titoli,
   diario_ingressi): un titolo per data, gli altri titoli della stessa
   data non sono duplicati;
3. altrimenti la sola data/date (cboe_putcall, dark_pool, verdict_history).
- chiave presente in entrambi: vince THEIRS (in rebase, il commit fresco
  della pipeline: e' la rilevazione piu' recente di quella chiave);
- righe senza chiave o non JSON: tenute verbatim, deduplicate
  per testo esatto — mai buttare una riga che non si sa classificare;
- uscita ordinata per chiave composita, OGNI riga con newline finale
  garantita, anche se un input non ce l'aveva.
Uso: merge_jsonl.py OURS THEIRS OUT — exit 1 solo se un input non si legge,
cosi' il workflow ripiega su `git checkout --ours` dichiarato.
"""
import json
import sys
from pathlib import Path

CHIAVI_DATA = ("data", "date")


def _chiave(riga):
    """Chiave composita della riga, o None se non classificabile.

    Priorita': id > (data|date, tk) > data|date. Le componenti sono stringhe
    normalizzate (tk maiuscolo: «amd» e «AMD» sono lo stesso titolo) cosi'
    le tuple si ordinano fra loro; la data si tronca al giorno come prima."""
    try:
        d = json.loads(riga)
    except ValueError:
        return None
    if not isinstance(d, dict):
        return None
    ident = d.get("id")
    if isinstance(ident, (str, int)) and not isinstance(ident, bool) and str(ident).strip():
        return ("id", str(ident).strip())
    data = next((d[k][:10] for k in CHIAVI_DATA
                 if isinstance(d.get(k), str) and d[k].strip()), None)
    if data is None:
        return None
    tk = d.get("tk")
    if isinstance(tk, str) and tk.strip():
        return ("data", data, tk.strip().upper())
    return ("data", data, "")


def unisci(testo_ours, testo_theirs):
    """Testo JSONL unito: una riga per chiave composita, newline garantita."""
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
    # --- ciclo 3: chiave composita (data,tk) e id ---
    ours_tk = ('{"data": "2026-11-13", "tk": "AMD", "iv30": 59.0}\n'
               '{"data": "2026-11-13", "tk": "SPY", "iv30": 14.0}\n'
               '{"data": "2026-11-06", "tk": "AMD", "iv30": 61.0}\n')
    theirs_tk = ('{"data": "2026-11-13", "tk": "amd", "iv30": 59.5}\n'
                 '{"data": "2026-11-13", "tk": "WDC", "iv30": 74.0}\n')
    righe_tk = [json.loads(r) for r in unisci(ours_tk, theirs_tk).splitlines()]
    V.append(("(data,tk): titoli diversi stessa data tutti presenti, stesso (data,tk) vince theirs "
              "(tk normalizzato maiuscolo), stessa tk data diversa resta",
              [(r["data"], r["tk"].upper(), r["iv30"]) for r in righe_tk]
              == [("2026-11-06", "AMD", 61.0), ("2026-11-13", "AMD", 59.5),
                  ("2026-11-13", "SPY", 14.0), ("2026-11-13", "WDC", 74.0)],
              repr(righe_tk)))
    out_id = unisci('{"id": "2026-12-17-MU-conti", "data": "2026-12-17", "esito": null}\n'
                    '{"id": "2026-12-17-ORCL-conti", "data": "2026-12-17", "esito": null}\n'
                    '{"id": "senza-data", "esito": null}\n',
                    '{"id": "2026-12-17-MU-conti", "data": "2026-12-17", "esito": "risolto"}\n')
    righe_id = [json.loads(r) for r in out_id.splitlines()]
    V.append(("id: stesso id aggiornato una riga sola (vince theirs), id diversi stessa data "
              "entrambi presenti, id senza data classificato",
              len(righe_id) == 3
              and [r["esito"] for r in righe_id if r["id"] == "2026-12-17-MU-conti"] == ["risolto"]
              and {r["id"] for r in righe_id}
              == {"2026-12-17-MU-conti", "2026-12-17-ORCL-conti", "senza-data"},
              repr(out_id)))
    out_mista = unisci('{"data": "2026-12-18", "azioni": 0.52}\n',
                       '{"data": "2026-12-18", "tk": "AMD", "iv30": 59.0}\n')
    V.append(("data sola e (data,tk) stessa data coesistono: nessuna delle due e' il duplicato dell'altra",
              len(out_mista.splitlines()) == 2, repr(out_mista)))
    # Il file vero che la sola data collassava: unione con se stesso e unione
    # di due meta' sovrapposte (rebase simulato) senza perdere una (data,tk).
    reale = Path(__file__).resolve().parent.parent / "memoria" / "opzioni_titoli.jsonl"
    if reale.exists():
        testo = reale.read_text(encoding="utf-8")
        attese = {(json.loads(r)["data"], json.loads(r)["tk"])
                  for r in testo.splitlines() if r.strip()}
        meta = testo.splitlines()
        unito = unisci("\n".join(meta[:40]) + "\n", "\n".join(meta[30:]) + "\n")
        ottenute = [(json.loads(r)["data"], json.loads(r)["tk"]) for r in unito.splitlines()]
        V.append(("memoria/opzioni_titoli.jsonl vera: unione delle due meta' sovrapposte, "
                  "zero (data,tk) perse ne' duplicate",
                  set(ottenute) == attese and len(ottenute) == len(attese),
                  f"attese={len(attese)} ottenute={len(ottenute)}"))
    return V


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "--verifiche":
        ok = True
        for nome, esito, dettaglio in verifiche():
            print(("PASS  " if esito else "FAIL  ") + nome + (f" — {dettaglio}" if dettaglio else ""))
            ok &= bool(esito)
        sys.exit(0 if ok else 1)
    sys.exit(main(sys.argv))
