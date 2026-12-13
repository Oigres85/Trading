# Senior Analyst — processo v554

Aggiornato: 2026-12-12. Scheda strutturata: `config/senior_analyst.json`.
Registri: `memoria/registro_scenari.jsonl`, `memoria/registro_gemini.jsonl`,
`memoria/attribuzione_mensile.jsonl`.

## Principio

- **Misure nude, nessuna regola imposta.** La dashboard è fonte di lettura di
  dati con provenienza e data. Nessuna soglia, stato, segnale, veto, stop
  prescrittivo o azione imposta dal sistema. Le decisioni sono del CEO;
  questo processo le prepara con tesi falsificabili, scenari e conseguenze
  quantificate (euro, peso, contributo al rischio, fisco).
- **Niente rotazioni in perdita per ora.** Indicazione del CEO del
  12/12/2026: niente vendite di posizioni in perdita per finanziare ingressi
  o sostituzioni, finché il CEO non cambia indicazione. È un'indicazione del
  CEO, revocabile da lui, non una regola del sistema.
- **Probabilità mai inventate.** Probabilità e rendimenti di scenario restano
  `null` finché un'analisi esplicita e datata non li assegna con motivazione.
  Un `null` dichiarato vale più di un numero riempito per forma.
- **ANT giudicata come le altre.** Dal 13/12/2026, decisione CEO: conflitto
  dichiarato, ma tesi falsificabile, KPI, scenari e invalidazione come ogni posizione.

## Dati reali già in `data/data.json` (da usare, non da reinventare)

Allo snapshot corrente la dashboard contiene già, per titolo e con data/fonte:

- **Analisti**: target, rating e **revisioni EPS a 7 e 90 giorni**
  (campo `analisti` per titolo in watchlist/portfolio).
- **Credito**: debito, oneri e copertura (campo `credito`), più debito vero
  da SEC EDGAR (`macro.debito_sec`, fatti XBRL 10-Q/10-K).
- **CDS parziale**: CDS 5 anni ICE dove quotati (`macro.cds`); assenti o
  parziali su alcuni nomi — l'assenza va dichiarata, non colmata.
- **Short interest**: FINRA consolidato (`macro.short_interest`), due
  regolamenti al mese, con data di regolamento e pubblicazione.
- **Opzioni chain**: catene per titolo (`options`: spot, scadenze, contratti),
  con freschezza dichiarata in `macro.blocchi_freschezza`.
- **Contributo al rischio**: `risk_contrib` per posizione, con beta, VaR/ES e
  correlazioni di portafoglio in `totals`.

Prima di chiedere un dato nuovo, verificare se è già qui e con che data.
Se è vecchio o assente: dichiararlo (`n.d.`), non stimarlo in silenzio.

## Le 14 proposte — processo

### 1. Tesi falsificabili per titolo

Ogni posizione (MU, AMD, NVDA, PLTR, MRVL, RGTI, BE, SKHY, MSTR, CRWV, WDC,
ORCL, BTP-V28) ha in `config/senior_analyst.json`: tesi, orizzonte, KPI,
condizioni di conferma, condizioni di smentita, catalizzatori. Una tesi è
utile solo se può essere smentita da un fatto osservabile: a ogni trimestrale
si registra quale condizione si è verificata. ANT: solo `fatti_da_osservare`.

### 2. Variant perception

Per ogni titolo: `consenso_osservabile` (target/rating/revisioni EPS 7/90g da
data.json, incrocio Investing.com), `differiamo` e `perche` — entrambi `null`
nella scheda, da compilare solo in un'analisi datata. Se non differiamo dal
consenso, dirlo: il rendimento atteso è allora quello del consenso, e la
posizione si giustifica solo per peso/rischio, non per alfa atteso.

### 3. Contributo al rischio

Ogni proposta di variazione dichiara, prima/dopo: peso sul patrimonio,
`risk_contrib`, beta di portafoglio, VaR/ES 1 giorno in euro, correlazione col
resto del libro. Il denominatore è sempre il patrimonio totale (azionario +
BTP + liquidità), dichiarato esplicitamente. Misure, non soglie: nessun tetto
imposto, ma il costo in rischio di ogni euro spostato va scritto.

### 4. Catalizzatori e pre-mortem

Calendario immediato: **ORCL conti 14/12/2026** e **MU conti 17/12/2026**
(date stimate, non confermate IR — dichiararlo sempre), eventi macro in
calendario il **16, 17, 18 e 23 dicembre 2026** (il 18 è anche witching,
`macro.witching`). Prima di ogni evento rilevante, scheda pre-mortem:

- peso della posizione e impatto in euro di ±10% / ±20% sul titolo;
- cosa il consenso si aspetta (EPS/ricavi/guidance) e cosa è già nel prezzo
  (revisioni 7/90g, opzioni: move implicito se leggibile dalla chain);
- scenari bear/base/bull descritti a parole, probabilità `null` salvo analisi
  esplicita (vedi §11), registrati in `registro_scenari.jsonl`;
- KPI che decideranno conferma/smentita della tesi (§8) e dove leggerli
  (comunicato, call, filing EDGAR);
- nessuna azione pre-impegnata: il pre-mortem prepara la lettura, non
  prescrive l'operazione.

Dopo l'evento: esito registrato nello stesso registro (campo `esito`) e
confronto con QQQ/SMH/non fare nulla (§6).

### 5. Capitale scarso — fonti ammesse

La liquidità è scarsa e va trattata come tale. Fonti ammesse per nuovi
ingressi o incrementi, finché vale l'indicazione CEO del 12/12/2026:

1. **Liquidità: 5.000 €** (dichiarata dal CEO, in `config/portfolio_state.json`).
2. **Nuovo capitale** versato dal CEO, se e quando dichiarato.
3. **BTP-V28** (vendita anticipata o scadenza ottobre 2028), con costo/fisco
   dichiarati prima.
4. **Guadagni**: vendite di posizioni in guadagno, con fisco calcolato prima
   (zainetto minus assente, dichiarato dal CEO l'11/12/2026).

**Non ammesse per ora**: vendite di posizioni in perdita per finanziare
ingressi/sostituzioni (indicazione CEO 12/12/2026, revocabile da lui). Ogni
proposta dichiara la fonte, l'importo, il fisco stimato e cosa resta di
liquidità dopo. Se la fonte non c'è, la proposta è un'idea in attesa, non un
piano.

### 6. Attribuzione mensile vs QQQ / SMH / non fare nulla

Registro: `memoria/attribuzione_mensile.jsonl`. Baseline 2026-12-12 con valori
approssimati da snapshot noti (patrimonio ≈265.700 €, azionario ≈220.000 €,
BTP ≈40.800 €, liquidità 5.000 €), dichiarati approssimati nella riga stessa.
A fine mese si compila: patrimonio e componenti, rendimento del mese,
rendimento QQQ e SMH nello stesso periodo (stessa valuta o cambio dichiarato),
controfattuale "non fare nulla" (portafoglio invariato dal baseline, stesso
periodo), versamenti/prelievi del mese scorporati dal rendimento.

Limiti dichiarati: baseline approssimato, prezzi di chiusura non sincronizzati
tra mercati, cambio EUR/USD da dichiarare, dividendi/cedole da includere o
escludere esplicitamente, benchmark in USD contro patrimonio in EUR. Un mese
non prova alfa: serve la serie, e ogni mese si registra anche se sfavorevole.

### 7. Revisioni e guidance bridge

A ogni trimestrale, per il titolo in esame, bridge in tabella:

| Voce | Consenso pre-conti | Consenso post-conti | Variazione | Fonte/data |
|---|---|---|---|---|
| EPS trimestre corrente | | | | |
| EPS anno corrente/prossimo | | | | |
| Ricavi trimestre/anno | | | | |
| Guidance società vs consenso | | | | |

Usare le revisioni EPS 7/90g già in data.json per la direzione, il bridge per
l'evento. **Buco storico dichiarato**: non esiste uno storico completo e
riconciliato delle revisioni pre/post conti per i trimestri passati; il bridge
parte da ora (ORCL 14/12, MU 17/12) e il passato non va ricostruito a memoria
o da fonti non verificate.

### 8. KPI per titolo

I KPI decisivi sono nella scheda JSON, specifici per nome: MU/SKHY
HBM/prezzi DRAM-NAND/guidance; NVDA/AMD GPU/backlog/data center; ORCL
RPO/capex/FCF/debito; CRWV contratti/backlog/debito/costo; MSTR BTC per
azione/premio NAV/debito convertibile; PLTR crescita commerciale/AIP; MRVL
custom silicon/optical; RGTI ricavi/contratti/cassa; BE backlog/margini; WDC
HDD cloud/prezzi; BTP-V28 rendimento/scadenza; ANT con tesi/KPI come le altre posizioni.
In analisi si citano i KPI con valore, fonte e data; un KPI non disponibile è
`n.d.`, non un'opinione.

### 9. Debito vero da EDGAR

Per i nomi indebitati (ORCL, CRWV, MSTR, BE, WDC e ogni altro): debito da
fatti XBRL SEC EDGAR 10-Q/10-K (`macro.debito_sec` in data.json, fonte
primaria), non da aggregatori. Dichiarare: totale, parte corrente/non
corrente, oneri, copertura, scadenze e convertibili dove i filing li danno.
Ciò che EDGAR non dà in forma strutturata (covenant, costo medio puntuale) si
legge nel filing o si dichiara `n.d.`. CDS parziale (§Dati) è un termometro
di mercato aggiuntivo, non un sostituto del debito vero.

### 10. Opzioni e posizionamento — fonti e assenze

Disponibili in data.json: opzioni chain per titolo (spot, scadenze,
contratti; freschezza in `macro.blocchi_freschezza`), put/call SPY
(`macro.putcall`), short interest FINRA (`macro.short_interest`).
**Assenze dichiarate**: insider trading e flussi ETF sono `n.d.` se non
presenti in data.json allo snapshot usato — non vanno citati da memoria o da
titoli di giornale. Posizionamento descrive il mercato, non prescrive azioni.

### 11. Scenari ed EV — probabilità esplicite o niente EV

Schema bear/base/bull per titolo nella scheda JSON e righe evento in
`registro_scenari.jsonl` (ORCL e MU pre-conti già predisposte, probabilità e
rendimenti `null`). Valore atteso solo con probabilità esplicite:

`EV% = p_bear × r_bear% + p_base × r_base% + p_bull × r_bull%`,
con `p_bear + p_base + p_bull = 1`, ogni `p` e `r` motivati per iscritto
nell'analisi che li assegna, con data e autore del processo. Se una
probabilità non è difendibile, resta `null` e l'EV non si calcola: si
presentano gli scenari e le conseguenze in euro, senza fingere precisione.

### 12. Gemini come secondo analista avversario

Gemini, se attivato, riceve **lo stesso prompt e lo stesso pacchetto dati**
di Muse e risponde **nello stesso schema** (tesi, KPI, conferma/smentita,
scenari, variant perception). Il confronto registra le **divergenze**
(tesi, probabilità, KPI decisivi, fonte di capitale) in
`memoria/registro_gemini.jsonl`: `prompt_hash`, modello, risposta, divergenze,
esito ex post. Divergere è il valore: un secondo analista che conferma tutto
non aggiunge nulla.

Stato attuale: **API non attiva**. Nessuna chiave Gemini è configurata e
nessuna analisi Gemini esiste: il registro contiene solo la riga
schema/template con stato `api_non_attiva`. L'attivazione richiede una chiave
Google AI Studio fornita dal CEO tramite scheda sicura a Muse — mai in chat,
**mai nella dashboard** (sito statico e pubblico: una chiave lì sarebbe
pubblica). Finché la chiave non c'è, nessuna risposta Gemini va simulata.

### 13. Alert materiali — definizioni, senza modificare Investing

Definizioni di materialità per decidere quando un fatto merita un'analisi
fuori calendario (misure, non regole di trading):

- trimestrale/guidance che verifica una condizione di conferma o smentita
  della tesi del titolo;
- contratto, finanziamento, emissione o filing 8-K che cambia backlog,
  debito, diluizione o BTC per azione in misura rilevante rispetto alla
  posizione;
- revisione EPS 7 giorni netta e ampia rispetto alla dispersione del consenso
  (da leggere in data.json, con numeri citati);
- evento macro in calendario (16/17/18/23 dicembre 2026 e successivi) con
  esito diverso dalle attese di mercato osservabili;
- variazione di prezzo giornaliera che sposta il patrimonio in misura
  dichiarata in euro (calcolata sul peso reale, non su soglie generiche).

Gli alert su Investing.com restano quelli impostati dal CEO/con il suo sì:
questo processo **non li modifica** e non ne crea di nuovi senza sua
indicazione esplicita.

### 14. Revisione trimestrale del capitale — template

Ogni trimestre, una pagina con:

- patrimonio e componenti (azionario/BTP/liquidità) a inizio/fine trimestre,
  versamenti/prelievi scorporati;
- attribuzione del trimestre vs QQQ/SMH/non fare nulla (da
  `attribuzione_mensile.jsonl`), limiti dichiarati;
- tesi confermate/smentite nel trimestre, per titolo, con il fatto decisivo;
- scenari registrati vs esiti (`registro_scenari.jsonl`): calibrazione onesta,
  inclusi gli errori;
- divergenze Gemini vs Muse ed esiti, se l'API sarà attiva
  (`registro_gemini.jsonl`);
- fonti di capitale disponibili per il trimestre successivo (§5) e fisco
  stimato delle eventuali vendite in guadagno;
- domande aperte per il CEO solo se cambiano una decisione (drawdown
  accettato, versamenti futuri, regime fiscale, strumenti ammessi);
- indicazione "niente rotazioni in perdita": confermata o revocata dal CEO,
  registrata con data.

## Registri — regole di compilazione

- Una riga JSON per evento/mese, mai riscrivere le righe passate: le correzioni
  sono righe nuove con riferimento alla precedente.
- `null` = non ancora assegnato/osservato. Mai riempire per completezza.
- Ogni numero con fonte e data; valori approssimati dichiarati approssimati.
- Esiti compilati ex post anche quando smentiscono la tesi o lo scenario.
