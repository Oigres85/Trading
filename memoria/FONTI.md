# FONTI — registro v553 (12/12/2026)
Dashboard solo lettura dati datati/provenienziati; Investing controllo manuale datato, niente scraping.
| blocco | fonte | stato | ritardo | licenza/note |
|---|---|---|---|---|
| prezzi USA | Twelve Data secret CI | primaria SOLO se snapshot righe twelvedata>0, altrimenti Yahoo effettiva/fallback + DQ fonti_prezzi | EOD | free Basic 8 crediti/min 800/giorno, pacing in pipeline, uso personale |
| prezzi USA | Tiingo secret CI | riserva se configurata (login bloccato Cloudflare 15/12/2026) | EOD | free 50/ora 1000/giorno, cache per-run max 45 |
| prezzi USA | Yahoo/yfinance | cross-check/fallback | variabile | API non ufficiale |
| debito/fondamentali/eventi | SEC EDGAR 8-K 2.02 + XBRL | primaria | deposito | pubblica, UA dichiarata, throttle |
| macro | FRED secret CI | aggregatore | cadenza | API gratuita |
| macro backup | Treasury XML, BCE SDMX, BoJ, BLS v1 | backup keyless | cadenza | pubblica, dichiarato mai sostituto silenzioso |
| trimestrali future | config/trimestrali_confermate.json IR + EDGAR ex post | confermata/stimata/assente dichiarata | annuncio | solo confermata sovrascrive stima |
| BTP Italia 2028 | manuale datato/broker | non disponibile automatico lecito gratuito | manuale | feed Euronext a licenza |
| consenso/CDS | Investing manuale | non disponibile gratuito affidabile | manuale | niente scraping |
| respinte | Investing scraping, Nasdaq API non documentata, Stooq, proxy critici, Borsa Italiana scraping | respinte | - | ToS/stabilita' |
Scheduler: cron-job.org spento dal 15/09/2026; riaccensione con token NUOVO fine-grained solo Actions inserito da Sergio in cron-job.org, mai in chat/repo. Slot aggiungere 23:15 Europe/Rome post-chiusura USA + notifica fallimento.


v558: Investing.com FREE per calendari/consenso/news; TradingView FREE per grafici/RS/3 alert (`docs/tradingview/`). Nessun piano a pagamento, nessuna fonte dichiarata primaria se non operativa nello snapshot.
