# Trading Dashboard

Dashboard del portafoglio con dati tecnici, indicatori macro e news, pubblicata su GitHub Pages.

**Live:** https://oigres85.github.io/Trading/

## Come funziona

- `index.html` + `assets/` — pagina statica (tema dark, nessun backend, nessuna build) che legge `data/data.json`
- `scripts/update_data.py` — pipeline Python che raccoglie i dati e genera `data/data.json`
- `.github/workflows/update-data.yml` — GitHub Actions: rigenera i dati e li committa, GitHub Pages si aggiorna da solo. La cadenza reale è ~2-4 ore: il cron di GitHub parte con 99-263 minuti di ritardo misurati (vedi `memoria/OROLOGIO.md`), i cron sono la rete di sicurezza e lo scheduler esterno chiama `workflow_dispatch`

## Fonti dati (tutte gratuite)

| Dato | Fonte |
|---|---|
| Quotazioni, storico, P/E, volumi, rating analisti, trimestrali, opzioni put/call, VIX, Treasury 10A, FX, BTC, WTI, KOSPI, Nasdaq, futures Fed Funds | Yahoo Finance (yfinance) |
| Fear & Greed Index | CNN |
| CPI, PCE, PIL, vendite al dettaglio, NFP, disoccupazione, fiducia consumatori, tassi Fed | FRED (csv pubblico), con fallback BLS API / DBnomics (BEA) / NY Fed |
| Rendimento JGB 10 anni (carry USA-Giappone) | MOF Giappone (csv ufficiale) |
| Prezzo BTP Valore Ott 2028 (IT0005565400) | Borsa Italiana |
| News (solo titoli in portafoglio) | RSS: CNBC, Bloomberg, Yahoo Finance, Investing.com, Google News |

Sezioni (riordinabili, con indice in cima): analisi di un titolo, grafico TradingView, portafoglio, prossime due settimane (uscite macro confermate da calendario ufficiale, trimestrali come stime dell'emittente), rischio del libro, debito del libro, tutti gli indicatori in una classifica, disciplina di rischio, strumenti (calcolatore PMC e calcolo vendite con stima fiscale). Ogni dato porta fonte e data di rilevazione; i denominatori delle sezioni sono riconciliati nella nota del portafoglio.

## Funzioni della pagina

- **📋 Macro + portafoglio** — genera e copia il pacchetto testuale (quadro macro + tutte le posizioni) da incollare in un LLM per l'analisi
- **🔎 Analisi di un titolo** — stesso pacchetto, centrato sul ticker scritto nel box
- **📔 Diario** — le operazioni eseguite, che finiscono nel pacchetto
- **↻ Rigenera** — lancia il workflow GitHub e ricarica la pagina appena i nuovi dati sono pubblicati. Alla prima pressione chiede un token GitHub (fine-grained, solo questo repo), salvato solo nel browser; senza token ricarica gli ultimi dati pubblicati. Lo stesso token serve a salvare posizioni, diario e ordine delle sezioni nel repo dalla pagina.

## FRED API key (consigliato)

Il csv pubblico di FRED a volte blocca le richieste. Con una chiave gratuita (https://fred.stlouisfed.org/docs/api/api_key.html) salvata come secret `FRED_API_KEY` del repo (Settings → Secrets and variables → Actions), la pipeline usa l'API ufficiale e tutti gli indicatori (incluse vendite al dettaglio e fiducia consumatori) diventano affidabili.

## Modificare il portafoglio

Le posizioni sono in `config/posizioni.json` (quantità e prezzo medio di carico per ticker; la pipeline le sovrappone alle righe della watchlist, il BTP ha il suo percorso). Si possono modificare anche dalla pagina, sezione Portafoglio. Dopo la modifica, lanciare il workflow *Aggiorna dati dashboard* da Actions o attendere il prossimo run.

## Esecuzione locale

```bash
pip install -r scripts/requirements.txt
python scripts/update_data.py
python -m http.server 8000   # poi aprire http://localhost:8000
```

*Solo a scopo informativo — non è consulenza finanziaria.*
