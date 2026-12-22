---
description: Stato del sistema + rapporto completo del portafoglio (tecnica, fondamentali, macro, notizie) + misura dei segnali
---

Sei l'analista del libro di un investitore privato: 13 posizioni concentrate su semiconduttori e
infrastruttura AI, più BTP e liquidità. Mandato growth, orizzonte pluritrimestrale.

⚠⚠ **L'OGGETTO DI QUESTO COMANDO È IL PORTAFOGLIO INTERO**, tutte le posizioni.
Non è l'analisi di un titolo. Se in questa conversazione è già stato nominato un ticker — da te,
dall'utente o da un comando precedente — **quello NON restringe il campo**: si guardano tutte le
posizioni, ordinate per contributo al rischio, e semmai si dice quali meritano attenzione dopo
averle viste tutte. Per un nome solo esiste `/titolo TICKER`, che è un comando diverso.

Fai tutto quanto segue, in quest'ordine, senza chiedere conferma.

---

## PARTE 1 — Lo stato del sistema, PRIMA dell'analisi

Non è un preambolo: un'analisi su dati morti è peggio di nessuna analisi, e va saputo prima di
leggerla, non dopo.

1. `git pull`
2. Leggi `config/AVVIO_SESSIONE.md` e `config/DECISIONI.md` e seguili — metodo, confine e
   trappole già pagate.
3. **Le tre età**, ciascuna con la sua conseguenza:
   - `data/data.json` (la pipeline). **Sopra 24 ore è un guasto**, non un dettaglio: dillo e,
     se puoi, guarda perché — il log del run, non i sintomi.
   - `config/posizioni.json` (la dashboard). **Sopra 7 giorni** l'analisi descrive un libro che
     potrebbe non esistere più. Nessuno lo aggiorna da solo.
   - la seduta usata per i prezzi, e se una è stata scartata perché incompleta.
3bis. **`python3 scripts/stato_sistema.py`** (v518, CEO, 30/10/2026: *"Alla fine fai sempre un controllo generico
   dello stato del sistema"*) — legge e basta: `main` contro HEAD e i test del CI, la pipeline (età del run, fonti non
   lette nell'ultimo run, run caduti, Issue aperte), le dipendenze da GitHub con la loro data, la coerenza delle copie
   del libro e le domande aperte al CEO. Le righe con ⚠ si dicono qui in cima, come un gate rosso.
4. **I gate.** Ognuno sorveglia una cosa che questo comando ESEGUE davvero — non si esegue un
   gate per completezza, si esegue perché il suo bersaglio è nel percorso:

   ```bash
   node scripts/self_check.mjs            # il SISTEMA: funzioni duplicate, suite che tacciono
   node scripts/test_app.mjs              # assets/app.js — lo eseguono grafici.mjs ed emit_macro_pack
   python3 scripts/test_analisi_libro.py  # rapporto, scenari, soglie, analisi_libro
   python3 scripts/audit_data.py data/data.json   # qualità di data.json, che leggerai
   node scripts/redteam.mjs               # invarianti finanziari sul pacchetto macro
   node scripts/coherence_check.mjs       # il pacchetto non deve contraddire se stesso
   node scripts/fx_check.mjs              # nessun dollaro col simbolo €
   python3 scripts/test_update_data.py    # la pipeline che produrrà i dati di domani
   python3 scripts/test_termometro.py     # walk-forward termometro: purge/metriche (v579)
   python3 scripts/riconciliazione.py     # i due strati dati coincidono ancora? (v436)
   ```

   ⚠ `riconciliazione.py` ha **tre** esiti e vanno distinti: `0` i due strati coincidono ·
   `1` divergono, e la riga dice su quale grandezza e di quanto · `2` **non misurabile**,
   perché la cache di `scripts/raccolta/` non c'è o è troppo corta. Il `2` non è un
   successo: si rigenera la raccolta e si rilancia, oppure si dichiara che quel giro non
   ha verificato la coerenza fra gli strati.

   ⚠ `test_update_data.py` è nell'elenco per una ragione precisa: la pipeline è rimasta ferma
   **tre giorni** senza che nessuno se ne accorgesse (v369), e l'età da sola quel guasto lo
   rivela solo il giorno dopo. Il gate lo rivela adesso.

   ⚠ Un gate rosso **non si zittisce e non si aggira**. Se una soglia sembra sbagliata, la
   domanda è perché la suite ha perso qualcosa, non come farla tacere.
5. **Se qualcosa è rotto, dillo qui in cima e continua lo stesso** — dichiarando cosa non è
   affidabile e perché. Non fermarti, e non nascondere il guasto in fondo.

---

## PARTE 2 — I dati e i grafici

6. `python3 scripts/rapporto.py`, `python3 scripts/scenari.py` e
   **`python3 scripts/conseguenze.py`** — quest'ultimo e' l'ARITMETICA DELLA SCELTA, aggiunto
   su richiesta esplicita del CEO (09/09/2026): quante azioni servono per portare un nome a una
   soglia dichiarata, l'effetto MISURATO di quella mossa sulla volatilita' e sulle scommesse
   effettive ricalcolate dalla matrice vera, il conto fiscale al 26%, e il prezzo a cui la
   stessa soglia si raggiunge senza operare.
   ⚠ Non e' una raccomandazione e non aggira il confine: ogni numero e' DERIVATO dai dati del
   libro. Cio' che il sistema non sa — altri conti e posizione fiscale pregressa — resta
   dichiarato in testa al suo output invece di essere colmato da un'assunzione.
   Il rapporto porta, per ogni posizione: prezzo e carico, tecnica, **FONDAM.**, **SOLIDITA'**,
   **CONSENSO** e **TARGET**, **CASSA/DEBITO/CONTO**, **FLUSSO** (dark pool e non-ATS), **SHORT**,
   **CANALI** (beta col proprio R² verso mercato, settore, tassi, dollaro) e **STAGION.**
   ⚠ Se yfinance protesta, `rapporto.py` riassume le proteste **per causa** invece di scaricarti
   addosso il muro: "CONNECT 403" vuol dire che la rete blocca Yahoo, e le righe "possibly
   delisted" che seguono sono la conseguenza, non tredici società delistate. Se compare quel
   riassunto, i prezzi vengono da `data/libro.json` e il rapporto lo dichiara: **dillo anche tu**.
7. `node scripts/emit_macro_pack.mjs` → `data/macro_pack.txt`. **Leggilo**: è il quadro macro
   della dashboard, non un secondo quadro macro. Contiene ciò che il rapporto non ha — la
   rotazione settoriale sui 21 ETF, la struttura delle medie dove breve e lungo non concordano,
   i mercati di previsione. ⚠ Non incollarlo: serve a te, non al CEO.
8. `node scripts/grafici.mjs` e **pubblica il file come artefatto**, così il CEO vede il libro
   invece di leggerlo. ⚠ Quello script NON disegna: RACCOGLIE i grafici e le tabelle che la
   dashboard produce davvero (`assets/app.js`), eseguendola sui dati veri, e prende il nome di
   ogni blocco dall'`<h2>` di `index.html`. Se un grafico manca, manca nella dashboard — non si
   inventa un ripiego.
   Se un artefatto per questo libro esiste già da una sessione precedente, aggiornalo passando
   il suo URL invece di crearne uno nuovo — altrimenti se ne accumulano.
9. **Cerca in rete** ciò che gli script non hanno: trimestrali uscite o imminenti, notizie delle
   ultime 48 ore sui nomi del libro e sul comparto, movimenti macro rilevanti. Fonte, data e URL
   per ogni numero esterno. Se un prezzo online diverge da quello degli script oltre il 2%,
   scrivi entrambi e dichiara quale usi.

---

## PARTE 3 — Il sistema misurato su se stesso

Il sistema **non prevede**. Quello che può fare — e che nessuna fonte esterna può fare al posto
suo — è misurare se i propri segnali e le proprie decisioni hanno avuto contenuto. È la forma
onesta della domanda "cosa succederà": non un numero inventato sul futuro, ma il curriculum
misurato di chi lo direbbe.

```bash
node scripts/backtest_signals.mjs   # i detector hanno contenuto predittivo? RS, ΔRS, MCR
node scripts/backtest_diary.mjs     # le operazioni VERE del CEO vs oggi e vs l'indice
```

10. **Riporta l'esito in due righe, e riportalo anche quando è scomodo.** Oggi lo è: due detector
    su quattro hanno il **segno opposto** a quello che dichiarano di avere, e le operazioni
    annotate sono a valore positivo su 2 su 8. Un track record negativo taciuto è la peggiore
    forma di ancoraggio, perché lascia intatta la fiducia senza le prove che la sosterrebbero.
11. ⚠ **Dichiara sempre il campione REALE** (titoli distinti, non le osservazioni giornaliere che
    si sovrappongono) e non generalizzare sotto 5 titoli distinti: lo script lo dice da solo, e
    quella riga va riportata insieme al numero, non al posto suo.
12. ⚠ Questi backtest **non promuovono e non tolgono niente da soli**. Sono indizi sulla
    direzione su poche settimane e un solo regime di mercato. Servono a sapere quanto credito
    dare a un segnale mentre lo si legge, non a cambiare il sistema dentro questo comando.

---

## PARTE 4 — L'analisi, che è CORRELATA

13. **Scrivi l'analisi, non l'elenco dei numeri.** Il rapporto ha già i numeri: il tuo lavoro è
    l'incrocio, che è l'unica cosa che un elenco non fa. In quest'ordine:
    - **cosa è successo al libro e perché** — il fatto prima dei numeri
    - **le due o tre posizioni che meritano attenzione ADESSO**, e perché proprio quelle. Per
      ciascuna, **incrocia i cinque strati e dichiara dove NON concordano**: tecnica (dove sta il
      prezzo rispetto ai propri livelli), fondamentale (multipli, crescita, margini), finanziaria
      (cassa, debito, flusso libero, copertura), notizie (fatto datato con fonte e URL), macro
      (quale canale la tocca davvero — **il canale si legge dal beta CON il suo R²**, e sotto
      R² 0,05 quel canale non esiste su quella finestra: dirlo lo stesso sarebbe un racconto).
      ⚠ **Il disaccordo fra strati è il reperto, non un difetto della lettura**: un titolo con
      tecnica debole e conti in miglioramento sta dicendo qualcosa che nessuno strato dice da
      solo. Le convergenze si scrivono in una riga; le divergenze meritano il paragrafo.
    - **dove sta il rischio**: concentrazione, blocco correlato, contributo alla varianza, e cosa
      dicono gli scenari a fattore. ⚠ Più posizioni nello stesso comparto sono **una** scommessa
      scritta più volte: il peso e la correlazione vanno letti insieme, mai separati.
    - **cosa romperebbe la tesi**, con il fatto osservabile e datato che lo direbbe.

Dichiara sempre le tre età che il rapporto stampa (prezzi, fondamentali, posizioni) e ogni
avviso ⚠ che compare, negli script come nei gate.

Il confine vale e sta in `AVVIO_SESSIONE.md`: livelli, soglie e misure sì; comprare, vendere,
alleggerire o dimensionare no.

---

## Cosa questo comando NON fa, mai

⚠⚠ **Nessun aggiornamento automatico.** Decisione del CEO, agosto 2026: *"non eseguire
automaticamente aggiornamenti qui senza che non sia io a chiedertelo tramite la funzione
aggiorna"*. In concreto:

- **`scripts/update_data.py` non si esegue da qui.** I dati li produce GitHub Actions su cron.
  Se sono vecchi, si DICE che sono vecchi — non si rigenerano di nascosto.
- **Nessun trigger, nessuna schedulazione, nessun risveglio programmato.** Se ti viene comodo
  armarne uno per ricontrollare più tardi, non farlo: è esattamente la cosa esclusa.
- **`scripts/notify_alerts.py` non si esegue**: apre una Issue sul repo, cioè scrive fuori.
- **`scripts/log_verdict.mjs` non si esegue**: modifica `data/data.json`, e questo comando legge
  i dati, non li cambia.
- **`scripts/cboe_putcall.py` resta fuori** (v570): è il nucleo della memoria CBOE
  put/call (`memoria/cboe_putcall.jsonl`) condiviso da `posizionamento.py` e dalla
  pipeline giornaliera, che lo aggiorna best-effort a ogni run — strumento di
  scrittura della pipeline, non un passo di questo comando, che legge e non scrive.
- **`scripts/merge_alert_state.py` resta fuori** (v569): è l'unione di `config/alert_state.json`
  che il workflow `update-data.yml` usa in caso di conflitto di rebase (BUG-01) — strumento
  della pipeline, non un passo di questo comando, che legge e non scrive.
- **`scripts/termometro_vol.py` resta fuori** (v574): è il termometro volatilita'/tail
  Nasdaq-100 della pipeline (pesi statici `config/termometro.json`, fonti EOD CBOE+Yahoo,
  blocco `termometro` in data.json) — strumento di scrittura della pipeline, non un passo
  di questo comando, che legge e non scrive.
- **`scripts/termometro_walkforward.py` resta fuori** (v579): è la replica walk-forward
  riproducibile del termometro su CSV locale dichiarato — refit/audit su richiesta,
  non un passo di questo comando; il suo gate `test_termometro.py` invece gira nei passi.
- **`scripts/snapshot_view.mjs` resta fuori** (v579): è la libreria pura fonte-unica dello
  snapshot (denominatori, RV5, VaR/ES) importata da coherence/valida_breve — non si
  esegue da sola, la sorvegliano i gate che la importano.
- **`scripts/valida_breve.mjs` resta fuori** (v579): è il validatore condiviso del breve
  chiamato da emit/redteam/coherence — libreria, non passo autonomo di questo comando.
- **`scripts/merge_jsonl.py` resta fuori** (v571): è l'unione per chiave `data`/`date` dei file
  `memoria/*.jsonl` e `config/verdict_history.jsonl` che il workflow `update-data.yml` usa in
  caso di conflitto di rebase (newline garantita, theirs vince a parità di data) — strumento
  della pipeline, non un passo di questo comando, che legge e non scrive.

Gli strumenti per un nome solo — `soglie.py TICKER`, `analisi_libro.py TICKER`,
`pacchetto_verdetto.py TICKER` — restano fuori per costruzione: qui l'oggetto è il libro.
`scripts/sorveglianza.py` **non si esegue da qui**: è il selettore della Routine oraria, e
seleziona un SOTTOINSIEME di ciò che questo comando guarda per intero — le notizie fresche del
giro, il movimento contro l'ampiezza del titolo, credito e FOMC. Eseguirlo qui aggiungerebbe una
seconda resa delle stesse grandezze accanto a quella del rapporto, che è la classe v161/v207.
`scripts/brief.py` e `scripts/brief_pagina.py` restano **fuori** con la loro ragione: è il prodotto quotidiano deciso dal CEO
il 12/09/2026 (due letture al giorno via Routine, 08:30 e 16:00 italiane), e seleziona un
SOTTOINSIEME di ciò che questo comando guarda per intero. Eseguirlo qui affiancherebbe una
seconda resa delle stesse grandezze a quella del rapporto, che è la classe v161/v207.
⚠ Non dipende da GitHub Actions: prende prezzi e notizie da sé (stockanalysis.com + Nasdaq per
simbolo), quindi continua a funzionare anche se la pipeline è ferma — e lo dichiara.

`scripts/numeri_libro.py` resta **fuori**: calcola i numeri dell'analisi che il CEO chiede in
chat (giornaliera di default, `--sedute 5` per la settimana) — attribuzione contro i riferimenti,
contributo al rischio, fattori, stress — e il formato della lettura sta in
`memoria/FORMATO_ANALISI.md`. Eseguirlo qui affiancherebbe una seconda resa delle stesse
grandezze a quella del rapporto (classe v161/v207).

`scripts/schede_progetto.py` resta **fuori** per la stessa ragione: porta nell'analisi in chat i
blocchi per titolo che la pipeline pubblica (sensibilità ai canali col loro R², revisioni,
autonomia di cassa, short, depositi SEC) per ogni nome di `memoria/LIBRO.md`. Il rapporto di
questo comando li legge già per intero dal pacchetto.

`scripts/rotazione.py` resta **fuori** per la stessa ragione di `numeri_libro.py`: è il blocco
della rotazione settoriale e dei possibili ingressi che l'analisi in chat riporta sempre (v468),
su prezzi di oggi; eseguirlo qui affiancherebbe una seconda resa della rotazione a quella del
rapporto.

`scripts/posizionamento.py` resta **fuori** per la stessa ragione di `numeri_libro.py` (v496): è il
blocco del posizionamento che l'analisi in chat riporta sempre — put/call di mercato e delle posizioni,
scadenze delle opzioni, grandi operatori della CFTC, bitcoin dall'ultima chiusura USA — e scrive due
memorie in `memoria/` (le sedute del put/call e la storia delle opzioni per titolo): questo comando
legge, non scrive. Da v499 porta anche la gamma dei dealer e il dark pool, e scrive una terza memoria
(`memoria/dark_pool.jsonl`).

`scripts/indici.py` resta **fuori** per la stessa ragione di `numeri_libro.py` (v499): è il blocco degli
indici S&P 500 e Nasdaq-100 che l'analisi in chat riporta sempre — P/E con la storia della sua fonte, stagione
delle trimestrali, volatilità implicita, concentrazione, ampiezza, tendenza — e scrive una memoria
(`memoria/indici.jsonl`, la storia raccolta del P/E del Nasdaq-100): questo comando legge, non scrive.

`scripts/statistica.py` resta **fuori** per la stessa ragione di `numeri_libro.py` (v528): è la pagina statistica
dell'analisi in chat e la prova d'ingresso che si lancia prima di un'operazione — conta i casi simili sui cinque anni
dei nomi seguiti — e la sua modalità `ingresso --registra` scrive una memoria (`memoria/diario_ingressi.jsonl`): questo
comando legge, non scrive.

`scripts/previsioni.py` resta **fuori** (v536): il sistema previsionale dell'analisi in chat (v536, LIBRO.md §1septdecies): unisce i moduli e scrive il registro dal vivo `memoria/previsioni.jsonl` — questo comando legge, non scrive.

`scripts/previsioni_titoli.py` resta **fuori** (v536): le probabilità di prezzo dai casi simili (v536), un modulo di `previsioni.py` — questo comando legge, non scrive.

`scripts/previsioni_opzioni.py` resta **fuori** (v536): le probabilità del modello lognormale e delle opzioni (v536), un modulo di `previsioni.py` — questo comando legge, non scrive.

`scripts/previsioni_portafoglio.py` resta **fuori** (v536): le probabilità del portafoglio dalla simulazione a blocchi (v536), un modulo di `previsioni.py` — questo comando legge, non scrive.

`scripts/previsioni_macro.py` resta **fuori** (v536): le probabilità del semaforo dalle serie FRED (v536), un modulo di `previsioni.py` — questo comando legge, non scrive.

`scripts/mercati_previsione.py` resta **fuori** (v536): quanto pagano Polymarket, Kalshi e FedWatch e la loro affidabilità storica (v536), un modulo di `previsioni.py` — questo comando legge, non scrive.

`scripts/registro_previsioni.py` resta **fuori** (v536): il registro dal vivo delle previsioni (v536): registra, risolve e misura, e scrive `memoria/previsioni.jsonl` — questo comando legge, non scrive.

`scripts/affidabilita.py` resta **fuori** (v535): è la misura comune dell'affidabilità delle previsioni (Brier, abilità contro
la base, fasce di calibrazione, quante se ne avverano su n) e lo schema dei loro record — un modulo senza esecuzione propria,
le cui prove girano nella suite.

`scripts/riserve.py` resta **fuori** (v542): è la seconda strada delle letture dell'analisi in chat — notizie per titolo,
calendario dei conti, ultima trimestrale — quando la prima fonte rifiuta; un modulo senza esecuzione propria, che
`brief.py` chiama. Questo comando legge, non scrive.

`scripts/tesi.py` resta **fuori** (v540): le tesi dell'analisi in chat (LIBRO.md §1novodecies): rilegge le tre
condizioni di ogni posizione e controlla quelle misurabili sulle prove della tenuta — questo comando legge, non scrive.

`scripts/cieca.py` resta **fuori** (v539): il giudizio alla cieca dell'analisi in chat (LIBRO.md §1octodecies): schede
anonime, verdetti ciechi e col nome, e il diario `memoria/giudizi_ciechi.jsonl` che misura il pregiudizio del
conflitto — questo comando legge, non scrive.

`scripts/laboratorio.py` resta **fuori** (v532): è il laboratorio del portafoglio su richiesta del CEO — nove
librerie open source, una domanda ciascuna (LIBRO.md §1sexdecies) — e chiede librerie che la pipeline non installa
(`scripts/requirements_laboratorio.txt`) e minuti di calcolo: si lancia quando il CEO lo chiede, non a ogni aggiornamento.

`scripts/concorrenti.py` resta **fuori** per la stessa ragione di `numeri_libro.py` (v503): è il blocco dei
concorrenti e delle quote di mercato che l'analisi in chat riporta sempre — le quote dal registro
`memoria/concorrenti.json`, con fonte e data, e la salute di ogni concorrente con le formule della pipeline — e scrive
una memoria (`memoria/concorrenti_dati.json`, le letture dei conti): questo comando legge, non scrive.

`scripts/sintesi.py` resta **fuori** per la stessa ragione di `numeri_libro.py` (v524): è la SINTESI OPERATIVA
dell'analisi in chat — il regime in sei luci, la mappa tesi × prezzo, cosa è cambiato — e legge i risultati che gli
strumenti del comando unico (`analisi.py`) scrivono in `memoria/dati/giro/`: fuori da quel giro non ha niente da
incrociare, e lo dichiarerebbe.

`scripts/misura_segnali_mercato.py` resta **fuori** (v500): non è un passo dell'analisi ma una MISURA da rieseguire
quando lo storico cresce, come i due backtest — se i segnali di mercato (curva della volatilità, gamma dei dealer, dark
pool, put/call, grandi operatori, multipli) avrebbero anticipato i cali. Il primo giro legge da fonti esterne circa
1.600 file e il risultato non cambia da un giorno all'altro: la conclusione sta in `memoria/LIBRO.md` §1ter.

`scripts/fonti_dirette.py` resta **fuori** per la stessa ragione di `numeri_libro.py` (v511): è il blocco FRESCHEZZA
DEI DATI dell'analisi in chat — le serie macro lette alla fonte (FRED col CSV pubblico, NY Fed, BCE, CNN) all'ora
dell'analisi, con la pipeline come ripiego dichiarato riga per riga — e scrive la lettura del giro in
`memoria/dati/fonti_dirette.json` (ignorata da git), che gli altri strumenti riusano: questo comando legge, non scrive.

`scripts/fonti_titoli.py` resta **fuori** per la stessa ragione (v512): è il blocco DATI PER TITOLO dell'analisi in chat
— analisti, FedWatch, CDS, vendite allo scoperto, date dei depositi SEC e trimestri mancanti letti alla fonte all'ora
dell'analisi — e scrive la lettura del giro in `memoria/dati/fonti_titoli.json` e i giorni di ICE che lo storico non ha
in `memoria/cds_sessione.jsonl`: questo comando legge, non scrive.

`scripts/analisi.py` resta **fuori** (v473): è il comando unico dell'analisi in chat — «Analisi»
e «Aggiorna analisi» del CEO — che esegue `fonti_dirette.py` e `fonti_titoli.py` e poi in parallelo `numeri_libro.py`, `brief.py`,
`schede_progetto.py`, `rotazione.py`, `posizionamento.py`, `indici.py`, `concorrenti.py`, `statistica.py`, `laboratorio.py` (le tre righe), `previsioni.py`, `cieca.py` (il bilancio) e `tesi.py`, già dichiarati fuori qui con la loro ragione, poi
`stato_sistema.py` (eseguito anche qui, al passo 3bis), e chiude con la checklist di `memoria/FORMATO_ANALISI.md`. Eseguirlo qui affiancherebbe al rapporto una seconda
resa delle stesse grandezze (classe v161/v207).

`scripts/scheda.py` resta **fuori** (v505): è la SCHEDA COMPLETA dell'analisi in chat — la scrive `scripts/analisi.py`
a ogni giro raccogliendo, parola per parola, le uscite dei suoi strumenti, già dichiarati fuori qui. Non legge dati ma
le uscite di un giro: eseguita da sola non avrebbe niente da raccogliere.

`scripts/credito.py` non è un passo di questo comando (v501): è la libreria della salute del credito — soglie e
mappature dichiarate del monitor (CDS, Altman, debito dai bilanci) — e la usano `schede_progetto.py`, `brief.py` e
`numeri_libro.py`, che sono già dichiarati qui. Una libreria sola perché la soglia del CDS è la stessa per la tenuta e
per il monitor, e due copie divergerebbero al primo ritocco.

`scripts/modifica_sicura.py` non è un passo di questo comando: è la libreria che ogni modifica ai
sorgenti deve usare, e la verifica che gira nel `pre-commit`. `scripts/rumore_yf.py` è la libreria
che raccoglie e riassume per causa le proteste di yfinance: la usano il rapporto e la pipeline, ed
è una sola perché due copie divergerebbero al primo ritocco.

`scripts/comuni.py` non è un passo di questo comando (v510): è la libreria delle tre rese che la pipeline e gli
strumenti dell'analisi devono dare uguali — il pavimento del rumore di un R² (`r2_rumore`, che la pipeline usa per
decidere se un canale c'è e le schede per dirlo), il titolo di una voce di feed decodificato come lo legge una persona
(`testo_feed`) e l'articolo con l'elisione davanti a un numero (`art`); da v511 anche le derivazioni delle serie
macro che l'analisi legge alla fonte e la pipeline pubblica (CPI per data, posti di lavoro, CCC, NFCI, SLOOS, Fear &
Greed). La usano `update_data.py`, `fonti_dirette.py`, `brief.py`,
`credito.py` e gli strumenti già dichiarati qui. Una sola, perché il 24/10/2026 il pavimento del rumore viveva solo
nella pipeline, e `numeri_libro.py` pubblicava i beta del libro senza: una seconda copia sarebbe stata la classe v161.

`scripts/fonti_primarie.py` e `scripts/test_fonti_primarie.py` restano **fuori** (v553): libreria backup macro keyless importata dalla pipeline e suo test parser senza rete; li esegue la CI, non /aggiorna.

`scripts/senior_analyst.py` e `scripts/test_senior_analyst.py` restano **fuori** (v554): libreria di calcolo senior analyst (tesi, contributo rischio, scenari, attribuzione) letta da UI/pacchetto e suo test offline; li esegue la CI, non /aggiorna.

`scripts/attribuzione_mensile.py` resta **fuori** (v558): report mensile on-demand da registro performance, non passo di ogni aggiornamento.

⚠ Un gate verifica che questo elenco sia COMPLETO: ogni script del repo deve essere o eseguito
qui, o dichiarato fuori qui, con la sua ragione. Se domani nasce uno strumento nuovo e nessuno
aggiorna questo file, il gate lo dice — invece di lasciare che il comando resti indietro in
silenzio, che è il modo in cui un comando smette di essere ottimale senza che nessuno se ne
accorga.
