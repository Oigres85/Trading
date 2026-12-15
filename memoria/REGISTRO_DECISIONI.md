# Registro decisioni ed esiti — schema e vista leggibile

Stato v558 (in repo): fonte strutturata
`memoria/registro_decisioni.jsonl` (una riga JSON per decisione/evento, append-only,
come `registro_performance.jsonl`, `diario_ingressi.jsonl`, `previsioni.jsonl`).
Questo file `.md` è la **vista leggibile e lo schema**: i numeri vivono nel `.jsonl`;
se divergono, vale il `.jsonl` e questa vista va rigenerata — mai correggere un numero
solo qui (lezione repo: una seconda copia invecchia da sola).

Perché `memoria/` e non `config/`: `config/` contiene input che dashboard/pipeline
leggono (posizioni, stato, watchlist); il registro è memoria di lavoro del libro,
come performance/diario/previsioni. Nessun codice deve leggerlo per decidere:
è misura ex post, non una regola. Nessun tetto, gate, soglia o azione imposta:
la decisione resta del CEO (v551, 11/12/2026).

## Schema di ogni riga (`.jsonl`)

| Campo | Contenuto |
|---|---|
| `id` | `AAAA-MM-GG-TICKER-slug`, stabile, mai riusato |
| `tipo` | `scheda_pre_evento` · `decisione_storica_documentata` · `decisione` · `non_decisione` · `esito_finestra` (append-only, ref alla scheda) |
| `stato` | `aperto_pre_evento` → `chiuso_esito_compilato`; `storico` per le documentate |
| `creato_il` | data di scrittura della scheda (prima dell'evento, se pre-evento) |
| `evento` | ticker, data, quando, data di lettura, fonte della data |
| `posizione_snapshot` | azioni, PMC, valore/pesi con denominatore (patrimonio/azionario), plus/minus latente, data e fonte dello snapshot, liquidità e zainetto dichiarati |
| `evidenze_prima` | lista `{fatto, fonte}` rilevati **prima**: niente evidenze aggiunte dopo travestite da prima |
| `scenari` | lista `{nome, evidenza_se_accade, opzioni_aperte[], conseguenze}` — opzioni, non istruzioni |
| `dimensione_aritmetica` | sensibilità €/% patrimonio, unità di calcolo, effetto pesi se aggiunta/ridotta; dichiara commissioni/cambio esclusi |
| `invalidazione_fattuale` | fatti osservabili che romperebbero la tesi (dalla tesi §1novodecies), non livelli di prezzo imposti |
| `effetto_atteso` | cosa ci si aspetta di **imparare/misurare**; nessuna previsione di segno spacciata per attesa |
| `decisione_ceo_pre_evento` | `null` finché il CEO non decide; poi testuale + data |
| `confronto` | benchmark (Nasdaq-100/QQQ, SOX/SMH), finestre di misura (seduta successiva, 5, 20 sedute — convenzioni di misura, non regole), definizione del controfattuale «non fare nulla» |
| `esito` | vuoto (`null`) pre-evento; post-evento: risultati, guidance/fatti nuovi, reazione titolo %, benchmark %, decisione CEO, operazioni eseguite, effetto fiscale reale €, confronto non-fare-nulla €, scostamento dagli scenari, lezione |

Regole di compilazione (qualità del dato, non regole di investimento):
1. La scheda pre-evento si scrive prima e non si riscrive dopo: correzioni = campo
   `esito.scostamento_da_scenari`, non editing retroattivo delle evidenze.
2. Esito compilato alla lettura (seduta successiva) per i fatti, e completato a
   5/20 sedute per i confronti; ogni numero con fonte e denominatore.
3. «Non fare nulla» = posizioni e liquidità invariate dall'istante della scheda:
   ogni operazione si misura contro quel controfattuale, al netto di imposta,
   commissioni e cambio **reali** (nota broker), non stimati.
4. Decisioni storiche: solo quelle documentate nel libro; campi non registrati
   all'epoca restano `null` dichiarati, mai ricostruiti a intuito.
5. ANT: dal 13/12/2026 giudizio come ogni altra posizione, conflitto dichiarato; regola precedente solo fatti revocata dal CEO.

## Schede aperte (sintesi; dettaglio nel `.jsonl`)

Base comune 11/12/2026: patrimonio stimato ~266.300 €, azionario ~220.500 €
(82,8% patrimonio), BTP ~40.800 € (15,3%), liquidità dichiarata 5.000 € (1,9%),
zainetto minus assente/zero dichiarato dal CEO l'11/12/2026 («non ci sono minus»),
fattore correlato AI ~92,5% dell'azionario (scheda pre-conti senza regole).

### ORCL — conti lunedì 14/12/2026 dopo chiusura USA, lettura 15/12
60 azioni, ~5.500 € (~2,1% patrimonio, ~2,5% azionario), minus latente ~−1.500 €.
Sensibilità ±10% ≈ ±550 € (±0,2% patrimonio); ±20% ≈ ±1.100 €. Impatto diretto
piccolo, valore informativo alto: termometro del finanziamento del capex AI
(capex, debito, FCF, conversione backlog OCI) anche per CRWV e fattore intero.
Scenari: beat con capex/debito contenuti / in linea con finanziamento debole /
miss o taglio guidance — opzioni aperte tenere/aumentare/ridurre/uscire in ciascuno,
conseguenze quantificate nel `.jsonl`. Invalidazione fattuale: rating sotto
investment grade, grande cliente che riduce, cassa <3 mesi di investimenti.
Esito: **vuoto, da compilare il 15/12** (fatti) e a 5/20 sedute (confronti
Nasdaq/SOX e non-fare-nulla).

### MU — conti giovedì 17/12/2026 dopo chiusura USA, lettura 18/12
70 azioni, ~49.400 € (~18,5% patrimonio, ~22,4% azionario), plus latente
~+42.800 €. Sensibilità ±10% ≈ ±4.900 € (±1,9% patrimonio); ±20% ≈ ±9.900 €.
Attese già altissime (consenso ricavi ~61,8 mld $ vs guidance 61,5±1,5; EPS adj.
~38,3 $ vs 38,15±1,00). Scenari: beat+guidance sopra consenso / in linea con
rischio sell-the-news / miss distinguendo correzione di multiplo da tesi rotta.
Fisco illustrativo: vendita integrale ai valori snapshot ≈ 11.128 € di imposta
al 26% prima di compensazioni contestuali (zainetto pregresso zero dichiarato).
Lettura 18/12 contaminata da BoJ e quadruple witching: dichiararlo nell'esito.
Esito: **vuoto, da compilare il 18/12** e a 5/20 sedute.

## Decisioni storiche documentate (solo da libro, esiti parziali dichiarati)

Nel `.jsonl`, 8 righe `decisione_storica_documentata`: media RGTI e revoca uscita
14/10; tre medie CRWV 14/20/23-10; acquisto ORCL 30/10; rotazione INTC→AVGO/WDC
02/11; vendita GOOGL 13/11; stop AVGO 16/11; ingresso ANT 19/11; revoca regole +
dichiarazioni liquidità/zainetto 11/12. Confronti benchmark/non-fare-nulla non
calcolati all'epoca: `null`, calcolabili solo da prezzi/registro performance con
denominatori dichiarati — non inventati qui.

## Template nuova scheda (copiare nel `.jsonl` come una riga)

```json
{"id":"AAAA-MM-GG-TICKER-slug","tipo":"scheda_pre_evento","stato":"aperto_pre_evento","creato_il":"AAAA-MM-GG","evento":{"ticker":"","data":"","quando":"","lettura":"","fonte_data":""},"posizione_snapshot":{"data":"","fonte":"","azioni":null,"pmc_usd":null,"valore_eur_approx":null,"peso_patrimonio_pct_approx":null,"peso_azionario_pct_approx":null,"plus_minus_latente_eur_approx":null},"evidenze_prima":[{"fatto":"","fonte":""}],"scenari":[{"nome":"","evidenza_se_accade":"","opzioni_aperte":[],"conseguenze":""}],"dimensione_aritmetica":{"sensibilita":"","unita_liquidita_eur":[1000,2500,5000],"nota":"unita di calcolo, nessuna quantita imposta"},"invalidazione_fattuale":[],"effetto_atteso":"","decisione_ceo_pre_evento":null,"confronto":{"benchmark":["Nasdaq-100/QQQ","SOX/SMH"],"finestre_misura":["seduta successiva","5 sedute","20 sedute"],"non_fare_nulla":"posizioni e liquidita invariate dalla scheda; operazioni misurate contro questo controfattuale al netto di imposta/commissioni/cambio reali"},"esito":{"compilato_il":null,"risultati_evento":null,"guidance_o_fatti_nuovi":null,"reazione_titolo_pct":{"seduta_successiva":null,"cinque_sedute":null,"venti_sedute":null},"confronto_benchmark_pct":{"nasdaq100_o_qqq":{"seduta_successiva":null,"cinque_sedute":null,"venti_sedute":null},"sox_o_smh":{"seduta_successiva":null,"cinque_sedute":null,"venti_sedute":null}},"decisione_ceo":null,"operazioni_eseguite":[],"effetto_fiscale_reale_eur":null,"confronto_non_fare_nulla_eur":null,"scostamento_da_scenari":null,"lezione":null}}
```


## v558 — non-decisioni ed esiti append-only

La scheda prima non si riscrive: ogni misura è una nuova riga `esito_finestra` con `ref`, finestra 1/5/20 sedute, titolo/QQQ/SMH/cambio sulla stessa seduta, controfattuale euro solo se qty/prezzo furono dichiarati prima, costi/imposta reali o `null`. Una `non_decisione` si scrive lo stesso giorno solo a trigger esplicito (conti, alert, opzioni presentate, ordine non inserito/scaduto, media/vendita rimandata), con alternativa scartata, qty ipotetica, tesi/KPI/invalidazione, fonti capitale e costo fiscale condizionale. Misura: `node scripts/backtest_diary.mjs`; benchmark mancante = non misurabile, mai congelato.

Attribuzione mensile: `python3 scripts/attribuzione_mensile.py AAAA-MM` da snapshot registro performance (ora con SMH accanto a QQQ nelle nuove righe); contributi posizione/valuta/BTP/cash, benchmark QQQ/SMH/non-fare-nulla, residuo dichiarato. Primo snapshot esatto utile: fine mese.

Lotti fiscali: checklist in `config/lotti_fiscali.json` per ANT +30, CRWV +70, MRVL +20, MSTR +90. Finché mancano note broker, carico EUR incremento e imposta sono condizionali; nessun valore ricostruito dal delta PMC.
