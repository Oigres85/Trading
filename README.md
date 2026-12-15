# Trading Dashboard

Dashboard di sola lettura del portafoglio (v558): dati datati/provenienziati, denominatori espliciti, nessuna regola imposta dal sistema. Pubblicata su GitHub Pages.

**Live:** https://oigres85.github.io/Trading/

## Come funziona

- `index.html` + `assets/` — pagina statica (tema dark, nessun backend, nessuna build) che legge `data/data.json`
- `scripts/update_data.py` — pipeline Python che raccoglie i dati e genera `data/data.json`
- `.github/workflows/update-data.yml` — GitHub Actions: rigenera i dati e li committa, GitHub Pages si aggiorna da solo. La cadenza reale è ~2-4 ore: il cron di GitHub parte con 99-263 minuti di ritardo misurati (vedi `memoria/OROLOGIO.md`), i cron sono la rete di sicurezza e lo scheduler esterno chiama `workflow_dispatch`

## Fonti dati (tutte gratuite)

| Dato | Fonte |
|---|---|
| Quotazioni USA | Tiingo primaria SOLO se lo snapshot prova righe `price_src=tiingo>0`; altrimenti Yahoo Finance è fonte effettiva/fallback dichiarato e scatta data-quality `fonti_prezzi` |
| Storico, P/E, volumi, rating analisti, trimestrali, opzioni, VIX, Treasury, FX, BTC, WTI, KOSPI, Nasdaq | Yahoo Finance (yfinance), con flag affidabilità se base debole |
| Calendari/consenso/news controllo | Investing.com FREE |
| Grafici/RS/alert prezzo | TradingView FREE: vedi `docs/tradingview/` (1 watchlist ≤30, 2 indicatori, 3 alert) |
| Fear & Greed Index | CNN |
| CPI, PCE, PIL, vendite al dettaglio, NFP, disoccupazione, fiducia consumatori, tassi Fed | FRED (csv pubblico), con fallback BLS API / DBnomics (BEA) / NY Fed |
| Rendimento JGB 10 anni (carry USA-Giappone) | MOF Giappone (csv ufficiale) |
| Prezzo BTP Valore Ott 2028 (IT0005565400) | Borsa Italiana |
| News (solo titoli in portafoglio) | RSS: CNBC, Bloomberg, Yahoo Finance, Investing.com, Google News |

Sezioni (riordinabili, con indice in cima): analisi di un titolo, grafico TradingView, portafoglio, prossime due settimane (uscite macro confermate da calendario ufficiale, trimestrali come stime dell'emittente), rischio del libro, debito del libro, tutti gli indicatori in una classifica, misure di rischio senza prescrizioni, strumenti (calcolatore PMC e calcolo vendite con stima fiscale). Ogni dato porta fonte e data di rilevazione; i denominatori delle sezioni sono riconciliati nella nota del portafoglio.

## Funzioni della pagina

- **📋 Macro + portafoglio** — pacchetto completo `data/macro_pack.txt` (appendice) e breve decisionale `data/macro_pack_breve.txt` (~8-15k caratteri): denominatori patrimonio=azionario+BTP+cash, azionario, sottoinsieme rischio con esclusi; schede evento; fonti operative
- **🔎 Analisi di un titolo** — stesso pacchetto, centrato sul ticker scritto nel box
- **📔 Diario** — le operazioni eseguite, che finiscono nel pacchetto
- **↻ Rigenera** — lancia il workflow GitHub e ricarica la pagina appena i nuovi dati sono pubblicati. Alla prima pressione chiede un token GitHub (fine-grained, solo questo repo), salvato in `localStorage` di quel browser: usare fine-grained solo questo repo, scadenza breve, permessi minimi; chi accede a quel profilo browser può leggere/usarlo. Rimozione: `dimenticaTokenGitHub()` in console o cancellare dati sito. Senza token ricarica gli ultimi dati pubblicati e diario/posizioni restano solo su quel browser. Lo stesso token serve a salvare posizioni, diario e ordine delle sezioni nel repo dalla pagina.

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


## Alert, apprendimento, fisco

- Alert GitHub per famiglia: `alert-freshness`, `alert-data-quality`, `alert-macro-shock`, `alert-pipeline`; firme stabili per evento, chiusura best-effort delle superate/storiche generiche.
- Decisioni/non-decisioni/esiti 1-5-20 sedute: `memoria/REGISTRO_DECISIONI.md`, `node scripts/backtest_diary.mjs`.
- Attribuzione mensile: `python3 scripts/attribuzione_mensile.py AAAA-MM` (residuo dichiarato).
- Lotti fiscali incompleti ANT/CRWV/MRVL/MSTR: `config/lotti_fiscali.json`; regime amministrato, minus assenti dichiarati, nessun valore inventato.
