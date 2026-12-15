# TradingView FREE — setup v558 (nessun piano a pagamento)

Uso: grafici, forza relativa e 3 alert prezzo. Investing.com free resta per calendari/consenso/news; dashboard resta fonte libro/denominatori. Account TradingView, se usato, resta di Sergio: Muse non crea account e non chiede credenziali.

Limiti free assunti: **1 watchlist, max 30 simboli; 2 indicatori per grafico; 3 alert prezzo**. Se TradingView cambia i limiti, ridurre la watchlist, non pagare per questo sistema.

## Watchlist prioritaria (30)
Posizioni (13): NASDAQ:MU, NASDAQ:AMD, NASDAQ:NVDA, NASDAQ:PLTR, NASDAQ:MRVL, NASDAQ:RGTI, NYSE:BE, NASDAQ:MSTR, NASDAQ:CRWV, NASDAQ:WDC, NYSE:ORCL. ANT e SKHY vanno verificate nella ricerca TradingView per simbolo/mercato effettivo prima di fissarle; se non quotate o ambigue, lasciare il posto vuoto dichiarato e seguirle da dashboard/Investing — mai sostituire con un omonimo.
Benchmark/macro (7): NASDAQ:QQQ, NASDAQ:SMH, NYSEARCA:SPY, CBOE:VIX, BITSTAMP:BTCUSD, FX:EURUSD, TVC:US10Y.
Sorvegliati/candidati fuori fattore (8, totale 28 + ANT/SKHY eventuali = 30): NASDAQ:AVGO, NYSE:TSM, NASDAQ:GOOGL, NASDAQ:AMZN, NASDAQ:MSFT, NASDAQ:META, NASDAQ:INTC, NYSE:ANET.
BTP Valore fuori watchlist: prezzo da Borsa Italiana/dashboard.

## Layout grafico free
- Timeframe principale giornaliero; settimanale per contesto; 60m solo il giorno dell'evento.
- Indicatore 1: `sergio-growth-free.pine` (RS vs QQQ/SMH, distanze SMA/AVWAP in ATR, tabella, alertcondition).
- Indicatore 2: Volume nativo (RSI solo in alternativa, non insieme nel free).
- Ancora AVWAP manuale: giorno dopo l'ultima trimestrale/evento dichiarato; annotare la data nella scheda, altrimenti letture non confrontabili.

## 3 alert prezzo a rotazione
1. QQQ o SMH al livello di riferimento della settimana letto dal grafico (SMA50/AVWAP dichiarato).
2. Posizione più pesante/evento imminente (nella finestra 15-18/12/2026: MU).
3. Nome-evento successivo o posizione più rischiosa della settimana.
Dopo trimestrale/evento, ruotare l'alert sul prossimo evento. Livelli letti al momento, mai inventati in anticipo. Gli `alertcondition` Pine possono contare nello stesso limite free: crearne al massimo 3 totali se il piano li conteggia, precedenza agli alert prezzo sopra. Nessun alert è una regola di acquisto/vendita.

## Screener free
Filtri base per candidati fuori dal fattore dominante: mercato USA, prezzo/volume sufficienti per liquidità, capitalizzazione non micro, trend sopra SMA50/200 come descrizione (non segnale), settore diverso da semiconduttori/AI infra quando si cerca diversificazione. Verificare poi consenso/calendario su Investing free e tesi/KPI/invalidazione in dashboard prima di qualsiasi decisione.

File: `watchlist-free.txt`, `sergio-growth-free.pine`.
