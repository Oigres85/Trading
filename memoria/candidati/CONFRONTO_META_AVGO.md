# Report candidati META e AVGO — 11 dicembre 2026

Schede complete: `META.md`, `AVGO.md` in questa cartella. Misure nude, nessuna raccomandazione imposta; portafoglio prioritario, candidati solo come eventuali sostituzioni/ingressi. Worktree dashboard non modificato.

## Base dati

- Snapshot dashboard `~/workspace/trading-v552/data/data.json`, aggiornato 2026-12-11T21:35:59Z: META 687,34 USD (+5,85%), AVGO 350,80 USD (+8,72%), EURUSD 1,0789, azionario ~219,4k €, patrimonio con liquidità 5.000 € ~265,2k €. Fattore AI/semiconduttori ~92,5% dell'azionario (MU 22,4%, AMD 17,7%, NVDA 14,4%).
- Investing.com 11/12/2026 sera (rilevazione fornita a monte): META Strong Buy daily/weekly/monthly, 63 analisti 57/5/1, target 842,92 (+23,33% su ~684 intraday); AVGO Strong Buy daily / Neutral weekly, 42 analisti 38/3/1, target circa +30% su ~347 intraday. Gli scarti vs chiusura dashboard sono di orario.
- Primarie: Meta Q3 2026 release 21/10/2026; Broadcom Q4/FY2026 release 09/12/2026. URL e date nelle schede.

## Confronto in una tabella

| Misura (11/12/2026) | META | AVGO |
|---|---|---|
| Prezzo / var. giorno | 687,34 USD / +5,85% | 350,80 USD / +8,72% |
| Distanza ATH | −13,3% | −29,0% |
| Crescita ricavi ultimo trimestre | +26% (64,6 mld) | +97% (35,4 mld), AI +245% |
| Margine operativo | 20% GAAP, ~35,4% ex-onere legale 9,89 mld | 54,8% GAAP, 66,4% non-GAAP |
| FCF ultimo trimestre | −2,12 mld (capex 34,91 mld) | +13,34 mld, 38% ricavi (capex 0,95 mld) |
| Debito netto | ~1,2 mld ex-lease; 32,4 mld con lease | 28,6 mld |
| Forward P/E / P/S / EV-EBITDA (snapshot) | 19,3 / 7,3 / 14,6 | 18,2 / 15,7 / 24,6 |
| Tecnica Investing | Strong Buy D/W/M | Strong Buy D, Neutral W |
| Tecnica dashboard | sopra 12/12 medie, RSI 62,5, sulla resistenza 688 | sopra 9/12 medie, −4,2% sotto SMA200, RSI 57,4 |
| Consenso target | 842,92 entrambe le fonti (+22,6% dashboard) | ~+30% Investing vs 503,88/+43,6% dashboard — **non riconciliato** |
| Revisioni EPS | −0,52% 90g, 9 giù vs 2 su in 30g | +1,33% 90g, +1,68% 7g |
| Correlazione media vs libro / max | **0,24** / 0,32 (PLTR) | **0,56** / 0,75 (AMD) |
| Beta vs Nasdaq-100 | 0,78 | 1,50 |
| ATR giornaliero | 3,77% (~188 € su unità 5.000 €) | 5,50% (~275 €) |
| Prossimo earnings (stimato, non confermato) | 27/01/2027 | 03/03/2027 |

## Lettura fattoriale (il punto decisionale)

- **META diversifica il fattore, AVGO lo rafforza con qualità.** META ricava da pubblicità (+26%, prezzo/annuncio +14%) ed è il lato spesa del capex AI; correlazione media col libro 0,24. AVGO ricava dagli ordini capex AI (62,9% ricavi da AI semiconductor), correlazione 0,56 e 0,75 con AMD.
- **Legame ANT–AVGO:** Anthropic (7,7% dell'azionario in libro) è atteso maggior cliente compute AVGO nel 2027, con backstop/garanzie riportati dalla stampa (esposizione residual-value 1,5 mld al 01/11/2026, attesa ~50 mld fine FY2027 — **da verificare su 10-K**). AVGO non è un nome indipendente rispetto a una posizione già posseduta.
- **Legame META–AVGO:** Meta è cliente XPU di Broadcom; detenerli entrambi è fornitore+cliente sullo stesso budget capex.
- **Sostituzione di rischio debole, in termini di misure:** META finanziata da nomi senza FCF (profili MSTR/RGTI/CRWV) riduce correlazione/beta del libro; AVGO finanziata da nomi AI fragili per cassa (CRWV/RGTI/MSTR) o dal semiconduttore custom più vicino (MRVL) alza qualità del fattore senza ridurne il peso. Finanziati da liquidità/BTP, entrambi aumentano l'esposizione AI totale. Quale nome vendere dipende da zainetto minus/registro fiscale: non verificati qui, nessuna indicazione imposta.

## Aritmetica unità 5.000 € (EURUSD snapshot 1,0789 → 5.394,50 USD)

- META: 7,85 azioni frazionarie (7 intere = 4.459,52 €, residuo 540,48 €). Supporto dashboard 558,68 = −18,7% ≈ −936 €; target medio 842,92 = +22,6% ≈ +1.132 €.
- AVGO: 15,38 azioni frazionarie (15 intere = 4.877,19 €, residuo 122,81 €); dividendo 0,72 USD/trim. ≈ 11,07 USD/trim. sull'unità. Resistenza 369,26 = +5,3% ≈ +263 €; supporto 278,00 = −20,7% ≈ −1.037 €; target dashboard 503,88 = +43,6%, target implicito Investing ~+30%.
- Entrambe: 1,89% del patrimonio, 2,28% dell'azionario; ±10% = ±500 €, ±20% = ±1.000 €. Cambio/commissioni broker da verificare all'esecuzione; per META, stock dividend classe C atteso gennaio 2027 (effetto tipo split 2:1 sul prezzo unitario).

## Incertezze da chiudere prima di integrare nel repo

1. Consenso AVGO: divario upside Investing (~+30%) vs dashboard/Yahoo (+43,6%) non riconciliato; target esatto Investing non fornito.
2. AVGO: concentrazione clienti e garanzie vendor financing solo da stampa secondaria — verificare su 10-K FY2026 (atteso dicembre 2026) e trascrizione ufficiale call 09/12.
3. Snapshot dashboard: bilancio AVGO fermo al 31/07/2026; EPS TTM AVGO 7,88 sotto il GAAP FY2026 pubblicato (9,31) — P/E TTM dashboard 44,5 da sostituire con ~37,7 GAAP / ~29,9 non-GAAP; META `stats.shares` e FCF `stats` incoerenti con altre sezioni dello stesso snapshot.
4. Date earnings gennaio/marzo 2027 stimate da aggregatore, non confermate dalle società.
5. Multipli storici propri non verificati; finestra di calcolo correlazioni/beta non dichiarata nello snapshot.
6. META: tempi pagamenti accordo Attorney General (fino a 18,59 mld) e guidance 2027 assenti alla data.

## Fonti principali (dettaglio nelle schede)

- Meta, Q3 2026 results, 21/10/2026: https://s21.q4cdn.com/399680738/files/content_files/Meta-09-30-2026-Exhibit-99-1_FINAL.pdf
- Broadcom, Q4/FY2026 results, 09/12/2026: https://www.advfn.com/stock-market/NASDAQ/AVGO/stock-news/99873014/broadcom-inc-announces-fourth-quarter-and-fiscal
- Reuters, guidance AI AVGO FY2027 a 125 mld, 09/12/2026: https://947thebeast.com/2026/12/09/broadcom-forecasts-first-quarter-revenue-above-estimates-on-ai-demand/
- Dashboard Trading snapshot 11/12/2026 21:35:59Z; Investing.com rilevazione 11/12/2026 sera fornita a monte.
