#!/usr/bin/env python3
"""Attribuzione mensile gratuita da memoria/registro_performance.jsonl.
Contributi per posizione/fattore/valuta/BTP/cash con residuo dichiarato.
Operazioni/versamenti/dividendi/imposte non separabili dai soli snapshot: limiti espliciti."""
import json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent.parent

def carica():
    p=ROOT/'memoria/registro_performance.jsonl'
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []

def attribuzione(a,b):
    pos=a.get('posizioni') or {}; fx0,fx1=a.get('eurusd'),b.get('eurusd')
    if not pos or not fx0 or not fx1: return {'stato':'non calcolabile: posizioni/cambio mancanti'}
    contrib={}; manca=[]
    for tk,q in pos.items():
        p0=(a.get('prezzi') or {}).get(tk);p1=(b.get('prezzi') or {}).get(tk)
        if p0 is None or p1 is None: manca.append(tk);continue
        contrib[tk]=q*(p1-p0)/fx1
    az0=sum(q*a['prezzi'][tk] for tk,q in pos.items() if a['prezzi'].get(tk) is not None)
    az1=sum(q*b['prezzi'][tk] for tk,q in pos.items() if b['prezzi'].get(tk) is not None)
    effetto_cambio=az1/fx1-az1/fx0
    btp=0.0
    for tk,nom in (a.get('obbligazioni') or {}).items():
        p0=((a.get('prezzi_obbligazioni') or {}).get(tk) or {}).get('prezzo');p1=((b.get('prezzi_obbligazioni') or {}).get(tk) or {}).get('prezzo')
        if p0 is not None and p1 is not None: btp+=nom*(p1-p0)/100
    patr0=az0/fx0+sum(nom*(((a.get('prezzi_obbligazioni') or {}).get(tk) or {}).get('prezzo') or 0)/100 for tk,nom in (a.get('obbligazioni') or {}).items())+(a.get('cassa_eur') or 0)
    non_fare=az1/fx1+sum(nom*(((b.get('prezzi_obbligazioni') or {}).get(tk) or {}).get('prezzo') or 0)/100 for tk,nom in (a.get('obbligazioni') or {}).items())+(a.get('cassa_eur') or 0)
    bench={}
    for k in ('qqq','smh'):
        bench[k.upper()]=((b[k]/fx1)/(a[k]/fx0)-1)*100 if a.get(k) and b.get(k) else None
    return {'da':a.get('seduta'),'a':b.get('seduta'),'contributi_eur':contrib,'mancanti':manca,
      'effetto_cambio_eur':effetto_cambio,'btp_prezzo_eur':btp,'cash_eur':a.get('cassa_eur'),
      'patrimonio_inizio_eur':patr0,'non_fare_nulla_fine_eur':non_fare,
      'variazione_non_fare_nulla_eur':non_fare-patr0,'benchmark_eur_pct':bench,
      'residuo_eur':(non_fare-patr0)-(sum(contrib.values())+effetto_cambio+btp),
      'limiti':'cedole/dividendi/costi/imposte/versamenti e operazioni infra-periodo non separabili dai soli snapshot; residuo dichiarato, mai nascosto'}

def main():
    righe=carica(); mese=sys.argv[1] if len(sys.argv)>1 else None
    sel=[r for r in righe if not mese or str(r.get('seduta','')).startswith(mese)]
    if len(sel)<2:
        print(json.dumps({'stato':'attribuzione non calcolabile: servono almeno due snapshot nel periodo','righe_registro':len(righe),'ultima_seduta':righe[-1].get('seduta') if righe else None,'prossimo_snapshot':'fine mese, anche senza analisi'},ensure_ascii=False,indent=1));return 0
    print(json.dumps(attribuzione(sel[0],sel[-1]),ensure_ascii=False,indent=1));return 0
if __name__=='__main__': raise SystemExit(main())
