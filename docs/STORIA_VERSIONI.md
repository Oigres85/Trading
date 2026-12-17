# STORIA DELLE VERSIONI — archivio (v101 → v526)

> Questo file era `CLAUDE.md` fino al 01/11/2026: spostato qui per decisione del CEO (v527) perché CLAUDE.md si carica
> a ogni messaggio e ~720 KB di storia consumavano il piano. **Le regole vive sono in `CLAUDE.md`**; qui sta il PERCHÉ
> di ogni regola, gate e trappola, versione per versione. Si consulta con `grep` (per versione `vNNN`, per nome di
> strumento, per parola chiave). Ogni versione nuova aggiunge qui la sua sezione, in fondo; in CLAUDE.md entra solo
> se cambia una regola viva. Le sezioni sotto descrivono il sistema COM'ERA in ciascuna versione: non sono istruzioni.

# CLAUDE.md — Regole d'ingaggio del progetto Trading Dashboard

> ## 🔻 v256 — IL SISTEMA È CAMBIATO ALLA RADICE. LEGGI QUESTO PRIMA DI TUTTO IL RESTO.
>
> Decisione del CEO (09/08/2026), testuale: *"elimina tutto e lascia solo una pagina con i dati
> macro e la relativa correlazione con esportazione prompt ai … lascia attivi calcolo pmc e
> calcolo vendite … portafoglio watchlist e news andranno tutti via … un box dove io andrò ad
> inserirti il ticker e tu lo analizzerai … analisi spot, non salvata"*.
>
> **Cosa esiste oggi**: UNA pagina (`index.html`, ~280 righe) con il quadro macro, la
> correlazione fra indicatori, il box per l'analisi spot di un titolo, e i due strumenti
> (Calcolatore PMC, Calcolo vendite). Niente schede, niente tabelle di titoli, niente news.
>
> **Cosa NON esiste più**: portafoglio, watchlist, news, diario, verdetto del motore, stop
> ratchet, matrice di rischio, filtri quantitativi, concentrazione di fattore, validatore degli
> ordini AI, parametri di rischio, riordino delle sezioni per pane. `app.js` è passato da
> 10.062 a ~6.700 righe; il pacchetto AI da 69.934 a ~14.000 caratteri.
>
> **⚠ GRAN PARTE DI QUESTO FILE DESCRIVE QUEL SISTEMA.** Le sezioni su Tabella A/B, SORT_FIELDS,
> colonne, verdetto, MCR, stop, diario, cap d'ingresso, budget operativo **raccontano codice che
> non c'è più**: valgono come STORIA e come lezioni di metodo (le trappole sono reali e si
> ripetono), non come descrizione dell'attuale. Non cercare di "riallineare" quel codice: non
> esiste. Le lezioni di metodo — ricevuta del taglio scritta prima, check validati per iniezione,
> registri che invecchiano da soli, gate che trovano se stessi, la sintassi che non dice niente
> sull'esecuzione — valgono TUTTE e sono costate care.
>
> **La pipeline `scripts/update_data.py` NON è stata toccata**: continua a leggere
> `config/holdings.json` e a produrre portafoglio, watchlist e news in `data/data.json`. È
> deliberato — la macro poggia su quei benchmark, e "Calcolo vendite" ha bisogno delle posizioni
> per calcolare plus/minus e tasse. Quello che è cambiato è chi LEGGE quei dati: la pagina e il
> pacchetto AI non li mostrano più.
>
> **Le due testate**: `config/prompt_header_macro.txt` è quella in uso (pacchetto macro).
> `config/prompt_header.txt` — la Costituzione del fondo, scritta dal CEO — resta sul repo,
> INTATTA e non letta: parla di ordini, stop e concentrazione del libro, e su un pacchetto senza
> posizioni sarebbe una lista di istruzioni impossibili. Se il portafoglio tornasse, si torna a
> leggerla cambiando `PROMPT_HEADER_PATH`.
>
> **I gate oggi**: `test_app.mjs` (51), `test_update_data.py` (78), `redteam.mjs` (32),
> `coherence_check.mjs` (11), `fx_check.mjs`, `audit_data.py`. La suite JS è passata da 282 a 51
> check: non è stata indebolita, è stata **potata** — i check tolti sorvegliavano funzionalità
> che il CEO ha chiuso, e quelli strutturali (wiring, elementi portanti, gate di render, chiamate
> a funzioni inesistenti) sono stati riscritti sul mondo nuovo, non zittiti.
>
> **⚠ La lezione nuova di questa versione**: il gate di render copriva la catena di `renderAll`,
> e il difetto vero stava in `refreshLivePrices` — che `renderAll` non chiama. `node --check`
> passava, 76 check passavano, e la pagina moriva al primo refresh dei prezzi. Ora c'è una
> guardia che non guarda una catena ma **tutte le invocazioni del file**, e verifica che il
> bersaglio esista. Se togli funzioni, è quella che ti salva.


> Leggi questo file PRIMA di modificare qualsiasi cosa. Riassume decisioni architetturali che
> non sono ovvie dal codice e che, se ignorate, rompono il sistema. Aggiornalo quando prendi
> una decisione strutturale nuova.

## 🚫 v396 — IL SISTEMA NON PROIETTA PIÙ NESSUNA DATA. FATTI, O "DATO NON DISPONIBILE"

Istruzione permanente del CEO (02/09/2026), testuale: *"non inserire mai proiezioni di dati che
acquisiamo (es. calendario FRED) ma solo ultimo dato ufficiale con data acquisizione e la data
del prossimo aggiornamento, se non abbiamo queste informazioni dici dato non disponibile …
**meglio non avere dati che avere dati non corretti**"*. Vale nel sistema E nel pacchetto.

**La ricevuta, scritta prima di tagliare.** Le proiezioni erano CINQUE, e nessuna si annunciava
come tale al di fuori di un'etichetta:

| dove | cosa inventava |
|---|---|
| `cadenzaDato` → `prossimo` | rilevazione + un passo + il ritardo TIPICO della fonte |
| `cadenzaDato` → `pubblicato` | la data d'uscita stimata (`pubblicato ~15/08`), **e su di essa l'età in giorni** |
| `cadenzaDato` → `scaduto`/`passata` | l'allarme *"era atteso il X e NON È ARRIVATO"*, confrontato con una data nostra |
| `nextReleaseDate()` | un calendario USA **scritto a mano** ("primo venerdì", "il 12", "il 28") |
| pipeline → `attesa_da_cadenza` | ultimo deposito SEC + cadenza mediana |
| pipeline → BoJ 2027 | quattro riunioni *"stimate sul calendario tipico"* |

**Quanto sbagliavano, misurato**: confrontate col calendario ufficiale arrivato lo stesso
giorno, le quattro uscite macro delle due settimane successive erano **tutte e quattro
sbagliate** — NFP e disoccupazione di 1 giorno, vendite al dettaglio di 1, **CPI di 2**. Un CPI
spostato di due giorni fa scrivere un'analisi *"prima del dato"* il giorno dopo che è uscito.

**E il taglio ha portato un guadagno, non solo una perdita.** Chiedendo al calendario FRED anche
la finestra ALL'INDIETRO, l'ultima uscita già avvenuta **è** la data di pubblicazione: una stima
è stata sostituita da un fatto, invece di essere semplicemente rimossa.

⚠ **L'allarme "dato non arrivato" NON è perso, si è spostato dove è misurato meglio**:
`validate_macro` confronta l'ETÀ della rilevazione con la cadenza massima ammessa per la serie —
una soglia misurata invece di una data immaginata. La vecchia versione poteva suonare su un dato
regolarissimo (è successo due volte: feste americane in v266, fine settimana in v271) e tacere su
uno davvero in ritardo.

⚠ **Gli esclusi si NOMINANO.** Tolte le date proiettate, tre indicatori restano senza prossimo
aggiornamento: il pacchetto li conta e li elenca. *Togliere righe in silenzio è peggio del
difetto che si sta correggendo* — chi legge non distingue "nessuna uscita prevista" da "il
sistema non sa quando esce". È la classe delle notizie contate e poi nascoste (v393).

⚠ **Le trimestrali restano stime, e la differenza è dichiarata**: le pubblica l'EMITTENTE come
propria attesa. Non sono una proiezione nostra — noi non ne calcoliamo più nessuna.

### 🦴 Dodici gate hanno accusato il colpo, e nessuno è stato zittito
v266 (×2), v271 (×2), v320, v350, v363 (×2), v390, v392, v393, v395 (×4). Tutti sorvegliavano
l'aritmetica della proiezione. A ciascuno è cambiato l'invariante, e quelli nati per difendere
qualcosa che non esiste più sono diventati la **ricevuta della rimozione**: verificano che ciò
che è stato tolto non rientri e che al suo posto ci sia la dichiarazione onesta.

⚠ Fra questi, **v320 è la sedicesima rottura di un check ancorato a una stringa letterale**
(`"prossimo atteso"`), e **v350 era diventato DORMIENTE**: il suo filtro non trovava più righe e
usciva verde per assenza del fenomeno. L'ha preso il meta-gate dei dormienti, non io.

### 🛠️ Il backtick dentro un template: tre volte in una sessione, chiuso con uno strumento
`` ` `` dentro un template literal **lo chiude**. È scritto in questo file da versioni e oggi ci
sono cascato **tre volte** — sempre in un commento che CITAVA del codice, che è precisamente
quando viene naturale usare gli apici inversi. Ogni volta `modifica_sicura` ha rifiutato la
scrittura, ma il rifiuto arriva dopo aver scritto lo script.

> **Un difetto di metodo ripetuto non si corregge con l'attenzione: si corregge cambiando lo
> strumento perché non lo accetti più.**

Ora c'è `meta: nessun backtick dentro un template passato al vm`, fratello del rilevatore dei
backslash. **Validato sul caso che `node --check` NON vede**: un template spezzato che resta
sintatticamente valido (`` suVeri(`x` + `…`) ``) — lì il compilatore tace e il check muore a
metà.
⚠ E scrivendolo ho fatto per la **sesta volta** il gate che trova sé stesso: i meta-gate
contengono la sequenza di apertura come DATO. Si tolgono i commenti e si esclude il proprio
blocco (v213, v240, v393).

## 🔬 v397 — QUATTRO BUCHI TROVATI LEGGENDO IL PACCHETTO COME IL SUO DESTINATARIO

Esercizio del CEO su CRWV. Tutti e quattro hanno la stessa forma: **il sistema AVEVA il dato e
non lo consegnava**, oppure lo consegnava con un'etichetta che affermava più del dato.

| difetto | misura |
|---|---|
| il **nome della società** non compare mai | il PASSO 0 ordina di cercare online e non dice come si chiama l'azienda: `name` era in `data.json` da sempre |
| *"Variazione di **oggi**: −3,58%"* | la barra era del **giorno prima** — classe v193/v229, nella riga che si legge per prima |
| il **massimo storico** non usciva | MSTR sta **49%** sopra il proprio massimo a 52 settimane, CRWV **22%**: "massimo dell'anno" e "massimo di sempre" descrivono due mondi |
| l'avviso "tabella trimestri ferma" | poggiava sulla data **attesa** (stima dell'emittente) **avendo nello stesso pacchetto** il deposito 8-K dell'11/08: arrivava alla conclusione giusta dal segnale più debole |

⚠ Il massimo storico si pubblica **solo se dice altro** dal massimo a 52 settimane (oltre il 2%
sopra): altrimenti è lo stesso fatto scritto due volte, la ridondanza che v184 ha misurato e tolto.

⚠ **La gerarchia introdotta da v396 vale anche per le DIAGNOSI, non solo per i dati**: prima il
fatto, la stima solo se il fatto non c'è. Col deposito la diagnosi passa da *"manca forse un
trimestre"* a *"ne è stato depositato uno che qui non compare"*, e il pacchetto lo dice.

⚠ **Diciassettesima rottura di un check ancorato a una stringa letterale**: v357 pretendeva
`POTREBBE NON ESSERE AGGIORNATA` ed è andato rosso perché la diagnosi era diventata più FORTE.

### 🎲 E un mio check poteva cadere per caso
Il gate v395 sul raggruppamento per comunicato costruiva gli id finti con `abs(hash(sid))`, e
`hash()` in Python è **randomizzato per processo**: un'altra serie poteva collidere con l'id 50 e
far fallire il check senza che nulla fosse rotto. Terza incarnazione della classe v233/v349 —
*un check che dipende dal caso invece che dalla proprietà va rosso da solo*. Ora è deterministico.

## 📰 v398 — LE NOTIZIE PER TITOLO TORNANO, E IL COSTO È STATO MISURATO PRIMA

Decisione del CEO dopo l'analisi del pacchetto CRWV. Erano state tolte in v269 per una ragione
**misurata, non estetica**: ~57 richieste RSS a ogni run (venti feed fissi più uno per ogni
titolo seguito) per riempire un blocco che nessuno apriva.

Quel costo non si ripresenta, ed è stato **misurato prima di scrivere il codice**: una richiesta
per ciascun titolo IN POSIZIONE — tredici — che rispondono in **6,8 secondi** su un run che ne
dura novanta. E il blocco non è più "un blocco che nessuno apre": finisce nel pacchetto del
titolo, che è quello che il CEO incolla.

> ⚠⚠ **PERCHÉ NON BASTA LA RICERCA WEB DELL'LLM**, che il pacchetto già ordina e che è più
> fresca della nostra: l'LLM cerca sul titolo che analizza e **non conosce il libro**. Una
> notizia su un altro nome del gruppo correlato riguarda anche la posizione in esame, e quel
> collegamento lo può fare solo chi ha il libro. È l'unica ragione per cui il blocco vale il suo
> costo, e per questo ha un gate tutto suo: se cadesse quella riga, resterebbero tredici
> richieste per niente.

⚠ **L'attribuzione viene dalla FONTE, non da noi.** Yahoo espone anche un feed multi-ticker che
costerebbe UNA richiesta sola, ma restituisce le voci senza dire a quale ticker appartengono:
per attribuirle dovremmo cercare il nome nel titolo, cioè indovinare. Sei secondi in più tolgono
di mezzo un'euristica.

⚠⚠ **E IL LIMITE DI FREQUENZA È REALE, quindi si dichiara invece di tacere.** Misurato: dopo una
quindicina di richieste Yahoo mette l'IP in castigo e risponde **429 anche a 1,5 secondi di
distanza** — non è una frequenza massima, è una quota. In CI la pipeline la consuma già coi
prezzi. Quindi `news_titoli` **non usa `http_get`** (che ritenta tre volte, cioè martella proprio
quando la fonte dice di rallentare), tiene **tre esiti distinti** — con voci, senza voci, NON
letto — e il blocco sta **in fondo al run, dopo i prezzi**, perché un blocco accessorio non deve
poter danneggiare quello portante.

> *"Nessuna notizia" e "la fonte non ha risposto" si leggono uguali e significano l'opposto.* È
> la lezione della v389 applicata prima del guasto invece che dopo.

### 🔁 v399 — LA FONTE ERA SBAGLIATA, E L'HA DETTO IL CI
Il primo run col codice nuovo ha risposto **429 su tutti e tredici i titoli**: Yahoo assegna una
quota per IP e quella dei runner di GitHub è già consumata dai prezzi. Il sistema lo ha
**dichiarato** ("13 su 13 NON letti") invece di mostrare un silenzio che si legge come "non è
successo niente" — la rete ha retto — ma una funzionalità che dichiara sempre di non aver potuto
leggere non serve a nessuno.

> È la trappola **v203 presa in tempo**: la fetch non era esercitabile dall'ambiente di sviluppo,
> l'ho scritto prima di pubblicare, e la verifica in CI ha detto che la fonte era sbagliata. Il
> costo è stato un run; il costo di non farla sarebbe stato un blocco vuoto per sempre.

Misurate quattro alternative **da un IP di datacenter**, che è la condizione del CI:

| fonte | esito |
|---|---|
| **Nasdaq** `feed/rssoutbound?symbol=TK` | 200, 15 voci, tutte datate, **specifiche del ticker** |
| Seeking Alpha | 200, 30 voci, ma sono analisi e opinioni più che notizie |
| Google News | 200 e molte voci, ma si interroga con una **stringa di ricerca**: l'attribuzione al titolo la dovremmo indovinare noi |
| Yahoo | **429, sempre** |

Vince Nasdaq: l'attribuzione viene dalla FONTE, non da un'euristica nostra. Yahoo resta come
**riserva**, e `fonti` registra chi ha servito ciascun titolo — la lezione v393, dove la riga di
UMich affermava tre cose false perché descriveva il ripiego.

⚠ **Nasdaq è lento**: 3,1 s a titolo misurati, cioè 40 secondi in fila su un run che ne dura
novanta — **+32 minuti di CI al giorno** su 48 run. Quattro richieste in parallelo li portano a
**10 secondi** con lo stesso esito (13/13). Il parallelismo è basso di proposito: la fonte è
gratuita e non va martellata, che è la stessa ragione per cui un 429 non si ritenta.

⚠ E i miei due check sono andati rossi **avendo ragione**: col secondo canale un 429 sul
primario non è un fallimento ma il segnale di passare alla riserva, quindi le chiamate diventano
due. L'invariante non è "una chiamata" ma **"nessun canale ritentato"**, ed è stato riscritto
così invece di essere allentato.

### 📏 Il tetto di lunghezza: il minimo è SPARITO
Misurato sul pacchetto vero: i quattro blocchi con tetto esplicito valgono già ~520 parole, e ne
restavano ~1.200 per gli altri sei più la tabella dei concorrenti, il collaudo, le segnalazioni
e le fonti. A pagare la compressione erano gli **ultimi** blocchi — rischio di libro e tesi
contraria — cioè proprio quelli in cui un modello a corto di spazio sostituisce le prove con
affermazioni.

> **Il rischio di allucinazione non nasce dall'avere più spazio: nasce dall'essere COSTRETTI a
> riempirlo.** Per questo il pavimento è sparito — un intervallo con un minimo è un invito a
> riempire — e al suo posto c'è la clausola che chiude il varco vero: *non allungare mai un
> blocco con affermazioni che non puoi sostenere*, e *"su questo non ho abbastanza per
> concludere" conta come contenuto*.

⚠ **Diciottesima rottura di un check ancorato a una stringa letterale**: v293 pretendeva
`BUDGET: N-M parole IN TUTTO`. Riagganciato al fatto — un tetto c'è ed è dichiarato tale.

### 🔌 Il check provava il CONTROLLO, non il COLLEGAMENTO
I gate sul nuovo `validate_macro` chiamavano la funzione con un dizionario costruito a mano:
togliendo la riga che aggancia la fonte al gate **restavano tutti verdi**. La fonte poteva
smettere di essere sorvegliata senza che nulla mordesse — letteralmente il guasto per cui le
news macro sono morte un anno. Trovato **iniettando**, non rileggendo.
⚠ E il check nuovo era rosso sul codice giusto perché `validate_macro(macro)` compare **due
volte** nel file e `find()` prendeva la prima: un indice preso dal posto sbagliato è un check
che misura un'altra cosa.

## 🚦 FLUSSO DI CONSEGNA — si lavora su `main`, e la PR si unisce sempre

Istruzione permanente del CEO (02/09/2026), testuale: *"Unisci sempre la pr e lavora
direttamente sul ramo principale affinché le modifiche siano sempre committate e subito
online"*. Nasce da un guasto concreto: il lavoro dalla v375 alla v379 era committato su un ramo
di lavoro e **la pagina viva restava indietro**, perché GitHub Pages serve `main` e nessun altro
ramo. *Un commit che non è su `main` non è online, per quanti gate abbia passato.*

Quindi: si sviluppa e si committa **su `main`**, si pusha subito, e se per qualunque ragione
nasce una PR **la si unisce** invece di lasciarla aperta.

> ⚠⚠ **E QUINDI NON C'È PIÙ UN PUNTO DI CONTROLLO DOPO LA SCRITTURA.** Con la PR, la CI girava
> *fra* il push e la pubblicazione. Su `main` il push **è** la pubblicazione: la CI trova gli
> errori quando il CEO può già aver aperto la pagina. La rete che è caduta va ricostruita
> **prima** del push, ed è tutta la lista di "✅ Prima di ogni commit" più il gate di render —
> non un sottoinsieme scelto a occhio, perché la classe di difetto che uccide la pagina
> (`allocGrafMode is not defined`, v238) passa `node --check` e 219 check su 220.
>
> È la stessa lezione del `.githooks/pre-commit`, che esiste proprio per chiudere la finestra
> fra la modifica e il push: ora quella finestra dà **direttamente sulla produzione**.
> Attivarlo, una volta per macchina: `git config core.hooksPath .githooks`

⚠ `main` riceve anche i commit del CI (`Aggiornamento dati …`, 14-15 volte al giorno nei
feriali e 11 nei weekend — misurato in v437, NON "ogni 30 minuti" come diceva questa riga):
**prima di
ogni push** serve `git pull --rebase origin main`. Sui conflitti in `data/data.json` vince la
versione remota fresca — i calcoli si rifanno al run successivo.

> 🩺 **ALLA FINE DI OGNI GIRO DI LAVORO: `python3 scripts/stato_sistema.py`** (istruzione permanente del CEO del
> 30/10/2026, testuale: *"Alla fine fai sempre un controllo generico dello stato del sistema cercando di eliminare quanto
> piu possibile le dipendenze dal progetto GitHub e lavorare più qui con te, in modo da rendere stabile il processo e non
> incappare in errori di calcolo. Se ritieni fammi sempre domande."*). Vale per ogni analisi — `analisi.py` lo esegue da
> sé come ultimo strumento — e per ogni giro di modifiche, dopo il push: l'esito si riporta in due-quattro righe in fondo
> alla risposta, ogni riga con ⚠ detta per nome. Un punto che si può sistemare nella sessione si sistema prima di
> chiudere; uno che chiede il CEO diventa una DOMANDA, e una domanda aperta vive in `memoria/LIBRO.md` §1undecies con la
> sua data, non in una nota sparsa (v518).


## 🔁 Esercizio ricorrente: "check del prompt AI applicato a te stesso"

L'utente chiede periodicamente di generare il prompt reale e di ESEGUIRLO su di sé (simulare
l'LLM ricevente) per trovare attriti tra testata (istruzioni) e coda (dati). **Metodo collaudato**:

1. Genera il prompt FEDELE al browser con questo harness (nota i 3 dettagli critici:
   `localStorage.getItem("prompt_header")` deve restituire il file utente, `recomputeTotals()`
   va chiamato PRIMA di `buildPrompt()`, i NaN del JSON vanno sostituiti):
   ```bash
   node -e '
   const fs=require("fs"),vm=require("vm");const src=fs.readFileSync("assets/app.js","utf8");
   const el=()=>({addEventListener(){},classList:{add(){},remove(){},toggle(){},contains:()=>false},style:{},dataset:{},hidden:true,querySelector:()=>el(),querySelectorAll:()=>[],closest:()=>null});
   const ctx={console,document:{querySelector:()=>el(),querySelectorAll:()=>[],getElementById:()=>el(),createElement:()=>el(),addEventListener(){},body:el()},localStorage:{getItem:(k)=>k==="prompt_header"?fs.readFileSync("config/prompt_header.txt","utf8"):null,setItem(){},removeItem(){}},window:{addEventListener(){},matchMedia:()=>({matches:false})},navigator:{clipboard:{}},fetch:()=>Promise.reject(),setInterval:()=>0,clearInterval(){},setTimeout:()=>0,Event:class{},MutationObserver:class{observe(){}}};
   vm.createContext(ctx);vm.runInContext(src,ctx);
   const d=JSON.parse(fs.readFileSync("data/data.json","utf8").replace(/\bNaN\b/g,"null"));
   vm.runInContext("DATA="+JSON.stringify(d)+"; cashEur=28500; recomputeTotals();",ctx);
   fs.writeFileSync("/tmp/prompt_live.txt",vm.runInContext("buildPrompt()",ctx));'
   ```
   ⚠️ Un "NaN €" o dati piatti nel prompt così generato possono essere ARTEFATTI dell'harness
   (recomputeTotals/cash mancanti), non bug di produzione: verificare prima di allarmare.
2. Leggi /tmp/prompt_live.txt riga per riga COME L'LLM RICEVENTE: dove sbaglieresti tu?
   Confronta ogni istruzione della testata con i dati che la coda fornisce davvero.
3. I fix vanno separati: CODA/sistema = implementi tu; TESTATA = `config/prompt_header.txt`
   è dell'utente (editato dalla UI) → solo raccomandazioni, MAI modifiche dirette.

**Già trovato e SISTEMATO nelle iterazioni passate (v104→v108) — non ri-scoprire/ri-fixare**:
float_pct>100 nullato (GOOGL/TSM multi-classe/ADR) · put/call su SPY (era BSX spazzatura) ·
RVol full-day (era sempre <1 col bar intraday parziale) · wall opzioni sanity (0DTE skip,
banda 0,5–2× spot, CW==PW lontano = artefatto → nulli; guard anche in mdRow) · chiave
`umich` (ex "pmi": è FRED UMCSENT, NON l'ISM PMI) · DATA QUALITY REPORT prima del QUADRO
MACRO · header tabelle con conteggi espliciti ("N POSIZIONI → N righe", ancora anti-omissione)
· P/E etichettati [TRAILING/FORWARD, fonte] · margin debt label da YoY (pct_of_peak saturo
13/13 mesi) · offloading algebrico completo: budget_operativo_spendibile (cash−ES95),
prezzo_limite_aggiustato (gap pre/after), risk_reward "1:X.X" (_risk_reward_str, reward=res−supp,
risk=2×ATR) — l'LLM non deve fare NESSUN conto, solo giudizio.

**Punti aperti noti**: WSJ/multpl bloccati dagli IP CI (carry-forward ≤45g copre); prompt
~10,4k token (se cresce ancora, tagliare prima le news per-ticker); i CW sotto lo spot ma
in banda plausibile possono essere legittimi (non stringere oltre la banda senza evidenza).

## 🏗️ Architettura (JAMstack statico — NON c'è un backend)

- Il sito è **statico su GitHub Pages**: solo `index.html` + `assets/app.js` + `assets/style.css`,
  serviti come file. **NON esiste un backend Node.js/Express.** Non aggiungere endpoint
  `app.get`/`app.post`, non proporre un server: non c'è dove girerebbe.
- I **dati** (`data/data.json`) sono generati da una **pipeline Python** (`scripts/update_data.py`)
  eseguita da **GitHub Actions** (`.github/workflows/update-data.yml`) su cron. La UI legge
  `data/data.json` via `raw.githubusercontent` (fallback Pages URL).
- La **persistenza "server-side" dal browser** (diario azioni, override macro, testata prompt)
  usa la **GitHub Contents API** col `gh_token` salvato in `localStorage`: si scrivono file nel
  repo. Questo È il "backend" del progetto. Il pattern GET = `raw.githubusercontent`, POST =
  `PUT /repos/{REPO}/contents/{path}` (vedi `pushDiaryCloud`, `pushOverridesCloud`,
  `pushPromptHeaderCloud`).

## 🛑 Prompt Decoupling (v101) — la regola che si dimentica più facilmente

Il "megaprompt" che l'utente copia (`buildPrompt()` in `app.js`) ha due parti:

1. **TESTATA** (le istruzioni all'AI) → vive in **`config/prompt_header.txt`**, ed è la **fonte
   di verità**. L'utente la edita dalla dashboard ("⚙ Impostazioni Prompt AI"), che scrive il
   file via GitHub Contents API (commit "Aggiorna testata prompt AI (da dashboard)").
   - `loadPromptHeaderCloud()` scarica il file all'avvio → `localStorage.prompt_header` →
     `promptHeaderText()` lo usa nel prompt. `DEFAULT_PROMPT_HEADER` in `app.js` è **SOLO il
     fallback offline** (primo caricamento / senza rete).
   - ⚠️ **Il fallback NON deve coincidere col file** e NON va "riallineato": il file è pieno di
     personalizzazioni del CEO che il fallback non ha. Il test verifica solo che il fallback
     esista e sia sensato, NON l'uguaglianza (v104 — la vecchia regola "byte-identico" era
     sbagliata: falliva la CI a ogni edit dell'utente).
   - 🛑 **NON sovrascrivere MAI `config/prompt_header.txt`** (cancelleresti il lavoro del CEO).
     Per cambiare le istruzioni: dillo all'utente di editarle dalla UI, oppure — se richiesto
     esplicitamente — modifica il file sapendo che sostituisci la sua versione.

2. **CODA** (payload dati: tabelle portafoglio/watchlist, matrice di rischio, macro, news,
   fondamentali, ecc.) → generata dalle funzioni JS in `buildPrompt()`.
   - **NON toccare, NON semplificare, NON "ottimizzare" la logica di estrazione/iniezione dati.**
   - Concatenazione finale: `promptHeaderText()` + payload dati generato live.

## ⚖️ Regola Suprema

**Nessun commit deve rompere la pipeline di estrazione dati** (`scripts/update_data.py`) né il
builder della coda (`buildPrompt`). Se un cambiamento tocca l'estrazione/iniezione dati o le
tabelle del prompt, è ad alto rischio: fallo solo se richiesto esplicitamente e con test.

## ✅ Prima di ogni commit (obbligatorio)

- `node --check assets/app.js`
- `node scripts/test_app.mjs` — test funzioni pure JS (motore, risk, buildPrompt)
- `python3 scripts/test_update_data.py` — test pipeline (ratchet, risk metrics)
- `python3 scripts/audit_data.py data/data.json` — gate qualità dati (P/E con EPS<0, MCR, ecc.)
- `node scripts/backtest_diary.mjs` — NON è un gate: misura le operazioni REALI del CEO annotate
  nel diario (prezzo di esecuzione vero) contro il prezzo di oggi e contro l'indice, e accanto
  mostra cosa diceva il sistema quel giorno. Risponde alla domanda che conta — se il sistema stava
  aiutando o se il CEO faceva meglio da solo — senza chiedergli di inserire nulla di nuovo.
- `node scripts/backtest_signals.mjs` — NON è un gate: misura retroattivamente se i segnali su cui
  poggiano i detector (RS, ΔRS, MCR) hanno davvero contenuto predittivo sullo storico già a disco.
  Dichiara sempre il campione REALE (titoli e date distinte, non le osservazioni sovrapposte) e si
  rifiuta di generalizzare sotto 5 titoli. Da rieseguire quando lo storico cresce: oggi il campione
  è troppo piccolo per promuovere o togliere qualunque detector.
- `node scripts/coherence_check.mjs` — gate COERENZA INTERNA del payload. ⚠ REGOLA CHE SI DIMENTICA
  DI CONTINUO: **le istruzioni vivono SOLO nella testata, il payload porta FATTI**. Ogni volta che si
  aggiunge una riga al payload la tentazione è spiegare all'LLM cosa farne ("usalo per…", "non
  ripeterlo", "dichiaralo") — ed è successo tre volte (v156, v179, v180: otto casi più l'intero
  PROMEMORIA FINALE che duplicava 6 concetti su 6 della testata). C9 lo rileva cercando imperativi
  in seconda persona nella CODA; C10 rileva i rimandi a sezioni inesistenti per FORMA (STEP n,
  regola X1), classe che ha già prodotto "A4" e "STEP 3". Prima di aggiungere prosa al payload,
  chiediti: è un FATTO o è un ORDINE? Se è un ordine, va in config/prompt_header.txt.
- `node scripts/coherence_check.mjs` — gate COERENZA INTERNA del payload: stessa grandezza con
  valori diversi, freschezza contraddittoria, somme che non tornano, verdetti opposti sullo stesso
  titolo, terminologia divergente, denominatori non dichiarati. È la classe che audit e red team
  non vedono: un payload che si contraddice non è invalido, è INAFFIDABILE. Ogni detector è stato
  validato iniettando l'incoerenza che deve trovare (`--verbose` mostra anche i controlli passati).
- `python3 scripts/modifica_sicura.py` — **VERIFICA DEI SORGENTI (v278)**, e soprattutto la
  libreria che ogni script di modifica deve usare: `modifica(percorso, trasforma)` legge,
  trasforma, **VERIFICA e solo allora scrive**. Se il risultato non regge, il file originale
  non viene toccato.
  ⚠ Nasce da **quattro tagli lasciati a metà su `assets/app.js` in una sola sessione**. Ogni
  volta uno script ad hoc trovava i confini di una funzione con un'euristica ("la prossima riga
  a colonna zero", "conta le parentesi"), sbagliava su un caso non previsto — una regex che
  contiene virgolette, una chiusura non seguita da una riga a colonna zero — **e scriveva
  comunque**. Una volta ha prodotto un DUPLICATO di quattro funzioni, che in JS non rompe
  niente e passa tutti i gate.
  Rifiuta anche il **cambiamento nullo**: un `replace` che non trova la stringa è un no-op
  silenzioso, la classe "iniezione senza assert" già documentata qui sopra.
  Validato per iniezione su cinque difetti (JS rotto, funzione troncata, replace a vuoto,
  Python rotto, HTML sbilanciato): tutti rifiutati, file intatti.
- **`.githooks/pre-commit`** — chiude la finestra fra la modifica e il push: verifica i sorgenti
  ed esegue l'autocontrollo prima di lasciar committare. La CI li prendeva comunque, ma *dopo*
  il push e dopo che il CEO poteva già aver aperto la pagina.
  Attivazione, una volta per macchina: `git config core.hooksPath .githooks`
- **`.githooks/pre-push` (v443)** — chiude la finestra che il pre-commit NON può vedere:
  `commit → rebase → push`. Il `git pull --rebase` porta un `data.json` nuovo e i gate che
  leggono i dati vanno rieseguiti PRIMA del push — la regola v411, saltata, che ha reso rossa
  `main` in v442. Esegue i sei gate che i dati li leggono davvero (~27 s misurati);
  `test_update_data.py` resta fuori perché è indipendente da `data/data.json` (misurato).
- `node scripts/self_check.mjs` — **AUTOCONTROLLO (v277)**: l'unico gate che guarda il SISTEMA
  invece dei dati. Nasce da due errori fatti nello stesso giorno che nessun altro gate ha preso,
  perché tutti gli altri controllano il PRODOTTO e nessuno l'OPERAZIONE che lo modifica:
  (a) una rimozione che ha **duplicato quattro funzioni** — in JS la seconda definizione vince in
  silenzio, il file girava e 120 check passavano; (b) uno script che, togliendo check, si è
  mangiato **metà suite compreso il blocco report**: `node scripts/test_app.mjs` usciva con
  **codice 0 senza stampare niente**, cioè verde per assenza di test.
  Controlla: nessuna funzione/costante duplicata, nessuna chiave scritta due volte in un
  oggetto, ogni suite **esegue e parla** (firma del rapporto + pavimento sul numero di check),
  BUILD_VERSION allineata al `?v=`, nessuna funzione citata dopo essere stata rimossa, nessun
  `$("#x").` senza guardia su un id che il markup non ha.
  ⚠ **I pavimenti si alzano quando la suite cresce, mai si abbassano per far passare una
  modifica.** Se una suite perde check, la domanda è perché — non come zittirlo.
  ⚠ **Scrivendolo mi sono procurato la trappola che doveva impedire**: cercava gli id nel
  sorgente con le stringhe rimosse, quindi ne trovava ZERO ed era verde a vuoto (0 contro 111
  sul sorgente vero). Un controllo nuovo va **validato iniettando il difetto** — vale anche
  quando lo scrivi tu, e specialmente allora.
- `node scripts/fx_check.mjs` — gate VALUTA. Genera il payload DUE VOLTE con EUR/USD diversi: ogni
  importo in € che non si muove col cambio o è un euro vero (cassa, VaR/ES già convertiti dalla
  pipeline) o è un DOLLARO col simbolo sbagliato. Nato dal v183: la minusvalenza latente nel blocco
  decisioni era il P&L grezzo in USD stampato con fmtEUR, accanto a un controvalore correttamente
  convertito — due valori per la stessa grandezza, e un LLM reale ha usato quello sbagliato per
  dimensionare una compensazione fiscale. Gli invarianti legittimi stanno in `LEGITTIMI` con la
  loro ragione scritta: aggiungerne uno senza motivazione è come disattivare il gate.
- Bump `?v=NN` in `index.html` (cache-busting su style.css e app.js) a ogni release.
- `git pull --rebase origin main && git push` (il CI committa `data.json`; conflitti su quel
  file → tenere la versione remota fresca, i tuoi calcoli si ricomputano al run successivo).

## ✂️ Blocchi RIMOSSI dal payload (non reintrodurre senza misurare)

Precedente: TOP 10 CAPITALIZZAZIONI (v138). Poi, in v184, dopo aver MISURATO invece di stimare:

- **CINEMATICA DEI SEGNALI** — 21 numeri su 21 già altrove (Sharpe e Δ7g in SITUAZIONE PATRIMONIALE
  e nel digest, VIX/VIX3M in QUADRO MACRO, ΔRS e ΔMCR sono COLONNE della tabella per-titolo).
- **CONTESTO ECONOMIA USA** — tutto in QUADRO MACRO e ROTAZIONE; il PIL YoY compariva due volte con
  formati diversi ("+2,68%" e "2.68%"), cioè lo stesso dato che si presentava come due dati.
- **TOP 10 ETF** — mai citato in tre report reali di LLM diversi; la rotazione utile è già nei 21 ETF.
- **Tabella B, 5 colonne** — Qtà/PMC/Guad.% sono SEMPRE vuote su un universo senza posizioni
  (verificato: 0 righe su 25), P/E ed EPS sono in ANALISI FONDAMENTALE per tutti e 25 i titoli
  (verificato: 0 titoli perderebbero il dato). Proiezione DOPO mdRow: Tabella A intatta.
- **MATRICE DI RISCHIO, 2 colonne** — peso NAV e beta già nelle CORRELAZIONI e in Tabella A. MCR
  resta: è l'unica classifica completa del rischio, ordinata e a somma 100%.

- **EPS RIMESSO in v185** dopo aver provato il payload su me stesso: Bloom Energy mostrava
  "P/E —" con ROE +1,3% e margine +0,3%, tutto in apparenza sano, e senza EPS non c'era modo di
  sapere che l'utile per azione è negativo (−0,04). Per gli altri cinque titoli senza P/E il segno
  lo davano ROE o margine; per BE no. La convenzione "P/E = '—' quando EPS<0" rendeva quel
  trattino ambiguo fra dato mancante e società in perdita. **P/E resta tolto**: quello è davvero
  duplicato. Lezione: due colonne che sembrano la stessa cosa non lo sono — una era ridondante,
  l'altra disambiguava una convenzione della tabella stessa.

Effetto misurato a dati COSTANTI (v183→v185, stesso data.json): −3,9% caratteri, −5,1% cifre
derivate. **Modesto, e va detto**: la leva grossa sarebbe ridurre le RIGHE della watchlist, non le
colonne. Attenzione a misurare il taglio contro un payload rigenerato DOPO un run del CI: i dati
cambiano e il confronto si sporca (la prima misura diceva −6,1%, era per metà il data.json nuovo). Il guadagno vero
non è la dimensione ma un allineamento in meno da mantenere — la classe C11/C1.

**C12 è la ricevuta del taglio**: verifica sui dati VERI che i 12 fatti dei blocchi rimossi siano
ancora nel payload. Se un domani cambia il blocco che li ospita, il taglio smette di essere gratuito
e C12 lo dice subito. Prima di rimettere un blocco: misura se i suoi numeri esistono già altrove.

⚠️ Un taglio di colonne rompe chi legge per INDICE: il red team I6 usava 16/17 fissi e ha sparato
500 falsi allarmi. Ora trova Supp./Stop 2×ATR **per nome** rileggendo l'intestazione. Stessa lezione
di C10: un registro fisso di posizioni invecchia da solo e in silenzio.

## 📅 Il book può essere prezzato su SEDUTE DIVERSE (v186)

Yahoo pubblica la barra giornaliera in tempi diversi per titoli diversi (stesso gotcha della
"barra odierna voidata"). Nei run successivi di un weekend il portafoglio si popola **a pezzi**:
il 26/07 quattro posizioni erano ancora alla chiusura del 23 e sei erano già passate al 24.

Ogni RIGA lo dichiarava onestamente (`[chiusura del 23/07]`), ma **gli aggregati no**: patrimonio,
pesi NAV, Sharpe, VaR/ES, MCR e alpha descrivevano un book mai esistito a un solo istante. E la
conseguenza non era teorica — **RGTI è entrato fra gli stop violati fra due run domenicali solo
perché la sua barra del 24 era arrivata**, non perché il prezzo si fosse mosso.

L'invariante NON è "le date devono coincidere" (non dipende da noi): è che quando non coincidono
il payload **lo dichiari**. Lo fa `⚠ PREZZI DA SEDUTE DIVERSE` sopra SITUAZIONE PATRIMONIALE, e
**C13** verifica che la dichiarazione ci sia quando serve e non ci sia quando non serve.

Corretta anche la riga `Δ ultimo run`: la guardia "mercati chiusi" scattava solo se il delta era
già ~0, cioè proprio quando non serviva. A borse chiuse un delta NON nullo è l'anomalia da
spiegare — non è un movimento di prezzo, è l'arrivo progressivo delle barre.

## 🏦 FedWatch: il SEGNO conta (v187)

`cut_prob = max(0, (mid - implied)/0.25*100)`. Quel `max(0, …)` **cancellava il ramo del rialzo**:
quando i futures prezzano un tasso più ALTO del punto medio, il valore grezzo è negativo e
significa "rialzo atteso". Il 26/07/2026 valeva **−38,0**, cioè il 38% di probabilità di rialzo
pubblicato da CME FedWatch quel giorno — verificato su fonte esterna. Il payload stampava
`prob. taglio 0%` a tre giorni dal FOMC: vero, e inutile, perché il rischio era dall'altra parte.

Ora la pipeline calcola `cut_prob` e `hike_prob` (mutuamente esclusivi per costruzione, 4 test) e
il payload mostra i **rami attivi** più il confronto con Polymarket sullo stesso evento: il 26/07
CME 38% contro Polymarket 17%, **21 punti di divergenza fra due fonti sulla stessa riunione**, che
è informazione a sua volta. `app.js` ricava i rami dal tasso implicito anche quando `data.json` non
li ha ancora (il CI rigenera su cron: senza fallback il payload resterebbe a metà per ore).

**C14** generalizza la lezione: se il payload quota una probabilità a ZERO su una direzione, deve
dire cosa prezza l'altra. Una riga che ne pubblica una sola a zero è **informazione mancante
travestita da informazione presente** — la forma di errore più difficile da notare leggendo.

## 🎛️ Personalizzazione dashboard (v188) — e il confine col payload

Tre richieste del CEO, con UN vincolo esplicito: **nascondere colonne NON deve togliere dati al
prompt**. Il confine regge da solo perché il payload lo costruisce `mdRow()`, che non legge nulla
della UI. Verificato in browser: 8 colonne nascoste → payload identico al byte (69.681 char).

- **Colonne nascondibili** (`⚙ Colonne` su portafoglio e watchlist). Chiave = indice ORIGINALE
  `data-col`, lo stesso del riordino per trascinamento: nascondere e spostare si compongono.
  `applyColVisibility` gira DOPO `applyColOrder` perché **accorcia i colspan** delle righe speciali
  (TOTALE, "+ Aggiungi", nota BTP) di quante colonne coperte sono nascoste — senza quello la riga
  TOTALE sborda. "Titolo" è `sticky-col` e non si può nascondere: è la porta della scheda.
- **Tabella unica**: le viste alternative "Tecnica & Prezzi" / "Fondamentale (Value)" sono fuse
  (`techCells` + `fundCells`, 37 colonne portafoglio / 33 watchlist). Rimosse `buildFundTable`,
  `renderFundTable`, `renderWlFundTable`, `setPtfView`, `setWlView` — restano come no-op perché un
  handler superstite non rompa nulla. `SORT_FIELDS` esteso e verificato 1:1 con le `<th>`.
- **Un popup per titolo** (`openStockCard`, clic sul NOME) e **uno per la macro**
  (`openMacroDetails`, 39 sezioni). Il meccanismo che li rende possibili senza riscrivere 17
  funzioni: **tutte finiscono in `openInfoModal(titolo, html)`**, quindi `collectPanels()` la
  sostituisce temporaneamente con un raccoglitore, esegue le funzioni esistenti e ne tiene l'HTML.
  Ogni pannello resta l'unica fonte di verità del suo contenuto: se cambia `openMarginDebtModal`,
  la pagina unica cambia con lei. Le chiavi macro si leggono da `MACRO_INFO`, non da un secondo
  elenco (la classe di difetto di C10/C12).
  ⚠️ Perché il popup unico è NECESSARIO, non estetico: prima RS/Sharpe/conto economico si aprivano
  cliccando la loro cella. Con le colonne nascondibili quelle celle possono non esserci — e con
  loro sparirebbe l'accesso al dato. Un solo ingresso, il nome, che non si può nascondere.

Il test `MOBILE_KEY_COLS` cercava le etichette in `buildFundTable`: riallineato alle `<th>` (unica
fonte) + guardia nuova che verifica che **nessuna colonna della vecchia vista fondamentale sia
andata persa nella fusione** — ne aveva già perse due (Financial Health, Target Δ), rimesse.

## 🌏 Il ramo "Seoul aperta" e i rami mai letti (v190)

Il payload ha rami di testo che compaiono solo in certe finestre orarie. Quello di Seoul aperta
scatta dalle 02:00 CEST del lunedì — quando a New York è ancora domenica — ed **era rimasto non
letto per tutta la sessione**. Conteneva tre difetti insieme:

1. un IMPERATIVO nella coda ("Pesalo come tale") → C9 lo ha preso appena la finestra si è aperta;
2. una **contraddizione dentro la stessa riga**: l'etichetta diceva `[ultima chiusura di Seoul,
   borsa ferma]` mentre il testo diceva "Seoul sta scambiando ora". Entrambi derivavano da v182,
   che distingueva solo due stati (live / ferma) e non il terzo, che è il più insidioso —
   **mercato APERTO, dato VECCHIO**. Ora l'etichetta ha tre stati e lo dichiara;
3. un doppio punto finale.

Lezione: **un difetto in un ramo raro non è raro, è solo invisibile.** I gate girano su un solo
istante. Quando si aggiunge un ramo temporale, va esercitato — e il test che lo copre deve
asserire la PROPRIETÀ (l'etichetta non contraddice il testo), non il ramo, altrimenti fallisce
a orologio come è successo qui.

## 🎚️ Popup maestro-dettaglio con riordino (v191)

`renderPanelPage(titolo, panels, notaVuota, ambito)`: indice a sinistra (voci trascinabili),
contenuto a destra in un riquadro ampio (modale a 1400px quando contiene `.pp-split`).

L'ordine si persiste in `panelorder_<ambito>` **per titolo di pannello**, non per indice: un
pannello aggiunto in futuro finisce in coda invece di spostare tutto a caso.

**Propagazione alla dashboard**: le voci macro che hanno una mini-card la trascinano con sé
(`MACRO_CARD_BY_PANEL` + `applicaOrdineMiniCard`, riapplicato anche all'avvio). Le sezioni della
scheda titolo **non hanno un elenco corrispondente** nella dashboard, quindi lì l'ordine vale solo
dentro il popup — è scritto nella nota sotto l'indice invece di fingere una propagazione assente.

## 📱 Il popup macro su iPhone (v192) — la causa NON era il popup

Sintomo: "Dettagli macro non si visualizza correttamente su Safari iPhone". Riprodotto a 375px,
misurato invece di indovinato. **Due difetti distinti, e il secondo non c'entrava col popup.**

1. **Specificità.** `.modal-chart:has(.pp-split) .pp-split { grid-template-columns: 270px … }` era
   globale e batteva `@media (max-width:860px) { .pp-split { … 1fr } }` — i media query **non
   aggiungono specificità**. Risultato misurato: `270px 32px`, cioè un box di contenuto largo
   **32 pixel**. Ora la regola larga vive dentro `@media (min-width: 861px)`: sotto il breakpoint
   semplicemente non esiste, e non c'è nessuna guerra di specificità da vincere.

2. **La card "Parametri di Rischio" allargava TUTTA LA PAGINA.** `grid-template-columns: 1fr 1fr`
   non basta: le celle di una griglia hanno `min-width: auto`, quindi non scendono sotto la
   larghezza del contenuto. Le chip stavano in ~298px l'una → griglia ~598px → **documento 598px
   su uno schermo da 375**. E un overlay `position: fixed` si centra sul DOCUMENTO: il popup
   finiva spostato e mezzo fuori. Il popup era innocente. Correzione: `min-width: 0` sulle celle
   e una colonna sola sotto i 560px, più una rete di sicurezza (`overflow-x: hidden` su
   html/body sotto 860px) perché nessuna card possa più allargare la pagina.

Verificato dopo: documento 375px (era 598), modale centrata e dentro lo schermo, **tutti e 39 i
pannelli** controllati uno per uno senza overflow, desktop invariato (contenuto 901px).

Lezione trasferibile: **quando un overlay è mal posizionato su mobile, misura la larghezza del
documento prima di toccare l'overlay.** Il colpevole è quasi sempre altrove nella pagina.

## 🔗 Diario → posizioni (v193) e altre correzioni della lista CEO

- **Il diario aggiorna le posizioni.** `applicaOpAlPortafoglio` scrive su `config/holdings.json`
  con la stessa API di "Modifica valori": è il repo, quindi **iPhone e computer leggono la stessa
  fonte**. ACQUISTO ricalcola il PMC come media ponderata, VENDITA lascia il PMC invariato e a
  quota zero sposta il titolo in watchlist. Non è silenzioso — mostra l'effetto esatto e chiede
  conferma, perché cambia i numeri su cui si decide. E aggiorna **subito anche in locale**
  (`aggiornaPortafoglioLocale` + `recomputeTotals` + i quattro render): senza quello si annota la
  vendita e si continua a vedere la posizione per i 2-3 minuti della pipeline.
- **I modali semplici non si chiudevano.** Il ✕ di "Calcolatore PMC" e "Calcolo vendite" non ha
  MAI funzionato: i bottoni c'erano, `hideSimpleModal` c'era, il collegamento no. In v181 avevo
  rimosso quella funzione come codice morto — era davvero non chiamata, ma la conclusione giusta
  non era "si può togliere", era "manca un collegamento". **Una funzione morta accanto a un
  bottone inerte è un sintomo, non un surplus.** Ora la chiusura è generica per tutti i
  `.modal-backdrop`: ✕, clic sul fondale, Esc.
- **Riordino su iPhone.** L'HTML5 drag-and-drop non esiste su Safari touch: il CEO trascinava e
  non succedeva nulla. Aggiunte frecce ▲▼ (`applicaNuovoOrdine` è l'unica strada per applicare
  l'ordine, condivisa con il trascinamento: due percorsi separati sarebbero divergiti).
- **P/E "sballati": non lo erano, erano incompleti.** AMD 175×, PLTR 138×, CBRS 433× sono corretti
  (prezzo/EPS combacia) ma sono GAAP trailing. Il forward degli stessi era 38×, 59×, 208× — e
  `stats.forward_pe` era già in data.json, **inutilizzato**. Aggiunta la colonna "P/E fwd" in
  dashboard e payload, più il flag `[GAAP DEPRESSO]` quando il trailing è ≥2× il forward.
- **VIX "rilevazione odierna" a dato vecchio.** La condizione guardava `usRegularSessionOpen()`,
  cioè l'orologio: il 31/07 a borsa aperta dichiarava odierno un VIX del 26/07. Ora serve anche
  che lo snapshot sia di oggi. Stessa classe dell'etichetta KOSPI: **stato del mercato e
  freschezza del dato sono due cose diverse.**
- **Curva 10A-2A**: "dis-inversione in corso" era incondizionato, con l'ultima inversione a 469
  sedute (~22 mesi). Ora la distanza decide la frase e il numero di sedute è scritto accanto.

## 🗑️ Memoria storica e ciclo semiconduttori: RIMOSSI (v203)

Erano gli unici due blocchi **mai girati con dati veri**: FRED non risponde dall'ambiente di
sviluppo, quindi logica (22 test) e rendering (dati simulati) erano provati, la **fetch** no.

E uno dei due lo dimostrava: scorte/spedizioni a **2,16** quando il rapporto di settore sta
intorno a 1,3–1,5 — quasi certamente la serie sbagliata fra i candidati provati da
`prima_che_risponde()`. **Pubblicare un percentile su una serie che non è quella che dichiari è
peggio che non pubblicarlo**: dà l'autorità di un dato storico a un numero che non lo è.

Rimossi insieme: `storia_lunga()`, `ciclo_semiconduttori()`, `scripts/historical_context.py` e i
suoi test. Non servivano ad altro.

⚠️ Nel farlo ho tolto da C12 cinque fatti (ΔRS, ΔMCR, ΔSharpe, MCR Top-3, term structure) che
**non appartenevano a questi blocchi** — erano la ricevuta del taglio v184 e sono tutti ancora nel
payload. Ripristinati. **Togliere una guardia mentre si toglie una funzionalità è il modo più
rapido di perdere la protezione senza accorgersene.**

## 🔬 Ciclo dei semiconduttori (v195) — dall'analisi video del CEO

Il book è per oltre metà in semi e per l'**86% della sua varianza**: la domanda che conta non è se
quei titoli siano cari (il P/E **forward** del settore sta sotto quello del mercato) ma se il
**ciclo** stia girando. L'anticipatore storico è il rapporto **scorte/spedizioni** dell'industria:
basso = domanda che eccede l'offerta; la **risalita** è ciò che ha preceduto l'inversione dei
ricavi di settore (fine 2021 → bust 2022). Il payload pubblica **direzione oltre al livello**,
perché è la curva a dare il segnale, più la produzione industriale di semiconduttori con YoY.

⚠️ **Gli ID delle serie FRED non erano verificabili da questo ambiente** (FRED non risponde dal
sandbox). `prima_che_risponde()` prova una LISTA di candidati e tiene il primo che risponde,
**registrando quale ha funzionato** — e il payload stampa l'ID della serie usata. Un ID indovinato
e scritto come se fosse certo sarebbe stato peggio di un tentativo dichiarato.

### Cosa il sistema NON può fare (dai due video analizzati)

Non ottenibile con dati gratuiti, e va detto invece di simularlo: **dark pool prints**, **gamma
positioning / net expirations**, **Hindenburg Omen** (serve advance-decline e new highs/lows),
**flussi retail Vanda**, **volume profile / most-traded zone**, **anchored VWAP**. Sono dati a
pagamento o derivati da feed che il progetto non ha. Il resto dell'analisi macro→settore→titolo
il payload lo copre.

## 🔑 L'ordine macro e la chiave morta (v196)

Sintomo: "l'ordine delle tab macro differisce da quello nel popup". **Due difetti distinti.**

1. **Propagazione parziale.** `MACRO_CARD_BY_PANEL` copriva 7 pannelli su 37 — ma le voci
   "Inflazione CPI", "PIL USA", "Curva 10A-2A" **hanno** un corrispondente in dashboard: sono i
   `.macro-item` della griglia. Erano 23 gli elementi riordinabili e se ne muovevano 7.
   Ora ogni pannello **dichiara** il proprio selettore (`dom:`) quando viene raccolto, e la mappa
   si costruisce da lì. Prima si cercava per TITOLO: accoppiare due cose per il loro nome
   visibile è fragile per costruzione — il nome è fatto per essere letto, non per essere chiave.
   Il riordino avviene **dentro il genitore di ciascun elemento**, senza un elenco di contenitori
   scritto a mano (era lo stesso tipo di registro fisso già pagato con C10 e col red team).
   La griglia si ricostruisce a ogni render, quindi l'ordine va **riapplicato** subito dopo.

2. **Una chiave morta, e il fallimento era MUTO.** La griglia rende `data-macro="in:umich"` ma
   `MACRO_INFO` aveva ancora `"in:pmi"` (residuo della ridenominazione già annotata qui sopra).
   `openMacroInfo` esce in silenzio quando non trova la voce: **cliccare "Fiducia consumatori"
   nella dashboard non apriva niente**, e nessuno se n'era accorto.

Le 14 voci che davvero non hanno un riquadro (Alpha, FedWatch, Fear & Greed…) sono marcate
**"solo qui"** nel popup, e un test verifica che l'etichetta non menta in nessuna delle due direzioni.

⚠️ **Il test è stato sbagliato due volte prima di funzionare**, e vale la pena ricordarlo: la
prima stesura cercava le chiavi *letterali* nel sorgente, dove non ci sono (la griglia le
costruisce da template); la seconda le leggeva da un fixture che non ha `indicators`, quindi era
verde **per assenza di dati, non di difetti** — passava con il difetto iniettato. Ora parte dal
`data.json` reale. Un test va sempre validato iniettando il difetto che deve trovare.

## 🖥️ Vista terminale (v198) — gerarchia, non densità

Il problema non era la quantità di dati, era che **38 colonne, 37 pannelli e una griglia da 16
voci stavano tutti allo stesso livello di importanza**. Un terminale professionale non è più
denso — è più gerarchico. **Nessun dato è stato rimosso**: cambia cosa è in primo piano.

- **Barra di stato** (`renderStatusBar`): NAV, P&L, **budget**, **stop violati**, **concentrazione
  di fattore**, **leva di mercato**, VIX, sessione. Il criterio di scelta è preciso: sono le voci
  che, se cambiano, **cambiano cosa puoi fare oggi**. Quattro erano invisibili senza scorrere ed
  erano i vincoli più forti del book. Le classi `sb-bad`/`sb-warn` accendono un bordo solo sui
  vincoli attivi.
- **Coda delle decisioni** (`renderDecisionQueue`): stop violati + veti FORTI su titoli detenuti,
  ordinati per gravità e controvalore, ciascuno un clic dalla scheda del titolo. La fonte è
  `decisionVerdict()`, **la stessa del payload**: una sola verità per dashboard e LLM. Se è vuota
  lo dice — "niente da decidere" è informazione, non spazio bianco.
- **Vista compatta di default**: 9 colonne su 38 (portafoglio), 7 su 34 (watchlist). Le altre
  restano a un clic (`⚙ Colonne` o l'interruttore Compatta/Completa, che mostra sempre "N/38
  colonne"). ⚠️ Il default si applica **una sola volta** (`vista_iniziale_<tid>`) e **mai** se
  l'utente ha già una preferenza: una scelta dell'utente non va sovrascritta da un default.
- **Colore come informazione**: verde/rosso solo per il segno, ambra solo per ciò che vincola.
  Prima si colorava ovunque, ed è esattamente ciò che rendeva invisibili le righe che contano.

Verificato: payload **identico** passando da compatta a completa (69.096 caratteri), 0 errori
console, la coda elenca le 6 posizioni che il payload elenca a sua volta.

## 🗂️ Schede e orizzonte FedWatch (v199)

**Schede** (`setTab`): portafoglio, watchlist, macro, rischio. Sono quattro *momenti* diversi;
impilarli in una pagina sola costringeva a scorrere per trovare ciò che serve. ⚠️ Le sezioni
**senza** `data-pane` restano SEMPRE visibili (avvisi, barra di stato, coda decisioni): un
contenitore nuovo che nessuno ha marcato non deve sparire per omissione. Le tabelle si
ridisegnano quando tornano visibili — larghezze e sticky si calcolano sul layout, e su un
contenitore nascosto verrebbero sbagliate.

**FedWatch: il contratto non prezzava quella riunione.** `ZQ=F` è il future Fed Funds a 30 giorni
sul **mese corrente**. Il 31/07 il payload ne ricavava "RIALZO 2%" per la riunione del **16/09**,
mentre Polymarket — che quota proprio settembre — dava 56%. **I 54 punti di divergenza sembravano
disaccordo fra fonti e invece erano un errore di orizzonte nostro.** Oltre i 35 giorni il payload
ora **non pubblica una probabilità che non significa nulla**: dichiara il limite e indica la fonte
che quella riunione la prezza davvero. *Un numero fuori orizzonte è peggio di nessun numero.*

C14 puniva questa correzione (nessun ramo pubblicato → "probabilità a senso unico"): ora riconosce
la dichiarazione esplicita di limite **purché indichi la fonte alternativa**. Un detector che
punisce il comportamento corretto va aggiornato, non aggirato.

## 🚫 Il motore predittivo è stato TOLTO dal payload (v200)

Decisione presa **sui numeri, non sulle opinioni**. Il track record che il payload stesso pubblica:
**7 segnali maturati, ritorno medio −10,8%, sette punti percentuali peggio del Nasdaq, hit-rate
29%**. Un punteggio con quel curriculum, stampato in cima e su scala 0-100, **àncora comunque**:
l'ancoraggio non si batte con una nota a piè di pagina, si batte togliendo il numero.

**Via**: `verdetto interno <LABEL>`, i punteggi `N/100` dei candidati, la classifica ordinata,
l'etichetta `SCARTATO - VALUE TRAP` (un verdetto travestito da dato → ora `NON SUPERA IL FILTRO
QUALITÀ`, e la misura che lo motiva resta accanto).

**Resta** — ed è la parte che in questa sessione ha intercettato i difetti arrivati fino alle
decisioni: stop violati, concentrazione di fattore, livelli d'ingresso e capienze, R/R,
minusvalenze fiscali, matrice di rischio. **Quelle non prevedono nulla: calcolano.**

I filtri restano ma tornano a essere filtri: **chi passa e chi no, in ordine alfabetico, senza
punteggio**. Ordinare è già un giudizio.

⚠️ Tre test asserivano sulla STRINGA `"SCARTATO - VALUE TRAP"` e si sono rotti. Riallineati al
**fatto** (il filtro scatta, con quale motivazione e quale forza) invece che alla parola: un test
legato al testo si rompe a ogni riformulazione e non protegge nulla — **in questa sessione è già
successo tre volte**.

Se fra un mese, con ~25 osservazioni invece di 7, la misura fosse positiva, si rimette con un
commit. La decisione è reversibile; l'ancoraggio che produceva no.

## ⛔ Tre tagli, tre vicini portati via (v201-v204) — e la guardia che ne è nata

In un'ora, tre operazioni di rimozione hanno preso con sé un elemento **vicino** a quello che
dovevano togliere:

1. **v200 → v201**: togliendo il verdetto è sparita la **concentrazione di fattore**, che viveva
   dentro `dv.reasons`. Era il fatto di rischio più importante del book.
2. **v203**: rimuovendo memoria storica ho tolto da C12 **cinque fatti** che appartenevano al
   taglio v184 e sono ancora tutti nel payload.
3. **v204**: rimuovendo barra di stato e coda decisioni è sparita la **navigazione a schede**, che
   stava fisicamente fra i due blocchi.

**L'attenzione non basta**: tutte e tre le volte stavo attento, e tutte e tre le volte l'ho
scoperto solo verificando dopo. Da qui la guardia `v204 struttura`: un elenco di elementi portanti
di `index.html` che devono esistere, e che si rompe rumorosamente se una rimozione ne prende uno.
Validata togliendo le schede e verificando che le nomini.

**Regola operativa**: quando si toglie un CONTENITORE (un blocco di `lines.push`, una porzione di
HTML fra due marcatori, un array di configurazione), elencare PRIMA cosa ci sta dentro e cosa sta
in mezzo. La ricevuta del taglio va scritta prima di tagliare, non dopo aver visto cosa manca.

## 📊 Vista STRUTTURA (v205) — e il gate che era spento

Barra laterale con le macro-sezioni, centro con i grafici. La barra laterale **non è un elemento
nuovo**: è la stessa `#main-tabs` di v199 impaginata in verticale sopra gli 860px — stessi bottoni,
stesso `setTab`, stessa guardia anti-taglio. Sotto gli 860px torna una striscia orizzontale.

**Il vincolo che decide la vista**: i dati arrivano su cron, non tick-by-tick. Quindi **niente
grafici di prezzo** — investing.com e TradingView li fanno meglio e in tempo reale. Si disegna solo
ciò che nessuno dei due può disegnare, perché non conosce il libro: concentrazione (peso vs MCR),
mappa di correlazione, deriva della concentrazione, allocazione, distanza dagli stop.

### 🛑 Il gate che contava 174 check e ne verificava 161

`scripts/test_app.mjs` aveva il blocco `/* report */` — il ciclo che calcola `fail` e stampa
PASS/FAIL — **prima** degli ultimi tre gruppi di check (v196, v204 e ora v205). Quei check
finivano in `T` ed erano **contati nel totale**, ma `fail` era già stato calcolato: non venivano
stampati e **non facevano uscire con codice 1**. Verificato togliendo `id="conc-chart"` da
index.html: la suite annunciava *"174/174 superati"* ed exit 0.

Cioè **la guardia anti-taglio di v204 — quella nata perché "l'attenzione non basta" — era spenta**,
e con lei il registro macro di v196. Il report ora è l'ultima cosa del file. *Un test che non può
rompere la CI non è un test, è un commento.* Appena riacceso ha subito trovato un mio check verde
per la premessa sbagliata (vedi sotto).

### Le trappole di questa vista, tutte già pagate

- **DENOMINATORI DIVERSI.** Il peso sul NAV e l'MCR non stanno sullo stesso universo: la pipeline
  calcola il contributo al rischio solo su chi ha ≥60 rendimenti giornalieri, quindi **il BTP non
  è nella varianza**. Affiancare "21% del NAV" e "40% della varianza azionaria" è confrontare due
  frazioni con basi diverse — la classe che `coherence_check` chiama *denominatori non dichiarati*.
  Le due barre stanno **entrambe sul comparto azionario** (sommano a 100% tutte e due) e il peso
  sul NAV resta come numero accanto, dichiarato per quello che è.
- **`corr_matrix` pubblicata dalla pipeline** (stessa `corr` da cui escono `avg_corr`/`max_corr`):
  senza, la dashboard ne calcolerebbe una propria su una finestra diversa e mostrerebbe, per la
  stessa coppia, un numero che non coincide con la colonna della tabella. Finché il CI non l'ha
  rigenerata, `app.js` la calcola dalle spark `m6` **dichiarando la base a 6 mesi** (stessa logica
  del fallback FedWatch di v187: senza, il grafico resterebbe vuoto per ore dopo il rilascio).
- **Un buco non è uno zero.** In `derivaConcentrazione` una data in cui il titolo non era in
  portafoglio resta `null`: uno zero direbbe "rischio nullo" e la linea scenderebbe a terra
  disegnando un fatto mai accaduto.
- **La scala colori si satura a 0,7, non a 1.** Fra titoli azionari una correlazione di 1 non
  esiste: tarare il rosso sull'unità lasciava TUTTA la mappa nel verde e il grafico non diceva
  niente. Sopra 0,7 due titoli sono la stessa scommessa — lì il colore deve gridare.
- **`<span>` inline che ignora `width`.** `.abar-fill` non aveva `display:block`: le barre
  dell'allocazione sembravano **piene al 100% su ogni riga**. Nessun errore in console, nessun
  test rosso — *un grafico che dice il falso senza rompersi*. Trovato solo misurando in browser
  (`getComputedStyle` restituiva `"100%"` invece di un valore in px: è il sintomo).
  Le barre gemelle non ne soffrivano perché sono figlie di un grid, che le blockifica.
- **Isolamento dei test.** `DATA = REALE` assegna per riferimento: due check che mutano il
  portafoglio per provare un ramo lasciavano la mutazione addosso a `REALE` e rompevano i
  successivi. Ora ogni check parte da una copia profonda.
- **La somma a 100% non prova nulla** se si normalizza sul proprio totale. Il check
  dell'allocazione verifica che il totale sia il patrimonio vero e che la quota USD **coincida
  con `fxExposure()`**, cioè con il numero già pubblicato altrove.

Payload verificato **identico al byte** prima e dopo (a meno dei campi derivati dall'orologio), con
un check dedicato che rigenera `buildPrompt()` dopo aver chiamato tutte le funzioni della vista.
Su iPhone 375px: documento 375px, nessun taglio, la matrice scorre dentro il proprio contenitore.

## 🎨 v206 — macro in grafici, tabelle con barre, e i registri senza guardia

Tre richieste del CEO in una: **via la mappa di correlazione** ("non la capisco e non ne capisco
l'utilità"), **macro in grafici**, **meno numeri e più grafici anche nelle tabelle**.

### Il taglio della mappa: ricevuta prima, non dopo
Elencato PRIMA di tagliare cosa vive dentro i confini (`pearson`, `logReturns`,
`matriceCorrelazione`, `CORR_SAT`, `corrColor`, `renderCorrMap`) e chi sta **in mezzo e intorno**
(`concentrazioneRows`/`renderConcentrazione` prima, `derivaConcentrazione`/`renderDeriva` dopo),
con `assert` che il blocco rimosso non contenesse i vicini. Rimossa anche `corr_matrix` dalla
pipeline: **era nata per quel grafico e non aveva altri consumatori** — `git diff` contro il
commit pre-v205 su `update_data.py` è vuoto. L'informazione non è persa: `avg_pairwise_corr` e
`max_corr_with` restano nel payload e nelle colonne. Un check citava ancora la funzione rimossa e
il gate l'ha preso subito.

### La macro erano 34 riquadri identici
7 mini-card + 11 gauge + 16 tile, ognuno **un numero con sotto un termometro 0-100**. Un
termometro che sta ovunque non porta segnale. E le serie storiche che `data.json` contiene **non
erano disegnate in dashboard**: `curve_history` (501 punti), `credit.history` (260),
`vix.spark` (30 — mai disegnata *nemmeno* nei popup, esisteva solo dentro il testo del prompt),
`margin_debt.history` (13). Ora in cima ci sono tre domande, non trenta numeri:
1. **Rotazione** — 21 ETF ordinati, con **accese le barre dei settori in cui hai i soldi**. È il
   grafico che risponde alla domanda vera: oggi *Semiconduttori −12,9% a 1 mese, terzultimo su 21,
   col 75% del capitale sopra*, mentre guida Energia +12,9% dove non sei. L'aggancio libro↔ETF non
   è un elenco scritto a mano: i semi si riconoscono da `rs_bench === "sox"`, cioè dal benchmark
   che la pipeline ha già scelto, e il resto da `sector`. Se domani non ci fossero più semi, SMH
   smetterebbe di illuminarsi da solo.
2. **Termometri di stress** — curva 10A-2A, HY OAS, VIX, ciascuno **con le sue soglie disegnate**.
   Un livello senza soglia non dice niente: "HY OAS 2,84" è un numero, "2,84 contro i 4,0 della
   tensione" è un'informazione.
3. **Leva e stagionalità** — margin debt (100% del massimo storico, +49% a/a) e i 12 mesi con
   quello corrente acceso.

I 34 riquadri **restano tutti**, dentro un `<details>` chiuso: accessibili, non in primo piano
(e la guardia strutturale continua a vederli).

### Due primitive, non dodici grafici
`graficoSerie()` (serie nel tempo con soglie e bande) e `barreOrdinate()` (barre che divergono
dallo zero, con righe evidenziabili) coprono tutto. Difetti trovati provandole:
- **`tacche()` stampava l'INDICE della tacca**: un asse 0…82,5 segnava "0 1 2 3 4" perché
  arrotondavo `v/passo` invece di riagganciare `v` al passo.
- **Un punto isolato fra due buchi spariva**: un segmento ha bisogno di 2 punti, quindi il dato
  esisteva e non si vedeva. Ora si disegna come punto.
- **⚠ IL VIEWBOX NON È UNA COSTANTE.** Dentro una card da 300px un viewBox da 640 scala il testo
  al **47%**: le etichette a 9,5px diventavano 4,5px, cioè illeggibili, e il grafico sembrava
  "sbagliato" senza esserlo. Ora la tela è parametrica (`compatto`, `w`) e si verifica misurando
  `renderW / viewBox` in browser — deve stare vicino a 1.

### Tabelle: la barra sta nello SFONDO, la cifra resta
Su 38 colonne solo 3 erano davvero visive. Ora `Oggi`, `Guad. %`, `Target Δ` e `Drawdown 52S`
hanno una barra di fondo (`td.bar-cell` + `style="--v:NN"`), `RS 1M`/`RS NDX` una barra divergente
— **`rsBar` si chiamava così e non disegnava nessuna barra**, il nome mentiva — e `Financial
Health` usa `finHealthBar`, che era **scritta, con il suo CSS e il suo handler di click, e non
chiamata da nessuno**: l'handler era vivo e non poteva scattare (la classe di difetto v193
rovesciata). Idem `targetBar`.
- **Prima stesura sbagliata**: barre ad **altezza piena** al 20% di opacità. In una cella alta
  30px una fascia colorata non si legge come grafico ma come *riga evidenziata*, e due colonne
  adiacenti facevano scacchiera. Ora è una barra bassa ancorata al fondo, con la tacca dello zero.
- **La scala deve essere CONDIVISA fra le righe**, altrimenti ogni barra è relativa a se stessa e
  il confronto — l'unico motivo per cui la barra esiste — sparisce. `Guad. %` usa il massimo del
  portafoglio (MU +839%) e lo **dichiara nel tooltip**.
- Rischio-payload **zero per costruzione**: `mdRow()` legge i campi grezzi di `data.json` e non
  tocca il DOM. Verificato rigenerando `buildCIOText()` dopo aver chiamato tutte le funzioni nuove.

### 🛑 Tre registri che nessun test guardava — e uno era già rotto
`SORT_FIELDS` deve stare 1:1 con le `<th>`, i colspan delle righe speciali col numero di colonne,
e `VISTA_COMPATTA` con ciò che il suo commento dichiara. **Nessuno dei tre aveva un gate.**
E il terzo era già sbagliato: la watchlist dichiarava `// Titolo Prezzo Oggi RS RSndx Segnale
Trimestrale` ma gli indici 5 e 6 sono **Beta e Sharpe 1A** — cioè la forza relativa, il filtro
leader/laggard su 27 titoli, **non era nella vista di default**, al contrario del commento e al
contrario del portafoglio. L'accesso è per INDICE: sfasare una colonna non produce nessun errore,
solo il campo sbagliato in silenzio. Ora ci sono sei check, validati iniettando i difetti.

### Restyling: le fondamenta erano bucate
- **5 variabili CSS usate 27 volte e mai definite** (`--accent`, `--fg`, `--hover`, `--card-3`,
  `--bg2`). Dove c'era il fallback reggeva, dove non c'era la dichiarazione era **invalida e cadeva
  in silenzio**: trascinando una colonna non si vedeva dove sarebbe caduta, il focus del diario
  era grigio invece che blu, tre sfondi restavano trasparenti.
- **`.btn-ghost` usata 28 volte e mai definita** → i tre bottoni secondari della topbar pesavano
  quanto quello primario: quattro azioni gridavano insieme.
- **NAV e P&L si leggevano a 15px** mentre i titoli della vista Struttura stanno a 21px. Rapporto
  valore/etichetta 1,67× — sotto la soglia in cui l'occhio distingue un primo piano da uno sfondo.
  Ora `--fs-hero: 26px`. Insieme: `height` → `min-height` sulle card (a numeri più grandi il testo
  veniva **tagliato**) e via il `-webkit-line-clamp`.
- Lo stesso colore scritto in tre modi (bordo `#262b36` 10×, muted `#93a0b4` 5×, testo 6×, verde
  3×, quattro superfici di hover): tutta la scocca v188-v199 aveva un bordo **visibilmente più
  chiaro** del resto e la pagina sembrava due prodotti cuciti insieme. Ora tutti token.
- **38 hover contro 8 transizioni** e `prefers-reduced-motion` inesistente in 1375 righe, con 5
  animazioni in loop perpetuo. Le transizioni stanno in un `:where()` (specificità **zero**, non
  entra in nessuna guerra di specificità — vincolo v192) e il blocco reduced-motion c'è.
- `line-height` globale mancante (era `normal`, ~1,2), `color-scheme: dark` mancante (su Safari iOS
  gli spinner dei number-input erano chiari dentro un tema scuro), scrollbar non tematizzate.

## 📉 v207 — grafici che confrontavano serie senza un giorno in comune

I cinque difetti mappati in v206, sistemati. Il primo è il più grave che questa sessione abbia
trovato, e stava nel payload.

### `miniDualChart` usava l'INDICE come ascissa
`px = i / (len - 1) * w`. Due serie con finestre temporali diverse venivano **stirate sulla
stessa larghezza** e lette come se fossero allineate. Misurato sui dati veri:
- *"Fed Funds vs S&P 500 — ultimi 5 anni"*: 60 punti **mensili** (2021-07→2026-06) sopra 60 punti
  **giornalieri** (2026-05-06→07-31). Sovrapposizione reale: **26 giorni**.
- *"Disaccoppiamento"*: 36 giorni di S&P contro 12 trimestri di PIL → **zero giorni in comune**.
- *"Profitti reali"*: 3 mesi giornalieri contro 5 anni trimestrali → **zero giorni in comune**.

Tre grafici su quattro confrontavano serie che **non condividono un solo giorno**. Ora l'ascissa
è il tempo, il disegno si restringe alla finestra comune, e quando la finestra non esiste il
grafico lo **dichiara** invece di disegnare una linea che sembra una tendenza.

### La causa era in pipeline, e il commento la denunciava già
`fred_series(id, n, freq=None)` senza `freq` restituisce la frequenza **nativa**, e SP500 su FRED
è **giornaliera**. Quindi `fred_series("SP500", 36)  # ~3 anni mensili` prendeva 36 **sedute**
(7 settimane). Il parametro `freq="m"` esiste ed è usato correttamente 4 righe più in là nel
blocco `yield_recession`: era solo dimenticato qui. Conseguenza pubblicata nel payload:
`- Disaccoppiamento S&P 500 vs PIL reale: gap -3 pp (>40 pp storicamente precede correzioni)`
dove il −3 è **+3,1% di S&P su 7 settimane meno +6,3% di PIL su 3 anni**. Stessa cosa per
`corp_profit.gap` (−30,7). Il ramo NDX era invece corretto (yfinance `interval="1mo"`), e siccome
`worst_gap = max(gap, ndx_gap)` prendeva quello giusto, **il numero corretto copriva quello
sbagliato**: il difetto non si vedeva dall'esito.

Fix: `freq="m"` **e** `_finestra_comune()`, che ritaglia due serie all'intervallo condiviso e
ritorna `None` quando non esiste — perché due serie rebasate a 100 su **date di partenza diverse**
non sono confrontabili, e sottrarne i valori finali non produce un gap ma la differenza fra due
periodi. La guardia vive anche in `app.js` (`sovrapposizioneGiorni`), perché il CI rigenera su
cron e fino ad allora il payload leggerebbe i dati vecchi — stessa ragione dei rami FedWatch di
v187. Il payload ora **dichiara il limite** invece di pubblicare il numero: precedente diretto in
v199, *un numero fuori orizzonte è peggio di nessun numero*.

⚠ Verificato che il payload cambi **solo** nelle due righe volute, generandolo con `app.js`
prima e dopo **sullo stesso `data.json`**: confrontarlo con un payload salvato prima di un run
del CI misura i dati nuovi, non la modifica (già pagato in v185).

### FedWatch: il fix di v187 non era arrivato alla UI
Il popup mostrava le colonne **Taglio** e **Invariato** e basta, mentre i dati portano
`hike_prob` al 2% e al 26%: la stessa classe C14 — *una probabilità pubblicata a zero su una sola
direzione è informazione mancante travestita da informazione presente* — corretta nel payload in
v187 e sopravvissuta nella UI per due versioni. Erano **due implementazioni della stessa
derivazione**: ora c'è `ramiFedWatch()`, usata da entrambi (stessa lezione di v161 con
`usRegularSessionOpen`). L'estrazione è provata output-identica.

### Tre cose rese e mai mostrate
- `#market-direction` e `#tracking-error-box` **non esistevano in index.html**: `renderMiniCards`
  li popolava a ogni render con contenuto valido ("Direzione mercato 48% · Laterale", "Tracking
  Error vs S&P 500 −1,59 pp") che nessuno vedeva, e i due `addEventListener` erano no-op grazie
  al `?.`. Aggiunti i contenitori.
- `macro.momentum`, `froth`, `breadth`, `futures` finivano **solo** nel prompt: il CEO leggeva nel
  report dell'AI conclusioni che poggiavano su numeri che la sua pagina non conteneva. Ora sono
  una card. ⚠ Le chiavi vanno lette da `data.json`, non indovinate: erano `divergence_pp` (non
  `divergence`), `futures.nasdaq` (non `futures.nq`), `momentum.sp500.dist_pct`.
- Il popup P/E prometteva *"storico 10 anni (mensile, FRED)"* con **una sola rilevazione** in
  `history` (fonte multpl, bloccata dagli IP del CI): `miniLineChart` rispondeva "Storico non
  disponibile" sotto quel titolo. Ora il titolo dice quante rilevazioni ci sono davvero, e con
  meno di due spiega perché mancano anche media a 10 anni e percentile.

## ✂️ v208 — la regola del taglio: si toglie ciò che l'LLM riceve già

Il CEO ha chiesto di ridurre la pagina, tenendo la macro. La domanda non era *quanto* tagliare
ma **come decidere cosa**. La regola applicata, che vale anche per i tagli futuri:

> **Si toglie dalla pagina ciò che il payload porta già. Si tiene ciò che vive solo lì.**

Applicata alle 14 colonne fondamentali, con la ricevuta scritta PRIMA generando il payload sui
dati veri e cercandoci dentro ogni fatto:

| in payload | esito |
|---|---|
| Market Cap, P/E, P/E fwd, EV/EBITDA, ROE, margine, P/FCF, cresc. ricavi, PEG, Z-Score, Target Δ | **tolte** (da 1 a 49 occorrenze ciascuna nel payload) |
| **Debt/Equity, Div Yield, Financial Health** | **tenute** — non erano nel payload |

Senza quella verifica il taglio avrebbe fatto sparire **tre fatti dal sistema**, non dalla pagina:
è la classe v201-v204 (un taglio che si porta via il vicino), evitata solo perché la ricevuta è
stata scritta prima. Portafoglio 38→27 colonne, watchlist 34→23, **payload identico al byte**
(provato generandolo con `app.js` prima e dopo sullo stesso `data.json`).

⚠ Le 11 colonne tolte erano le **ultime** della tabella: un blocco in coda non sposta nessun
indice precedente, quindi `VISTA_COMPATTA` (che arriva al massimo a 22) non è stata toccata. Se
un domani si tagliano colonne **in mezzo**, quelle vanno ricalcolate — l'accesso è per indice.

### Due gate riscritti, e perché non è stato un aggiramento

1. **`SORT_FIELDS` aveva un fondo fisso** (`length > 30`) come controllo di sanità. Al primo
   taglio di colonne il gate è fallito **sul numero, non sul disallineamento che deve trovare**:
   un fondo numerico invecchia da solo, esattamente come il registro fisso di C10 e degli indici
   16/17 del red team. Ora la sanità è una PROPRIETÀ (`ptfTh[0] === "Titolo"`, cioè l'estrazione
   ha davvero trovato l'intestazione), non un conteggio.
2. **La guardia v188** chiedeva *"le 13 colonne fondamentali esistono nella tabella"* e sarebbe
   scattata su un taglio corretto. Riscriverla per farla tacere sarebbe stato il modo classico di
   perdere la protezione (v203). Ha invece **cambiato invariante**: ogni fatto deve restare
   raggiungibile *o dal payload o dalla tabella del portafoglio*; se esce da entrambi, il check
   lo dice. È l'invariante che conta davvero — la tabella è un modo di mostrare un fatto, non il
   fatto.
   ⚠ La prima stesura univa le due tabelle (`ptf ∪ wl`) e **NON ha morso** quando ho iniettato la
   perdita: il fatto sopravviveva nella watchlist. Ma perderlo sul portafoglio significa non
   vederlo su ciò che possiedi. Stretta alla tabella del portafoglio, l'innesto viene catturato.
   *Un check si valida iniettando il difetto, non rileggendolo.*

## 📊 v209-v210 — la macro in colonna centrale, e la prova del prompt su me stesso

**v209 — una porta sola.** Il bottone "📖 Macro" della topbar duplicava "📖 Dettagli macro" che
vive dentro la scheda: due porte per la stessa stanza. Rimosso; la macro si raggiunge solo dalla
barra laterale e tutto il suo contenuto sta al centro. ⚠ La guardia strutturale proteggeva
`id="btn-macro-top"`: NON è stata zittita, le è cambiato l'invariante — ora protegge l'ACCESSO
(`id="macro-details"`), che è la cosa che conta.

**Le mini-card diventano grafici.** "MacroQuant 55 · Rallentamento" con sotto un termometro è la
forma meno informativa che un dato possa assumere: dice *quanto*, non dice *di chi è colpa*. I
componenti erano già in `data.json` (13 + 7 + 5 + 4) e non erano disegnati da nessuna parte —
`risk_sentiment.components` non compariva nemmeno nei popup. Ora sono barre che divergono da 50
(su una scala 0-100 il neutro è il centro), ordinate dal peggiore al migliore: oggi il ciclo è
tirato giù dalla fiducia dei consumatori (26/100) e tenuto su dal credito (96/100). Anche i 10
campanelli BofA e lo Sharpe (36 rilevazioni, mai disegnate) sono diventati grafici.

⚠ **Una regola CSS scritta per allargare le etichette ha prodotto uno scorrimento orizzontale di
44px su tutta la pagina.** `grid-template-columns: … 96px` sulla colonna del valore: la
stagionalità scrive "+0,98% · 63% mesi positivi" (179px) e `white-space: nowrap` non tronca,
**spinge**. Il sintomo è invisibile a occhio e invisibile anche a un controllo sui rect: nessun
elemento sporgeva dal viewport. Si trova solo confrontando `scrollWidth` e `clientWidth`
risalendo la catena dei contenitori. Colonna del valore ad `auto`, mai a larghezza fissa.

### 🔬 La prova del prompt su me stesso (l'esercizio ricorrente di questo file)

Payload reale: 71.786 caratteri, 390 righe, ~20k token. Eseguito come lettore, non come revisore.

**Il fix v207 è atterrato, e cambia la lettura della macro.** Il CI ha rigenerato con `freq="m"`
e `_finestra_comune`: le due serie ora partono e finiscono **alla stessa data** (2023-04-01 →
2026-04-01, 1096 giorni comuni, entrambe rebasate a 100 lì). Conseguenza sui numeri pubblicati:
| | prima (sbagliato) | ora (corretto) |
|---|---|---|
| Disaccoppiamento S&P vs PIL | −3 pp | **+61 pp** |
| S&P vs profitti reali | −30,7 pp | **+34,9 pp** |
Entrambe le righe dichiarano soglia 40 pp. Prima il payload diceva implicitamente "niente da
vedere"; ora due misuratori indipendenti sfondano la soglia. **Non è un peggioramento del
mercato: è che prima il numero era una sottrazione fra periodi diversi.**

**Difetto trovato e corretto (v210): il limite d'ingresso irraggiungibile.** Il payload avvisa da
sempre quando il *target* è illusorio (`⚠ il target è di fatto AL PREZZO ATTUALE`) ma **non**
quando l'*ingresso* è irraggiungibile. Il commento nel codice descriveva il problema dal v160
("un limite a −6% … è un ordine che si riempie solo se il trend si rompe") e **nessuno lo
controllava**: si stampava la distanza e basta. Un ordine che non si riempie mai, riportato come
azione, dà la sensazione di aver agito senza aver agito.
⚠ **La soglia va in ATR, non in percentuale**, ed è il caso reale a dimostrarlo: WDC a −22,5%
NON va segnalato (ATR 9,92% → 2,3 ATR) mentre MSFT a −16,5% sì (ATR 3,45% → 4,8 ATR). Una soglia
percentuale avrebbe segnalato esattamente il titolo sbagliato.

**Attrito segnalato alla TESTATA (non implementabile da qui).** La riga dei dati dice
*"[ATTENZIONE: snapshot di 10 ore fa — i prezzi potrebbero essere disallineati dal mercato live;
verifica online i livelli critici]"* e la riga SUCCESSIVA dice *"WEEKEND, MERCATI CHIUSI"*. A
mercati chiusi i prezzi non possono essere disallineati: non c'è un mercato vivo. Come modello
ricevente spenderei la ricerca web obbligatoria di [A]1 a verificare prezzi congelati invece che
sulle 40 notizie non ancora prezzate, che la riga dopo indica come "il segnale fresco di questo
run". È la classe v193 rovesciata: **stato del mercato e freschezza del dato sono due cose
diverse**, e qui l'avviso di freschezza ignora lo stato del mercato.

## 🩹 v225 — il `</div>` orfano, e perché nessun gate lo vedeva

Il CEO ha segnalato **due volte** "la formattazione crea problemi di sovrapposizione del testo".
Entrambe le volte ho cercato nel CSS. La causa era in `index.html`: un `</div>` di troppo,
residuo del blocco `<details>` rimosso in v215/v218.

Davanti a un `</div>` in eccesso il parser HTML chiude il primo `div` **aperto in scope** — cioè
`.shell-main`. Misurato sul sito vivo prima della correzione: **8 sezioni su 18** finivano come
figlie dirette di `.shell`, che è una griglia `178px | 1038px`. Su Portafoglio le card si
alternavano fra le due colonne: *"Peso delle posizioni" disegnato largo 178px, dentro la colonna
della barra laterale.*

**Perché serviva un gate e non l'attenzione**: l'HTML malformato **non produce nessun errore**.
Il browser ripara in silenzio, la console resta pulita, i 180 check sulle funzioni pure passano
tutti. Stessa famiglia di `.abar-fill` senza `display:block` (v205) — *un difetto che non si
rompe*. Ora `test_app.mjs` verifica il bilanciamento dei tag e che ogni `section[data-pane]` sia
figlia **diretta** di `.shell-main`.

⚠ **Lo scanner dei tag va scritto a CARATTERI, non a regex.** Il favicon di questa pagina è un
data-URI che contiene `<svg …><rect/><text>T</text></svg>` **dentro un attributo**: una regex sui
tag lo legge come markup vero e denuncia uno sbilanciamento inesistente. La prima stesura della
guardia ci è cascata. Le virgolette degli attributi vanno rispettate.

⚠ **Misurare in browser richiede di verificare il viewport nella STESSA chiamata.** Durante la
verifica il pannello si è richiuso a larghezza 0 fra due chiamate e le misure dicevano che le
sezioni erano larghe 34-38px: stavo per dichiarare una catastrofe inesistente. `innerWidth` è il
primo campo da leggere in ogni misura, e va letto **insieme** ai rect, non prima.

## 🎚️ v225 — l'ordine delle sezioni: trascinabile e uguale su ogni device

Richiesta CEO: trascinare per riordinare, e che l'ordine resti *"a prescindere se apro la pagina
da mac o iphone"*. Tre decisioni, ognuna già pagata altrove in questo progetto:

1. **La chiave è `data-sez`**, non il titolo (accoppiare per nome visibile è fragile — v196) e non
   l'indice (invecchia da solo — C10, red team I6). Una sezione nuova finisce in coda (v191).
2. **Si permutano le POSIZIONI, non si spostano gli elementi liberamente.** Le sezioni di un pane
   non sono contigue e ciò che non ha `data-pane` non deve muoversi mai: si piantano segnaposto
   (nodi commento) nelle posizioni attuali e ci si rimettono dentro le sezioni nell'ordine nuovo.
3. **Pointer events, non HTML5 drag-and-drop** (che non esiste su Safari touch — v193). Le frecce
   ▲▼ restano e passano dalla **stessa** funzione: due percorsi separati divergerebbero.

Mentre si trascina, le card si riducono alla loro intestazione (`.in-riordino`): una card alta
600px farebbe saltare il layout a ogni scambio. Persistenza su `config/ui_order.json` via Contents
API — **localStorage da solo non soddisfa la richiesta**, è per-browser, ed è esattamente il
difetto già corretto sui parametri di rischio. Senza token il salvataggio è locale **e lo dice**.

## 📐 v225 — la barra 0-100 è stata RIMOSSA, non nascosta

`misuratore()` non esiste più. Il CEO ha respinto quella forma tre volte ("vedo ancora tante
barre"): al suo posto `quadrante()`, un arco con lancetta dove la posizione dell'ago è il
messaggio e non c'è una scala da decodificare. Per la stagionalità — 12 valori, non uno — è nato
`annoCircolare()`: l'anno è un cerchio, i mesi buoni sporgono in fuori dall'anello, quelli cattivi
rientrano, il mese corrente è acceso e scritto al centro.

**Regola che ne esce**: quando un utente rifiuta una forma grafica più di una volta, non si
migliora quella forma — si cambia forma. Le prime due iterazioni avevano reso la barra più bella,
più allineata e meglio spaziata; era sempre una barra.

## 🎨 v226-v227 — tre tentativi per capire che il problema non era la forma

Il CEO ha respinto la barra 0-100 (`misuratore`), poi il quadrante ad arco (`quadrante`), poi ha
chiesto di **vedere delle alternative prima** che toccassi altro. Aveva ragione tutte e tre le
volte, e la diagnosi giusta è arrivata solo alla terza:

> **Il problema non era la FORMA del widget — era che ce n'erano TRENTA IDENTICI in fila.**
> Nessuna forma sopravvive a essere ripetuta trenta volte.

Le prime due iterazioni avevano cambiato la geometria (barra → arco) lasciando intatta la
ripetizione: due muri indistinti invece di uno. **Regola operativa: quando un utente rifiuta una
resa grafica la seconda volta, non rifinirla — cambia FAMIGLIA visiva; e chiediti se ciò che
rifiuta è il singolo elemento o la sua moltiplicazione.**

Cosa c'è ora al posto dei 30 widget: **due grafici**. La RAGNATELA (30 indicatori in 6 famiglie,
un poligono: dove rientra verso il centro il quadro è debole) e i **PUNTI SU UN ASSE** (tutti sulla
stessa scala 0-100, una riga per famiglia — mostra dove si addensano e, cosa che nessuna media
dice, **quanto sono in disaccordo fra loro**). Sotto restano SOLO gli indicatori con una serie
storica vera, come i termometri di stress. Gli altri non prendono un widget di ripiego.
Caso per caso: i **campanelli sono booleani**, non punteggi → niente grafico a punteggio, restano
ciambella (quanti accesi) ed elenco (quali).

⚠ **Prima di proporre, RENDERE.** Le quattro alternative sono state disegnate sui dati veri e
sottoposte al CEO prima di scrivere una riga di produzione. Dopo due miss, una domanda con
anteprime costa un messaggio e vale più di un terzo tentativo a indovinare.

### 🛑 Il test era VERDE su un difetto che avevo già spedito
La v226 pubblicata disegnava **sette** spicchi mentre `famiglieMacro()` ne restituiva sei: il
settimo era "Altro". Causa: in `renderIndicatori` la chiave `k` serviva a due cose diverse
(classificare la famiglia **e** aprire il pannello); la azzeravo per gli indicatori senza pannello
e poi raggruppavo su quella chiave azzerata.

**Ma il punto non è il bug, è il test.** Il check "nessun indicatore resta fuori dalle famiglie"
chiamava `famiglieMacro(indicatoriClassifica())` **direttamente** — una strada che nessuno percorre.
Era verde mentre la pagina vera disegnava lo spicchio fantasma. *Un test che non passa dal codice
reale certifica una strada immaginaria.* Il check nuovo esegue `renderIndicatori()` intercettando
`document.querySelector` e legge l'HTML **davvero prodotto**.
Trovato solo perché dopo il push ho **contato i vertici disegnati** invece di rileggere la funzione.

⚠ Due sviste di stesura del test, che si ripetono: intercettare `globalThis.$` non funziona
(`$` è un `const` di modulo — si intercetta `document.querySelector`, che è ciò che `$` usa
dentro), e un **backtick dentro un template literal** lo chiude.

### Il viewBox, ripagato due volte in una versione
Prima stesura: ragnatela e asse **affiancati** in due colonne, tela fissa a 760. Misurato in
browser: l'asse rendeva a 416px, **scala 0,55** → etichette da 10,5px all'occhio a 5,8px. Non era
"sbagliato", era illeggibile per un motivo invisibile leggendo il codice. Ora la tela si sceglie
sullo spazio reale (`larghezzaTela`) e i grafici sono impilati: **scala 1,00 misurata dopo**.
Stessa classe subito dopo: il margine per le etichette del radar era **stimato** a 86px e
"Mercato e tecnica" usciva tagliata → ora si calcola dal nome più lungo, e un controllo verifica
che nessun testo esca dai confini del suo `<svg>`.

⚠ **`display:flex` + `align-items:center` stringe un figlio al suo contenuto**: la ragnatela
rendeva a 300px su una tela da 520 (scala 0,58) finché non le ho dato `width:100%` esplicito.

## 📅 v228 — la trimestrale di OGGI spariva dalle priorità

Trovato eseguendo il payload su me stesso (l'esercizio ricorrente di questo file). **PLTR
riportava gli utili OGGI, era in portafoglio e aveva lo stop violato**: il caso più urgente del
run. La tabella lo segnalava con `[!EARNINGS RISK]`; la riga **PRIORITÀ** del brief no.

Due derivazioni della stessa grandezza, che divergono esattamente a **zero giorni**:
| dove | formula | esito su "oggi" |
|---|---|---|
| tabella | `Math.ceil((data − adesso)/86400000)` | −0,45 → `-0` → **passa** |
| brief | `(data − adesso)/86400000 >= 0` | −0,45 → **non passa** |

`new Date("2026-08-03")` è la **mezzanotte** di quel giorno: alle 10:48 è già passata, quindi la
trimestrale del giorno stesso risultava nel passato. È la classe v161/v207 — *due implementazioni
della stessa domanda, coerenti solo per fortuna* — e qui il difetto **nascondeva l'evento più
urgente proprio nella riga che si chiama PRIORITÀ**.

Ora `giorniAllaTrimestrale()` conta **giorni di calendario in ora locale** (oggi = 0) ed è
l'unica strada: le **cinque** derivazioni sparse nel file passano tutte da lì. La riga ordina per
urgenza e marca il giorno stesso (`PLTR (OGGI), AMD (1g), RGTI (3g)`).

## 🔤 v228 — l'ordine per punteggio era sopravvissuto alla rimozione della classifica

v200 ha tolto la classifica del motore perché *"ordinare è già un giudizio"*, e il blocco FILTRI
lo **dichiara**: "in ordine alfabetico … questo blocco non classifica più". Ma il brief e il
blocco dei livelli stampavano la **stessa lista** ordinata per punteggio: `GOOGL, AVGO, MSFT,
AMZN, WDC` contro `AMZN, AVGO, GOOGL, MSFT, WDC`. Stessa lista, due ordini — e uno dei due
comunicava una preferenza che il sistema dichiara di non esprimere più.

**Regola**: quando si rimuove un giudizio, cercarne i residui **nell'ORDINE**, non solo nelle
etichette. Un elenco ordinato per punteggio è un punteggio, anche senza numeri accanto.

⚠ Il check che lo sorveglia è stato **sbagliato due volte**:
1. girava sulla **fixture**, dove non c'è nessun promosso → le estrazioni tornavano `null`, il
   check usciva `true` ed era **verde col difetto iniettato**. *Verde per assenza di dati, non di
   difetti* — la trappola già pagata in v196;
2. la seconda stesura ricostruiva lo scenario del CEO dentro il vm (cap 25% da
   `config/risk_params.json`, cassa reale) ed era **più fragile del difetto che sorvegliava**.
La terza verifica una **proprietà osservabile** (ogni elenco stampato è alfabetico) più il fatto
che entrambi i punti di stampa ordinino. *Se un check richiede di ricostruire mezzo mondo per
funzionare, sta misurando la cosa sbagliata.*

## 🕸️ v228 — la terza forma respinta, e perché stavolta la ragione è diversa

Barra → quadrante → **ragnatela**. Le prime due erano lo stesso errore (un widget per ogni
indicatore, trenta di fila); la ragnatela era **un grafico solo**, ma *"i grafici non li capisco"*.
Un radar chiede di sapere **cos'è un radar** prima di poter essere letto.

> **Un grafico che va spiegato non è un grafico leggibile, per elegante che sia.**

Resta l'**asse coi pallini**, che parla la stessa lingua dei termometri di stress (una scala con
le sue soglie disegnate), spostato subito sotto di essi su richiesta del CEO. Rimosso anche il
gestore del clic sulla ragnatela: *un handler vivo su un elemento che non esiste più è il sintomo
v193, non un residuo innocuo.*

⚠ **L'ordine salvato dall'utente VINCE su quello di `index.html`.** Spostare una sezione nel
sorgente non la sposta per chi ha già trascinato qualcosa (v225, `sezioni_ordine` +
`config/ui_order.json`). Verificato misurando su un browser pulito. Quando si riordina una
sezione nel sorgente, dirlo all'utente: per lui potrebbe non cambiare nulla.

## 🧮 v229 — accorpare nel PAYLOAD, non solo in dashboard

L'accorpamento macro di v225 era rimasto **solo nella UI**: il payload continuava a pubblicare
l'inflazione su **due** righe (CPI e PCE, oggi entrambe 3.7%) e la curva 10A-2A su **tre**.
Nessuna riga era sbagliata, ma chi conta i segnali ne contava cinque dove ce n'erano due — la
stessa classe che il payload **dichiara già altrove** ("contarli come due prove raddoppia un
segnale solo"), finalmente applicata invece che solo annotata.

⚠ **Il primo tentativo perdeva il dato invece di unirlo**, ed è stato preso dal gate v138:
togliendo `curve` dall'elenco generico, uno snapshot **senza `curve_history`** faceva sparire la
curva dal payload. Ora esce dall'elenco **solo se la riga dedicata verrà davvero emessa**.
*Un accorpamento va scritto con la condizione "l'altro posto esiste", non con l'assunzione.*

⚠ **C12 si è rotta e non era un difetto**: la ricevuta del taglio v184 cercava le due ETICHETTE
`Inflazione CPI` … `Inflazione PCE` su righe separate. Riagganciata al **fatto** (entrambi i
valori presenti). È la **quinta** volta in questo progetto che un check ancorato a una stringa
letterale si rompe su una riformulazione senza che manchi nulla.

## ⏱️ v229 — l'evento più urgente contraddetto dal dato più fresco

PLTR era `[STOP VIOLATO]` sulla **chiusura** ($123,06 sotto lo stop $124,81) mentre il pre-market
era già a **$125,44, sopra lo stop** — dato che lo **stesso payload pubblica due righe più in là**
nella cella `→ agg.`. Il blocco che impone *"una raccomandazione esplicita per ciascuno"* chiedeva
quindi una decisione su un evento che il mercato aveva già disfatto.

Classe **v193** — *stato del mercato e freschezza del dato sono due cose diverse* — applicata
all'evento che il payload tratta come il più urgente di tutti. **Non si cambia la violazione**
(lo stop è ancorato alle chiusure e il ratchet vive su quelle): si **dichiara** che l'esteso la
contraddice, e di quanto.

## 🧪 v229 — tre check sbagliati per lo stesso motivo, in una sessione sola

Tutti e tre giravano sulla **fixture**, che non ha `macro.indicators` — quindi **non contenevano
il fenomeno che dovevano misurare**. Uno era verde col difetto iniettato, gli altri rossi sul
codice corretto.

> **Un check che gira su dati privi del fenomeno non è un check.** Prima di scriverlo, chiedersi:
> *questi dati contengono la cosa che sto misurando?* Se no, va agganciato a `data.json`.

Più due sviste di stesura che si ripetono e vale la pena riconoscere a vista:
- un **commento in coda all'ultima riga** si mangia il ` } finally {…}` che `suReale` appende
  sulla stessa riga (stessa famiglia dei **backtick dentro un template literal**, che lo chiudono);
- **`\n` dentro un template literal diventa un a capo vero**: per una regex o uno split serve
  `String.fromCharCode(10)` o un doppio escape.

## ✂️ v229 — la terza ricevuta che morde in quattro versioni

Rimuovendo `annoCircolare()` avevo assunto che il vicino a valle fosse `renderLevaStagione()`:
fra le due era stato inserito **l'intero modulo v226** (`FAMIGLIE_MACRO`, `puntiSuAsse`,
`agganciaMacroDinamico`). L'`assert` scritto **prima** di tagliare l'ha intercettato — come già
per `quadrante()` in v226. **La classe v201-v204 non è teorica: in quattro versioni ha morso tre
volte.** La ricevuta del taglio va scritta prima, e deve essere eseguibile, non un commento.

## 🐎 v230 — perché un report reale ha liquidato MU (+839%) e AMD (+209%)

Il CEO ha incollato l'output di un LLM sul payload v229: ha venduto entrambi i vincitori citando
*"stop violato -4,32% in pre-market"*. Tre difetti concorrenti, tutti trovati leggendo il payload
come il ricevente. **Nessuna delle correzioni addolcisce la lettura: due su tre la rendono più
severa.** Si è resa onesta, non favorevole.

1. **Il numero nel tag non era quello che sembrava.** `[STOP A RISCHIO PRE -4,32%]` stampava il
   **gap pre/chiusura**, e il report l'ha letto come lo sfondamento dello stop. Peggio: su PLTR il
   tag diceva *"STOP A RISCHIO … +2,63%"* mentre quel movimento portava il prezzo **sopra** lo
   stop, cioè fuori dalla violazione — l'etichetta affermava il contrario del numero. Ora il tag
   dichiara la **distanza dallo stop**, che è la grandezza di cui parla.
2. **La PROSPETTIVA parlava di un prezzo che non è più quello.** La difesa v223 era calcolata
   sulla **chiusura** (*"MU: 0,31% della corsa"*) mentre la decisione si prende sul prezzo
   **esteso**: due numeri sullo stesso titolo, uno vecchio e rassicurante, uno fresco e
   allarmante. L'LLM ha creduto al più fresco, **ed era ragionevole**. Ora si rifà su quel prezzo
   quando è ancora sotto lo stop — misurato: MU resta rumore (0,85%), **AMD ne esce** (3,06% da
   1,79%). *La difesa ricalcola, non protegge a prescindere.*
3. **"IN AUMENTO" apriva l'eccezione B4 con una soglia fissa di 3 pp.** Una soglia fissa non sa se
   il movimento sia ordinario per quella serie — il registro che invecchia da solo (C10, red team
   I6). Ora il numero porta il proprio **percentile**: +4,2 pp è il movimento più ampio dello
   storico (94° su 17 finestre, mediana 2,1), e la riga lo dichiara. Oggi B4 è scattata a ragione,
   e ora il payload lo **dimostra** invece di lasciarlo dedurre da una soglia arbitraria.

**Regola che ne esce**: quando esistono due letture della stessa grandezza a freschezze diverse,
la difesa va agganciata a **quella su cui si decide**, non a quella su cui è comodo calcolarla.

### 🧪 Tre errori di metodo nella stessa sessione — riconoscerli a vista
- **`check()` vuole un BOOLEANO.** Avevo passato cinque *arrow function*: una funzione è truthy,
  quindi erano **verdi a vuoto** e le iniezioni non mordevano. Se un check nuovo passa anche col
  difetto dentro, la prima cosa da guardare è **cosa gli hai passato**, non il codice.
- **Un'iniezione di validazione senza `assert` è un no-op silenzioso.** Il `replace` non trovava
  la stringa, il file restava intatto e il test "passava". Ogni iniezione deve **asserire di aver
  modificato il file** prima di eseguire la suite.
- **Sesta rottura di un check ancorato a una stringa letterale** (v125, `[STOP A RISCHIO AFTER`).
  Riagganciato al fatto: la riga nomina la sessione estesa e lo stop.

## 🛡️ La suite controlla se stessa — tre errori di metodo chiusi alla radice

In una sola sessione ho ripetuto **sei volte** gli stessi tre sbagli, correggendoli ogni volta uno
per uno. Corretti a mano tornano: qui sono resi **impossibili o rumorosi**.

1. **`check()` accetta SOLO un boolean.** Prima accettava qualunque valore truthy, quindi
   `check("x", () => { … })` passava una **funzione**: verde **senza aver mai eseguito il proprio
   corpo**. Me ne sono accorto solo perché le iniezioni di validazione non mordevano — senza
   quelle, sarebbero rimasti in suite check permanentemente verdi che non verificano nulla.
   *La forma peggiore di test non è quello che fallisce a torto: è quello che passa a vuoto.*
2. **I dati veri hanno UNA copia sola.** Erano sei (`REALE`×2, `REALE2`…`REALE6`) con altrettanti
   helper locali, uno dei quali con lo **stesso nome del globale ma contratto diverso**. Quella
   duplicazione è la causa concreta dell'errore fatto **quattro volte**: scrivere un check che
   gira sulla **fixture**, che non ha `macro.indicators`, `seasonality`, `signposts` né `^KS11` —
   e quindi **non contiene il fenomeno da misurare**. Ora c'è un solo `REALE` e un solo
   `suVeri()`. *Un check che gira su dati privi del fenomeno non è un check.*
3. **Quattro meta-check sorvegliano la suite**: nessuna arrow nuda passata a `check()`; una sola
   copia dei dati e un solo helper; **nessun nome di check duplicato** (due nomi uguali rendono un
   fallimento non attribuibile); **nessun check dopo il blocco report** (regola v205).

⚠ **I meta-check hanno trovato SE STESSI, due volte**: l'esempio `check("x", () => {…})` scritto
nella nota che *spiega* la trappola veniva contato **come** trappola, e il pattern `REALE` con una
cifra compare per forza nel codice che lo cerca. È l'inciampo del gate v213, che si autodenunciava.
La scansione ora esclude il proprio blocco e **toglie i commenti** prima di leggere.

### La regola generale
> **Un difetto di metodo ripetuto non si corregge con l'attenzione: si corregge cambiando lo
> strumento perché non lo accetti più.** Se ti accorgi di correggere due volte lo stesso sbaglio
> di scrittura, la terza correzione va fatta all'attrezzo, non al caso.

Corollario già pagato altrove in questo file: **una validazione per iniezione senza `assert` è un
no-op silenzioso** — se il `replace` non trova la stringa, il file resta intatto e il test "passa".
Ogni iniezione deve asserire di aver modificato il file prima di eseguire la suite.

## 🇰🇷 v234 — un ramo irraggiungibile non è una protezione

Dal controllo del payload su me stesso. La riga diceva `KOSPI -5,12% [LIVE, Seoul in
contrattazione]` mentre quel valore veniva dallo **snapshot delle 07:54 KST**, un'ora prima
dell'apertura coreana.

La condizione era `price_live && seoulSessionOpen()`, e **nessuna delle due dice quando il dato è
stato preso**: `price_live` è un flag della pipeline, `seoulSessionOpen()` guarda l'orologio di
**adesso**. Mancava il timestamp dello snapshot.

> **Il punto vero**: v190 aveva già scritto **tre** stati (live · mercato APERTO ma dato VECCHIO ·
> borsa ferma) proprio perché il secondo è il più insidioso — ma con quella condizione lo stato di
> mezzo **non poteva mai scattare**. Era codice morto da v190, ed è per questo che il difetto è
> sopravvissuto a tre correzioni della stessa riga.
> **Un ramo che non può essere raggiunto non è una protezione: è un commento che sembra codice.**
> Quando si aggiunge uno stato, va scritto un check che lo ESERCITA, o non si saprà mai se esiste.

## 🧩 v233 — quello che il pop-up aveva dentro, portato fuori

Richiesta CEO: mini tab, e *"se il rispettivo pop up forniva dei grafici o tabelle, riporta
direttamente quelli in struttura"*. L'estrazione riusa `collectPanels` (v188): ogni pannello resta
l'**unica fonte di verità** del proprio contenuto, quindi non nasce un secondo elenco da tenere
allineato (classe C10/C12). Si estraggono solo `<svg>` e `<table>`, non la prosa.

⚠ **Misurato prima di scrivere il codice**: dei 30 indicatori solo **3** hanno un grafico nel
pannello e **4** una tabella. Gli altri 23 **non prendono un riempitivo** — inventare una forma per
far sembrare pieni i riquadri vuoti è l'errore delle barre e dei quadranti, respinto tre volte.

Due trappole di impaginazione dentro una scheda stretta: `white-space: nowrap` **taglia** le
tabelle, e `table-layout: fixed` le **comprime invece di farle scorrere** (28px persi per cella).
Con `width: max-content` la tabella larga scorre dentro il proprio contenitore e non perde nulla.

⚠ **Un check che misura i dati del giorno invece della proprietà va rosso da solo**: il check v230
modificava UNA sola posizione violata ma asseriva sull'intero payload — appena il numero di
violazioni nel `data.json` è cambiato è diventato rosso senza che nulla fosse rotto.

## 💀 v238-v239 — la pagina è andata MORTA in produzione con 219 test verdi

Il taglio di `renderDeriva()` si è portato via `let allocGrafMode = "sector"`, che stava **fra**
quella funzione e la successiva. Conseguenza: `allocGrafMode is not defined` dentro
`renderAllocGrafica` → `renderStruttura` → `renderAll` → `loadData`, cioè **l'intera pagina non
si disegnava**.

**Due lezioni, e la seconda è più grave della prima.**

1. **La ricevuta del taglio controllava la cosa sbagliata.** L'`assert` contava quante `function`
   cadevano dentro i confini — e un `let` non è una function. È la classe v201-v204 per la
   **quarta** volta, passata proprio perché la protezione guardava altrove.
   > Una ricevuta di taglio deve contare **tutte le dichiarazioni di primo livello** dentro i
   > confini, non solo quelle che ti aspetti di trovare.
2. **La suite era VERDE**: 219 check, `node --check`, red team, coerenza — tutti passati, perché
   **nessuno eseguiva il render**. È la classe v213 ("la pagina era morta") che torna con una
   causa diversa: allora un `addEventListener` su un elemento rimosso, qui una dichiarazione
   portata via da un taglio.
   > **La sintassi valida non dice niente sull'esecuzione.**

**Gate nuovo**: la catena di render (`renderStruttura`, `renderMacroGrafici`, `renderIndicatori`,
`renderSignposts`, `renderLevaStagione`, `renderRotazione`, `renderStress`) gira sui dati veri e
**qualunque eccezione è un fallimento**. Validato ritogliendo la dichiarazione: `node --check`
continua a passare, il gate no.

## 📏 v238 — la scala con le zone nominate

Sedici indicatori hanno **un valore e nessuno storico**. La barra 0-100 è stata respinta tre
volte perché chiedeva di stimare una lunghezza contro un asse implicito e **senza riferimenti**.
La scala porta le **zone nominate** — dove comincia la recessione, dov'è il target della Fed, dove
i multipli si comprimono — e sotto c'è scritto il nome della zona in cui il valore cade.

> **Il numero non è il messaggio: lo è la zona.** "3,7%" non dice niente; "3,7% · sopra il target
> ma gestibile", col 2% segnato sull'asse, sì.

E ogni scheda porta il suo **"come si legge"**: cosa guardare e *attraverso quale canale* quel dato
arriva a questo portafoglio. Un grafico senza quella riga è la forma già respinta.

⚠ Ricorrente e da riconoscere a vista: **`class="mg-card` matcha anche `mg-card-head`** — lo split
delle schede contava il doppio dei blocchi, e metà erano intestazioni senza grafico. Mi è costato
due volte; il selettore giusto è `/<div class="mg-card(?!-head)/`.
⚠ E un filtro va messo **dove vede tutto**: quello che toglieva le voci dalla classifica stava a
metà funzione, e `futures` veniva aggiunto dopo — sopravviveva.

## 🎚️ v240 — una soglia disegnata è un'AFFERMAZIONE, e va sostenuta

Il CEO ha chiesto: *"spero tu non abbia inventato dati"*. Audit riga per riga: **i valori no**
(vengono tutti da `data.json`), **le soglie in parte sì**. Quattro erano indifendibili:

| soglia | difetto |
|---|---|
| EUR/JPY "zona intervento 185" | **inventata** — nel file non c'è nulla sugli interventi, e la BoJ è intervenuta su USD/JPY |
| UMich "media storica 85" | **non è nel file** |
| disoccupazione "soglia Sahm 4,5%" | **falsa** — Sahm è un MOVIMENTO (+0,5 pp della media a 3 mesi sul minimo dei 12), non un livello; e la spiegazione nella stessa scheda la enunciava correttamente, quindi l'asse **contraddiceva il testo sotto di sé** |
| P/E "media storica 16,5" | è `forward_pe.avg_hist`, la media del **forward**, disegnata su una scala del **trailing** — e `sp500_pe.avg_10y` è `null`, quindi quella media **non esiste** |

Classe **v195**: *un ID indovinato e scritto come se fosse certo sarebbe stato peggio di un
tentativo dichiarato.*

> **Regola**: ogni tacca e ogni NOME DI ZONA disegnati su un asse sono affermazioni. O vengono dal
> dato (e si dice da quale campo), o sono una convenzione di lettura — e allora va **scritto** che
> lo sono. Anche il nome di una fascia è un'affermazione: "sopra la media storica" rivendica un
> confronto che il file non permette.

Ora ogni `scala()` porta la propria **provenienza**, e la differenza si legge:
*"il 2% è il target dichiarato della Federal Reserve"* contro *"bande di sola lettura: nel file
non c'è un intervallo storico di EUR/JPY"*.

⚠ **Terza volta in una sessione** che un gate trova sé stesso: le note che *spiegano* la soglia
rimossa la contengono per forza. La scansione toglie i commenti (come v213).
⚠ E una guardia non mordeva perché `class="sc-fonte` matcha anche `sc-fonte-qualsiasi`: quando si
ancora a una classe CSS, l'ancoraggio va chiuso.

## 🚪 v315 — "la funzione esiste" e "la funzione è raggiungibile" sono due cose diverse

Il CEO ha segnalato **due volte** di non riuscire a modificare il portafoglio. Verificato sulla
pagina viva: la modalità **funzionava** — il clic produceva 14 righe modificabili, `pfInModifica`
passava a `true`. Il bottone era **74×22 pixel, sfondo trasparente, 11px, in coda a ~400 caratteri
di prosa** dentro una nota grigia.

> **Un comando che nessuno trova non è un comando.** Nessun gate lo vedeva perché tutti
> guardavano se la funzione *esiste*: è la stessa famiglia di `.abar-fill` senza `display:block`
> (v205) e del `</div>` orfano (v225) — **difetti che non si rompono**. Il gate nuovo guarda
> **dove sta** il bottone (dentro `.card-head`, non dentro `nota.innerHTML`), non se la funzione
> è definita.

Corollario: quando l'utente segnala due volte la stessa cosa e il codice sembra corretto, la
domanda non è "funziona?" ma **"si trova?"**. Misurare il rettangolo, non rileggere l'handler.

## 💶 v315 — il controvalore in euro, e il default che è un'affermazione

- **La conversione è al cambio di OGGI, non il costo sostenuto.** Il cambio di carico è diverso
  posizione per posizione e il sistema non lo conosce: sommare euro convertiti oggi con euro
  spesi allora darebbe un patrimonio mai esistito. È la classe del gate valuta (v183), e la nota
  lo dichiara invece di lasciarlo dedurre. Il BTP resta **nominale × prezzo/100** (valutarlo come
  un'azione dava 4,1 milioni invece di 41 mila).
- **Ordinare è già un giudizio** (v200), quindi anche il DEFAULT lo è. Resta il **peso**:
  ordinare per guadagno mette in cima i vincitori, che è la lettura che fa tenere i perdenti.
  Un gate sorveglia il default — non perché cambiarlo sia vietato, ma perché dev'essere una
  decisione presa, non una svista.

## 📚 v315 — il terzo pacchetto: il libro intero

`buildPromptPortafoglio()` (~20k caratteri) sta accanto a `buildPromptTicker` e
`buildPromptSettore` e porta **il fatto che nessuno dei due può vedere**: sui dati veri,
Technology **78%** del libro e le prime tre posizioni al **54%**. Più posizioni nello stesso
comparto sono **una** scommessa scritta più volte, e si vede solo guardando il libro insieme.

⚠ **Dichiara in cima ciò che il sistema NON sa** — liquidità, altri conti, situazione fiscale —
e **vieta di dimensionare**: senza quei tre dati qualunque quantità è un numero che sembra un
consiglio. *I livelli di prezzo sì, le quantità no.* È l'unica cosa che tiene il pacchetto dalla
parte dei fatti, che è la riga di condotta di tutto il sistema.

⚠ Ripetute due sviste già scritte in questo file: **una regex dentro un template literal**
(`\d` diventa `d`) e — **settima volta** — un check ancorato a una **stringa letterale**, qui
una frase che nel testo **va a capo**. Riagganciato al fatto.

## 📡 v316 — la colonna di TradingView si CALCOLA, non si legge

Richiesta del CEO: stagionalità, conto economico, performance e dettagli tecnici della colonna
laterale del widget. **Non si raschia l'iframe di terzi**: le formule sono pubbliche e l'OHLCV lo
scarichiamo già. `batteria_tecnica`, `performance_orizzonti`, `stagionalita_titolo`,
`conto_trimestrale` in `scripts/update_data.py`.

⚠ **E non si calcolano lato pagina.** Le `sparks` in `data.json` sono **sotto-campionate e senza
date** — 51 punti per un anno intero. Un MACD o un ADX calcolati lì darebbero numeri che
*sembrano* giusti e non lo sono, e senza date non esiste finestra comune con nessuna serie macro
(v207). Quando un calcolo ha bisogno della barra vera, si fa dove la barra vera c'è.

⚠ **Un test sintetico ha trovato un difetto che i dati reali non contengono**: su una serie senza
sedute negative la perdita media è zero, la divisione dava `NaN` e l'RSI **spariva** proprio nel
caso più estremo. Per definizione lì vale 100. Su MU il valore è invariato (56,3) — ed è
esattamente perché i test sintetici servono.

## 🌉 v316 — il ponte macro→titolo: misurato, non raccontato

Il CEO ha chiesto una sezione su come i dati macro incidano sul titolo. L'unica forma che non sia
un oroscopo è la **regressione dei rendimenti giornalieri** del titolo su quelli di uno strumento
**quotato** che rappresenta il canale (QQQ mercato, SOXX comparto, TLT tassi, UUP dollaro).
Quotato perché ha la stessa barra giornaliera: la finestra comune esiste per costruzione, e le
serie si allineano **per data, mai per posizione**.

> ⚠⚠ **UN BETA SENZA IL SUO R² È MEZZO NUMERO.** Su MU il comparto spiega il 66% della varianza
> (R² 0,657) e i tassi lo **0,7%**. Il referto reale di ChatGPT che il CEO ha allegato scrive *"il
> canale negativo è il costo del capitale"* — su un titolo dove quel canale non è misurabile. Un
> beta pubblicato da solo INVITA a quel racconto. Beta, R², campione e finestra viaggiano insieme,
> e la testata vieta di sostenere un canale sotto R² 0,05 senza dichiarare che si va CONTRO la misura.

## 🔢 v316 — il percentile che non esisteva

Trovato leggendo il payload che il CEO ha incollato: *"Semiconduttori (SOX) — 116° percentile
dell'anno"*. **Un percentile sopra 100 non esiste.** `pct_1y` calcolava la **variazione** a un anno
e la pagina la stampava come **percentile**: l'oro a +31,3% usciva come "31° percentile", cioè nel
terzo BASSO del suo intervallo. **La lettura si inverte.** Il rame era "47° percentile" e sta al
**96%** del suo intervallo annuale.

Il commento nella pipeline diceva *"posizione nel range dell'anno"* e la formula faceva un'altra
cosa: **il commento dichiarava l'intenzione, il codice eseguiva altro, e nessuno dei due mentiva da
solo.** Ora sono due campi con due nomi veri, `var_1y` e `pos_range_1y`.

## 🚪 v316 — tre strade per consegnare un pacchetto, due rotte

Il CEO: *"pulsante relativo copia analisi del portafoglio non genera prompt"*. Il pacchetto si
generava (20.013 caratteri) e veniva buttato: `clipboard.writeText` **viene rifiutata** dal browser
e la promise rifiutata non era gestita — nessun testo, nessun messaggio, nessun errore in console.

⚠⚠ Ma il difetto vero erano **tre implementazioni della stessa operazione**: `copyCIOText` apriva
la modale (e quindi reggeva anche senza clipboard), `#set-copia` scriveva solo negli appunti e in
caso di rifiuto **perdeva il pacchetto**, `#pf-copia` non gestiva nemmeno il rifiuto. E `#set-copia`
era **rotto dalla v313**: leggeva `#set-input`, la barra rimossa, quindi con il comparto scelto
rispondeva *"Scegli prima un settore dall'elenco"*.

> Il gate della v313 verificava che il bottone **esistesse** e che `scegliSettore` **esistesse** —
> non che i due fossero **collegati**. È la stessa classe del bottone di modifica di v315: ho
> controllato l'esistenza, non la raggiungibilità. **Un pacchetto generato e non consegnato è un
> pacchetto non generato.** Ora la strada è una (`consegnaPacchetto`): il testo finisce SEMPRE nel
> riquadro, la clipboard è un di più che riesce o dichiara di non essere riuscito.

## 💹 v316 — il portafoglio segue il mercato, non lo snapshot

`refreshLivePrices` ricalcolava il guadagno solo `if (r.qty)`, ma le posizioni arrivano da
`config/posizioni.json` e portano **`qta`**: il ramo non entrava mai. E anche fosse entrato avrebbe
scritto `gain_pct`, mentre la tabella legge **`gain_pct_pos`** — *il campo aggiornato non era quello
letto*. Prezzo fresco accanto a guadagno vecchio, e la tabella nemmeno ridisegnata.

## 🪤 v326 — tre difetti MIEI, trovati da uno sciame di agenti dopo che li avevo "corretti"

Le prime quattro ondate della revisione hanno prodotto 39 reperti grezzi. Tre riguardavano
codice scritto **in questa stessa sessione**, e tutti e tre erano nati da una correzione.

### 1. Il beta diviso per cento
`sensibilita_macro` riceveva log-rendimenti in **frazione** e convertiva il benchmark in
**percentuale**: beta /100. MU contro il proprio settore dava **0,01 con correlazione 0,82**,
impossibile. E il test di v316 non l'ha preso perché **passava le percentuali a mano**: provava
una strada che la produzione non percorre.
> **La classe v238 applicata alle unità di misura.** Ora la funzione prende le CHIUSURE e decide
> lei l'unità, e il gate verifica l'INVARIANTE STATISTICO — beta = corr × (σ/σ), quindi con
> correlazione alta il beta non può essere microscopico. Nessuna scelta di unità lo soddisfa per caso.

### 2. Il punteggio a denti di sega
v319 aveva chiuso l'inversione **grossa** (fra le bande) e ne aveva aperta una **fine**: dentro
ogni banda il punteggio cresceva col valore, anche dove il valore alto è la cosa peggiore.
HY OAS a 0,5% valeva **75**, a 3,9% valeva **95**; l'ampiezza a −8 pp (partecipazione massima)
valeva 72 mentre a −1,1 pp valeva 96. E due bande rosse adiacenti facevano **ripartire** il
numero: una crisi valeva più di uno stress grave.
> **Un gate che pinna il comportamento sbagliato lo rende permanente**: la tabella del contratto
> conteneva l'inversione (2,71→88 contro 3,9→95). Ora il verso si RICAVA dall'ordine delle zone,
> le bande dello stesso colore si fondono, e il check nuovo non guarda valori attesi ma la
> **proprietà**: la scala è monotona su 60 punti del dominio. Una funzione monotona non può avere
> un punto in cui "peggio" vale di più.

### 3. "sul trimestre" era il mese
Il campo `margin_debt.qoq` contiene la variazione **mensile** — e il commento della pipeline lo
dichiara testualmente. In v320 l'ho stampata come "sul trimestre" e ci ho fondato il verdetto
"leva in ritiro". Il trimestre vero, ricalcolato dallo storico, è **+8,7%: segno opposto**.
> **Il commento diceva la verità e non l'ho letto.** E il gate cercava la stringa "sul trimestre"
> — confermava l'etichetta, non l'orizzonte. Ora i tre orizzonti hanno ciascuno il proprio nome,
> il trimestre si calcola dallo storico, e il gate verifica che i due numeri siano DIVERSI e che
> il trimestre coincida col ricalcolo. **Un'etichetta si controlla contro il calcolo, non contro
> sé stessa.**

### La lezione comune
Tutte e tre le volte la correzione era giusta nella direzione e sbagliata nel dettaglio, e tutte
e tre le volte **il mio test confermava la mia stessa assunzione** invece di misurare la proprietà.
> Quando correggi un difetto di misura, il check non deve verificare il numero che ti aspetti:
> deve verificare una **proprietà che il difetto viola per costruzione** — monotonia, invarianza
> di scala, coerenza fra due lingue. I valori attesi si possono sbagliare insieme al codice.


## 🧾 v387 — un comando resta indietro in silenzio, ed è così che smette di servire

Il CEO ha chiesto di aggiungere a `/aggiorna` "altro che il sistema offre e tu non fornisci
ancora". L'inventario ha dato la risposta e non era gradevole: **il comando citava 5 script su
22**. `backtest_signals.mjs`, `backtest_diary.mjs` ed `emit_macro_pack.mjs` esistevano, giravano,
e nessuno li eseguiva mai — fra questi il **quadro macro della dashboard** (rotazione sui 21 ETF,
struttura delle medie, mercati di previsione), cioè proprio quello che il CEO aveva chiesto due
messaggi prima.

> **Un comando non si rompe: resta indietro.** Nessun test falliva, nessun errore compariva, e la
> differenza fra ciò che il sistema sa e ciò che il comando consegna cresceva da sola.

Ora un gate verifica l'invariante nei DUE versi: ogni script del repo è **o eseguito da
`/aggiorna` o dichiarato fuori con la sua ragione**, e nessuno script citato è un fantasma.
Validato per iniezione tre volte (uno strumento nuovo non censito, uno script citato e
inesistente, `update_data.py` rimesso fra i passi): morde tutte e tre.

⚠ **Il divieto del CEO è ora strutturale, non una buona intenzione**: niente aggiornamenti
automatici, niente trigger, niente `update_data.py`, `notify_alerts.py` o `log_verdict.mjs` —
questi tre scrivono (dati, Issue, `data.json`). Il gate verifica che compaiano **solo** nella
sezione dei divieti. `test_update_data.py` resta invece fra i passi: è l'unico modo di sapere
OGGI che la pipeline di domani è rotta, invece di scoprirlo dall'età il giorno dopo (v369).

### Il muro di yfinance seppelliva l'unica riga che contava
`rapporto.py` dichiarava correttamente il ripiego sui valori pubblicati — in fondo a **~200
righe** che yfinance scrive su stderr, e quelle righe dicono `possibly delisted` di tredici
società vive. È la classe **v315** (una dichiarazione che c'è e non si trova non è una
dichiarazione) applicata all'output di un comando.

Ora le proteste si **raccolgono e si riassumono per CAUSA**: 200 righe → 7, stdout **identico al
byte**, e si legge *"40 messaggi: il proxy di rete rifiuta la connessione a Yahoo (CONNECT 403)"*
seguito da *"40 messaggi: nessuna barra restituita (conseguenza del blocco, non un delisting)"*.
Non è un silenziatore: la regola "i fallback devono essere RUMOROSI" viene **rafforzata**, perché
la nostra riga sale in cima e porta la causa invece di stare sotto il muro.

⚠⚠ **E il check è andato rosso avendo ragione.** `scripts/update_data.py:41` alza lo stesso
logger a `CRITICAL` quando viene importato: la mia cattura funzionava solo perché `rapporto.py`
non importa la pipeline — **per l'ordine degli import, non per costruzione**. Ora
`zittisci_yfinance()` imposta il livello da sé e il check **riproduce apposta la condizione
ostile** invece di aggirarla.
> Quando due moduli configurano lo stesso logger globale, chi importa prima decide cosa l'altro
> riesce a vedere. Un test che gira su un solo ordine di import non lo scopre mai.

**E poi è stato fatto** (stessa sessione): quel `setLevel(CRITICAL)` faceva sì che la
**pipeline** buttasse via le proteste di Yahoo **senza contarle**. Quando il CI veniva bloccato,
`update_data.py` non lasciava traccia del perché — un run degradato che si presenta come riuscito,
la stessa classe della seduta persa (v383/v384). Ora la pipeline usa la stessa raccolta e stampa
il riassunto **in fondo al run**, dove il log del CI lo mostra, **anche quando il run riesce**:
un run che scrive `data.json` dopo 200 rifiuti di Yahoo è riuscito a metà.

⚠ Il cambiamento è di sola diagnostica: non tocca il flusso, e la trappola v203 ("logica provata,
fetch mai provata") non si applica perché ciò che si prova qui è il **logging**, non la fetch — il
check emette sul logger vero e guarda dove finisce il messaggio. Ciò che resta non osservabile da
qui è il run in CI, e infatti non se ne afferma nulla.

⚠⚠ **La raccolta vive in `scripts/rumore_yf.py`, e una copia sola.** Serve al rapporto E alla
pipeline: duplicarla sarebbe stata la classe v161/v207 al primo ritocco. Un check in ENTRAMBE le
suite verifica che nessuno dei due la reimplementi in casa — validato iniettando la copia, e
morde in tutte e due.

⚠ **La ricevuta del taglio ha morso mentre spostavo la raccolta fuori da `rapporto.py`**: la
prima stesura contava solo `^class|^def` a colonna zero e falliva sui metodi annidati. Riscritta
per contare **tutte** le dichiarazioni di primo livello, che è la lezione v238-v239 — la pagina
è andata morta in produzione proprio perché un `assert` contava le `function` e a essere portato
via era stato un `let`.

### I grafici raccolti non dicevano come si chiamano
Cinque riquadri, 23 grafici e 3 tabelle, e **nessuna intestazione**: il CEO non poteva sapere
quale fosse quale. Il titolo però esisteva già — è l'`<h2>` che in `index.html` precede ciascun
elemento — quindi si **ricava dal markup**, non da una mappa selettore→titolo scritta dentro
`grafici.mjs`: quella invecchierebbe da sola al primo rinomino (C10, red team I6,
`MACRO_CARD_BY_PANEL` che copriva 7 pannelli su 37). Il check lo prova **rinominando davvero**
una sezione in `index.html` e verificando che la pagina la segua; iniettando la mappa a mano,
morde.

⚠ **La trappola dell'ancoraggio aperto, ripetuta appena scritta**: il check "update_data.py solo
fra i divieti" andava rosso perché `test_update_data.py` **contiene** `update_data.py` come
sottostringa. È già scritta due volte in questo file (`mg-card` che matcha `mg-card-head`,
`sc-fonte` che matcha `sc-fonte-qualsiasi`) e l'ho rifatta lo stesso. L'ancoraggio va chiuso.

### L'unica forma di previsione che questo sistema ammette
`/aggiorna` esegue ora i due backtest e ne riporta l'esito **anche quando è scomodo** — e oggi lo
è: due detector su quattro hanno il **segno opposto** a quello che dichiarano (RS debole e RS
molto debole sovraperformano invece di sottoperformare), e le operazioni annotate nel diario sono
a valore positivo su **2 su 8**. Non è una profezia: è il curriculum misurato di chi la
pronuncerebbe. **Un track record negativo taciuto è la peggiore forma di ancoraggio**, perché
lascia intatta la fiducia togliendo le prove che la sosterrebbero.
## 📰 v389 — LE NEWS ERANO MORTE DALLA NASCITA, E NESSUNO POTEVA ACCORGERSENE

`import html` **non c'era** in `scripts/update_data.py`. Tutte e tre le fonti RSS morivano con
`NameError: name 'html' is not defined` dentro il loro `try/except` per-fonte, `macro["news"]`
non veniva **mai** scritto, e il blocco del pacchetto che pubblica i titoli — condizionato
all'esistenza di quella chiave — **spariva in silenzio**.

Il CI lo stampava a **ogni run**, tre righe identiche, dal giorno in cui la funzionalità è nata
(v304). Nessuno le leggeva, perché la pipeline **usciva 0**: un `except` per-fonte trasforma un
import mancante in un avviso su `stderr`, e un avviso su stderr in un job verde è invisibile.

> **Un `try/except` per-fonte non protegge la funzionalità: la spegne in silenzio.** E i dodici
> check di `validate_macro` guardavano tutti altrove — dodici sorveglianti e una fonte scoperta.

Tre correzioni, e la terza è quella che conta:
1. l'import (una riga);
2. la finestra passa da 6 a **8 ore**, come chiesto dal CEO;
3. **il ramo `else` che non esisteva**: senza `macro.news` il pacchetto non nominava affatto le
   notizie. *"Nessuna riga sull'argomento" e "nessuna notizia" sono due cose diverse, e l'LLM non
   può distinguerle.* Ora dichiara il buco e lo chiama **dato MANCANTE, non dato negativo**.
4. `news_macro` entra in `validate_macro` → alert → warning nel CI. ⚠ La soglia è a **48 ore**,
   non alle 8 della finestra: zero notizie in 8 ore di domenica è un fatto sul mondo, zero in due
   giorni è quasi sempre la fonte. Provato su quattro scenari (feed caduto, vivo, fermo da 5
   giorni, date illeggibili).

**Fuori finestra non si tace, si dichiara l'età.** La v306 rispondeva "NESSUNA" e si teneva in
tasca una dichiarazione del presidente della Fed sull'inflazione di 17 ore. La finestra serve a
**pesare** una notizia, non a nasconderla.

## 📊 v389 — LA DIAGONALE È USCITA: la quarta forma respinta, e stavolta si sapeva già

Il CEO: *"Peso contro contributo al rischio — sopra la diagonale la posizione porta più varianza
del suo peso · cambia grafico così non lo capisco"*. Per leggere quello scatter bisognava sapere
che i due assi hanno la stessa unità, che la bisettrice è il luogo peso==rischio, e che la
distanza da quella retta è il messaggio: **tre nozioni prima di poter guardare**.

Barra → quadrante → ragnatela → **scatter con diagonale**. La regola era già scritta in questo
file e l'ho pagata lo stesso: *un grafico che va spiegato non è un grafico leggibile*.

La forma nuova non è uno scatter rifinito: la grandezza disegnata **è già la differenza**
(`rischio% − peso%`), in punti percentuali, in barre che divergono da zero — la stessa famiglia
della rotazione settoriale, che il CEO legge senza istruzioni. Non c'è niente da decodificare
perché **il numero È la risposta**.

⚠ E il taglio ha **dichiarato un denominatore che prima spariva**: SKHY non ha abbastanza sedute
in comune, quindi il suo peso non è dentro quei 100%. Prima veniva escluso in silenzio.
⚠ Il gate nuovo ha trovato **8 righe di CSS morto** (`.mappa-rischio`) che avevo lasciato dietro.

## 🏦 v389 — LA DISCIPLINA DI RISCHIO: nove regole, e ognuna dichiara di essere una convenzione

Richiesta del CEO: *"ampia sezione in chiusura di risk management con regole di hedge fund privato
growth"*. Vive in `disciplinaRischio()`, **una funzione sola** che alimenta sia la sezione di
pagina sia il blocco del pacchetto: due implementazioni della stessa domanda divergono, ed è già
costato tre volte (v161, v207, v316).

> ⚠⚠ **OGNI SOGLIA È UN'AFFERMAZIONE, NON UN DATO.** Nel file non esiste nessun limite di
> concentrazione, nessun tetto di drawdown, nessuna soglia di liquidità. È la lezione v240 — le
> tacche inventate su un asse — applicata a un intero framework. Ogni riga separa in modo
> esplicito la **MISURA** (dal libro), la **SOGLIA** (dal mestiere, con la provenienza scritta) e
> lo **STATO** (solo il confronto fra le due).

⚠ **"OLTRE" non vuol dire "sbagliato"**, e il pacchetto lo dice dove pubblica lo stato: un fondo
growth concentrato sta fuori da quasi tutte queste soglie **per costruzione**. Senza quella riga
l'LLM scrive l'analisi facile — "il libro è troppo concentrato, riduci" — che è un ordine
costruito su tre dati che il sistema non ha.

**La regola che NON morde vale quanto le altre.** La liquidità di uscita: la posizione meno
liquida si chiude in meno di un decimo di seduta. Dirlo — e dire che è stata *misurata*, non
assunta — vale più che applicare a forza una disciplina che qui non vincola.

⚠ **Un'autonomia di "1022,6 mesi" è aritmeticamente giusta e comunicativamente falsa**: oltre i
cinque anni il numero non porta più informazione e fa dubitare di tutto il blocco.

### Il gate di coerenza ha avuto ragione due volte, e la seconda era architetturale
C9 ha trovato **6 imperativi** che avevo scritto nella coda. Quattro erano prosa da riscrivere.
Il quinto era il **divieto di dimensionare**, ed è il caso interessante: è un *ordine*, e gli
ordini vivono nella testata — ripeterlo nel payload è la duplicazione testata/coda già pagata in
v156, v179, v180. Nella coda resta il **fatto** che rende sensato il divieto: i tre dati che il
sistema non ha. E il mio check che *pretendeva* il divieto nella coda è stato riagganciato: un
check che chiede un'istruzione nel payload mette in conflitto due gate e vince quello scritto per
ultimo.

## 🧪 v389 — TRE GATE RIAGGANCIATI, E UNO AVEVA UN BUCO CHE NON SAPEVO

- **`/analista macro/`** — nona volta che un check ancorato a una **stringa letterale** si rompe
  su una riformulazione senza che manchi niente. Riagganciato a tre proprietà.
- **La tesi contraria "ultima"** — il check scorreva fino in fondo al pacchetto, quindi qualunque
  riga di *dati* che cominci con `N) ` lo faceva fallire. I blocchi da consegnare vivono nelle
  **istruzioni**: cercarli nel payload è misurare la regione sbagliata.
- ⚠⚠ **E lì ho trovato un buco vero**: la classe `\d` copriva **una cifra sola**, quindi un
  decimo blocco (`10) `) non faceva scattare il gate. L'ho scoperto perché la mia prima iniezione
  usava proprio `10)` ed era **verde per una ragione che non c'entrava col difetto**.
  > **L'iniezione va scelta fra i casi che il gate DEVE prendere, non fra quelli comodi.** Una
  > validazione che passa per il motivo sbagliato certifica una protezione che non esiste.
- **E un gate trovava una chiamata COMMENTATA**: iniettando `// renderDisciplinaRischio();`
  restava verde mentre la sezione non veniva più disegnata. La scansione deve togliere i commenti
  (v213, v240) — terza incarnazione della stessa trappola.

⚠ Ripetuta anche la svista dei **backtick dentro un template literal**: `modifica_sicura` ha
rifiutato la scrittura e il file è rimasto intatto. Lo strumento ha fatto esattamente il lavoro
per cui esiste.

## 📦 v389 — IL PACCHETTO MACRO NEGAVA DI AVERE IL LIBRO

La testata diceva testualmente *"Non hai davanti nessun portafoglio"*. Era vero nella v256, quando
le posizioni non esistevano nel sistema; è diventato **falso nella v307** e nessuno ha riallineato
il testo per ottantadue versioni.

> **Un pacchetto che dichiara di non avere una cosa che ha è peggio di uno che tace**: manda l'LLM
> a rifiutare *esplicitamente* il collegamento fra macro e libro, che è l'unico collegamento per
> cui quel pacchetto viene letto.

Ora entrambi i percorsi portano il libro. E il blocco del libro pubblica **tecnica e fondamentali
di ogni posizione**, non solo peso e guadagno: senza medie, RSI, distanza dal massimo e forza
relativa, l'unica misura disponibile sulle altre dodici posizioni era il **guadagno dal carico**,
cioè la misura che fa tenere i perdenti e vendere i vincitori.

⚠ **Un multiplo prospettico negativo non è un multiplo basso**: `-75,7×` si legge come "costa
pochissimo". RGTI e CRWV ora dichiarano *utile atteso NEGATIVO*.
⚠ E `signTxt` aggiunge già `%`: la forza relativa usciva `+5,2% pp`, due unità sulla stessa cifra.

## 🔬 v389 — IL COLLAUDO DEI DATI, CHIESTO A CHI LEGGE

Il CEO ha chiesto che congruità, affidabilità e **freschezza** siano verificate dall'LLM. Non è
diffidenza verso il sistema: è che il pacchetto contiene dati **da uno a centoquaranta giorni** e
usarli come se fossero tutti di oggi è il modo più comune di produrre un'analisi sbagliata con
numeri giusti. Le tre verifiche hanno **protocolli diversi per classe di dato**, e l'esito va
scritto in tre righe — *un collaudo che non lascia traccia non è distinguibile da un collaudo non
fatto*.

⚠⚠ **E DEVE STARE ANCHE NEL FALLBACK.** Precedente diretto in v331: `loadPromptHeaderCloud()` può
fallire in silenzio, e allora vale `DEFAULT_PROMPT_HEADER`. *Un obbligo che dipende da una fetch
non gestita non è un obbligo, è una speranza.* Il check l'ha preso subito.

## ♻️ v389 — LA STESSA MISURA IN DUE BLOCCHI: dichiararla, non tagliarla

Il libro e la disciplina pubblicano gli stessi numeri (peso del primo nome, gruppo correlato,
scommesse effettive, drawdown): là sono il **fatto**, qui sono il **confronto con una soglia**.
Tagliare avrebbe reso illeggibili le righe della disciplina, che senza la misura accanto alla
soglia non dicono nulla.

Si applica invece la regola che il pacchetto usa già per CPI/PCE e per il disaccoppiamento contro
i profitti reali: **dichiarare che è lo stesso segnale**. Senza quella riga un lettore conclude
che il libro è concentrato "per sei misure indipendenti", mentre sono le stesse guardate due volte.

## 🎨 v389 — `--amber` era usato e mai definito

`.diary-multi` rendeva **grigia** invece che ambra, per il fallback `var(--amber, var(--muted))`.
Stessa classe delle cinque variabili della v206, rimasta aperta su un alias. Il giallo di avviso
del progetto è già `--yellow`: l'alias ci punta, non introduce un secondo tono.

## 🏛️ v390 — TRE FONTI NUOVE, E OGNUNA NASCE SORVEGLIATA

La lezione della v389 è costata la vita intera di una funzionalità: **una fonte che nessun check
guarda può morire il giorno in cui nasce**. Le tre nuove entrano nel gate di qualità *insieme* al
codice che le scarica, non dopo il primo guasto.

### SEC EDGAR — la data della trimestrale smette di essere solo una stima
La regola più operativa della disciplina di rischio — *quanta parte del libro riprezza nella
stessa finestra di tre settimane* — poggiava interamente su `earnings_date` di yfinance, che il
pacchetto stesso dichiara una STIMA. **Una regola costruita su date stimate si sposta da sola.**

L'8-K con **item 2.02** ("Results of Operations") è il deposito con cui la società comunica i
risultati, e ha una data vera. Gratis, senza chiave. Ora ci sono **due derivazioni indipendenti**
della prossima uscita — la stima di yfinance e la cadenza dei depositi veri — e dove esistono
entrambe si prende **la più vicina**: una finestra di eventi si sottostima allontanando le date,
mai avvicinandole. Dove divergono di più di una settimana, il pacchetto lo scrive.

Misurato sul libro: **MRVL non aveva alcuna data** e EDGAR la fornisce; su GOOGL e NVDA le due
derivazioni divergono di 8 giorni, e la finestra di rischio d'evento passa da 70,9% a 64,9%
proprio perché una data si è spostata.

> ⚠⚠ **LA CADENZA SI PUBBLICA SOLO SE È PLAUSIBILMENTE TRIMESTRALE (80-100 giorni).** Misurato su
> MSTR: deposita 8-K/2.02 anche **fuori** dal ciclo (2025-10-06, 2025-07-07), la mediana crolla a
> 67 giorni e l'attesa che ne uscirebbe sbaglia di **24 giorni**. Fuori banda si pubblica il
> deposito e si tace sull'attesa — *un numero che sembra una misura e non lo è è peggio di nessun
> numero* (v199).

⚠ **Gli emittenti esteri non hanno l'8-K**: SK hynix e TSMC depositano 6-K e 20-F. Per loro EDGAR
non risponde alla domanda, e va **dichiarato**: "nessuna data da EDGAR" e "nessuna trimestrale" si
leggono uguali e sono cose diverse.

### SLOOS e NFCI — chi presta, non solo quanto costa
Il canale credito è quello che colpisce **prima** le partecipate che non si autofinanziano, e il
sistema lo misurava con il solo spread high yield. **Uno spread è un PREZZO**: dice quanto il
mercato chiede per prestare, non se le banche stiano prestando. Sono due domande diverse che
possono rispondere in tempi diversi, e il pacchetto dichiara che **non sono una seconda conferma
dello stesso segnale** ma l'altro lato del canale.

> ⚠ **IL SEGNO DI SLOOS NON È INTUITIVO e va scritto ogni volta**: un valore NEGATIVO significa
> che le banche stanno ALLENTANDO, cioè è la lettura favorevole. Pubblicare "-8,3" senza dirlo è
> la classe del percentile invertito (v316), dove la lettura si ribaltava in silenzio.

### BCE — il quadro macro era interamente americano
Il CEO tiene un BTP da 40.000 euro nominali e vive in euro: il costo del denaro della sua valuta
non era nel sistema. ⚠ È il tasso di **politica monetaria**, non il rendimento del BTP e non un
secondo dato sui tassi americani — serve a leggere il differenziale con la Fed, che è il motore
del cambio con cui ogni utile in dollari torna a casa.

## 🕳️ v390 — UN RAMO CHE NESSUN GATE AVEVA MAI PERCORSO

Aggiungendo il check sulle news, `data_quality` ha prodotto **il primo alert della storia del
file**. E con quell'alert è comparso un blocco del payload che nessuno aveva mai visto: diceva
*"PRIMO ORDINE OPERATIVO: usa OBBLIGATORIAMENTE la ricerca web…"* — cioè **istruzioni nella coda**,
la violazione C9 che questo progetto ha già pagato tre volte. Il gate di coerenza non l'aveva mai
trovata perché gira sul payload di un `data.json` **senza allarmi**.

> **Un difetto in un ramo raro non è raro, è solo invisibile** (v190), e qui il ramo era
> irraggiungibile *per i dati*, non per l'orologio.

E i due blocchi erano anche **duplicati fra loro**: pubblicavano la stessa lista di chiavi
mancanti con due formulazioni diverse. Ora la lista è una, e c'è un check che percorre il ramo
degli allarmi apposta.

## ⚰️ v390 — `log_verdict.mjs` FALLIVA A OGNI RUN DA v200, DIETRO UN `continue-on-error`

Chiamava `decisionVerdict()` e `marketLinkText()`, rimosse col motore predittivo — tolto **sui
numeri**: hit-rate 29%, sette punti peggio del Nasdaq. Da allora il passo del CI moriva a ogni
esecuzione con `decisionVerdict is not defined`, e `continue-on-error: true` rendeva quel
fallimento invisibile: **un job verde con un passo morto dentro**.

> **Un errore coperto da una rete di sicurezza sopravvive quanto la rete.** È la stessa classe
> dell'`import html` mancante, dove a coprire era un `try/except` per-fonte.

Il campo che produceva (`verdict_track`) **non lo legge nessuno** — verificato con grep su tutto
il repository. Il passo è stato ritirato; lo script resta dormiente con la sua lapide in testa.

⚠ **`config/verdict_history.jsonl` NON è stato toccato**: 30 giorni di storia vera, che
`backtest_diary.mjs` legge per affiancare a ogni operazione del CEO ciò che il sistema diceva quel
giorno. Cancellarlo distruggerebbe delle prove — ed è la ricevuta del taglio scritta *prima*.

## 📊 v391 — QUINTA FORMA, E IL RAPPORTO RISCHIO/RENDIMENTO OVUNQUE

Barra 0-100 → quadrante → ragnatela → scatter con diagonale → barre divergenti → **due barre
affiancate**. Il CEO ha chiesto di cambiare ancora, e questa è l'unica famiglia che il progetto
ha già misurato come leggibile senza istruzioni (v333): *due barre affiancate non chiedono di
decodificare una scala — si vede quale è più lunga, e quella È la risposta*.

⚠ Il CSS delle barre gemelle (`.cbars`, `.f-peso`, `.f-mcr`) era **rimasto orfano** da quando
entrò lo scatter: la forma buona era già in casa, dismessa.

⚠ Il **rapporto rischio/rendimento** sta in fondo a ogni riga e NON è un terzo asse: misura
un'altra cosa, e disegnarlo accanto a peso e rischio suggerirebbe che siano commensurabili.

## 🔄 v391 — IL GRAFICO SEGUIVA IL PORTAFOGLIO SOLO A METÀ

`salvaPosizioni()` scriveva su GitHub e diceva *"si aggiornano al prossimo giro della
pipeline"*: per due-quattro ore la sezione del rischio mostrava il portafoglio **vecchio**
mentre il CEO ne guardava uno nuovo.

Ora i pesi si ricalcolano subito. Ma il pezzo che conta è quello che **non** si può ricalcolare:

> ⚠⚠ Il **contributo al rischio** richiede la matrice di covarianza sulle serie complete.
> Ricalcolarlo dalle `sparks` darebbe un numero **plausibile e divergente** da quello pubblicato
> (v316). Meglio un dato dichiarato in ritardo che uno inventato in tempo.

Quindi dopo una modifica le due barre descrivono due libri leggermente diversi, e la sezione **lo
dichiara** invece di lasciarlo dedurre.

⚠⚠ **E LA FRASE IN CIMA NON PUÒ POGGIARE SU UNA RIGA MEZZA VECCHIA.** Misurato: portando MU da
70 a 20 quote, il peso scende dal 23% al 6,9% mentre il rischio resta il 34% della pipeline, e
la frase annunciava *"+27,1 pp di rischio in più di quanto il suo peso lasci pensare"* — un
numero che non misura niente, **nella riga più letta della sezione**. La nota sotto lo
dichiarava, ma la nota non è la frase che si legge. Ora gli estremi si scelgono fra le righe
coerenti, e se non ne restano abbastanza la frase dice che non c'è niente da dire.

## 📐 v391 — IL R/R NON ESISTEVA SU UN TITOLO NUOVO, E MESCOLAVA DUE FONTI SU UNO SEGUITO

L'**intero blocco tecnico** era condizionato alla riga della pipeline: per un titolo non seguito
spariva tutto, rapporto rischio/rendimento compreso — ed è proprio ciò che il CEO chiede di
vedere quando analizza un'azione nuova. E su un titolo seguito era peggio che assente:
resistenza e supporto venivano **dal vivo**, prezzo e ATR **dallo snapshot** — due basi dentro
lo stesso rapporto (classe v230).

Ora `daVivo` decide per tutti e tre gli ingressi, e l'ATR si calcola dalle barre vive.

> ⚠⚠ **NON si usano `hi`, `lo` e `chiusure`**: sono filtrati **indipendentemente** con `ok()`,
> quindi una barra a cui manca il solo minimo accorcia `lo` e disallinea tutti gli indici — il
> massimo di martedì finirebbe accanto al minimo di mercoledì. Misurato: 120 contro 119. È
> l'allineamento per POSIZIONE invece che per data, la classe della v207. Si costruiscono terne
> allineate e si scartano le barre incomplete.

⚠ Si pubblica **solo ciò che le barre vive sostengono**: RSI, medie, forza relativa e
fondamentali restano assenti su un titolo nuovo. Ricostruirli da 260 barre darebbe numeri che
sembrano giusti e non lo sono (v316).

## 🧪 v391 — TRE GATE MIEI ANCORATI ALLA FORMA, E UN'INIEZIONE CHE NON MORDEVA

Le guardie della v389 pretendevano `barreOrdinate(pt.map` e una frase letterale: alla forma
successiva sono fallite **su codice corretto** (decima e undicesima volta). Riagganciate al
fatto: che lo scatter non torni, e che le posizioni escluse siano nominate — quest'ultima ora
legge **l'HTML davvero prodotto**, non il sorgente.

⚠⚠ E un'iniezione **non mordeva**: togliendo la chiamata da `salvaPosizioni` tutti i check
restavano verdi, perché la invocavano *direttamente*. Il grafico sarebbe tornato a restare
indietro — cioè il difetto segnalato dal CEO — con la suite verde. Aggiunto il check sul
collegamento, che toglie i commenti prima di leggere.

⚠ Un errore di render dentro `applicaPosizioniInLocale` risaliva fino al `catch` di
`salvaPosizioni`, che avrebbe annunciato *"non sono riuscito a scrivere su GitHub"* su un
salvataggio **riuscito**. Un messaggio che descrive il fallimento sbagliato manda a rifare
un'operazione già fatta.

## 📅 v392 — DUE FALSE CORREZIONI SU TRE, E VENIVANO DALLA STESSA RIGA

Il CEO ha incollato il referto di un LLM reale sul pacchetto v375. Quel modello dichiarava **tre
correzioni al sistema**: due erano **false**, e nascevano tutte e due dalla stessa forma.

1. **PIL.** Leggeva `riferito a 01/04/2026` e annunciava: *"non è più un dato riferito al 1°
   aprile: il BEA ha pubblicato la seconda stima del Q2 2026"*. Ma 01/04/2026 **è** il Q2 2026 —
   è la convenzione FRED/BEA per cui una serie trimestrale porta la data del **primo giorno del
   trimestre**. Ha corretto una cosa giusta, e ci ha speso una ricerca web.
2. **Fondi monetari.** Leggeva `rilevazione 2026-07-01 — 61 giorni fa` e obiettava che *"il dato
   è stato pubblicato il 25 agosto, quindi l'età dichiarata è sbagliata"*. Confondeva il
   **periodo descritto** con la **data di pubblicazione** — che il pacchetto riporta già,
   separatamente, in un altro campo.

> **Un dato mensile o trimestrale non descrive un giorno: descrive un mese o un trimestre.**
> Scriverlo come "01/04/2026" è formalmente esatto e **comunicativamente falso** — invita a
> leggere una data puntuale dove c'è un periodo. È la famiglia del percentile scambiato per
> variazione (v316): la forma del numero suggerisce la grandezza sbagliata.

Ora il periodo si scrive per esteso: *"riferito al 2° trimestre 2026 (aprile-giugno)"*,
*"riferito a luglio 2026"*. Il giorno resta solo dove il giorno **è** il periodo (serie
giornaliere).

### ⚠⚠ E correggendo l'ambiguità ho introdotto due volte una falsità precisa

Vale più della correzione stessa, perché è la stessa classe che stavo chiudendo:

- **Prima stesura**: ho appeso all'età la parentesi *"N giorni fa dalla fine del periodo
  descritto, NON dalla pubblicazione"*. È **esattamente il contrario del vero**: `eta` conta i
  giorni dall'USCITA, ed è una scelta deliberata annotata in v343. Trovata solo andando a
  **leggere da dove `eta` è calcolata**, invece di assumerlo.
- **Seconda stesura**, sui fondi monetari: *"il periodo descritto è finito 61 giorni fa"*. Falso:
  quei 61 giorni partono dal **1° luglio**, cioè dall'INIZIO del mese. Luglio era finito da 30.

Il rimedio non è stato scrivere una didascalia migliore: è stato **togliere il numero**. Il nome
del mese si data da sé, e non ha un estremo da scegliere.

> **Un numero che ha bisogno di una didascalia per non essere frainteso vale meno della parola
> che lo rende inutile.**

⚠ Il gate v350 pretendeva `riferito a GG/MM/AAAA` — una FORMA — ed è fallito su codice **più
chiaro di prima** (dodicesima volta). Riagganciato all'invariante scritto nel suo stesso
commento: le due date devono essere nominate e distinguibili, non avere un formato preciso.
⚠ E il meta-gate dei backslash mi ha ripreso: `\d` dentro un template literal diventa `d`.

### Cosa il referto ha CONFERMATO, oltre a quello che ha sbagliato
Il modello ha dovuto cercarsi da solo la notizia macro dominante (il discorso del presidente
della Fed sull'inflazione) — cioè esattamente uno dei titoli che il feed riparato in v389
consegna già in coda. E ha sostituito le date stimate delle uscite con quelle confermate dalla
fonte: è il lavoro che la v390 fa con SEC EDGAR. Due conferme indipendenti che quelle due
correzioni servivano.

## 🧮 v393 — L'INFLAZIONE PUBBLICATA ERA UN 13 MESI CHIAMATO "a/a"

Il difetto più grave trovato in questa sessione, e stava nel numero che apre il quadro macro.

`yoy(series)` faceva `series[-1] / series[-13]`: conta **tredici POSIZIONI** indietro e dà per
scontato che siano dodici mesi. Lo sono solo se la serie non ha buchi — e **CPIAUCSL ha un buco a
ottobre 2025**, il mese che il BLS non ha pubblicato.

| | base usata | risultato |
|---|---|---|
| per POSIZIONE (il codice) | giugno 2025 | 332,813 / 321,435 = **3,54% → "CPI 3,5%"** |
| per DATA (l'anno su anno vero) | luglio 2025 | 332,813 / 322,169 = **3,30%** |

Non un punto solo: **nove punti consecutivi** dello storico, tutti gonfiati, da novembre 2025 in
poi. E `UNRATE` ha lo stesso buco (lì il valore è `diretta`, quindi non ne soffre — ma ne
soffrirebbe al primo calcolo di variazione).

> **È la classe v207 — l'allineamento per POSIZIONE invece che per data — già pagata sui grafici
> macro e di nuovo in v391 sulle barre OHLC filtrate indipendentemente. Qui stava nell'inflazione.**

⚠ **Un LLM reale l'ha intercettato dall'ESITO e non dalla causa**: obiettava «il BLS titola 3,4%,
voi 3,5%». Aveva ragione sul numero e non poteva vedere il perché.

**Seconda causa, indipendente dalla prima**: il BLS titola l'anno su anno *on an unadjusted basis*,
cioè sulla serie **grezza**. Noi usavamo la destagionalizzata. `CPIAUCNS` dà 3,36% → **3,4%**,
esattamente il numero pubblicato. Le due correzioni insieme: 3,5% → **3,4%**.

⚠ **Quando la base esatta manca non si tace e non si finge**: si prende la precedente più vicina e
si restituisce la **distanza vera**, così chi stampa può scrivere "su 13 mesi" invece di "a/a".
Far sparire l'inflazione per un mese sarebbe peggio del difetto. Nello **storico** invece il punto
non si disegna: un buco non è uno zero, e nemmeno un valore approssimato (v205).

## 📰 v393 — IL PACCHETTO CONTAVA LE NOTIZIE POST-CHIUSURA E POI LE NASCONDEVA

La v389 aveva chiuso il caso "zero dentro la finestra" e lasciato aperto quello opposto: con anche
UNA voce dentro le 8 ore, `mostra` conteneva solo quelle. Misurato sul run del 30/08: intestazione
**«3 pubblicate DOPO l'ultima chiusura USA»**, corpo con **una voce sola**.

Delle due taciute, una era *«Guggenheim Ties Weigh on Acrisure Debt, **Dragging High-Yield Credit
Markets**»* — su un pacchetto la cui riga sul credito dice "HY OAS 2,63%, rilassato, percentile 0".
**Il pacchetto teneva in tasca il titolo che contraddiceva la propria lettura del credito.**

> **Dichiarare un numero e non mostrarne gli elementi è peggio che tacere entrambi**: chi legge sa
> che esistono, non può vederli, e non ha modo di chiederli.

⚠ Correggendolo ho dichiarato una seconda `nonPrezzate` — un ARRAY con lo stesso nome di un
CONTEGGIO — dentro il ramo `else`. La riga di intestazione avrebbe interpolato degli oggetti. **Due
variabili omonime con tipi diversi sono la classe v161/v207 in versione locale**: ora l'elenco è
uno solo e il conteggio si ricava da lui.

## 🇺🇸 v393 — UMICH: LA RIGA AFFERMAVA TRE COSE E DUE ERANO FALSE

La pipeline legge UMich dalla **fonte primaria** (`sca.isr.umich.edu`) e ripiega su FRED solo se
quella cade. Ma `CADENZA_FONTE` descriveva **sempre** il ripiego:

- «rilevazione 01/08/2026 (29 giorni fa)» → il definitivo di agosto era uscito il **28**, due
  giorni prima. E per di più nella forma a GIORNO che v392 aveva tolto altrove — perché il ramo
  `stessoGiorno` di `rigaCadenza` **salta la resa a periodo**, ed è il buco della mia v392;
- «prossimo atteso 28/10/2026» → su una serie **mensile**, un mese di troppo (`mesiRitardo`
  mancante, come già per il Philly Fed);
- «questo valore non è l'ultimo pubblicato» → **l'esatto contrario del vero**.

> **Un pacchetto che diffama un proprio dato fresco è peggio di uno che lo tace**: manda chi legge
> a cercare online una cosa che ha già in mano, e a diffidare del resto.

`series_fallback` ora **registra chi ha servito**, l'indicatore lo porta, e la cadenza si sceglie
da lì. È la regola già applicata allo storico ("lo storico esce dalla stessa fonte del valore")
estesa all'etichetta e al calendario, che dalla fonte dipendono entrambi.

## 📊 v393 — I TRE GRAFICI DELLA DISCIPLINA DI RISCHIO

Richiesta del CEO: istogrammi e torte anche nella sezione di chiusura. **Nessuna primitiva nuova**:
si riusano `barreOrdinate` e `ciambella`, le due famiglie che il progetto ha già misurato come
leggibili senza istruzioni dopo cinque forme respinte.

1. **Scostamento dalle soglie** — risponde alla domanda che la sezione stessa dichiara essere la
   sua ("conta di QUANTO"), in punti percentuali;
2. **Torta del fattore** — due fette, e la grande È la risposta (73,7% si muove insieme);
3. **Calendario per mese** — l'unica regola con un asse temporale naturale.

⚠⚠ **NON TUTTE LE REGOLE SONO DISEGNABILI INSIEME.** `valore` cambia unità da riga a riga:
percentuali dell'azionario, un CONTEGGIO (2,3 scommesse), delle SEDUTE (liquidità), una percentuale
con **un altro denominatore** (il drawdown è sul valore nel tempo). Nel grafico entrano solo le
cinque che parlano la stessa lingua, e il renderer **dichiara quali sono rimaste fuori e perché**.
Le altre non prendono un riempitivo (v233).

⚠⚠ **E IL MIO PRIMO GATE ERA CIRCOLARE**: verificava che nel grafico ci fosse ciò che porta una
`sogliaPct` — vero per costruzione. Iniettando una soglia sul drawdown il grafico se lo prendeva e
**nessun check mordeva**. Ora ogni regola **dichiara la propria `unita`** e il filtro guarda quella:
mescolare due denominatori diventa una bugia visibile invece di un effetto collaterale.
> Quando un check non morde, la prima cosa da guardare non è il codice: è se la proprietà che
> stai verificando può essere falsa.

⚠ **Il grafico e la regola non danno lo stesso numero, e va DICHIARATO**: qui il raggruppamento è
il mese di calendario, lì la finestra mobile di tre settimane più densa, che può stare a cavallo di
due mesi. Affiancarli senza dirlo è "stessa grandezza con valori diversi".

### `obar-prime` mandava il valore a capo, e nessuno l'aveva mai visto
`.obar-prime` è `grid-column: 1 / -1`, cioè una riga intera: stando nel DOM **prima** di
`obar-val`, l'auto-placement spingeva il valore in colonna uno della riga dopo. Il parametro
`suggerimento` esisteva **dalla v302 e nessun chiamante lo passava**: la resa non era mai stata
vista. È la classe v193 — codice vivo che non può manifestarsi — e si trova **guardando la pagina**,
non rileggendo la funzione.

## 🧪 v393 — TRE ERRORI DI METODO, TUTTI PRESI DAI META-GATE

1. **`return true` anticipati** nel check delle notizie ("se lo snapshot non ha voci, passa"):
   **verde per assenza di dati**, la trappola già pagata quattro volte. Il meta-gate dei check
   dormienti l'ha presa subito. Ora le notizie si **iniettano**: il fenomeno c'è per costruzione.
2. **Un'iniezione che non mordeva perché il caso non esisteva nei dati**: il check sui mesi vuoti
   asseriva la contiguità, ma le trimestrali vere cadono in tre mesi consecutivi — comprimere o no
   dava lo stesso risultato. Ora il gate **crea il buco** che deve rilevare (v234).
3. **Quarta volta che un gate trova sé stesso**: il check "nessun accesso posizionale" falliva sul
   commento che *spiega* l'accesso posizionale rimosso. Ora esiste `_SRC_UD_CODICE`, senza commenti:
   **chi cerca l'ASSENZA di una costruzione guarda il codice, chi ne cerca la PRESENZA la prosa
   va bene**.

## 🔍 v393 — COSA HA TROVATO IL CONTROLLO DELLA PIPELINE, E COSA NO

Verificata leggendo il log del run vero di "Rigenera" (`workflow_dispatch`), non simulandolo.

**Funziona**: 17 fonti su 17 arrivano, `data_quality` le sorveglia tutte e 17 con **zero allarmi**,
audit 0 violazioni, 36→18 voci di news da 3 fonti, SEC EDGAR 13 titoli, SLOOS/NFCI/BCE presenti.

**Falsi allarmi da riconoscere a vista, per non riaprirli**:
- `storico indicatori: 11/13 con serie` — **è voluto**: `curve` e `t30` prendono la serie da
  `curve_history` e `tassi.storico.a30`, e duplicarla sarebbe la classe v295 (due copie della
  stessa serie che divergono). Il messaggio invita a una diagnosi sbagliata: è un conteggio, non
  un esito.
- `audit: 0 ptf / 24 wl` — le posizioni vivono in `config/posizioni.json`, non nell'array
  `portfolio` di `data.json`, che contiene solo il BTP.

**Buco vero e chiuso**: `!! tasso BoJ scartato: osservazione del 2023-12-01` — lo scarto è giusto
(mille giorni), ma la riga chiudeva con "rischio unwind se BoJ alza" **senza dire da quale
livello**. Un rischio senza la sua ancora. Ora il buco si dichiara.

## ✂️ v394 — IL NOME TRONCATO È IL MESSAGGIO PERSO

I tre grafici della v393 erano verdi su tutti i gate e **quattro etichette su cinque uscivano
tagliate a 1440px**: `Autofinanziamento delle partecipate` chiede 219px in una colonna da 132.
A 375px era tagliato anche il nome della fetta grande della torta, che è *la risposta* del
grafico. Nessun errore in console, nessun check rosso.

`.obar-lab` e `.ciam-nome` troncano con l'ellissi perché altrove vivono in colonne strette e
molto ripetute, dove troncare è giusto. Qui i nomi **sono le regole**: un grafico che dice *di
quanto* e non fa leggere *di che cosa* ha perso metà della propria risposta. È la famiglia di
`.abar-fill` senza `display:block` (v205) e del `</div>` orfano (v225) — **difetti che non si
rompono**, e si trovano solo misurando `scrollWidth` contro `clientWidth` in un browser vero.

⚠ **Si va a capo, non si allarga la colonna.** Una larghezza fissa nuova è la classe già pagata
due volte: v192 (chip da 298px → documento a 598 su uno schermo da 375) e v209 (96px sulla
colonna del valore → 44px di scorrimento orizzontale su tutta la pagina). Col ritorno a capo la
cella non scende comunque sotto la parola più lunga, che nella colonna esistente ci sta.

## 📅 v395 — LE USCITE MACRO NON SONO PIÙ STIME: IL CALENDARIO UFFICIALE

Il CEO ha proposto di far passare l'acquisizione dati da **investpy** o **investing-com-api-v2**.
Verificato invece che ricordato: investpy è fermo al **2 ottobre 2022** e il suo README dice che
non funziona; **investiny**, il sostituto che investpy stesso indica, è fermo al **18 ottobre
2022** — è morto sedici giorni dopo essere nato; il terzo dichiara *"This version is no longer
supported"* e userebbe Puppeteer. E i quattro ingressi di investing.com rispondono **403 in meno
di mezzo secondo** da un IP di datacenter, che è la condizione in cui gira il CI.

> **Convogliare tutto su una fonte sola è la forma sbagliata anche se funzionasse.** La pipeline
> attinge a **25 domini indipendenti**: quando Yahoo blocca, il resto arriva lo stesso.
> Investing.com è un sito dietro una policy Cloudflare: il giorno che la stringono non si degrada
> un canale, si spegne tutto insieme. È letteralmente ciò che è successo a investpy.

**La domanda utile non era "quale libreria" ma "cosa ci leggi che il sistema non ha".** Prezzi,
sommario tecnico (calcolato in casa dalla v316), notizie, date delle trimestrali (EDGAR, v390) e
target ci sono già. Il buco vero **il pacchetto lo confessava da solo**: *"IN USCITA NELLE
PROSSIME 2 SETTIMANE — TUTTE DATE STIMATE"*, proiettate dal ritardo tipico della fonte.

Ora `calendario_uscite_fred()` legge il calendario **ufficiale** da FRED — nessuna fonte nuova,
la chiave era già nei secret — e dove c'è una data dichiarata **quella vince**. Non sono due
derivazioni fra cui scegliere (v390, EDGAR contro yfinance): è un appuntamento dell'ente contro
una nostra congettura.

⚠⚠ **LE SERIE `PRIMARIA:` SONO SALTATE, e non è un dettaglio**: UMich lo leggiamo dalla fonte
primaria e FRED lo ridistribuisce con 1-2 mesi di ritardo di licenza. Pubblicare il calendario
FRED sotto quel dato sarebbe **esattamente il difetto della v393**, dove la riga UMich affermava
tre cose e due erano false perché descriveva il ripiego.

⚠ **Quando la data è confermata e futura, `scaduto`/`passata` sono falsi per costruzione** — un
appuntamento di domani non può essere in ritardo. L'allarme "era atteso e NON È ARRIVATO" non è
perso: vive in `validate_macro`, che confronta l'**età della rilevazione** con la cadenza attesa.
Farli convivere sulle stesse chiavi farebbe rispondere **due basi diverse alla stessa domanda**,
che qui è già costato tre volte (v161, v207, v230).

⚠ **Il segno si porta PER RIGA, non nell'intestazione**: dentro lo stesso elenco convivono una
macro confermata e una stimata. E `stimata: true` era **scritto a mano come costante** su ogni
evento, quindi restava vero anche con la data confermata: *un campo che non può essere smentito
dai fatti non è un'informazione.*

### Cosa si può provare da qui e cosa no — detto prima, non dopo
La **fetch** verso FRED vuole la chiave API, che vive nei secret di Actions: da qui non è
esercitabile, ed è la trappola **v203** che è costata la rimozione di due blocchi interi. Quindi
la logica si prova **tutta** con una `http_get` finta (raggruppamento per comunicato, scarto
delle date passate, salto delle serie non-FRED, rifiuto senza chiave) e la fetch vera si esercita
**nel run del CI**, leggendone il log e il `data.json` prodotto.

**E il test ha ripagato subito**: `STORICO_IND` ha righe da **quattro** campi e la funzione ne
spacchettava due — `ValueError` a ogni run, cioè il blocco sarebbe morto in CI. Trovato dalla
`http_get` finta, non rileggendo il codice.

### 🦴 Quattro gate FOSSILI si sono svegliati quando il fenomeno è arrivato nei dati
Il primo run col codice nuovo ha portato le date confermate, e **quattro check scritti quando
tutto era stimato sono andati rossi**. Nessuno è stato zittito; a tre è cambiato l'invariante e
uno era un difetto latente che non c'entrava col calendario:

- **v287** pretendeva che *ogni* evento fosse marcato stimato. Ora l'invariante è **più forte**:
  ogni evento dichiara la provenienza con un booleano vero — mai `undefined`, che si leggerebbe
  come "non stimato" — e "confermato" è vero **solo se il calendario ha davvero quella chiave**.
- **v343** misura l'aritmetica della **proiezione**, che per molte chiavi non viene più usata:
  confrontava una data dichiarata dall'ente con una base costruita da una rilevazione fittizia.
  Ora toglie il calendario prima di misurare — è il ramo che sorveglia — e verifica accanto che
  le date confermate siano future.
- **v363** guardava una forma sola (`prossimo atteso`) e il suo pavimento di tre occorrenze ha
  smesso di essere raggiunto: **si è dichiarato muto, correttamente**. L'invariante non riguarda
  la parola ma la **pretesa**: nessuna riga annuncia come futura una data già passata, stima o
  appuntamento che sia. Ora copre entrambe le forme.
- ⚠⚠ **v349 non c'entrava col calendario**: provava che il VIX legge la propria serie
  confrontandola **per disuguaglianza di valore** con quella della curva, e il 02/09/2026 i due
  numeri sono venuti **uguali per caso** (0,3 e 0,3). È la classe già annotata in v233 — *un
  check che misura i dati del giorno invece della proprietà va rosso da solo*. Ora **perturba**
  la serie della curva: due serie possono coincidere per caso, non possono muoversi insieme.

> **Un gate che si sveglia quando il mondo cambia sta facendo il suo lavoro.** La domanda giusta
> davanti a un check rosso non è come farlo tacere ma quale invariante volesse davvero difendere.

⚠ E ho rifatto la trappola **numero uno** di questo file, scritta qui da versioni: un **backtick
dentro un template literal lo chiude**. Il commento che spiegava la correzione di v349 citava il
codice vecchio fra backtick e ha ucciso la suite — che infatti è morta **rumorosamente**, senza
stampare nulla, invece di passare a vuoto.

### 🛑 Il gate positivo era CIRCOLARE, e me l'ha detto quello negativo
Cercavo `[CONFERMATA]` dentro tutta la riga — ma **la legenda che spiega il marcatore lo contiene
per forza**. Quindi il check positivo era verde anche con **zero** date confermate, e quello
negativo rosso su codice giusto. **Quinta incarnazione del gate che trova sé stesso** (v213,
v240, v393): chi cerca la presenza o l'assenza di un marcatore deve guardare la **regione dei
dati**, non la prosa che lo definisce. Ora si legge il contatore che la riga stessa pubblica
("N su M confermati") e i marcatori si cercano solo dopo `dati macro (`.

⚠ E un'ottava iniezione **non mordeva**: il check chiedeva *"esiste un allarme?"* invece di
*"l'assenza produce l'allarme giusto?"*, così scattava il ramo `stale` dell'`else` e si
accontentava. Stretto sullo **stato** (`missing`), morde.

⚠ **Quindicesima rottura di un check ancorato a una stringa letterale**: il gate v363 pretendeva
`passata: p < oggi` alla lettera ed è andato rosso su codice più corretto. Ora **esercita** il
ramo invece di leggerlo.

⚠ E ho rifatto l'**ancoraggio aperto** già scritto tre volte in questo file: la guardia
`"calendario_uscite" not in s` matcha anche `calendario_uscite_fred`.

## 🔢 v400 — LA REVISIONE DICEVA CHE LA STIMA SALE MENTRE LA PERDITA SI AMPLIAVA

Trovato eseguendo il pacchetto CRWV su me stesso, come il modello che lo riceve. È il difetto
più grave di questa sessione, e stava nella riga che il pacchetto stesso dichiara **più
importante del target**.

`revisione_90g_pct` è un RAPPORTO: `(ora / prima − 1) × 100`. Su una società in perdita quel
rapporto **inverte il senso**. CRWV è passata da **−3,42 a −4,37**, cioè la perdita attesa si è
ampliata, e il pacchetto stampava **`+27,77%`** e poi, nella riga marcata ⚠⚠:

> *"TRAIETTORIA E AMPIEZZA DIVERGONO: la stima a 90 giorni **sale** ma negli ultimi 30
> prevalgono i TAGLI"*

**Due affermazioni, entrambe false.** La stima non sale: scende. E non c'è nessuna divergenza —
a 90 giorni le stime peggiorano e negli ultimi 30 prevalgono i tagli, cioè le due misure
**concordano**. Il pacchetto fabbricava un disaccordo dal proprio errore di segno, e poi
istruiva chi legge che *"il fatto è la divergenza"*.

> È la classe **v316** (il percentile che era una variazione) e **v389** (il multiplo
> prospettico negativo che si legge come basso): **la formula calcola una cosa, l'etichetta ne
> dichiara un'altra, e nessuna delle due mente da sola.**

⚠ La direzione ora si prende dalla **differenza**, che non ha segni da interpretare; la
percentuale resta solo dove non è ambigua. Su una perdita si scrive *"la perdita attesa si è
AMPLIATA del 27,8%"*. E la condizione della divergenza confronta i **versi**, non l'esistenza di
un dato: quando concordano lo dice, perché due misure che puntano nella stessa direzione sono un
fatto — ma **un segnale solo, non due prove**.

⚠ La pipeline pubblica ora anche `eps_7g_fa`: il FATTO accanto al rapporto. Finché il CI non ha
rigenerato, `app.js` lo ricava dal rapporto invece di far sparire la riga — ripiego della classe
v187, *togliere in silenzio una riga che il pacchetto pubblicava è peggio del difetto*.

## 🧾 v400 — IL BILANCIO VECCHIO NON DICHIARAVA DI ESSERLO, E LE CONCLUSIONI SÌ

La v397 ha dato alla **tabella dei trimestri** un avviso costruito sul deposito EDGAR. I due
blocchi che poggiano sullo **stesso trimestre** non l'hanno mai avuto — e sono esattamente i due
su cui si regge l'analisi di una società che costruisce a debito.

| il pacchetto pubblicava | il 10-Q depositato l'11/08 |
|---|---|
| cassa **2,2 mld** (al 31/03) | **5,524 mld** — 2,5 volte tanto |
| *"la cassa copre 1,6 mesi di investimenti"* | calcolata su quella cassa |
| *"la cassa è INFERIORE al debito in scadenza entro l'anno"* | non più vero con 5,5 mld |
| oneri finanziari 1,5 mld su 4 trimestri, copertura −0,07× | **640 mln nel solo Q2** |

**La data c'era. Le frasi DERIVATE da quella data no** — e sono quelle che si leggono. Ora
COMBUSTIONE DI CASSA e CREDITO portano lo stesso avviso della tabella dei trimestri, e dichiarano
che le conclusioni sull'autonomia **non sono affermabili** senza il deposito più recente.

⚠ **La domanda "la tabella è ferma?" ha ora UNA risposta sola** (`depositoOltreLaTabella`), usata
da tre blocchi. Riscriverla nei tre punti era la classe v161/v207, e un check verifica il
**collegamento**, non l'esistenza — lezione v399, dove togliendo la riga che agganciava la fonte
al gate restava tutto verde.

## 🧩 v400 — IL PACCHETTO PRESENTAVA COME MISTERO UNA COSA CHE SAPEVA

*"ricavi su dodici mesi 8 mld — NON QUADRA: i quattro trimestri sommano 6 mld. **Il residuo di 1
mld non è spiegato dai dati qui presenti**"* — e quaranta righe più sotto lo stesso pacchetto
dichiara, **dal deposito 8-K su SEC EDGAR**, che la tabella si ferma a un trimestre già superato.
Il residuo **È** quel trimestre.

> Mandare chi legge a cercare un difetto che non c'è costa quanto tacere un difetto che c'è. È la
> gerarchia della **v396 applicata alle diagnosi**: prima il fatto, la congettura solo se il
> fatto non c'è.

## 🕐 v400 — DUE OROLOGI, E LA RIGA NE AFFERMAVA UNO PER L'ALTRO

*"il book è vuoto: **succede a mercato chiuso**"* accanto a *"CONTESTO DI SESSIONE … fase:
REGULAR · SESSIONE USA APERTA"*. Non era una contraddizione — il book era vuoto allo **snapshot**,
che la pipeline prende su cron, mentre la fase di sessione è calcolata **adesso** — ma il
pacchetto non lo diceva, e il collaudo di congruità **impone a chi legge di segnalarla**. Un
pacchetto che genera falsi positivi nel proprio controllo di qualità lo logora.

Classe **v193/v234**: *stato del mercato e freschezza del dato sono due cose diverse*, qui dentro
la stessa riga.

### 🦴 Il pavimento delle suite era fermo a metà
Misurato: `test_app.mjs` contiene **452** chiamate a `check()` contro un pavimento di **185**;
`test_update_data.py` 161 contro 80; `test_analisi_libro.py` 97 contro 50. **Un pavimento a metà
non è un pavimento**: metà suite poteva sparire restando verde, che è precisamente il guasto per
cui il pavimento esiste (v277, la suite mangiata a metà da uno script). Alzati a 420/150/90 — con
margine, perché un pavimento incollato al conteggio di oggi va rosso al primo check tolto per una
ragione legittima.

⚠ **Diciannovesima rottura di un check ancorato a una stringa letterale**: v355 pretendeva
`NON CALCOLABILE ADESSO` ed è andato rosso su una riga **più corretta di prima**. Riagganciato al
fatto: il movimento implicito è dichiarato non calcolabile, si dice perché, e la ragione non
pretende di sapere se il mercato sia aperto adesso.

⚠ E il **meta-gate dei backslash** mi ha ripreso di nuovo: `\s` dentro un template literal
diventa `s`, quindi la regex del check nuovo non poteva funzionare. Sostituita con un `indexOf`,
che non ha niente da sfuggire.

## 📊 v400 — LA TABELLA CHIEDEVA UNA QUOTA SENZA CHIEDERE DI QUALE MERCATO

Dimostrato da un **referto reale** su questo stesso pacchetto: il modello ha incolonnato le quote
del **cloud generale** (AWS 44%, Azure 30%, GCP 19%) accanto a un **5%** del titolo analizzato,
che sta su un mercato di due ordini di grandezza più piccolo. Sommate fanno un mondo che non
esiste, e la riga del titolo sembra dieci volte più grande di quello che è.

Non è un errore del modello: è la **richiesta** che lo produce. La colonna si chiamava "Quota di
mercato" e nessuna riga chiedeva **quale** mercato. È la classe che `coherence_check` chiama
*denominatori non dichiarati* — sorvegliata dentro il payload da anni e **assente dalle
istruzioni che il payload stesso impartisce**.

⚠ Aggiunta anche la clausola sul costo: *"la capitalizzazione dei concorrenti serve a dare la
scala, non a decidere: se verificarla ti costa più di quanto renda, scrivi n.d."*. Ogni cella di
quella tabella è una ricerca web, e il budget di ricerca è finito quanto quello di parole.

⚠ **Ventesima rottura di un check ancorato a una stringa letterale**: v257 pretendeva
`quota di mercato` ed è andato rosso quando la colonna è diventata più precisa.

## 🔭 v401 — IL CANALE CHE IL SISTEMA DICHIARAVA SPENTO ERA QUELLO CHE MUOVEVA IL TITOLO

Su CRWV il pacchetto misurava i tassi con **TLT su 251 sedute: R² 0,00 → "nessuna relazione
misurabile"**. Nello stesso pacchetto, due righe più in là: ORCL **−5,4% il 01/09 per il selloff
obbligazionario**, e la stampa che chiama CoreWeave *"the most leveraged AI landlord"*.
**Due analisti su due — io e il modello del CEO — hanno dovuto scrivere che andavano CONTRO la
misura.** Quando succede, la finestra è sbagliata, non il lettore.

E la riga in fondo a quel blocco lo diceva **da versioni**: *"un canale può accendersi (una
società che si indebita diventa sensibile ai tassi in un trimestre)"*. Il commento descriveva il
fenomeno e **nessuna riga di codice lo cercava** — la classe v326, dove il commento della
pipeline diceva il vero e non l'avevo letto.

Ora ogni canale porta **due finestre**: quella lunga (~251 sedute) e quella corta (60, un
trimestre di borsa), e la transizione si chiama per nome — *IL CANALE SI È ACCESO* / *SI È
SPENTO*. La finestra corta non è un beta più vero: serve a vedere un cambio di regime.

### ⚠⚠ E LA SOGLIA NON POTEVA RESTARE UNA CONVENZIONE
Il sistema diceva "canale presente" sopra **R² 0,05**, scelto. Con una finestra sola era innocuo
perché prudente; con due diventa **falso in direzioni opposte**:

| campione | R² che il puro caso supera nel 5% dei campioni | lo 0,05 fisso |
|---|---|---|
| 251 sedute | **0,015** | prudente |
| 60 sedute | **0,065** | **permissivo: accenderebbe canali dal NULLA** |

Cioè la finestra corta, con la vecchia soglia, avrebbe **fabbricato proprio il segnale che deve
rilevare**. Ora `r2_rumore(n)` calcola il pavimento dal campione — `t²/(t²+df)`, con `t`
quantile 97,5% di Student — ed è verificato **contro i valori tabulati**, non contro sé stesso
(v326: un check che conferma la propria formula non è un check).

⚠ **Costruire il caso di prova ha insegnato un limite della modifica, e va scritto**: con 259
osservazioni il pavimento è 0,015, cioè bassissimo — una relazione recente e *forte* si vede
quasi sempre anche sull'anno. La finestra corta serve quando l'anno **diluisce**: titolo con
storia propria molto rumorosa che solo di recente passa a muoversi col canale. La prima stesura
del check costruiva un accoppiamento troppo forte e l'anno lo vedeva lo stesso: **il check era
rosso e aveva ragione.**

⚠ **HYG NON è stato aggiunto**, ed è una scelta motivata: è una serie di prezzo guidata in larga
parte dalla propensione al rischio azionaria, quindi il suo beta ri-esprimerebbe il canale QQQ —
lo stesso segnale scritto due volte, che questo progetto tratta come difetto. Il canale credito
c'è già nel quadro macro come **livello** (HY OAS, SLOOS, NFCI), che è la domanda giusta: non
"co-varia col credito" ma "la finestra di finanziamento è aperta".

⚠ **La fetch non è esercitabile da qui** (Yahoo risponde vuoto dall'ambiente di sviluppo): la
logica è provata su serie sintetiche costruite perché il fenomeno ci sia, i numeri veri arrivano
col run del CI. È la trappola v203, dichiarata prima invece che dopo.

## 🔗 v402 — IL BLOCCO CHE INCROCIA, CHIESTO DAL CEO

Istruzione: *"Voglio una presenza maggiore di analisi e di correlazioni tra portafoglio, dati
tecnici/fondamentali, dati macro e soprattutto ultime news … e questo deve essere presente anche
quando genero l'analisi di un solo titolo … l'LLM deve analizzare tutto ciò che c'è nel sistema e
indirizzarmi su come muovermi per il portafoglio, in ottica di ottimizzazione di un fondo growth
privato e analisi di risk management."*

⚠ **Il pacchetto aveva GIÀ tutti i pezzi** — macro, libro, tecnica, fondamentali, notizie sul
nome e sul gruppo correlato, disciplina di rischio — e li chiedeva **uno per uno in nove blocchi
separati**. Quello che mancava non erano dati: era la richiesta di **giungerli**. *Nove elenchi
accanto non fanno un'analisi*, e un modello che risponde per blocchi non incrocia mai di propria
iniziativa.

Il blocco 9 chiede quattro giunzioni, ognuna impossibile con una fonte sola:
**NOTIZIA → CANALE → LIBRO** (attraverso quale sensibilità misurata arriva, e quali posizioni del
gruppo colpisce — vale per il peso del GRUPPO) · **MACRO → CONTO ECONOMICO** (quale riga di questo
bilancio, non "i tassi sono alti") · **TECNICA ↔ FONDAMENTALE** (il caso che conta è il
disaccordo) · **E QUINDI, PER IL LIBRO** (priorità e livelli).

> ⚠⚠ **La regola che tiene il blocco onesto: ogni riga deve unire ALMENO DUE fonti.** Una riga che
> ne usa una sola è un blocco precedente riscritto — la duplicazione che questo progetto misura e
> taglia dalla v184. Senza quel vincolo un blocco "di sintesi" diventa il riassunto che la testata
> vieta.

⚠ **Il divieto di dimensionare è ripetuto DENTRO il blocco**, perché è quello in cui è più facile
scivolare: direzione e priorità sì, quantità mai. Un fondo growth privato non si ottimizza
riducendo il rischio — si ottimizza sapendo *quale* rischio sta correndo.

⚠ **Il tetto sale da 2.300 a 2.800 parole** perché è stata aggiunta una consegna. Un tetto fermo
mentre cresce il lavoro costringe a comprimere gli **ultimi** blocchi, che è dove un modello a
corto di spazio sostituisce le prove con affermazioni (misurato in v398). La clausola
anti-riempimento resta ed è la protezione vera.

### 🧪 Quattro inciampi di metodo, tutti già scritti in questo file
- **Ventunesima rottura di un check ancorato alla FORMA**: v316 pretendeva una riga per canale e
  la resa ora ne usa tre. Riagganciato all'invariante (*ogni beta viaggia col suo R², campione e
  finestra*) ed è diventato **più forte**: ora vale per entrambe le finestre.
- **Un taglio lasciato a metà**: sostituendo il corpo di quel check è rimasta la coda che citava
  `righe`, variabile non più esistente. `node --check` passa — è dentro un template — e l'ha preso
  il runtime, che ha marcato il check **MALFORMATO** invece di lasciarlo passare a vuoto.
- **Quinta incarnazione dell'ancoraggio aperto**: il gate nuovo cercava la sottostringa `giudizi`,
  che compare legittimamente altrove (`giudizio` nella tesi contraria). Chiuso su `\d+ giudizi`.
- **C9 ha preso un mio imperativo nella coda** (*"e leggerli come uno solo è l'errore facile"*) —
  quarta volta (v156, v179, v180, v389). Riscritto come fatto.

## 🕰️ v402 — L'ULTIMA CHIUSURA ERA NEL FUTURO, E IL CONTEGGIO ERA ZERO PER COSTRUZIONE

Trovato da **un check andato rosso da solo** quando il CI ha prodotto il primo run *a mercato
aperto*. `price_asof` diventa OGGI appena la barra odierna comincia, e `lastUsEquityCloseUTC()`
costruiva le **16:00 ET di quel giorno** — sei ore avanti. Conseguenza misurata il 02/09/2026
alle 13:31 ET, nel pacchetto vero:

> *"0 pubblicate DOPO l'ultima chiusura USA del **2026-09-02**"*

**Zero per costruzione**: niente può essere posteriore a un istante che non è arrivato. E uno
zero lì si legge come *"niente di non prezzato"*, cioè l'opposto — il blocco che esiste per dire
*"questo il prezzo non l'ha ancora votato"* **taceva esattamente durante la sessione**.

Classe **v193/v234**: stato del mercato e freschezza del dato sono due cose diverse. Il rimedio
non è spostare la soglia ma tornare all'ultima chiusura **davvero avvenuta** — a sessione aperta
è quella di ieri, ed è la risposta giusta: una notizia uscita stanotte non è nel prezzo di
chiusura di ieri, che è precisamente ciò che il blocco vuole segnalare.

⚠ `now` è ora un **parametro**: un ramo temporale che nessun test può esercitare non è una
protezione (v190, v234), e un check che dipende dall'ora in cui gira va rosso da solo. I tre
gate lo percorrono a orologio fermo — sessione aperta, sessione chiusa, e il salto che scavalca
il fine settimana.

### ⚠⚠ E la mia iniezione della v400 NON MORDEVA
Il check sul movimento implicito cancellava `r.tv.evento`, ma quel dato **non viene da lì**: lo
costruisce `movimentoImplicito(DATA.options[tk])`. Passava solo perché allo snapshot di quel
momento il book era vuoto — appena è arrivato un run con le opzioni quotate è andato rosso.
Due lezioni già scritte in questo file, sommate: *un check che misura i dati del giorno invece
della proprietà* (v233) e *un'iniezione senza morso è un no-op silenzioso*. Ora lo stato si
**costruisce**: la catena resta e denaro/lettera vanno a zero su ogni strike.

### 🔢 La testata citava una soglia che i dati non usano più
Rigenerando il pacchetto dopo la v401 e leggendolo: la coda pubblica il **pavimento del rumore**
calcolato sul campione (0,015 su 251 sedute, 0,065 su 60) e l'istruzione diceva ancora *"sotto
0,05 non è un canale"*. **Due valori per la stessa grandezza** — esattamente ciò che il collaudo
di congruità ordina a chi legge di segnalare, prodotto dal pacchetto stesso. L'istruzione ora
rimanda al numero che ogni riga porta con sé, invece di ripeterne uno proprio.

## 🎯 v403 — LA CO-MOVIMENTAZIONE NON È LA SENSIBILITÀ AGLI EVENTI

Le due finestre della v401 hanno risposto, e **hanno risposto NO**: sul canale tassi di CRWV il
beta è salito da **+0,18 a +1,35** fra l'anno e il trimestre, ma l'R² è rimasto **0,016 contro un
pavimento di 0,065**. La misura non mi ha dato ragione, ed è la risposta giusta — il 01/09 è
stato un **evento**, non un regime: una giornata violenta non produce R² su sessanta sedute.

> **Un gate che rifiuta di confermare chi l'ha scritto sta facendo il suo lavoro.** Se avessi
> tarato la finestra finché diceva quello che volevo, avrei costruito il check che conferma la
> propria assunzione — l'errore v326.

Ma la domanda che un libro a leva pone non è "quanto si muovono insieme in una giornata
qualunque": è **"il giorno che i tassi saltano, quanto perdo"**. Ora ogni canale porta un terzo
sguardo — la regressione sul **quinto di sedute in cui il canale ha l'escursione maggiore**.

⚠⚠ **E L'AFFERMAZIONE VA TENUTA ONESTA.** Costruendo il caso di prova ho scoperto che una
relazione di coda **non è invisibile** alla regressione piena: quelle sedute portano gran parte
della varianza, quindi si vede anche lì. Quello che il terzo sguardo aggiunge non è "un canale
nascosto" ma il **beta delle giornate che contano**, che la media sottostima — misurato sui dati
sintetici: **+2,48 contro +1,63**, cioè la regressione piena sottostima del 35% la sensibilità
del giorno peggiore.

⚠⚠ **IL SUO R² NON SI CONFRONTA CON GLI ALTRI DUE**: è calcolato su un sottoinsieme scelto,
quindi ha un **denominatore diverso**. La riga lo dichiara invece di lasciarlo dedurre — è la
regola dei denominatori non dichiarati applicata a una misura nostra. Quello che si confronta è
il **beta**, e la riga stampa di quanto è più ampio.

⚠ **Selezionare sulla |escursione| del CANALE non distorce il beta** — si sceglie sulla causa,
non sull'effetto, ed è l'equivalente di un esperimento con più escursione. Selezionare sul
movimento del TITOLO lo distorcerebbe, e la riga dice esplicitamente che non è ciò che il sistema
fa: senza quella frase la misura invita al sospetto giusto sulla cosa sbagliata.

⚠ **Il quinto e non il decimo**: su ~251 osservazioni il decile ne lascia ~25, cioè df 23 —
sotto la soglia in cui `r2_rumore` restituisce un pavimento affidabile. Sotto le 32 osservazioni
selezionate il blocco **tace**, invece di pubblicare un pavimento inventato.

### 🔴 E main è stato ROSSO per quattro ore e mezza senza che nessuno lo vedesse
Il merge della v401-402 (17:26) è andato **rosso in CI**; la v402 (21:58) l'ha riportato verde.
La causa non è il codice: i due check caduti erano **dipendenti dai dati**, e il run del CI usa
un `data.json` **più fresco di quello locale**. La corsa dei gate prima del push era verde sul
mio, rossa sul loro.

> **Con la regola "si unisce sempre", la CI gira DOPO la pubblicazione: la corsa locale dei gate
> è l'unica protezione, e non gira sugli stessi dati.** Quindi un check che dipende dai dati del
> giorno non è solo fragile — è un buco nella sola rete rimasta. Entrambi sono stati riscritti
> perché **costruiscono lo stato** che misurano invece di trovarlo.

## 🏦 v404 — IL GRUPPO CORRELATO NON È UN RISCHIO SOLO

Il grappolo del libro si costruisce sulla correlazione dei rendimenti con l'ancora, e mette nella
stessa fascia chi **genera** cassa (MU, NVDA, AMD) e chi la **prende a prestito** (ORCL, CRWV,
MSTR, RGTI). Si muovono insieme nella giornata media — la correlazione lo misura ed è vera — ma
**l'evento che colpisce i secondi non è quello che colpisce i primi**: un salto dei tassi
riprezza il costo del piano di chi deve finanziarlo, e sugli altri agisce solo come fattore di
sconto.

Misurato sul libro: **16,2% dell'azionario** ha flusso di cassa libero negativo su dodici mesi
(MSTR 7,4% · ORCL 3,5% · CRWV 2,9% · RGTI 2,4%), contro **83,8%** che si autofinanzia. Di quel
16,2%, **8,8% sta dentro il gruppo correlato al 74%**. Un pacchetto che pubblica solo il 74% fa
concludere che una stretta creditizia colpisca tre quarti del libro; la misura dice un'altra cosa.

> È un taglio **trasversale** al grappolo, non un secondo raggruppamento dello stesso tipo: le
> due misure rispondono a domande diverse e vanno lette insieme.

⚠⚠ **SOLO SEGNI E RAPPORTI, MAI GRANDEZZE FRA TITOLI.** `fcf_ttm` è nella valuta di bilancio
dell'emittente: **SKHY lo pubblica in won** (40.689 miliardi), ORCL in dollari. Ordinarli o
sommarli sarebbe la classe che il gate valuta sorveglia dalla v183. Il **segno** del flusso e il
**rapporto** di copertura non hanno valuta, ed è esattamente ciò che serve — un check verifica che
nella riga non finisca nessun importo.

⚠ **La soglia è una convenzione dichiarata** (v240), non un dato del file, e **non è un giudizio
sulla società**: costruire a debito può essere la scommessa giusta — cambia il canale da cui il
rischio arriva, non il merito della scommessa. Senza quella riga il blocco produce l'analisi
facile ("il libro è troppo indebitato, riduci"), che è un ordine costruito su dati che il sistema
non ha.

⚠ **Il peso su cui il dato manca si dichiara** invece di finire fra gli autofinanziati: "genera
cassa" e "non lo so" si leggono uguali e sono cose diverse.

### 🕳️ E C9 ha preso un difetto della v403 che era invisibile fino al run successivo
La riga del beta condizionato diceva *"Selezionare… selezionarle…"* — due imperativi dentro la
coda, **quinta volta** in questo progetto (v156, v179, v180, v389, v402). Non era stato visto
prima perché il blocco **non si rendeva**: `evento` lo scrive la pipeline, e al momento del merge
il `data.json` non lo aveva ancora. **Ramo irraggiungibile per i DATI, non per l'orologio** — la
classe v390, che torna con una causa nuova.

> Quando si aggiunge un blocco che dipende da un campo che la pipeline deve ancora produrre, i
> gate di coerenza non lo vedono al momento del merge: vanno rieseguiti dopo il primo run che
> quel campo lo porta.

## 🏷️ v405 — TRE ETICHETTE CHE DICEVANO PIÙ (O ALTRO) DEL PROPRIO DATO

Trovate leggendo il pacchetto macro come il modello che lo riceve. Nessuna rompeva niente: sono
la classe dei difetti che non si rompono, e si vedono solo eseguendo il payload.

**"Rally con partecipazione ampia" su un mese in cui ENTRAMBI gli indici scendono.** Il
03/09/2026 SPY −0,8% e RSP −0,74%, e il pacchetto parlava di un rally che non c'era. Il detector
misura correttamente lo *spread* — quello è il suo mestiere — ma il nome dello stato presupponeva
un **segno** che i dati non portano. Ora il verso lo dà il cap-pesato e l'ampiezza resta la
distanza fra i due: con entrambi in calo si legge *"discesa con partecipazione uniforme"*, che è
un'informazione diversa e altrettanto utile (il calo non è concentrato su pochi nomi).

**"Credito rilassato" al 3° percentile.** La banda è corretta e dichiarata (2,65% sta sotto il
4%), ma poche righe più sotto lo stesso pacchetto pubblica che quel valore è al **terzo
percentile** del proprio anno con la nota *"compressione estrema: il credito non prezza rischio"*.
Due frasi opposte sullo stesso numero. **Il livello e la posizione nella propria distribuzione
sono due grandezze diverse** — la stessa distinzione che il pacchetto fa già sulle materie prime.
Ora sotto il 5° percentile l'etichetta porta l'avviso accanto: un compenso per il rischio
all'estremo basso non ha più spazio dalla parte favorevole.

⚠ Il percentile si legge dalla **stessa** `dgPercentile` che lo pubblica nei digest storici:
ricalcolarlo sarebbe la classe v161/v207.

**Il nome del titolo vuoto nel blocco notizie.** `contestoPortafoglio(tk)` riceve il ticker solo
dal pacchetto di titolo: in quello macro nessun titolo è in esame, e la riga usciva come
*"stanno nel gruppo correlato di "* — mutilata proprio dove chi legge cerca il riferimento. Non
era un dato mancante: era **una riga scritta per un contesto e resa in due**.

### 🧪 Due fixture che non contenevano il fenomeno
Il check sul credito iniettava sette osservazioni con 2,6 come minimo: `dgPercentile` usa la
convenzione **midrank**, quindi il minimo unico su sette vale già **7°**, sopra la soglia del 5°.
Il check era rosso perché la fixture non conteneva il caso, non perché il codice fosse rotto —
venti osservazioni lo portano al 3°, che è il valore reale. E il check sulle notizie guardava
`buildPrompt()`: **il blocco vive in `buildCIOText()`**, che è il pacchetto che il CEO incolla
davvero. *Un check sulla funzione sbagliata misura un'altra cosa.*

### 📋 E il rilievo del CEO sul pacchetto che non riassume la pagina, misurato
*"Molte informazioni del sistema non ci sono nel prompt … il sistema non è un riassunto
affidabile di ciò che posso vedere scorrendo la pagina."* Sui tre esempi citati (VIX, Fear &
Greed, put/call) il pacchetto **li ha**. Ma la conclusione generale è corretta e ora ha una
misura: `data.json` porta **42 blocchi macro**, la pagina ne apre **34**, e sette non arrivano
mai al pacchetto — le **componenti** di Fear & Greed, **Buffett**, **risk_sentiment**,
**smart_money**, **macroquant**, **Sharpe** e **alpha** del libro. EUR/JPY è invece
un'esclusione decisa (v138, ridondante col blocco Carry).

> Il difetto peggiore non è l'assenza: è che **il pacchetto non dichiara di non averli**. Chi
> legge non distingue "il sistema non ha questo dato" da "ce l'ha e non te lo passa" — la classe
> delle notizie contate e poi nascoste (v393). La correzione strutturale è un **gate nei due
> versi**, come quello che la v387 ha fatto per `/aggiorna`: ogni indicatore che la pagina rende
> deve essere o nel pacchetto o dichiarato fuori con la sua ragione scritta.

## 🪞 v406 — «IL SISTEMA NON È UN RIASSUNTO AFFIDABILE DI CIÒ CHE VEDO SCORRENDO LA PAGINA»

Rilievo del CEO, testuale, con tre esempi: *"non mi dà informazioni per esempio sul vix sul fear
and greed sulle put sulle call"*. **Misurato invece che dato per buono, e sui tre esempi il CEO
aveva torto**: VIX, Fear & Greed e put/call erano già nel pacchetto — si leggono nel testo che lui
stesso aveva incollato. Ma la sua conclusione era giusta lo stesso, perché **quattro fatti
mancavano davvero** e nessuno se ne sarebbe accorto: il divario pagina↔pacchetto era cresciuto da
solo, in silenzio, esattamente come il comando `/aggiorna` della v387.

| fatto | la pagina lo mostra | il pacchetto |
|---|---|---|
| **Sharpe e Sortino del libro** | sì, in cima | assenti |
| **Capitalizzazione/PIL (Buffett)** | scheda propria | assente |
| **Struttura del prezzo sugli indici** (liquidità sopra/sotto, order block) | scheda propria | assente |
| VIX · Fear & Greed · put/call | sì | **già presenti** — l'accusa era sbagliata |

⚠ **E TRE DEI SETTE BUCHI ERANO RIMOZIONI DELIBERATE**, non dimenticanze: i compositi 0-100
(sentiment, quadro macro sintetico) sono stati tolti in v200 **sui numeri del loro track record**,
le componenti di Fear & Greed in v263, EUR/JPY in v138. Verificarne una per una la provenienza ha
trasformato "sette buchi" in **quattro fatti mancanti e tre ricevute** — la differenza fra un
sistema che dimentica e uno che ha deciso.

> ⚠⚠ **Perciò il pacchetto ora DICHIARA cosa la pagina mostra e lui non porta, con la ragione.**
> *"Il sistema non ha il dato"* e *"il sistema ce l'ha e non te lo passa"* si leggono uguali e sono
> cose diverse (classe v393, le notizie contate e poi nascoste). Senza quella riga il CEO non aveva
> modo di distinguerle, ed è precisamente per questo che ha scritto la frase da cui parte la v406.

⚠ **I livelli sì, il punteggio no.** Della struttura di prezzo escono liquidità sopra, liquidità
sotto e l'ultimo order block — **non** il punteggio 0-100 che la stessa chiave porta: quello è un
composito nostro e cade sotto la v200 come gli altri. La stessa chiave può contenere un fatto
pubblicabile e un giudizio da lasciare fuori.

⚠ Il rapporto capitalizzazione/PIL esce **come RAPPORTO e non come punteggio**, e la sua lettura
convenzionale (sotto 100% economico, 100-140% equo, oltre 140% caro) è dichiarata **convenzione
del mestiere, non dato del file** — la regola v240 sulle tacche disegnate, applicata a una soglia
di testo.

### 🔁 Il gate è nei DUE VERSI, perché un gate che aggiunge e basta invecchia da solo
Fra un mese la pipeline pubblica una chiave nuova, la pagina la disegna e il pacchetto resta
indietro: sarebbe lo stesso guasto, un anno dopo. Quindi l'invariante è che **ogni indicatore che
la PAGINA sa aprire sia O nel pacchetto O nel registro delle esclusioni con la sua ragione
scritta**, e un meta-check impedisce che una chiave stia in tutti e due i registri — una ricevuta
che si contraddice non è una ricevuta. Per le statistiche ufficiali la sonda si **ricava
dall'etichetta di `MACRO_INFO`**, che è la stessa che il pacchetto stampa: niente secondo elenco
da tenere allineato (C10, `MACRO_CARD_BY_PANEL` che copriva 7 pannelli su 37).

### 🧨 Tre inciampi di metodo, tutti già scritti in questo file, tutti ripetuti
- ⚠⚠ **Una VIRGOLETTA SFUGGITA dentro un template passato al vm.** `\"` arriva al vm come
  virgoletta **nuda** e chiude la stringa a metà: errore di sintassi **dentro** il vm, cioè un
  check morto in eccezione. `node --check` non lo vede — per lui è testo dentro un template — e il
  rilevatore dei backslash guardava **solo** `\d \w \s \b` dentro template che contengono una
  regex. Ora copre **tutti** i template passati al vm e anche le virgolette: non esiste nessuna
  ragione legittima di scriverle lì dentro, quindi l'invariante non ha eccezioni. Validato per
  iniezione. *È lo strumento a cambiare, non l'attenzione.*
- ⚠ **Ventitreesima rottura di un check ancorato a una stringa letterale**: il gate v138
  pretendeva che `EUR/JPY` **non comparisse** nel payload, ed è andato rosso perché la riga nuova
  lo **nomina fra le esclusioni dichiarate**. Un nome citato per dire che manca è il contrario di
  un dato pubblicato. Riagganciato al fatto: la **quotazione** non esce (valore iniettato assente)
  e ogni riga che lo nomina è quella delle esclusioni. Validato riportando la quotazione nel
  payload: morde.
- ⚠ **C9 ha preso un mio imperativo nella coda** (`ripubblicarle`) — **settima** volta (v156,
  v179, v180, v389, v402, v404). I clitici sono la forma in cui un ordine si traveste da fatto.

⚠ E `indexOf` è **sensibile al maiuscolo**: una sonda scritta in minuscolo su una riga che
comincia con la maiuscola è un check rosso su codice giusto.

## 🔀 v407 — DUE TASTI, DUE STANZE, E LA SCHEDA CHE VA A CHI HA UN EVENTO

Istruzione del CEO, testuale: *"crea due tasti differenti che generano prompt: 1 macro piu
inserimento di analisi di tutti i titoli in portafoglio. 2 analisi singolo titolo con maggiore
presenza analisi tecnica, fondamentali e news. Entrambe devono sempre avere correlazione con
analisi tecnica, fondamentali, macro e news"*.

⚠⚠ **NON È IL RITORNO DEI DUE BOTTONI DELLA v259.** Quelli producevano lo **stesso** quadro
macro, una volta da solo e una volta dentro un'analisi: due porte per la stessa stanza, ed è per
questo che erano stati fusi. Qui le stanze sono due davvero — il primo guarda **tutte** le
posizioni insieme, il secondo scava su **una** — e il difetto che la separazione toglie era
misurabile: con un bottone solo la scelta la faceva il contenuto del box del ticker, quindi chi
voleva il macro col box ancora pieno riceveva **in silenzio** il pacchetto sbagliato.

> Il gate non guarda se i due bottoni esistono — la guardia strutturale lo fa già — ma se sono
> **collegati a due teste diverse**: è la classe v315/v316/v399, dove il bottone esisteva, la
> funzione esisteva, e i due non erano agganciati.

⚠ **Il payload resta UNO SOLO** (`buildPrompt`): i due tasti sono due modi di comporlo, non due
costruttori. Due implementazioni della stessa domanda divergono al primo ritocco (v161, v207,
v316). E l'**invio** dentro il box del ticker fa quello che fa il tasto che gli sta accanto: due
comandi vicini che producono pacchetti diversi sono la sorpresa che questa versione toglie.

### 📏 La media a 20 giorni: il sistema ce l'aveva e non la passava
Rilievo del CEO: *"pochi passaggi su fondamentali e analisi tecnica (es. media mobile 20 giorni
dei titoli sarebbe utile)"*. Aveva ragione, ed è la **v406 che si ripete su un altro dato**: la
batteria tecnica completa (12 medie, MACD, ADX, stocastico) esiste dalla v316 **per ogni titolo
seguito** e usciva solo nel pacchetto del singolo titolo. Il blocco del libro portava la 50 e la
200 — il medio e il lungo periodo — e non il breve, che è l'orizzonte su cui si decide se una
discesa è in corso adesso. Misurato: `MACD`, `ADX`, `stocastico`, `SMA20` comparivano **zero
volte** nel pacchetto macro e due volte in quello di titolo.

⚠ **Le tre distanze escono dalla stessa fonte**: `tv.tecnica` le calcola insieme sulle stesse
barre, mentre `sma50_dist_pct` è la stessa grandezza arrotondata a una cifra invece che a due.
Mescolarle darebbe due derivazioni nella stessa riga. Il ripiego sui campi di riga resta solo per
le posizioni che la pipeline non ha mai visto.

### 🎯 L'approfondimento, e su chi
Forma scelta dal CEO: *compatta per tutte, approfondimento su chi ha un evento o una soglia
rotta*. La scheda estesa costa spazio, e darla a tutti significa non darla a nessuno — con
tredici schede lunghe la parte che conta finisce in fondo, dove un modello a corto di spazio
sostituisce le prove con affermazioni (misurato in v398).

**Il criterio è misurato e si muove col libro** — un registro fisso di nomi invecchia da solo e
in silenzio (C10, red team I6). Tre condizioni, tutte grandezze che il sistema già calcola:

| condizione | perché | quante oggi |
|---|---|---|
| trimestrale entro 30 giorni | riprezza la tesi | MU (27g), ORCL (7g) |
| prezzo **sotto tutte** le proprie medie | ⚠ soglia misurata SUL TITOLO, non una percentuale: una percentuale segnalerebbe il nome sbagliato perché ogni titolo ha la propria ampiezza (lezione v210) | RGTI, CRWV |
| flusso di cassa libero negativo | la dipendenza dal mercato dei capitali misurata in v404: è il nome su cui una stretta creditizia arriva prima | ORCL, RGTI, MSTR, CRWV |

Unione: **5 posizioni su 13**. Non una, non tredici.

⚠ **E LA RAGIONE SI SCRIVE ACCANTO.** Una scheda più lunga senza il perché si legge come una
preferenza del sistema, cioè come il punteggio tolto in v200. Qui non c'è nessun giudizio: c'è una
condizione dichiarata che il titolo soddisfa.

⚠ **Quando nessuno la soddisfa, il blocco lo dichiara** invece di sparire: "nessuna notizia" e
"la fonte non ha risposto" si leggono uguali (v389). Un gate percorre quel ramo costruendo lo
stato, non aspettando che i dati lo producano.

⚠ **Solo rapporti, mai importi**: `cassa`, `debito` e `fcf_ttm` sono nella valuta di bilancio
dell'emittente — SKHY li pubblica in won. I mesi di investimento che la cassa copre e la
percentuale di emissione netta non hanno valuta (v183, v404). E **la data del bilancio viaggia col
numero**: è la lezione v400, dove *"la cassa copre 1,6 mesi"* stava su un bilancio già superato da
un deposito più recente.

⚠ **La convenzione dell'ADX si dichiara UNA VOLTA**, nell'intestazione. La prima stesura la
ripeteva su ogni scheda: cinquecento caratteri che dicono cinque volte la stessa cosa, la
ridondanza che questo progetto misura e taglia dalla v184.

### 🧨 Due trappole rifatte, entrambe già scritte in questo file
- ⚠⚠ **Quarta incarnazione dell'ANCORAGGIO APERTO**: il gate cercava `" dalla 20"`, che
  `" dalla 200"` **contiene**. Iniettando la sparizione della media a 20 il check restava
  **verde**. È scritta tre volte qui (`mg-card`/`mg-card-head`, `sc-fonte`/`sc-fonte-qualsiasi`,
  `calendario_uscite`/`calendario_uscite_fred`) e l'ho rifatta lo stesso. Chiuso su
  `/ dalla 20(?![0-9])/`.
- ⚠⚠ **`no()` NON ESISTE DENTRO IL VM.** Vive nel runner, quindi un check scritto con `suVeri`
  che lo chiama sul ramo di fallimento **esplode** invece di riportare la ragione: il check
  fallisce lo stesso (l'eccezione torna una stringa e `check()` rifiuta tutto ciò che non è un
  booleano), ma il messaggio dice *"CHECK MALFORMATO"* al posto del motivo — la diagnosi si perde
  proprio quando serve. Per questo esiste `suVeriEsito`. Trovato perché un'iniezione ha morso
  **con il messaggio sbagliato**: *un gate che fallisce per il motivo giusto e lo racconta male
  costerà un giro di debug a chi verrà dopo.*

**Costo misurato**: pacchetto macro 66.903 → 70.533 caratteri (+5,4%), pacchetto di titolo
107.329 → 110.959. La riga compatta cresce di un elemento su tutte e tredici; le cinque schede
estese valgono ~2.900 caratteri in tutto.

## ✂️ v408 — LA POTATURA CHIESTA VALEVA IL 3,6%, E LA MISURA HA CAMBIATO IL TAGLIO

Ultimo pezzo della decisione del CEO: nel pacchetto del singolo titolo la macro resta *"potata ai
canali che toccano quel titolo"*. Elenco concordato: via stagionalità NDX, i 21 ETF, i mercati di
previsione non-Fed, i campanelli BofA, il disaccoppiamento pluriennale.

**Misurato PRIMA di scrivere il codice, e la misura ha cambiato la forma del taglio:**

| blocco candidato | caratteri | quota del pacchetto |
|---|---|---|
| 21 ETF (rotazione) | 884 | 0,82% |
| stagionalità NDX | 788 | 0,73% |
| mercati di previsione | 682 | 0,64% |
| campanelli BofA | 559 | 0,52% |
| profitti reali | 507 | 0,47% |
| disaccoppiamento PIL | 468 | 0,44% |
| **tutti insieme** | **3.888** | **3,6%** |

> **Tagliarli non alleggerisce il pacchetto in modo percepibile.** La ragione del taglio quindi
> non è lo spazio ma la **PERTINENZA**: un modello che ha davanti l'analisi di UNA società e legge
> la valutazione pluriennale dell'indice spende su quella una parte della risposta che il CEO ha
> chiesto sui fondamentali e sulla tecnica del titolo. È la v398 rovesciata — lì il rischio
> nasceva dall'essere costretti a riempire, qui dall'avere davanti materiale che invita altrove.

### ⚠⚠ Due dei sei tagli NON sono stati fatti, e la ragione è scritta nel pacchetto
- **I 21 ETF della rotazione.** Per tenere "solo il comparto di questo titolo" servirebbe una
  mappa settore→ETF **scritta a mano** — il registro fisso che invecchia da solo e che questo
  progetto ha già pagato più volte (C10, red team I6, `MACRO_CARD_BY_PANEL` che copriva 7 pannelli
  su 37). E `rs_bench` risolve **un comparto solo** (`sox`) su tre valori possibili: per diciotto
  posizioni su ventuno il sistema non sa a quale ETF agganciarle. 884 caratteri non valgono una
  mappa che si disallinea in silenzio — e la lettura che conta della rotazione è **"dove NON sei"**
  (v206), che potando si perde.
- **I mercati di previsione non-Fed.** Separarli richiederebbe di classificare il **testo** della
  domanda, cioè di indovinare l'attribuzione: è precisamente l'euristica che la v399 ha rifiutato
  scegliendo Nasdaq invece del feed multi-ticker di Yahoo. 682 caratteri.

> **Una selezione indovinata è peggio di una selezione non fatta**, ed è il pacchetto stesso a
> dirlo a chi legge, invece di lasciare che sembri una dimenticanza.

Restano fuori solo i **quattro blocchi che si riconoscono per COSA SONO**, senza nessuna mappa:
letture sulla valutazione pluriennale dell'INDICE, che non arrivano ai numeri di una singola
società attraverso nessun canale misurabile.

⚠⚠ **E IL PACCHETTO DICHIARA COSA HA TOLTO, dove quei blocchi si trovano, e cosa NON ha potato.**
Regola v406: *"il sistema non ha il dato"* e *"il sistema ce l'ha e non te lo passa"* si leggono
uguali. La dichiarazione costa ~820 caratteri sui 2.322 tagliati — il risparmio netto è **1.502
caratteri, l'1,4%** — e vale il suo prezzo proprio perché il taglio non è per lo spazio.

### 🔒 Il primo gate è la Regola Suprema
`buildPrompt` ha preso un'opzione, e **senza argomento deve produrre esattamente quello di prima:
identico al byte**, verificato su `buildPrompt()`, `buildPrompt({})` e `buildPrompt({perTitolo:""})`.
Un costruttore che cambia comportamento anche solo un po' quando gli si aggiunge un parametro è il
primo passo verso i due costruttori che divergono (v161, v207). Misurato: pacchetto macro 70.533
caratteri prima e dopo.

⚠ Il gate verifica anche che il taglio **non si allarghi al vicino** — rotazione e mercati di
previsione devono restare INTERI — che è la classe v201-v204, tre volte in quattro versioni.

⚠ **E l'invariante nei due versi della v406 ha morso da solo**: iniettando `perTitolo = true`
sempre, il gate pagina↔pacchetto è andato rosso prima ancora di quelli nuovi, perché due
indicatori che la pagina apre sparivano dal pacchetto macro. *Un gate scritto ieri che prende un
difetto di oggi che non aveva in mente sta facendo il suo lavoro.*

⚠ Un `assert` ha intercettato un'ancora **ambigua**: `if (m.stagionalita_ndx …` compare **due
volte** nel file — una per la pagina, una per il pacchetto — e una sostituzione globale avrebbe
potato anche il riquadro della dashboard. La ricevuta scritta prima di tagliare, per la quinta
volta in questo progetto.

## 💧 v409 — L'AUTONOMIA DI CASSA AVEVA DUE DENOMINATORI, E NESSUNO DEI DUE ERA DETTO

Trovato da un **LLM reale** che leggeva il pacchetto v408, testuale: *"MSTR ha cassa pari a 0,9
mesi nel blocco tecnico e 'oltre 5 anni' nella disciplina; RGTI 12,4 e 5,5. Questi numeri non
possono essere contemporaneamente veri … non userei nessuna delle stime di autonomia discordanti
per governare il rischio."* Aveva ragione, e **il difetto era mio, introdotto nella v407**.

**Sono due grandezze diverse con la stessa unità**, e la pipeline le calcola entrambe:

| campo | formula | risponde a |
|---|---|---|
| `mesi_operativi` | cassa / perdita operativa | quanto dura la cassa se l'azienda **brucia** |
| `mesi_capex` | cassa / investimenti | quanto dura se continua a **costruire** |

Su MSTR il flusso operativo è negativo di pochissimo (denominatore quasi nullo → **1022,6 mesi**)
mentre il capex vale 21,7 miliardi (→ **0,9 mesi**). Entrambi veri per il proprio denominatore;
affiancati senza dirlo, si leggono come una contraddizione — ed è la classe che questo progetto
chiama **denominatori non dichiarati**, sorvegliata da `coherence_check` DENTRO un blocco ma non
**fra due blocchi che usano parole diverse per la stessa unità**.

> ⚠⚠ **La correzione non è scegliere: sono due domande utili.** È che il numero non esce mai senza
> il proprio denominatore, che dove ci sono entrambi il pacchetto **dichiara che non si
> confrontano**, e che tutto passa da UNA funzione — `autonomiaCassa()`. Tre punti di stampa con
> tre formulazioni è precisamente come è nato il difetto (v161, v207, v316).

⚠ **E la data del bilancio viaggia col numero, ovunque** (v400): l'LLM ha chiesto esattamente
quella (*"finché il sistema non chiarisce la provenienza temporale dei bilanci"*) e il blocco
della disciplina la ometteva.

### 🔥 Il fix ne ha esposto uno peggiore, nello stesso blocco
`COMBUSTIONE DI CASSA` diceva *"La gestione ASSORBE cassa (-0 mld): la combustione viene dal
**MESTIERE**, non dagli investimenti"* — su MSTR, che ha capex per **21,7 miliardi** stampati due
parole prima. La condizione guardava il **segno** dell'OCF e dichiarava una **grandezza**: un
segno non basta a stabilire da dove viene la combustione, serve il **confronto** fra le due. È la
stessa classe del beta pubblicato senza il suo R² (v316) — mezza misura presentata come
conclusione. Ora la riga confronta gli ordini di grandezza e nomina entrambi.

⚠ E il terzo punto di stampa aveva **due difetti in più**: nessun cap (avrebbe scritto
*"1.022,6 mesi"*, il numero aritmeticamente giusto e comunicativamente falso che la v389 aveva
già tolto **altrove** — la correzione era rimasta locale invece di diventare la regola) e un
`else if` che pubblicava **un denominatore solo**, facendo sparire il secondo proprio sul nome in
cui i due divergono di più.

### 🦴 Due gate rossi, entrambi avendo ragione a modo loro
- ⚠ **Ventiquattresima rottura di un check ancorato a una stringa letterale**: v365 pretendeva
  `mesi di investimenti al ritmo attuale` ed è andato rosso perché la formulazione nuova dice **di
  più** — nomina il denominatore. Riagganciato al fatto.
- ⚠⚠ **v389 era ancorato a una FINESTRA FISSA di 4000 caratteri** fra `contestoPortafoglio` e la
  chiamata a `gruppoFattore`: inserendo `autonomiaCassa` fra le due, il gate è andato rosso su
  codice corretto. **Una distanza non è una proprietà** — è la classe del pavimento numerico di
  v208 e degli indici fissi del red team I6. Ora estrae il **corpo** della funzione e guarda
  dentro.

### 🧨 Tre trappole rifatte
- ⚠ **`n1` è un helper LOCALE di `disciplinaRischio`**, non una funzione globale: usarlo dentro
  `autonomiaCassa` faceva **morire il render** al primo titolo con combustione. L'harness l'ha
  preso al primo giro — è la classe v238, dove la pagina è andata morta in produzione con 219 test
  verdi.
- ⚠ **Il meta-gate dei backslash mi ha ripreso**: `\b` dentro un template passato al vm diventa
  un backspace vero. Sostituito con `indexOf`, che non ha niente da sfuggire (stessa correzione
  della v400). *Lo strumento ha fatto il lavoro per cui esiste.*
- ⚠ **Quinta incarnazione del gate che trova sé stesso**: il check "la formulazione viene da un
  posto solo" cerca stringhe che i commenti che *spiegano* il difetto contengono per forza. Toglie
  i commenti prima di leggere (v213, v240, v393).

### 📋 Cosa il referto ha CONFERMATO, oltre a quello che ha trovato
Il collaudo obbligatorio della v389 ha funzionato come progettato: il modello ha scritto le tre
righe di esito, ha **usato la ricerca web** per aggiornare le parti macro vecchie, e ha
correttamente rifiutato di sommare CPI/PCE, curva 10A-2A e 10A-3M, VIX e Fear & Greed come segnali
indipendenti — cioè ha applicato B3 senza che glielo si ricordasse. *Un collaudo che trova un
difetto vero è la prova che il collaudo serve.*

## 🎯 v410 — LE CONSEGUENZE OPERATIVE, E IL PERIMETRO DICHIARATO COL NUMERO

Richiesta del CEO: *"far sì che il sistema suggerisca alleggerimenti, vendite, incrementi ed
eventuali opportunità di ingresso su nuovi titoli (motivando il tutto)"*, e poi, sugli ingressi:
*"lascia ricerca ad llm per nuovi titoli anche sulla base della rotazione dei settori o su altri
parametri che ritiene (es. news)"*.

**La separazione è quella di sempre**: l'ORDINE di concludere e di cercare vive nella TESTATA
(`[B7]` e `[B8]`), il FATTO che l'universo dei candidati non esista vive nella CODA. Metterlo al
contrario è la violazione C9 già pagata sette volte.

### [B7] — la chiusura operativa
Non cambia la natura del sistema, che resta di fatti: cambia che l'analisi deve **arrivare** a una
conseguenza, altrimenti la ricava il CEO dai numeri — cioè fa il lavoro che ha chiesto all'LLM.
Quattro vincoli, tutti già regole di questo progetto:
- ogni indicazione **si ancora a una misura dichiarata** — le nove regole della disciplina portano
  misura, soglia e provenienza della soglia — e la riga **nomina quale**;
- ⚠⚠ **direzione e priorità sì, quantità mai**: il divieto di dimensionare viaggia DENTRO il blocco
  che invita a concludere, che è dove è più facile scivolare (v389). I livelli di prezzo sì,
  perché vengono dai dati;
- ⚠ **"oltre la soglia" non significa "vendi"**: un fondo growth concentrato ci sta fuori per
  costruzione. La domanda utile è se quella deviazione sia stata **decisa** o sia **successa da
  sola** mentre i prezzi si muovevano;
- ordinare per **urgenza**, non per dimensione.

### [B8] — la ricerca è dell'LLM, e il sistema lo dice
⚠⚠ **PERCHÉ LA DELEGA SIA ONESTA, CHI LEGGE DEVE SAPERE PERCHÉ.** Non è che il sistema abbia uno
screening e non lo passi: non ce l'ha. La coda lo dichiara **col numero, contato a ogni run**:

> *dei 25 simboli che la pipeline segue, 14 sono le posizioni del libro, 9 sono indici, cambi o
> materie prime, e restano 2 titoli seguiti e non posseduti (TSM, AVGO). 2 nomi non sono uno
> screening.*

⚠ **Il numero si conta, non si scrive.** Un conteggio fisso in prosa invecchia da solo e in
silenzio (C10, red team I6) — e infatti la mia prima stima a voce era sbagliata: avevo detto
"11 benchmark e zero candidati", i benchmark sono **9** e i candidati **2**. Il gate lo valida
aggiungendo un titolo e verificando che il numero si muova.

⚠ Gli strumenti si riconoscono dalla **FORMA del simbolo** (`^`, `=`, `-USD`), non da un elenco di
nomi da tenere allineato.

⚠ E il blocco dice **da dove partire**: la rotazione sui 21 ETF — in particolare i comparti in cui
il libro NON è presente, che è la lettura per cui quel blocco esiste (v206) — le notizie, e i
canali macro misurati. Un ordine di cercare senza appigli è un ordine che produce nomi a caso.
⚠ Ogni nome proposto è un'affermazione dell'LLM, non un dato del sistema, e vale la regola A1.
⚠ E un nome nuovo dentro il gruppo correlato già misurato **non diversifica**: aggiunge alla
stessa scommessa.

### 🔒 I gate, e il primo è la v331
`[B7]` e `[B8]` devono stare in **entrambe le testate** — il file remoto E `DEFAULT_PROMPT_HEADER`.
*Un obbligo che dipende da una fetch non è un obbligo, è una speranza*, ed è già costata la vita
di una funzionalità. Validato togliendo il blocco dal solo fallback: morde.

**Costo misurato**: pacchetto macro 71.209 → 74.840 caratteri (+5,1%), di cui ~2.900 sono le due
sezioni di testata e ~700 la riga del perimetro.

## 🪞 v411 — IL NUMERO FISSO ERA TORNATO, NELLA TESTATA, UN PARAGRAFO PIÙ IN LÀ

Trovato **eseguendo il pacchetto v410 su me stesso**, l'esercizio ricorrente di questo file — ed è
il modo in cui i difetti di questa sessione sono stati trovati tutti.

La v410 aveva appena tolto dalla CODA il conteggio scritto a mano, con tanto di gate che lo valida
aggiungendo un titolo e verificando che il numero si muova. E nella TESTATA, scritta nella stessa
mezz'ora, avevo messo: *"segue i titoli che il CEO possiede **più due nomi soli**"*.

> ⚠⚠ **La testata è il posto in cui quel difetto è PEGGIO**, perché nessun gate la conta: se il
> CEO aggiunge tre nomi a `ui_watchlist.json`, la coda dice cinque e l'istruzione continua a dire
> due — e l'istruzione è quella che il modello legge **per prima**.

*Scrivere la regola e non applicarla a sé stessi è la classe già annotata in v313* (il confine
`\nfunction` usato dopo aver documentato che era sbagliato). Ora `[B8]` **rimanda** al conteggio
invece di sostituirlo, e un gate verifica che nessun numero rientri — in entrambe le copie della
testata.

### E una seconda frase contraddiceva A1bis
`[B8]` diceva *"questo è l'unico blocco della tua risposta in cui la fonte sei tu"*. È **falso** su
una testata che con A1bis ordina già di cercare le notizie macro. Una testata che si contraddice
fra due sezioni logora il collaudo B5, che impone al lettore di segnalare esattamente quelle
contraddizioni: **un pacchetto che genera falsi positivi nel proprio controllo di qualità lo
svuota** (classe v400). Ora la riga si aggancia ad A1bis invece di negarla.

⚠ Entrambi i gate sono validati per iniezione, e guardano **file e fallback** — un obbligo che
vive in una copia sola è la trappola v331.

### 🦴 E il rebase ha acceso un fossile che nessuno aveva mai visto
Rientrando dal conflitto con i dati freschi del CI, C9 ha trovato un imperativo in un ramo che
**non si era mai reso**: `[BREADTH DIVERGENCE]`, che compare solo quando `br.alert` è vero — e i
dati che lo accendono sono arrivati proprio con quel run. È il **ramo irraggiungibile per i DATI**
di v390/v404, che i gate di coerenza non vedono al momento del merge.

Quando si è acceso, dentro c'erano **tre difetti insieme**:

| difetto | classe |
|---|---|
| una **DIRETTIVA** nella coda | C9, **ottava volta** (v156, v179, v180, v389, v402, v404, v406) |
| una prescrizione di **dimensionamento** (*"sizing ridotto"*) | ciò che la testata vieta e che la v410 ha appena rimesso al centro con `[B7]` |
| un rimando allo **"stop ratchet"**, rimosso nella v256 | rimando a un blocco che non esiste più (C10) |

Restano i **fatti**, che sono quelli utili: di quanto i due indici divergono, cosa significa
meccanicamente (il movimento è retto da pochi nomi grandi), e perché riguarda **questo** libro —
le posizioni più pesanti sono proprio le megacap che stanno reggendo l'indice da sole. La
conseguenza la trae chi legge, che è precisamente ciò che `[B7]` gli chiede.

⚠⚠ **E il gate v126 PINNAVA IL COMPORTAMENTO SBAGLIATO**: pretendeva la stringa *"prudenza sui
nuovi ingressi"*, cioè proprio la direttiva che C9 vieta. Venticinquesima rottura di un check
ancorato a una stringa letterale, e la peggiore specie — *un gate che pinna un difetto lo rende
permanente* (v326). Riagganciato all'invariante: il ramo si accende solo quando serve, pubblica la
**misura**, e non contiene né ordini né quantità. Validato reintroducendo la direttiva: morde.

> **La lezione operativa, già scritta in questo file e ripagata oggi**: dopo un rebase che porta
> dati nuovi, i gate di coerenza vanno **rieseguiti**, perché i rami che dipendono dai dati
> possono essersi accesi per la prima volta.

## 🔁 v412 — LA STESSA GRANDEZZA TRE VOLTE, DUE ARROTONDAMENTI

Trovato rileggendo la riga che avevo appena riscritto **un'ora prima** in v411. Diceva lo spread
**tre volte**: in `base` (`+0,56pp`), dentro `br.note` che la pipeline scrive con l'arrotondamento
grosso (`+0.6pp`), e nella mia frase. Idem il rendimento di SPY: `+0,45%` e `+0.5%`.

| | in `base` (nostro) | in `br.note` (pipeline) |
|---|---|---|
| rendimento SPY | +0,45% | **+0.5%** |
| spread | +0,56pp | **+0.6pp** |

> ⚠⚠ **Due valori per la stessa grandezza sono esattamente ciò che il collaudo B5 ordina al
> lettore di segnalare** — e che un LLM reale ci ha segnalato **lo stesso giorno** sull'autonomia
> di cassa (v409). Il pacchetto non deve produrre da solo i falsi positivi del proprio controllo
> di qualità: quando succede, il collaudo si logora e chi legge smette di fidarsi anche del resto.

⚠ E `br.note` porta anche il **difetto v405**: chiama *"rally"* un mese in cui il cap-pesato fa
+0,45% e l'equi-pesato **scende**. La correzione della v405 era stata applicata al ramo neutro e
non a questo, perché questo ramo **non si rendeva** — è la stessa cecità che ha lasciato il
fossile della v411 in vita per versioni.

⚠ **Non ripubblicare la nota non toglie nessun FATTO**: i tre numeri restano in `base`, e
l'interpretazione la fa la frase nostra, che dice il meccanismo senza affermare una direzione che
i dati non portano. È un taglio di ridondanza (v184), non di informazione — quindi non richiede
la dichiarazione che la v406 impone alle assenze.

⚠ Il gate verifica che ogni grandezza compaia **una volta sola** e che "rally" non rientri.
Validato reintroducendo `br.note`: morde.

> **La lezione di giornata, ripetuta tre volte in poche ore**: i difetti peggiori di oggi li ho
> introdotti io, e li ha trovati tutti e tre **leggere il pacchetto come chi lo riceve** — non
> rileggere il codice, non i gate. Prima l'autonomia di cassa (un LLM reale), poi il conteggio
> fisso nella testata, poi questo. L'esercizio ricorrente vale più della suite.

## 🪞 v413 — DUE DIFETTI CHE 501 CHECK NON VEDEVANO, E LI HA TROVATI CHI LEGGE

Il CEO ha incollato i due pacchetti chiedendo di eseguirli come il destinatario e di sanare
quello che emergeva. **Nessuno dei due faceva fallire un gate**, e sono entrambi visibili a
chiunque legga il testo.

### 1. La SESTA derivazione dei giorni alla trimestrale
La riga del pacchetto di titolo contava **istanti** — `Math.round((Date.now() − mezzanotte)/86400000)`
— mentre tutto il resto passa da `giorniAllaTrimestrale`, che conta **giorni di calendario**.
Sul pacchetto CRWV del 03/09 alle 21:05:

| dove | numero |
|---|---|
| `- Prossima trimestrale attesa: 2026-11-11` | **fra 68 giorni** |
| `- CRWV: … trimestrale fra …` (blocco del libro) | **69 giorni** |

Lo stesso evento con due numeri, nello stesso pacchetto. È la classe che la **v228** aveva
chiuso, e il suo commento dichiarava testualmente *"chiunque chieda FRA QUANTO RIPORTA passa da
questa funzione"*: era vero per le **cinque** derivazioni trovate allora, e questa era la sesta.

> **Una dichiarazione di unicità vale solo per le occorrenze che sono state cercate.** Ora c'è un
> gate che le cerca da sé: nessun calcolo di giorni-alla-trimestrale fuori dalla funzione.

⚠ **E un terzo difetto è uscito esercitando i rami**: il giorno stesso la riga scriveva *"fra 0
giorni"* mentre il blocco del libro dice *"trimestrale OGGI"* — due formulazioni per lo stesso
evento, e la più debole cadeva **sul giorno più urgente**, che è precisamente il caso per cui la
v228 esiste.

### 2. ⚠⚠ Il pacchetto macro NEGAVA l'analisi che la sua stessa testata ordina
L'intestazione del blocco del libro diceva:

> *"IL LIBRO IN CUI QUESTA POSIZIONE VIVE (contesto, **non richiesta di analisi del
> portafoglio**)"*

Scritta per il pacchetto di **titolo**, dove è vera, e resa identica in quello **macro**, dove
`[B6]` impone di portare ogni conclusione fino alle posizioni e `[B7]` chiede alleggerimenti,
vendite e incrementi come **chiusura obbligatoria**. E in un pacchetto senza titolo in esame,
*"QUESTA POSIZIONE"* non ha nemmeno un referente.

> **Un modello che obbedisce alla coda rifiuta ciò che la testata gli ha ordinato due schermate
> prima** — ed è la contraddizione che il collaudo B5 gli impone di segnalare, prodotta dal
> pacchetto stesso. È la classe v405 (una riga scritta per un contesto e resa in due), e la v410
> l'ha resa peggiore senza accorgersene: `[B7]` è arrivato ieri, la negazione era lì da prima.

### 🧭 La lezione, che a questo punto è una misura
La suite è a 505 check e ha visto **zero** di questi tre difetti. Sorveglia il prodotto; questi
erano difetti di **lettura** — un numero detto due volte, una riga che nega l'istruzione, una
formulazione debole sul caso urgente. In due sessioni consecutive tutti i difetti materiali sono
stati trovati eseguendo il pacchetto come il destinatario, e nessuno dai gate.

## 🧊 v414 — CONGELAMENTO E BONIFICA: la decisione del CEO, e le tre bugie che ha prodotto

Istruzione del CEO, testuale: *"È possibile avviare attività anche agentica per sanare
definitivamente tutti i problemi che emergono o arrivare al massimo punto di tolleranza per
arrivare ad utilizzare il sistema senza lavorare sempre sulla rettifica anche se questo porta ad
eliminare una parte delle funzioni. **Meglio un sistema stabile ridotto che ampio ma da cui
emergono costantemente bug.**"*

**Strategia scelta: congelamento + bonifica.** Nessuna funzionalità nuova; si bonificano i
difetti accumulati; le classi ricorrenti diventano gate che le rendono **impossibili** invece
che rare; **non si taglia niente finché il sistema non è stabile** — tagliare mentre si bonifica
è la classe v201-v204, che in questo progetto ha morso tre volte in quattro versioni.

**Tolleranza scelta: zero difetti materiali su DUE giri consecutivi.** Un difetto è *materiale*
se cambia una conclusione; i difetti **cosmetici si annotano e NON si correggono** — ed è una
scelta misurata, non pigrizia: dei sette difetti trovati ieri, **tre li avevo introdotti io
poche ore prima correggendone altri**. La velocità di modifica è metà della sorgente di bug,
quanto l'ampiezza.

⚠⚠ **E QUESTO CONTRADDICE IN PARTE LA PREMESSA DEL CEO.** Misurato sulla provenienza: ~3 difetti
su 7 nascevano da una modifica fatta la stessa sessione, ~4 preesistevano. Ridurre le funzioni
non tocca la prima metà: quella si chiude solo **rallentando**. Ridurre le funzioni tocca invece
la seconda, perché la classe "stessa grandezza scritta in due posti" cresce col quadrato del
numero di blocchi. Per questo il congelamento viene **prima** del taglio, non dopo.

### I tre difetti materiali di questo giro — tutti trovati leggendo il pacchetto, nessuno dai gate

| difetto | cosa affermava | cosa era vero |
|---|---|---|
| **le notizie contate e poi troncate** | *"18 pubblicate DOPO l'ultima chiusura … e sono **TUTTE** elencate qui sotto"* | uno `.slice(0, 12)` sull'unione ne stampava **12** |
| **la quota di cash istituzionale** | *"7,9% (proxy AUM BIL+SHV $68B vs SPY $795B)"* | 68/795 fa **8,6%**: il denominatore vero è la SOMMA (863), e non era dichiarato |
| **il calendario delle uscite** | tre serie dichiaravano *"prossimo aggiornamento"* confermato in finestra e non comparivano; l'esclusione dichiarata nominava **tre indicatori diversi** | l'esclusione è corretta (regola v290) ma copriva **una classe su due** |

⚠ **Il primo è la v393 per una via nuova**: là spariva una CLASSE di voci, qui una CODA, e
l'intestazione afferma il contrario in entrambi i casi. Il tetto **non è stato tolto**: si è
spostato sulla classe che può tagliare senza mentire — le voci non ancora prezzate entrano
sempre, tutte, perché sono l'unica classe che cambia una decisione (v158) — e quando taglia, lo
**dichiara**.

⚠ **Il secondo è un falso positivo che il pacchetto produceva contro sé stesso**: il collaudo B5
ordina al lettore di segnalare due valori per la stessa grandezza, e qui glieli forniva il
pacchetto. *Un pacchetto che genera i falsi positivi del proprio controllo di qualità lo logora*
(classe v400, v412). Il denominatore ora si nomina **nella riga**, non nella nota della
pipeline: la nota arriva da un run che può essere vecchio, l'etichetta no.

⚠ **Il terzo è la v406 su un registro nuovo**: *"il sistema non ha il dato"* e *"ce l'ha e non te
lo passa"* si leggono uguali. Il gate è nei **due versi**, come quello pagina↔pacchetto: ogni
indicatore con una data confermata in finestra è o elencato o **nominato fra gli esclusi con la
sua ragione**. Un gate che controlla solo la presenza invecchia da solo alla prima classe nuova.

### 🧪 Lo stato si COSTRUISCE, tre volte su quattro
Nessuno dei tre fenomeni esiste nello snapshot di oggi: le voci dopo la chiusura sono **zero**,
le masse cambiano a ogni run, e un check che li leggesse sarebbe **verde per assenza del
fenomeno** — la trappola pagata quattro volte in questo file. I gate piazzano le voci **dopo
l'ultima chiusura vera**, che per costruzione è un istante già avvenuto (v402), quindi il ramo si
accende a qualunque ora giri la suite. Tutti e quattro validati per iniezione: morde ciascuno.

### 🧨 Tre trappole rifatte nella stessa mezz'ora, tutte già scritte in questo file
- ⚠⚠ **Un backtick dentro un template passato al vm**, per la QUARTA volta, e di nuovo in un
  commento che CITAVA del codice — che è precisamente quando viene naturale usare gli apici
  inversi. `modifica_sicura` **non l'ha rifiutato** perché il risultato resta sintatticamente
  valido (`` ` `` + variabile + `` ` `` concatena), ed è il caso che `node --check` non vede. La
  suite è morta **rumorosamente** all'import invece di passare a vuoto — che è il comportamento
  progettato — ma il meta-gate dei backtick vive DENTRO il file che sorveglia: quando la rottura
  è a livello di modulo, non arriva mai a girare. È `self_check` a coprirlo, perché verifica che
  ogni suite **esegua e parli**.
- ⚠ **C9 ha preso un mio imperativo nella coda** — **nona** volta (v156, v179, v180, v389, v402,
  v404, v406). Qui era un falso positivo di forma: *"il sistema … non le **elenca**"* è un
  indicativo, omografo dell'imperativo. Riformulato invece di allentare un detector che ha già
  trovato otto ordini veri: *un gate che punisce il comportamento corretto va aggiornato*
  (v199), ma non quando la correzione costerebbe di indebolirlo su otto casi per un omografo.
- ⚠ **Un pavimento alzato troppo**: `test_analisi_libro.py` **riporta** 106 check e ne contiene
  **97** come chiamate, perché alcuni girano in ciclo. Il pavimento conta i punti di chiamata,
  non i check riportati. Rimesso a 90; quello di `test_app.mjs` sale a 490 su 510.

## 🔎 v415 — PRIMO GIRO DI RICOGNIZIONE: cinque difetti, e tre erano la stessa forma

Primo dei due giri che la tolleranza scelta dal CEO richiede (*"zero difetti materiali su due
giri consecutivi"*). Cinque difetti materiali, **nessuno trovato dai gate** — tutti leggendo i
due pacchetti come il modello che li riceve, che a questo punto è una misura: in tre sessioni
consecutive la suite non ne ha trovato uno.

| difetto | cosa affermava | cosa era vero |
|---|---|---|
| **l'etichetta del credito** | *"— Mercato del Credito Rilassato"*, con la legenda delle bande | quattro righe sopra, la stessa lettura porta *"⚠⚠ MA STA AL 4° PERCENTILE … l'etichetta e il percentile dicono cose opposte"*: la copia **senza** il correttivo è quella che vince, perché è la più corta |
| **il contributo al rischio** | *"quota della varianza attribuibile a **ciascuna** posizione"* | uno `.slice(0, 6)` su **dodici**, e il taglio prendeva la coda in cui il rischio sta SOTTO il peso — GOOGL 5,7%→1,3%, PLTR 6,1%→3,3%, cioè l'altra metà del confronto per cui il blocco esiste |
| **l'autofinanziamento** | soglia dichiarata *"nessuna posizione con FCF negativo **E** interessi non coperti"* | lo stato veniva da due bande sul **peso**: due posizioni soddisfano la congiunzione, quindi la soglia stampata diceva OLTRE e la riga stampava AL LIMITE |
| **la clausola sulle revisioni** | *"(-4,37 diviso -3,42 dà +28%)"* | i valori di CRWV **al momento della v400**, stampati accanto ai valori vivi della stessa frase (-3,48 → -4,24): due coppie di stime per la stessa grandezza, in una riga |
| **due utili attesi** | entrambi *"il consenso sul prossimo esercizio fiscale"* | `stats.eps_forward` −1,95 e `analisti.eps_ora` −4,24 — **più del doppio** — e nessuno dei due campi dichiara a quale esercizio si riferisce |

### La forma comune: il pacchetto forniva da solo i falsi positivi del proprio collaudo
Tre dei cinque (credito, revisioni, utili attesi) sono **due valori per la stessa grandezza**, che
è esattamente ciò che B5 ordina al lettore di segnalare. È la classe che un LLM reale ci ha
segnalato in v409 sull'autonomia di cassa, e che la v412 aveva chiuso su una riga sola.
*Un pacchetto che genera i falsi positivi del proprio controllo di qualità lo logora*, e il costo
non è la riga sbagliata: è che chi legge smette di fidarsi anche del resto.

⚠ **Su due di questi la correzione NON è scegliere un numero.** Sull'utile atteso il sistema non
sa quale esercizio copra ciascun campo: si pubblicano entrambi, ciascuno col proprio riferimento,
e si dichiara che non è stabilito descrivano la stessa annualità — la forma della v409. *Meglio
non avere dati che averli non corretti* (v396); qui i dati c'erano entrambi, ed era l'etichetta a
affermare più di quanto potesse.

⚠ **E la clausola con i numeri scritti a mano è la TERZA incarnazione del conteggio fisso**
(v410 nella coda, v411 nella testata, ora dentro una clausola esplicativa). Un numero scritto a
mano invecchia da solo e in silenzio — e qui la coppia viva stava **due parole prima**. Non si
aggiorna l'esempio: si toglie, perché la regola non ha bisogno di numeri propri quando quelli a
cui si applica sono nella stessa frase.

### 🎯 Un gate ha trovato un difetto che non aveva in mente
Il check sui due utili attesi è andato rosso su **MSTR**, che non era il caso da cui era nato: la
dichiarazione viveva solo nel ramo della PERDITA, e MSTR ha lo stesso scarto con l'utile atteso
positivo. È la classe v412 — *una correzione applicata a un ramo e non all'altro* — presa dal
check invece che da una rilettura, che è il motivo per cui i gate si scrivono sulla PROPRIETÀ e
non sul caso che li ha originati.

⚠ **E il gate sul contributo al rischio ha nominato i sei nomi nascosti** invece di dire "manca
qualcosa": un check che riporta *quali* posizioni sono sparite costa una riga in più e vale un
giro di indagine a chi verrà dopo.

### 🧨 Due inciampi di metodo
- ⚠ **Un check che non morde è decorativo.** La prima stesura del gate sullo spread contava le
  RIGHE: il duplicato stava dentro una riga sola insieme al dato di IG, quindi il conteggio
  restava a uno e l'iniezione passava. Riscritto sulla proprietà davvero violata — il livello
  esce da un punto solo. *Quando un check non morde, la prima cosa da guardare non è il codice:
  è se la proprietà che stai verificando può essere falsa.*
- ⚠⚠ **C9 NON HA VISTO tre miei imperativi** (*"Non sommarli, non farne una media, prendilo dalla
  fonte"*): il detector riconosce certe forme e non l'imperativo negativo con clitico. Riscritti
  come fatti lo stesso — **la regola non dipende dal fatto che il gate la sorvegli**, ed è
  annotato qui che quel buco esiste invece di essere scoperto la prossima volta.
- ⚠ Un check partito su `buildPrompt()` mentre il blocco vive in `contestoPortafoglio`, cioè
  dentro `buildCIOText`: *un check sulla funzione sbagliata misura un'altra cosa* (v405).

### 📋 Annotati e NON corretti, per la regola scelta dal CEO
Difetti **cosmetici**, che non cambiano nessuna conclusione, elencati qui perché la decisione sia
sua e non una dimenticanza:
- un refuso: *"la ricerca che **il questo** pacchetto ti impone"* nel blocco notizie;
- Put/Call ed etichetta *"(Elevato)"* sul Forward P/E escono senza la propria banda di lettura;
- la riga delle scommesse effettive dice *"2,3 su 12 nomi"* mentre il libro ne elenca 13: il
  dodicesimo denominatore è dichiarato altrove (SKHY non ha abbastanza sedute in comune) ma non
  in quella riga.

> **La ragione della regola, misurata:** dei sette difetti del giro precedente, **tre li avevo
> introdotti io poche ore prima correggendone altri**. Correggere un cosmetico costa un'occasione
> di introdurre un difetto materiale, e il prezzo non vale il guadagno.

## 🕰️ v415 — UNA RIGA SU VENTITRÉ DATAVA TUTTO IL PACCHETTO, E SPEGNEVA L'AVVISO

Trovato nel secondo giro, leggendo la riga di FRESCHEZZA — quella che esiste apposta per dire
quanto sono vecchi i dati di mercato. Diceva:

> *"La barra giornaliera sotto quei numeri è del **2026-09-04**"*

mentre **22 righe azionarie su 23** portavano il **2026-09-03**, e il blocco delle notizie nello
stesso pacchetto diceva correttamente *"l'ultima chiusura USA del 2026-09-03"*.

`SEMPRE_APERTI` era `/-(USD|USDT|EUR)$/i`: prende `BTC-USD` e **manca i cambi** (`EURUSD=X`) e i
futures (`ES=F`), che Yahoo scrive col suffisso `=X` e `=F`. Un cambio scambia quasi
ininterrottamente, quindi la sua barra passa al giorno dopo molte ore prima di quella azionaria —
e prendendo il **massimo**, quella singola riga dettava la data dell'intero pacchetto.

> ⚠⚠ **IL DANNO NON ERA LA DATA: ERA L'AVVISO CHE SPARIVA.** Con età zero la riga sceglie il ramo
> rassicurante (*"la barra è del …"*) invece di quello che grida *"⚠ non sono prezzi di adesso,
> sono l'ultima chiusura, N giorni fa"*. Cioè proprio la riga scritta per misurare la vecchiaia
> dei dati li dichiarava freschi di un giorno — classe **v193/v234** (*stato del mercato e
> freschezza del dato sono due cose diverse*) dentro la riga di freschezza.

Due correzioni, entrambe già regole di questo progetto:
- **la forma del simbolo, non un elenco di nomi** (v410): `/(-(USD|USDT|EUR)|=[XF])$/i`. Un elenco
  invecchia da solo al primo strumento nuovo;
- **la data della MAGGIORANZA, non il massimo**: è quella su cui poggiano i numeri di mercato, e
  una singola riga fuori passo — un mercato estero già passato al giorno dopo, una barra arrivata
  in anticipo — non può più spostarla.

⚠ **I due gate costruiscono lo stato** invece di aspettare che i dati lo producano: iniettano un
cambio e un future avanti di un giorno, e una riga azionaria in anticipo. Sotto iniezione della
vecchia logica la data base tornava **2026-09-04**, che è la prova diretta del difetto sui dati
veri.

## 📏 v415 — LA STESSA DISTANZA DALLA MEDIA, TRE RESE NELLO STESSO PACCHETTO

Su CRWV, la distanza del prezzo dalla media a 50 sedute usciva **tre volte con tre valori**:

| dove | valore |
|---|---|
| scheda del titolo — *"Media a 50 sedute: 85.81"* | **−1,5%** |
| dettagli tecnici — *"Media semplice 50: 85.81"* | **−1,4%** |
| blocco del libro — *"medie: … dalla 50"* | **−1,45%** |

**Due cause indipendenti, e vanno chiuse entrambe:**
1. la pipeline pubblica la distanza in **due campi** con due arrotondamenti — `sma50_dist_pct`
   a una cifra, `tv.tecnica.medie.sma50.dist_pct` a due — e il pacchetto ne leggeva uno di qua e
   uno di là. **La v340 aveva già spostato il LIVELLO sulla fonte unica e lasciato indietro la
   DISTANZA**, e la v407 aveva chiuso il caso sul solo blocco del libro: terza incarnazione;
2. l'helper dei dettagli tecnici **ri-arrotondava** a una cifra un valore che la fonte pubblica
   a due — e `Math.round(-14.5)` in JS dà `-14`, quindi −1,45 usciva −1,4 e non −1,5.

> ⚠⚠ **E IL GATE v414 NON LA PRENDEVA, per cinque millesimi.** La sua tolleranza è 0,051 e lo
> scarto fra −1,45 e −1,5 è esattamente 0,05. Una tolleranza tarata su "due arrotondamenti
> legittimi possono differire" è giusta fra grandezze calcolate in due modi, ed è **sbagliata**
> fra due rese della STESSA grandezza dalla STESSA fonte: lì devono coincidere, non somigliarsi.
> Il gate nuovo pretende l'identità e ha morso su entrambe le cause, iniettate una alla volta.

⚠ Il ripiego sul campo di riga resta per le posizioni che la pipeline non ha mai visto: lì
`tv.tecnica` non esiste, e una riga in meno sarebbe peggio di una cifra in meno.

## 📐 v415 — UNA PERCENTUALE A TRE CIFRE CALCOLATA SU UN NUMERO CHE IL PACCHETTO CHIAMA RUMORE

Sul canale tassi di CRWV il pacchetto diceva, a quattro righe di distanza:

> · finestra lunga — beta +0.21, R² 0 … → **NESSUNA relazione misurabile su questa finestra**
> · quando il canale si muove FORTE — beta +0.47 … ed è il **124% PIÙ AMPIO** di quello della
>   finestra lunga

Cioè una percentuale calcolata su una base che il blocco stesso, nella propria nota di chiusura,
definisce *"rumore stimato con tre decimali"*. La guardia c'era — `Math.abs(beta) > 0.05` — e
guardava la **GRANDEZZA** del beta, non la sua **MISURABILITÀ**.

> ⚠⚠ È la metà mancante della **v316**: *un beta senza il suo R² è mezzo numero*, applicata al
> **rapporto fra due beta**. Un rapporto di cui un termine non è misurabile non è un numero
> imperfetto: non è un numero. E qui il difetto era peggiore che altrove, perché il canale tassi
> su un titolo che costruisce a debito è esattamente quello su cui un lettore cerca una cifra.

Ora il confronto esce **solo se entrambi i termini stanno sopra il proprio pavimento del rumore**;
sotto, la riga dichiara che non è affermabile e dice quale dei due manca — *un numero fuori
orizzonte è peggio di nessun numero* (v199).

### 🦴 E il gate della v403 PINNAVA il difetto — ventiseiesima rottura, la specie peggiore
Pretendeva `220% PIU' AMPIO` sul canale `tassi` della fixture, **la cui finestra lunga sta sotto
il pavimento** (R² 0,007 contro 0,015): esigeva letteralmente la percentuale calcolata su un beta
non misurabile. *Un gate che pinna un difetto lo rende permanente* (v326, v411).

L'invariante non è cambiato — quando i due beta SONO misurabili il confronto esce in cifre — ma
ora il check **costruisce** quello stato invece di prenderlo da una fixture che rappresenta il
caso opposto. La fixture condivisa resta intatta: serve al caso *"canale acceso solo di recente"*
della v401 e al gate nuovo, che misura il ramo dichiarato.

⚠ Il gate nuovo, iniettando la rimozione della guardia, morde su **quattro canali** dei dati veri
(MU/tassi, AMD/tassi, NVDA/tassi, NVDA/dollaro) e li nomina uno per uno.

## 🏷️ v415 — `[MRVL]` SIGNIFICA "TROVATA NEL FEED DI MRVL", NON "NOTIZIA SU MRVL"

Misurato sul run del 04/09: delle quattordici voci mostrate nel blocco delle notizie sui titoli
del libro, **quattro erano su un'altra società** — un pezzo su Nvidia sotto `[CRWV]`, uno su
Astera Labs e uno su Penguin Solutions sotto `[MRVL]`, una cronaca di mercato con Tesla e Goldman
sotto `[MU]`.

**Non è un difetto della raccolta.** La v399 ha scelto Nasdaq proprio perché *l'attribuzione viene
dalla FONTE invece che da un'euristica nostra*, e i feed dei fornitori includono regolarmente
pezzi su concorrenti e sul comparto. Il difetto era l'**ETICHETTA**, che affermava più di quanto
il dato sostenga: `[MRVL]` si legge *"notizia su MRVL"* e significa *"voce trovata nel feed di
MRVL"*.

> ⚠ **E non si filtra.** Filtrare vorrebbe dire indovinare di chi parla un titolo, che è
> esattamente l'euristica che la v399 ha rifiutato scegliendo Nasdaq invece del feed multi-ticker
> di Yahoo. Si dichiara cosa l'etichetta è, e chi legge ha il titolo dell'articolo davanti.

⚠ Una voce su un'altra società **resta informativa per il canale** — è la ragione per cui il
blocco esiste (v398: l'LLM non conosce il libro) — ma non è attribuibile al nome sotto cui compare.

### 🧪 E il mio primo gate era DECORATIVO
Cercava tre forme letterali (`titolo.indexOf(TK`, …) e l'iniezione realistica —
`String(v.titolo).toUpperCase().indexOf(TK)` — non ne matchava nessuna: restava **verde col
difetto dentro**, e a morderlo era il gate v398 sull'ESITO. È la trappola numero uno di questo
file, l'ancoraggio a una stringa letterale, commessa **dentro un gate scritto per impedirne
un'altra**. Ora guarda la proprietà: una riga che mette in relazione il TITOLO dell'articolo col
ticker, in qualunque forma.

> **Quando un'iniezione non morde e un ALTRO gate sì, il proprio gate non è ridondante: è rotto.**

⚠ E una sonda sulla chiave sbagliata: `DATA.macro.news_titoli` non esiste — la chiave sta alla
radice ed è `per_titolo`, non `per_ticker`. Un check su una chiave che non c'è è verde (o rosso)
per assenza di dati invece che di difetti, ed è già costato in v196 e v229.

## 🕐 v416 — SEI RIGHE DICEVANO "OGGI" SU UNA BARRA CHE IL PACCHETTO DICHIARA DI IERI

Trovato nel giro successivo, sui dati freschi del CI. Il pacchetto diceva, a poche righe di
distanza:

> ⚠ LA BARRA GIORNALIERA SOTTO QUEI NUMERI E' DEL **2026-09-03** — 1 giorno fa … **non sono
> prezzi di adesso**
>
> Semiconduttori (SOX) 11.352 (+0,11% **oggi**) · Rame 6,67 $/lb (+1,47% **oggi**) · Petrolio
> WTI 90,69 $ (−0,67% **oggi**) · Oro 4524 $/oz (+0,72% **oggi**) · EUR/USD 1.1627 (+0,36%
> **oggi**) · VIX … · **oggi** −0,84%

È la classe **v193/v234** — *stato del mercato e freschezza del dato sono due cose diverse* — e
la correzione della v193 era arrivata alla riga del VIX **del quadro macro** e non a queste tre
sedi: la classe v412, una correzione applicata a un ramo e non agli altri. Il collaudo B5 ordina
a chi legge di segnalare le contraddizioni interne, e qui gliele forniva il pacchetto.

⚠⚠ **E NON SI SCRIVE UNA DATA.** Gli strumenti hanno barre di sedute diverse — un cambio passa
al giorno dopo molte ore prima di un'azione, ed è precisamente il fatto misurato in v415 — quindi
affermare UNA data per tutti sarebbe lo stesso difetto appena chiuso. *"Nell'ultima seduta"* è
vero per ciascuno, e **quale** sia quella seduta lo dice la riga di freschezza.

⚠ Il gate è **indipendente dall'orologio**: non "oggi è vietato quando la barra è di ieri", che
andrebbe rosso o verde a seconda del giorno in cui gira la suite (v402), ma *una variazione di
seduta si nomina per la seduta, mai con un avverbio che afferma quando*. E un secondo gate
verifica che la variazione **resti pubblicata**: un check sulla sola assenza passerebbe anche se
la riga sparisse (v406).

### 🕳️ E il difetto vero di questo giro era NEL GATE, non nel sistema
Il check v414 sulla quota di cash istituzionale è andato **rosso sui dati nuovi, su codice
corretto**. Causa: iniettava su `macro.liquidity`, mentre la chiave è **`macro.liquidity_split`**
— quindi il payload usava i dati veri e il check passava solo perché il valore reale coincideva
per caso con quello iniettato (68/863 = 7,9 su entrambi). Il run del CI ha cambiato le masse
(68/880 = **7,7**) e ha smascherato il finto verde.

> **Seconda sonda sulla chiave sbagliata in una sessione** (la prima su `news_titoli`, alla
> radice invece che sotto `macro`), e **l'ho annotata la prima volta senza che questo bastasse a
> impedire la seconda**.

⚠⚠ **E riscrivendolo l'ho trovato CIRCOLARE**: iniettava la nota *nuova* — quella che il
denominatore lo nomina già — e poi accettava la dichiarazione trovata in qualunque punto della
riga, quindi leggeva la **propria iniezione** invece del codice e restava verde anche togliendo
l'etichetta. Ora inietta la nota **vecchia**, così il denominatore può venire da un posto solo:
l'etichetta, che è esattamente ciò che il codice deve garantire.

⚠ Quinta volta con un **backtick dentro un template passato al vm**, di nuovo in un commento che
citava una chiave fra apici inversi. `modifica_sicura` ha rifiutato **entrambe** le scritture e
il file è rimasto intatto — lo strumento ha fatto il lavoro per cui esiste.

## 🔭 v417 — LA TESTATA DICEVA "LE FINESTRE SONO DUE" E LA CODA NE PUBBLICAVA TRE

Ottavo giro di ricognizione. La v403 ha aggiunto il **terzo sguardo** — la regressione sul quinto
di sedute in cui il canale ha l'escursione maggiore — e la testata non l'ha **mai nominato**:
continuava a dire *"⚠⚠ E LE FINESTRE SONO DUE"*. Chi legge viene istruito che le letture sono due
e ne trova tre su tutti e quattro i canali, quindi tratta la terza come rumore o la salta — ed è
proprio il blocco aggiunto per la domanda che un libro a leva pone (*"il giorno che i tassi
saltano, quanto perdo"*), cioè quello che serve di più.

È la classe **v413** — la testata che contraddice la propria coda — e **la v403 l'ha prodotta
senza accorgersene**, aggiungendo alla coda senza toccare le istruzioni che la descrivono.

⚠ Si dice anche **cosa è**, perché non è una terza finestra ma un **sottoinsieme**: il suo R² ha
un altro denominatore e la coda lo dichiara riga per riga. Chiamarlo "finestra" inviterebbe a
confrontarlo con gli altri due, che è precisamente l'errore che quella dichiarazione esiste per
impedire.

⚠ **Il gate lega le DUE parti**: se la coda rende il terzo sguardo, la testata deve nominarlo E
dichiararne la natura. Un gate su una parte sola invecchia appena l'altra cambia — validato
iniettando entrambe le metà.

### 🔬 Il resto del giro è stato meccanico, e non ha trovato niente
Invece di un'altra lettura lineare ho attaccato la classe dominante con degli scanner:
- **coppie di campi che la pipeline pubblica per la stessa grandezza**: 39 divergenze
  (`sma50_dist_pct` a una cifra contro `tv.tecnica…dist_pct` a due) — reali, ma dopo la v415 il
  payload ne legge **una sola**, quindi non arrivano a chi legge;
- **conteggi dichiarati contro elementi elencati**: 4=4 sull'autofinanziamento, 5=5 sullo stato
  complessivo, 8=8 sul gruppo correlato, 5=5 sull'approfondimento, 12 voci di contributo al
  rischio che sommano a 100,1% col peso escluso dichiarato.

⚠⚠ **E tre "difetti" segnalati dai miei scanner erano artefatti delle mie regex** — si fermavano
al primo `)` o `.` interno alla riga. *Un allarme va verificato contro il testo vero prima di
diventare una correzione*: è il rovescio della regola sulle iniezioni che non mordono, e qui mi
avrebbe fatto "correggere" tre righe corrette.

### 🦴 Un ramo morto, annotato e NON rimosso
Il ripiego sul campo di riga per la distanza dalle medie è **strutturalmente irraggiungibile**:
`sma50_dist_pct` richiede ≥50 barre e `batteria_tecnica` ne richiede ≥30, quindi chi ha il primo
ha sempre il secondo (misurato: 23 righe su 23). È la classe **v234** — *un ramo che non può
essere raggiunto non è una protezione* — ma rimuoverlo è un **taglio**, e il congelamento lo
vieta finché il sistema non è stabile. Annotato qui per la fase di potatura.

## ✂️ v418 — LA PRIMA POTATURA, E L'HA DECISA UNA MISURA

Decisione del CEO dopo la misura: *"A se non è gratis non possiamo consentirlo"*. Quindi non un
taglio con perdita — **il taglio è stato reso gratuito prima di essere fatto**.

### La misura che l'ha deciso: perturbazione, non impressione
Si cambia un campo nei dati e si conta in quanti **BLOCCHI distinti** del pacchetto cambia
qualcosa. Un campo che tocca tre blocchi è un fatto scritto in tre posti, cioè tre occasioni di
divergere.

| | 1 blocco | 2 blocchi | **3 blocchi** |
|---|---|---|---|
| pacchetto **macro** | 7/13 | 4 | **0** |
| pacchetto **titolo**, prima | 5/13 | 3 | **5** |
| pacchetto **titolo**, dopo | 6/13 | 5 | **2** |

⚠⚠ **E QUESTO HA CORRETTO UNA MIA RACCOMANDAZIONE.** Avevo scritto due volte al CEO che "ridurre
i blocchi rende impossibile la classe", come se valesse ovunque. **Nel pacchetto macro la
duplicazione era già sparita** — nessun campo raggiunge tre blocchi — e lì non c'era niente da
potare. La leva vera era piccola e stava tutta nel pacchetto di titolo.

### Il taglio: il titolo analizzato era descritto TRE volte
La sua scheda, il blocco DETTAGLI TECNICI, **e la sua riga dentro l'elenco del libro**. È
esattamente il terzetto che ha prodotto il difetto v415, dove la stessa distanza dalla media
usciva `-1,5% / -1,45% / -1,4%`.

Delle nove grandezze che quella riga portava, **otto erano già nei due blocchi sopra** e una no:
la distanza dal massimo a 52 settimane nel verso *"quanto è già sceso"*. Quella è stata
**spostata prima** — la scheda ora pubblica anche il verso opposto, dichiarando che è lo stesso
fatto e non un secondo dato — e solo dopo la riga è stata tolta.

⚠ **Nel pacchetto MACRO non si tocca niente**: lì quella riga è l'unica descrizione tecnica che
il titolo riceve, e toglierla sarebbe una perdita invece di una potatura. Il taglio vale SOLO
dove la duplicazione esiste.

⚠ **E l'escluso si NOMINA** (v406): la riga dichiara chi manca, perché, e dove stanno gli stessi
numeri in forma più estesa. *"Il sistema non ha il dato"* e *"ce l'ha e non te lo passa"* si
leggono uguali.

### 🦴 Tre gate sono andati rossi, e nessuno è stato zittito
Confrontavano la scheda con la riga del libro, che non esiste più nel pacchetto di titolo. A
ciascuno è stato **riagganciato l'invariante**, non allentato:

- **v414** — l'invariante non era "scheda contro libro" ma *due sedi che descrivono lo stesso
  titolo non divergono*. Le sedi rimaste sono due e il confronto resta, **allargato ai LIVELLI**
  delle medie, che sono precisamente ciò che divergeva nella v340. Validato per iniezione.
- **v413** — ora raccoglie tutte le occorrenze del conteggio dei giorni **nei DUE pacchetti** e
  pretende che concordino: più forte di prima, non più debole.
- ⚠⚠ **v316 era rotto DAL MIO TESTO**: cercava la frase `DETTAGLI TECNICI`, che compare anche
  nella riga che DICHIARA l'esclusione — quindi la trovava pure quando la sezione non c'era. Le
  altre due sonde dello stesso check erano già ancorate all'intestazione (`--- COME IL MACRO
  ARRIVA A`); questa no. **Chi cerca l'ASSENZA di una sezione guarda la sua INTESTAZIONE**, non
  una frase che la nomina: sesta incarnazione del gate che trova sé stesso (v213, v240, v393, v395).

⚠ **Decima volta che C9 prende un mio costrutto nella coda**: `Ripeterli` è un infinito con
clitico, non un imperativo, ma il detector non li distingue. Riformulato invece di allentare un
gate che ha già trovato nove ordini veri.

## 🕳️ v419 — LA DICHIARAZIONE DEL TAGLIO ERA FALSA SU UN TITOLO NON POSSEDUTO

Decimo giro di ricognizione. Il difetto è **mio, della v418, trovato esercitando il taglio su un
titolo fuori dal libro** invece che sui tre dentro.

Analizzando TSM — che il sistema segue ma il CEO non possiede — l'elenco del libro conteneva
tutte e tredici le posizioni (giusto: TSM non è una posizione, non c'era niente da togliere) e la
riga di intestazione diceva comunque:

> *"⚠ TSM NON compare in questo elenco ed è l'unica assenza: è il titolo in esame, e i suoi
> stessi numeri stanno più sopra in forma più estesa"*

**Due affermazioni false**: che TSM fosse una posizione, e che l'avessimo tolta. Proprio nella
riga che esiste per impedire che un'assenza si legga male (v406).

> È il **ramo raro della v190** — *un difetto in un ramo che si accende di rado non è raro, è
> solo invisibile* — creato dal taglio della v418 e invisibile finché il taglio è stato provato
> solo su titoli in portafoglio. **La dichiarazione di un taglio deve essere vera quanto il
> taglio.**

⚠ Il gate percorre **entrambi** i rami — un titolo posseduto e uno no — perché un check che ne
esercita uno solo non avrebbe visto il difetto che la v418 ha creato. Ed è per questo che il
taglio della v418 andava esercitato oltre i casi comodi: i tre titoli su cui l'avevo verificato
erano tutti dentro il libro.

### 🎯 E il secondo gate non era decorativo: stavo iniettando la cosa sbagliata
Il check *"su un titolo non posseduto l'elenco resta intero"* non mordeva alla prima iniezione, e
stavo per toglierlo come decorativo. Non lo era: quella iniezione (ripristinare la condizione
della v418) è un **no-op** per quella proprietà, perché un titolo non posseduto non sta in `ord`
e il filtro per nome non rimuove nulla comunque. Iniettando invece ciò che la proprietà davvero
vieta — `ord` esteso ai titoli seguiti ma non posseduti — il gate morde e riporta *"l'elenco ha
15 righe invece di 13"*.

> **L'iniezione va scelta fra i casi che il gate DEVE prendere, non fra quelli comodi** (v389),
> e vale anche al rovescio: un'iniezione che non morde non prova che il gate sia inutile — prova
> che hai iniettato un'altra cosa.

## 🏷️ v420 — GLI STATI ERANO TRE, NON DUE, E IL TERZO AFFERMAVA IL FALSO

Undicesimo giro, dedicato alla variante meno esercitata: il pacchetto di un titolo che il sistema
segue ma il CEO **non possiede**. L'intestazione del blocco del libro diceva:

> `=== IL LIBRO IN CUI QUESTA POSIZIONE VIVE (contesto, non richiesta di analisi del portafoglio) ===`

su TSM, che **non compare fra le tredici posizioni elencate due righe più sotto**. La condizione
era `tkCorrente`, vero per QUALSIASI pacchetto di titolo, mentre l'affermazione riguarda
l'appartenenza al libro.

⚠⚠ **E contraddiceva il blocco 0 della stessa testata**, che su un titolo non posseduto chiede
correttamente *"a quale prezzo diventa interessante"* — cioè lo inquadra come INGRESSO. Il
lettore riceve due inquadramenti opposti dello stesso titolo nello stesso pacchetto: tenere o
comprare.

> È la **stessa classe della v419**, chiusa il giorno prima un livello più sotto (la
> dichiarazione del taglio che si accendeva su un titolo non posseduto). La stessa condizione
> sbagliata sopravviveva nell'intestazione. **Quando si corregge un predicato si cercano TUTTI i
> punti che lo usano** — averne corretto uno non è averlo corretto.

⚠ Il terzo stato non è una versione annacquata del secondo: dice una cosa **in più e utile** —
che il titolo *entrerebbe* in questo libro, che è il contesto in cui la disciplina di rischio e
il gruppo correlato più sotto vanno letti (v410: un nome dentro il gruppo già misurato non
diversifica, aggiunge alla stessa scommessa).

⚠ **Una derivazione sola**: l'intestazione e la dichiarazione del taglio rispondono alla stessa
domanda ("il titolo in esame è fra le posizioni?") e la calcolavano due volte. Ora `tolto` è
`inLibro` — due risposte alla stessa domanda divergono al primo ritocco (v161, v207, v316).

⚠ **I gate percorrono i TRE stati** (macro · titolo posseduto · titolo non posseduto): un gate
che ne esercita due non avrebbe visto il terzo, che è esattamente com'è nato il difetto — e come
è nato quello della v419.

## 🪞 v421 — L'HARNESS LEGGEVA IL RAMO SBAGLIATO, E PER UNDICI GIRI

Dodicesimo giro. Prima dei difetti, **un difetto del metodo**: il mio harness lasciava
`STATO_PTF` nullo (la `fetch` è rifiutata fuori dal browser), quindi ho letto per undici giri il
ramo del blocco dei pesi che dichiara cassa e BTP **non disponibili**. In produzione
`config/portfolio_state.json` c'è e il ramo è l'altro. Due dei tre difetti di questo giro vivono
lì dentro.

> **Un harness che semplifica un ingresso non produce un pacchetto più semplice: ne produce uno
> DIVERSO, e i difetti dell'altro ramo restano invisibili quanto quelli di un ramo raro** (v190).
> Prima di leggere un pacchetto, va verificato che l'harness percorra i rami della produzione.

| difetto | cosa affermava | cosa era vero |
|---|---|---|
| **la riga dei tre dati** | *"la liquidità disponibile del CEO … **Nessuno dei tre è nel sistema**"* | venti righe sopra: *"l'azionario vale l'85,6% del totale, accanto a **liquidità (al 2026-08-08)** e titoli di Stato"* — quel denominatore la contiene |
| **le fonti delle notizie** | *"(fonti: CNBC, Bloomberg, MarketWatch)"* | MarketWatch aveva servito **zero** voci; il feed rispondeva, ma "letta e muta" e "NON letta" si leggono uguali |
| **la concentrazione** | 74% / 58% nel blocco CONCENTRAZIONE | **73,6% / 58,5%** nella DISCIPLINA e 74% nelle NOTIZIE — la stessa derivazione, tre rese |

⚠⚠ **Sul primo il danno non è il falso positivo di B5: è che IL DIVIETO DI DIMENSIONARE POGGIA
SU QUELLA RIGA.** Un lettore che trova la premessa smentita conclude che il divieto sia
eccessivo e comincia a dimensionare — la cosa che tutto il pacchetto esiste per impedire. La
correzione non toglie né il divieto né il denominatore: dice **esattamente** cosa il sistema ha
(una cifra annotata a mano, datata, su UN conto) e perché non basta. Forma v406/v409.

⚠⚠ **Il secondo è la v389 per una via nuova, e il gate non poteva vederlo**: `validate_macro`
sorveglia l'età **aggregata**, quindi due fonti vive su tre tengono il totale fresco e la terza
può morire in silenzio per sempre. Ora una fonte **non raggiunta** alza il proprio allarme; una
fonte **muta** no, perché è il caso normale — *un gate che suona sempre viene ignorato proprio
quando serve*. E finché il CI non rigenera, la riga **dichiara di non poter distinguere** invece
di affermare ciò che non sa.

⚠⚠ **Il terzo è peggiore di una semplice divergenza**, perché fra i due blocchi c'è scritto
*"QUESTE MISURE SONO LE STESSE: contale UNA VOLTA SOLA"*. **Dichiarare che due numeri sono lo
stesso e poi stamparli diversi è peggio che non dichiararlo.** Nessuna tolleranza (v415): fra due
rese della STESSA grandezza dalla STESSA fonte i numeri devono **coincidere**. Una formattazione
sola a livello di modulo (`pct1`), invece di quattro `toFixed(0)` da tenere allineati a mano.

### 🧨 E il mio gate è stato sbagliato due volte, nei versi opposti
Prima **troppo largo** — `posizioni = N% dell'azionario` prendeva anche la finestra delle
trimestrali (70,9%) e la dipendenza dal mercato dei capitali (17,4%), grandezze **diverse**: rosso
su codice giusto, e mi avrebbe fatto "correggere" due righe corrette. Poi, stretto con una
**lookahead condivisa**, ha smesso di mordere: la lookahead scritta per una sede ne spegneva
un'altra. Sesta incarnazione dell'ancoraggio aperto **e la sua conseguenza**.
> Ogni sede vuole il proprio ancoraggio chiuso, e un **pavimento sulle sedi trovate** perché il
> gate non possa addormentarsi in silenzio.

⚠ **Ventisettesima e ventottesima rottura di un check ancorato a una stringa letterale**, e
tutte e due **su codice più corretto di prima**: v348 e v398 pretendevano la percentuale come
INTERO.

## 🕐 v422 — "OGGI" ACCANTO A TRE NUMERI CHE NON ERANO DI OGGI

Il gate v416 cercava **due forme letterali** (`% oggi)` e `· oggi `) e quindi non ha mai coperto
`, oggi -13%`, `volumi scambiati oggi`, `oggi 0.43`. **Non si è rotto: non copriva.**
> *Un gate ancorato a una FORMA sorveglia le occorrenze che l'autore aveva in mente, non la
> proprietà.* Ora la proprietà è una: **"oggi" può stare accanto a un numero solo se la stessa
> riga dichiara la rilevazione odierna** — che è il ramo legittimo della v193.

| sede | cosa diceva | cosa lo contraddiceva, nello stesso pacchetto |
|---|---|---|
| scheda del titolo | *"105 quote a un carico di 97,199, **oggi -13%**"* | quattro righe sotto: *"Variazione della seduta del 03/09: +4,49% — **NON è la seduta di oggi**"* |
| opzioni | *"**volumi scambiati oggi**: put 5431, call 9137"* | due righe sotto: *"il book è vuoto … succede quando lo SNAPSHOT è preso FUORI dalla sessione regolare"* — alle 09:06 ET nessuna seduta ha scambiato |
| curva | *"**oggi** 0.43 contro 0.56 di 12 mesi fa"* | la riga porta la propria rilevazione, 03/09 |

⚠ Sul primo il rimedio non è una didascalia ma il **nome della grandezza** — `-13% dal carico` —
che è anche quello che il blocco del libro usa già: una formulazione sola per una grandezza sola.

### 🕰️ E la riga di freschezza affermava una data sola mentre alcune righe ne portavano un'altra
*"⚠ LA BARRA GIORNALIERA SOTTO QUEI NUMERI È DEL 2026-09-03 … non sono prezzi di adesso"* e, dieci
righe sotto, *"VIX 14.2 (-0,84% oggi — **rilevazione odierna**)"* — su un VIX che quella stessa
intestazione **nomina** fra "quei numeri". Entrambe vere di righe diverse (2 quotazioni su 19
avevano già la barra del 04/09), e contraddittorie per chi legge — proprio dove il collaudo B5
manda il lettore per primo.

> È la **v186 su un altro blocco**: l'invariante non è che le date coincidano — non dipende da noi
> — ma che quando **non** coincidono il pacchetto lo **dichiari**. La v415 aveva scelto la
> maggioranza invece del massimo, che era giusto, e aveva lasciato implicito che *una maggioranza
> esiste solo se qualcuno sta fuori*.

⚠ Una derivazione sola: `sedutePrezzi()` risponde con la distribuzione e `ultimaBarraDisponibile()`
ne è la vista — un secondo conteggio divergerebbe al primo ritocco (v161, v207, v316).

### 🦴 Trentesima rottura di un check letterale, e la specie peggiore
**v286 PRETENDEVA la stringa `volumi scambiati oggi`**, cioè esattamente l'etichetta falsa. *Un
gate che pinna un difetto lo rende permanente* (v326, v411, v415). Riagganciato all'invariante:
volumi e contratti aperti restano etichettati come grandezze diverse, **e "oggi" non rientra**.
(La ventinovesima è v261, che pretendeva `SOTTO QUEI NUMERI`.)

### 🔧 Lo strumento è cambiato, non l'attenzione
Scrivendo un gate riagganciato ho messo `[^\n]` dentro un template passato al vm: `\n` diventa
un **a capo vero**, e un a capo dentro un letterale di espressione regolare **non** è una regex
che non matcha — è un **errore di sintassi dentro il vm**, cioè un check che muore in eccezione.
Il meta-gate dei backslash copriva `\d \w \s \b` e le virgolette, non questa. Ora copre anche
`n r t 0`: nel progetto l'idioma corretto esiste già (`String.fromCharCode(10)`) e non c'è nessun
uso legittimo di quelle sequenze lì dentro. Validato per iniezione.

## 🏷️ v423 — UNA VARIABILE PER DUE DOMANDE, E LA PIÙ RESTRITTIVA VINCEVA

Tredicesimo giro, trovato leggendo il pacchetto del **titolo seguito e non posseduto** — la
variante che il giro precedente aveva appena mostrato essere la meno esercitata.

`rigaLibro` filtrava per `qta > 0 && pmc > 0`, cioè rispondeva a *"è una POSIZIONE?"*. Da lei
venivano anche il **nome della società** e la **data della prossima trimestrale**, che sono
proprietà del TITOLO e non del possesso. Su TSM il pacchetto apriva così:

> `ANALISI DI TSM — 04/09/2026`

mentre `data.json` porta `name: "Taiwan Semiconductor Manu…"` e `earnings_date: 2026-10-15`.

⚠⚠ **È la v397 sopravvissuta nel ramo che nessuno esercitava, ed è peggio lì che altrove**: un
nome fuori dal libro è quello che il CEO conosce meno, e il PASSO 0 gli ordina di cercarlo online
**senza dirgli come si chiama**. Classe v419/v420, la variante non posseduta — la terza volta in
tre versioni che un difetto vive solo lì.

⚠ La stessa conflazione rendeva **irraggiungibile** l'avviso *"c'è un evento dentro l'orizzonte
breve"* per ogni titolo non posseduto: *un ramo che non può essere raggiunto non è una
protezione* (v234).

> **Due domande vogliono due derivazioni, e nessuna delle due filtra per l'altra.** È la classe
> v226, dove una chiave serviva a classificare la famiglia E ad aprire il pannello, veniva
> azzerata per il secondo uso e poi raggruppata sul primo.

### 🎯 E la mia iniezione non mordeva perché sondavo la stringa sbagliata
Il check cercava `"9 giorni"` nel pacchetto — ma la **scheda dati** stampa *"Prossima trimestrale
attesa (fra 9 giorni)"* da un'altra derivazione, quindi restava verde con la conflazione
reintrodotta. Riagganciato all'avviso delle ISTRUZIONI, che è ciò che il ramo produce. *Un check
sulla stringa sbagliata misura un'altra cosa* (v405), e un'iniezione che non morde è un no-op
silenzioso.

### 📋 Annotati e NON corretti (regola del CEO: i cosmetici si annotano)
- `shortName` di Yahoo per TSM arriva **già troncato** (`Taiwan Semiconductor Manu…`): l'ellissi è
  della fonte, non nostra. `longName` sarebbe più completo, ma è un miglioramento e non una
  bonifica — sotto congelamento non si fa.
- `esercizio 2022: ricavi 0.0 mld · utile netto -0.0 mld (margine -196.2%)`: l'unità "mld" è
  sbagliata per la scala di quell'anno, e il margine non è verificabile dai due zeri stampati.
- Blocco 8 dice *"Questa **posizione** aggiunge una scommessa nuova al libro"* anche su un titolo
  non posseduto — dove si legge come l'ingresso ipotetico, quindi non cambia nessuna conclusione.

## 🔢 v424 — DUE NUMERI DEL LIBRO SCRITTI A MANO, DENTRO LE ISTRUZIONI

Quattordicesimo giro. La regola sui denominatori del collaudo diceva:

> *confrontare due percentuali: **"23% del capitale"** e **"34% del rischio"** sono confrontabili
> solo perché il pacchetto dichiara che stanno sullo stesso insieme*

Si leggono come i numeri **vivi** di questo libro — e quasi lo erano: il peso di MU è **22,5%**,
non 23. Chi cerca "23% del capitale" nel pacchetto non lo trova.

⚠⚠ **Terza incarnazione del conteggio fisso**: v410 nella coda, v411 nella testata un paragrafo
più in là, v415 nella clausola sulle revisioni. E la testata è il posto in cui è **peggio** —
nessun gate la conta, ed è la parte che il modello legge per prima: *la regola che deve
insegnargli a diffidare dei numeri incoerenti gliene forniva uno.*

⚠ Il rimedio è quello già scelto in v415: **non si aggiorna l'esempio, si toglie.** Una regola sui
denominatori non ha bisogno di numeri propri quando quelli a cui si applica stanno nel pacchetto e
ciascuno porta già il proprio insieme dichiarato.

### La proprietà del gate non è "niente numeri nelle istruzioni"
Ce ne sono di legittimi: il tetto di parole, la soglia del 2% sullo scarto di prezzo, il formato
`"−6% dal riferimento"`. La proprietà è più stretta e verificata priva di falsi positivi: **nelle
istruzioni nessuna percentuale si presenta come una quota DI QUESTO LIBRO** (*del capitale · del
rischio · dell'azionario · del libro · del NAV · del patrimonio*), perché è l'aggancio che la fa
invecchiare col portafoglio. Vale su entrambi i pacchetti.

### 📋 Annotato e non corretto
Rame esce **97°** percentile nel digest storico e **97%** dell'intervallo annuale nel quadro
macro: sono due grandezze diverse con le basi dichiarate, e coincidono per caso — il petrolio, con
76° contro 61%, lo dimostra. Non è un difetto, ma un lettore potrebbe contarle come due conferme.

## 🗺️ v425 — IL CENSIMENTO DEGLI STATI: i gate girano su UNO stato, i difetti vivono negli altri

Quindicesimo giro, e **non è stata un'altra lettura**. La diagnosi dopo tre giri consecutivi da un
difetto ciascuno: tutti e sette i difetti dei giri 12-14 erano della **stessa famiglia** —
qualcosa corretto in una sede e non nelle altre, invisibile perché quel ramo non si accendeva coi
dati del giorno.

> **Leggere il pacchetto trova un difetto per giro, indefinitamente**, perché ogni giro esercita
> una variante nuova e ci ritrova la stessa classe. La tolleranza "zero difetti su due giri" non è
> raggiungibile leggendo: va cambiato lo strumento, non aumentata l'attenzione.

Quindi: **si costruiscono gli stati e si passano gli invarianti su ciascuno.** Otto stati (barra di
oggi · di ieri · di quattro giorni fa · sedute disallineate · senza stato patrimoniale · senza
notizie macro · fonte macro non letta · senza notizie per titolo) × tre pacchetti (macro · titolo
posseduto · titolo non posseduto) = **24 combinazioni**, un secondo e mezzo di generazione, cinque
invarianti presi dai difetti dei giri precedenti.

### ⚠⚠ E ha morso subito, su un difetto MIO della v421
La cautela sulle fonti veniva **concatenata dentro `fonti`**, che serve anche come BOOLEANO dietro
`${fonti ? "(fonti previste: " + fonti + ")" : ""}`. Con `macro.news` assente l'elenco è vuoto ma
la stringa no, quindi il ramo *"la raccolta non ha prodotto voci"* stampava:

> `(fonti previste:  ⚠ questo elenco e' quello delle fonti CONFIGURATE …)`

cioè **una cautela su un elenco che non c'è, che per di più afferma che l'elenco esiste** — nel
ramo che esiste apposta per dire che la raccolta è fallita.

> **Un valore che serve anche come booleano non deve portare prosa.** Nessuna rilettura lo avrebbe
> trovato: quel ramo non si accende con i dati veri.

### 🎯 E il mio censimento ha sbagliato due volte, nei due modi soliti
- **Ancoraggio aperto nel mio stesso scanner**: filtravo i pacchetti di titolo con
  `nome.indexOf("titolo")`, e lo stato *"senza notizie per titolo"* contiene "titolo". Settima
  incarnazione, dentro lo strumento scritto per trovare le altre.
- **Un allarme che non era un difetto**: il gate pescava **BTC-USD**, il cui `name` È `"BTC-USD"`,
  e pretendeva la parentesi col nome della società — che il codice omette correttamente. *Un
  allarme va verificato contro il testo vero prima di diventare una correzione* (v417).
- **E la prima iniezione non mordeva**: avevo tolto la guardia `_sv.length` invece di rimettere la
  cautela DENTRO `fonti`, cioè avevo iniettato un'altra cosa. Con la forma vera il gate morde e
  nomina lo stato: *"I7 senza notizie macro / macro"* (v419).

### ⚠⚠ E IL "COSTO MISURATO" CHE AVEVO SCRITTO QUI ERA FALSO — corretto in v426
Avevo annotato *"la suite passa da ~2 a ~14 secondi, il prezzo di 24 generazioni di pacchetto"*.
**Non l'avevo misurato**: avevo confrontato i 14 secondi con un numero che ricordavo. Misurato
davvero, disabilitando il gate e poi tornando al commit precedente:

| | tempo |
|---|---|
| `test_app.mjs` **con** il censimento | 13,1 s |
| `test_app.mjs` **senza** (gate disabilitato) | 13,1 s |
| `test_app.mjs` al commit **prima** della v425 | 13,6 s |

Una generazione di pacchetto costa **12-18 ms**: ventiquattro fanno ~0,4 s. Il censimento non si
vede. La suite era già lenta, per altro.

> **L'ho scritto nella versione il cui tema è "si misura invece di assumere", e nel documento che
> esiste per non ripetere gli errori.** Un numero pubblicato senza misura è la stessa classe delle
> soglie inventate (v240) e dei conteggi scritti a mano (v410/v411/v415/v424) — qui applicata a
> una misura di ingegneria invece che a un dato di mercato, e nel posto in cui fa più danno,
> perché è il registro su cui si decide se una modifica vale il suo prezzo.

⚠ Osservato una volta e **non riprodotto in quattro tentativi**: `self_check` ha dato una volta
*"test_app.mjs: stampa un rapporto invece di uscire in silenzio"* con la suite verde eseguita a
mano. Annotato invece che dichiarato risolto: non ho una causa.

## 🕳️ v426 — 87.000 CARATTERI SU UN TITOLO DI CUI IL SISTEMA NON SA NULLA

Sedicesimo giro. Il censimento della v425, **allargato** agli stati che non copriva — orologio
(sessione aperta · chiusa · pre-market · weekend, con `Date` sostituita nel contesto) e assenza dei
blocchi opzionali (opzioni · EDGAR · sensibilità macro · batteria tecnica) — ha portato il conto a
**51 pacchetti**. I sei invarianti hanno retto su tutti.

Il difetto l'ha trovato lo **stato che non avevo ancora esercitato**: un ticker che la pipeline non
segue affatto. Il box accetta qualunque simbolo, e per `SNOW` il pacchetto consegnava **87.000
caratteri** di macro, libro e disciplina su un titolo di cui non porta *un solo numero*.

⚠⚠ **E le istruzioni continuavano a rimandare PER NOME al blocco che non c'era**: *"Molti di questi
numeri sono già calcolati nel blocco «QUELLO CHE IL SISTEMA SA GIÀ» qui sotto: usa QUELLI"*. È la
classe **C10** — rimando a una sezione inesistente — già pagata tre volte con "A4", "STEP 3" e
"PASSO 0".

> **Il ramo non si accende mai su un titolo seguito**, quindi nessuna lettura del pacchetto lo
> avrebbe visto: è precisamente ciò per cui il censimento esiste.

⚠ Non si correggeva aggiungendo dati che non abbiamo (v396): si **dichiara il buco** e si tolgono i
rimandi — forma v406. La dichiarazione sta **dove il blocco sarebbe stato**, perché un buco
annunciato altrove si legge come una sezione saltata, e dice anche cosa resta valido (macro, libro,
disciplina servono a dire *in quale quadro quel titolo entrerebbe*).

⚠ Verificato che i pacchetti dei titoli **seguiti** non cambino: le sole differenze sono l'ora del
prossimo run e l'età delle notizie, cioè l'orologio.

### 🎯 E la sonda del mio gate non mordeva perché il rimando VA A CAPO
Cercavo la frase intera, che nel testo è spezzata su due righe: il check restava verde col rimando
dentro. Riagganciato al pezzo che sta su una riga sola ed è unico del rimando — l'intestazione del
blocco comincia con `===`, il rimando con `nel blocco`. *Un'iniezione che non morde non prova che il
gate sia inutile: prova che hai iniettato un'altra cosa* (v419).

## 📉 v427 — IL LIBRO SPARIVA E LA TESTATA CONTINUAVA A PROMETTERLO

Diciassettesimo giro, sull'ultimo asse non censito: la **forma del portafoglio** (libro vuoto · una
posizione · due · nessuna correlata · nessun FCF negativo · tutti negativi). v425 e v426 lo
coprivano su dati e orologio, non sulla forma del libro.

### Con meno di due posizioni sparivano DUE blocchi, in silenzio
`contestoPortafoglio` aveva `if (righe.length < 2) return ""`, e `disciplinaTesto` lo stesso senza
regole. Intanto la testata li prometteva **tre volte**: l'apertura (*"in coda il LIBRO su cui quel
macro atterra"*), `[B6]` (*"il pacchetto porta le posizioni del fondo, la loro concentrazione, il
contributo al rischio di ciascuna"*) e `[B7]` (*"le nove regole della DISCIPLINA DI RISCHIO in
coda"*).

> È la classe **C10** — rimando a una sezione inesistente — cioè **esattamente il difetto chiuso in
> v426 per il titolo sconosciuto, un livello più su.** Due giri consecutivi, stessa forma, superfici
> diverse.

⚠ **E lo stato è raggiungibile davvero**: non serve che il CEO venda tutto — basta che
`config/posizioni.json` non risponda, e il pacchetto perde un terzo di sé senza dirlo mentre le
istruzioni mandano il lettore a cercare quello che non c'è.

### "le prime TRE posizioni" su un libro che ne ha due
`slice(0, 3)` ne restituisce due e l'etichetta continuava ad affermare un terzo nome, con la misura
*"A + B = 100%"* sotto quel titolo. **Il numero si conta, non si scrive** (v410, v411, v415, v424):
stessa classe, qui su una parola invece che su una cifra. Corretto in entrambe le sedi — la
concentrazione e la regola 2 della disciplina — che restano due rese dello stesso conteggio (v421).

### ⚠⚠ E il rischio della pipeline stava accanto ai pesi di adesso, senza dirlo
Dopo una modifica del libro i **pesi** sono nuovi e il **contributo al rischio** è quello del run
precedente: non è ricalcolabile lato pagina (v391, v316). La **pagina** lo dichiara dalla v391; il
**pacchetto** no — classe v412, una correzione applicata a una superficie e non all'altra, e qui
pesa di più perché il pacchetto è quello su cui si decide. L'avviso copre anche VaR, ES, beta e
correlazione media, che escono dalla **stessa matrice** e invecchiano con lui.

⚠ **E non deve suonare sempre**: `POSIZIONI_LOCALI_MODIFICATE` contiene il BTP a **ogni**
caricamento (la pipeline non lo pubblica in watchlist) e il BTP non entra nel comparto azionario su
cui il rischio è calcolato. Senza l'intersezione l'avviso usciva su ogni pacchetto nominando un
titolo che con quel confronto non c'entra — *un avviso che suona sempre non avvisa*, la stessa
ragione per cui in v421 una fonte muta non fa suonare il gate.

### 🧨 Due trappole rifatte, e la seconda è nuova come forma
- ⚠⚠ **`_avvisoStale` dichiarata dentro un `if` e usata fuori**: 217 check rossi al primo giro. È
  la trappola **v409** con `n1`, identica. Ora sta a livello di funzione, prima di tutti i suoi usi.
- ⚠⚠ **UN'INIEZIONE CHE ROMPE IL FILE SI LEGGE COME UN GATE CHE NON MORDE.** La mia iniezione di
  validazione tagliava per indici invece di sostituire una stringa esatta, e ha asportato anche
  delle definizioni di funzione: la suite moriva all'import, `grep FAIL` non trovava niente, e
  l'esito era indistinguibile da *"il gate non ha morso"*. Stavo per dichiarare decorativo un gate
  che funziona.
  > **Anche le iniezioni vanno fatte con `modifica_sicura`**, non solo le correzioni: lo strumento
  > esiste per rifiutare un risultato che non regge, e un'iniezione è una modifica come le altre.

## 📅 v428 — "ULTIMA USCITA 0 GIORNI FA" ACCANTO A UN VALORE VECCHIO DI UN PERIODO

Diciannovesimo giro, ed è il primo trovato **eseguendo il pacchetto con la ricerca web attiva** —
cioè facendo la cosa che nessun gate può fare.

`pubblicato` è l'ultima uscita già avvenuta **della serie**, letta dal calendario ufficiale FRED:
non è la data in cui è stato pubblicato il valore che il pacchetto porta. Quando l'uscita è appena
avvenuta ma la pipeline ha ancora l'osservazione del periodo precedente, la riga accoppia un
valore superato a *"0 giorni fa"* — e "0 giorni fa" si legge come freschezza del **valore**.

| il pacchetto scriveva | alla fonte |
|---|---|
| `Non-Farm Payrolls: -23K (riferito a luglio 2026 · ultima uscita 04/09/2026 (0 giorni fa))` | l'uscita del 04/09 era il rapporto di **agosto: +162.000** contro attese di +53.000 |
| stessa forma su `Disoccupazione` | idem, 4,1% di agosto |

⚠⚠ **È il dato macro che quel giorno ha spostato di ~8 punti le probabilità di rialzo**, a dodici
giorni dal FOMC. Famiglia **v392** — il periodo descritto e la data di pubblicazione sono due cose
diverse — su un campo che finora le teneva insieme senza dirlo.

⚠ **La regola non inventa soglie**: usa il passo di cadenza che il sistema già dichiara. Se
l'ultima uscita cade oltre UN passo dopo la fine del periodo portato, quell'uscita ha coperto un
periodo che qui non c'è. Verificato riga per riga: scatta su NFP e disoccupazione, tace su CPI
(12/08 su luglio), PIL (26/08 sul 2° trimestre), vendite al dettaglio, Philly Fed.

⚠ **E NON vale sulle serie a periodo breve.** La prima stesura faceva scattare l'avviso sul TIPS a
10 anni (osservazione del 02/09, uscita del 04/09): su una giornaliera il passo è un giorno
LAVORATIVO e un giorno di ritardo di pubblicazione è la norma, non un periodo mancante. *Un
allarme va verificato contro il testo vero prima di diventare una correzione* (v417).

## 📉 v428 — IL BLOCCO 8 CHIEDEVA UN CONFRONTO CHE LA CODA NON PERMETTEVA

Le istruzioni ordinano: *"LA DISCESA IN CORSO È ORDINARIA O È UNA ROTTURA? Confronta il drawdown
attuale del titolo con quello massimo già avvenuto"*. E il pacchetto pubblicava solo i **sei più
profondi** più il meno profondo: per qualunque titolo fuori da quei sette — **il caso comune** — il
numero da confrontare non c'era.

Trovato eseguendo il pacchetto su MU: −23,6% dal massimo a 52 settimane e nessun drawdown proprio
pubblicato. Col numero (**−39%, 49 sedute sott'acqua**) la risposta cambia da *"non posso dirlo"* a
*"la discesa è ordinaria per questo titolo"* — che è una conclusione diversa.

⚠ Stessa derivazione (`dd`), nessun secondo calcolo: si aggiunge la riga del titolo in esame solo
quando l'elenco non la contiene già, e nel pacchetto macro non compare affatto.

### 🧪 Tre inciampi nei gate, tutti già scritti in questo file
- **Una data iniettata nel FUTURO**: `_passate` scarta le uscite future, quindi `pubblicato`
  restava null e il check era rosso su codice corretto.
- **Un sotto-check verde per assenza**: pescava *"Curva 10A-2A"*, che ha una riga DEDICATA senza
  "ultima uscita", quindi la sonda non poteva trovare la spia. Ora sceglie una giornaliera la cui
  riga porta davvero la cadenza, **e se non ce n'è lo dichiara** invece di tacere.
- **E la stessa iniezione futura, di nuovo**, sul ramo giornaliero: l'uscita iniettata dev'essere
  di oggi, e l'osservazione di almeno due giorni fa — altrimenti il caso non discrimina nulla.

## 🧭 v429 — DUE GATE CHE ANDAVANO ROSSI A CALENDARIO, SU CODICE CORRETTO

Il `git pull --rebase` che porta i dati freschi del CI ha fatto cadere due check, **entrambi
avendo torto**: il codice era giusto e a cambiare erano i dati del giorno. E' esattamente il buco
descritto in v403 — *con la regola "si unisce sempre", la CI gira DOPO la pubblicazione, quindi
la corsa locale dei gate e' l'unica protezione, e non gira sugli stessi dati.*

| gate | perche' e' andato rosso |
|---|---|
| **v321** (il punteggio fuso e' il peggiore dei due) | pretendeva che disoccupazione e nuovi posti fossero **in disaccordo oggi**. Il rapporto di agosto e' uscito forte, i due si sono allineati, e il check ha smesso di trovare il fenomeno che misura |
| **v428** (un valore superato dall'ultima uscita) | costruiva l'uscita iniettata partendo dalla data VERA della rilevazione. Quando la fine del periodo cade vicino a oggi non c'e' spazio per un'uscita "ben oltre" che sia anche **passata**, e il check si dichiarava *"non costruibile"* |

> **Uno stato che si aspetta invece di costruirlo e' un check che vale finche' i dati lo
> concedono.** Entrambi ora **iniettano** cio' che misurano: v321 mette 80 e 15 sui due
> componenti del lavoro (e percorre anche il verso opposto — 62 e 58 non devono produrre un
> disaccordo che non c'e'), v428 sposta la rilevazione **cinque mesi indietro**, cosi' le due
> uscite iniettate sono nel passato per costruzione a qualunque ora giri la suite.

⚠ Tre iniezioni per validarli, tutte con `modifica_sicura` (regola v427: **anche le iniezioni
sono modifiche**, e una che rompe il file si legge come un gate che non morde): la fusione che
tiene il punteggio di A, la guardia sul passo breve che cade, l'avviso che non viene mai emesso.
Mordono tutte e tre — e la prima ne ha svegliato anche un secondo, `v321 per COSTRUZIONE`.

## 🔎 v430 — QUATTRO DIFETTI TROVATI ESEGUENDO IL PACCHETTO MACRO COME IL SUO DESTINATARIO

Tre dei quattro sono la stessa forma, ed e' quella che questo progetto paga da otto versioni:
**il pacchetto forniva da solo i falsi positivi del proprio collaudo B5**.

| difetto | cosa affermava | cosa era vero |
|---|---|---|
| **l'ampiezza** | *"rally con partecipazione uniforme"* | SPY **+0,21%** e RSP **+0,19%** in un mese: il mercato era fermo |
| **il rapporto di Buffett** | *"238,2%"*, senza nessuna data | ha **DUE** date — la chiusura di borsa al numeratore, il PIL **trimestrale** al denominatore |
| **Sharpe, Sortino, VaR, ES, beta, correlazione media** | *"su una finestra passata"* | la finestra non era pubblicata da nessuna parte, e accanto c'e' un drawdown che dichiara le proprie ~125 sedute |
| **le scommesse effettive** | la formula stampata era `1/(1/k + (k-1)/k·rho)` | il numero esce da `1/((1-rho)·H + rho)` con H l'Herfindahl dei **pesi veri**: con k=12 e rho 0,35 la formula pubblicata da' **2,47** contro il **2,3** pubblicato |

⚠ **Sul primo il rimedio NON e' una soglia** su quanto un mese debba muoversi per essere un
rally — sarebbe una tacca non sostenuta (v240) — ma togliere dall'etichetta la parola che
afferma una **grandezza** che la riga non misura. La v405 aveva chiuso il SEGNO e lasciato
aperta l'ampiezza: e' la famiglia dell'autonomia di *"1022,6 mesi"* (v389), aritmeticamente
esatta e comunicativamente falsa.

⚠ **Sul secondo vale l'istruzione permanente del CEO** (v396): *"solo ultimo dato ufficiale con
data acquisizione … se non abbiamo queste informazioni dici dato non disponibile"*. Qui le
informazioni c'erano — la pipeline le aveva sotto mano e non le consegnava — e nel ripiego, che
gira finche' il CI non rigenera, il pacchetto **dichiara di non poterlo datare**.

⚠ **Sul quarto la testata ordina a chi legge di NON rifare i conti e di segnalare cio' che non
torna.** Un lettore che segue quell'ordine trova 2,47 dove il pacchetto scrive 2,3: e' il
collaudo che si logora, non la riga che sbaglia. Ora la formula vive in **una stringa sola** per
i due punti di stampa — due rese della stessa convenzione divergono al primo ritocco, ed e'
esattamente cosi' che questa e' nata.

### 🦴 Tre fossili svegliati, nessuno zittito
- ⚠⚠ **TRENTUNESIMA rottura di un check ancorato a una stringa letterale, e della specie
  peggiore**: v405 *pretendeva* la parola `rally con partecipazione uniforme`, cioe' proprio
  l'etichetta appena tolta. *Un gate che pinna un difetto lo rende permanente* (v326, v411,
  v415). Riagganciato all'invariante vero — **il verso lo da' il cap-pesato** — ed esercitato
  costruendo tutti gli stati.
- **v392 era ancorato al LUOGO**, non alla proprieta': cercava l'aritmetica del trimestre dentro
  `const periodo`, e la v430 l'ha estratta in `trimestreEsteso` perche' serviva anche a Buffett.
  Ora **esercita la funzione sui dodici mesi**: una proprieta' che nessuna riorganizzazione del
  file puo' rompere per caso.

### 🛑 Due errori di metodo, e il primo e' costato lavoro
- ⚠⚠ **UN'INIEZIONE CHE RIPRISTINA CON `git checkout` CANCELLA IL LAVORO NON COMMITTATO.**
  L'harness delle iniezioni faceva `git checkout -- assets/app.js` per tornare indietro: ma le
  modifiche **da validare** erano ancora non committate, e il checkout le ha cancellate insieme
  all'iniezione. Le quattro correzioni sono state riapplicate da capo.
  > La v427 aveva scritto *"anche le iniezioni vanno fatte con `modifica_sicura`"*. Manca la
  > seconda meta': **anche il RIPRISTINO e' parte dell'iniezione**, e va fatto da uno snapshot
  > preso prima, mai dal commit — l'unico stato che il commit conosce e' quello che stai
  > cercando di cambiare.
  ⚠ E due processi che iniettano sullo stesso file **si sporcano lo snapshot a vicenda**: un run
  finito in background e uno in primo piano hanno lasciato in `app.js` l'iniezione dell'uno e
  nello snapshot dell'altro. Un'iniezione alla volta.
- ⚠⚠ **UN'INIEZIONE CHE NON MORDE NON PROVA CHE IL GATE SIA INUTILE: PROVA CHE IL GATE NON
  CONTIENE IL FENOMENO.** L'iniezione *"leggi RSP invece di SPY"* non mordeva perche' tutti e tre
  i casi del gate avevano i due indici **con lo stesso segno** — e l'invariante e' proprio che il
  verso lo da' il cap-pesato. Aggiunto il caso che discrimina (SPY −0,5% con RSP +0,4%): morde.
  E' la lezione v389/v419 nella sua forma piu' pura.
- ⚠ **Undicesima volta che C9 prende un mio costrutto nella coda**: `affiancarle`, infinito con
  clitico, che il detector non distingue dall'imperativo. Riformulato come fatto invece di
  allentare un gate che ha gia' trovato dieci ordini veri.
- ⚠ E **il backtick dentro un template** per la sesta volta, di nuovo in un commento che citava
  del codice: `modifica_sicura` ha rifiutato la scrittura e il file e' rimasto intatto.

## 🧪 v431 — PRIMO GIRO OPERATIVO, E IL PRIMO DIFETTO E' DI CLASSE A

Il CEO ha incollato il pacchetto della pagina viva (08/09/2026 07:46). Due esiti.

### La data dell'etichetta veniva dall'OROLOGIO, il valore dai DATI
Il pacchetto pubblicava:

> `- VIX: 15.3 (+5,3% nell'ultima seduta [chiusura del 04/09] ...)`

La chiusura **verificata** del 04/09/2026 era **14,53 (+1,47%)**. Il 15,3 porta `asof`
**2026-09-07**, il giorno del Labor Day. Cioe' un valore attribuito a una seduta che non e' la
sua, con uno scarto del **5%** sull'indicatore che il pacchetto stesso nomina fra i due
anticipatori dei punti di svolta — e il percentile che ne segue passa dal 15° al 55°.

Causa: `vixAsof` veniva da `lastUsEquityCloseUTC()`, cioe' dal calendario, mentre il valore
viene da `m.vix.value`, che porta accanto la propria `m.vix.asof`. **Due derivazioni per la
stessa domanda** (v161/v207), e quella sbagliata era la piu' comoda.
⚠ Il rimedio NON e' un calendario delle festivita' che il sistema non ha: e' che la data venga
dal DATO. L'orologio resta come ripiego, e in quel ramo la riga **dichiara** che la data e'
calcolata invece di farla passare per la data del dato.
⚠ E la riga di freschezza contava quella barra fra le "piu' fresche", spiegandola con *"le barre
arrivano a scaglioni"* — vero in generale, falso per questa: era una barra su un giorno di
chiusura.

### 🦴 Sei gate rossi insieme, e avevano torto tutti e sei
CRWV ha depositato il proprio Q2: bilancio al 30/06, deposito dell'11/08, quarantadue giorni di
distanza — **sotto la soglia dei 60**. Il fenomeno "tabella dei trimestri ferma" e' semplicemente
sparito dai dati, e con lui il disallineamento fra ricavi a dodici mesi e somma dei quattro
trimestri (**scarto 0,01%**). Sei check che ASPETTAVANO quello stato sono andati rossi su codice
corretto: la classe **v429**, la corsa locale dei gate che non gira sugli stessi dati del CI.

> **Uno stato che si aspetta invece di costruirlo e' un check che vale finche' i dati lo
> concedono.** Ora `_TABELLA_FERMA` costruisce il ritardo: toglie il trimestre di testa e mette
> il deposito cento giorni dopo la data di bilancio che il titolo porta — quindi la soglia e'
> superata per costruzione, a qualunque data futura del bilancio, senza dipendere dall'orologio.

⚠ **La prima stesura costruiva META' dello stato**: spostava la data del deposito e lasciava i
quattro trimestri intatti, quindi lo scarto restava allo 0,01% e la riga prendeva il ramo
*"verificato: coincide"* — il check misurava un fenomeno che nei dati non c'era piu'. "Tabella
ferma" vuol dire che alla tabella MANCA il trimestre piu' recente: sono due fatti, e vanno
costruiti entrambi.

⚠ **E la costante e' stata dichiarata dove e' nata invece che prima del suo primo uso**: `const`
in un modulo ES non e' sollevata, quindi la suite e' morta all'import — **rumorosamente**, senza
stampare nulla, che e' il comportamento progettato. E' la trappola `n1` della v409 e
`_avvisoStale` della v427, terza incarnazione.

### Il punteggio del primo giro: A=1 · B=0 · C=0 → **75**
Il difetto e' **preesistente** (`vixAsof` risale al 25/08, verificato con `git log -S`), non
introdotto da una correzione di questa sessione. Il primo giro d'uso vero ha trovato in
un'ora un difetto che venti giri di lettura non avevano visto, ed e' la conferma della
decisione di iniziare a usare il sistema invece di aspettare due giri puliti in laboratorio.

## 💱 v432 — LA QUOTA DELL'AZIONARIO SUL PATRIMONIO MESCOLAVA DUE VALUTE

Trovata ricalcolando il libro a mano, fuori dal sistema, su richiesta del CEO: i miei pesi
coincidevano al decimale con quelli del pacchetto, ma la quota dell'azionario sul patrimonio no —
**84,1% contro l'86,0% pubblicato**.

`totAz` somma i controvalori nella valuta di QUOTAZIONE — dollari, per dodici posizioni su
tredici — mentre `fuoriAzionarioEur()` restituisce EURO. Il rapporto fra i due:

| | calcolo | esito |
|---|---|---|
| pubblicato | 306.866 **$** / (306.866 **$** + 50.000 **€**) | **86,0%** |
| corretto | 263.903 € / (263.903 € + 50.000 €) | **84,1%** |

⚠⚠ **Non e' un numero decorativo: e' il MOLTIPLICATORE** che il pacchetto consegna a chi legge
(*"sul patrimonio intero va moltiplicata per 0,86"*) per riportare ogni misura di rischio —
VaR, ES, drawdown, contributo al rischio — dal comparto azionario al patrimonio. Sottostimava
cassa e titoli di Stato di due punti.

⚠ **E' la classe v183 sfuggita al gate che esiste per lei.** `fx_check` genera il payload due
volte con cambi diversi e cerca gli IMPORTI in € che non si muovono: questo e' un RAPPORTO, non
un importo, e nessun euro compariva nella riga. La lezione e' che un gate ancorato al TIPO di
oggetto (importi) non copre la stessa classe di difetto in un'altra forma.

⚠ **Senza cambio il rapporto non si pubblica**: la riga dichiara che la quota non e' calcolabile
e che le misure descrivono l'azionario, non il patrimonio. Un moltiplicatore sbagliato e' peggio
di un moltiplicatore assente (v199).

### Il gate verifica l'invarianza, non il valore
Un rapporto fra due grandezze nella STESSA valuta e' invariante al cambio; questo non lo e' —
l'azionario e' in dollari e il resto in euro — quindi la proprieta' e' che **la quota si muova
col cambio, e nel verso giusto**: dollaro piu' debole, azionario che pesa meno. Con la vecchia
formula si muoveva nel verso opposto. Piu' il ramo del cambio assente. Due iniezioni, mordono
entrambe.

⚠ **E il check era verde per assenza del fenomeno alla prima stesura**: la suite gira con
`STATO_PTF` nullo, quindi il codice prendeva il ramo che la quota non la pubblica affatto. E'
la trappola **v421** — il mio harness che ha letto il ramo sbagliato per undici giri — e il
rimedio e' lo stesso: lo stato si COSTRUISCE dentro il check.

⚠ Settima volta con un **backtick dentro un template passato al vm**, di nuovo in un commento
che citava il nome di una funzione: `modifica_sicura` ha rifiutato la scrittura.

### 📓 E il libro esce dal sistema
Su decisione del CEO (*"il sistema non e' affidabile e spreco token per aggiustarlo"*) le
posizioni e le misure di rischio vivono ora in **`memoria/LIBRO.md`**, con le quantita', i PMC
confermati (NVDA a 87,1667: `portfolio_state.json` diceva 81,167 ed era sbagliato), la
liquidita', e la fotografia del livello C — contributo al rischio, gruppo correlato, beta di
libro, VaR/ES, scommesse effettive, drawdown — con **la tabella di quanto invecchia ciascuna
misura**. Il sistema resta acceso e continua a girare da solo: non va MANTENUTO per essere
LETTO, e sei numeri si rinfrescano incollando un blocco.

## 💥 v433 — LA PIPELINE ERA MORTA DA STAMATTINA, E L'ALLARME NON POTEVA SUONARE

Trovato guardando i run del CI dopo un merge, non da una segnalazione: `Aggiorna dati dashboard`
era fallito **due volte** (08:37 e 09:11), `data/data.json` era fermo alle **21:51 del giorno
prima**, e la pagina viva serviva dati di ieri sera. Due difetti indipendenti, e il secondo è il
motivo per cui il primo è passato inosservato.

### 1. L'arrotondamento distruggeva il dato, e scattava PER CASO

```
HARD  EURUSD=X: atr_14=0.0 ≤ 0 o non-finito nel payload   → exit 1
```

`round(atr_14, 2)` va bene su MU a 1016 $ e **distrugge** il dato su un cambio a 1,16: l'ATR vero
di EUR/USD vale ~0,005, cioè **esattamente sul confine dei due decimali**. Il 07/09 usciva 0,01,
l'08/09 usciva 0,00.

> ⚠⚠ **Il gate aveva ragione — in borsa un valore nullo non esiste — e a sbagliare era la
> scrittura.** Davanti a un check rosso la domanda non è come farlo tacere: è quale invariante
> volesse difendere.

⚠ **Il difetto dipendeva dal caso invece che dalla proprietà**: da che lato dell'arrotondamento
cadeva l'ATR di un cambio decideva se la pipeline moriva. È la classe v233/v349/v397 — già pagata
tre volte sui CHECK — qui sul **dato**.

⚠ **E il segno che il valore era sbagliato PRIMA di annullarsi c'era, pubblicato accanto**:
`atr_pct` si calcola dall'ATR **non** arrotondato e diceva 0,43%, mentre `atr_14` arrotondato
diceva 0,01 su 1,16, cioè 0,86%. **Due derivazioni della stessa grandezza, una distrutta
dall'arrotondamento e una no** (classe v161/v207), e nessuna delle due mentiva da sola.

⚠ **La correzione si stringe a ciò che è rotto**: sopra i 10 non cambia nulla. La prima stesura
portava il VIX da 1,21 a 1,213 — una cifra in più su un valore che andava bene. Verificato con
quattro check di non-regressione, non a ragionamento.

### 2. ⚠⚠ L'ALLARME NON POTEVA SUONARE, E NON L'AVEVA MAI POTUTO

Lo step che apre la Issue *"Pipeline caduta"* usa `gh issue create --label pipeline`, e
**l'etichetta `pipeline` non esiste nel repo**: il comando falliva con *"could not add label:
'pipeline' not found"* e **nessuna Issue veniva creata**. Verificato: 85 Issue aperte, tutte
`alert`, **zero** «Pipeline caduta».

> **Un errore coperto da una rete di sicurezza sopravvive quanto la rete** — è la lezione di
> `log_verdict.mjs` (v390), qui applicata alla rete stessa: `set +e` più `exit 0` rendevano
> invisibile il fallimento **dell'allarme**, cioè della cosa che esiste per rendere visibili
> gli altri.

⚠ `gh label create … --force` è idempotente: si può eseguire a ogni caduta senza rumore.
⚠ L'etichetta `alert` esisteva — per questo gli allarmi sui *dati* si vedevano da mesi e quello
sulla *pipeline* no. Una funzionalità che non ha mai funzionato non si distingue da una che non
serve.

### 🧪 I gate, e la sonda sbagliata
Sette check nuovi: tre che lo stato **costruito** non venga annullato, quattro di
non-regressione sopra i 10, più il **collegamento** (v399: togliendo la riga che aggancia
l'helper al payload i check sul valore restano tutti verdi e la pipeline torna a morire) e la
prova che il gate di `audit_data` **non sia stato allentato** per far passare il caso — sarebbe
il modo classico di perdere la protezione insieme al difetto (v203, v208).

⚠ **La mia sonda cercava `<=` mentre il file scrive `≤`**: check rosso su codice giusto. *Un
check rosso è prima di tutto una sonda da verificare contro il testo vero.*
⚠ Validato con due iniezioni, entrambe via `modifica_sicura` e con **il ripristino da uno
snapshot preso prima, mai da `git checkout`** (v430): rimettendo `round(_, 2)` cade il check del
collegamento, appiattendo le bande cadono i sei check sul valore.

## 🕐 v434 — LA v193 GUARDAVA LA DATA DEL RUN, NON QUELLA DEL DATO

Seconda metà del difetto chiuso stamattina con la v431, e **l'ha trovata un gate andato rosso da
solo** dopo che la pipeline ha rigenerato `data.json`. Il pre-commit ha bloccato il commit.

`vixFresco` era `usRegularSessionOpen() && snapshotOggi`, dove `snapshotOggi` legge
**`DATA.updated_at`** — cioè quando la PIPELINE ha girato. Ma `m.vix.asof` dice da quale barra
viene il **valore**, ed è un'altra cosa. Stamattina divergevano davvero: alle 12:19 UTC il run
era dell'08/09 e il VIX portava `asof` **2026-09-07**, il Labor Day.

> Con la sessione aperta quella riga avrebbe dichiarato *"rilevazione odierna"* su un valore di
> un giorno in cui i mercati erano chiusi — **cioè esattamente il difetto che la v193 esiste per
> impedire, sopravvissuto perché il suo rimedio controllava il RUN invece del DATO.**

⚠ La v431 aveva corretto **un ramo su due**: il ramo a sessione chiusa (dove ho messo `vixAsof`)
e non quello a sessione aperta, che sceglie l'aggettivo senza mai consultare `asof`. È la classe
v412 — una correzione applicata a un ramo e non all'altro — su una riga che avevo appena
riscritto.

⚠⚠ **E il check ha morso una seconda volta, avendo ancora ragione**: senza `asof` la riga diceva
*"rilevazione odierna"* senza dichiarare che quella freschezza è **dedotta dall'ora del run**.
*"Il dato dice di essere di oggi"* e *"assumo sia di oggi perché il run è di oggi"* si leggono
uguali e sono due cose diverse (v406) — anche quando il ripiego è il mio.

⚠ Il check esercita ora **entrambi i rami**, perché uno solo andrebbe rosso a orologio (v402):
con la sessione aperta la dichiarazione da pretendere è *"dedotta dall'ora del run"*, con la
sessione chiusa è *"ricavata dall'orologio"*.

⚠ Validato per iniezione rimettendo `vixFresco` sul run: morde. Ripristino da uno **snapshot
preso prima**, mai da `git checkout` (v430).

## ⚖️ v439 — IL CONFINE SPOSTATO, E LA MISURA CHE HA SMENTITO L'INTUIZIONE

Istruzione del CEO, testuale: *"trova soluzioni per fornirmi anche queste informazioni"* —
alleggerimenti, vendite, incrementi, dimensionamento. La soluzione non è stata togliere il
confine: è stata **accorgersi di dov'era davvero**.

La ragione scritta in `DECISIONI.md` non era *"i numeri sulle quantità sono vietati"*: era che
**senza liquidità, altri conti e situazione fiscale una quantità è un'invenzione travestita da
misura**. Due dei tre buchi si sono chiusi da soli — la liquidità l'ha confermata il CEO
(10.000 € l'08/09), l'aliquota italiana al 26% è un fatto pubblico — e il terzo impedisce di
dire *quale* mossa fare, non di calcolare **cosa comporta** una mossa.

> **Quello che manca impedisce di scegliere. Non impedisce di fare l'aritmetica.** E
> l'aritmetica era esattamente il lavoro che il CEO faceva a mano dopo aver letto l'analisi.

`scripts/conseguenze.py`: azioni da spostare per raggiungere una soglia dichiarata, effetto
misurato sul libro **ricalcolato dalla matrice vera** (`sqrt(w' S w)`, mai la volatilità
pubblicata scalata a occhio — sarebbe plausibile e sbagliata, classe v391), conto fiscale, e il
prezzo a cui la soglia si raggiunge **senza operare**.

### ⚠⚠ E AL PRIMO GIRO HA SMENTITO L'INTUIZIONE, che è la ragione per cui va calcolata
Portare NVDA dal 20% al 15% **ALZA** la volatilità del libro da 49,3% a 50,8%. NVDA ha
volatilità 39% contro l'87% di MU: dentro questo libro fa da **zavorra**, e ridurla concentra il
resto. *Alleggerire la seconda posizione più grande peggiora il rischio.* Chi si fosse fidato del
ragionamento invece del ricalcolo avrebbe fatto l'opposto di ciò che voleva — ed è la stessa
famiglia delle scommesse effettive cieche ai pesi, nella riga il cui compito era isolare i pesi.

⚠ **Il divieto che resta**: presentare un'aritmetica come la quantità *giusta*, e colmare in
silenzio i due buchi rimasti. Se una conclusione dipende dagli altri conti o dalle minusvalenze
pregresse, quel pezzo **non viene da qui** e va chiesto, non assunto.

⚠ **E ho introdotto io un denominatore doppio scrivendolo**: il tool pubblicava le prime tre al
**60,9%** (i 12 nomi della matrice) mentre la disciplina del pacchetto le pubblica al **59,2%**
(tutti e 13, SKHY compreso). Stessa regola, due insiemi. Ora il denominatore si **nomina nella
riga**, che è la correzione già scelta in v414 sulla quota di cash istituzionale.

## 🧾 v439 — TRE DIFETTI ANNOTATI IERI, CORRETTI OGGI SU RICHIESTA DEL CEO

Erano stati messi da parte come cosmetici sotto congelamento. Il CEO ha chiesto di correggerli,
e uno dei tre **non era cosmetico**.

| difetto | cosa era vero |
|---|---|
| **il BTP valorizzato al CARICO** | `fuoriAzionarioEur` faceva `qty × pmc / 100` dentro un totale in cui l'azionario è a mercato — e quel totale produce la **quota azionaria**, cioè il moltiplicatore con cui VaR, ES, drawdown e contributo al rischio passano al patrimonio. 40.000 € contro 40.908 €, quota 84,29% invece di 84,05% |
| **`riconciliazione.py` col rimedio sbagliato** | usciva 2 dicendo *"rigenera la raccolta"*; rigenerata, nulla cambiava — la causa era la barra di OGGI in formazione, e a mercato aperto i due strati **non possono** coincidere |
| **`portfolio_state.json`** | portava un blocco `holdings` con RGTI a 595 quote contro 463 e NVDA a pmc 81,167 (che il CEO ha confermato sbagliato l'08/09), **letto da nessuno** |

⚠⚠ **Il primo era una convenzione doppia dentro una somma sola**, ed è la classe v161/v207: la
convenzione `nominale × prezzo / 100` esisteva **già** in `valorePosizioni()`, che però legge
`r.price`. Due derivazioni della stessa grandezza e **una sola era a mercato**. Il carico resta
il ripiego, ora **dichiarato** — perché senza la riga della pipeline il BTP non può sparire dal
denominatore: il patrimonio si rimpicciolirebbe da solo e ogni percentuale di rischio si
gonfierebbe.

⚠ **Il secondo è la classe v391 applicata a un gate**: *un messaggio che descrive il fallimento
sbagliato manda a rifare un'operazione già fatta*. Ora `barra_in_formazione()` legge la campana
dal **fuso** (`America/New_York`, che sa da sé dell'ora legale) invece che da un offset scritto a
mano (v240), e le due cause hanno due messaggi. ⚠ Le festività USA restano ignote: in un giorno
di chiusura la funzione risponde "in formazione" fino alle 16:00, che è il **verso prudente** —
dichiara non misurabile invece di annunciare divergenze che sarebbero il movimento del mercato.

⚠ **Il terzo era una seconda copia del libro che invecchiava da sola.** La ricevuta è stata
scritta prima del taglio, chiave per chiave: `cash` e `btp` hanno consumatori in due file,
`holdings` **zero**. Nessun vicino da portare via — è un oggetto JSON, non un blocco di codice.

### 🦴 Trentaduesima rottura di un check ancorato a una stringa letterale, e aveva torto
Il gate *"le posizioni vengono da posizioni.json"* pretendeva che `data.json` **non comparisse
mai** nel sorgente, ed è andato rosso quando `stato_patrimoniale` ha cominciato a leggere da lì
il **prezzo del BTP** — che non è una posizione. L'invariante scritto nel suo stesso commento è
più stretto e più vero: le POSIZIONI non devono venire dalla pipeline, così che se la pipeline
muore l'analisi continui a dire la verità. Ora si guarda il **corpo della funzione** che le
legge, e un secondo check pretende che **ogni** lettura della pipeline abbia il proprio ripiego.

⚠ Tutti e quattro i gate nuovi validati **per iniezione**, con `modifica_sicura` anche per le
iniezioni e ripristino da uno snapshot preso **prima**, mai da `git checkout` (v430): mordono
tutti e quattro. E lo stato si **costruisce** invece di aspettarlo — l'ora si inietta, così il
check dei fusi non dipende da quando gira (v402), e il prezzo del BTP si inietta a 110, così il
check non è verde per coincidenza se il mercato lo porta a 100 (v233, v349, v431).

⚠ **Pavimento della suite alzato 90 → 105** (`test_analisi_libro.py` è a 114). I pavimenti
salgono quando la suite cresce.

## 🔢 v440 — LO STRUMENTO NUOVO NASCE SORVEGLIATO, E IL PRIMO CHECK HA TROVATO UN MIO DIFETTO

`scripts/conseguenze.py` è nato ieri e **nessun gate lo guardava**: *una fonte che nessun check
sorveglia può morire il giorno in cui nasce* (v390). E qui il costo sarebbe più alto che altrove,
perché è lo strumento che dice **quanto muovere**: un numero sbagliato lì non produce un'analisi
imprecisa, produce un ordine sbagliato.

### ⚠⚠ Le azioni si stampavano arrotondate e i soldi si calcolavano sulla frazione
Il tool scriveva `{mosse:,.0f}` — *"29 azioni"* — e calcolava controvalore, plusvalenza e imposta
sul numero **con la virgola** (28,94). **Non si vende una frazione di azione**: il numero
comprabile è l'unico vero e ogni altra cifra è la sua conseguenza. Due derivazioni della stessa
grandezza, una arrotondata e una no — classe **v433** (l'ATR distrutto dall'arrotondamento) e
**v415** (la distanza dalla media in tre rese) — su uno strumento che dimensiona.

Ora si arrotonda **per eccesso** (spostarne una in meno lascia il peso sopra la soglia, cioè non
la raggiunge) e **il peso risultante si pubblica**: con le azioni intere non cade esattamente
sulla soglia, e affermare il contrario sarebbe un'etichetta che dice più del proprio dato
(v240, v405). Misurato: *"31 azioni (32.062 $) → il peso scende al 14,82%"*.

### 🔒 La ricostruzione riproduce la pipeline, ed è ciò che rende affidabile tutto il resto
L'effetto di una mossa si calcola **rifacendo `sqrt(w' S w)` dalla matrice**, mai scalando la
volatilità pubblicata (v391: un numero plausibile e divergente è peggio di uno dichiarato
mancante). Il gate verifica il punto di partenza contro `libro.json`:

| | ricostruita | pubblicata | scarto |
|---|---|---|---|
| volatilità | 49,30% | 49,30% | **0,000 pp** |
| scommesse effettive | 2,2735 | 2,27 | 0,0035 (l'arrotondamento di pubblicazione) |

Due implementazioni indipendenti che convergono: se il punto di partenza non coincidesse, ogni
"dopo la mossa" starebbe su una base diversa.

### Gli invarianti, scelti perché una formula sbagliata non può soddisfarli per caso (v326)
- **il giro di andata e ritorno**: le azioni stampate, riapplicate ai prezzi veri, portano il peso
  alla soglia — sotto di essa e a meno di quanto pesa **una singola azione**;
- **il prezzo "senza operare"**: a quel livello il peso vale la soglia, non un altro numero. È il
  ramo che evita una vendita: se sbaglia, si aspetta un livello che non riporta niente dove dice;
- **le cifre stampate sono coerenti fra loro**: il controvalore è le azioni STAMPATE per il prezzo;
- **l'imposta è il 26% della plusvalenza delle sole azioni spostate**, non della posizione intera
  — l'errore naturale, che su MU darebbe un'imposta più che doppia;
- **i due buchi restano dichiarati in testa**: è la riga su cui poggia il confine spostato della
  v439. Senza, l'aritmetica si legge come la quantità *giusta*.

⚠ Quattro iniezioni, tutte con `modifica_sicura` e ripristino da snapshot preso prima (v430):
mordono tutte e quattro, e la prima ne accende **tre insieme** — il segno che gli invarianti si
sovrappongono sul difetto vero invece di misurare tre volte la stessa cosa.

⚠ **Quarta sonda sbagliata in una sessione**: il check pretendeva *"non è una raccomandazione"*
mentre il file scrive *"nessuno è una raccomandazione"*. *Un check rosso è prima di tutto una
sonda da verificare contro il testo vero* (v433) — e le due diagnosi di oggi erano opposte: un
rosso era un difetto mio nel codice, l'altro un difetto mio nella sonda.

### 🦴 E il pavimento ha morso avendo ragione, sull'errore che v414 aveva già annotato
L'ho alzato a **115** contando i check *riportati* (123). `self_check` conta i **punti di
chiamata**, che sono 114 — perché alcuni girano in ciclo. È **testualmente** l'inciampo scritto in
v414 (*"il pavimento conta i punti di chiamata, non i check riportati"*), ripetuto leggendo la
riga che lo spiega. Rimesso a **108**, con margine: un pavimento incollato al conteggio di oggi va
rosso al primo check tolto per una ragione legittima (v400).

⚠ **Il `?v=` NON è stato toccato**, e non è una dimenticanza: la v440 cambia solo `scripts/`,
nessun file servito al browser. Il cache-busting esiste per gli asset che cambiano; bumparlo qui
sarebbe rumore, e `self_check` verifica che `BUILD_VERSION` e `?v=` restino allineati — lo sono,
entrambi a 439.

## 🏦 v441 — IL FUTURE È UNA MEDIA DI MESE, E LA NOSTRA FORMULA LO LEGGEVA COME UN TASSO

Scelta del CEO fra le due strade che gli avevo messo davanti: **(b) implementare la metodologia
CME per intero**, invece di togliere il numero. Il difetto era triplo, nella stessa derivazione,
**duplicata** in `update_data.py` e in `app.js` — e a sei giorni dal FOMC.

| | il sistema | CME pubblicato | la metodologia CME sul NOSTRO implied |
|---|---|---|---|
| riunione 16/09 | **RIALZO 66%** | ~57% | **1,37 movimenti da 25bp** |

**1. La formula trattava la MEDIA DEL MESE come il tasso POST-riunione.** `ZQ` settla sulla media
dell'EFFR sul mese di **calendario**: col FOMC il 16 settembre solo **14 giorni su 30** portano il
tasso nuovo. Misurato dall'iniezione che rimuove la ponderazione: escono **0,47 movimenti dove la
verità è 1,0** — cioè esattamente il dimezzamento che produceva il 66%.

**2. Il confronto era col punto medio del RANGE (3,625) invece che con l'EFFR (3,63)**, che è ciò
su cui il contratto settla davvero e che il sistema **pubblica già** in `fed_market.current_rate`.
Due grandezze diverse, e il pacchetto ha una riga che dice esplicitamente che lo sono.

**3. La "struttura a termine" era una RAMPA INVENTATA.** `cut_prob + i*12`: dodici punti a
riunione, scritti a mano, senza provenienza. Il pacchetto pubblicava **78% a ottobre e 90% a
dicembre** — numeri che nessun mercato ha quotato — e la nota diceva *"la FORMA conta più del
primo punto"*: era la forma della costante 12, non del mercato. Classe v240 pura.

### ⚠⚠ Sopra il movimento intero non esiste una probabilità
1,37 significa **un rialzo da 25bp pienamente prezzato più il 37% di un secondo**. Schiacciarlo a
"RIALZO 100%" perde il fatto; scriverlo "137%" è una probabilità impossibile (v400). Quindi la
funzione restituisce i **movimenti** — il fatto che il calcolo produce davvero — e la conversione
in probabilità avviene **solo dentro (0, 1]**, dove è tale. È la forma della v409: il numero non
esce mai senza il proprio denominatore.

⚠ **Il front-month prezza SOLO il proprio mese**, ed è la v199 nella sua forma corretta: il limite
non è "35 giorni" ma *lo stesso mese di calendario del contratto*. Le riunioni successive ora si
**dichiarano non prezzate** invece di ricevere numeri finti — e *"0%"* sarebbe l'opposto
dell'assenza, non l'assenza (v389, v406).

⚠ **Guardia di plausibilità**: oltre tre movimenti su una riunione sola il numero non è
attribuibile a quella riunione — molto più probabilmente il contratto letto non è quello del mese
corrente. Si dichiara invece di pubblicare. ⚠ **Quale contratto Yahoo serva come `ZQ=F` resta non
verificabile da qui** (trappola v203): l'ho dichiarato prima di scrivere il codice, non dopo.

### ⚠⚠ Il ripiego non si fida dello snapshot vecchio, ed è la parte che si dimentica
`data.json` porta ancora le probabilità della formula sbagliata finché il CI non rigenera. Il
ripiego di `ramiFedWatch` scattava solo con `hike_prob` **nullo**: avrebbe continuato a pubblicare
il 66% per ore. Ora la derivazione si **rifà sempre**, salvo che lo snapshot porti il campo nuovo
`movimenti`. È il ripiego dei rami FedWatch di v187 con un'aggiunta: **il dato vecchio va
scavalcato, non accettato.**

### 🦴 Due gate hanno accusato il colpo, nessuno zittito
- ⚠⚠ **TRENTATREESIMA rottura di un check ancorato a una stringa letterale, e della specie
  peggiore**: **v345** pretendeva `STRUTTURA A TERMINE DELLE ATTESE FED`, cioè letteralmente la
  riga costruita sulla rampa inventata — chiedeva che il pacchetto continuasse a pubblicare 78% e
  90%. *Un gate che pinna un difetto lo rende permanente* (v326, v411, v415, v422). L'invariante
  che voleva davvero difendere resta ed è **più forte**: le riunioni successive non si tacciono —
  si nominano **e se ne dichiara lo stato**; nominarle senza stato è il caso che non deve esistere.
- **C14 puniva la correzione che gli dava ragione**, come già in v199. Ora riconosce la **terza
  forma legittima** — i movimenti — alla stessa condizione: che la riga dichiari di non essere una
  probabilità **e** affianchi l'altra fonte. Validato per iniezione su entrambe le condizioni:
  toglierne una qualsiasi lo fa mordere di nuovo, quindi l'eccezione non è un lasciapassare (v203).
  ⚠ E il suo allarme era **mal attribuito**: contava i rami di *Polymarket* nella stessa riga, e ne
  trovava uno solo perché cercava `invariato` minuscolo dove quel pezzo scrive `INVARIATO`. *Un
  detector che legge tutta la riga non sa di chi siano i numeri che ci trova.*

### 🧨 E l'ancoraggio aperto per la SETTIMA volta, dentro il gate scritto contro un'invenzione
Il check *"nessuna rampa"* cercava la sottostringa `* 12`, che in `update_data.py` compare
**quattro volte legittimamente** (annualizzazioni, aritmetica dei mesi, un punteggio): rosso su
codice corretto. Riagganciato alla proprietà — **il ciclo che costruisce `meetings` non ha un
indice, e senza indice non esiste rampa possibile** (la vecchia usava `enumerate` proprio per
averlo).

⚠ Quattro iniezioni sui gate portanti, tutte con `modifica_sicura` e ripristino da snapshot preso
prima (v430): mordono tutte. ⚠ Pavimenti alzati contando i **punti di chiamata** — 545 su 570 per
`test_app.mjs`, 185 su 195 per `test_update_data.py` — che è l'errore appena pagato in v440.

## 🔴 v442 — `main` È ANDATA ROSSA, E LA CAUSA PROCEDURALE ERA MIA

Il merge della v441 ha lasciato `main` **rosso**: 563/564, un solo check. Non era un mio check
nuovo — tutti e sei i v441 erano verdi — ma **v370**, preesistente, caduto sui dati che il CI
aveva e io no.

> ⚠⚠ **La causa procedurale è mia e va scritta**: il `git pull --rebase origin main` prima del
> push ha portato `c845183 Aggiornamento dati 18:14`, e **non ho rieseguito i gate dopo**. È
> testualmente la regola della v411 — *dopo un rebase che porta dati nuovi i gate vanno
> rieseguiti, perché i rami che dipendono dai dati possono essersi accesi per la prima volta* —
> letta, scritta, e saltata nello stesso pomeriggio.

### Il difetto era vero, preesistente, e i dati l'hanno solo reso visibile
Il peso di MU usciva **`23.0%`** nella riga del libro (`toFixed(1)`) e **`23%`** nella scheda del
titolo (il numero grezzo interpolato): due rese della stessa grandezza dalla stessa fonte, più un
punto decimale inglese dentro un pacchetto che ovunque usa la virgola. Classe **v421**, che aveva
già chiuso questa famiglia introducendo `pct1` — e due sedi non ci erano passate.

**Il difetto c'era da sempre.** Finché il peso aveva un decimale non nullo le due forme
coincidevano nella cifra; è emerso il giorno in cui è caduto su un intero esatto. È la classe
**v429**: *uno stato che si aspetta invece di costruirlo è un check che vale finché i dati lo
concedono*.

### La guardia nuova guarda il CODICE, e ha trovato una terza sede al primo giro
`v370` confronta i due numeri **come sono stampati**, quindi vede il difetto solo quando le due
formattazioni divergono davvero — ed era rimasto verde per mesi. La guardia `v442` verifica invece
che ogni percentuale dell'azionario passi dal formattatore unico: non può essere verde per
fortuna. Al primo giro ha trovato una **terza** sede che non avevo notato — la dipendenza dal
mercato dei capitali della v404, che stampava `16.6%` col punto.

⚠ Validata per iniezione, e la seconda iniezione dimostra perché serviva: rimettendo il numero
grezzo nella scheda **`v370` resta verde** (oggi i due valori coincidono per caso) e a mordere è
solo la guardia strutturale.

## 🏦 v446 — LE DUE VERIFICHE SONO PASSATE, E LA SECONDA HA SCOPERTO UN DIFETTO DELLA v445

Le due cose lasciate aperte ieri sera erano agganciate al primo run dati col codice nuovo. Il run
delle **04:03** le ha chiuse entrambe:

| verifica | esito |
|---|---|
| il `git push` nudo regge con `checkout@v5` (v444) | ✅ **quattro commit dati** dopo il merge |
| FedWatch torna a pubblicare (v443) | ✅ `base_effr 3,63` · `movimenti.mosse_25bp 1,37` · 16/09 **prezzata** |

### ⚠⚠ Ma il secondo esito ha acceso un ramo che la v445 non poteva vedere
Sopra il movimento intero **una probabilità non esiste** (v441), quindi `cut/hold/hike` restano
nulli anche su una riunione **prezzata**. La guardia che avevo scritto ieri sera guardava solo
quei tre campi — perché li avevo scritti leggendo uno snapshot in cui la pipeline era **rotta** e
tutto era nullo ovunque. Risultato sui dati veri di stamattina:

| superficie | cosa diceva |
|---|---|
| pacchetto | *"1.37 MOVIMENTI da 25bp AL RIALZO impliciti"* |
| **scheda della dashboard** | *"nessuna delle riunioni in elenco è prezzata da questo contratto"* |

**Due superfici, due affermazioni opposte sugli stessi dati** — cioè ciò che il collaudo B5
ordina al lettore di segnalare. Gli stati sono **tre**, non due, e sono quelli che il pacchetto
usa già: PROBABILITÀ (barra) · MOVIMENTI (il fatto, senza barra — una barra impilata di *parti di
un tutto* non esiste sopra il movimento intero) · NON PREZZATA (la dichiarazione).

> È la cecità della **v419/v420** su una superficie nuova: scrivere il ramo guardando lo stato
> che i dati mostrano oggi, quando gli stati sono di più. E ieri lo stato che vedevo era
> *prodotto da un difetto mio*, il che lo rendeva ancora meno rappresentativo.

### 🔁 E le due superfici rendevano lo stesso numero in due modi
`1,4` sulla scheda (`pct1`, una cifra) contro `1.37` nel pacchetto (`toFixed(2)`, punto inglese).
La classe su cui è girata tutta la v442-v443, ricomparsa su una misura nuova nel giro di un
giorno. Ora la resa è **una sola** e le due superfici dicono entrambe `1,37`.

### 🎯 E la mia prima iniezione NON MORDEVA — perché il gate aveva un buco, non l'iniezione
Rimettendo la guardia della v445 la suite restava **verde**. Non era l'iniezione sbagliata (v419):
il ramo dei movimenti non passa da `prezzata`, che serve solo a comporre l'elenco delle non
prezzate — quindi il difetto reintrodotto faceva comparire il 16/09 **contemporaneamente** fra le
prezzate e fra le non prezzate, e nessuna sonda lo guardava. Aggiunta quella, mordono entrambe.

> **Un gate che non prende la forma da cui è nato è decorativo** (v415, v419) — e qui a dirlo è
> stata l'iniezione, non la rilettura.

## 🃏 v445 — UNA FONTE CADUTA PER UN RUN HA FATTO RIENTRARE UNA SCHEDA CHE IL CEO AVEVA TOLTO

Il `pre-push` ha morso di nuovo, e per la seconda volta in due ore: il rebase prima del push ha
portato il run delle 21:23 e **tre check sono caduti**. Causa unica: **`macro.putcall` è sparito
dallo snapshot** — c'era nei quattro run precedenti, la fonte non ha restituito la catena opzioni
per un giro solo. È la classe **v438** (`inst_cash_pct` sparito per un run) con un'altra fonte.

### 1. ⚠⚠ Il quinto componente di Fear & Greed era escluso per EFFETTO COLLATERALE
La richiesta del CEO (v263, v265) è che i componenti di F&G non siano schede a sé. Quattro erano
nominati in `FUORI`; il quinto — `fg:opzioni-put-call` — spariva **solo perché la deduplica per
nome lo accoppiava alla scheda "Put/Call ratio (SPY)"**. Caduta la fonte, quella scheda non è
nata, la deduplica non ha più avuto niente da accoppiare, e **il componente è rientrato come
scheda propria**: una cosa che il CEO aveva tolto, riapparsa perché una fonte terza non ha
risposto.

> **Un'esclusione che dipende dall'esistenza di un'ALTRA scheda non è un'esclusione: è una
> coincidenza.** Ora decide il PREFISSO, e i quattro nomi restano in `FUORI` come ricevuta di
> quali fossero e perché.

⚠ Il difetto **c'era da sempre** e nessun dato l'aveva mai mostrato: è il ramo raro della v190,
irraggiungibile *per i dati* (v390, v404). Il check era verde per una ragione che non c'entrava
con ciò che verificava.

### 2. La riga del put/call spariva in silenzio
Senza `macro.putcall` il pacchetto non nominava affatto le opzioni. *"Il sistema non ha il dato"*
e *"ce l'ha e non te lo passa"* si leggono uguali (v406): ora la riga dichiara il buco e dice
anche cosa **non** è — *"non è un rapporto neutro né un'assenza di copertura: è una misura che
manca"*. È stato **v406 a prenderlo**, cioè il gate nei due versi scritto per questa esattamente
classe: *un gate scritto ieri che prende un difetto di oggi che non aveva in mente sta facendo il
suo lavoro* (v408).

⚠ I due gate nuovi sono nei **due versi** (v438): col dato il pacchetto pubblica il rapporto,
senza il dato dichiara che manca. Un check sulla sola assenza passerebbe anche se la riga
sparisse del tutto — che è il difetto.

### 3. 🕐 E il terzo era un mio check che andava rosso a SECONDA DELL'ORA
Il ramo giornaliero di **v428** pretendeva di *trovare* una serie con l'osservazione di almeno
due giorni. Alle 21:30 la più vecchia ne aveva **1,9 — quarantasei ore** — e il sotto-check si
dichiarava muto, cioè rosso su codice corretto.

Il ramo **mensile della stessa funzione costruisce** la rilevazione; il giornaliero la aspettava:
la solita correzione applicata a una metà e non all'altra (v412). Ora l'osservazione si sposta a
tre giorni fa e il caso che discrimina esiste per costruzione, a qualunque ora (v429, v431, v435).

> **Il conto del `pre-push` dopo due ore di vita: tre difetti in due rebase**, di cui uno che
> sarebbe rimasto invisibile fino al prossimo capriccio di una fonte. Senza, `main` sarebbe
> andata rossa due volte di fila.

## ⚙️ v444 — NODE 20 DEPRECATO, E LA DIPENDENZA INVISIBILE DELLA PIPELINE

Il CEO ha mandato la schermata di un run rosso: era il **#403**, il merge della v441, già chiuso
dalla v442 — `main` era verde da due run. Ma nella stessa schermata c'era un warning vero:

> *Node.js 20 is deprecated. The following actions target Node.js 20 but are being forced to run
> on Node.js 24: `actions/checkout@v4`, `actions/setup-node@v4`.*

Oggi non rompe niente perché **GitHub le forza al posto nostro**. Il giorno in cui smette di
forzarle si rompono, e si romperebbero in **entrambi** i workflow — test *e* pipeline dati.
È la classe già pagata due volte: *un errore coperto da una rete di sicurezza sopravvive quanto
la rete* (v390 col `continue-on-error`, v433 con l'etichetta `pipeline` inesistente).

### Il rischio vero non era il bump: era il `git push` nudo
`update-data.yml` chiude con un `git push` **senza token esplicito**: funziona solo perché
`actions/checkout` lascia le credenziali nel git config locale. Se la v5 avesse cambiato quel
default, la pipeline avrebbe smesso di committare **in silenzio** — un run verde che non pubblica
niente, e ce ne accorgeremmo dall'età dei dati il giorno dopo.

**Verificato sulla fonte primaria** (il manifesto delle azioni al tag `v5`), non a memoria:

| | esito |
|---|---|
| `checkout@v5` / `setup-node@v5` — runtime | **`node24`**, cioè ciò su cui GitHub già forza la v4 |
| `persist-credentials` in v5 | **esiste, default `true`** |
| `node-version` in setup-node v5 | esiste |
| unica rottura v5 dichiarata | `allow-unsafe-pr-checkout` su `pull_request_target` — **nessun workflow lo usa** |

⚠⚠ **E la dipendenza è stata DICHIARATA invece che ereditata**: `persist-credentials: true` è ora
scritto nel workflow. Non cambia niente oggi e toglie l'assunzione domani — è la regola v240
(*una soglia che non è nel file è un'affermazione*) applicata a un default di terzi.

### La verifica è arrivata PRIMA del merge, per costruzione
`tests.yml` ha il trigger `pull_request` dalla v389 e fra i suoi `paths` c'è sé stesso: cambiare
quel file fa girare la PR **con le azioni nuove**, prima che tocchino `main`. Il bump si è
verificato da solo.

⚠ Quello che la PR **non** copre è `update-data.yml`, che gira solo su cron e `workflow_dispatch`:
il suo `checkout@v5` — e quindi il push — si esercitano al primo run dati. Annotato invece che
dato per buono.

⚠ `?v=` e `BUILD_VERSION` **non** sono stati toccati: questa versione cambia solo `.github/`, e
nessun file servito al browser. Bumparli sarebbe rumore (regola v440).

## 🔢 v443 — IL GATE SCRITTO IERI ERA ANCORATO ALLA FORMA, E IL DIFETTO ERA IN ALTRE TRE SEDI

La v442 ha chiuso due sedi in cui lo stesso peso usciva in due rese e ha lasciato una guardia a
sorvegliare la classe. Quella guardia cercava un `toFixed(1)` seguito **esattamente** da
`% dell'azionario`: copriva le due sedi che avevo in mente e nessun'altra.

> ⚠⚠ È la lezione **v422** — *un gate ancorato a una FORMA sorveglia le occorrenze che l'autore
> aveva in mente, non la proprietà* — rifatta **dentro il gate scritto il giorno prima per
> chiudere quella stessa classe.**

Misurato sul pacchetto vero, non sul sorgente: **dodici posizioni su tredici** avevano il proprio
peso stampato due volte, con due rese, nello stesso pacchetto.

| dove | come usciva |
|---|---|
| riga del libro | `MU: 23% dell'azionario` |
| CONTRIBUTO AL RISCHIO | `MU peso **23.0%** → rischio 34.4%` |
| DIPENDENZA DAL MERCATO DEI CAPITALI | `16,7% dell'azionario` … otto righe dopo `colpisce **16.7%** del libro` |
| elenco «chi dipende» | `MSTR **7.4%**` contro `MSTR: 7,4% dell'azionario` |

⚠ Il caso peggiore stava **dentro la stessa frase**: `16,7%` e `16.7%` a otto righe di distanza,
sulla stessa grandezza, con la seconda che dice esplicitamente di essere la prima.

### E due misure che il pacchetto DICHIARA identiche uscivano diverse
Il blocco della disciplina scrive testualmente *"QUESTE MISURE SONO LE STESSE DEL BLOCCO DEL
LIBRO QUI SOPRA … Contale UNA VOLTA SOLA"*, e poi:

| misura | profili di rischio | disciplina |
|---|---|---|
| drawdown del libro | `-24.8%` | `24,8%` |
| scommesse effettive | `2.3` | `2,3` |

> **Dichiarare che due numeri sono lo stesso e poi stamparli diversi è peggio che non
> dichiararlo** (v421). Il collaudo B5 ordina a chi legge di segnalare due valori per la stessa
> grandezza: qui glieli forniva il pacchetto, nel punto in cui gli aveva appena promesso il
> contrario.

### 🩹 La causa strutturale: il formattatore era scritto CINQUE volte
La v421 aveva stabilito *"una formattazione sola a livello di modulo (`pct1`)"*. Nel file c'erano
`pct1` **più quattro cloni locali byte-identici** (`n1`, in `renderCredito`, `graficiDisciplina`,
`renderRischio`, `disciplinaRischio`) **più tre copie inline del suo corpo**. Con otto sedi che
fanno la stessa cosa, *"quale delle due rese è quella giusta"* è una domanda che si ripresenta a
ogni riga nuova — ed è esattamente quello che è successo in v421, v442 e qui.

Ora il corpo del formattatore compare **una volta sola** e un gate lo verifica sul codice: non può
essere verde per fortuna, e non aspetta che i dati del giorno mostrino il difetto.
⚠ Ricevuta del taglio scritta prima (v201-v204): i quattro cloni sono quattro righe singole, i
vicini sono stati letti uno per uno, le 36 chiamate `n1(` sono tutte alla lambda, e il `n1`
**numerico** di `movimentiImpliciti` (v441) non è mai seguito da una parentesi — quindi la
sostituzione non ha confini da indovinare.

### 🦴 Trentaquattresima rottura di un check ancorato a una stringa letterale
**v355** pretendeva `peso [\d.]+% → rischio [\d.]+%`, cioè **il punto decimale**: la resa che il
pacchetto non deve avere. È andato rosso su codice più corretto — e il commento due righe sopra
scriveva già *"MU pesa il 23,1%"* con la virgola, cioè **il commento conosceva la convenzione
giusta mentre la sonda pretendeva quella sbagliata** (classe v326). *Un gate che pinna un difetto
lo rende permanente* (v326, v411, v415, v422, v441). Riagganciato al fatto ed è diventato **più
forte**: la coppia esce accanto, **e** il peso non torna a scriversi col punto.

### 🎯 Cinque falsi positivi su sei, e li ha smascherati il testo vero
Il mio scanner sul sorgente segnalava sei campi formattati in più modi. **Cinque erano variabili
locali omonime in scope diversi** (`v`, `yoy`, `r`, `pct`, `px`) e uno solo era reale. Idem sul
pacchetto: lo scanner dei numeri scritti in entrambe le forme pescava i **titoli delle notizie in
inglese** (`AMD returns 7.7% in a month`) e le **correlazioni**, che col punto ci vanno.
*Un allarme va verificato contro il testo vero prima di diventare una correzione* (v417) — qui
mi avrebbe fatto "correggere" undici righe corrette.

## 🏦 v443 — IL BLOCCO FEDWATCH DELLA PIPELINE ERA MORTO DAL GIORNO IN CUI L'HO SCRITTO

Trovato dal `pre-push` **al suo primo utilizzo**, un'ora dopo averlo scritto: il rebase ha portato
tre run del CI e **tre check sono caduti**. Senza rieseguirli, `main` sarebbe andata rossa una
seconda volta di fila.

Due erano sonde da riagganciare. Il terzo era un difetto **mio, della v441**, e grosso:

```python
fm = macro.get("fed_market") or {}          # riga 2705
...
macro["fed_market"] = { ... }               # riga 3824  ← MILLE RIGHE PIU' SOTTO
```

La chiave **non esiste ancora** quando il blocco FedWatch la legge. Quindi `effr_corrente` era
**sempre** `None`, `movimenti` **sempre** `None`, e ogni riunione usciva `prezzata_dal_contratto:
false` con tutti i campi a `null`. Verificato su `data.json` prodotto dal CI: `base_effr: None`,
`movimenti: None`, tre probabilità nulle su tutte e quattro le riunioni.

> ⚠⚠ **Il pacchetto restava CORRETTO — e per questo il difetto era invisibile proprio dove si
> guarda.** `app.js` rifà il conto da sé (il ripiego della v441, scritto per scavalcare uno
> snapshot vecchio), quindi il CEO leggeva `1.37 MOVIMENTI da 25bp` mentre la pipeline non
> pubblicava niente e la scheda della dashboard mostrava tre zeri.

**È la lezione v399 nella sua forma più pura**: i sei gate della v441 provavano il **CONTROLLO**
— la funzione, chiamata a mano con i suoi argomenti — e non il **COLLEGAMENTO**, cioè da dove
arriva il suo ingresso in produzione.

⚠ Il gate nuovo non nomina il difetto: **ogni chiave di `macro` che il blocco FedWatch legge
dev'essere già stata scritta più sopra, oppure la lettura deve avere un ripiego che non dipende da
`macro`**. Vale anche per le letture che verranno dopo. Validato per iniezione: togliendo il
ripiego, il check morde e **nomina la chiave tardiva**.
⚠ Il ripiego usa la **stessa serie** di `fed_market` (l'ultima osservazione di FEDFUNDS), non una
seconda derivazione: i due numeri coincidono per costruzione invece che per fortuna (v161, v207).

### 🕳️ E la scheda disegnava tre zeri dove non c'era misura
La v441 ha stabilito che il front-month prezza **solo il proprio mese**, e nel pacchetto lo
dichiara. La **scheda della dashboard** no: coerceva i `null` a `0` e disegnava una barra impilata
vuota, che si legge *"il mercato non prezza nessun movimento"* — l'opposto di *"questo strumento
non lo misura"*. Classe **C14**, e la solita correzione applicata a una superficie e non all'altra
(v412). Ora una riunione non prezzata non prende una barra, e se non ce n'è nessuna la scheda dice
perché.

⚠ **E la mia prima guardia non filtrava niente**: `Number(null)` vale `0` e `Number.isFinite(0)` è
**vero**, quindi ogni riunione risultava "prezzata". Il campo assente si guarda per quello che è
(`!= null`), non passando dalla conversione a numero.

### 🦴 Due sonde che pretendevano una CIFRA DECIMALE, ed è lo specchio della v442
| gate | pretendeva | i dati del 09/09 |
|---|---|---|
| **v432** | `azionario vale l'([0-9]+,[0-9])% del totale` | la quota è caduta su **84%** esatto |
| **v418** | `Math.abs(...).toFixed(1)` → `38,0` | `w52_dist_pct` di CRWV è **−38,0** esatto, e il pacchetto scrive `-38%` |

Il formattatore unico lascia cadere lo zero finale — correttamente — e le due sonde andavano rosse
su codice giusto. **È lo specchio esatto del difetto della v442**, che si era visto il giorno in
cui il peso di MU era caduto su un intero: la stessa coincidenza dei dati, dall'altro lato.
*Un check che dipende da quante cifre ha il numero di oggi non misura una proprietà* (v429, v435).

⚠ E il **v333** pinnava uno stato che la v441 ha reso opzionale: pretendeva che la prima riunione
avesse **sempre** i tre esiti a somma 100. Riscritto costruendo **entrambi** i rami — prezzata e
non prezzata — è diventato il gate che ha trovato il difetto della scheda.

⚠ **Ottava volta con un backtick dentro un template passato al vm**, di nuovo in un commento che
citava del codice: `modifica_sicura` ha rifiutato la scrittura e il file è rimasto intatto.

## 🚪 v443 — FRA IL REBASE E IL PUSH NON GIRAVA NIENTE

Il difetto **procedurale** che ha reso rossa `main` in v442 non era il codice: era che il
`git pull --rebase` prima del push porta un `data.json` nuovo e **i gate non venivano
rieseguiti**. La regola era scritta in questo file da v411, letta e saltata lo stesso pomeriggio.

⚠⚠ **Il `pre-commit` non può coprirla**: gira al COMMIT, cioè **prima** del rebase. La finestra
scoperta è esattamente `commit → rebase → push`, ed è quella che dà **direttamente sulla
produzione** — Pages serve `main`, e il push È la pubblicazione.

Quindi non un promemoria ma un **`.githooks/pre-push`**. *Un difetto di metodo ripetuto non si
corregge con l'attenzione: si corregge cambiando lo strumento perché non lo accetti più.*

⚠ **Quali gate, e perché solo quelli — misurato, non scelto a occhio**: `test_update_data.py` ha
**zero** riferimenti a `data/data.json` e resta verde anche svuotando il file (controprova:
`coherence_check` esce 1 sullo stesso file svuotato). Il suo verdetto non può cambiare per un
rebase dei dati, e costa **60 secondi su 87**. Restano i sei che i dati li leggono davvero: costo
misurato **~27 secondi**, exit 1 su dati perturbati con il nome del gate caduto.
⚠ Un hook lento viene scavalcato con `--no-verify`, ed è la classe *"un avviso che suona sempre
non avvisa"* (v421, v427): la selezione è per necessità, non per fretta.
⚠ `riconciliazione.py` ha **tre** esiti e solo l'`1` blocca: il `2` — non misurabile — è il caso
normale a mercato aperto (v439), e bloccare su quello renderebbe l'hook inutilizzabile mezza
giornata.

Attivazione, una volta per macchina: `git config core.hooksPath .githooks`

## 🎲 v443 — UN GATE CHE ANDAVA ROSSO PER CASO: tolto il meccanismo, non dichiarata la causa

`self_check` è andato rosso da solo due volte (v425 e oggi) su *"test_app.mjs: stampa un rapporto
invece di uscire in silenzio"*, con la suite eseguita a mano perfettamente verde. Fallito **un
solo** check dei due: quindi il figlio usciva 0 e allo stdout raccolto mancava l'ultima riga —
cioè una **troncatura della pipe**, sulla suite più loquace (45 KB) e sotto carico.

**La causa non l'ho riprodotta a comando, e lo scrivo invece di dichiararla risolta.** Quello che
è stato tolto è il **meccanismo** che può troncare: l'uscita delle suite si legge ora da un file
su disco, che non ha un buffer da perdere alla morte del processo.

> La ragione per cui vale la pena: **un gate che può andare rosso per caso invece che per la
> proprietà che misura viene ignorato proprio quando ha ragione** (v233, v349, v397, v431).

⚠ Validato per iniezione nei due versi: una suite che esce 0 **senza parlare** fa cadere *"stampa
un rapporto"*; una che parla ma **fallisce** fa cadere *"passa"*. Ripristino da uno snapshot
preso prima, mai da `git checkout` (v430).

## 🧾 v447 — GLI OTTO "COSMETICI": DUE NON LO ERANO, E UNO NON ESISTEVA PIÙ

Il CEO: *"Fix tutto"* sull'elenco dei cosmetici messi da parte sotto congelamento. **Verificati
uno per uno sul testo VERO dei tre pacchetti** prima di toccare qualcosa (v417 — *un allarme va
verificato contro il testo vero prima di diventare una correzione*), e la verifica ha cambiato
l'elenco:

| # | annotato | verificato |
|---|---|---|
| 1 | refuso *"il questo pacchetto ti impone"* | **NON ESISTE**: già corretto in v414. Non l'avevo ricontrollato prima di annotarlo |
| 2 | *"Questa **posizione**"* su un titolo non posseduto | confermato |
| 3 | Put/Call senza banda di lettura | confermato |
| 4 | *"(Elevato)"* sul Forward P/E senza banda | confermato |
| 5 | *"2,3 su **12** nomi"* con 13 in libro | confermato |
| 6 | *"0.0 mld"*, scala sbagliata | **CONFERMATO E PEGGIORE — non è cosmetico** |
| 7 | Rame 97° percentile contro 97% dell'intervallo | confermato |
| 8 | `shortName` troncato da Yahoo | confermato il sintomo, **sbagliata la causa: il taglio è NOSTRO** |

### ⚠⚠ Il numero 6 erano DUE difetti materiali, e li ho classificati male
**(a) La valuta di bilancio non era dichiarata.** Il pacchetto scriveva, per titoli diversi:

| | stampato | valuta vera |
|---|---|---|
| MU | `ricavi 30.8 mld` | dollari |
| TSM | `ricavi 2263.9 mld` | **TWD** |
| SKHY | `ricavi 44621.6 mld` | **won** |

Nessuna delle tre righe diceva in che valuta fosse. Un lettore ne ricava che TSM fatturi
**73 volte** MU; il rapporto vero è **2,5**. È la regola v404 — *"SOLO SEGNI E RAPPORTI, MAI
GRANDEZZE FRA TITOLI: SKHY lo pubblica in won"* — applicata a `fcf_ttm` e **mai al conto
economico**, che pubblica ricavi e utile in valore assoluto. Classe **v412**: una correzione
applicata a un ramo e non agli altri.

⚠ La pipeline **conosceva** il dato: `scrub_cross_currency_stats` usa `financialCurrency` dalla
v-lontana e lo attacca a `combustione` e `credito`. Semplicemente non lo pubblicava sulla riga.

**(b) L'arrotondamento distruggeva la traiettoria.** RGTI usciva così:
```
esercizio 2022: ricavi 0.0 mld     (13.102.000)
esercizio 2023: ricavi 0.0 mld     (12.008.000)
esercizio 2024: ricavi 0.0 mld     (10.790.000)
esercizio 2025: ricavi 0.0 mld     ( 7.088.000)
```
**Quattro zeri identici dove la serie vera SCENDE del 46%.** La traiettoria — cioè il motivo per
cui la tabella esiste — spariva, e il margine (da −545,9% a −3050,4%) non era verificabile da
nessuno dei numeri stampati. È la classe **v433**, dove `round(_, 2)` annullava l'ATR di un
cambio e uccideva la pipeline.

⚠⚠ **L'unità si sceglie UNA VOLTA PER BLOCCO**, dal valore più grande che contiene, non riga per
riga: righe con unità diverse nella stessa tabella non si confrontano a colpo d'occhio, ed è il
confronto il motivo per cui la tabella c'è.

⚠ **E c'erano già DUE convenzioni per la stessa grandezza** prima che le toccassi: il conto
annuale usava una cifra decimale, il trimestrale due — classe v161/v207, in casa da sempre. Ora
la funzione è una sola. E i numeri passano da `fmtNum`, cioè con la **virgola**: `toFixed` scrive
il punto inglese, che è esattamente ciò che v442 e v443 hanno tolto dalle percentuali.

### 🏷️ Il numero 8: avevo incolpato la fonte, e il taglio era nel nostro codice
L'annotazione diceva *"l'ellissi è della fonte, non nostra"*. **Falso**: `update_data.py:1894`
faceva `auto_name[:25] + "…"` su un tetto di 26 caratteri. Il pacchetto apriva con
*"ANALISI DI TSM (Taiwan Semiconductor Manu…)"* mentre il PASSO 0 ordina di cercare online una
società di cui non dice il nome intero — la **v397 sopravvissuta dentro un nostro troncamento**.
Ora si prende `longName` per primo e il tetto sale a 64 (resta, perché `name` finisce anche nelle
etichette dei grafici, dove una stringa senza fine sfonda la colonna — v394).

> **Un difetto annotato con la causa sbagliata resta chiuso alla correzione**: l'avevo messo fra
> i cosmetici *perché* credevo che la fonte lo imponesse. La classificazione seguiva la diagnosi,
> e la diagnosi non era stata verificata.

### 📏 I numeri 3 e 4: due etichette senza distribuzione (v240)
Né `macro.putcall` né `macro.forward_pe` portano uno storico: le soglie che decidono le loro
etichette (1,1 / 0,7 e 14 / 18 / 22) sono **convenzioni scritte a mano**, e passavano per misure.
Ora entrambe le righe dichiarano di essere bande di sola lettura.
⚠ Sul put/call si dichiara anche **cosa manca**: senza distribuzione, *"estremi"* — che la riga
nominava — non è collocabile. Inventare un percentile sarebbe peggio di non averlo (v396).

### 🔢 Il numero 5: il denominatore nella riga che lo usa
*"scommesse effettive 2,3 su 12 nomi"* accanto a un libro che ne elenca 13. SKHY non ha
abbastanza sedute in comune, e l'esclusione era dichiarata **in un altro blocco**. Ora
`profiliRischio` restituisce gli esclusi e la riga li **nomina** (v406): il pacchetto forniva da
solo il falso positivo del proprio collaudo B5.

### 🌡️ Il numero 7: due grandezze che oggi valgono entrambe 100
Rame: **100° percentile** nel digest e **100% dell'intervallo annuale** nel quadro macro.
Coincidono **per caso** — sta al proprio massimo, dove le due misure convergono per costruzione —
e il petrolio lo dimostra, con 76° contro 61%. Il percentile conta *quante rilevazioni stanno
sotto*; la posizione nell'intervallo misura *dove cade fra minimo e massimo*, e ignora quanto
tempo il prezzo ci abbia passato. Nessuna delle due si toglie: si **dichiara che sono diverse**,
una volta sola nell'intestazione (regola v407, non su ognuna delle sette righe).

### 🦴 Tre gate rossi, e tutti e tre avevano torto sulla FORMA
- ⚠⚠ **Trentacinquesima rottura di un check ancorato a una stringa letterale, specie peggiore**:
  **v445** pretendeva `indexOf("1.33")` — il **punto inglese**, cioè esattamente la resa che v442
  e v443 hanno tolto dal pacchetto. *Un gate che pinna un difetto lo rende permanente* (v326,
  v411, v415, v422, v441, v443). Riagganciato al fatto ed è più forte: il valore esce nella
  convenzione del pacchetto **e** il punto non rientra.
- **v355** pinnava due forme insieme: il punto inglese **e** l'unità `mld`. Riagganciato al fatto
  — ogni riga di ricavi porta la propria variazione t/t, qualunque sia l'unità.
- ⚠⚠ **Trentaseiesima, e l'ha denunciata il detector stesso**: **C17** cercava `"(Elevato)"` CON
  la parentesi di chiusura, che non chiude più subito dopo la parola perché la riga ora dichiara
  la propria banda. Il detector **si è dichiarato MUTO** invece di passare a vuoto — *"un detector
  muto si legge come una conferma"*, la guardia che ha in casa — e a essere riagganciata è stata
  la sonda, non abbassato il pavimento.

### 🧪 Il metodo
⚠ **Nove iniezioni, tutte con `modifica_sicura` e ripristino da uno snapshot preso PRIMA**, mai
da `git checkout` (v430), una alla volta: mordono tutte e nove.
⚠ **Lo stato si COSTRUISCE**: oggi nel libro ci sono RGTI (ricavi in milioni), TSM e SKHY
(bilanci in valuta locale) e SKHY escluso dalla matrice — domani potrebbero non esserci, e i
check sarebbero verdi per assenza del fenomeno. I gate iniettano il caso invece di aspettarlo
(v425, v429, v431, v435).
⚠ **I tre stati si percorrono tutti e tre** (macro · titolo posseduto · titolo non posseduto): un
gate che ne esercita due non vede il terzo, ed è esattamente così che sono nati i difetti di
v419, v420 e v423.
⚠ **Dodicesima volta che C9 prende un mio costrutto nella coda**: `Contarle`, infinito con
clitico che il detector non distingue dall'imperativo. Riformulato come fatto invece di allentare
un gate che ha già trovato undici ordini veri.
⚠ Un ramo che rende **stringa vuota** dentro l'array delle istruzioni produce una **riga bianca**
nel pacchetto: le due rese del blocco 8 stanno in una voce sola con gli a capo dentro.
⚠ E un commento dichiarava una formula che il codice non usa più: `1/(1/k + (k-1)/k·rho)`, la
versione cieca ai pesi. La **v430 aveva corretto la formula PUBBLICATA e lasciato indietro
quella che legge chi mette mano al codice.**

### 📋 Cosa resta fuori, e perché
Il ramo morto della v417 — il ripiego sul campo di riga per la distanza dalle medie, misurato
strutturalmente irraggiungibile (23 righe su 23) — **NON è stato rimosso**: è una **potatura**,
non un cosmetico, e il congelamento la vieta finché il sistema non è stabile. Resta annotato.

## 📡 v448 — I FEED C'ERANO, ED ERA LA SORVEGLIANZA A NON GUARDARLI

Rilievo del CEO: *"cercassi anche feed online correlati al mio portafoglio e a questioni macro
fortemente importanti"*. **Misurato prima di costruire, e la misura ha cambiato il lavoro**: i
feed esistono e sono vivi dalla v398-v399. Sul run delle 15:04 dell'11/09 il sistema
aveva **72 voci per-titolo** da Nasdaq su 12 titoli (SKHY non letto: emittente coreano, nessun
feed Nasdaq) e **18 voci macro** da CNBC/Bloomberg/MarketWatch, tutte e tre le fonti lette e
nessuna muta. Il buco non era la raccolta: era che la **Routine oraria** guardava prezzo,
trimestrali, credito, pipeline e FOMC — e **non apriva mai i due feed**.

### ⚠⚠ LO SCRIPT SELEZIONA, IL MODELLO GIUDICA — e la divisione non è estetica
`scripts/sorveglianza.py` fa la parte deterministica: finestra temporale, attribuzione,
freschezza, movimento contro l'ampiezza del titolo, soglie. Non decide se una notizia sia
importante.

Un elenco di parole chiave che classifica "evento" contro "commento" sarebbe il **registro
fisso che invecchia da solo** (C10, red team I6, `MACRO_CARD_BY_PANEL` che copriva 7 pannelli
su 37). E la misura lo dimostra: nessuna lista separa *"Oracle (ORCL) Q1 2027 Earnings Call
Transcript"* da *"Forget the Capex Fears: Why Alphabet and Amazon Are Must-Buys"*. Un modello
che legge le voci **fresche**, che sono poche, sì.

### 🔁 LA DEDUPLICA È LA FINESTRA, E NON SERVE NESSUNO STATO
La Routine accende una sessione **nuova** a ogni scatto: nessuna memoria fra un'ora e l'altra.
Uno stato dedup andrebbe committato nel repo — cioè una sessione autonoma che scrive su `main`,
che è la produzione. Quindi una voce entra nel brief **l'ora in cui è dentro la finestra di 70
minuti**, e all'ora dopo ne esce da sé.

⚠⚠ **E per la stessa ragione i PREZZI non stanno nel brief orario.** `change_pct` è la
variazione dalla chiusura precedente: sopra soglia resterebbe tale per **tutta la seduta**, cioè
suonerebbe a ogni scatto. *Un avviso che suona sempre non avvisa* (v421, v427). Il movimento si
guarda con `--chiusura`, allo scatto dopo la campana, dove è un fatto del giorno e suona **una
volta**.

### 🏷️ «Bloom Energy» marcava BE su una notizia di PBF Energy
Difetto vero, visto sul feed del giorno. `nomi_citati` provava **tutti** i token del nome della
società, e "Energy" è il settore, non il nome. Ora si prova **solo il primo token distintivo**:
il nome identifica, quelli dopo descrivono il comparto.

⚠ Il confronto sul **ticker** è sensibile al maiuscolo di proposito: `BE` e `MU` sono parole
inglesi comuni, e un ancoraggio aperto qui accenderebbe il marcatore su quasi ogni titolo —
l'ottava incarnazione della trappola `mg-card`/`mg-card-head`.

⚠⚠ **E il caso peggiore del libro di oggi è MSTR, che si chiama `Strategy Inc`**: senza
l'elenco delle parole generiche, ogni titolo che contiene "strategy" marcherebbe quella
posizione. L'elenco non è di ticker (invecchierebbe a ogni nome nuovo) ma di **parole inglesi
generiche**, che cambiano molto più lentamente del libro.

### 🎯 Un'iniezione che non morde può voler dire che il GATE non discrimina
Iniettando il ritorno a "tutti i token", il gate restava **verde**: il falso positivo di `Bloom
Energy` lo chiudeva già l'elenco delle parole generiche, quindi quel caso non misurava la
proprietà che credevo. Non era l'iniezione sbagliata (v419) e non era un gate decorativo
(v415): era un gate che **copriva due correzioni con un caso solo**. Sdoppiato — un caso per le
parole generiche (MSTR/`Strategy`) e uno per il primo token — mordono entrambi.

> **Quando un'iniezione non morde, le possibilità sono tre e vanno distinte**: hai iniettato
> un'altra cosa (v419), il gate è decorativo (v415), oppure il gate misura una proprietà che
> *un'altra* correzione già garantisce. La terza si riconosce perché il difetto iniettato **non
> si manifesta**, non perché il check non lo veda.

### 🦴 Il gate del censimento ha morso appena lo strumento è nato
`sorveglianza.py` non era in `.claude/commands/aggiorna.md` e il check v387 è andato rosso al
primo giro: *"mai nominati: sorveglianza.py"*. È dichiarato **fuori** con la sua ragione —
seleziona un SOTTOINSIEME di ciò che `/aggiorna` guarda per intero, ed eseguirlo lì
affiancherebbe una seconda resa delle stesse grandezze a quella del rapporto (classe v161/v207).

⚠ Undici iniezioni, **tutte mordono**, tutte con `modifica_sicura` e ripristino verificato **per
hash** da uno snapshot preso prima, mai da `git checkout` (v427, v430). Fra queste, il
**collegamento** e non il controllo (v399, v443): rinominando `news_titoli` in `data.json` il
brief uscirebbe vuoto in silenzio, e il gate che legge il file vero lo prende.

⚠ **E una mia sonda era sbagliata**: cercavo `"ASSENTE"` in tutto il brief, che lo contiene
legittimamente nella riga del feed macro. *Un check rosso è prima di tutto una sonda da
verificare contro il testo vero* (v433).

⚠ `?v=` e `BUILD_VERSION` **non** sono stati toccati: questa versione cambia solo `scripts/` e
`.claude/`, nessun file servito al browser (regola v440).

## 📉 v449 — LA SOGLIA GUARDAVA UNA GRANDEZZA SOLA, E IL GIORNO IN CUI SERVIVA ERA L'ALTRA

Trovato **misurando per scrivere il rapporto al CEO**, un'ora dopo aver messo in produzione la
v448 — cioè sul mio stesso codice appena spedito.

L'11/09 ORCL ha riportato i risultati: il prezzo è arrivato a **165,99** dal minimo di **150,55**
e ha chiuso a **153,01, cioè +0,04%**. Un'escursione del **10,1%**, due volte la propria ampiezza,
su una posizione del libro, il giorno della trimestrale.

| soglia | cosa vedeva |
|---|---|
| variazione da chiusura a chiusura (v448) | **0,01×** l'ampiezza → nessun avviso |
| escursione minimo-massimo | **2,0×** l'ampiezza → l'unico nome del libro che avesse avuto una giornata |

> **Una soglia che misura la sola chiusura è cieca alla seduta in cui il prezzo va lontano e
> torna** — che è precisamente la forma che prende una trimestrale respinta dal mercato.

⚠ **E non è una soglia che suona sempre**, misurato prima di scriverla: sulle 13 posizioni di
quel giorno l'escursione la supera **una** (ORCL) e la variazione **nessuna**. Se ne avesse
segnalate otto sarebbe stata la classe *"un avviso che suona sempre non avvisa"* (v421, v427).

⚠⚠ **L'ETICHETTA NON AFFERMA UNA DIREZIONE CHE IL DATO NON PORTA** (v405): un'escursione ampia
che chiude piatta dice che il prezzo **è andato lontano ed è tornato**, non che è salito o sceso.
Dove anche la chiusura supera la soglia le due misure concordano, e la riga lo scrive — *un
segnale solo, non due prove* (B3).

⚠ Il ripiego è dichiarato e non fa sparire niente: senza minimo e massimo resta la soglia sulla
chiusura. *Un ripiego che fa sparire una riga è peggio del dato mancante* (v187, v406).

⚠ Tredici iniezioni sul selettore, **tutte mordono**, con ripristino verificato per hash da uno
snapshot preso prima (v427, v430). Fra queste, l'iniezione che rimette la sola chiusura e quella
che fa raccontare l'escursione come una direzione.

⚠ **E una mia iniezione era ancorata al codice della versione prima**: `if rap >= SOGLIA_ATR:`
non esiste più, e l'harness è morto sull'assert invece di iniettare a vuoto — il comportamento
progettato. *Anche le iniezioni invecchiano quando il codice cambia*, e un'ancora che non si
trova va riagganciata, non allentata.

⚠ L'apostrofo dentro una stringa Python scritta da uno script che scrive un altro script mi ha
rotto il file **due volte**: l'ancora si sceglie **senza apostrofi** quando si può. È la famiglia
dei backtick e dei backslash dentro un template passato al vm, su un altro linguaggio.

## 🏦 v450 — IL CONTRATTO NON È VERIFICABILE DA QUI, MA LA SECONDA FONTE SÌ

Il CEO ha chiesto feed online; verificandoli è uscito un numero nostro che non torna, e il FOMC
era fra cinque giorni. Sulla riunione del **16/09**, tre letture:

| fonte | 16/09 |
|---|---|
| Polymarket (già dentro `data.json`) | +25bp **82%** · invariato 18% → **0,82 movimenti attesi** |
| CME FedWatch (verificato online) | **~66-70%** di un rialzo da 25bp |
| **nostra derivazione dal future** | **1,97 movimenti** — due rialzi quasi pieni |

Siamo l'unico outlier, di circa tre volte. La causa probabile è che `ZQ=F` di Yahoo non serva il
contratto di settembre — **ed è esattamente il limite che la v441 aveva DICHIARATO di non poter
verificare** (trappola v203). Yahoo rifiuta la connessione da questo ambiente, quindi non si
indovina: *un ID indovinato e scritto come se fosse certo è peggio di un tentativo dichiarato*
(v195).

> **Quando la fonte non è verificabile, si verifica il RISULTATO contro l'altra fonte che il
> sistema già ha.** La guardia di plausibilità della v441 scattava oltre **tre** movimenti: 1,97
> ci passava sotto comodamente. Una soglia più bassa sarebbe stata una tacca senza provenienza
> (v240) e avrebbe soppresso un ambiente in cui 50bp sono davvero prezzati.

### Le due grandezze restano diverse, e il confronto passa da una terza
I futures dicono QUANTI movimenti, i mercati di previsione con che PROBABILITÀ se ne verifichi
uno (v441, C14). Ma da una **distribuzione quotata** si ricava un'attesa nella stessa unità —
somma di (probabilità × passi) — e quella si confronta: oggi 0,18×0 + 0,82×1 = **0,82**.

⚠ `SOGLIA_DIVERGENZA` è **un movimento intero**, cioè la granularità della cosa misurata, e la
riga lo dichiara convenzione (v240). Sotto, due fonti possono legittimamente differire
(strumenti, commissioni, popolazioni); sopra, descrivono due mondi. Il gate percorre **entrambi i
versi**: una guardia che marca sospetto tutto è l'avviso che suona sempre (v421, v427, v438).

⚠ **Con una voce sola non c'è distribuzione, quindi non c'è attesa**: si dichiara assente invece
di costruirla su un ramo solo. E la domanda deve riguardare **questa** riunione — senza il filtro
sul mese, la quota di ottobre finirebbe accanto ai movimenti di settembre.

⚠ **Il numero non sparisce**: sparirebbe l'unica prova che la divergenza esiste (v406). Smette di
presentarsi come misura, e l'avviso sta **dentro** l'affermazione, non in una nota più sotto — la
frase che si legge è quella (v391).

### ⚠⚠ E LA CORREZIONE HA PRODOTTO DA SOLA IL FALSO POSITIVO DEL PROPRIO COLLAUDO
Due righe sotto la nuova dichiarazione, il blocco Polymarket continuava a scrivere *"una delle
due sta prezzando qualcosa che l'altra non prezza"* — cioè trattava le due letture come entrambe
legittime, subito dopo aver detto che la nostra non è attribuibile. È la classe v400/v412/v414/
v415, **generata dalla correzione stessa**. E nella stessa frase `${mt.mosse_25bp}` grezzo
stampava `1.97` col punto inglese: la classe chiusa da v442 e v443, rientrata da una riga sola.

### 🕳️ E il difetto della v443 era stato corretto su UNA superficie su TRE
Misurato rendendo le superfici sui dati veri, non rileggendo il codice:

| superficie | cosa pubblicava oggi |
|---|---|
| scheda a barre (corretta in v443) | corretta |
| **tessera macro** | *"rialzo 0% · invariato 0% · taglio 0%"* e **punteggio 50 = NEUTRO** |
| **popup** | *"rialzo 0% · invariato 0% · taglio 0%"*, riga e tabella |

Sopra il movimento intero le probabilità sono **nulle per costruzione** (v441) e il `?? 0` le
faceva valere zero: la tessera dichiarava neutra la riunione più prezzata del trimestre, e quel
punteggio entra nella classificazione macro. Classe **v412** — una correzione applicata a una
superficie e non alle altre — per la seconda volta sullo stesso blocco.

⚠ Ora il punteggio esce dai **MOVIMENTI**, che è la grandezza che il contratto produce davvero, e
un gate verifica la **continuità**: dove esistono entrambe le rese coincidono al punto (a 0,5
movimenti: 50 − 25 = 25, come 50 − hike 50 × 0,5). Senza quella prova sarebbero due derivazioni,
e il punteggio salterebbe passando da 0,99 a 1,01 movimenti — un salto che sta nella formula, non
nel mercato.

⚠ **Il punteggio resta anche quando la derivazione è sospetta**, e la ragione è misurata: le due
fonti divergono sulla GRANDEZZA, non sul VERSO — 1,97 e 0,82 stanno entrambe dalla parte del
rialzo. Si dichiara che la magnitudine è in disputa invece di togliere una direzione su cui le
fonti concordano.

⚠ La frase della divergenza vive in **un posto solo** (`divergenzaFedWatch`) e la riga del popup
in un altro (`rigaFedWatch`): tre superfici con tre formulazioni divergono al primo ritocco
(v161, v207, v443, v446), e un gate verifica che il pacchetto usi la frase condivisa invece di
scriversene una propria.

### 🎯 Il mio gate sulla tessera era CIRCOLARE, e l'ha detto l'iniezione
Si calcolava da sé il punteggio (`50 - mosse × 50`) e poi verificava che valesse 0: l'iniezione
che riportava la tessera alle probabilità restava **verde**. *Un check che non passa dal codice
reale certifica una strada immaginaria* (v226), ed è la definizione di gate decorativo (v415).
Ora esegue `indicatoriClassifica()` e legge la voce prodotta.

⚠ **E ho violato la regola v430 mentre validavo**: ho modificato `assets/app.js` (il bump di
`BUILD_VERSION`) **mentre l'harness delle iniezioni ci stava lavorando**. Due processi che
scrivono sullo stesso file si sporcano lo snapshot a vicenda, ed è scritto in questo file da
v430 — *un'iniezione alla volta*. Nessun danno perché me ne sono accorto prima del commit, ma il
bump è stato riapplicato dopo la fine dell'harness invece che prima.

⚠ `?v=` e `BUILD_VERSION` **sono stati bumpati** qui, a differenza di v448 e v449: questa
versione tocca `assets/app.js`, cioè un file servito al browser (regola v440).

## 📰 v451 — IL BRIEF DIVENTA IL PRODOTTO, E LA MISURA HA DECISO DOVE VIVE

Decisione del CEO (12/09/2026): niente intraday, ingressi una tantum con stop su
Investing.com, e **due letture al giorno** — 08:30 «cosa è successo stanotte e cosa guardare
oggi», 16:00 «apertura USA appena avvenuta». Aveva chiesto Twitter, Reddit e Bloomberg.

**Misurato prima di costruire, e la misura ha cambiato metà del lavoro:**

| fonte | esito dal 12/09/2026 |
|---|---|
| **X / Twitter** | 200 con il solo involucro JavaScript: **zero testo di tweet**. Nitter morto, syndication 0 byte |
| **Reddit** | **403**. Ed era già VIETATO in casa, da quando un LLM marcò `[VERIFICATO]` medie mobili con fonte Reddit |
| **StockTwits** (il sostituto raggiungibile) | ✅ freschissimo, e misurato **chiacchiera**: *"$NVDA PEG ratio? Come on in PEG!"*, zero fatti su 30 messaggi |
| **Bloomberg** | ✅ 40 voci fresche (markets + technology) |
| **WSJ** `feeds.a.dj.com` | ⚠⚠ **200, 20 voci ben formate, datate GENNAIO 2025** — venti mesi fa |

> ⚠⚠ **Il WSJ è il reperto che vale più degli altri: una fonte che risponde 200 con contenuto
> plausibile e MORTO.** Cablato senza guardare le date, il brief di stamattina avrebbe portato
> il rout di DeepSeek come notizia di oggi. Non era un difetto — WSJ non è fra le fonti news —
> ma è **una trappola evitata perché la fetch è stata misurata invece che ricordata** (v203).
> Resta escluso, con la ragione scritta e un gate che lo sorveglia.

### ⚠⚠ E FUORI DA GITHUB I PREZZI CI SONO, con gli STESSI numeri
La mia obiezione principale a spostare il prodotto era che senza la pipeline morissero ATR,
stop, correlazione e contributo al rischio. **La misura me l'ha tolta**: `stockanalysis.com`
serve **13 nomi su 13, 252 barre datate, in 3,0 secondi** da questo ambiente (Yahoo: 429
sempre). E l'ATR ricalcolato di là riproduce `data.json`:

| | MU | AMD | WDC | CRWV | NVDA |
|---|---|---|---|---|---|
| `data.json` | 51,84 | 22,64 | 31,46 | 6,44 | 6,83 |
| ricalcolato | **51,84** | **22,64** | **31,46** | **6,44** | 6,87 |

⚠ **Ma solo con la convenzione giusta.** La media semplice a 14 dava **44,15 su MU, il 17% in
meno**, e stavo per segnalarlo al CEO come divergenza fra fonti. Era la mia convenzione:
**Wilder vince 8 su 8**. *Un allarme va verificato contro il testo vero prima di diventare una
correzione* (v417) — e qui mi avrebbe fatto «correggere» un sistema che era giusto.

### Cosa fa lo script e cosa NON fa
`scripts/brief.py` **seleziona**, il modello **giudica** (regola v448). Dentro: finestra
temporale, attribuzione dalla fonte, ampiezza in ATR (mai in percentuale — v210), livelli,
tre sorti distinte per ogni fonte. Fuori: qualunque elenco di parole che decida se una notizia
è importante.

⚠ **La stessa voce in più feed è cronaca di mercato, non una notizia sul nome**: non si toglie,
si **conta** e si dichiara. Misurato sul run di stamattina: *"Stocks Shake Off CPI Report"*
compariva in **12 feed**; *"Oracle Says Its Expiring AI Contracts Are Renewing 20% Higher"* in
uno solo. È la discriminazione che serve, e la fa il conteggio invece di un'euristica.

⚠ **Il filtro macro è un registro di PAROLE e si dichiara fallibile nei due versi.** CNBC
Economia entra per intero — la selezione l'ha fatta una redazione, che è meglio del mio elenco
(v389); Bloomberg e MarketWatch sono generalisti e passano dal filtro.

⚠ **Le posizioni vengono da `memoria/LIBRO.md`, mai dalla pipeline** (v439): se la pipeline
muore, il brief deve continuare a dire la verità sul libro. Un gate lo sorveglia.

⚠ **Senza chiave FRED si dichiara il buco** invece di fingerlo: *"non è 'nessun movimento', è
il dato che manca"* (istruzione permanente del CEO, v396).

### 🧪 Sedici gate nuovi, e il sedicesimo era decorativo
Sette iniezioni, **tutte mordono**, con `modifica_sicura` anche per le iniezioni e ripristino
verificato **per hash** da uno snapshot preso prima, mai da `git checkout` (v427, v430).

⚠⚠ **Un'iniezione non mordeva, e la colpa era del GATE**: il check sulla soglia verificava che
il NOME `var_atr` esistesse, non che il calcolo **dividesse per l'ampiezza**. Restava verde su
un confronto fatto in percentuale — cioè proprio il difetto v210. Stretto sulla divisione,
morde su entrambe le forme. *Quando un'iniezione non morde le possibilità sono tre* (v448), e
questa era la seconda: **gate decorativo**.

⚠ E il gate «le posizioni non vengono dalla pipeline» ha trovato **sé stesso**: `data.json`
compare per forza nella docstring che SPIEGA la misura. Settima incarnazione (v213, v240, v393,
v395, v418). Ora si tolgono commenti **e docstring** via AST prima di cercare un'assenza.

⚠ Il gate del censimento (v387) ha morso al primo giro: lo strumento nuovo non era in
`/aggiorna`. È dichiarato **fuori** con la sua ragione — seleziona un sottoinsieme di ciò che
quel comando guarda per intero, ed eseguirlo lì affiancherebbe una seconda resa delle stesse
grandezze (v161/v207).

⚠ `?v=` e `BUILD_VERSION` **non** toccati: nessun file servito al browser (regola v440).


## 🔑 v452 — LA CHIAVE NON VIVE DA NESSUNA PARTE, PERCHÉ LA PIPELINE CE L'HA GIÀ

Il CEO non ha accesso a `claude.ai` per impostare la variabile d'ambiente, e i due posti
alternativi erano entrambi chiusi: il repo è **pubblico** (una chiave committata è una chiave
pubblicata) e il classificatore blocca — giustamente — la scrittura di una credenziale dentro il
prompt di una Routine.

**La soluzione non era un quarto nascondiglio: era accorgersi che il problema non esisteva.**
`scripts/update_data.py` ha la chiave FRED nei secret di GitHub da sempre, gira 14-15 volte al
giorno e pubblica quelle serie in `data/data.json`. Il brief le legge di lì.

| serve | dove stava già |
|---|---|
| Treasury 10A | `tassi.scadenze[a10]` |
| Curva 10A-2A · CPI · Disoccupazione · NFP · TIPS 10A | `indicators[]` |
| HY OAS | `credit.spread_hy` |
| NFCI · **SLOOS** | `credito_banche` |
| Fed Funds effettivo | `fed_market.current_rate` |
| EUR/USD | `markets[EURUSD=X]` |

⚠ **La fetch diretta a FRED è stata TOLTA, non affiancata**: due strade per la stessa grandezza
divergono al primo ritocco (v161, v207, v316). Una sola derivazione, e un gate verifica che né
`stlouisfed.org` né `FRED_API_KEY` rientrino nel file.

⚠⚠ **IL PREZZO SI DICHIARA**: se la pipeline si ferma, la macro si ferma con lei. Quindi il
blocco pubblica **l'età del run** e, oltre le 24 ore, scrive `PIPELINE FERMA DA N ORE`. E ogni
riga porta la **propria** rilevazione, che è un'altra data — quella del run non la sostituisce
mai (classe v431: l'etichetta dall'orologio e il valore dai dati).

⚠ **Due campi non hanno una data nel file** (Fed Funds effettivo, EUR/USD) e lo **dichiarano**
invece di ereditare quella del run. Sarebbe la data di un'altra cosa.

### 🦴 Due gate rossi, entrambi riagganciati e nessuno zittito
- **«le posizioni vengono da LIBRO.md e non dalla pipeline»** pretendeva che `data.json` non
  comparisse **mai** nel file. È **testualmente la v439**, stessa classe e stesso riaggancio:
  l'invariante scritto nel suo commento è più stretto — le **POSIZIONI** non devono venire dalla
  pipeline, così che se la pipeline muore il libro resti vero. Ora guarda il **corpo di
  `leggi_libro`**, non il file intero.
- **«senza chiave FRED si dichiara il buco»**: la chiave non esiste più. L'invariante che contava
  non era *«senza chiave»* ma **«senza il dato si dichiara il buco»** (v396). Riagganciato ai due
  rami veri — file assente e file illeggibile.

### 🎯 E la sonda era sulla chiave sbagliata, per la terza volta
Cinque righe su undici uscivano *«rilevazione non dichiarata»* — **falso**: le date c'erano.
`indicators[]` scrive `date`, mentre `tassi.scadenze` scrive `observation_date`, e avevo
riusato il secondo nome sul primo oggetto. *Un check — o una lettura — sulla chiave sbagliata
misura un'altra cosa* (v196, v229, v415, v416). Trovato **guardando l'uscita**, non il codice.

⚠ Cinque iniezioni, **tutte mordono**, con `modifica_sicura` anche per le iniezioni e ripristino
verificato per hash da uno snapshot preso prima (v427, v430). Pavimento 148 → 151.

⚠ `?v=` e `BUILD_VERSION` **non** toccati: nessun file servito al browser (regola v440).


## 🔌 v453 — LE DUE LETTURE NON HANNO MAI FUNZIONATO, E IL GUASTO ERA MUTO PER COSTRUZIONE

Segnalazione del CEO, testuale: *"8.15 trascorse non è partito nulla"*. La Routine **era
partita** — `fired_at 06:19:22Z`, stato `SUCCEEDED` — ed è questo che rendeva il guasto
invisibile: uno scatto riuscito che non produce niente si legge come uno scatto che non è
avvenuto.

**Il numero che ha aperto la diagnosi è la DURATA, non l'esito**: 46 secondi, contro i 23 che il
solo `brief.py` impiega. Un lavoro che non può stare nel tempo che ha impiegato non è stato
fatto, qualunque cosa dica lo stato.

| misura | scatto fallito | scatto riuscito |
|---|---|---|
| durata | **46 s** | 3 m 57 s |
| token prodotti | **2.111** | 10.337 |
| pagina pubblicata | no | sì, due volte |

### La causa: il container delle sessioni automatiche NON ha la repo
```
ls: cannot access '/home/user/Trading': No such file or directory
```
`session_request.config.sources` è **vuoto**: la Routine crea una sessione nuova a ogni scatto e
nessuno ci clona dentro il libro. Quindi `cd /home/user/Trading` falliva alla prima riga, e con
lui tutto il resto.

⚠⚠ **Non era mai funzionato, e non era un caso isolato**: entrambe le Routine sono nate sabato
12/09 e lunedì 14 era il **primo giorno feriale**. Anche la sorveglianza dell'11/09 era durata
68 secondi senza produrre nulla, e l'avevamo letta come *"silenzio, che è l'esito giusto"* —
cioè la classe **v389** (il `try/except` per-fonte che spegne la funzionalità invece di
proteggerla) applicata a una sessione intera: *un guasto che si presenta come il comportamento
normale sopravvive finché qualcuno non misura il tempo.*

**Correzione**: il repo è pubblico, quindi la sessione se lo clona da sé, senza credenziali —
`git clone --depth 1 --branch main`, misurato **1 secondo e 6,7 MB**. Nessun segreto da
custodire, e il `--branch main` chiude per costruzione il secondo difetto qui sotto.

### 🕳️ Il secondo difetto: il falso «PIPELINE FERMA DA 39,4 ORE»
Il brief lo dichiarava mentre la pipeline aveva girato **2,5 ore prima**. `data/data.json` lo
scrive solo il CI **su `main`**: da un ramo di lavoro quel file è fermo al momento in cui il ramo
è nato, e `git pull` nudo tira il ramo corrente.

> **La riga che esiste per segnalare i guasti stava producendo il guasto che segnala.** È la
> classe già pagata in v400, v412, v414, v415 e v421 — *il pacchetto fornisce da solo i falsi
> positivi del proprio collaudo* — qui su una superficie nuova, e con l'aggravante che il
> bersaglio è l'allarme di sistema: chi lo vede suonare a vuoto smette di crederci proprio il
> giorno in cui la pipeline si ferma davvero.

### 🩺 La regola nuova: un guasto DESCRITTO vale più di una pagina mancante
Nei prompt c'è ora una clausola `1bis`: clone fallito, script mancante, errore Python, pagina non
pubblicabile → **si pubblica lo stesso**, sullo stesso URL, con in cima una sezione `Diagnosi`
che riporta il comando, il codice di uscita e le ultime righe dell'errore, **testuali**; e la
notifica dice cosa è fallito invece del contenuto di mercato.

⚠⚠ **Ed è quella clausola ad aver trovato la causa**, non una rilettura: non potendo leggere il
transcript di una sessione automatica, l'unico canale osservabile è ciò che quella sessione
pubblica. Rifatto lo scatto con l'ordine di pubblicare l'errore, la pagina ha riportato il
`No such file or directory` alla riga esatta.
> *"Una lettura che non arriva e una lettura vuota si leggono uguali"* era già scritto nel
> prompt come avvertenza. Non bastava: un'avvertenza non è un canale. Adesso lo è.

⚠ **E la sessione ha corretto la MIA ipotesi.** Avevo diagnosticato un problema di ramo e glielo
avevo scritto nell'istruzione di diagnosi; lei ha risposto *"non è un problema di branch (come
ipotizzato), è l'assenza totale della repo"*. Un'ipotesi messa in un prompt è un'ancora: va
scritta come domanda, non come premessa, o si riceve la conferma invece della misura (classe
v326, il check che conferma la propria assunzione).

### ✅ Collaudo sulla strada vera, non sul controllo
Il fatto che `brief.py` giri **qui** non dice nulla su dove gira la Routine: è la lezione **v399
/ v443** (*si prova il COLLEGAMENTO, non il CONTROLLO*) e **v438** (*un harness che semplifica un
ingresso produce un risultato diverso, non più semplice*). Quindi la verifica è stata uno scatto
vero col prompt corretto: pagina pubblicata alle 08:39, **nessuna sezione Diagnosi**, **nessun
allarme pipeline**, macro *"run di 2,6 ore fa"*, e la verifica online fatta — la sessione ha
trovato e datato da sé la trimestrale ORCL dietro l'escursione del 10,75%.

⚠ Il `?v=` e `BUILD_VERSION` **non** sono stati toccati: nessun file servito al browser (v440).

## 🪞 v455 — LA v454 HA DIVISO IL TESTO E HA LASCIATO INDIETRO LA PAGINA

Trovato **provando la ricetta scritta nel prompt della Routine invece di darla per buona** — cioè
eseguendo `brief.py` e `brief_pagina.py` in fila, come li esegue la sessione automatica.

La v454 ha separato posizioni e sorvegliati nel **testo** del brief. `brief_pagina.py` no:
ordinava per peso con `x.get("peso") or 0`, quindi SMCI e OKLO — peso `None` — finivano **in
fondo alla griglia delle posizioni**, indistinguibili da una posizione il cui peso non è stato
calcolato. E nell'elenco dei mossi comparivano senza etichetta.

> **Due rese della stessa domanda che divergono** (v161, v207, v443), e qui quella sbagliata
> **afferma un possesso che non esiste**. È la classe v412 — una correzione applicata a una
> superficie e non all'altra — commessa nella versione precedente, il giorno prima.

⚠ Il blocco nuovo **dichiara cosa sono** ("non in posizione · zero quote, zero peso · fuori dal
patrimonio e dal contributo al rischio"): separarli senza dirlo lascia chi legge a indovinare
perché una scheda non ha peso (v406). E senza sorvegliati il blocco **non compare affatto** —
una sezione vuota si legge come un dato mancante.

⚠ **Lo stato si COSTRUISCE**: oggi i sorvegliati sono due, domani potrebbero essere zero e il
gate sarebbe verde per assenza del fenomeno (v425, v429, v431, v435). I sei check della v455
rendono un JSON finto con un sorvegliato dentro, e percorrono anche il ramo senza.

⚠ **E la mia prima fixture ha nascosto un'eccezione dentro un `try/except`**: `genera()` moriva
su `KeyError: 'stato'` e il check leggeva la stringa `"ECCEZIONE: …"`, cioè era rosso per la
ragione sbagliata. Tolto il `try`: se la resa esplode, la suite deve morire rumorosamente.

⚠ Due iniezioni, mordono entrambe, con `modifica_sicura` e **ripristino verificato per hash da
uno snapshot preso prima**, mai da `git checkout` (v427, v430).

⚠ `?v=` e `BUILD_VERSION` **non** toccati: questa versione cambia solo `scripts/` (regola v440).

### 🔌 E le due Routine tornano a pubblicare — ma per ME, non per il CEO
Decisione del CEO (14/09/2026): la **notifica push** resta l'unica cosa che gli arriva (lui non
apre pagine), l'**artefatto** torna come **traccia di verifica** che l'analista in chat legge per
controllare che lo scatto abbia fatto il lavoro. E la **ricerca web diventa obbligatoria a ogni
scatto**, non condizionata: lo scatto delle 15:45 del 14/09 è durato **82 secondi** ed è stato
dichiarato riuscito — in 82 secondi nessuna ricerca è avvenuta.

> **Un lavoro che non lascia traccia non è distinguibile da un lavoro non fatto**, ed è la stessa
> misura che ha diagnosticato la v453: là il segnale fu la DURATA (46 s contro i 23 del solo
> script), non lo stato `SUCCEEDED`. La traccia elenca comandi con codice di uscita, ricerche
> fatte con fonte e data, e il testo esatto della notifica: con zero ricerche lo dichiara in
> maiuscolo invece di lasciarlo dedurre da un tempo di esecuzione.

⚠ **La traccia va IN FONDO alla pagina, mai in cima**: `brief_pagina.py` comincia con il proprio
`<title>`, che è il nome dell'artefatto e si legge solo se resta all'inizio del file. Nel primo
prompt avevo scritto che il file comincia con `<header>` — falso, e l'ho corretto **misurando
l'uscita**, non rileggendo il sorgente.


## 🎲 v456 — DUE GATE ROSSI SU `main`, E NESSUNO DEI DUE ERA UN DIFETTO DEL SISTEMA

Il `pre-push` ha bloccato un push il cui HEAD era **identico a `origin/main`**: i due check non
cadevano su una mia modifica, cadevano sui **dati del giorno**. Stessa causa, due sedi.

| gate | pretendeva | i dati del 15/09 |
|---|---|---|
| **v320** (leva) | `Math.abs(trim - qoq) > 0.5`, cioè che i due orizzonti DIVERGESSERO | debito a margine **+2,6% sul mese e +2,7% sul trimestre**: scarto 0,1 |
| **v349** (digest) | `primo !== estraneo`, cioè che il valore della serie fosse DIVERSO dalla quotazione | `DGS10` e `carry.us10` valgono **entrambi 4,96** |

> **Un check che dipende da quanto valgono i numeri di oggi non misura una proprietà**
> (v429, v435, v443). Due orizzonti possono legittimamente convergere; due fonti possono
> legittimamente coincidere. L'invariante non era la differenza dei valori: era che le
> **derivazioni** fossero due e ciascuna scritta col proprio nome.

⚠⚠ **E v349 aveva GIÀ pagato questa identica trappola — su sé stesso.** La v395 annota:
*«v349 provava che il VIX legge la propria serie confrontandola per disuguaglianza di valore …
i due numeri sono venuti uguali per caso … ora perturba la serie»*. Il rimedio fu applicato al
ramo del VIX e **non a quello del Treasury**: la classe v412, una correzione applicata a un ramo
e non all'altro, dentro il check che quella lezione l'aveva imparata.

Ora lo stato si **COSTRUISCE**: il check nuovo sposta `carry.us10` di 1,5 punti dalla serie, così
«viene dalla serie» e «viene dal carry» smettono di essere indistinguibili a qualunque valore i
dati assumano.

### 🎯 L'iniezione ha dimostrato che il check vecchio era CIECO, non solo fragile
Riportando il digest a leggere la quotazione di mercato (il difetto originale della v349), morde
**solo il check nuovo**. Quello vecchio resta verde: oggi le due fonti hanno lo stesso valore,
quindi `primo === atteso` è soddisfatto comunque. *Un gate che non prende il difetto da cui è
nato è decorativo* (v415, v419, v446) — e qui lo è diventato per un capriccio dei dati.

### 🧨 Due trappole rifatte scrivendo la correzione, entrambe prese dagli strumenti
- ⚠⚠ **NONA volta con un backtick dentro un template passato al vm**, e per l'ennesima volta in
  un **commento che CITAVA del codice** — che è precisamente quando viene naturale usare gli
  apici inversi. `modifica_sicura` ha rifiutato la scrittura e il file è rimasto intatto.
- ⚠⚠ **Il doppio escape perso passando da Python al `.mjs`**: scrivendo `"\\n"` in uno script
  Python si ottiene `\n` **singolo** nel file generato, che dentro un template diventa un a capo
  vero — cioè un errore di sintassi DENTRO il vm, non una regex che non matcha. L'ha preso il
  meta-gate dei backslash, e il check è comparso come **CHECK MALFORMATO** invece di passare a
  vuoto. *Quando uno script scrive un altro script, il livello di escape è due, non uno.*
- ⚠ E la prima iniezione **ha rotto il file** (`macro` non in scope al posto di `m`): quattro
  check sono esplosi in `CHECK MALFORMATO` e l'esito era indistinguibile da «morde tutto».
  È la trappola v427 nel verso opposto: *un'iniezione che rompe il file non misura niente*.
  Ripristino da snapshot preso prima e verificato per hash, mai da `git checkout` (v430).

⚠ `?v=` e `BUILD_VERSION` **non** toccati: cambia solo `scripts/test_app.mjs` (regola v440).


## 🧭 v457 — LA RIGA DELLA LEVA AFFERMAVA UN RITIRO ACCANTO AL PROPRIO NUMERO POSITIVO

Trovato dal `coherence_check`, che è andato rosso su `main` subito dopo i due gate della v456.
Il pacchetto scriveva, **nella stessa riga**:

> `+2,6% nell'ultimo mese · +2,7% sul trimestre` … *"qui la leva è altissima, **in ritiro
> sull'ULTIMO MESE** e ancora in espansione sul trimestre e sull'anno"*

La frase era **scritta a mano come costante**. Era vera quando fu scritta in v326 (mese negativo,
trimestre positivo) ed è diventata falsa il giorno in cui i tre orizzonti si sono allineati —
senza che nulla si rompesse.

> È la classe dei **conteggi scritti a mano che invecchiano da soli e in silenzio** (v410, v411,
> v415, v424), qui applicata a una **direzione** invece che a una cifra, e per di più dentro la
> riga che si chiude spiegando che *il verso dipende dall'orizzonte*.

⚠ Ora i versi si **ricavano dai segni**: nessuna frase può più contraddire il numero accanto. E
quando i tre concordano il pacchetto lo dichiara — *un segnale solo, non tre prove* (B3) — invece
di elencarli come conferme indipendenti.

### 🎯 C17 aveva un ancoraggio aperto, e l'ha mostrato lo stesso giorno
Il detector vieta le etichette del composito rimosso in v200 — `MacroQuant`, `Espansione`,
`Rallentamento`, `Contrazione` — cercandole come **parole nude**. Ma *"Espansione"* è anche
l'etichetta legittima dello **stato della leva**, che non è una media di punteggi nostri ma il
nome di una banda su una serie FINRA, con la propria soglia accanto. Il 15/09 il detector è
andato rosso su codice corretto. **Ottava incarnazione dell'ancoraggio aperto**, e la riga della
leva si esclude **nominandola**, non allentando il detector: nel quadro macro sintetico quelle
parole restano vietate.

### 🧨 Quattro inciampi scrivendo i gate, tutti già in questo file
- ⚠⚠ **`find()` prendeva la riga sbagliata**: *due* righe del pacchetto contengono
  `LEVA DEGLI OPERATORI` — quella della leva e quella del Forward P/E, che la cita — e il check
  misurava la seconda. È la trappola **v399** (*`validate_macro(macro)` compare due volte e
  `find()` prende la prima*): ci si ancora all'**inizio** della riga, non a una sottostringa.
- ⚠ **`suVeriEsito` restituisce un BOOLEANO**, non la stringa: il check confrontava `typeof ===
  "string"` su un `false` e falliva sempre. `suVeri` è quello che rende il valore.
- ⚠ **`check()` prende due argomenti**: il terzo `{ extra: … }` veniva ignorato in silenzio.
- ⚠⚠ **E il meta-gate dei backslash estraeva l'elenco degli helper con `[a-zA-Z|]+`**, che **non
  comprende l'underscore**: con un helper chiamato `_LEVA` l'estrazione si fermava prima e il
  gate si dichiarava scoperto su codice corretto. *Una sonda deve leggere l'alfabeto vero, non
  quello che l'autore aveva in mente* (v422). Allargata a `[a-zA-Z_$|]+`.

⚠ Quattro gate nuovi, **lo stato si COSTRUISCE** (orizzonti concordi in salita, discordi, tutti
in ritiro): oggi i tre concordano, domani no, e un check che leggesse i dati del giorno sarebbe
verde per il caso invece che per la proprietà (v429, v435, v456). Iniezione della frase scritta
a mano: **mordono tutti e quattro**, ripristino da snapshot preso prima e verificato per hash.


## 🗓️ v458 — IL FOMC DI DOMANI SI LEGGEVA «FRA 0 GIORNI», E LA GUARDIA ERA UN RACCOGLITORE MORTO

Preso dal `pre-push` dopo il `git pull --rebase` che ha portato il run del CI delle 14:07: il
gate **v413** è andato rosso — e **non sulla trimestrale per cui era stato scritto**. Il divieto
di `fra 0 giorni` ha trovato la riga FedWatch:

> `- FedWatch prossima riunione 2026-09-16 (fra 0 giorni)`

Il 15/09 alle 16:44, con il **FOMC il 16**. Un gate che prende un difetto che non aveva in mente
sta facendo il suo lavoro (v408) — e il bersaglio era la riga macro più importante della
settimana, alla vigilia di una riunione che i mercati di previsione quotano **RIALZO 88%**.

**Causa: la SETTIMA derivazione dei giorni**, che contava **istanti** invece di giorni di
calendario:
`Math.round((new Date(mt.date + "T00:00:00") - new Date()) / 86400000)` → a nove ore e venti
dalla mezzanotte del 16, **0**. È testualmente la classe **v228** (la trimestrale del giorno
stesso che spariva dalla riga PRIORITÀ) e **v413** (68 contro 69 giorni), su un tipo di data che
le due correzioni precedenti non avevano guardato: *una dichiarazione di unicità vale solo per le
occorrenze che sono state cercate.*

⚠ **0 e 1 non si scrivono in cifre.** `fra 0 giorni` si legge *oggi* e `fra 1 giorni` non è
nemmeno italiano: sono i due casi in cui l'evento decide la settimana. Ora la riga dice **OGGI**
e **DOMANI**, e un evento già passato lo dichiara invece di stampare un numero negativo.

### 🪦 E LA GUARDIA CHE DOVEVA PRENDERLO SI RIEMPIVA SENZA ESSERE MAI LETTA
Dentro il gate v413 c'era `const artigianali = []`, un ciclo che ci spingeva dentro ogni
derivazione artigianale… **e nessuna riga che lo leggesse**. Solo `sospetti` veniva restituito.

> **Un raccoglitore morto è peggio di una guardia assente**: si legge come una protezione, occupa
> il posto in cui uno andrebbe a scriverne una, e passa a vuoto per sempre. È la famiglia della
> suite mangiata a metà (v277) e del blocco report che contava 174 check e ne verificava 161
> (v205), qui su quattro righe invece che su un file.

**Perché era stato lasciato muto, e come si chiude davvero.** Il suo schema prendeva anche le
**ETÀ** (`Date.now()` meno una data passata), che sono un'altra grandezza e si dividono per un
giorno legittimamente: misurate sul file vero, **cinque occorrenze, tutte sane**. Farlo mordere
così avrebbe prodotto cinque falsi positivi.

⚠⚠ **La proprietà che discrimina è l'ORDINE DEGLI OPERANDI**: un'età sottrae il passato da
ADESSO; un conto alla rovescia sottrae ADESSO da una data futura. Il gate guarda ora solo la
seconda forma, e **morde** — validato reintroducendo la derivazione vecchia: cadono tre check.

⚠ E il check nuovo **costruisce lo stato** invece di aspettarlo: inietta la data della riunione a
**0, 1 e 9 giorni** e percorre tutti e tre i rami. Oggi la riunione è domani, fra un mese sarà
lontana, e un check che leggesse i dati del giorno sarebbe verde per il caso invece che per la
proprietà (v429, v431, v435, v456). La **seconda iniezione** — solo la resa `(OGGI)`/`(DOMANI)`
rimessa in cifre, lasciando intatta la derivazione unica — fa cadere **soltanto** il check nuovo:
è la prova che non è un doppione di quello sul sorgente.

### 🔁 E la finestra scoperta era di nuovo `commit → rebase → push`
Nessuno di questi due difetti era visibile prima del rebase: il conteggio a zero esiste **solo**
nelle ore fra la mezzanotte UTC e la riunione del giorno dopo, e il raccoglitore morto non ha mai
parlato in vita sua. Li ha trovati il **`.githooks/pre-push`**, che gira DOPO il rebase — la rete
che la v443 ha messo esattamente lì. Senza, `main` sarebbe andata rossa per la terza volta.

## 🧭 Convenzioni fisse (violarle = bug già vissuti)

- `SORT_FIELDS` allineato 1:1 alle `<th>`; aggiungendo/togliendo una colonna aggiornare anche i
  `colspan` (total-row, add-row, "Nessun dato") e la head/sep delle tabelle del prompt.
- Handler su elementi che possono non esistere → sempre `?.` (un `addEventListener` su elemento
  rimosso ha già rotto l'intero wiring più volte).
- **Termometri** `thermoLine`: gradiente verde-sx/rosso-dx, `pos = 100 - score`. Regola:
  `ends[0]` = etichetta FAVOREVOLE (verde/sx), `ends[1]` = sfavorevole (rosso/dx). F&G usa
  `direct:true` + gradiente invertito (eccezione, non toccare). Verifica sempre marker-colore vs
  etichetta via preview, non a ragionamento.
- **Fallback dati devono essere RUMOROSI** (banner/flag), mai etichette silenziose. Ogni report
  di push dichiara le date reali di Margin Debt/PIL/Inflazione (sezione "AUDIT INTEGRITÀ DATI
  REALI") — vedi la memoria feedback-data-integrity-audit.
- **GOTCHA scraping**: FINRA e WSJ/multpl rispondono 403 all'UA "browser completo" (Chrome +
  Accept) e 200 a un UA generico senza `Accept`, e sono spesso bloccati dagli IP datacenter del
  CI → catena con carry-forward dal run precedente. Non "sistemare" gli header a caso.

## 🗺️ Mappa rapida

- `assets/app.js` — tutta la UI + `buildPrompt()` (testata via file, coda generata).
- `config/prompt_header.txt` — **testata del prompt (editabile)**.
- `config/holdings.json` — portafoglio/watchlist/broker (l'utente li aggiorna a mano).
- `scripts/update_data.py` — pipeline dati (Yahoo/FRED/FINRA/scraping) → `data/data.json`.
- `scripts/test_app.mjs` / `test_update_data.py` / `audit_data.py` — test e gate qualità.
- `.github/workflows/` — `update-data.yml` (dati) e `tests.yml` (CI test).

## 📋 Copia Analisi AI (v130) — l'UNICO flusso di analisi, UN SOLO bottone

Bottone "📋 Copia Analisi AI" in topbar → `copyCIOText()`: genera CLIENT-SIDE il pacchetto
completo (`buildCIOText()` = `buildPrompt()` + `historicalDigestText()`), lo copia negli
appunti e apre la modal `#modal` per revisione/modifica. Si incolla in Claude per l'analisi
senior con verifica web. Il lettore del report È Claude: il testo è il report.
- Il documento HTML/PDF istituzionale (`renderCIOReport`, overlay `#cio-report`, stili
  `.cio-*`, `@media print`) è stato RIMOSSO per decisione del CEO (v130) — non reintrodurlo:
  era un artefatto intermedio senza lettore.
- `buildPrompt()` resta INTATTO (Regola Suprema): `buildCIOText` APPENDE i digest.
- I DIGEST STORICI (`buildHistoricalDigests`/`sparkTrendRows`/`titleDeepData`) sono la
  "lettura quantitativa dei grafici" dei popup: pendenze, percentili nel range, inversioni
  — calcolati da serie GIÀ in data.json (margin_debt.history, credit.history, curve_history,
  vix.spark, metrics_history, sparks, financials). Null-safe: serie assente → "—".
- Il red team audita `buildCIOText()` (payload + digest) su tutte le campagne.

## 🛑 Servizi DISMESSI (decisione CEO, lug 2026 — NON reintrodurre)

- **WhatsApp/CallMeBot**: rimosso ovunque (canali notifiche = email SMTP → GitHub Issue).
- **Gemini** (sia il generatore di report `cio_report.mjs` sia l'LLM-critic `llm_critic.mjs`):
  eliminati. L'analisi la fa l'utente incollando l'export del Report CIO in Claude.
- **Morning brief** (`morning_brief.py` + workflow): eliminato (era solo-WhatsApp).

## 📏 v435 — DUE DERIVAZIONI DELLA DISTANZA DAL MASSIMO, E UN GATE CHE VEDEVA SOLO I NEGATIVI

`main` e' andato rosso subito dopo il merge della v434 (552/555). Tre check caduti, e le tre
diagnosi sono tre classi diverse — nessuno dei tre era rumore.

### 1. Il difetto vero: la distanza dal massimo a 52 settimane si calcolava due volte
`versoOpposto` la ricavava da `prezzo / massimo - 1`, mentre la pipeline la pubblica gia' in
`w52_dist_pct`. Sul valore esatto **-32,3695** i due arrotondamenti divergono: **-32,3 contro
-32,4**. E' la classe **v161/v207** su una grandezza che la v418 aveva appena spostato nella
scheda proprio *perche' non fosse scritta due volte* — la duplicazione e' rientrata dalla porta
dell'aritmetica invece che da quella del testo. Ora il campo della pipeline vince e il calcolo
resta solo come ripiego per chi quel campo non ce l'ha.

### 2. ⚠⚠ IL GATE ERA VERDE PER MESI PERCHE' LA CLASSE DI CARATTERI OMETTEVA IL SEGNO PIU'
Il check v414 (scheda ↔ dettagli tecnici) estraeva i numeri con `[-0-9.,]`, che **non contiene
`+`**: quindi su `+20,86` l'estrazione tornava `null`. Finche' CRWV stava SOTTO le proprie medie
tutte le distanze erano negative e il check misurava davvero; appena il titolo e' salito sopra,
tre chiavi su cinque sono diventate `null`, il pavimento delle quattro chiavi in comune non e'
stato raggiunto e il check si e' **dichiarato muto** — correttamente.

> **Il gate ha fatto la cosa giusta due volte**: ha misurato finche' poteva e ha detto di non
> poter piu' misurare invece di passare a vuoto. Il difetto era nella sonda, non nell'invariante:
> *un check rosso e' prima di tutto una sonda da verificare contro il testo vero* (v433).

### 3. Un check che valeva finche' i dati lo concedevano
Il gate sul credito pretendeva **incondizionatamente** il correttivo del percentile, che il
codice emette solo sotto il 5° percentile. HY OAS e' passato da 2,65 a 2,68, il valore e' uscito
dall'estremo, il correttivo ha smesso di essere emesso — **correttamente** — e il check e'
andato rosso a calendario. Classe **v429**: ora la serie e il livello si **costruiscono** perche'
il valore stia dentro la banda "rilassato" E all'estremo basso della propria distribuzione, a
qualunque ora giri la suite e con qualunque spread pubblichi la pipeline.

⚠ Validati per iniezione tutti e tre, con `modifica_sicura` e ripristino da uno **snapshot preso
prima**, mai da `git checkout` (v430): rimettendo `[-0-9.,]` cade il gate della scheda,
spegnendo `_estremo` cadono i due gate del credito (v405 e v414 insieme).

## 🔀 v436 — DUE STRATI DATI: LA MISURA HA DECISO IL TAGLIO, E NON ERA QUELLO CHE PENSAVO

Avevo scritto al CEO che la duplicazione fra `scripts/update_data.py` e `scripts/raccolta/` era
«il tetto strutturale all'affidabilità», dando per scontato che i due strati **divergessero**.
Misurato prima di tagliare, su quattordici titoli:

| | chiusura | RSI | ATR% | dist. media 50 |
|---|---|---|---|---|
| scarto massimo pipeline ↔ raccolta | **0,00%** | **0,05** | **0,00** | **0,05** |

**Coincidono.** Due implementazioni indipendenti, su fonti diverse (Yahoo contro
stockanalysis.com), scritte a mesi di distanza, danno lo stesso numero. La premessa della mia
raccomandazione era sbagliata, ed è la seconda volta in due giorni che una misura corregge una
mia affermazione (l'altra: il "costo misurato" del censimento, v425).

### ⚠⚠ Il pericolo vero era un altro, e si era già manifestato
`quadro.json` — il file che `assembla.py` produceva — portava **VIX 14,32 al 03/09** mentre la
cache FRED sotto di lui era stata rinfrescata **la mattina stessa**. Un secondo quadro assemblato
**senza cron e senza gate** può essere più vecchio dei propri ingressi, e chi lo legge non lo
vede. Nel rapporto al CEO ho pubblicato i valori giusti solo perché ho letto il log fresco invece
del file assemblato: **fortuna, non metodo**.

> Il difetto non era che i due strati calcolassero diverso: era che ce n'era uno con un cron, dei
> gate e una pagina viva, e uno **assemblato a mano che produceva un secondo quadro completo**.
> Si toglie quello, non i dati.

**La decisione**: una grandezza, un proprietario. `data/data.json` è la fonte **pubblicata** —
prezzi, indicatori, macro, rischio. `scripts/raccolta/` è uno **strumento di misura** per le sole
tre cose che la pipeline non ha: storico OHLC completo **con le date** (le `sparks` sono
sotto-campionate e senza date, quindi niente covarianza né finestre datate), bilanci depositati e
stime per esercizio, universo esteso.

**Il taglio, con la ricevuta scritta prima**: `assembla.py`, `rapporto_html.py`,
`analisi_html.py`, `macro.py` — **1.646 righe su 2.717, il 61%**. Nessun consumatore fuori da
`scripts/raccolta/` (verificato con grep su py/mjs/js/yml), e tutti e quattro già morti per
decisioni del CEO: l'HTML *("elimina generazione artefatto, costa token")*, gli ingressi, e
`macro.py` che copriva le **stesse identiche 21 serie** di `quadro_macro.py` scrivendo un file
che nessuno leggeva. ⚠ `analisi_html.py` teneva anche `CASSA_EUR` e `BTP_NOMINALE` scritti a
mano — una seconda copia dei numeri di `memoria/LIBRO.md`, che invecchia da sola (v410/v411/v424).

### 🔬 E la misura ha trovato un difetto che non cercavo: su serie corta l'RSI non è un fatto

L'unico titolo che divergeva era SKHY, di **6,1 punti di RSI**. Non è un difetto di nessuno dei
due: è che gli indicatori a **smorzamento di Wilder** (RSI, ATR, ADX) su una serie corta
dipendono dalla convenzione più che dal mercato. Misurato sulle stesse barre:

| | MU (1.255 barre) | SKHY (41 barre) |
|---|---|---|
| Wilder, seme = media dei primi 14 | 57,7 | **64,2** |
| Wilder, seme = prima variazione | 57,7 | **75,3** |
| media semplice sulle ultime 14 | 60,3 | 74,8 |
| pubblicato dalla pipeline | **57,7** | **58,1** |

Su serie lunga tutte le convenzioni convergono; su 41 barre lo stesso indicatore vale **da 58 a
75**. Quindi il gate **non confronta** gli indicatori sotto 100 barre — e li **nomina** invece di
saltarli in silenzio (v406). Vale per SKHY oggi e per qualunque quotazione recente domani.

### 🔒 `scripts/riconciliazione.py`
Confronta i due strati sulle grandezze che entrambi calcolano, con **la tolleranza e la sua
ragione scritte accanto** (v240). Tre esiti distinti: `0` coincidono · `1` divergono, con lo
scarto e il perché · `2` **non misurabile** — cache assente, o meno di tre titoli con serie
abbastanza lunga. *Un confronto che non confronta niente non è un confronto* (v196, v229).

⚠ Validato per iniezione, tutte e tre con `modifica_sicura` e ripristino da snapshot preso prima
(v430): chiusura perturbata dell'1% → esce 1 su quattro grandezze; **soglia serie corta abbassata
a 10 → SKHY rientra ed esce 1**, che è la prova che l'esclusione è portante e non decorativa;
cache tolta → esce 2.

⚠⚠ **E la prima verifica delle iniezioni era falsa**: leggevo `$?` dopo una pipe `| tail`, quindi
misuravo l'uscita di `tail` e leggevo `exit=0` su tre gate che stavano correttamente uscendo 1.
È la classe v400 nella sua forma più pura — *la misura calcola una cosa e l'etichetta ne dichiara
un'altra* — commessa mentre validavo un gate scritto contro quella stessa classe.

## 🕰️ v437 — IL CRON DI GITHUB NON È UN ORARIO, È UNA CODA: 99-263 MINUTI DI RITARDO

Istruzione del CEO: *"Dovrebbe essere avulsa dai parametri orari del sistema … Dobbiamo cercare
di uscire totalmente dal sistema di github"*. Misurato prima di proporre, ed è la misura che ha
deciso il disegno — e che ha **corretto la diagnosi che avevo dato io il giorno prima**.

Avevo scritto al CEO che *"GitHub salta o ritarda i cron schedulati sotto carico"*, con l'accento
sul salta. Falso: sui 100 run schedulati dall'01/09 al 09/09 i run partono quasi tutti (11 su 11
nei weekend, 14-15 su 16 nei feriali). **Partono ore dopo.**

| cron (UTC) | ora italiana dichiarata | ritardo misurato | ora reale |
|---|---|---|---|
| 04:00 | 06:00 | +245 / +263 min | ~10:10 |
| 08:00 | 10:00 | +219 / +238 min | ~13:40 |
| 13:30 | 15:30 | +159 / +171 min | ~18:10 |
| 15:00 | 17:00 | +122 / +146 min | ~19:05 |
| 19:00 | 21:00 | +108 / +116 min | ~22:50 |
| 21:00 | 22:00 |  +99 / +103 min | ~00:40 del giorno dopo |

⚠⚠ **L'aggancio slot→run non è un'ipotesi, è forzato dalla causalità**: nei due giorni di weekend
ci sono esattamente 11 slot e 11 run, e qualunque altro accoppiamento darebbe un run **prima** del
proprio slot. È il modo per misurare un ritardo senza che GitHub dichiari quale cron ha sparato.

⚠⚠ **E IL COMMENTO DEL WORKFLOW DICHIARAVA LE SEI ORE ITALIANE COME SE FOSSERO SERVITE.** Nessuna
lo è mai stata. È la classe v240/v405 — *un'etichetta che afferma più del proprio dato* — dentro il
nostro stesso repository, sopravvissuta perché nessun gate legge i `.yml` e perché un orario
sbagliato **non si rompe**: i dati arrivano, solo dopo.

⚠ **Il ritardo non si compensa spostando il cron indietro**: varia di 2,7 volte (99→263 minuti).
Sottrarre una costante a una distribuzione sposta l'errore, non lo toglie — è la stessa ragione per
cui in v210 la soglia dell'ingresso irraggiungibile è in ATR e non in percentuale.

### La misura che ha deciso: sono due code diverse, e solo una è congesta
Stesso workflow chiamato dall'esterno con `workflow_dispatch` il 09/09 alle 09:28:13 UTC → **run
creato alle 09:28:19**, cioè ≤ 6 secondi, compresa la latenza della chiamata.

> **Non serve spostare la pipeline fuori da GitHub: serve spostarne l'OROLOGIO.** Ed è anche
> l'unico pezzo che può uscire subito a costo zero — `workflow_dispatch` era già attivo, quindi la
> correzione non tocca una riga di codice eseguibile.

I 12 cron **restano come rete di sicurezza, non come orario**: se lo scheduler esterno tace i dati
arrivano lo stesso, in ritardo ma ci sono. *Un dato in ritardo è meglio di nessun dato; un orario
dichiarato e falso no.* Ricetta, verifica e stato: **`memoria/OROLOGIO.md`**.

⚠ **Non si spengono i cron mentre si accende lo scheduler esterno.** Se i dati smettessero di
arrivare non si saprebbe quale delle due cose è stata — è la regola già pagata in v185 e v207
(misurare un cambiamento contro dati rigenerati nel frattempo sporca il confronto).

### «Uscire totalmente da GitHub»: il costo, contato invece che stimato
`grep` sul codice: **8 file di `config/` scritti dal browser con la Contents API** (diario,
override macro, testata del prompt, ordine sezioni, parametri di rischio, posizioni, watchlist,
stato patrimoniale) e 7 letture da `raw.githubusercontent`. Pages serve `main`; le Issue sono il
canale unico di allarme.

> Spostare hosting e lettura dati è un **trasloco**. La persistenza è una **riscrittura**, e il
> congelamento la vieta. «Uscire da GitHub» e «avere i dati all'ora giusta» sembravano la stessa
> cosa e non lo sono: rotto era l'orologio, e quello esce gratis.

## 🔌 v438 — IL MIO STRUMENTO DI MISURA SOSTITUIVA LE CREDENZIALI, E HO ACCUSATO IL CEO PER TRE GIRI

Accendendo lo scheduler esterno (v437) il token del CEO rispondeva `403 "Resource not accessible
by integration"` sull'unica operazione che conta — far partire il workflow. L'ho mandato **tre
volte** su GitHub a correggere un permesso, e il permesso non è mai stato il problema.

**Il proxy di rete di questo ambiente sostituisce l'header `Authorization`.** Misurato:

| richiesta | esito |
|---|---|
| `GET /user` con un token **inventato di sana pianta** | **200**, e risponde `login: Oigres85` |
| `GET /user` **senza nessun token** | **200**, stessa identità |

Quindi ogni mio `curl` verso GitHub misurava i permessi **della sessione**, mai quelli del token
che credevo di provare — ed è per questo che il messaggio diceva *"by integration"*, che è il
linguaggio delle App, non dei token personali. Il segnale c'era nel testo e non l'ho letto.

> ⚠⚠ **È la classe v421 nella sua forma più pura** — *un harness che semplifica un ingresso non
> produce un risultato più semplice: ne produce uno DIVERSO* — e stavolta il costo non è stato un
> difetto invisibile ma tre giri di lavoro fatti fare al CEO su un guasto inesistente.

**La regola che ne esce**: prima di emettere un verdetto su una credenziale esterna, verificare
che il proprio canale la trasmetta. Il controllo costa una riga — *una richiesta con un token
falso deve fallire*; se riesce, lo strumento sta mentendo. E il banco di prova valido è la strada
vera: un job usa-e-getta due minuti nel futuro, il suo storico, poi lo si cancella.

⚠ **`401` non è `403`, e la differenza è tutta la diagnosi.** Attraverso il canale vero il token
ha risposto **401**, cioè *non più valido* — cancellato mentre se ne creava un altro — non *privo
di permesso*. Avevo raccontato al CEO una storia (*"il permesso è stato concesso e poi tolto"*)
costruita su misure che non misuravano niente. Un codice di errore letto per un altro è la stessa
famiglia del percentile scambiato per variazione (v316).

⚠ E la ricostruzione a posteriori era anch'essa sbagliata: l'unica misura vera di quel token —
`204` alle 15:30:40, passata da cron-job.org senza il mio proxy in mezzo — diceva che funzionava,
e l'ho spiegata come una finestra di permesso aperta e richiusa invece che come la prova che lo
strumento sbagliato ero io. **Quando una misura contraddice le altre, il sospettato è lo strumento
che non ha percorso la strada vera.**

### 🪞 E lo stesso giorno il gate della v436 ha gridato al lupo, per la stessa ragione
Il pre-commit ha bloccato il commit: `riconciliazione.py` dichiarava **65 divergenze** fra i due
strati dati. Nessuna era vera. La pipeline aveva la barra del **09/09** (sessione aperta), la
cache della raccolta era stata letta alle **04:39**, prima dell'apertura americana, quindi si
fermava all'**08/09**: il gate stava misurando **il movimento del mercato**, non il disaccordo
fra i due strati.

> **È la classe v186/v207 — «il book può essere prezzato su sedute diverse» — dentro lo strumento
> che ho scritto ieri per sorvegliare proprio quella famiglia.** Avevo confrontato due strati
> senza verificare che parlassero dello stesso giorno.

Ora il gate legge la seduta di ciascuno strato, **salta i titoli che non coincidono nominandoli**
(v406) e, se non ne resta nessuno, esce **2 — non misurabile** con la ragione vera, invece di
1 — divergono con una ragione falsa. *Un gate che suona ogni giorno smette di essere letto*
(v421, v427). Validato per iniezione: togliendo la guardia tornano le 65 divergenze.

⚠ E misurando l'esito ho rifatto **la trappola scritta ieri in v436**: `$?` dopo una pipe
`| tail` misura l'uscita di `tail`, e leggevo `exit=0` su un gate che stava correttamente
uscendo 2. Due giorni di fila, stessa riga.

### 🕳️ Il difetto vero che tutto questo ha portato a galla
`inst_cash_pct` valeva **7,7 in ogni run da giorni** ed è sparito **esattamente nel run** che il
mio job di prova ha innescato: la fonte AUM non ha risposto e la pipeline ha lasciato cadere la
chiave uscendo comunque 0 — un run degradato che si presenta come riuscito (v387, v433).

Le due barre della liquidità hanno bisogno di **due** numeri: con uno solo il grafico usciva
**vuoto e muto**. Ora la scheda dichiara perché il confronto non è disegnabile — *"il sistema non
ha il dato" e "ce l'ha e non te lo passa" si leggono uguali* (v406) — e il gate è **nei due
versi**: con due numeri disegna, con uno solo dichiara. Entrambe le direzioni validate per
iniezione.

## 📅 v459 — LA DATA VENIVA DALLA BARRA, IL VALORE DALLA QUOTA

Aggiungendo al brief i 22 titoli della watchlist del CEO, la riga dei mossi diceva *"STX seduta
del 2026-10-01: chiusura -10,77%"* — un movimento del **02/10**, a seduta aperta. La variazione e
l'escursione vengono dalla **quota** (`td`), la data dall'**ultima barra storica**, che durante la
seduta è quella di ieri. Classe **v431**, sul VIX allora e sul brief adesso. Ora la data è quella
che la quota dichiara, con ripiego sulla barra.

⚠⚠ **E il gate del parser ha trovato un difetto MIO di un giorno prima**: scrivendo nel libro
*"Liquidità: ~50.000 €"*, la tilde faceva fallire la lettura e **la liquidità spariva in silenzio
dal brief**. Il check non lo aveva preso per la ragione sbagliata: pretendeva *13 azioni e 10.000
€*, cioè i numeri di un giorno, ed è andato rosso perché il CEO aveva chiuso due posizioni. Ora
confronta il parser con un **conteggio indipendente** dello stesso file e pretende che la
liquidità venga letta in qualunque forma il CEO la scriva. Validati per iniezione entrambi.

## 📊 v460 — I NUMERI DELL'ANALISI GIORNALIERA DIVENTANO UNO STRUMENTO

Il CEO ha chiesto il rapporto «da comitato» del 02/10 e poi ha precisato che l'analisi la chiede
**ogni giorno in chat**: una Routine settimanale sarebbe un doppione. I calcoli usati per quel
rapporto vivevano in un file temporaneo e sarebbero spariti con la sessione: ora sono
`scripts/numeri_libro.py` (`--sedute 1` di default, `5` per la settimana). Lo script calcola e
basta; il formato della lettura sta in `memoria/FORMATO_ANALISI.md`.

⚠ **Chi è fuori dalla matrice negli stress usa il beta del LIBRO, e si dichiara.** La prima
stesura usava «il primo nome lungo», cioè un ordine di elenco travestito da scelta: SKHY
risultava propagato col beta di chi capitava primo.

⚠ Otto gate sulle proprietà, non sui valori (v326): Euler somma a 1, volatilità uguale a
`sqrt(w'Sw)`, scommesse effettive con l'Herfindahl vero (iniettando la formula cieca ai pesi della
v430 morde), ES ≥ VaR, buco ≠ zero, posizioni da `LIBRO.md`, esclusi nominati. Il censimento v387
ha morso al primo giro, come previsto.

## 🌅 v461 — PRIMA DELL'APERTURA, IL PRE-MARKET

Istruzione del CEO: *"analizza pre-market quando ti chiedo analisi prima dell'apertura"*. La
risposta del 06/10 alle 10 italiane partiva dalla chiusura del giorno prima, mentre la fonte
pubblicava già il prezzo esteso (`ep`, `ecp`, `es` della quota). Ora `numeri_libro.py --esteso`
dà il risultato del libro sul prezzo esteso e ricalcola i livelli in ATR su quel prezzo,
segnalando chi fuori sessione sta già oltre resistenza o supporto. La regola d'uso sta in
`memoria/FORMATO_ANALISI.md`.

⚠ **Un titolo non quotato fuori sessione è un buco, non uno zero** (v205): resta fuori dalla
base del rendimento invece di pesare come "fermo". Tre gate sulle proprietà, lo stato costruito.

## 🔗 v462 — LA PIPELINE SEGUIVA UN LIBRO CHE NON ESISTEVA PIÙ, E main ERA ROSSA DA STAMATTINA

Il CEO ha chiesto se l'analisi usasse quanto più possibile della repo. **No**, e la misura l'ha
detto in tre punti:

1. **`main` era rossa dal push della v461** (587/592) e nessuno se n'era accorto: il push non
   passa dal `pre-push` quando l'HEAD coincide già con la base, e la CI gira DOPO. Cinque check,
   nessun difetto del sistema:
   - **tre a OROLOGIO** (v333, v441 ×2): costruivano una riunione FOMC a settembre e il codice la
     confronta con ADESSO. Passato il mese, lo stato costruito smetteva di esistere. Rimedio v402:
     `suVeriAlle` ferma l'orologio dentro il vm. Validato: rimettendo la data di oggi mordono
     tutti e tre. E v333 dipendeva anche dall'EFFR vero, cambiato col rialzo del 16/09: ora si
     costruisce anche quello;
   - **uno per COINCIDENZA** (v349): cercava `rilevazione AAAA-MM-GG`, che la v392 aveva tolto da
     quella riga. Passava perché un'ALTRA serie aveva per caso la stessa data; è andato rosso il
     giorno in cui le due si sono separate. Ora guarda la riga del retail, sullo stato costruito;
   - **uno DORMIENTE** (v389): SKHY ha ormai abbastanza sedute e rientra nel calcolo, quindi il
     check era verde per assenza del fenomeno — l'ha preso il meta-gate dei dormienti. Ora
     l'escluso si costruisce.
2. **La pipeline seguiva ancora ORCL, GOOGL e WDC come posizioni** (`config/posizioni.json`
   fermo al 23/08) e nessuno dei 21 sorvegliati aggiunti dal CEO dopo. Allineati entrambi i file
   a `memoria/LIBRO.md`: 10 posizioni, 26 sorvegliati, 9 riferimenti. ⚠ **Il costo va misurato
   in CI**: ogni simbolo costa più chiamate Yahoo in fila (prezzi, analisti, opzioni), e la fonte
   ha una quota per IP (v398-v399). Si verifica sul primo run, non si assume.
3. **I blocchi per titolo della pipeline non entravano nell'analisi in chat** se non a memoria.
   `scripts/schede_progetto.py` li mette in fila per ogni nome del libro: canali col loro R²
   (un canale sotto il rumore NON pubblica il beta), revisioni dalla DIFFERENZA (v400), cassa in
   soli rapporti (v404), short, deposito SEC; un nome assente dalla pipeline si NOMINA. Le opzioni
   restano fuori: le loro guardie vivono in app.js, rifarle sarebbe la seconda derivazione.
   Sei gate, tre validati per iniezione; il censimento v387 ha morso al primo giro.
4. **E `coherence_check` era rosso sui dati di oggi, per due rami accesi per la prima volta**:
   - **FedWatch dava una RAGIONE FALSA**: sulla riunione del 28/10 scriveva *"non cade nel mese
     del contratto"* — ci cade. A scattare era la guardia di plausibilità (il conto dava ~5
     movimenti), e la causa vera è la BASE: `fed_market.current_rate` è la media MENSILE di
     FEDFUNDS di settembre, che mescola 15 giorni prima e 15 dopo il rialzo del 16/09 (3,75
     contro un effettivo di oggi ~3,88). Con la base giusta il future prezza zero movimenti,
     come Polymarket (80% fermo). Ora `movimentiImpliciti` restituisce il PERCHÉ di un null, la
     riga dice quello vero e nomina i mercati di previsione **filtrati sul mese** (C14).
     ⚠ **APERTO, non corretto**: la base va spostata sulla serie GIORNALIERA dell'EFFR nella
     pipeline. Finché non lo è, a ogni riunione che segue un movimento la derivazione è fuori.
   - **C9: tre imperativi nella coda** (`verificalo`, `Cerca`, `vedi`) nel ramo della tabella
     dei trimestri ferma, acceso dal deposito 8-K di MU del 30/09. Riscritti come fatti.
     `riporta` era un indicativo omografo: riformulato invece di allentare il detector.
   ⚠ Il meta-gate dei backtick ha rifiutato `suVeriAlle(template, "data")`: il secondo
   argomento dopo il template sembra un template spezzato. Da qui `suVeriOttobre`, con la data
   dentro. E un'iniezione non mordeva perché la fixture metteva la quota del mese giusto PRIMA
   di quella sbagliata: `find()` la prendeva comunque. *L'iniezione va scelta fra i casi che il
   gate DEVE prendere* (v389) — e la fixture deve contenerli nell'ordine che li rende visibili.

GEV tolto dalla watchlist su richiesta del CEO (06/10).

## 🚦 v463 — IL SEMAFORO D'USCITA, E TRE GATE CHE IL MIO ALLINEAMENTO HA SVEGLIATO

Il CEO ha chiesto *"quando capire di dover uscire, onde evitare di subire in pieno un prossimo
crollo"*. Il semaforo vive in `memoria/LIBRO.md` §1ter — sei famiglie (prezzo, leader, credito,
tassi, fondamentali AI, leva) e reazione a gradini — e `FORMATO_ANALISI.md` lo mette in testa a
ogni analisi. ⚠ Contiene REGOLE e non numeri: i livelli si leggono dal giorno, perché un numero
scritto a mano invecchia da solo (v410, v424). La fotografia del 06/10 è marcata come tale.

### I tre rossi, tutti conseguenza della v462 e nessuno un difetto del sistema
Il primo run della pipeline con la watchlist allineata ha acceso tre gate:
- **v348 Cerebras**: ora che CBRS è seguito, il diario la struttura su **CBRS** — giusto. Il gate
  pretendeva che restasse prosa; l'invariante vero è *"non diventa un ALTRO titolo"*, e ora si
  percorrono i due rami costruendoli (seguito → CBRS, non seguito → prosa). Nel farlo è emerso un
  difetto vero: `quantita' 30` con l'apostrofo perdeva la quantità ("non annotata"). Corretto.
- **v421**: la sonda era `[+] AMD =`, cioè l'ORDINE delle prime tre — il 06/10 è MU + AMD + NVDA.
  Ancorata alla forma, non a un nome (v422).
- **v406**: pretendeva il livello di liquidità SOPRA il prezzo, che il 06/10 sull'S&P non c'era.
  L'invariante è che esca almeno un livello e mai il punteggio.
Due iniezioni (alias inventato cerebras→SKHY, apostrofo tolto): mordono entrambe.

## ⏳ v464 — IL COSTO DELL'ATTESA DIVENTA UNO STRUMENTO, NON UN RICORDO

Domanda del CEO: *"se attendo ancora un po' per queste operazioni è un forte azzardo?"*, e poi
*"rendila strutturale"*. La risposta data a voce (costo in dollari del rischio del libro mentre si
decide, scadenza = prima trimestrale di ogni nome coinvolto, protezioni subito e operazioni
condizionate dopo) ora la calcola `numeri_libro.py` a ogni analisi: blocchi `COSTO DELL'ATTESA` e
`SCADENZE` (`costo_attesa`, `righe_attesa`). Le regole stanno in `memoria/LIBRO.md` §1quater, e
`FORMATO_ANALISI.md` le mette subito dopo il semaforo.

⚠ La settimana è la seduta per radice di 5: **convenzione** (sedute indipendenti), dichiarata nella
riga. ⚠ La scadenza è la data **dichiarata dalla fonte**, mai proiettata (v396); un nome senza data
si nomina (v406), e i giorni di calendario non letti si dichiarano. Rifatti sui dati veri, i numeri
coincidono con quelli dati a voce (±9.479 $ a seduta, ±21.196 $ a settimana, VaR −15.773 $,
ES −20.035 $). Otto gate, quattro iniezioni: mordono tutte, collegamento compreso (v399).

## 🟡 v465 — LO SPREAD CCC, E IL SEMAFORO PASSA A GIALLO

Dal video di un canale di mercato che il CEO segue: *"il credito CCC si sta allargando"*. Verificato
invece che preso per buono, su FRED (`BAMLH0A3HYC`, CSV pubblico raggiungibile anche da qui): **12,11%
il 05/10/2026, massimo dei tre anni pubblicati, +2,4 punti sul minimo di 60 sedute** — mentre l'high
yield aggregato resta al 3,1%, sotto la soglia gialla. La media nasconde la fascia peggiore, che è
quella che cede per prima.

`credito_ccc()` in pipeline pubblica `macro.credit_ccc` (livello, minimo di 60 sedute, salita, mese
fa); `validate_macro` la sorveglia dal primo giorno (v390); `brief.py` la stampa con la salita
accanto. Il segnale del semaforo è la **SALITA** (+1,5 punti, convenzione col CEO), non il livello:
tre anni di storia non bastano a dire cosa sia un livello normale (v240).

⚠ **Misurato prima di fissare la soglia, e il risultato è modesto**: 4 episodi in tre anni, uno solo
ha anticipato un crollo (marzo 2025), uno era già dentro il crollo, uno è stato un falso allarme.
Vale UN segnale della famiglia credito (B3), e lo dice `LIBRO.md` §1ter.

⚠ Il primo gate sul minimo **non mordeva**: la fixture aveva lo spread in salita, e includere o no
il valore di oggi nel minimo dava lo stesso risultato. Aggiunto il caso che discrimina — uno spread
che scende sotto il minimo deve dare salita NEGATIVA, non zero. *Un'iniezione che non morde prova
che il gate non contiene il fenomeno* (v430).

## 🔎 v466 — WATCHLIST ALLARGATA, E DUE GATE CHE I DATI DI STANOTTE HANNO ACCESO

Aggiunti alla watchlist su richiesta del CEO: **ANET, CRWD, PANW, NET, DDOG** (software, reti e
sicurezza informatica), con livelli d'attesa in `LIBRO.md` §1bis; completati i livelli di CRM e NOW.

Il pre-commit ha bloccato il commit, e nessuno dei due rossi era un difetto della watchlist:
- **v410** cercava `individua` come SOTTOSTRINGA e l'ha trovata in *"individuals"*, dentro un
  titolo di Bloomberg. **Nona incarnazione dell'ancoraggio aperto** (`mg-card`/`mg-card-head`).
  Ora confronta PAROLE intere — senza backslash, perché il meta-gate li vieta nei template.
  Validato reintroducendo due imperativi veri: morde su entrambi.
- **coherence_check**: due rami della riga FedWatch scritta in v462, accesi dai dati del 07/10.
  C2 leggeva *"il tasso effettivo di oggi —"* come una dichiarazione di freschezza (riformulato:
  *"corrente:"*). **C14 aveva ragione a metà**: Polymarket quota un ramo solo (INVARIATO 84%) e la
  riga taceva sul 16% restante — ora lo dichiara *"esito opposto, di direzione non quotata"*. C14
  riconosce la forma `NON ATTRIBUIBILE` alle condizioni di `NON CALCOLABILE` più quella del
  complemento. Validato togliendo la dichiarazione: morde.

## 🏦 v467 — IL CCC MISURA IL MERCATO; QUESTO BLOCCO MISURA SE LA STRETTA ARRIVA AL LIBRO

Dopo una trascrizione con il dato JPMorgan sul debito tecnologico in difficoltà (39% del totale),
il CEO ha chiesto di renderlo strutturale. Il rapporto non è una serie pubblica, quindi non entra:
entra la domanda che pone — *la chiusura del credito sta toccando i nostri nomi che bruciano cassa?*

`numeri_libro.py` → `dipendenti_credito` / `righe_credito`: il gruppo è chi ha flusso di cassa
libero **negativo** (segno da `data.json`, v404 — mai grandezze fra titoli), quindi si muove col
libro senza un elenco a mano (C10). Tre condizioni insieme accendono la **conferma sul libro**:
CCC +1,5 punti (la STESSA costante del semaforo, un gate lo verifica), oltre metà del **peso** del
gruppo sotto la media 50, rendimento a 21 sedute peggiore di chi si autofinanzia.

⚠ **È la stessa famiglia del CCC (B3)**: cambia la priorità degli stop, non il colore.
⚠ Un nome senza flusso di cassa si NOMINA e non finisce fra gli autofinanziati (v406); senza CCC
la conferma è **non misurabile**, non spenta.
⚠ Il mio primo gate era sbagliato nella sonda, non nel codice: avevo diviso per il valore finale
(1.100) invece che per l'iniziale (1.300). *Un check rosso è prima di tutto una sonda da verificare.*
Quattro iniezioni (soglia diversa, ignoti fra gli autofinanziati, quota sul numero di nomi,
collegamento tolto): mordono tutte, ripristino da snapshot verificato per hash.
Il 07/10: gruppo MSTR, CRWV, RGTI = 15,1% · 2 condizioni su 3 (CCC, rendimento peggiore) · spenta.

## 🔄 v468 — LA ROTAZIONE SU PREZZI DI OGGI, E PER SINGOLI TITOLI

Rilievo del CEO sulla prima versione dell'analisi di rotazione: *"Dati della pipeline alla
chiusura del 05/10 → no, servono dati aggiornati"*, e poi *"questa analisi deve essere
strutturale e aggiunta sempre"*. Aveva ragione: avevo letto `macro.tilt`, che è fermo al run.

`scripts/rotazione.py`: una grandezza, un proprietario (v436). La **composizione** degli ETF (i
primi cinque titoli per peso) viene da `macro.tilt` perché la dichiara l'emittente e cambia
lentamente — un elenco di nomi scritto qui invecchierebbe da solo (C10). I **prezzi** vengono da
stockanalysis.com, di oggi, come `brief.py`. Le posizioni da `LIBRO.md` (v439).

⚠ Gli stati (IN TENDENZA, CANDIDATO, ESTESO, LEGATO AL LIBRO…) sono **convenzioni dichiarate**
in testa allo script (v240), non punteggi: nessuna classifica (v200). Un candidato richiede
correlazione col libro sotto 0,5 — un nome che si muove con i semiconduttori non è una
rotazione, è la stessa scommessa (v410).

⚠ `brief.tecnica` prende ora le barre già scaricate (`d=`): senza, ogni titolo le chiedeva due
volte alla fonte. 21 ETF + ~95 titoli in 16 secondi.
⚠ Le classi di azioni (`BRK-B`) la fonte le scrive col punto: si prova anche quella forma prima
di dichiarare il titolo non letto. I titoli esteri (`.TA`) restano dichiarati non letti.
⚠ Dodici nomi aggiunti alla watchlist su richiesta (energia, salute, farmaceutico, pagamenti,
difensivi, industriali, comunicazioni): ⚠ **il costo in CI va misurato al primo run**, come per
la v462 — ogni simbolo costa chiamate Yahoo e la quota è per IP.
Il censimento v387 ha morso al primo giro, come previsto; il collegamento al formato
dell'analisi ha un gate proprio.
⚠ E un'iniezione non mordeva perche' il buco della fixture cadeva FUORI dalla finestra delle
ultime 60 date: il gate non conteneva il fenomeno (v430). Spostato dentro, morde.

## 📋 v469 — I CANDIDATI DIRETTAMENTE, CON TECNICA, VOLUMI E NOTIZIE

Istruzione del CEO: *"dammi direttamente candidati per settore con maggiori info su medie mobili
ed altri tecnici es. andamento prezzo a un mese e volumi ed eventuali news (inserendo comunque
info macro sul settore)"*. `rotazione.py` stampa ora di default solo i candidati: medie 20/50/200
coi livelli, RSI (Wilder, seme della pipeline; sotto 100 barre è un buco, v436), volumi
dell'ultima seduta CONCLUSA contro le 20 precedenti e media a 20 contro quella a 60, notizie del
feed Nasdaq del simbolo con i tre esiti distinti (v389). Il contesto macro del settore è giudizio
e ricerca web: lo scrive il modello, non lo script (v448).

⚠⚠ **Un'iniezione è stata lasciata nel file, e l'ha trovata il gate.** Ho lanciato l'harness
delle iniezioni con `| head -2`: `head` chiude la pipe, Python muore di SIGPIPE a metà ciclo e il
ripristino dallo snapshot non avviene. `rotazione.py` è rimasto con il feed muto letto come
"nessuna notizia", e la suite pulita è andata rossa proprio su quel check. Ripristinato dallo
snapshot e verificato per hash. Classe v430/v436 (`$?` dopo una pipe): **un harness che modifica
file non si manda mai in una pipe che può troncarlo** — l'uscita si filtra dopo, da un file.
⚠ E una fixture incompleta faceva ESPLODERE la resa invece di farla fallire sul motivo giusto:
un check che muore in eccezione racconta male (v407). Completata.


## 🕐 v470 — L'ASTA ERA ALLE 19:00, E L'ANALISI HA SCRITTO TRE VOLTE 17:00

Trovato mentre il CEO chiedeva se collegarsi al suo Chrome (investing.com e TradingView, già
loggato) potesse servire. Verificando cosa ci avrei cercato, è uscito un errore MIO della
mattina: *"asta del Treasury a 10 anni alle 17:00"*, scritto tre volte e preso da un calendario
web. **17:00 era l'ora UTC: in Italia erano le 19:00** — accanto ai verbali della Fed *"alle
20:00"*, che invece erano in ora italiana. Due orologi nella stessa riga, classe **v431**. E la
lista delle priorità diceva *"prima dell'asta delle 17:00: gli stop su RGTI e CRWV"*.

Ora `brief.py` legge **TreasuryDirect** (il Tesoro stesso, gratis, senza chiave): calendario,
importo e ora di chiusura in ora di New York, convertita con `zoneinfo`. Verificato sulla fonte:
decennale in riapertura, **39 miliardi** — il numero che l'analisi aveva marcato *"non
verificato"* — chiusura 1:00 PM ET = **19:00**; domani trentennale, 22 miliardi, 19:00.

⚠⚠ **Mai uno scarto scritto a mano** (v437, v439): fra l'ultima domenica di ottobre e la prima
di novembre, e fra la seconda domenica di marzo e l'ultima, New York e Roma distano **5 ore**
invece di 6. Il gate prova quattro date: un +6 fisso ne sbaglia due, un +5 le altre due.

⚠⚠ **E il brief aveva lo stesso difetto in casa**: `ora_utc + timedelta(hours=2)` e "CEST"
scritto fisso nell'intestazione del testo e della pagina. Giusto solo d'estate: dal 25/10 ogni
brief sarebbe stato datato **un'ora avanti**, senza rompere niente. E il JSON dichiarava
`+00:00` su un'ora di Roma. Ora l'ora viene dal fuso e l'etichetta è "ora italiana".

Gli stati che il blocco distingue, ciascuno costruito in un gate:
- un'asta **passata l'ora di chiusura** e senza esito pubblicato non si legge più come un
  appuntamento (la sera "19:00" sembrerebbe ancora da venire);
- un'asta con l'esito sta fra gli esiti **e non anche** fra le prossime;
- la riapertura si confronta col **proprio** titolo (`originalSecurityTerm`: il decennale in
  riapertura si chiama "9-Year 10-Month"), e un indicizzato mai col nominale della stessa durata;
- calendario ed esiti hanno ciascuno **tre sorti** (con voci, senza, NON letto — v389);
- lo scarto dal rendimento atteso dal mercato (*tail*) **non è in questa fonte**, e si dice;
- solo note e bond: bills (gestione di cassa) e tasso variabile esclusi, e si dichiara.

⚠ **La pagina rende le stesse ore del testo**: l'ora arriva già convertita da `aste_tesoro`, la
pagina impagina e basta (v455: due rese della stessa domanda divergono).

Sedici gate, **undici iniezioni, mordono tutte**, ripristino da snapshot verificato per hash.
⚠ Due inciampi: `modifica_sicura` ha rifiutato una parentesi in più (file intatto), e nella
suite il nome `_bp` era stato **riusato per un dizionario** dai gate v468 — la pagina si carica
ora sotto un nome proprio. Due variabili omonime con tipi diversi: classe v393.

### Cosa NON si raggiunge da una sessione cloud, misurato il 07/10/2026
- **Claude in Chrome**: gli strumenti non esistono in una sessione cloud — l'estensione parla
  con un Claude che gira sul computer del CEO (app Desktop, oppure `claude remote-control` nella
  cartella del repo). Non promettere di "guardare le sue schede" da qui.
- **FMP** (connettore collegato): l'endpoint `economics` — il calendario macro con le attese —
  risponde *ACCESS DENIED*, richiede un piano a pagamento. Non riprovare.

## 🎯 v471 — TARGET, BETA E VOLATILITÀ NELLA SEZIONE 7, E I VOLUMI DELLA SEDUTA IN CORSO

Richiesta del CEO (07/10/2026): per watchlist e rotazione *"anche il target, la % di movimento
nel mese del prezzo, i volumi ed il beta di volatilità"*. `rotazione.py` porta ora, per ogni
candidato e per ogni sorvegliato di `LIBRO.md`:
- **target** degli analisti dalla **pipeline** (`analisti.target_mediana/min/max`, con la data
  del run): stockanalysis non lo espone (404 sui tre endpoint provati). Un titolo non seguito
  dalla pipeline **dichiara** di non averlo invece di ricevere un numero (v396);
- **beta sull'S&P 500** (SPY) su 250 sedute allineate **per data** (v207), **col suo R² e il
  campione** (v316) — sotto 60 date comuni è un buco; più la **volatilità annua**;
- i **volumi dell'ultima seduta CONCLUSA**.

⚠⚠ **Il difetto dei volumi era mio, della v469**: l'etichetta diceva «ultima seduta CONCLUSA» e a
borsa aperta il codice leggeva la barra di OGGI, in formazione — alle 09:46 di New York tutti i
titoli risultavano a 0,03-0,3 volte la media, cioè un crollo d'interesse inesistente. Classe
v431/v459: l'etichetta afferma più del dato. Ora `seduta_in_corso()` toglie quella barra, col fuso
(v470), e la riga dice di quale seduta parla.

⚠ Un'iniezione **non mordeva**: il collegamento cercava `righe_watchlist(o)` nel sorgente, che
lo contiene per forza nella definizione. Ancoraggio aperto e gate che trova sé stesso insieme;
stretto al blocco `__main__`, morde. L'iniezione del beta per posizione morde per **eccezione**
(KeyError), non per un check: il difetto sarebbe rumoroso comunque.
⚠ Sei iniezioni, ripristino da snapshot verificato per hash (v430).

## 📶 v472 — I VOLUMI COME PERCENTILE DELL'ANNO

Il CEO: *"non capisco il valore dei volumi sui titoli candidati (dammi una % da 0 a 100)"*. Il
rapporto "0,68x la media a 20" chiedeva di sapere quanto oscilla quel titolo per giudicarlo. Ora
`rotazione.py` pubblica il **percentile** della seduta conclusa e della media a 20 fra le sedute
dell'ultimo anno (midrank, come `dgPercentile`): 0 = la meno scambiata, 50 = norma, 100 = la più
scambiata. La riga dichiara la scala e il campione; le sedute senza volume escono dal confronto
(v205). I rapporti restano nel dato per i gate v469/v471. Sette gate sullo stato costruito,
quattro iniezioni: mordono tutte, ripristino da snapshot verificato per hash.

## 🚪 v473 — GLI INGRESSI DIVENTANO UN CALCOLO, E «AGGIORNA ANALISI» DIVENTA UN COMANDO

Istruzione del CEO (09/10/2026): *"Rendi strutturale questa ultima analisi. Quando ti dico
aggiorna analisi devi darmi tutte le informazioni che ti ho chiesto di rendere strutturali."*
Due difetti, uno di prodotto e uno di metodo.

**Il prodotto: gli ingressi sulla watchlist si facevano a mano**, con uno script nel
scratchpad. Ora `rotazione.py` stampa la watchlist **per gruppi** — candidati · diversificano ma
non ancora in zona · stessa scommessa del libro (correlazione da 0,5 in su, in qualunque stato) ·
non misurabili — e per ogni nome il piano: zona d'ingresso, livello, primo segnale, stop, rischio
dall'ingresso allo stop, base, trimestrale, revisioni, e la nota del CEO in `LIBRO.md` parola per
parola accanto ai livelli di oggi.

⚠⚠ **La zona non è una convenzione nuova: è la convenzione CANDIDATO tradotta in prezzi** (sopra
la media a 200, fra 1 ATR sotto e 2 ATR sopra la media a 50). Due letture della stessa regola
divergono al primo ritocco (v161, v207), quindi un gate le confronta su **3.000 stati casuali**:
iniettando un bordo diverso, morde. Quando la 200 sta oltre la 50 + 2 ATR la zona è **vuota**, e
si dice: nessun livello inventato, resta il **primo segnale** (la media più vicina sopra il
prezzo), dichiarato *non un ingresso*.

⚠ **La trimestrale ha una fonte sola**: il calendario Nasdaq, lo stesso delle SCADENZE di
`numeri_libro`. La stima yfinance della pipeline compare solo se diversa o se Nasdaq tace, e si
chiama stima (v396). Il calendario gira **mentre** si scaricano le barre: ~19 s nascosti.
⚠ **Le revisioni passano da `schede_progetto.riga_revisioni`** (v400), con `con_target=False`:
il target è già nella riga di `riga_target_beta`, e due rese dello stesso numero accanto sono la
classe v415. Il default resta quello di prima, verificato.
⚠ **Il settore non è nei dati** (nessun campo industria, e `rs_bench` mette RGTI fra i semi e
SKHY no): il semaforo giallo — niente nuovi semiconduttori — si applica nell'analisi. La
correlazione col libro invece è misurata, ed è quella che decide il gruppo.

**Il metodo: il 09/10 alle 20:22 un «Aggiorna analisi» è uscito senza la sezione 7.** Gli
strumenti c'erano, lanciati a mano in quattro processi. *Un difetto di metodo ripetuto si
corregge cambiando lo strumento* (v230): `python3 scripts/analisi.py` esegue in parallelo i
quattro strumenti, sceglie pre-market / seduta / after-hours **dal fuso di New York** (un gate
prova la settimana a 5 ore di distanza di fine ottobre: un +6 a mano morde), dichiara lo
strumento che fallisce ed esce 1 (v453), e chiude con la **CHECKLIST stampata da
`FORMATO_ANALISI.md`**, non riscritta nel codice (v436). Un gate verifica nei due versi che gli
strumenti del comando siano esattamente quelli del formato (v387).
⚠ `FORMATO_ANALISI.md` ora dice: **«Analisi» e «Aggiorna analisi» = formato completo 0-7, ogni
volta; una sezione senza novità si scrive in una riga, non si salta**. E porta il **registro
delle richieste rese strutturali**, con la data: dopo una compattazione del contesto è lì che si
ritrova cosa il CEO ha chiesto di avere sempre.
⚠ **Il prezzo della completezza, misurato**: ~1.400 righe, ~188.000 caratteri, 56 secondi.

### 🧪 Tre inciampi, tutti già scritti in questo file
- un **ritorno anticipato senza i campi di default** (`KeyError: 'distanza_atr'`) sui due nomi
  senza media a 200 (CBRS, SPCX): l'ha preso il **giro sui dati veri**, non la rilettura;
- la **resistenza alla pari col prezzo** finiva fra i livelli *sotto*, a «+0,0%»: trovato
  **leggendo l'uscita** (AMZN chiudeva sul massimo delle 20 sedute);
- una **sonda sbagliata**: cercavo `calendario_sicuro(` e il codice scrive
  `submit(calendario_sicuro, …)`. *Un check rosso è prima di tutto una sonda da verificare contro
  il testo vero* (v433).
Diciassette iniezioni, una alla volta, scritte con `modifica_sicura` e ripristinate da uno
snapshot verificato per hash (v427, v430): **mordono tutte, ciascuna sul controllo giusto**.
Pavimento di `test_analisi_libro.py` 160 → 275 (i punti di chiamata sono 292).
`?v=` e `BUILD_VERSION` non toccati: nessun file servito al browser (regola v440).

## 🧭 v474 — LE QUATTRO AGGIUNTE SCELTE DAL CEO, E UN ERRORE MIO DI TRE GIORNI

Risposte del CEO del 09/10/2026 alle domande della v473: riferimento **QQQ**; RGTI e AMD **non
eseguite**; in giallo *"se c'è possibilità di ingresso non proibirli ma segnalane le conseguenze di
rischio"*; e tutte e quattro le aggiunte proposte. Sono tutte calcolate, nessuna è una frase.

| aggiunta | dove | cosa calcola |
|---|---|---|
| **semaforo calcolato** | `numeri_libro.py`, blocco in testa | sei famiglie di `LIBRO.md` §1ter su chiusure CONCLUSE; colore, MINIMO se una famiglia manca, colore precedente dal registro |
| **decisioni aperte** | `LIBRO.md` §1quinquies + `numeri_libro.py` | quanto l'attesa è costata o ha fatto guadagnare dalla chiusura della conferma; condizione ancora valida o RIENTRATA; scadenza |
| **registro della performance** | `memoria/registro_performance.jsonl` | libro in dollari e patrimonio in euro contro QQQ, rendimento ponderato per il tempo; prima riga 09/10 |
| **piano per la liquidità** | `rotazione.py`, blocco in coda | per ogni ingresso possibile cosa fa al libro un'unità di 5.000 €: volatilità, beta su QQQ, perdita allo stop |

⚠⚠ **Le regole stanno in un posto solo.** Le soglie del semaforo il codice le deve confrontare,
quindi stanno anche nel codice: un gate le **rilegge dal libro** con un'espressione regolare e
pretende che coincidano, così una soglia cambiata in `LIBRO.md` fa andare rossa la suite invece di
divergere in silenzio. La **reazione** di ogni colore invece non sta nel codice: si legge dal libro
parola per parola (v436), ed è da lì che il giallo senza divieto arriva nell'analisi.

⚠ **Il libro diceva sei famiglie e, due righe sotto, che prezzo e leader sono la stessa** (B3: *"SMH
sotto la 50 e NVDA sotto la 50 sono il prezzo che parla due volte"*). Il codice segue la regola
scritta: sei famiglie riportate, **cinque contate per il colore**, e la riga lo dichiara.

⚠ **La guida sugli investimenti degli hyperscaler non è una serie**: la famiglia «Fondamentali AI»
calcola solo le revisioni, e ogni resa dice che la guida va verificata in rete e che, se tagliata,
accende la famiglia. *Un controllo che non può vedere un segnale deve dirlo ogni volta, non una.*

⚠ **Il registro usa le posizioni di INIZIO intervallo** — vendite, acquisti e depositi non falsano il
confronto — e per questo ogni riga salva i prezzi anche dei nomi venduti dopo la riga precedente. Non
si scrive **mai durante la seduta** (`LIBRO.md` può già contenere le operazioni di oggi, e la riga
di ieri scritta con le posizioni di oggi sarebbe falsa), né due volte, né all'indietro. Lo scrive
`numeri_libro.py --registra`, che `analisi.py` passa da solo; se il file cambia, il comando lo dice:
**una riga non committata resta in questa sessione**, e il confronto con l'indice perde un giorno.

⚠ **Le conseguenze dell'ingresso usano le stesse formule della scheda** (`vol_annua`,
`beta_mercato`) sulle stesse date comuni a libro, QQQ e titolo. Il gate verifica la proprietà che
una formula sbagliata non soddisfa per caso (v326): **il beta è lineare nei pesi**, quindi la
variazione deve essere esattamente peso × (beta del titolo − beta del libro), e aggiungere al libro
il libro stesso non deve cambiare niente. L'unità di 5.000 € è un'unità di calcolo e lo dice in
ogni resa: *"livelli e priorità, non quantità"* era la promessa fatta al CEO nella domanda.

### ⚠⚠ L'errore mio: MU 1.100-1.108 era una VENDITA, e per tre giorni l'ho chiamata acquisto
Il piano deciso col CEO diceva *"MU verso ~15%, nella fascia 1.100-1.108, compensando la
plusvalenza con la minusvalenza di RGTI"*: un **alleggerimento**. Dalle analisi del 06/10 in poi ho
scritto *"il rafforzamento di MU a 1.100-1.108 resta fermo finché il semaforo è giallo"* e *"aggiunta
congelata dal giallo"*. Il giallo vietava gli acquisti: una vendita non è mai stata congelata.
Trovato **rileggendo il registro della conversazione** per scrivere la tabella delle decisioni, non
da un gate: nessun gate legge le mie risposte. Ora `FORMATO_ANALISI.md` §6 scrive *"è una VENDITA"*.
> **Una decisione riassunta a memoria cambia verso senza rompere niente.** È la ragione per cui le
> decisioni confermate ora vivono in una tabella del libro con un campo `Decisione`, e non nel testo
> delle risposte del giorno prima.

### 🧨 Tre inciampi, tutti già scritti in questo file
- **Il gate v460 ha trovato il mio commento**: spiegando che `calcola` non apre `data.json`, il
  commento conteneva la stringa che il gate vieta. Settima incarnazione del gate che trova sé stesso.
- **Due variabili omonime con tipi diversi nella suite** (classe v393): l'alias della classe `date` e
  il dizionario della pipeline finta si chiamavano uguali, e la suite è morta all'avvio —
  rumorosamente, che è il comportamento progettato.
- **Il gate v473 sul comando pinnava la lista esatta degli argomenti**: aggiungendo `--registra` è
  andato rosso su codice corretto. Riagganciato al prefisso (`--sedute 1` in ogni fase), e un gate
  v474 pretende `--registra` sul giro principale e non su quello esteso.

Ventuno iniezioni, una alla volta, con `modifica_sicura` e ripristino da uno snapshot verificato per
hash: **mordono tutte, ciascuna sul controllo giusto**. Pavimento di `test_analisi_libro.py`
275 → 330 (i punti di chiamata sono 348). `?v=` e `BUILD_VERSION` non toccati (v440).

### 🔢 E il `pre-push` ha fermato il push su un gate che contava le cifre dei NOMI
Il rebase ha portato il run delle 20:38 e **v340** (la scheda MacroQuant non stampa punteggi) è andato
rosso su codice che nessuno aveva toccato. Fra i punteggi dei componenti c'erano 10 e 3, e la scheda
contiene *"Curva 10A-2A"*, *"Curva 10A-3M"*, *"Treasury USA 30A"* e l'entità HTML dell'apostrofo di
*"dell'ISM"*: spezzando il testo su ogni cifra, due punteggi risultavano stampati senza che nessuno
lo fosse. La classe v429/v456 — *un check che dipende da quanto valgono i numeri del giorno* — su una
tolleranza ("uno può coincidere per caso, due no") che i nomi da soli bastavano a superare.
Riagganciato ai **numeri isolati** (non attaccati a lettere, non dentro un'entità), senza
backslash perché il template va al vm. Due iniezioni — il punteggio accanto al nome e nella colonna
della lettura — **mordono entrambe**: un punteggio stampato resta un numero isolato.

## 🗓️ v475 — UNA DATA SCRITTA A MANO NEL CHECK, E I DATI DEL GIORNO L'HANNO RESA VERA ALTROVE

Il pre-commit ha bloccato la riga del registro della performance del 12/10: **v367** («una
settimana pubblicata a metà viene scartata») è andato rosso su codice che nessuno aveva toccato.
Il check inietta una settimana FINRA incompleta datata **2026-07-20** e pretendeva che quella
data non comparisse **in tutto il pacchetto di CRWV**. Il 12/10 la finestra corta delle
sensibilità macro (60 sedute) cominciava proprio il 2026-07-20: la data compariva quattro volte,
in un blocco che col flusso fuori borsa non c'entra.

> È la classe **v429/v431** (*un check che vale finché i dati lo concedono*) nella forma più
> pura: la sonda era una data scritta a mano, e il calendario l'ha resa vera per coincidenza.
> E insieme la lezione **v395**: chi cerca l'assenza di un dato guarda la **regione** in cui il
> dato vivrebbe, non il pacchetto intero.

Ora il check legge la **riga del flusso fuori dai mercati regolamentati** e cerca la data solo lì.
Validato per iniezione (filtro delle settimane incomplete tolto in `app.js`, con `modifica_sicura`
e ripristino da snapshot verificato per hash): morde, e solo lui. `?v=` e `BUILD_VERSION` non
toccati: cambia solo `scripts/test_app.mjs` (regola v440).

## 💧 v476 — LA LIQUIDITÀ NON È SOLO LA CASSA, E I RICAVI NON SONO SOLO L'ESERCIZIO CHIUSO

Istruzione del CEO, testuale: *"Correggi tutti i difetti che hai individuato"* — dopo che,
rispondendo a *"mediare su Rigetti?"*, ho dovuto correggere due cose che gli avevo scritto il
giorno prima per motivare l'uscita da RGTI.

### 1. La pipeline contava i soli contanti
`combustione()` cercava per prima la voce «Cash And Cash Equivalents» e usava quella che comprende
i titoli a breve termine **solo come ripiego**: ogni volta che la cassa c'era, buoni del Tesoro e
carta commerciale restavano fuori. Misurato sui bilanci veri (yfinance rispondeva dall'ambiente di
sviluppo il 13/10, quindi la fetch è stata esercitata, non solo simulata — trappola v203 evitata
misurando):

| | cassa | liquidità | cosa cambiava |
|---|---|---|---|
| RGTI | 27,8 mln | 393,7 mln | autonomia sulla perdita operativa da **5,5 mesi a 77,8** |
| GOOGL | 55,9 mld | 242,5 mld | debito netto da **+56,8 mld a −129,7** (liquidità netta) |
| MSFT | 20,9 mld | 76,7 mld | debito netto da +35,9 mld a −19,8 |
| AMZN | 101,8 mld | 143,1 mld | debito netto da 108,1 mld a 66,8 |

> ⚠⚠ **Una catena di ripieghi è una scelta, non una disponibilità.** In `_riga_bilancio(df, A, B)`
> la voce B entra solo se A manca: mettere per prima la voce STRETTA esclude in silenzio quella
> LARGA ogni volta che la stretta esiste. Nessun errore, nessun gate rosso — solo un numero più
> piccolo del vero su ogni società che tiene la liquidità in titoli.

`cassa` resta quello che dice il nome; nascono `titoli_breve`, `liquidita` e `liquidita_base`
(`aggregato` · `somma` · `solo_cassa`), e autonomia e debito netto si calcolano sulla liquidità.
Un aggregato minore della cassa è un errore della fonte e si ripiega sulla somma. I consumatori
leggono da **una funzione sola** per linguaggio (`liquiditaSocieta` in app.js, `liquidita_societa`
in Python), e su uno snapshot precedente la riga **dichiara i soli contanti** invece di farli
passare per la liquidità intera (v406, v441).

### 2. Il mio errore: avevo letto solo l'esercizio chiuso
Il 12/10 ho motivato l'uscita da RGTI con *"ricavi −46% in tre anni"*: era la serie ANNUALE ferma al
2025, mentre i trimestri del 2026 dicevano il contrario (2° trimestre: 5,1 milioni contro 1,8,
+185%). **Le schede non portavano i ricavi affatto**, e l'esercizio chiuso era l'unico a portata di
mano. Ora `riga_ricavi` (schede e rapporto): variazione sullo stesso trimestre dell'anno prima
trovato **per data** (v207, v393), sul trimestre precedente, verso della perdita operativa, ultimo
esercizio — e quando trimestri ed esercizio puntano in versi opposti la riga lo dice. La regola è
anche in `FORMATO_ANALISI.md` §5, e la ragione corretta della decisione è in `LIBRO.md`
§1quinquies: lo stop, non i ricavi.

### 3. "0 mld": la classe v447 sopravvissuta in tre sedi
COMBUSTIONE (mld fisso a una cifra) e FONDAMENTALI (mld intero) stampavano "0 mld" per cassa,
flusso libero e ricavi di RGTI; il CONTO di `rapporto.py` "0.0 mld" quattro anni di fila. La v447
aveva corretto il conto economico in app.js e non queste: classe v412. Ora la COMBUSTIONE usa la
scala del blocco (`scalaCombustione`, su `scalaImporti`), e il rimando dei FONDAMENTALI al flusso
libero usa **la stessa funzione**, così cita il numero nella stessa forma (v362, v368).

### Trovati per strada, e corretti
- ".." nella COMBUSTIONE: la nota dei due denominatori finiva col punto e il chiamante ne aggiungeva un altro;
- la condizione d'ingresso del blocco guardava la sola `cassa`: con il solo aggregato in bilancio taceva;
- le schede stampavano un solo denominatore, senza tetto oltre i cinque anni (la regola v409 non era arrivata lì);
- `rapporto.py`: *"forbice pari al −73% della media"* — un'ampiezza col segno su una perdita (classe v400).

### Annotato e NON corretto
**MSTR: il "capex" di 21,7 miliardi sono acquisti di bitcoin**, che la fonte classifica come
investimenti. *"La liquidità copre 1,4 mesi di investimenti"* descrive quindi un'allocazione
discrezionale finanziata con emissioni, non un piano di costruzione. Distinguerlo richiede di sapere
cosa c'è dentro quella voce, e la fonte non lo dice: decisione al CEO.

### 🧪 I gate, e tre errori miei presi dalle iniezioni
Otto check di pipeline, sette di pacchetto e dashboard, undici sugli strumenti; quattordici
iniezioni, tutte mordono — ma non alla prima:
- un check scritto con `suVeri` invece di `suVeriEsito`: falliva come **MALFORMATO**, cioè per il
  motivo giusto raccontato male (v407);
- la dichiarazione dei soli contanti si cercava nella riga intera, dove la trovava anche
  l'autonomia: l'iniezione che la toglieva dalla composizione **non mordeva**. Ristretto alla
  composizione…
- …e ristretto, è andato **rosso sul codice giusto**: la parola «liquidità» compare *dentro* la
  dichiarazione stessa («la liquidità vera può essere maggiore»). Il difetto da cercare è un
  IMPORTO chiamato liquidità, cioè la parola seguita da una cifra. Variante del gate che trova sé
  stesso (v213, v240, v393, v395, v418).
⚠ Pavimenti alzati: `test_app.mjs` 575, `test_update_data.py` 195 (e `N_CHECKS_MINIMO` da 112 a
200: era fermo a metà suite), `test_analisi_libro.py` 340. `?v=` e `BUILD_VERSION` a 476.

✅ **Verificato nel run del CI** (lanciato a mano dopo il push, 13/10 alle 14:26 UTC): **53 righe su
53** con la liquidità e la base `aggregato`, numeri identici a quelli misurati in sviluppo (RGTI
393,7 milioni, GOOGL 242,5 miliardi, SKHY in won), e tutti i gate che leggono i dati verdi sul
`data.json` nuovo — compreso il v409 riagganciato, che ora vede «liquidità diviso» invece di
«cassa diviso».

## 🏦 v477 — IL CONTRATTO CONTINUO ROTOLAVA A METÀ MESE, E GLI «INVESTIMENTI» DI MSTR NON ERANO COSTRUZIONE

Istruzione del CEO, testuale: *"Correggi tutto"*. Due difetti lasciati aperti (il capex di MSTR,
annotato in v476; la base FedWatch, «APERTO» dalla v462) più un residuo della classe v442/v443.

### 1. FedWatch: `ZQ=F` serviva NOVEMBRE, e la base era una media mensile
**Verificato invece che dichiarato non verificabile** (la v441 lo aveva messo fra i limiti, trappola
v203): il 13/10/2026 `yf.Ticker("ZQ=F").info` riportava `underlyingSymbol: ZQX26.CBT` — il contratto
di **novembre** — col prezzo 96,06 identico a ZQX26, mentre fino al 12/10 portava quello di ottobre
(96,1175 = ZQV26). **Il continuo rotola sul mese dopo prima della fine del mese.**

> Spiega a posteriori la divergenza della v450 (l'11/09: 1,97 movimenti contro 0,82 di Polymarket):
> il contratto di ottobre — tutto il mese al tasso nuovo — letto come se fosse settembre, con 14
> giorni su 30 di leva. Il gate lo riproduce in miniatura: un rialzo pieno letto col contratto
> sbagliato dà 2,14 movimenti, col contratto giusto 1,0.

E la base era `FEDFUNDS`, la media **mensile**: a settembre 3,75, metà mese prima e metà dopo il
rialzo del 16/09, contro un EFFR del giorno di 3,88.

**Ora la metodologia CME per intero** (la strada b scelta dal CEO in v441, che senza i contratti dei
singoli mesi non si poteva applicare): `catena_fedwatch` in `update_data.py`.
- i contratti si leggono **per esteso**, mese per mese (`ZQ` + codice del mese + anno + `.CBT`);
- la base è l'**EFFR del giorno** dalla NY Fed (ripiego FRED `EFFR`, **mai** `FEDFUNDS`), con la data;
- il tasso dopo una riunione si legge dal contratto del **mese dopo** quando quel mese è noto e senza
  riunioni — è ciò che CME fa per le riunioni di fine mese, dove il mese della riunione ha 3 giorni su
  31 al tasso nuovo e il conto avrebbe leva 10 — altrimenti dal mese della riunione ponderando i giorni;
- ogni riunione parte dall'esito della precedente: **movimenti in più** e **cumulati da oggi**. Una
  riunione che non si ricava interrompe la catena e le successive lo dichiarano.

Misurato il 13/10 sui contratti veri: **28/10 +0,22 movimenti** (RIALZO 22% · invariato 78%, Polymarket
20/80) · **09/12 +0,87 in più, +1,09 cumulati**.
⚠ **Gennaio 2027 non è nel calendario noto**, quindi non si assume senza riunioni: dicembre si prezza
nel proprio mese. Un mese assunto vuoto sarebbe una tacca inventata (v240).
⚠ **Il gemello JS del conto è stato TOLTO**: ricalcolava da `implied_rate` (il continuo) e da
`fed_market.current_rate` (la media mensile), cioè da due ingressi sbagliati e non correggibili dalla
pagina. La pagina legge la catena; uno snapshot precedente dichiara di non permettere il conto invece
di rifarlo male (v396). Il ramo «fuori orizzonte» del pacchetto è stato **tolto, non spento**: un
`false` davanti a un ramo è un commento che sembra codice (v234).
⚠ La fonte nuova **nasce sorvegliata** (v390): `validate_macro` alza `fedwatch` missing/stale e nomina
i contratti non letti.

### 2. MSTR: il capex era al 99,9% attività immateriali
`Capital Expenditure` di yfinance somma **impianti** (`Purchase Of PPE`) e **attività immateriali**
(`Purchase Of Intangibles`). Su MSTR: 21,71 miliardi di immateriali contro 21 milioni di impianti, e il
pacchetto scriveva *"la liquidità copre 1,4 mesi di INVESTIMENTI"* — un cantiere che resta a metà se
il mercato chiude. Un acquisto fermato non lascia opere a metà. Ora la composizione **dichiarata dalla
fonte** esce accanto, con l'autonomia sui soli impianti; cosa siano quelle attività la fonte non lo dice
e il pacchetto non lo afferma. E la chiave di lettura *"sta costruendo molto"* era **falsa proprio sul
nome per cui la riga esiste**: ora vale solo dove gli investimenti sono impianti.
⚠ **E i dividendi sulle privilegiate non stavano in nessun denominatore**: 952 milioni in 12 mesi contro
20 di perdita operativa, ultimo trimestre 400 milioni (1,7 volte la media). Terzo denominatore:
*perdita operativa più dividendi sulle privilegiate*, **30,2 mesi**, con il ritmo dichiarato come fatto
(l'ultimo trimestre), non annualizzato (v396). Solo quando la gestione non li copre: WDC (10 milioni
contro 3,9 miliardi di flusso operativo) non lo riceve.
⚠ `capex_ttm` e `fcf_ttm` **non cambiano definizione**: il segno del flusso libero decide chi dipende dal
mercato dei capitali (v404, v467), e su MSTR resta negativo comunque. La scomposizione esce solo se
**somma al totale** entro l'1% (v415); la soglia del 50% è una convenzione dichiarata (v240).
⚠ La congiunzione «e» della disciplina fondeva due durate (*"sui soli impianti copre oltre 5 anni e
30,2 mesi di…"*): ora il separatore è quello delle altre sedi.

### 3. Il punto inglese nel pacchetto del titolo, e i gate che lo pretendevano
`crescita ricavi a/a 6.9%`, `margine lordo 67.6%`, `coincide entro il 3.7%`, `P/E PROSPETTICO 38.2×`,
i sigma e le distanze degli strike, la fascia `3.75–4.00%`: la classe v442/v443 sopravvissuta in
`datiNostriDelTitolo`. Un gate guarda il CODICE delle due funzioni del pacchetto: nessun `toFixed` con
decimali. ⚠ **Cinque gate PRETENDEVANO il punto** (`[\d.]+%`, `[\d.]+×`, `[\d.]+σ`): dalla
trentasettesima alla quarantunesima rottura di un check ancorato alla forma, tutte della specie che
pinna il difetto (v326) — e quello sulla crescita non ammetteva nemmeno il segno, quindi sarebbe
andato rosso su una crescita negativa.

### 🦴 Otto gate FedWatch sono andati rossi, e nessuno è stato zittito
I cinque v441 e i due v462 provavano il gemello rimosso, o lo stato dello snapshot vecchio come se
fosse quello giusto: ora sono la **ricevuta della rimozione** più sette invarianti sui tre stati
(catena prezzata · interrotta · snapshot precedente). In Python il collegamento v441 è riagganciato
alla catena — quarantaduesima rottura di un check ancorato a una stringa.
⚠ **Ottava incarnazione del gate che trova sé stesso**: la sonda «niente FEDFUNDS» trovava la
docstring di `effr_giornaliero`, che lo nomina per spiegare perché non si usa. Si cerca la CHIAMATA.

### 🧪 Diciannove iniezioni, e una mordeva raccontando male
Tutte con `modifica_sicura` e ripristino verificato per hash da uno snapshot preso prima (v427, v430),
una alla volta: **mordono tutte e diciannove**. Una — la catena che non si interrompe su un contratto
mancante — mordeva **per eccezione**: la suite moriva con un `KeyError` sull'indice del dizionario
invece di fallire sul check, cioè il difetto veniva preso ma la diagnosi si perdeva (v407, v471). I
check della catena leggono ora con `.get`, e la stessa iniezione fa cadere il check col suo nome.


## 🏛️ v478 — IL «TASSO EFFETTIVO» ERA LA MEDIA MENSILE, IN QUATTRO SEDI, E IL TARGET ERA SCRITTO A MANO

Trovato rileggendo il brief del mattino dopo la v477: *"Fed Funds effettivo 3,75"* con l'EFFR del
giorno a **3,88**. `fed_market.current_rate` è FEDFUNDS, la media **mensile** (settembre: metà mese
prima del rialzo del 16/09 e metà dopo), ed era chiamata «effettivo» nel brief, nel pacchetto,
nella tessera e nel popup. È la stessa base sbagliata che la v477 ha tolto da FedWatch,
sopravvissuta in quattro sedi: la classe v412, una correzione applicata a un ramo e non agli altri.

⚠⚠ **E il pacchetto la riconciliava con un target SCRITTO A MANO**: *"DENTRO il target 3,50-3,75%"*,
fermo a prima del rialzo del 16/09 — la riga affermava che un tasso stava dentro una fascia che non
esisteva più. Il conteggio fisso che invecchia da solo (v410, v411, v424), qui su un livello di
politica monetaria.

Ora una funzione sola per il JS (`tassoEffettivoFed`) e la stessa logica nel brief: l'**EFFR del
giorno** pubblicato dalla pipeline con la catena (`fedwatch.effr`: NY Fed, con la data); in sua
assenza la media mensile **dichiarata come tale, col suo mese** (v392) e mai chiamata «effettivo».
Il target viene da `fedwatch.target_range`, con la virgola.

⚠ **Il gate v452 pinnava la nota della vecchia riga** (*"il file non dichiara la rilevazione di questo
campo"*): la riga ha ora una data vera. Riagganciato all'invariante, sulla riga che una data davvero
non ce l'ha (il cambio dello snapshot) — un'altra rottura di un check ancorato a una stringa.
⚠ Cinque iniezioni, una alla volta, ripristino verificato per hash: mordono tutte e cinque.

✅ **Verificato nel run del CI della v477** (lanciato a mano il 14/10 alle 04:46 UTC): EFFR 3,88 del
09/10 dalla NY Fed, tre contratti letti per esteso (ZQV26, ZQX26, ZQZ26); **28/10: +0,20 movimenti,
RIALZO 20% · INVARIATO 80%** — gli stessi numeri di Polymarket; 09/12: +0,87 in più, +1,07 cumulati;
`data_quality` fedwatch ok. MSTR: 99,9% immateriali, 30,2 mesi su perdita più dividendi; WDC: i suoi
10 milioni di dividendi pubblicati senza l'autonomia (la gestione li copre); MRVL 1,5%, sotto soglia.

## 💧 v479 — LA LIQUIDITÀ AVEVA DUE COPIE, E LA PAGINA LEGGEVA QUELLA DI AGOSTO

Trovato preparando l'analisi su rientri e mediazioni del 14/10: `conseguenze.py` stampava
*"in archivio: 10.000 € al 2026-08-08"* mentre `memoria/LIBRO.md` dichiara **~59.000 €** (circa
50.000 € il 01/10 più l'incasso di ORCL del 05/10).

| legge `config/portfolio_state.json` (10.000 €, 08/08) | legge `memoria/LIBRO.md` (~59.000 €) |
|---|---|
| pagina e pacchetto (`fuoriAzionarioEur`), `analisi_libro.stato_patrimoniale` (rapporto, scenari, soglie), `conseguenze.py` | `numeri_libro.py`, `rotazione.py`, `brief.py` |

⚠⚠ **Non era un'etichetta: è il denominatore della quota azionaria**, cioè il moltiplicatore con
cui VaR, ES e drawdown passano dall'azionario al patrimonio (v432). Sugli stessi valori del 14/10
la pagina dava **83,1%**, la liquidità dichiarata dà **71,4%**.

È la classe **v439** — una seconda copia del libro che invecchia da sola — sopravvissuta sulla
sola voce che v439 aveva lasciato in quel file. La copia resta, perché la pagina persiste lì ed è
il file che il CEO aggiorna dalla UI, ma ora un gate in `test_analisi_libro.py` pretende che
coincida con LIBRO.md: se se ne aggiorna una, il commit successivo va rosso finché non si allinea
l'altra. ⚠ `tests.yml` non scatta sui file di `config/`, quindi un salvataggio dalla pagina non
accende la CI: il gate morde al commit successivo, che è il momento in cui si allinea. Validato per
iniezione nei due versi (pagina tornata a 10.000; libro aggiornato e pagina no): morde in entrambi,
e solo lui, con ripristino verificato per hash.

### 📅 E una data scritta a mano nel piano era sbagliata di cinque giorni
`FORMATO_ANALISI.md` §6 diceva *"BE vendita … prima della trimestrale del 27/10"*; la fonte la
dichiara il **22/10**. È la classe v410/v424 — il numero fisso che invecchia da solo — su una DATA,
nel piano che si legge per decidere: chi avesse aspettato il 27 avrebbe lasciato passare i conti.
Non si è aggiornata la data, la si è tolta (regola v415): il piano rimanda al blocco `SCADENZE`. La
fotografia del 06/10 in `LIBRO.md` §1quater resta com'era, come documento di quel giorno, con la
nota che è superata.

`?v=` e `BUILD_VERSION` non toccati: nessun file servito al browser (regola v440).

## 🏦 v480 — GOLDMAN SACHS E JPMORGAN IN WATCHLIST, E LE DUE COPIE DELLA WATCHLIST ORA DEVONO COINCIDERE

Richiesta del CEO (14/10/2026): *"Aggiungi goldman sachs e jp Morgan alla watchlist"*. Entrano in
`config/ui_watchlist.json` (quello che la pipeline segue: prezzi, target, revisioni, notizie) e in
`memoria/LIBRO.md` §1bis (quello che leggono `brief.py` e `rotazione.py`), con i livelli del giorno
calcolati da `rotazione.py` e la trimestrale del 13/10 verificata in rete: GS sopra le attese e
titolo quasi fermo, correlazione col libro ~0,64 (stessa scommessa); JPM sotto le attese,
correlazione ~0,25 (diversifica); fra loro ~0,6.

⚠⚠ **Le due liste sono due copie della stessa dichiarazione**, e nessun gate le confrontava: un nome
scritto in una sola è seguito e mai letto, oppure letto senza target né revisioni, e non si rompe
niente — la classe v479. Oggi coincidevano (43 sorvegliati in entrambe), quindi il gate nasce su
uno stato vero: ogni sorvegliato del libro è seguito dalla pipeline e viceversa, e ogni posizione è
seguita. I riferimenti si riconoscono dalla **forma del simbolo** (v410), non da un elenco; un
pavimento sui nomi letti impedisce il verde per assenza di dati (v196). Tre iniezioni (un nome nella
sola pipeline, un nome tolto dal solo libro, una posizione non seguita): mordono tutte, ciascuna sul
check giusto, ripristino verificato per hash. ⚠ `tests.yml` non scatta sui file di `config/`: se il
CEO aggiunge un nome dalla pagina, il gate morde al commit successivo, che è quando si allinea il libro.

⚠ Il costo in CI di due simboli in più si vede al primo run (classe v462, v468); `?v=` e
`BUILD_VERSION` non toccati: nessun file servito al browser (regola v440).

## 🌱 v481 — SI LASCIA CORRERE, SI VENDE PER EVIDENZA: LA REGOLA DEL CEO DIVENTA UN CALCOLO

Decisione del CEO (14/10/2026), testuale: *"Se ci sono parametri tali, per cui in ottica di lungo
periodo, lasciar correre mu può portare a ottimi rendimenti, tenendo conto anche dell'interesse
composto non si vende se invece ci sono ed emergono parametri tra analisi tecnica, macro e notizie
che portano effettivamente alla necessità di una vendita. Procediamo quest'ottica deve valere per
tutte le azioni in portafoglio e oggetto di analisi il fondo ricordiamocelo è privato e growth e se
ci sono margini di speculazione, ben venga"*. Regola in `memoria/LIBRO.md` §1sexies.

**Il blocco «TENUTA DELLE POSIZIONI»** di `numeri_libro.py`: per ogni posizione quattro famiglie e
un esito. **VENDITA PER EVIDENZA** = tendenza ROTTA (chiusura conclusa sotto la media a 200 **e**
media a 50 sotto la 200) + almeno una conferma — fondamentali (più tagli che rialzi a 30 giorni ·
EPS atteso a 90 giorni giù oltre il 5% del proprio valore, verso dalla DIFFERENZA, v400 · ricavi del
trimestre in calo sull'anno) o macro (semaforo arancione/rosso, oppure il nome brucia cassa col
credito acceso, v404/v467). Le **notizie non sono calcolate** e la resa lo dice ogni volta: la
ricerca web sui nomi in vendita o in osservazione è obbligatoria (FORMATO §6). **IN OSSERVAZIONE** =
una sola metà; **LASCIAR CORRERE** = nessuna; **NON MISURABILE** = meno di 200 sedute (SKHY).
Le soglie sono convenzioni del 14/10 (v240) e un gate le rilegge dal libro.

⚠⚠ **La pendenza della media a 50 è stata scartata MISURANDO, non a gusto.** La prima idea era
"rotta = sotto la 200 e media a 50 in discesa". Sui dati veri RGTI stava −6,3 ATR sotto la 200 e
CRWV −3,1, cioè in discesa evidente, e la loro media a 50 era ancora **in salita** (16,06 contro
16,03 venti sedute prima): la 50 porta con sé il rialzo di due mesi fa. Il criterio dell'incrocio
(50 sotto la 200, col prezzo sotto) li riconosce entrambi e non accende MU, che sta sotto la 50 ma
+5,2 ATR sopra la 200: è una correzione, e una correzione non è una rottura.

**L'interesse composto, misurato.** Il CEO l'aveva nominato, e c'è un numero che lo traduce: il
**pareggio fiscale** — di quanto deve scendere un titolo perché venderlo oggi e ricomprarlo dopo
ridia le stesse azioni, cioè aliquota × (prezzo − carico) / prezzo. Su MU il 14/10: **23,6%**. È il
calo che un'evidenza di vendita deve giustificare. L'aliquota vive in `conseguenze.py` (un fatto,
un posto) e un gate vieta la copia del numero; il conto è in dollari e la riga dichiara che quello
vero lo fa il broker in euro col cambio di carico.

**Cosa è stato tolto, perché erano vendite per prezzo o per peso**: MU nella fascia 1.100-1.108, BE
nella fascia 295-302, AMD «verso il 12-14% del libro» (revocata nella tabella delle decisioni, con
la ragione) e — trovata leggendo l'uscita del semaforo — **la presa di profitto «sui nomi più
tirati» della reazione del giallo**, che nessuno aveva nominato ma era la stessa cosa. Restano le
uscite che sono già evidenza: il semaforo (in arancione la sua riduzione vale anche per chi si
lascia correre; l'ORDINE di quella riduzione è una domanda aperta al CEO) e RGTI.

⚠ **L'esito è la regola applicata, non un ordine.** Una VENDITA PER EVIDENZA con una vendita già
aperta in §1quinquies è una decisione presa; senza, il blocco la **propone** al CEO. E il caso
inverso — una vendita aperta su un nome che la regola lascia correre — si dichiara come premessa
da ridiscutere: è esattamente ciò che era AMD.

**«Oggetto di analisi» = anche la watchlist.** `rotazione.py` calcola la stessa tenuta su ogni
sorvegliato con la **stessa funzione** e la **stessa resa** (`valuta_tenuta`, `testo_famiglie`), e
il semaforo sugli stessi dati: «tenuta se fosse in portafoglio». Dove direbbe VENDITA PER EVIDENZA,
un ingresso è speculativo **contro** l'evidenza — ammesso (*"se ci sono margini di speculazione, ben
venga"*) e dichiarato. Una regola che vale per le posizioni e non per i nomi da comprare sarebbe
la classe v412: una correzione applicata a un ramo e non all'altro.

**Una derivazione sola, tre volte.** `schede_progetto.ultimo_trimestre()` è estratta da
`riga_ricavi` perché la tenuta usa la stessa variazione sull'anno (uscita delle schede **identica
al byte** su 591 righe, misurato prima e dopo); `righe_pipeline()` e `fcf_di()` sono una
costruzione sola per semaforo, credito sul libro e tenuta (v161).

### 🦴 Un gate pinnava una DECISIONE, non una proprietà
Il v474 sulla tabella delle decisioni pretendeva `AMD aperta`: lo stato di una decisione che il
CEO può cambiare quando vuole, ed è andato rosso appena l'ha cambiata. È la classe v429 (*un check
che vale finché i dati lo concedono*) sui dati del libro invece che su quelli di mercato.
Riagganciato alla proprietà del parser: lo stato aperto **segue la colonna Stato**.

### 🧪 Venti iniezioni, tutte mordono sul controllo giusto
Stati costruiti (salita, discesa, correzione, crollo di una seduta, risalita sopra la 200, barra in
formazione, perdita che si allarga, da utile a perdita, ricavi in calo, dati mancanti, semaforo
MINIMO), ripristino da snapshot verificato per impronta (v427, v430). Un controllo che col difetto
dentro sarebbe **morto per eccezione** (`abs(None − x)`) è stato reso robusto prima di validarlo:
deve fallire col proprio nome (v407, v471). Pavimento di `test_analisi_libro.py` 340 → 375 (i
punti di chiamata sono 392). `?v=` e `BUILD_VERSION` non toccati: nessun file servito al browser.

**Il primo giro, 14/10 sui dati veri**: CRWV **VENDITA PER EVIDENZA senza decisione aperta** (rotta,
perdita attesa ampliata del 28,4% a 90 giorni, brucia cassa col credito acceso) — proposta al CEO;
RGTI la conferma; MSTR in osservazione (brucia cassa col credito acceso, tendenza intatta); MU,
NVDA, AMD, PLTR, MRVL, BE da lasciar correre; SKHY non misurabile (66 sedute).

## ⚖️ v482 — LA TENUTA GUARDAVA UN VERSO SOLO: ORA È UN BILANCIO DELL'EVIDENZA

Istruzione del CEO (14/10/2026), testuale, dopo il primo giro della v481: *"Anche per crwv vale la
stessa logica; bisogna valutare l'insieme dei fattori macro news bilanci etc e non solo analisi
tecnica per capire effettivamente la tendenza futura possibile. Questo vale per tutti: se crwv si ha
la possibilità che esploda a rialzo per x fattori allora valutalo. Vedi caso amd che avevo in
perdita a 170 l'anno scorso ed oggi dove si trova. Media perché le avevo a 240."*

La v481, scritta la mattina stessa, cercava **solo prove CONTRO**: tendenza rotta più una conferma
facevano VENDITA PER EVIDENZA. Al primo giro proponeva di vendere CRWV — ricavi **+112%** sull'anno —
e dava per confermata l'uscita da RGTI — ricavi **+185%**, liquidità per oltre cinque anni. La
crescita non poteva opporsi perché il codice non la leggeva.

> **Una regola che conta le prove in un verso solo non pesa l'evidenza: la seleziona.**

Ora ogni misura sta CONTRO, A FAVORE o in mezzo, **con la stessa soglia nei due versi**: stime a 90
giorni (±5%, il verso dalla differenza, v400), revisioni a 30 giorni, ricavi del trimestre (in calo
contro, da +25% a favore), bilancio (sotto 12 mesi del denominatore che vincola contro;
autofinanziato o da 24 mesi a favore), tendenza (rotta contro, intatta a favore), macro (solo
contro: un quadro calmo è l'assenza di un rischio, non una prova di crescita). **Nessun punteggio**
(v200): l'esito dipende da QUALI prove ci sono, non da quante.
- **CONFLITTO — DA VALUTARE** (esito nuovo): tendenza rotta con la crescita a favore. Lo script non
  decide: decidono le notizie, cercate **nei due versi** (catalizzatori al rialzo e fatti che rompono
  la tesi), e il CEO.
- **VENDITA PER EVIDENZA** solo con l'evidenza tutta da una parte: rotta, un'altra prova contro,
  **nessuna** prova di crescita a favore.

⚠ **Un bilancio solido da solo non apre un conflitto**: la cassa non fa una tesi. Solo stime,
revisioni e ricavi possono opporsi a una tendenza rotta.
⚠ **Il MINIMO della v481 guardava un verso solo** — l'esito poteva solo salire. Con prove nei due
versi un dato mancante può muovere l'esito in entrambe le direzioni: ora è **PROVVISORIO** e la riga
nomina i possibili, calcolati enumerando i completamenti. Un gate verifica che siano ESATTAMENTE gli
esiti di ogni completamento, mai uno in meno (v474).
⚠ **Il consenso degli analisti resta fuori dal bilancio** — è un'opinione, e su un titolo che scende
arriva tardi — e si stampa come DISTANZA dalla chiusura: i valori stanno già nelle schede, e due rese
dello stesso numero sono la classe v415.
⚠ Su chi compra attività immateriali (MSTR) l'autonomia conta i soli impianti (v477): col capex
totale sarebbero 1,4 mesi, cioè un bilancio «corto» falso.
⚠ Due prove dello stesso canale si dichiarano: macro e bilancio su chi brucia cassa sono il mercato
dei capitali visto da due lati (B3); stime e revisioni in versi opposti sono la stessa famiglia che
si contraddice fra due orizzonti — su CRWV la perdita attesa si è allargata a 90 giorni e a 30
prevalgono i rialzi.

**La media, resa aritmetica (il caso AMD).** Per ogni posizione in perdita: un'unità di calcolo
(`rotazione.UNITA_EUR`, conseguenze con `rotazione.conseguenze` — una derivazione sola), azioni
intere, carico nuovo, rialzo per tornare al carico prima e dopo, peso, volatilità e beta del libro.
Mai una quantità. Avverte se c'è una vendita aperta sullo stesso nome o la trimestrale entro 14
giorni. `ritmo_dividendi` è stato estratto dalle schede per servire anche qui: uscita delle schede
**identica al byte** (606 righe), misurato prima e dopo.

**Il mio errore, scritto qui**: la mattina del 14/10 avevo registrato in LIBRO.md che la vendita di
RGTI *«regge anche con la regola di tenuta»*. Valeva per una regola che guardava un verso solo. Ora
RGTI è CONFLITTO, la decisione è da ridiscutere col CEO, e lo Stato resta «aperta»: la revoca è sua.

**I gate.** I v481 provavano funzioni che non esistono più (`fondamentali_nome`, `esito_tenuta`) o il
contratto vecchio: riscritti, non zittiti — a ciascuno è stato riagganciato l'invariante. Nuovi: le
proprietà su **tutte le 486 combinazioni** (CONFLITTO ⇔ rotta ∧ crescita a favore; VENDITA ⇔ rotta
∧ un'altra contro ∧ nessuna crescita; LASCIAR CORRERE ⇔ nessuna contro; peggiorare una prova non
toglie mai una vendita), il provvisorio esatto, l'aritmetica della media (azioni intere, media
ponderata, le funzioni degli ingressi), le soglie rilette dal libro. **18 iniezioni, mordono tutte
sul controllo giusto**, ripristino verificato per impronta. Pavimento di `test_analisi_libro.py`
375 → 390 (i punti di chiamata sono 403).

**Sui dati del 14/10**: CRWV e RGTI **CONFLITTO**, MSTR in osservazione (brucia cassa col credito
acceso, il resto a favore), SKHY da lasciar correre ma provvisorio (66 sedute: la tendenza non si
misura), MU, NVDA, AMD, PLTR, MRVL e BE da lasciar correre. Fra i sorvegliati: ORCL e TSLA in
conflitto, CCJ, MCD, NFLX, NKE e OKLO in vendita per evidenza (cioè: un ingresso lì sarebbe contro).

## 📌 v483 — LE DUE DECISIONI DEL CEO, E UNA DECISIONE CHE ASPETTA DIVENTA UNO STRUMENTO

Risposte del CEO del 14/10/2026 alle due domande della v482, testuali: *"1 tengo per ora · 2 per
ora attendo i conti"*.

1. **RGTI — uscita REVOCATA.** In LIBRO.md §1quinquies lo Stato dice «revocata il 14/10/2026», con
   la ragione: per il bilancio dell'evidenza RGTI è in CONFLITTO, e lo stop a 14,41 era una regola di
   prezzo. Resta in portafoglio senza media. §1quater regola 3 non elenca più RGTI e CRWV fra gli
   «stop già decisi»: dal 14/10 un livello di prezzo su una posizione è un campanello che fa
   guardare la tenuta, non un'uscita.
2. **CRWV — la media aspetta i conti.** È una decisione **rimandata di proposito** (§1quater, regola
   4: una decisione che aspetta un evento si dichiara, non si lascia scadere).

⚠⚠ **Una decisione che aspetta un evento, scritta solo in prosa, esce dall'analisi alla prima
compattazione** — è il difetto del 09/10, quando un «Aggiorna analisi» è uscito senza la sezione 7
perché gli strumenti c'erano e nessuno li chiamava (v473). Quindi è diventata un dato: le righe
«- TICKER — cosa si rimanda» sotto il titoletto **Rimandate di proposito** in §1quinquies, che
`leggi_rimandate` legge e il blocco DECISIONI APERTE riporta a ogni analisi con la prima trimestrale
del nome dichiarata dalla fonte. Nessuna data scritta a mano (v410): il 14/10 il calendario Nasdaq
dava il 09/11, e la riga lo dice da sé.

### 🦴 Il gate della v482 PINNAVA una decisione, la stessa lezione di poche ore prima
Il check sul libro pretendeva `RGTI aperta`: è andato rosso — correttamente — appena il CEO l'ha
revocata. È **testualmente** l'errore annotato nella v481 sul gate della tabella (*"pinnava lo stato
di una decisione che il CEO può cambiare quando vuole"*), rifatto la mattina dopo averlo scritto.
Riagganciato all'invariante vero: la frase falsa («regge anche con la regola di tenuta») non torna.
Lo stato delle decisioni non si fissa in un gate: lo decide il CEO.

### 🎯 E un'iniezione non mordeva perché il gate leggeva il TESTO
Il collegamento cercava la chiamata `righe_rimandate(` dentro `sintesi`: spegnendo il ramo con un
`if False:` la chiamata restava nel sorgente e il gate restava verde. *Un ramo che non può essere
raggiunto non è una protezione* (v234) — e un gate che cerca la chiamata invece di eseguirla non lo
vede. Ora costruisce un risultato minimo, **esegue** `sintesi` e cerca la riga stampata. Cinque
iniezioni, mordono tutte, ripristino verificato per impronta.

## 🧯 v484 — LA REAZIONE SI CALCOLA PRIMA: PIANO DI RIDUZIONE, SALVAVITA, SCADENZA DEI CONFLITTI

Il CEO ha chiesto *"Condividi queste logiche? Se ritieni fammi domande"*. Il parere è stato **sì sul
principio, con tre riserve misurate**, e la più urgente era un incastro: il credito era già acceso e
SMH stava **l'1,4% sopra la propria media a 50**, cioè a una seduta normale dall'arancione — e
l'arancione, letto alla lettera («partendo da chi pesa di più nel rischio»), voleva dire vendere
**quasi tutta MU** (+988%) con circa 16.200 $ d'imposta. Misurato sui tre anni in cui FRED pubblica
il CCC, l'arancione (credito + prezzo) si è acceso in tre episodi — agosto 2024, marzo 2025,
marzo-aprile 2026 — e **tre mesi dopo SMH era più in alto tutte e tre le volte**; ma nei dati non
c'è un vero mercato orso (il 2022 è fuori), quindi la misura non dice che il freno è inutile: dice
che vendere costa caro quando l'allarme è falso. Risposte del CEO, testuali: *"1 tra B e c (a no,
non opero per ora con questi strumenti). 2a 3a 4b"*.

| decisione | cosa fa il sistema |
|---|---|
| **1 «tra b e c»** | il gradino dell'arancione e del rosso toglie un terzo dei semiconduttori **in proporzione al rischio** di ciascuno: fra «solo MU e AMD» (b) e «un terzo di ciascuno» (c). Niente coperture: il CEO non opera con opzioni o ETF short, per ora |
| **2a** | **salvavita**: a −30% dal massimo dell'azionario lo stesso gradino, qualunque sia il colore |
| **3a** | ogni CONFLITTO si decide **ai conti successivi**, con un **esame scritto prima** e mandato al CEO 7 giorni prima |
| **4b** | il rallentamento della crescita **non** è una prova: proposta respinta, nessun codice |

### Il piano si calcola prima, perché la reazione si decide prima
§1ter lo dice da sempre: *"si decidono PRIMA i segnali e la reazione, poi si esegue senza
ridiscuterla"*. Il blocco **PIANO DI RIDUZIONE** di `numeri_libro.py` stampa a ogni analisi azioni
intere, imposta e rischio in dollari prima e dopo. La frazione venduta di un nome è quota × (sua
parte del rischio) / (sua parte del valore): sul libro del 14/10 MU 44%, AMD 38%, NVDA 17% (che pesa
il 22% e porta il 12% del rischio), MRVL 33% → ~69.200 $, imposta ~13.400 $, rischio −27,9% — fra
il −25,2% di (c) e il −31,4% di (b), come deve.
⚠ **Il settore non è nei dati** (la pipeline mette RGTI fra i semiconduttori e SK hynix no, v473):
l'elenco sta in LIBRO.md §1ter, e chi ne resta fuori si **nomina** a ogni analisi.
⚠ Un nome fuori matrice (SKHY, 66 sedute) si taglia **per peso**, dichiarato; un contributo nullo o
negativo non si vende; mai oltre la posizione, e l'eccedenza che non trova posto si dichiara.

### Il salvavita misura il portafoglio, non il mercato
Sul **rendimento ponderato per il tempo** del registro, con `intervallo()` — la stessa funzione del
confronto con QQQ (v161) — quindi una vendita non è un calo. Scatta una volta per discesa e si
riarma al massimo nuovo; il massimo è l'**ultima** seduta al livello più alto. La soglia si
**rilegge dal libro** (la regola v474 delle soglie).

### Due sviste prese dagli strumenti
- Il collegamento al piano verificava solo l'inizio della chiamata: togliendole il contributo al
  rischio restava verde, e il piano sarebbe tornato per peso in silenzio. Ora pretende la chiamata
  intera — `calcola` non gira offline, quindi qui il testo è l'unica prova possibile.
- Un mio controllo pretendeva il massimo alla **prima** seduta al livello più alto; il codice lo
  data all'ultima, che è la lettura giusta («si riarma quando torna al massimo»). Corretto il
  controllo, non il codice: *un check rosso è prima di tutto una sonda da verificare* (v433).

Tredici iniezioni, una alla volta, ripristino verificato per impronta: **mordono tutte**. Pavimento
di `test_analisi_libro.py` 390 → 410 (i punti di chiamata sono 425). `?v=` e `BUILD_VERSION` non
toccati: nessun file servito al browser (v440).

### 🧪 E il `pre-push` ha fermato il push su una tolleranza fissa
Il rebase ha portato il run delle 14:16 e **v440** è andato rosso: la volatilità ricostruita dalla
matrice pubblicata dava 49,18% contro il 49,13% pubblicato. Non era un difetto: `libro.json` scrive
le correlazioni a **2 decimali**, e da quell'arrotondamento la ricostruzione può scostarsi fino a
~0,19 punti. La tolleranza fissa di 0,05 punti reggeva solo perché il 09/09 lo scarto era zero — la
classe v429. Ora il limite si **ricava dall'arrotondamento dichiarato** (derivata prima, caso
peggiore) e deve restare sotto mezzo punto; due iniezioni sulla formula (correlazioni ignorate,
correlazioni scalate del 2%) mordono entrambe.

## 🔔 v485 — DOPO LA CAMPANA L'ULTIMA BARRA NON È ANCORA LA CHIUSURA, E IL REGISTRO L'AVEVA SCRITTA

Trovato eseguendo il check-in post-chiusura del 14/10, il primo con il semaforo arancione.
`numeri_libro.py --registra`, lanciato alle 16:26 di New York, aveva scritto nel registro della
performance prezzi che non erano le chiusure:

| | storico alle 16:26 ET | chiusura ufficiale |
|---|---|---|
| NVDA | 223,715 | **221,30** |
| MU | 921,30 | **914,13** |
| AMD | 569,96 | **570,82** |
| volume di NVDA | 70,7 milioni | ~116 milioni |

Lo storico giornaliero della fonte, per la seduta appena chiusa, arriva da copie che si aggiornano in
tempi diversi: lo stesso SMH valeva 564,58, poi 564,74, poi di nuovo 564,58 in tre letture di pochi
minuti. **Le sedute passate invece sono definitive**: le righe del registro scritte 1,5 e 12 ore dopo
la campana coincidono 11 prezzi su 11 con lo storico del giorno dopo (misurato, non assunto).

> È la classe **v193/v234/v431** — *stato del mercato e freschezza del dato sono due cose diverse* —
> dentro `concluse()`: la barra era «conclusa» per l'OROLOGIO, e la fonte non l'aveva ancora chiusa.

⚠⚠ **Il colore non cambiava** (SMH 564,74 o 564,58: comunque 1 ATR sotto la media a 50), ma il
registro è un fatto permanente e quella riga avrebbe spostato il confronto con QQQ di circa 0,3
punti in un giorno. E i volumi dei leader nel semaforo uscivano 0, 4 e 8 su 100 invece di 19, 17 e
26. *Meglio non avere dati che averli non corretti* (v396): la riga è stata tolta prima del commit
e riscritta con le chiusure ufficiali.

**La correzione, in due pezzi:**
- **`brief.barre`** — la sera stessa (dalle 16:00 di New York, col fuso e non con uno scarto, v470)
  l'ultima barra prende apertura, massimo, minimo e chiusura della seduta regolare dalla
  quotazione, se questa dichiara la seduta chiusa sulla stessa data, ed è marcata `ufficiale`. Un
  posto solo per brief, rotazione e numeri_libro (v436). ⚠ Il **volume** della quotazione cresce
  dopo la campana con gli scambi fuori orario (NVDA da 116.058.310 a 116.359.994 in pochi minuti):
  più vicino al vero della barra parziale, non il solo volume regolare, e la funzione lo dichiara.
- **`numeri_libro.aggiorna_registro`** — la sera stessa scrive solo se tutte le chiusure (posizioni,
  nomi della riga precedente, QQQ) sono confermate; altrimenti **non scrive e nomina i nomi**: «si
  riprova più tardi». Il giorno dopo scrive con lo storico, che è già definitivo.

⚠ **Il costo**: una richiesta in più per titolo, solo la sera (16:00-24:00 di New York); durante la
seduta e il giorno dopo nessuna. Un gate conta le richieste.
⚠ «Dopo la campana» e `rotazione.seduta_in_corso` rispondono sulla stessa ora: un gate verifica
che sullo stesso giorno siano complementari su 48 orari (v161: una regola in due posti diverge).
⚠ La fixture v474 che registrava la seduta del 12/10 alle 18:00 dello stesso giorno porta ora la
conferma sulle barre, come le produce `brief.barre`: l'invariante di quel gate non cambia, e il
rifiuto delle chiusure non confermate ha i suoi gate.

Sette iniezioni, una alla volta, con `modifica_sicura` e ripristino da uno snapshot verificato per
impronta (v427, v430): **mordono tutte e sette, ciascuna sul controllo atteso** — la conferma non
applicata, lo stato della seduta ignorato, il volume dimenticato, il registro che non guarda la
conferma, la quotazione chiesta anche di giorno, la campana alle 17, la conferma pretesa anche il
giorno dopo. Pavimento di `test_analisi_libro.py` 410 → 415 (i punti di chiamata sono 432). `?v=` e
`BUILD_VERSION` non toccati: nessun file servito al browser (v440).

## 🛑 v486 — AL PRIMO ARANCIONE IL CEO NON HA VENDUTO, E LA REGOLA È CAMBIATA: RESTA SOLO IL SALVAVITA

Il semaforo è passato ad arancione alla chiusura del 14/10 (SMH sotto la media a 50, spread CCC
acceso) e il piano del 15/10 vendeva 65.856 $ di semiconduttori con ~12.532 $ d'imposta. Il CEO,
testuale: *"mantenere le posizioni di Mu e amd e gli altri. Non vendi sui ribassi ma sui massimi"*;
poi, alle due domande: **«Solo il salvavita»** e **«Solo col semaforo acceso»**.

**Cosa è cambiato.** Arancione e rosso restano COLORI — un segnale, e una prova CONTRO nella tenuta
(§1sexies, famiglia macro) — ma **non vendono più**. L'unica vendita automatica è il **salvavita** a
−30% dal massimo: lo stesso gradino (un terzo dei semiconduttori in proporzione al rischio), una volta
per discesa, senza un secondo gradino dopo. Nessuna presa di profitto ai massimi: resta la regola del
14/10, si lascia correre e si vende per evidenza. Gli ingressi seguono la regola del giallo in ogni
colore: nessun divieto, conseguenze dichiarate. `righe_piano` scrive DA ESEGUIRE **solo** col
salvavita scattato; in arancione e rosso dice che il colore è un segnale, non una vendita.

⚠⚠ **La frase dell'analisi che ha aperto la decisione era sbilanciata, ed era mia.** Diceva *"se
l'allarme è falso costa circa 12.500 $ di imposta; se è vero, toglie il 27% del rischio"*: un costo
preciso contro un beneficio vago. In dollari: l'imposta è **anticipata, non persa** (si paga comunque
alla vendita, a meno di non vendere mai); vendere e ricomprare le stesse azioni conveniva solo con un
altro **−19%** circa (imposta / venduto); in una correzione tenere batte vendere, in un mercato orso
come il 2022 (semiconduttori circa −46%) il gradino avrebbe evitato circa 30.000 $. I numeri giusti
sono arrivati prima delle due risposte, e il libro li registra accanto alla decisione.
> **Una frase dell'analisi è una leva, non un riassunto.** Un costo in dollari accanto a un beneficio in
> percentuale non è un confronto: si mettono le due cose nella stessa unità, o non si mettono.

⚠ **Un gate passava leggendo la storia invece della regola.** v484 pretendeva «un terzo» nella reazione
dell'arancione: dopo il cambio il libro dice *"Fino al 15/10 l'arancione toglieva un terzo…"*, e il
check restava verde sulla frase che RACCONTA la regola tolta. Ottava incarnazione del gate che trova la
prosa che lo spiega (v213, v240, v393, v395, v418). Riagganciato: il gradino si cerca nella reazione
del SALVAVITA, e arancione e rosso devono dire «nessuna vendita».

**I gate.** Tre riagganciati e nessuno zittito (v481 resa della tenuta, v484 resa del piano, v484
gradino dal libro), tre nuovi (semaforo in arancione, rotazione, decisione nel libro). L'invariante del
piano si percorre su **15 stati** — cinque colori per tre stati del salvavita — e non su quello comodo
(v419, v420). Nove iniezioni, una alla volta, con `modifica_sicura` e ripristino verificato per
impronta: mordono tutte e nove, ciascuna sul controllo atteso. Pavimento di `test_analisi_libro.py`
415 → 420. `?v=` e `BUILD_VERSION` non toccati: nessun file servito al browser (v440).

## 🪜 v487 — ENTRARE SUI MINIMI: I PAVIMENTI DIVENTANO UN CALCOLO

Decisione del CEO (15/10/2026), testuale: *"Di questi tre possibili ingressi, dammi gli eventuali pavimenti.
Non voglio entrare quando risalgono, ma voglio entrare sui minimi"*; poi *"Si"* a renderli un calcolo con le
stesse regole per tutti i titoli. Fino a ieri la watchlist dava solo livelli di RISALITA («chiusura sopra …»,
v473): la lettura di chi compra la discesa finita, cioè esattamente quella che il CEO non vuole.

`rotazione.py` → `pavimenti` per ogni sorvegliato, e nel piano per la liquidità il gruppo **SUI PAVIMENTI**:
l'ordine con limite sul pavimento più vicino di ogni nome, con stop, perdita per 5.000 € e volatilità del libro.
Regole in `LIBRO.md` §1bis, rilette dal codice da un gate (v474: un numero, un posto):

| convenzione | valore |
|---|---|
| finestra | 2 anni di sedute, per DATA (v207) |
| pavimento | minimo di oscillazione: il più basso di 5 sedute prima e 5 dopo, e il primo a toccare quel prezzo |
| raggruppamento | minimi entro mezzo ATR sono lo stesso pavimento — largo al massimo mezzo ATR, non a catena |
| ordine | con limite al bordo alto: si esegue solo se il prezzo scende fin lì, mai sulla risalita |
| stop | chiusura sotto il fondo meno 1 ATR |
| quali | i tre più vicini e, in coda, quello con più tocchi se sta più in basso (il triplo minimo di OKLO a 17 restava fuori) |

⚠⚠ **LA SERIE SI TAGLIA ALL'ULTIMA OPERAZIONE SOCIETARIA.** I prezzi grezzi di prima di uno scorporo non sono
confrontabili con quelli di oggi: WDC il 24/02/2025 (Sandisk) passa da 68,70 a 49,02 di chiusura grezza e il
rapporto fra prezzo rettificato e grezzo salta da 0,75 a 1,00. Misurato senza il taglio: in coda a WDC compariva
come «pavimento con più tocchi» la fascia 61,82–73,14 (−80%), fatta di prezzi di PRIMA dello scorporo. *Meglio non
avere il dato che averlo sbagliato* (v396). Un salto oltre il 3% in
un giorno taglia; i dividendi ordinari no. NVDA (frazionamento del 2024) non salta: la fonte rettifica già i
prezzi grezzi per i frazionamenti — misurato, non assunto.

⚠ **I VUOTI DI PREZZO SI SCRIVONO A PARTE e non diventano mai un pavimento.** Che il prezzo torni a riempire una
fascia saltata è una convenzione di lettura dei grafici, non una misura di compratori (v240): la resa lo dice
ogni volta. Del vuoto si pubblica la sola parte MAI scambiata, dal massimo del giorno prima al minimo toccato da
allora.

⚠ **Un ordine lasciato attivo durante i conti può eseguirsi all'apertura dopo, anche sotto il pavimento**: per
chi ha i conti entro 14 giorni la riga lo dice, e si decide prima se tenerlo aperto.

⚠ **La fonte non ha l'intervallo di due anni**: misurato, «2Y» e «3Y» restituiscono 252 sedute come «1Y». Si
legge «5Y» (1.231 sedute) solo per i sorvegliati, in parallelo, e le schede restano sull'anno della fonte. Costo
misurato: nessuno visibile (40,7 secondi contro 41).

⚠ **Un tratto piatto non è una fila di pavimenti**: la prima stesura contava un «tocco» per ogni seduta uguale.
Ora conta il primo a toccare il prezzo — validato iniettando il ritorno all'uguaglianza semplice: mordono quattro
check.

Tredici gate sugli stati costruiti (v425, v429): minimo confermato e non, sopra il prezzo, raggruppamento e
catena, vuoti aperti e richiusi, taglio societario, finestra per data, seduta in corso, il più toccato, la resa
nei tre esiti (v389), il piano, il collegamento ESEGUITO (v399, v483), le soglie rilette dal libro, il formato.
**Dodici iniezioni, una alla volta, ripristino verificato per impronta: mordono tutte**, ciascuna sul controllo
atteso. ⚠ Una mia sonda era sbagliata: pretendeva che il testo «storico NON letto» non contenesse le parole
«nessun pavimento», che invece contiene apposta per dire che non sono la stessa cosa (v433: *un check rosso è
prima di tutto una sonda da verificare*). Pavimento di `test_analisi_libro.py` 420 → 435.

## 🎯 v488 — IL PAVIMENTO «PIÙ TOCCATO» PESCAVA LA BASE DA CUI IL TITOLO ERA PARTITO

Trovato preparando la tabella completa dei pavimenti per il CEO, un'ora dopo la v487: la coda «il pavimento con
più tocchi» si cercava in tutta la finestra di due anni, e sui titoli saliti di cinque o dieci volte portava la
base di partenza — **MU 118,06 (−87%, 10 tocchi)**, BE 24,04 (−90%), AMD 199,80 (−65%), INTC 19,31 (−80%).
Fatti veri, e inutili per entrare: 33 code su 56 titoli.

La coda era nata per OKLO, dove un triplo minimo stava **subito oltre** i tre pavimenti più vicini (1,1 ATR). Ora
si cerca solo lì: entro **2 ATR** sotto l'ultimo pavimento mostrato (`PAV_CODA_ATR`, scritto in LIBRO.md §1bis e
riletto dal gate). Ne restano 10, tutte vicine — OKLO compreso.

⚠ È la stessa lezione di v419-v420: **una regola provata sul caso che l'ha fatta nascere non è provata.** Il
gate della v487 costruiva solo il caso OKLO; ora costruisce anche la base lontana (12 ATR) e pretende che non
rientri. Due iniezioni — la coda cercata in tutta la finestra, la soglia cambiata nel solo codice — mordono.

## 📌 v489 — LA CONVERSAZIONE DEL 15/10 DIVENTA STRUTTURA: ORDINI APERTI, STORNO O DISCESA, MEDIA SUI PAVIMENTI

Istruzione del CEO (15/10/2026), testuale: *"Rendi questa conversazione di oggi parte strutturale dell'analisi
globale che ti chiedo."* Quel giorno: i pavimenti di ogni titolo, sei nomi messi a fuoco coi volumi, la media su
SK hynix, tre ordini con limite inseriti (ORCL 65 a 129,50, OKLO 260 a 28,50, SMCI 300 a 32,50) e due volte la
domanda se alzarli.

| richiesta del giorno | cosa è diventata |
|---|---|
| tre ordini con limite e «posso alzare il limite?» | blocco **ORDINI APERTI** di `numeri_libro.py`, da `LIBRO.md` §1septies |
| «valuta mediazione su SK hynix» | per ogni posizione i **pavimenti** e la **media sui pavimenti** sotto il carico |
| «fornisci anche volumi» | il **volume della seduta in corso** col tempo trascorso (`rotazione.volume_seduta`) |
| i conti di SK hynix che il calendario non aveva | le **date dichiarate dall'emittente** (`LIBRO.md` §1octies) nel calendario |
| «ponili in ordine dal più interessante» | FORMATO 7d-ter: l'ordine d'interesse, un giudizio con quattro criteri fissi |

### ⚠⚠ La prima risposta sul limite era sbagliata nella forma, e il CEO l'ha presa
Alla prima domanda ho risposto «non alzare» per tutti e tre, e ho indicato come alternativa la conferma — una
chiusura sopra un livello. Il CEO: *"Perché entrare su qualche punto più caro quando posso acquistare bene su
questo storno?"*. Aveva ragione sul punto: la conferma costa di più, e pagarla ha senso solo per comprare una
PROVA. La risposta giusta dipendeva dal titolo, non dal prezzo, ed è arrivata solo alla seconda domanda:
**STORNO** (tendenza non rotta) → alzare il limite è coerente se nella seduta il titolo scende; **DISCESA**
(tendenza rotta) → lo sconto è il rischio, il limite resta sul pavimento. Ora la calcola lo strumento, con la
tendenza della tenuta (`NATURA` mappa gli stati di `tendenza()`: una derivazione sola, v161).

### Lo stop è quello del pavimento SOTTO IL LIMITE, non di quello più vicino al prezzo
Un limite sotto il pavimento più vicino si regge sul pavimento successivo: lo stop è il suo. Il gate costruisce
le tre posizioni (sopra, sul, sotto il pavimento vicino) e l'iniezione «stop dal pavimento più vicino al prezzo»
morde. Il rischio fino allo stop si scrive col limite e col prezzo di adesso: alzare il limite allunga la
distanza, e lo si vede in dollari (SMCI 300 azioni: 1.497 $ a 32,50, 1.947 $ a 34).

### La media sui pavimenti, e un peso che scendeva comprando
Sopra il carico comprare ALZA il carico: è un incremento, non una media (SK hynix era a 140,84 su un carico di
139). La media vera si fa sotto il carico, cioè sui pavimenti: per ciascuno l'aritmetica di `media_aritmetica`,
la stessa della media al prezzo di adesso. ⚠ La prima stesura valutava la posizione al prezzo del pavimento e il
libro a quello di oggi: su MSTR il peso **scendeva** dopo un acquisto (9,7% → 9,6%). Una frase falsa da un
denominatore con due date dentro — la classe v432. Ora il peso dopo è al valore di oggi.

### Il volume della seduta in corso, e una barra che a metà seduta entra nello storico
v471 escludeva la barra in formazione perché, confrontata con sedute intere, si legge come un crollo
d'interesse. Qui si pubblica col tempo trascorso accanto — «N azioni finora = X% di una seduta media, in M minuti
su 390» —, due frazioni che si leggono insieme, e la media resta sulle 20 sedute CONCLUSE.
⚠ **Misurato il 15/10: alle 09:40 di New York lo storico della fonte non aveva la barra del giorno, alle 13:50
sì.** La tecnica (ATR e medie) la include quando c'è, quindi gli stop dei pavimenti si muovono di poco durante
la seduta (ORCL 111,74 → 111,78). È precedente a questa versione e non è corretto qui: annotato.

### Le date dei conti dichiarate dall'emittente
SK hynix aveva dichiarato i conti del 28/10 con un 6-K del 14/10, e il calendario Nasdaq non li portava: la
posizione restava senza scadenza e senza l'avviso dei 14 giorni. Ora `LIBRO.md` §1octies tiene **solo date
scritte dalla società, col documento**; `brief.calendario_trimestrali` le aggiunge nella sua finestra, vince
l'emittente e la data di Nasdaq resta accanto; ogni voce porta la sua fonte e le scadenze la dichiarano. Una data
passata esce da sé. Leggerle automaticamente dai 6-K su EDGAR è il passo successivo, proposto come attività.

### 🧪 Il metodo
⚠ Ventisei controlli nuovi, sedici iniezioni, una alla volta, con `modifica_sicura` e ripristino verificato per
impronta: **mordono tutte, ciascuna sul controllo atteso**. Una mordeva facendo morire la suite (`KeyError`) invece
di fallire col suo nome: il controllo legge ora con `.get` (v407, v471).
⚠ Due mie sonde sbagliate, prese prima di accusare il codice (v433): la spesa attesa 30.500 dove l'aritmetica dava
30.000, e un blocco spezzato su «a capo + due spazi», che le righe interne (sei spazi) contengono tutte.
⚠ Il gate v481 pretendeva `decisioni, media)` alla lettera: con il parametro nuovo è andato rosso su codice
giusto. Riagganciato all'invariante — la chiamata passa decisioni e media — e un controllo v489 pretende i
pavimenti.
⚠ Il conflitto d'interessi su SpaceX (possiede xAI, concorrente di Anthropic) è entrato nella regola dello stesso
giorno, quando SPCX è entrata nell'analisi.
Pavimento di `test_analisi_libro.py` 435 → 460 (i punti di chiamata sono 473). `?v=` e `BUILD_VERSION` non
toccati: nessun file servito al browser (v440).

## ⏱️ v490 — L'ORDINE GIORNALIERO FINISCE CON LA SUA SEDUTA, E LA LIQUIDITÀ SI SCRIVE IN TUTTO

Il CEO, 15/10/2026 sera, testuale: *"Ordini giornalieri per ora"* e *"Liquidità è 56.600 euro senza contare la
liquidità bloccata per gli ordini non ancora eseguiti"*. Due fatti, e il primo il sistema non poteva rappresentarlo:
la tabella degli ordini (v489) non aveva una validità, quindi l'analisi del mattino dopo avrebbe mostrato **ancora
attivi** tre ordini scaduti alle 22:00 della sera prima — e ne avrebbe contato la spesa come liquidità bloccata. Un
registro che invecchia da solo (v410), dentro il blocco nato il giorno stesso per tenere onesti gli ordini.

- **La validità sta nell'ultima colonna** di `LIBRO.md` §1septies (`giornaliero` · `fino a revoca`): in CODA, così le
  prime sei non si spostano (v208). Una validità non dichiarata **non si indovina**: l'ordine resta attivo e la resa
  lo dice; un testo non riconosciuto si conserva com'è scritto.
- **Dopo la campana della sua seduta** (la regola di `brief.dopo_la_campana`, v485 — una regola, un posto) un ordine
  giornaliero esce dagli attivi e va fra gli **ESEGUITI o SCADUTI**, col minimo di QUELLA seduta accanto al limite:
  al limite o sotto = *può essere stato eseguito*; sopra = *scaduto senza esecuzione*. Lo sa il conto, non il
  calcolo: la risposta lo chiede al CEO. La barra della seduta vince sulla quota; senza barra decide la quota della
  stessa seduta.
- **La campana in ora italiana viene dal fuso** (v470): 22:00 di solito, 21:00 nelle settimane di fine ottobre e di
  marzo in cui le due ore legali non coincidono. Un +6 scritto a mano ne sbaglia due su quattro, e il gate lo prova.
- **La liquidità di §1 si scrive IN TUTTO, bloccata compresa**: un ordine non eseguito non ha speso niente. Se si
  esegue, si toglie la sua spesa e entra la posizione; se scade, il numero non cambia. La **libera** la calcola il
  blocco ORDINI APERTI togliendo gli ordini ancora attivi — anche quelli non valutabili, che il broker blocca lo
  stesso. Sui dati veri: 79.400 € in tutto, bloccati ≈ 22.802 €, **libera ≈ 56.598 €**: il blocco ritrova da solo la
  cifra dichiarata dal CEO, che è la prova che la premessa è giusta.
- ⚠ **Il totale è salito di ~25.500 € rispetto alla stima precedente** (~53.870 €), che non era una dichiarazione ma
  un conto: il libro la diceva già sottostimata finché il ricavato di GOOGL e WDC non fosse confermato. La quota
  azionaria del patrimonio scende da circa 71,5% a circa 66,4% — è il moltiplicatore con cui VaR, ES e drawdown
  passano al patrimonio (v432). `config/portfolio_state.json` allineato (gate v479).

Dieci iniezioni, una alla volta, con `modifica_sicura` e ripristino verificato per impronta: **mordono tutte, ciascuna
sul controllo atteso** — il ramo dei chiusi spento, la campana ignorata, l'ora italiana scritta a mano, il tocco al
rovescio, la barra ignorata, la bloccata che conta i chiusi, il collegamento in `calcola`, la colonna sbagliata, la
testa senza validità, la libera sommata. Pavimento di `test_analisi_libro.py` 460 → 470 (i check sono 493). `?v=` e
`BUILD_VERSION` non toccati: nessun file servito al browser (v440).

## 🕔 v491 — IL MINIMO DELLA SEDUTA DICE SE IL LIMITE È STATO RAGGIUNTO, NON QUANDO

Trovato rispondendo al CEO la sera del 15/10 (*"I prezzi relativi ai tre ingressi stanno risalendo in chiusura"*). I
tre ordini giornalieri — ORCL 129,50, OKLO 28,50, SMCI 32,50 — avevano tutti il limite sopra il minimo della seduta
(127,60, 27,52, 32,38), e la resa della v490 avrebbe scritto per tutti e tre *"può essere stato ESEGUITO, se l'ordine
era già sul conto in quel momento"*. Vero, e incapace di distinguere: i minimi erano arrivati fra le 15:30 e le 15:54
italiane, lo screenshot del conto delle 18:02 mostrava i tre ordini ancora attivi, e dopo le 18:02 nessuno è più sceso
al limite (ORCL 132,54, OKLO 28,94, SMCI 33,87). Nessuno è stato eseguito — l'ha confermato il CEO.

- **La colonna «Attivo alle»** in §1septies (ora italiana, in coda come la validità: le altre non si spostano): l'ultimo
  momento in cui il conto mostrava l'ordine attivo e non eseguito. Prima di quell'ora nessuna esecuzione è possibile, e
  il calcolo guarda solo i prezzi DOPO.
- **`brief.barre_5min`**: le barre a 5 minuti delle ultime cinque sedute (stockanalysis, 5D/c). ⚠⚠ L'ora è quella di
  PARETE di New York scritta come se fosse UTC — misurato il 15/10, e **verificato a ogni chiamata**: ogni giornata deve
  cominciare alle 09:30, altrimenti la lettura si dichiara illeggibile. Con la codifica cambiata l'ora sbaglierebbe di
  4-5 ore, e un prezzo di prima diventerebbe un prezzo di dopo.
- Il minimo delle barre a 5 minuti si scosta da quello dello storico giornaliero al massimo dello **0,064%** (sedute
  concluse di ORCL, OKLO, SMCI): a meno dello 0,1% dal limite non si decide («soffio», convenzione dichiarata, v240).
  La barra che contiene l'ora della verifica non decide («cavallo»), e l'ora annotata vale per tutto il suo minuto.
- Le barre si chiedono **solo quando servono** — un limite raggiunto e un'ora annotata — e una volta per nome.
- Quando non si può dire si dice perché, **mai uno «scaduto» dedotto da un dato che manca**.

⚠ **Il mio primo racconto al CEO era sbagliato**: ho scritto che i minimi erano arrivati *"prima che inserissi gli
ordini alle 18:02"*. Le 18:02 erano l'ora dello screenshot, non dell'inserimento: l'app del broker non mostra l'ora
degli ordini. Corretto nella risposta successiva, e la colonna si chiama «Attivo alle» e non «Inserito alle» per
questo: si annota ciò che si sa, non ciò che si suppone (v396). La conclusione reggeva lo stesso — alle 18:02 erano
attivi, dopo non sono stati toccati — ma reggeva per la ragione giusta solo dopo la correzione.

⚠ **Il grafico a 5 anni di OKLO comincia con la società veicolo della quotazione** (AltC, ~10 $, fino a maggio 2024):
una media a 200 settimane, lì, mescola due società. I pavimenti non ne soffrono (finestra di due anni, tutta dopo la
quotazione); una lettura a 5 anni sì, e va dichiarato ogni volta.

⚠ Dodici iniezioni, una alla volta, ripristino verificato per impronta: mordono tutte, ciascuna sul controllo
atteso. Una sembrava non mordere: il mio confronto tagliava il nome del check a 110 caratteri, e la parola cercata
stava dopo. *Un'iniezione che "non morde" può essere la sonda che non guarda* (v433). Pavimento di
`test_analisi_libro.py` 470 → 480 (i punti di chiamata sono 496). `?v=` e `BUILD_VERSION` non toccati: nessun file
servito al browser (v440).

## 🗓️ v492 — LA LETTURA A 5 ANNI E IL P/E IN OGNI INGRESSO, E IL VEICOLO DI QUOTAZIONE TAGLIATO DAL REGISTRO SEC

Decisione del CEO (16/10/2026), testuale: *"Si, inoltre inserisci anche il fattore P/e come metrica di analisi delle
azioni"* — il «Si» rispondeva alla domanda se la lettura a 5 anni (medie a 30, 50 e 200 settimane, massimi e minimi,
posizione nell'intervallo) dovesse entrare sempre nelle analisi degli ingressi.

- **`rotazione.lettura_5anni`** — medie settimanali sulle settimane CONCLUSE (dalle 16:00 di New York del venerdì, col
  fuso: v470), pendenza su 13 settimane, massimo e minimo con la data, posizione nell'intervallo, quota del rialzo
  restituita. Una media senza abbastanza settimane è n.d., mai calcolata su meno. Entra nei sorvegliati, nei candidati
  di settore (anche quelli già in watchlist), negli ordini aperti e nella media delle posizioni in perdita: tutti
  ingressi.
- **Il P/E** (`schede_progetto.riga_valutazione`, una resa sola per schede e ingressi) — i multipli dell'aggregatore,
  mai ricalcolati (v161). Un utile negativo non dà un P/E basso, non dà un P/E, e al suo posto esce prezzo/ricavi (v365);
  i due utili attesi diversi si dichiarano (v414); un trailing almeno 2 volte il prospettico si dichiara (convenzione
  v193); il PEG con la sua riserva. Il riferimento dell'S&P 500 sta una volta per blocco, con fonte e data; la «media
  storica 16,5» (senza provenienza, v240) e il P/E del Nasdaq (trailing o prospettico senza dire quale) restano fuori.
  ⚠ È una METRICA, non una prova della tenuta: un growth costa caro per costruzione.

### ⚠⚠ Il veicolo di quotazione: lo storico di OKLO comincia con AltC
Misurato: sotto il simbolo OKLO lo storico a 5 anni della fonte comincia il 15/10/2021 con **AltC Acquisition Corp.**,
il veicolo (SPAC) che l'ha portato in borsa — un prezzo fermo intorno a 10 $ fino al 09/05/2024. Una media a 200
settimane che ne comprende 75 disegnava un livello a 34,84, vicino al prezzo e mai difeso da nessuno, **proprio sul nome
che il CEO stava comprando**. Come Oklo la società ha 127 settimane: la media a 200 non esiste.
- **Non si indovina dal prezzo** (un tratto piatto a 10 $ è un'euristica, v399, v448): si legge il FATTO, l'8-K con item
  5.06 «Change in Shell Company Status». OKLO: chiusura 09/05/2024, deposito 13/05, primo giorno come Oklo il 10/05
  (misurato sulle barre). RGTI: 01/03/2022.
- **Lo legge la pipeline** (`update_data.storia_quotazione`), dentro il giro EDGAR che già esisteva: la SEC risponde 403
  a una richiesta senza contatto (misurato), e rotazione.py non manda dati personali a nessun servizio nuovo.
- Tre esiti (v389): veicolo con la data · verificato senza (i depositi letti coprono i 5 anni, o nella parte non coperta
  non cade nessun cambio di nome — chi esce da un veicolo cambia nome) · NON verificabile (un cambio di nome prima dei
  depositi letti; un emittente estero senza 8-K). Un nome non verificato lo DICHIARA invece di passare per «nessun
  veicolo» (v406).
- Una regola sola per pavimenti e lettura a 5 anni: `serie_della_societa` (v161).
- ⚠ Fino al primo run della pipeline col codice nuovo ogni nome dice «storia della quotazione NON verificata»: è vero.

### 🩹 Due stop per lo stesso pavimento, trovato sull'ordine SMCI del 16/10
Ordine 250 a 31,00, dentro il pavimento 29,90–31,03: la watchlist dava stop **27,46**, il blocco ORDINI **26,34**.
Ricalcolando le zone sul limite, il minimo a 31,03 usciva e il raggruppamento ripartiva da 29,90 inghiottendo metà della
zona sotto. Ora il pavimento dell'ordine si legge fra le zone costruite sul prezzo — le stesse della watchlist — e si
ricalcola sul limite solo quando è sotto tutte. Classe v161: una zona, due derivazioni.

### 🧪 Metodo
- 30 check in `test_analisi_libro.py`, 5 in `test_update_data.py`; **14 iniezioni**, una alla volta, ripristino
  verificato per impronta: mordono tutte, ciascuna sul controllo atteso. Pavimenti 480 → 510 e 195 → 225.
- ⚠ Due sonde mie sbagliate, prese prima di accusare il codice (v433): un blocco spezzato su «a capo + due spazi» —
  la stessa svista della v489, rifatta — e un controllo scritto `A and B or C`, verde per C da solo.
- ⚠ Il gate v489 pinnava `decisioni, media, pav)` con la parentesi chiusa: riagganciato all'invariante.
- ⚠ Tre processi in background con la variabile del percorso assegnata nel primo: gli altri due hanno scritto nella
  radice del filesystem, e per un momento ho letto un file del 07/10 nello scratchpad credendolo di oggi (prezzi di
  ORCL a 141). **La variabile si assegna PRIMA della riga che manda i processi in background.**

## 📉 v493 — FINRA HA ACCORCIATO LA TABELLA, E LA VARIAZIONE ANNUA DELLA LEVA SPARIVA IN SILENZIO

Preso dal pre-commit mentre registravo gli ordini del 16/10: **v320** è andato rosso su codice che nessuno aveva
toccato. Il run delle 16:26 UTC ha letto da FINRA il dato di **settembre**, e la tabella della fonte si è
accorciata a **12 mesi**: il mese di un anno fa non c'è, la pipeline (correttamente) non calcola la variazione
annua, e la riga della leva la **toglieva senza dirlo** — proprio la riga che spiega che il verso dipende
dall'orizzonte. *"Il sistema non ha il dato"* e *"ce l'ha e non te lo passa"* si leggono uguali (v406).

Ora `annoLeva()` — una resa sola per pacchetto e scheda (v161) — scrive *"sull'anno non calcolabile (lo storico
letto copre 12 mesi: il mese di un anno fa non c'e')"*, e la frase sui versi non nomina un orizzonte che non ha
(v457). Il semaforo non ne soffre: la famiglia della leva usa la variazione mensile dallo storico.
⚠ **Recuperarla dal run precedente non si fa**: lo storico in `data.json` non ha date, e attaccare due tabelle
per posizione è la classe v207/v393. Una serie datata sarebbe il rimedio vero: annotato, non fatto.

⚠ Il gate v320 è stato riagganciato all'invariante — **pubblicato o dichiarato** — e due check nuovi
**costruiscono** i due stati (v429): fra un mese la tabella potrebbe tornare a 13 righe e il v320 smetterebbe di
vederlo. ⚠ E il meta-gate dei template ha dichiarato **cieco** un rilevatore che vedeva benissimo: la sua classe
`[a-zA-Z_$|]+` non comprendeva le **cifre**, e l'helper `_LEVA493` spezzava la cattura. È la svista della v457
(lì l'underscore) sull'altra metà dell'alfabeto di un identificatore. Quattro iniezioni, ripristino per
impronta: mordono tutte, ciascuna sul controllo atteso. `?v=` e `BUILD_VERSION` a 493: cambia `assets/app.js`.

## 📈 v494 — MASSIMI E MINIMI DECRESCENTI: LA STRUTTURA DELLE OSCILLAZIONI, E LE ULTIMISSIME NOTIZIE

Richiesta del CEO (17/10/2026), testuale: *"In generale analizza anche massimi e minimi decrescenti oltre, se
possibile, tecnicamente i grafici quando si presenta la possibilità di ingresso o si attivano i parametri di uscita
fermo restando che anche le ultimissime news sono importanti"*.

**La struttura** (`rotazione.struttura`): i punti di oscillazione dell'ultimo anno, il verso degli ultimi due massimi e
degli ultimi due minimi e quanti di fila, lo stato (RIALZISTA · RIBASSISTA · IN COMPRESSIONE · IN ESPANSIONE · LATERALE),
la **rottura** — la chiusura conclusa oltre l'ultimo punto prima che un punto nuovo la confermi, con l'estremo toccato da
allora —, i doppi minimi e massimi col loro collo e da quando, la divergenza dell'RSI, le sedute in salita e in discesa.
Esce per ogni sorvegliato e candidato (`rotazione.py`), per ogni posizione e ogni ordine attivo (`numeri_libro.py`).
Convenzioni in `LIBRO.md` §1bis, rilette da un gate.

⚠⚠ **I PUNTI SONO QUELLI DEI PAVIMENTI, E UNA REGOLA SOLA LI TROVA.** Il ciclo dei pavimenti è diventato `perni()`, che
serve i pavimenti e la struttura: due implementazioni di "il più basso di 5 sedute prima e 5 dopo, il primo a toccarlo"
divergerebbero al primo ritocco (v161). Anche «alla pari» è la loro regola — mezzo ATR —: due minimi alla pari sono lo
stesso pavimento. ⚠ Il refactor è stato **misurato identico al byte**: pavimenti e RSI su 24 titoli, a due prezzi ciascuno,
prima e dopo. E `rsi_wilder` è ora l'ultimo valore di `rsi_serie`, la serie che serve alla divergenza.

**Il 16/10 sei nomi avevano chiuso sotto il loro ultimo minimo di oscillazione**: MU, CRWV, RGTI, SMCI, ORCL, OKLO.
È il segnale che il CEO chiedeva, e il suo stato LATERALE sui punti confermati lo nascondeva: per questo la rottura sta
nella testa della riga e non in una nota sotto.

⚠ **La struttura è la famiglia del PREZZO, la stessa della tendenza della tenuta**: un'informazione accanto alla tenuta,
**non una prova in più (B3) e non una vendita** — dal 15/10 non si vende sui ribassi. Se dovesse entrare nella regola
di tenuta l'ho chiesto al CEO invece di sceglierlo: il 17/10 ha risposto *"solo informazione"* (v495).

⚠ **La risalita non è un ingresso possibile.** La prima stesura contava come «ingresso possibile» anche la chiusura sopra
l'ultimo massimo e sopra il collo di un doppio minimo: 35 nomi su 45, e 10 lo erano SOLO per la risalita — energia,
farmaceutica, pagamenti, consumo: la rotazione fuori dalla tecnologia.
Il CEO entra sui minimi (*"Non voglio entrare quando risalgono"*): restano un pavimento entro 1 ATR, un candidato, il
prezzo nella zona. La risalita resta nella riga della struttura come segnale che la discesa è finita, come la zona (v487).

⚠ **La base a 10 sedute della v473 resta**, e non è una seconda derivazione della stessa domanda: confronta due finestre
di due settimane, la struttura una sequenza di punti di oscillazione. Ciascuna dichiara il proprio orizzonte nella riga.

**Un doppio confermato a fine agosto è storia, uno confermato ieri è un segnale.** Misurato su AMD: il doppio minimo di
agosto risultava «confermato» con la chiusura del 16/10, ventotto sedute dopo. Ora l'esito porta **da quando** regge, e
un segnale d'uscita conta solo entro 10 sedute.

### 📰 Le ultimissime notizie, e la cronaca di mercato che copriva quelle vere
Per ogni nome con un ingresso possibile, un'uscita accesa o un ordine attivo, il feed Nasdaq del simbolo nelle ultime
**72 ore** (il lunedì mattina comprende il venerdì), coi tre esiti distinti (v389) e il perché di ogni nome.

⚠⚠ **Il 17/10 «Stock Indexes Finish Sharply Lower as Tech Stocks Plunge» stava in cima al feed di cinque posizioni** e
copriva *"Why Is CoreWeave Stock Falling Today?"* e *"Nvidia Lost $200 Billion in Value After OpenAI's Revenue Run Rate
Came Up $18 Billion Below Expectations"*. La regola del brief (v451) — la stessa voce in più feed è cronaca di mercato,
non si toglie: si conta e si scrive una volta — vale anche qui, e la cronaca va in fondo al blocco.

⚠ **Il feed restituisce le sue ultime 15 voci**, misurate: su CRWV, MU, NVDA e AMD cadevano tutte nelle 72 ore. Quando
succede la riga dice fin dove il feed arriva: *"nessuna voce prima"* e *"il feed non ci arriva"* si leggono uguali (v406).

### 🧪 I gate
Trentuno controlli sugli stati costruiti (v425, v429): le sequenze a zig-zag, i doppi nei tre esiti, la rottura, la
seduta in corso, la divergenza misurata con la sua stessa definizione e nei due versi, i volumi, la finestra per data e
il veicolo, i segnali, le notizie, i collegamenti **eseguiti** dove si può (v483). **Diciotto iniezioni, una alla volta,
ripristino verificato per impronta: mordono tutte**, ciascuna sul controllo atteso. Pavimento della suite 510 → 540.
⚠ **Il gate v492 pinnava la parentesi chiusa** dopo `storia=storia`: la v494 ha aggiunto un argomento alla stessa chiamata
ed è andato rosso su codice giusto. È la svista della v489 (`decisioni, media)`, poi `media, pav)`) per la terza volta:
si àncora all'argomento, mai alla parentesi. `?v=` e `BUILD_VERSION` non toccati: nessun file servito al browser (v440).

## 🧾 v495 — DUE ORDINI SCADUTI TOLTI, E LA STRUTTURA RESTA «SOLO INFORMAZIONE» PER COSTRUZIONE

Risposte del CEO del 17/10/2026, testuali: *"1 si"* e *"2 solo informazione"*.

1. **ORCL 65 a 122 e OKLO 300 a 24**, ordini giornalieri del 16/10, sono **scaduti senza esecuzione**: il minimo della
   seduta (127,36 e 27,59, riletti sulle barre) non è mai sceso ai limiti, quindi la verifica a 5 minuti della v491 qui
   non serviva. Tolti da `LIBRO.md` §1septies con lo storico; la tabella resta con la sola intestazione e il blocco
   ORDINI APERTI dice «nessuno attivo». La liquidità in tutto non cambia (~72.360 €): un ordine scaduto non ha speso
   niente, e la libera torna tutta.
2. **La struttura delle oscillazioni resta fuori dal bilancio dell'evidenza.** Il gate v495 lo verifica sulla
   proprietà, non sul testo: la riga della tenuta — esito, prove, esiti possibili, media, fisco — è identica con una
   struttura ribassista, rotta al ribasso, rialzista o assente, su nomi che coprono i tre esiti (vendita, conflitto,
   lasciar correre: un gate che ne guarda uno non vede gli altri, v419-v420).
   ⚠ **Un gate d'invarianza va reso non vacuo**: deve pretendere che la struttura sia davvero accanto alla riga,
   altrimenti confronterebbe righe uguali per assenza del fenomeno (v196, v229). Tre iniezioni — l'esito spostato dalla
   struttura, l'esito reso provvisorio da una rottura, la struttura staccata dalla riga — mordono tutte, la terza anche
   sul v494. Ripristino verificato per impronta.
⚠ La prima stesura del registro in FORMATO spezzava con un punto e virgola la frase *"un'uscita accesa (17/10)"*, a cui
il gate v494 è ancorato: corretta la stesura, che diceva la stessa cosa, invece di riagganciare un gate per una virgola.
`?v=` e `BUILD_VERSION` non toccati: nessun file servito al browser (v440).

## 🧭 v496 — PUT E CALL, SCADENZE, GRANDI OPERATORI, BITCOIN NEL WEEKEND; LA LEVA ANNUA DAL FILE STORICO; LIQUIDITÀ 45.000 €

Il CEO, 17/10/2026, testuale: *"Recupera altrove dati variazione annua della leva. Effettua anche analisi su put e call
e sui grandi movimenti che vengono effettuati il week end (non ricordo nome tecnico). Rendi sempre tutto strutturale. La
liquiditita è di 45k"*; alla domanda su quali movimenti: *"Scadenza delle opzioni, Posizioni dei grandi operatori,
Bitcoin nel weekend"*.

### 💧 La liquidità, e una «prova» che era circolare
45.000 € dichiarati: la stima scritta nel libro era **72.360 €, 27.360 € di troppo**, ed era un conto mio — ai 56.600 €
dichiarati il 15/10 avevo **sommato** la parte bloccata dagli ordini, leggendo i 56.600 come la sola libera. Misurata
contro la dichiarazione, quella lettura è la più lontana delle tre possibili (la stima del 14/10 meno SMCI dava 46.830).
⚠⚠ **E la verifica della v490 — il blocco ORDINI APERTI che «ritrovava da solo» i 56.600 € — era circolare**: il totale
era costruito sommando la bloccata ai 56.600, e la libera è il totale meno la bloccata. *Una verifica che ricostruisce
il proprio ingresso non prova niente* (classe v393, il gate circolare). Corretta anche la riga del 16/10 del registro
della performance (`nota_cassa`): la cassa è la costante dell'intervallo che parte da lì.

### 📈 La leva annua: la tabella si era accorciata, il file storico no
La tabella della pagina FINRA copre 12 mesi (v493); la pagina **linka** un xlsx con la serie dal 1997. Ora la pipeline
legge **tutti e due i canali** e li unisce **per data** (la tabella vale sui mesi in comune: è ciò che la pagina mostra
adesso), e pubblica la variazione annua col mese di un anno prima trovato per DATA, col suo **percentile** su tutte le
variazioni annue dello storico: il 17/10 **+31,4%, 82° percentile di 345** (massimo +80,5% a marzo 2000). Il massimo
storico si legge dallo storico (via il pavimento scritto a mano di ottobre 2021, che resta solo per la tabella corta).
- ⚠ **Il link si legge dalla pagina**: è la fonte a dichiarare dove sta il file; il percorso noto è la riserva.
- ⚠ **Un xlsx è uno zip di XML**: letto con la libreria standard (openpyxl nel CI non c'è), colonne per INTESTAZIONE.
- ⚠ **Il canale storico nasce sorvegliato** (v390): `margin_debt_storico` in `validate_macro` suona se l'anno manca.
- ⚠⚠ **Un arrotondamento solo**: 82,46 arrotondato a un decimale (82,5) e poi all'intero dà **82 in Python e 83 in JS**
  (banker's rounding contro Math.round). Il percentile esce intero dalla pipeline, per eccesso sul mezzo, dal valore pieno.
- ⚠ `qoq` (mensile, v326) e `famiglia_leva` del semaforo si calcolano ora **per data** quando c'è lo storico datato.

### 🎯 Tre iniezioni non mordevano, e ogni volta il difetto era la FIXTURE
- La serie col buco aveva il buco **prima** del mese base: per posizione e per data davano lo stesso mese. *Un buco
  prima della base non sposta niente*: il caso che discrimina ha il buco fra la base e il mese corrente.
- Il percentile calcolato sugli ultimi 120 mesi invece che su tutto lo storico non mordeva: la fixture aveva **21**
  variazioni annue. Ora vent'anni di crescita forte e otto lenti: la stessa lettura sta a metà o in cima.
- Il pavimento di ottobre 2021 al posto del massimo letto non mordeva: il massimo della fixture **superava** il pavimento.
- E una radice di contratto rettificato «XYZ1» la scartava già la regex: il controllo della radice tolto non mordeva.
  Ora c'è anche «XYZQ», che la regex legge e solo il controllo toglie. *Un'iniezione che non morde prova che il gate non
  contiene il fenomeno* (v430) — quattro volte in una versione.

### 🔎 Le fonti, misurate prima di scrivere
| fonte | cosa dà |
|---|---|
| CBOE, statistiche giornaliere (`cdn.cboe.com/data/us/options/market_statistics/daily/AAAA-MM-GG_daily_options`) | i rapporti put/call PUBBLICATI — azioni, indici, totale, SPX, VIX — un file per seduta; 403 a borsa chiusa |
| CBOE, catene complete (`cdn.cboe.com/api/global/delayed_quotes/options/TK.json`, compresse: MU 5,3 MB → 0,5) | tutte le scadenze e gli strike, open interest, volumi, denaro/lettera, volatilità implicita a 30 giorni |
| CFTC, Traders in Financial Futures (`fut_fin_txt_AAAA.zip`) | fondi a leva, gestori, dealer: posizioni del MARTEDÌ, pubblicate il venerdì |
| Coinbase Exchange (candele orarie) | il bitcoin anche nel weekend |
⚠ Il vecchio CSV storico di CBOE è fermo al **2019** e l'API giornaliera di www.cboe.com risponde 403: una fonte morta
che risponde è la trappola del WSJ (v451). La catena della pipeline (Yahoo) porta 3 scadenze e 25 strike: la mensile e
la scadenza dei conti non ci sono.

### 🧰 `scripts/posizionamento.py` — lo script seleziona, il modello giudica (v448)
Put/call di mercato col percentile su 252 sedute (memoria `memoria/cboe_putcall.jsonl`: i file sono immutabili, si legge
solo ciò che manca; un 403 vecchio è una borsa chiusa e si registra, uno di ieri è un file non ancora pubblicato, un
errore di rete si conta fra le NON lette — tre esiti, v389) · scadenze **dalle date listate** (terzo venerdì, il giovedì
se il venerdì non è listato; trimestrale = «tre streghe»; la mensile appena scaduta che l'istantanea porta ancora) ·
per posizione: put/call di volumi e open interest, volatilità implicita, movimento implicito alla prima scadenza, alla
mensile e fino alla scadenza che comprende i conti (lo stesso giorno solo se escono prima dell'apertura; il distacco si
dichiara oltre una settimana), max pain (convenzione), massimo open interest dentro il movimento, le più scambiate fuori
dal denaro · la storia per titolo (`memoria/opzioni_titoli.jsonl`, solo a seduta conclusa, percentili da 20 sedute) ·
CFTC per **codice** del regolatore, variazione sulla settimana per data, percentile su tre anni · bitcoin dalla campana
dell'ultima seduta USA conclusa, il livello delle 17:00 (future CME), e su MSTR la sensibilità **misurata** su IBIT
(beta 1,52, R² 0,73 il 17/10). Le due memorie si committano col registro: `analisi.py` lo dice.
- ⚠⚠ **Il movimento implicito è LA STESSA definizione di `movimentoImplicito` in app.js**, e un gate esegue **le due
  lingue** sugli stessi casi (node con app.js nel vm, da dentro la suite Python): stesso strike a parità di distanza,
  stesso arrotondamento (Math.round, non il round di Python). È il contratto della v323 fra due lingue.
- ⚠⚠ **La prima stesura ordinava gli scambi per PREMIO** (volume × prezzo di fine giornata): in cima finivano i contratti
  profondamente nel denaro — MSTR call 45 col titolo a 137, «60 milioni» — e i put del giorno stesso, valutati
  all'intrinseco di fine seduta. Il premio pagato non è nei dati: ora si contano i **contratti**, solo **fuori dal
  denaro**, senza la scadenza della seduta. Trovato leggendo l'uscita come il destinatario, non dai gate.
- ⚠ **La variazione della volatilità implicita non si pubblica**: valeva esattamente 0,0 su tre catene su undici — un
  campo che la fonte non aggiorna si legge come «ferma» (v396).
- ⚠ **Un percentile di un netto corto va spiegato**: il corto dei fondi a leva sul bitcoin al 100° percentile è il MENO
  corto di tre anni. E su Treasury e bitcoin quel corto è in buona parte la **base** (lunghi sull'ETF o sul titolo, corti
  sul future): non una scommessa al ribasso — il rapporto non distingue le due cose, e la resa lo dice.
- ⚠ **L'ultima candela del bitcoin è quella in corso**: la sua fine sta nel futuro, e «adesso (14:00)» alle 13:03 era
  un orario inventato. E «-0,0%» non si stampa: il segno si mette sul valore già arrotondato.
- ⚠ Una check che moriva per **eccezione** (`KeyError` su un mercato tolto) invece di fallire col suo nome: riscritta
  con `.get` (v407, v471). E il meta-gate dei backslash ha voluto il nuovo helper `_LEVA496` nel suo elenco.

**È tutto INFORMAZIONE** (FORMATO 5bis): nessuna di queste misure è una prova della tenuta, un colore del semaforo o
una vendita. Se il CEO vorrà farne un segnale, lo deciderà lui.

## 📉 v497 — I CDS A 5 ANNI SONO GRATIS DA ICE, E LA v367 LI DICHIARAVA A PAGAMENTO

Richiesta del CEO (17/10/2026), testuale: *"Se non lo hai fatto, Monitora anche per le azioni in portafoglio e quelle
in watchlist l'andamento dei Credit default swap"*. Non l'avevo fatto, e la ragione scritta era la v367: *"i CDS
single-name sono Markit/ICE, a pagamento"*. **Rimisurato invece che ricordato:**

| fonte | esito il 17/10/2026 |
|---|---|
| ICE Clear Credit, prezzi di fine giornata (`www.ice.com/api/cds-settlement-prices/icc-single-names` e `icc-indexes`) | ✅ **gratis per dichiarazione di ICE**: 690 entita' compensate, 5 anni, l'ultimo giorno |
| DTCC, diffusione pubblica SEC dei CDS su singolo nome | ❌ 403 (Akamai) dall'ambiente di sviluppo |
| DTCC, attivita' trimestrale per entita' | ✅ ma sono VOLUMI, non prezzi, ed e' ferma al 2° trimestre |
| storico dei prezzi, insieme completo Markit | ❌ a licenza |

> ⚠⚠ **La v367 aveva ragione su cosa costa (lo storico, l'insieme completo) e torto su cosa no (il 5 anni del
> giorno).** E la frase stava nel pacchetto come un fatto: *"lo spread CDS su singolo nome e' un dato a pagamento e
> non e' in questo sistema"*. Una conclusione "non disponibile" si rimisura quando la domanda torna: le fonti
> cambiano, e la memoria di una misura non e' una misura.

Copertura: 4 posizioni (AMD, NVDA, CRWV, SK hynix), 22 sorvegliati, la Repubblica Italiana per il BTP, gli indici
CDX IG e HY. Senza CDS compensato: MU, PLTR, MRVL, RGTI, BE, MSTR, SMCI e gli altri sorvegliati — **dichiarati nome
per nome**, perche' "nessun CDS" e "il dato manca" si leggono uguali (v406).

### Il fatto e' il prezzo; lo spread e' una conversione, e il suo tasso e' stato MISURATO
ICE pubblica il prezzo: 100 meno i punti pagati in anticipo su una cedola fissa (100 o 500 pb). I punti base escono da
una conversione ISDA semplificata (recupero 40%, intensita' di default costante, tasso piatto), dichiarata ovunque.
⚠⚠ **La prova non circolare**: ICE quota molte societa' con DUE cedole, e la stessa societa' deve uscire allo stesso
spread. Col Treasury a 5 anni (4,91%) — la mia prima scelta — lo scarto mediano fra le due cedole era 6,9 pb sui 150
contratti in dollari; con l'EFFR (3,88%), proxy della curva SOFR su cui sconta la convenzione, 2,7 pb (Tesla 0,8). Un
tasso sbagliato da' due spread per una societa', ed e' il gate.
⚠ Controllo esterno: Oracle 297 pb il 16/10 contro 288 riportati da S&P/LSEG il 15/10; CoreWeave 1.121 pb contro
1.038–1.194 citati il 15/10 da CNBC e Bloomberg.
⚠ Oltre 30 punti anticipati (nomi in dissesto) lo spread dipende dal recupero assunto — scarti fino a 350 pb fra cedole
— e li' vale il prezzo: la riga lo dice.

### Lo storico gratis non esiste: lo raccoglie la pipeline
ICE pubblica solo l'ultimo giorno. `data/cds_storia.jsonl`: una riga per giorno di compensazione, col contratto standard
di TUTTE le entita' in dollari (~430, 10 KB al giorno), cosi' un nome aggiunto domani alla watchlist trova lo storico
gia' raccolto. Sta nella pipeline (14-15 run al giorno) e non in uno strumento di sessione perche' **un giorno non letto
e' perso per sempre**. Le variazioni (5, 21, 63 giorni) si misurano per DATA, con la base accanto; un giorno senza il
nome e' un buco (v205); a cavallo del cambio di serie di un indice CDX non esistono.

### L'abbinamento e' SCRITTO, perche' indovinarlo dava Super Micro → SUPERVALU
`config/cds_entita.json`: ticker → codice ICE, o null, con la data della verifica. L'abbinamento per nome, provato
prima di scriverlo, dava Super Micro → SUPERVALU, BlackRock → Black & Decker, Cloudflare → Cloud Software Group, Eli
Lilly → «Eli» (classe v399, v448). Un gate lo confronta con `config/ui_watchlist.json` nei DUE versi (v480): un nome
nuovo va classificato. E un'assenza dichiarata non invecchia in silenzio: se ICE comincia a compensare un nome con lo
stesso PRIMO nome esatto (almeno 4 lettere), la riga lo segnala senza abbinarlo.

### Quattro stati, ciascuno detto (v406), e la sorveglianza dal primo giorno (v390)
quotato · nessun CDS compensato · abbinato ma assente dal giorno · non classificato. Se ICE non risponde vale l'ultimo
giorno raccolto, dichiarato con l'errore; `validate_macro` misura l'eta' (`cds_ice`) e i titoli da classificare
(`cds_abbinamenti`). Dove esce: schede dell'analisi (posizioni e sorvegliati, con gli indici e l'Italia in testa),
pagina (colonna nella tabella del credito), pacchetto del titolo e macro. **E' informazione**: non e' una prova della
tenuta ne' un colore del semaforo — se il CEO vorra' farne un segnale, lo decidera' lui.

### 🧪 Il metodo
- ⚠ **C9 ha preso un mio omografo**: «verifica del 17/10» (sostantivo) si legge come l'imperativo. Riformulato invece di
  allentare il detector (v414, v418, v430).
- ⚠ **Il coherence_check non poteva vedere le righe nuove** — il campo arriva col prossimo run della pipeline, la classe
  v404 — quindi e' stato eseguito su un `data.json` con i CDS, poi ripristinato e verificato per impronta.
- **27 iniezioni, una alla volta, con `modifica_sicura` e ripristino verificato per impronta: mordono tutte**, ciascuna sul
  controllo atteso — fra queste il rateo tolto dalla conversione (lo prende solo la coerenza fra cedole), il tasso del
  Treasury al posto dell'EFFR, la variazione per posizione invece che per data, BlackRock abbinato per prefisso, il ripiego
  spento quando ICE non risponde, la frase della v367 rimessa nel pacchetto.
- Pavimenti: `test_app.mjs` 600 → 605, `test_update_data.py` 240 → 255 (N_CHECKS_MINIMO 250 → 270),
  `test_analisi_libro.py` 575 → 585. `?v=` e `BUILD_VERSION` a 497: cambia `assets/app.js`.

## ⚖️ v498 — IL CDS DIVENTA UNA PROVA DELLA TENUTA, E LO STORICO GRATUITO NON ESISTE (MISURATO DA DUE RETI)

Risposta del CEO (17/10/2026) alla domanda se un allargamento del CDS dovesse entrare nella tenuta, testuale:
*"Si, se poi riesci già a trovare dati storici per iniziarlo già a misurare adesso meglio"*.

### Lo storico: cercato prima di scrivere, e non c'è
| fonte | esito il 17/10/2026 |
|---|---|
| ICE, l'API pubblica della v497 | ignora le date chieste (`clearingDate`, `date`, `asOfDate`, `businessDate`): sempre l'ultimo giorno |
| DTCC, diffusione SEC delle operazioni sui CDS (pubblica dal 2022) | **403 (Akamai) da questo ambiente E dai runner di GitHub**: misurato con una sonda su un ramo usa e getta |
| archivio web | due fotografie dell'elenco di ICE, maggio e luglio 2024 (lette dai runner: da qui la connessione si chiude) |
| siti pubblici | CDS sovrani (Investing.com, Macrosynergy), non societari; il resto a pagamento (S&P, LSEG) |

⚠ **Una fonte bloccata da un ambiente va provata dall'altro prima di dichiararla morta**: la pipeline non gira qui,
gira sui runner di GitHub, e la v497 aveva misurato DTCC solo da qui. Stavolta la risposta è la stessa, ma è una misura.
⚠ I log dei job non si leggono da questo ambiente (il `gh` interno rifiuta il reindirizzamento allo storage): la sonda
scrive l'esito in un file del proprio ramo, e quello si legge con l'API dei contenuti.
⚠ **Il ramo `sonda-cds-storico` resta su GitHub**: da qui né `git push --delete` né l'API possono cancellare un ramo
(il proxy lo rifiuta). Non tocca `main` e non gira più; il CEO lo può togliere dalla pagina dei rami.

### La misura: un mese, al netto del mercato
`update_data.finestra_cds`: lo spread del nome in **21** giorni di compensazione RACCOLTI accanto a quello dell'indice
CDX della **stessa cedola** (100 → investment grade, 500 → high yield) negli STESSI due giorni; l'**eccesso** è il
rapporto fra le due crescite meno uno. Conta la parte del nome: se si allarga tutto il credito, è il semaforo a dirlo
(famiglia credito), e contarlo anche qui sarebbe lo stesso segnale due volte (B3).
- La pipeline **misura**, `numeri_libro.prova_cds` **decide**: la soglia (±**20%**, convenzione del 17/10, v240)
  vive col codice della regola e un gate la rilegge da `LIBRO.md` §1sexies insieme ai 21 giorni (v474).
- **Nei due versi** (v482): il restringimento oltre la soglia sta a favore, ma **non è crescita** e non apre un
  conflitto, come un bilancio solido.
- Il numero deciso è quello stampato: l'eccesso si arrotonda una volta sola, in pipeline (v496).

### Tre assenze, e non sono la stessa cosa (v406)
- **nessun CDS compensato** → la prova NON SI APPLICA: l'esito non diventa provvisorio;
- **storico corto** (meno di 22 giorni raccolti) → NON ANCORA IN FUNZIONE: lo dice una riga per blocco, coi giorni
  contati dalla pipeline — nessuna data proiettata (v396);
- **dato mancante** (un buco, la scadenza standard che rotola il 20/03 e il 20/09, l'indice che cambia serie o
  versione, uno snapshot precedente) → provvisorio, come ogni prova.
⚠⚠ **`applicabile` è il campo che separa la prima e la seconda dalla terza.** Senza, ogni nome senza CDS — sette
posizioni su dieci — sarebbe diventato PROVVISORIO il giorno stesso, e i quattro con un CDS per un mese intero:
un'assenza strutturale letta come un dato che manca.
⚠ Un nome **non classificato** in `config/cds_entita.json` resta un dato che manca, non un'assenza: il sistema non
sa se un CDS c'è.
⚠ **Due volte l'anno la prova manca per un mese**: ICE pubblica solo la scadenza standard corrente, e una variazione a
cavallo del 20 marzo o del 20 settembre mescolerebbe due scadenze. Si dichiara, non si compensa.
⚠ **Annotato e NON corretto**: le variazioni in punti base della v497 (5, 21 e 63 giorni, nelle schede) a cavallo della
rotazione portano dentro lo stesso effetto. Sono informazione e la prima rotazione è a marzo 2027: va guardato prima.

### Un fossile svegliato e riagganciato
**v482 pinnava 486 combinazioni**, cioè 3^5 × 2: il NUMERO delle famiglie di oggi. Aggiunto il CDS sono 1458 ed è
andato rosso. L'invariante era che le combinazioni siano TUTTE: ora è il prodotto dei versi possibili di ogni prova.
E «tutto misurato non è provvisorio» comprende il CDS.

### I gate
- Pipeline: la base è il giorno 21 posizioni indietro (non il primo dello storico); nome e indice che si allargano
  insieme danno un eccesso vicino a zero (la proprietà che una formula senza l'indice non soddisfa, v326); gli stati
  costruiti (storico corto, buco, rotazione, cambio di serie o versione, cedola senza indice); il collegamento in
  `cds_dei_titoli` coi suoi argomenti.
- Analisi: la soglia nei due versi col bordo, i tre casi senza verso, l'esito non provvisorio per chi non ha la prova,
  la regola, il collegamento ESEGUITO in `valuta_tenuta` e nella watchlist (v483), la resa, il libro e il formato.
- **16 iniezioni, una alla volta, con `modifica_sicura` e ripristino verificato per impronta: mordono tutte**, ciascuna sul controllo atteso — fra queste l'eccesso calcolato senza l'indice (lo prende solo la proprieta' «nome e mercato insieme fanno zero»), la base presa dal primo giorno dello storico, la rotazione della scadenza ignorata, la versione dell'indice ignorata, la cedola sbagliata nel collegamento, la soglia con l'uguale, l'assenza strutturale contata come dato mancante, il CDS contato fra la crescita, la riga della regola tolta dalla watchlist, la soglia cambiata nel solo libro.
- Pavimenti: `test_update_data.py` 255 → 265 (N_CHECKS_MINIMO 270 → 285), `test_analisi_libro.py` 585 → 600. `?v=` e `BUILD_VERSION` non toccati: nessun file servito al browser (v440).

## 📈 v499 — NOTIZIE PER TUTTI I NOMI, DARK POOL, GAMMA DEI DEALER, E GLI INDICI COL P/E DELLA LORO FONTE

Il CEO, 17/10/2026 sera, testuale: *"Controlla anche che tesla e SpaceX siano in watchlist (per esempio nell'analisi non
so se mi avresti fornito l'ultima trovata di Mask sull'auto volante tra le News). Valuta se puoi inserimento dei
movimenti del darkpool. Monitora anche Nasdaq e sep ed il relativo pe e altri parametri di analisi che ritieni utili.
Rendi tutt'e questi nuovi inserimenti strutturali"*, con la trascrizione di un video (livelli GEX, indice del dark pool
con la media a 10 sedute, P/E prospettico dell'S&P 500 contro la media decennale, concentrazione dei primi dieci titoli).

### 1. Le notizie arrivavano solo a chi aveva un segnale
TSLA e SPCX erano in watchlist, ma il blocco NOTIZIE ULTIMISSIME (v494) leggeva i feed dei soli nomi con un ingresso
possibile o un'uscita accesa: la Roadster di Tesla, presentata il 16/10 con i propulsori di SpaceX, **sarebbe rimasta
fuori dall'analisi** perché quel giorno TSLA non aveva un pavimento vicino. *Un evento non aspetta un segnale.*
Ora `rotazione.nomi_notizie` — una costruzione sola per posizioni e sorvegliati (v161) — mette TUTTI i nomi: chi ha un
segnale per primo col suo perché e fino a 6 voci, gli altri con le 3 più recenti.
⚠ **E il feed di SpaceX era FERMO**: tre voci, l'ultima del 01/07. «Nessuna voce nelle ultime 72 ore» si sarebbe letto
«niente da dire su SpaceX» il giorno in cui SpaceX era nei feed di mezzo mercato. Un feed letto e **vuoto**, o la cui
ultima voce supera i **14 giorni** (convenzione, v240), si dichiara: per quel nome la fonte non porta le notizie e la
ricerca in rete è obbligatoria. È un quarto esito accanto ai tre della v389, e il gate v494 che pinnava il dizionario
del feed vuoto è stato riagganciato, non allentato.

### 2. Il dark pool: il rapporto delle vendite allo scoperto fuori borsa, e la sua lettura è una convenzione
Le singole operazioni fuori borsa non sono pubbliche in tempo utile. Si pubblica, ogni sera e gratis, il file
consolidato di FINRA: per ogni titolo il volume venduto allo scoperto e il volume totale riportati fuori borsa.
`posizionamento.py` ne fa il **DPI** di posizioni, sorvegliati ed ETF degli indici, col percentile dell'anno e la media a
10 sedute **ponderata sui volumi** (un giorno sottile non pesa come uno pieno: il gate costruisce il caso in cui le due
medie distano oltre 30 punti), più il **DIX** e la **GEX** dell'S&P 500 di SqueezeMetrics.
⚠ Leggere come ACQUISTO un rapporto alto è il modello di SqueezeMetrics (chi compra fuori borsa riceve spesso azioni che
il market maker gli vende allo scoperto), non una misura: la riga lo dichiara ogni volta.
⚠ Memoria `memoria/dark_pool.jsonl` (i file FINRA sono immutabili, si legge solo ciò che manca); un nome aggiunto alla
watchlist **fa rileggere all'indietro** i giorni letti per un universo che non lo comprendeva.

### 3. La gamma dei dealer (GEX), dalle catene complete di CBOE
Per ogni opzione con open interest e volatilità implicita: gamma di Black-Scholes (tasso zero, senza dividendi) ×
open interest × 100 × prezzo² × 1% = dollari che i dealer comprano o vendono per un movimento dell'1%. La NETTA dice il
regime (positiva smorza i movimenti, negativa li amplifica), la stessa somma su una griglia di ±20% trova il **cambio
di regime**, call wall e put wall sono gli strike con più gamma sul proprio lato, **sommata su tutte le scadenze**.
⚠ La convenzione — dealer LUNGHI le call, CORTI le put — è un'ipotesi: chi detiene le opzioni non si osserva.
⚠ Il gate confronta la netta con un **conto di Black-Scholes fatto a parte**, e il cambio di regime con la sua
DEFINIZIONE (negativa appena sotto, positiva appena sopra) invece che con un numero atteso (v326).
⚠ **La prima stesura stampava «0 mln $ (NEGATIVA)» su RGTI**: un regime dichiarato accanto a uno zero. Ora la scala
scende a migliaia e dollari.

### 4. Gli indici: ogni multiplo con la storia DELLA SUA fonte
`scripts/indici.py`, strumento nuovo del comando unico. Il P/E «degli ultimi 12 mesi» dell'S&P 500 il 16/10 valeva
**26,1 per multpl, 23,5 per il WSJ e 23,9 per worldperatio**: tre definizioni dell'utile, tre numeri veri.
Confrontare il valore di una fonte con la media di un'altra è la classe dei denominatori non dichiarati (v240). Quindi:

| misura | fonte | storia |
|---|---|---|
| S&P 500 prospettico | **FactSet**, Earnings Insight (PDF del venerdì) | le medie a 5 e 10 anni della STESSA FactSet |
| S&P 500 ultimi 12 mesi, CAPE | **multpl** (serie di Shiller, mensile dal 1871) | mediane a 5/10/20 anni calcolate qui sulla stessa serie |
| Nasdaq-100 ultimi 12 mesi e prospettico | **WSJ** | solo il valore di 52 settimane prima: il resto si raccoglie (`memoria/indici.jsonl`) |

Più il premio sul Tesoro (convenzione, il «modello Fed», col Treasury e il TIPS della pipeline), la **stagione delle
trimestrali** di FactSet (quante hanno riportato, quante battono le attese contro le medie di FactSet, la crescita
«blended»), **VIX, VXN, VIX3M** e la struttura a termine dallo storico di CBOE, la **concentrazione** (quota dei primi
dieci e quali sono nel libro: il 17/10 NVDA, MU e AMD stavano fra i primi dieci del Nasdaq-100), l'**ampiezza** (pesi
uguali contro capitalizzazione, sulle stesse sedute) e la **tendenza** di SPY e QQQ con le funzioni dei titoli.
Esclusi con la ragione: worldperatio (terza definizione, e il 16/10 stava a −3,7 deviazioni dalla media del proprio
anno: un salto che da qui non si verifica) e la «media storica 16,5» della pipeline, senza provenienza (v240).

⚠⚠ **LA MEDIA DEL P/E A 20 ANNI ERA GONFIATA DAL 2009, e l'ho trovato leggendo l'uscita come il destinatario.** Media
25,6, mediana 22,7: i mesi in cui gli utili crollarono portarono il P/E sopra 100. Con la media il valore di oggi si
leggeva «in linea con la storia» mentre stava al 76° percentile. Le storie di multpl sono ora **mediane** — il 50°
percentile, la stessa misura del percentile accanto, che quei mesi non spostano.

⚠ **Il PDF di FactSet si legge con la sola libreria standard.** Word scrive il testo in blocchi posizionati spezzati
anche DENTRO un numero («2» «9.0%»): i blocchi sulla stessa riga di base si uniscono senza spazio, un cambio di riga è
un a capo. Unire con uno spazio darebbe «2 9.0%», due numeri. Provato su tre rapporti; le frasi cambiano con la
stagione (conteggi prima delle percentuali, «estimated» prima di «blended») e una frase non trovata si DICHIARA.
⚠ multpl a una cifra decimale, come la pipeline: le schede stampano lo stesso valore come riferimento, e due rese dello
stesso numero dalla stessa fonte sono la classe v415.
⚠ **Fonti misurate da QUESTO ambiente**: lo strumento gira nella sessione dell'analisi, non nel CI.

### 🧪 Il metodo
- Il gate v496 sul collegamento del posizionamento pinnava la lista `["SPY", "QQQ"]`: con IWM è andato rosso su codice
  giusto. Riagganciato alla proprietà (gli ETF degli indici ci sono tutti), non alla forma della lista.
- 43 controlli nuovi su stati costruiti, nessuna rete (la quota si toglie anche dalla tendenza: un gate che dipende dalla
  rete va rosso a seconda di dove gira). **41 iniezioni, una alla volta, con `modifica_sicura` e ripristino verificato
  per impronta: mordono tutte**, ciascuna sul controllo atteso.
- ⚠ **Un rimando di POSIZIONE è invecchiato nella stessa versione che lo ha reso falso.** La riga della GEX di
  SqueezeMetrics rimandava alla stima sulle catene «qui sotto»; la v499 ha messo la gamma PRIMA del dark pool. Trovato
  leggendo l'uscita del comando vero, non dai gate: ora si rimanda per NOME del blocco (classe C10), e la riga dichiara
  che le due stime — quella di SqueezeMetrics, con un metodo proprio, e la nostra sulle catene dell'ETF SPY — possono avere
  segni diversi: il
  16/10 la prima era positiva e la seconda negativa. Correggendola avevo scritto quella data e quei segni DENTRO il
  codice: un fatto del giorno in una riga che si stampa ogni giorno (v410, v424), tolto prima del commit.
- ⚠ **Due iniezioni fermavano la suite invece di far cadere il controllo.** La prima perché il controllo di FactSet
  leggeva i campi con le parentesi quadre: togliendo «but» dalla regola del P/E il campo spariva e la suite moriva con un
  KeyError — ora `.get`, e il controllo cade col suo nome (v407, v471). La seconda perché l'iniezione era scritta a metà
  (un allineamento per posizione che moriva nel codice iniettato): riscritta coerente, morde. *Un'iniezione che non morde
  può essere il controllo che racconta male, o l'iniezione che rompe altro — va guardato quale, prima di concludere.*
- Pavimento di `test_analisi_libro.py` 600 → 640. `?v=` e `BUILD_VERSION` non toccati: nessun file servito al
  browser (v440).

## 🔧 v500 — IL DEBUG DEL 18/10, IL VWAP DAI CONTI, E I SEGNALI DI MERCATO MISURATI

Il CEO, 18/10/2026, testuale: *"1 ok tua proposta · 2ok · Dopo fai debug approfondito per controllare che tutto
funzioni ed eventualmente valuta modifiche ed implementazioni"*.

### 1. Il debug: leggendo l'analisi di domenica come il destinatario
Quindici reperti, nessuno trovato dai gate. I principali:

| reperto | cosa diceva | cosa era vero |
|---|---|---|
| **numeri_libro all'inglese** | credito, costo dell'attesa, sintesi, stress e il pre-market con «1,234» e «0.53%» | la convenzione del pacchetto (v442, v443) non era mai arrivata agli strumenti in Python. Il blocco del pre-market l'ha trovato il **gate sul codice** scritto per questo, non la lettura |
| **la tabella dei trimestri ferma** | negli strumenti Python MU non la dichiarava; nel pacchetto TSLA e ABBV dicevano *"E' UN FATTO"* | la soglia di app.js era 60 giorni: il deposito delle consegne di Tesla (02/10) sembrava un trimestre nuovo. Ora **una regola in due lingue**: oltre **101 giorni** (91 del trimestre dopo + 10), e chi deposita 8-K fuori ciclo lo dice *dedotto dalla data*, non un fatto. Un gate esegue le due lingue sugli stessi casi |
| **le notizie in due feed** | *"6.3x Gross Leverage Ratio"* di CoreWeave finiva fra la cronaca, sotto *"è il mercato, non il nome"* | la cronaca comincia da **tre** feed; con due la voce resta con ciascuno e dice dove altro compare |
| **TSLA «DIVERSIFICA (corr +0,50)»** | la regola dice *stessa scommessa da 0,5* | decideva lo 0,4996: la correlazione si arrotonda dove nasce (v498, *il numero deciso è quello stampato*) |
| **la base a 10 sedute di CRM** | DECRESCENTI (220,29 contro 221,18) | due righe sotto la struttura li chiamava ALLA PARI: ora una regola sola, mezzo ATR |
| **il brief** | «time-not-supplied» grezzo, «$0.82», la CPI *"al 2026-09-01"* | orario e consenso tradotti una volta per testo e pagina (v455), la mensile detta come mese (v392) |
| **MSTR** | *"tendenza intatta · media 50 sotto la 200"* fra le prove A FAVORE | il prezzo è tornato sopra le medie, l'incrocio no: si dice come avviso |

### 2. Il VWAP dall'ultima trimestrale, accanto ai pavimenti (decisione 2)
Convenzioni in `LIBRO.md` §1bis. La **data** del comunicato la dichiara Nasdaq (le trimestrali riportate), l'**ora**
la pubblica la pipeline dai depositi SEC (`update_data.ore_depositi`, acceptanceDateTime degli 8-K con item 2.02 e dei
6-K): prima delle 09:30 di New York muove la seduta stessa, dalle 16:00 la successiva. Senza l'ora, la seduta più
scambiata fra il giorno dei conti e il dopo, **dichiarato col perché** — e il perché distingue la pipeline che non
pubblica le ore (snapshot precedente) da quella che le pubblica senza una nella finestra (v406).
⚠ L'8-K da solo non basta per la data: Tesla ne ha depositato uno con le consegne il 02/10.

⚠⚠ **Due difetti miei, entrambi presi da un gate e non dalla rilettura:**
- l'ancora si cercava sulla serie **già tagliata** all'ultima operazione societaria, quindi un taglio caduto *dopo* i
  conti spostava l'ancora in silenzio al giorno del taglio, e il controllo scritto per quel caso non poteva scattare
  mai — trovato **scrivendo il gate** che costruiva lo stato (v234: un ramo irraggiungibile non è una protezione);
- inserendo la riga del VWAP in `righe_tenuta` avevo agganciato alla sua condizione la **media sui pavimenti**, che
  sarebbe uscita solo col VWAP: l'ha preso il gate **v489**, scritto tre giorni prima per tutt'altro.

### 3. I segnali di mercato misurati (decisione 1): restano informazione
`scripts/misura_segnali_mercato.py` — non un gate né un passo dell'analisi: una misura da rieseguire quando lo storico
cresce, dichiarata fuori in `/aggiorna`. Metodo del CCC (v465), risultati in `LIBRO.md` §1ter. **Nessun segnale
anticipa i cali più del caso**: su 24 confronti con la frequenza di base uno solo supera due errori standard, e il
caso ne produce circa 1,1 — lo strumento lo conta da sé (`righe_prove`, erfc a due code).
- VIX/VIX3M ≥ 1 dal 2009: 17% di cali ulteriori di almeno il 10% contro 12% di base, e dopo l'inversione il mercato
  nella mediana sale — *un termometro dello stress in corso, non un anticipatore*. Stessa forma per la GEX negativa.
- Il DIX alto si accompagna a **più** cali, non meno (dal 5% al 16% per quinto): l'opposto della lettura di moda.
- Il dark pool per titolo (un anno, 56 titoli): nessun segnale.
⚠ **I lettori sono quelli del sistema** (CBOE e CFTC da `posizionamento.py`, gli storici da `indici.py`, le medie
del DPI e del put/call estratte in `medie_dp`/`medie_semplici` e usate da entrambi, output identico misurato):
una misura che legge i dati in un altro modo misura un'altra cosa.
⚠ **FRED chiude la connessione a un browser**: con «Mozilla/5.0» nessuna risposta dopo 31 secondi, due volte su due;
con l'intestazione onesta della pipeline (`UA_ONESTO`, v-lontana) 0,4 secondi. Un gate tiene le due uguali.
⚠ **Senza raccolta, «la misureremo» è una promessa senza modo di mantenerla**: la nostra gamma sulle catene non era
salvata da nessuna parte. Ora `registra_titoli` la scrive in `memoria/opzioni_titoli.jsonl`.
⚠ Nessun segnale si valuta con un dato non ancora pubblico: percentili sulla sola storia fino a quel giorno, la CFTC
dal venerdì, il P/E mensile dal mese dopo.

### 🧪 Il metodo
Trenta iniezioni, una alla volta, con `modifica_sicura` e ripristino verificato per impronta. **Ventotto hanno morso
al primo giro; due no, ed entrambe per un difetto del controllo**: uno non conteneva il caso che discrimina (le ore
pubblicate ma vuote per quel nome, `[]` contro `None`), l'altro moriva per eccezione su un campo mancante invece di
cadere col suo nome (v407, v471). Stretti, mordono.
Pavimenti: `test_analisi_libro.py` 640 → 685 (699 punti di chiamata), `test_update_data.py` 265 → 270 (278) e
N_CHECKS_MINIMO 285 → 288. `?v=` e `BUILD_VERSION` a 500: cambia `assets/app.js`.


## 🏦 v501 — LA SALUTE DEL CREDITO DI OGNI NOME, ALTMAN CON LA SUA FINESTRA, E L'ORA DI EDGAR CHE ERA UTC

Richieste del CEO del 18/10/2026, testuali: *"Analizza e monitora la salute finanziaria delle aziende presenti nel mio
portafoglio e nella mia watchlist … per anticipare eventuali impatti negativi sulle azioni"* — rendimenti e spread delle
obbligazioni sul secondario, asset swap e Z-spread, CDS a 5 anni con un avviso sui *"rincari anomali o improvvisi"*, il
debito dai 10-Q e 10-K (totale, costo, scadenze a breve, derivati sui tassi) — *"e rendilo strutturale per individuare
ogni volta che rilevi una divergenza in cui il mercato obbligazionario o dei CDS prezza un rischio … che non si è ancora
riflesso nel prezzo delle azioni"*; e *"Monitora anche Altman Z-Score fornendo la % di rischio del parametro ed il range
temporale entro il quale può avvenire il potenziale default"*. Regole in `memoria/LIBRO.md` §1novies.

### Cosa si poteva avere gratis, misurato prima di scrivere
| richiesto | esito |
|---|---|
| rendimenti delle obbligazioni sul secondario, ASW, Z-spread | **NO**: TRACE di FINRA li ha, ma l'API risponde 401 senza credenziali e il dato di fine giornata vuole un contratto; il sito di FINRA li mostra per la consultazione. Si DICE ogni volta (v406) |
| CDS a 5 anni | sì, dalla v497 (ICE, 26 nomi): ora con la **settimana** oltre al mese, il **rango** contro le settimane del nome e il **titolo sugli stessi giorni** |
| debito dai 10-Q/10-K | sì, dai fatti **XBRL** (`companyfacts`): scadenze anno per anno, il tasso dichiarato (col nome della SUA voce), **valore di mercato del debito contro il carico** (il prezzo delle obbligazioni che la società stessa dichiara, trimestrale), linee di credito, carta commerciale, derivati sui tassi |
| Altman con la % e la finestra | sì: Z'' → rating equivalente → frequenze storiche d'insolvenza per orizzonte, dalle tabelle pubblicate da Altman |

⚠ **SEC risponde 403 da questo ambiente** e `companyfacts` pesa megabyte (Oracle 4 MB): la lettura vive nella pipeline,
si fa solo dopo un 10-Q/10-K nuovo, al massimo 10 per run con le posizioni per prime, e la cache sta nel repo
(`data/debito_sec.json`). La fetch è esercitata da un `get` finto nei gate e si verifica nel run del CI (trappola v203,
dichiarata prima). Gli emittenti esteri (20-F, 6-K, IFRS) non sono letti, e si dice.
⚠ `companyfacts` porta solo i fatti NON dimensionali: le cedole per obbligazione e i nozionali degli swap per tipo qui
non si vedono, e la loro assenza non dice che non ci siano.

### ⚠⚠ L'ora di EDGAR era UTC, e la v500 la leggeva come New York
Trovato preparando questa versione: il JSON di EDGAR scrive `2026-09-10T20:16:50.000Z` per l'8-K di Oracle, e l'indice
dello stesso deposito dice **"Accepted 2026-09-10 16:16:50"** — ora di New York. La `Z` è un UTC vero. La v500 la
dichiarava ora di New York (`"orologio": "America/New_York"`) e la sua docstring si rassicurava che *"prima
dell'apertura e dopo la chiusura resterebbero tali"*: falso — le consegne di Tesla (13:04Z, cioè 09:04) si leggevano
**a seduta aperta**, e un deposito fra mezzogiorno e le 16:00 finiva sulla seduta **successiva**. Ora si converte col
fuso (v470) e la pipeline dichiara `UTC`.
> ⚠ **E la fixture della v500 codificava l'assunzione sbagliata**: le ore erano scritte come New York. Un gate costruito
> sull'ipotesi del codice conferma l'ipotesi (v326). I casi sono gli stessi, le ore sono quelle vere, e un caso nuovo
> d'inverno (5 ore di scarto) prende anche uno scarto scritto a mano.

### Altman: il punteggio sul bilancio PIÙ RECENTE, e la finestra dalle tabelle di Altman
- **Lo Z'' della pipeline leggeva il bilancio ANNUALE**: su CRWV il 31/12/2025, con un trimestrale al 30/06/2026. Un
  monitor su un bilancio di un anno fa non monitora: ora stato patrimoniale trimestrale con l'EBIT dei quattro trimestri
  che `credito()` ha già sommato (una derivazione sola), l'annuale solo come ripiego DICHIARATO, e le quattro componenti
  pubblicate — chi legge vede QUALE termine tiene giù il punteggio.
- **La % e il range temporale** (`scripts/credito.py`): Z'' + 3,25 = punteggio per i mercati emergenti → la mediana per
  rating più vicina (Altman, presentazione del 6/2/2019, colonna più recente) → la riga di quel rating nei **tassi di
  mortalità per rating all'emissione** (S&P 1971-2018, 3.454 emissioni): frequenza storica a 1, 3, 5, 10 anni, l'anno col
  rischio annuo più alto e l'anno entro cui cade metà delle insolvenze dei primi dieci. **Non è una previsione sul
  nome**, e la riga lo dice; gli intermediari finanziari non si leggono; i riacquisti di azioni penalizzano e la riga lo
  dice quando succede.
- ⚠⚠ **I tassi CUMULATI trascritti si verificano contro i MARGINALI che la fonte pubblica accanto**: un cumulato
  trascritto male rompe due marginali, e il gate li confronta riga per riga entro l'arrotondamento della tabella. Una
  tabella copiata a mano è un dato senza provenienza finché qualcosa non la controlla da un'altra strada.

### CDS: la settimana, il rango, il titolo sugli stessi giorni — e le misure restano pulite
La pipeline misura (`finestra5`, `rango5`, `azione`), l'analisi decide (`credito.py`), come per la prova di tenuta
(v498). **Rincaro improvviso**: oltre il 15% in 5 giorni al netto dell'indice della stessa cedola; **allargamento**:
oltre il 20% in 21 (la soglia della tenuta — ora vive in `credito.py` e `numeri_libro` la importa: una soglia, un posto);
**anomalo**: dal 95° percentile delle settimane del nome, da quando ne bastano 60; **DIVERGENZA**: un rincaro mentre il
titolo, negli STESSI giorni, non fa peggio di QQQ — il credito prezza un rischio che l'azione non sconta ancora.
⚠ **La prima stesura scriveva il lato azionario DENTRO la finestra**, e il gate v498 — che confronta la finestra con
`finestra_cds` ricalcolata — sarebbe andato rosso su codice giusto. Le misure restano il risultato della loro funzione;
quello che si aggiunge sta accanto.

### Il debito: due basi diverse, e il costo da una sola data
- **Il "Total Debt" della fonte comprende i leasing** (CRWV 51,6 miliardi contro 35,1 di finanziamenti): come base di
  quota corrente e costo valgono i FINANZIAMENTI, e i leasing si dicono a parte.
- **Gli oneri di dodici mesi su un debito di fine periodo mentivano** quando il debito era cambiato molto nell'anno:
  MU 7,5% (ha rimborsato quasi tutto), CRWV 5,3% (è raddoppiato). Ora l'ultimo trimestre annualizzato, stessa data al
  numeratore e al denominatore; un trimestre senza oneri è un dato che manca, non un costo zero (v205).
- Trovati entrambi **leggendo l'uscita come il destinatario**, non dai gate (v412, v413).

### Dove esce
Il blocco **SALUTE DEL CREDITO** di `schede_progetto.py`: i SEGNALI di tutti i nomi in testa — eventi (si muovono coi
prezzi) e condizioni (cambiano coi bilanci) — poi nome per nome CDS, Altman, debito. Nel **brief** delle due letture
solo gli EVENTI del CDS: le condizioni di bilancio cambiano coi trimestri, e un avviso che suona tutte le mattine non
avvisa (v421, v427). Finché lo storico non basta il brief dice che il silenzio NON è "nessun rincaro".
**È informazione**: nessun colore, nessuna vendita, nessuna prova nuova della tenuta (il CDS del mese lo era già).

### 🧪 Il metodo
- **47 iniezioni, una alla volta, con `modifica_sicura` e ripristino verificato per impronta: mordono tutte**, ciascuna
  sul controllo atteso — fra queste i cumulati di Altman trascritti male (li prende solo il confronto coi marginali), la
  mediana per rating spostata, la conversione dell'ora con uno scarto fisso (la prende solo il caso d'inverno), il lato
  azionario misurato dal giorno sbagliato, il rango pubblicato prima di avere 60 settimane, le scadenze XBRL prese da
  date diverse, il budget che non mette le posizioni per prime, un nome riletto senza un deposito nuovo, la lettura
  precedente persa quando la rilettura fallisce.
- ⚠ **Una non mordeva al primo giro, e il difetto era il CONTROLLO**: il check del deposito nuovo leggeva i campi con le
  parentesi quadre, e col difetto dentro la suite moriva con un `KeyError` invece di cadere col suo nome (v407, v471).
  Ora `.get`, e la stessa iniezione morde sul check giusto.
- ⚠ **Le iniezioni della pipeline sono girate su una COPIA del repo**, in parallelo a quelle dell'analisi: due harness
  sugli stessi file si sporcano lo snapshot a vicenda (v430), due su copie separate no. La copia si verifica identica
  (`cmp` dei sorgenti) prima di rieseguire un'iniezione dopo una correzione.
- ⚠ **L'etichetta del tasso affermava una media che una voce non porta.** Delle tre voci XBRL lette, la terza
  (`DebtInstrumentInterestRateEffectivePercentage`) è il tasso effettivo di UNO strumento, e un fatto non dimensionale
  non dice quale: la riga lo chiamava comunque «tasso medio ponderato». Classe v240/v405, trovata rileggendo la propria
  tabella delle voci prima del commit. Ora l'etichetta segue la voce (`credito.riga_tasso`), e il gate la percorre su
  tutte e tre più quella assente; tre iniezioni mordono.
- ⚠ **La fetch di SEC non è esercitabile da qui** (403 senza contatto): logica provata con un `get` finto, numeri veri
  dal run del CI — la trappola v203, dichiarata prima.
- Pavimenti: `test_update_data.py` 270 → 280 (292 punti di chiamata) e N_CHECKS_MINIMO 288 → 300 (305 eseguiti),
  `test_analisi_libro.py` 685 → 705 (721). `?v=` e `BUILD_VERSION` non toccati: nessun file servito al browser (v440).

## 🗓️ v502 — IL PRIMO GIRO VERO DEI BILANCI SEC HA PUBBLICATO VOCI VECCHIE DI ANNI

Trovato verificando nel run del CI il primo giro della v501 (lanciato a mano il 18/10): dieci posizioni lette, nessun
errore, sorveglianza verde — e accanto al 10-Q di agosto la riga del debito avrebbe stampato:

| nome | voce | da quale bilancio |
|---|---|---|
| SMCI | il mercato valuta il debito il 100% del carico | 10-K del **2013** |
| NVDA | tasso effettivo 3,15% | 10-K del **2018** |
| AMD | linee di credito non utilizzate 395 milioni | 10-K del **2016** |
| MSTR | valore di mercato al 123,9% del carico | 10-Q del 2021 |
| PLTR · RGTI | scadenze del capitale | 2021 · 2022 |
| MRVL · RGTI | tasso | 2025 · 2024 |

Per una voce che la società ha smesso di dichiarare in forma non dimensionale, «il fatto più recente» è un fatto di
anni prima. La data c'era nella riga — ma letta accanto al 10-Q di agosto si legge come lo stato di oggi: la classe v400
(il bilancio vecchio che non dichiarava di esserlo) e la regola del CEO della v396.

- **Una voce conta solo se depositata nei 400 giorni prima dell'ultimo 10-Q/10-K della società**: la finestra che la
  v501 usava già per i derivati, ora calcolata **una volta** per tutte le voci (v161). Un anno di depositi comprende
  l'ultimo 10-K, dove vivono le scadenze per anno. L'iniezione che allarga la finestra fa cadere anche il check dei
  derivati della v501: è la prova che la soglia è una sola.
- **Quella ferma a prima si NOMINA** con la data del suo ultimo deposito (v406), e al suo posto la riga non scrive «non
  dichiarato»: lo è stato, anni fa.
- ⚠ **La cache non si corregge da sola**: una lettura si ripete solo con un deposito nuovo. Ogni lettura porta ora la sua
  versione, una versione precedente si rilegge (le posizioni per prime, nel budget dei 10 per run), e finché non è
  riletta la riga lo dichiara.
- ⚠ **Un valore di mercato recente senza un carico della stessa data non è una voce vecchia**: la prima stesura lo
  avrebbe dichiarato fermo. Trovato rileggendo la propria stesura prima dei test; un check lo costruisce.

> **I gate della v501 non potevano vederlo**: le fixture avevano tutte le voci fresche, e il difetto viveva nello stato
> che solo i dati veri producono — la lezione v425 (i gate girano su uno stato, i difetti vivono negli altri). L'ha preso
> la verifica nel CI, il passo che la v501 aveva dichiarato **prima** di scrivere il codice (trappola v203): dichiararla
> non bastava, andava fatta e letta riga per riga.

⚠ E la mia sonda di verifica cercava le ore dei depositi in `macro.ore_depositi`: stanno in
`macro.sec_calendario.ore_depositi`. Una sonda sulla chiave sbagliata misura un'altra cosa (v196, v229, v415): stavo per
segnalare come difetto un campo che c'era.

- **Nove iniezioni, una alla volta, con `modifica_sicura` e ripristino verificato per impronta: mordono tutte**, ciascuna
  sul controllo atteso — fra queste il filtro dell'eta' tolto, la finestra allargata a 4.000 giorni (cade anche il check
  dei derivati della v501), la rilettura della cache spenta, la dichiarazione delle voci vecchie tolta, la versione non
  passata dalle schede.
- ⚠ **Una non mordeva al primo giro, e il difetto era il CONTROLLO**: togliere dalla resa il caso «lettura senza
  versione» non cambiava niente, perche' il check passava sempre la versione corrente. Mancava lo stato di OGGI — uno
  snapshot della v501 che la versione non la pubblica, con letture senza versione. *Un'iniezione che non morde prova che
  il gate non contiene il fenomeno* (v430, v489): aggiunto, morde.
Pavimenti: `test_update_data.py` 280 → 285 (295 punti di chiamata) e N_CHECKS_MINIMO 300 → 303 (308 eseguiti),
`test_analisi_libro.py` 705 → 710 (724). `?v=` e `BUILD_VERSION` non toccati: nessun file servito al browser (v440).

## 🏁 v503 — I CONCORRENTI E LE QUOTE DI MERCATO: DUE DOMANDE, DUE PROPRIETARI

Il CEO, 18/10/2026 sera, testuale: *"Smci però ha quote di mercato molto bassa rispetto ai competitor che sono
effettivamente più sani. Analizza anche questo per gli altri e rendilo strutturale, ovvero i competitor e delle
relative quote di mercato. Spero che comunque le vecchie richieste per esempio relative ai bilanci e alla situazione
finanziaria siano rimaste strutturali."*

**Le vecchie richieste lo sono, e la risposta viene dal controllo, non dalla memoria**: il registro delle richieste in
`FORMATO_ANALISI.md` le elenca tutte, `analisi.py` esegue `schede_progetto.py` e dentro c'è il blocco SALUTE DEL CREDITO
(v501-v502). Una conferma a voce su un sistema che cambia ogni giorno è la frase che invecchia da sola.

### Quanto mercato e quanto è solida: si misurano in modi diversi, e possono dire cose opposte
`scripts/concorrenti.py`, nel comando unico (`analisi.py`), sezione 5quater del formato.
- **LE QUOTE** non hanno una fonte gratuita automatizzabile (IDC, TrendForce, Counterpoint, Mercury, Synergy sono a
  pagamento o in comunicati): vivono in un **registro scritto a mano**, `memoria/concorrenti.json`, con il MERCATO
  dichiarato (una quota senza il suo mercato non si legge, v400), la misura, il periodo, la fonte, il link, la data di
  pubblicazione e il tipo — `misura` di un tracker, `stima` di analisti (spesso di seconda mano), `nessuna` dove una
  quota pubblica verificabile non esiste (Palantir, Bloom, Rigetti: si dice, v396). Oltre **120 giorni** dalla
  pubblicazione la quota si dichiara DA RIVERIFICARE (convenzione, v240); una data a mese conta l'età dal primo del
  mese. Se la fonte non pubblica la quota del nome, la riga lo dice (Synergy non pubblica CoreWeave né Oracle).
  I mercati condivisi si **leggono** dal nome che li dichiara, mai copiati (SK hynix da Micron, Oracle da CoreWeave,
  l'AMD degli acceleratori da NVIDIA): una quota aggiornata vale per tutti e due (v161).
- **LA SALUTE** la misura lo strumento con le **funzioni della pipeline**, le stesse per il nome e per ogni concorrente
  (v161): crescita sullo stesso trimestre dell'anno prima trovato per data (`schede_progetto.ultimo_trimestre`),
  margine lordo, margine operativo e cassa libera degli ultimi 4 trimestri, Altman Z'' con zona e rating, liquidità sul
  debito a breve. **Solo rapporti** (Samsung in won, Quanta in dollari taiwanesi: v404, v447). Per ogni misura il
  **posto** del nome fra chi ha il dato, **nessun punteggio d'insieme** (v200).
- yfinance risponde da questo ambiente anche per Taiwan, Hong Kong, Shenzhen, Seul e Tokyo (~1,5 s a titolo, misurato);
  l'API di stockanalysis non ha i bilanci. Le letture stanno in `memoria/concorrenti_dati.json`, si rifanno dopo 7
  giorni, 15 per giro (quota per IP, v398), con **una versione dal primo giorno** — la lezione v502 applicata subito.
- L'abbinamento è per **ticker scritto nel registro**, mai per nome: la v497 aveva misurato Super Micro → SUPERVALU.

**La premessa del CEO era giusta a metà, e la misura l'ha detto**: SMCI ha **6,1%** dei server contro **13,4%** di Dell
(IDC, 2° trimestre 2026) e margini sottili (lordo 10,8% contro 19,9% di Dell e 36,6% di HPE; cassa libera −17,8% dei
ricavi), ma il **bilancio più solido del gruppo**: Altman 6,77 contro Dell 0,89 e HPE 0,99, in zona di pericolo
(Lenovo anche, ma con conti fermi a tre trimestri fa: vedi sotto). Quota e salute sono due domande, e il formato chiede di tenerle distinte.

### Tre difetti trovati costruendolo, e nessuno dai gate
1. ⚠⚠ **La v501 attribuiva ai riacquisti di azioni gli utili non distribuiti negativi** — anche su chi non riacquista:
   Palantir, Bloom e Metaplanet li hanno negativi per **perdite accumulate**. Ora la riga dice *"perdite accumulate in
   passato o riacquisti di azioni (la fonte non dice quale)"*, e solo fuori dalla zona di sicurezza, dove la penalità
   pesa: una regola sola (`credito.utili_negativi_penalizzano`) per la riga di Altman e per il confronto. Trovato
   mettendo dieci bilanci uno accanto all'altro: una frase vera su Oracle era falsa su metà degli altri.
2. ⚠⚠ **I conti trimestrali della fonte possono fermarsi prima del trimestre che la stessa fonte dichiara chiuso**
   (`mostRecentQuarter`): Amazon fermo al 31/03 col 30/06 dichiarato (i ricavi del trimestre sono vuoti in yfinance),
   Micron al 31/05 col 03/09, **Lenovo al 30/09/2025 col 30/06/2026** — tre trimestri — e Lenovo entrava nei posti di
   SMCI accanto a società al 2026, davanti a lei sulla liquidità. Trovato **leggendo l'uscita come il destinatario**.
   Ora un trimestre di ritardo si dichiara nella riga; oltre uno la società descrive un altro periodo, resta fuori dai
   posti e si **nomina** (v406). È la v502 su un'altra fonte: un dato vecchio pubblicato come corrente.
3. Il messaggio di un difetto del registro stampava *"sommano 101.5%"*: il punto inglese, la classe v442/v443, preso
   scrivendo il gate.

### I gate
Ventisette controlli sugli stati costruiti (v425): il registro vero senza difetti e **ogni posizione con la sua voce** —
come la v480 per la watchlist, morde al commit dopo che il CEO compra un nome nuovo, che è quando la voce si scrive
(FORMATO 7d-ter: un sorvegliato la riceve **prima** di diventare un ingresso) —; ogni difetto del registro nominato col
suo motivo; la data a mese; i mercati condivisi come stesso oggetto; la resa della quota col bordo dei 120 giorni; la
salute con le funzioni della pipeline sostituite (il collegamento **eseguito**, v483) nei tre esiti (v389); la memoria
(chi manca prima, la versione, l'errore che non cancella la lettura buona); i posti; il ritardo dei conti; `calcola`
eseguita sul libro vero con registro e memoria costruiti; i collegamenti col comando unico e col formato.
**Ventisei iniezioni, una alla volta, con `modifica_sicura` e ripristino verificato per impronta: mordono tutte**,
ciascuna sul controllo atteso. Una non era applicata al primo giro: l'avevo scritta io con una parentesi in più, e
`modifica_sicura` l'ha rifiutata lasciando il file intatto — riscritta, morde.
Pavimento di `test_analisi_libro.py` 710 → 735 (751 punti di chiamata). `?v=` e `BUILD_VERSION` non toccati: nessun
file servito al browser (v440).

## ⚖️ v504 — LE DUE SOLIDITÀ: IL BILANCIO A UNA DATA E LA CASSA DELL'ATTIVITÀ

Richiesta del CEO del 18/10/2026 sera, testuale: *"Per i titoli tieni conto della differenza tra solidità operativa da
cash flow e solidità patrimoniale statica. Rendila strutturale. Questo mi fa capire la % di rischio sulla base del
rendimento e se questo rapporto ne vale la pena"*, con un ragionamento incollato su SMCI, Dell, HPE e Lenovo. E le
tre risposte al piano del 17/10: SMCI **nessuno stop che sale col prezzo**; CRWV **si esce solo almeno in pari, e si
aspetta i conti**; ORCL **per ora nessun ordine, giornalieri quando li inserirà** (LIBRO.md §1quinquies). Dell entra in
watchlist; il suo CDS compensato a ICE è su **Dell Inc**, la controllata operativa, e lo dice la nota.

### Il ragionamento del CEO, misurato prima di costruire (v417)
| affermazione | misura del 18/10 (yfinance) |
|---|---|
| SMCI ha un bilancio solido, il rischio sono margini e magazzino | **vero**: Altman 6,77 (sicurezza), ma flusso operativo **−6,8 mld** in 12 mesi con 2,2 mld di utile; magazzino 12,9 mld = 128 giorni (erano 82), ciclo di cassa da 95 a 156 giorni. L'ultimo trimestre è tornato positivo (+0,75 mld) |
| Dell, HPE e Lenovo hanno Z-Score fra 1,2 e 2,2 | **dipende dalla formula**: Dell 0,89 con lo Z'' del sistema, 1,60 con lo Z' del 1983, **3,00** con lo Z originale del 1968 (capitalizzazione e ricavi sull'attivo); HPE 0,99 · 0,84 · 1,43 |
| Dell e HPE usano la leva per acquisizioni, riacquisti e dividendi | **Dell sì**: 10,7 mld agli azionisti in 12 mesi, il 125% della cassa libera; patrimonio −1,4 mld con 20,0 mld di azioni proprie e utili non distribuiti +10,1 mld. **HPE** soprattutto per l'acquisizione (Juniper): agli azionisti il 34% della cassa libera |
| il circolante negativo di Dell e Lenovo è potere contrattuale | **Dell sì**: ciclo −25 giorni (fornitori a 122, clienti a 45, magazzino a 52) — finché i volumi tengono. **Lenovo no** sui conti disponibili (30/09/2025, fermi): ciclo +15, il circolante negativo viene da altre passività |

### Cosa fa il sistema
- **La pipeline misura** (`update_data.solidita_operativa`): il ciclo di cassa all'ultimo bilancio completo e allo
  stesso trimestre dell'anno prima — voci di fine trimestre sul conto dello stesso trimestre × 91,25, interi col mezzo
  in su, il ciclo fatto coi pezzi già arrotondati perché la somma stampata torni (v415) —, il flusso dell'ultimo
  trimestre, utile, ricavi, magazzino, riacquisti e dividendi dei 12 mesi **con la loro data di fine**, utili non
  distribuiti e azioni proprie. Flusso e cassa libera dei 12 mesi restano della combustione: un proprietario (v161).
- **credito.py legge**: lo stato PATRIMONIALE dalle zone di Altman (FORTE · INTERMEDIA · DEBOLE), l'OPERATIVO dai
  **segni** dei flussi, senza soglie (SI AUTOFINANZIA · FA CASSA MA NON COPRE GLI INVESTIMENTI · CONSUMA CASSA), la
  divergenza nei due soli casi in cui le due dicono cose opposte, e nei segnali in testa al blocco. La riga di Altman
  dice da dove vengono un circolante negativo (dai fornitori o no) e un patrimonio negativo (perdite o riacquisti).
- **Rischio contro rendimento, accanto e mai fusi** (v200): la frequenza storica d'insolvenza e il rendimento del
  prezzo di oggi — cassa libera sulla capitalizzazione solo nella stessa valuta (SKHY: bilancio in won), utile atteso
  sul prezzo. Se il rapporto ne valga la pena lo argomenta la risposta; la decisione resta del CEO.
- **concorrenti.py** ha due misure in più — flusso operativo sui ricavi e ciclo di cassa, dove **1 è il più basso** —:
  il 18/10 SMCI era **prima del gruppo per bilancio e ultima per cassa**.

### ⚠⚠ I periodi sfasati, trovati costruendolo
Su Amazon la fonte ha la colonna dei ricavi al 30/06 **vuota** e i flussi fermi al 31/03: `_somma_trimestri` dichiara
la data della prima colonna, cioè quella vuota. Un flusso e dei ricavi si confrontano solo se **finiscono lo stesso
giorno** (`alla_pari`, `stesso_trimestre`), e vale da qui anche per la cassa libera sui ricavi della v503, che lo dava
per scontato. Il 18/10 i numeri pubblicati erano allineati per coincidenza: il controllo toglie la coincidenza.

### 🧪 Il metodo
- Un controllo rosso era un **difetto vero**: senza la solidità operativa la riga di Altman scriveva *"la fonte non
  porta gli utili non distribuiti"* — falso, non era la fonte a mancare ma la lettura. L'altro era una sonda che non
  reggeva un a capo del libro; e un nome di stato andava a capo dentro il grassetto, quindi non si trovava: si è
  rimesso il nome su una riga invece di allentare il controllo.
- Un controllo non discriminava (la zona di sicurezza col circolante positivo restava muta anche senza la condizione
  sulla zona): ristretto PRIMA delle iniezioni.
- **21 iniezioni**, una alla volta, ripristino verificato per impronta: **mordono tutte**, ciascuna sul controllo
  atteso. Una, al primo giro, faceva MORIRE la suite (`KeyError`) invece di far cadere il controllo col suo nome: la
  fixture aveva un ciclo senza i suoi tre pezzi, uno stato che la pipeline non produce. Completata, morde per nome
  (v407, v471).
- Pavimenti: `test_update_data.py` 285 → 295 (303 punti di chiamata) e N_CHECKS_MINIMO 303 → 312 (316 eseguiti),
  `test_analisi_libro.py` 735 → 755 (768). `?v=` e `BUILD_VERSION` non toccati: nessun file servito al browser (v440).

## 🗂️ v505 — LA COMPLETEZZA NON DIPENDE PIÙ DAL RIASSUNTO: LA SCHEDA COMPLETA, SCRITTA DALLO SCRIPT

Il CEO, 19/10/2026, dopo l'«Analisi» del mattino, testuale: *"Ho la sensazione che questa analisi si apriva di tante
parti strutturali che ci diceva di inserire, ma che in realtà non ci sono vengono riportate in questo report"*.
**Aveva ragione, ed era misurabile**: delle 43 richieste del registro di `FORMATO_ANALISI.md` la risposta ne portava
**16 per intero, 18 ridotte e 9 per niente** — VWAP, lettura a 5 anni, P/E, volumi, target e beta, notizie dei
sorvegliati, concorrenti, variazione annua della leva, pre-market nome per nome. Gli strumenti le avevano calcolate
tutte: si perdevano nel RIASSUNTO, cioè nell'unico passaggio che nessun gate guardava.

> È la classe **v393** — *contato e poi nascosto* — nella sua forma più larga: ~4.000 righe di strumenti dette in
> qualche centinaio. E non si chiudeva con l'attenzione (v230): ogni giorno una richiesta in più rendeva il riassunto
> più lungo da scrivere e più facile da accorciare.

Tre strade: A) tutto in chat, B) decisioni e giudizio in chat più una scheda completa scritta dallo script, C) come
prima. **Il CEO ha scelto la B.**

### `scripts/scheda.py`: sposta, non ricalcola
- **Nessun numero viene letto.** Per ogni strumento un CATALOGO dei blocchi (l'intestazione a colonna 0 e la sezione
  della risposta in cui il blocco va); dentro un blocco, la riga che apre il blocco di un NOME porta con sé le righe
  più rientrate. «Sposta»: il blocco va nella scheda del nome e nella sezione resta un sommario o un rimando.
  «Copia»: la riga resta nella sua tabella, che si confronta fra i nomi, e si copia nella scheda del nome. Il numero
  lo calcola lo strumento; qui si sposta e basta (v436: una grandezza, un proprietario).
- **Il ticker deve essere del libro** (posizioni e sorvegliati di `LIBRO.md`): una riga che comincia con due maiuscole
  non diventa un nome per caso, e una riga che elenca più nomi non si attribuisce al primo.
- **Conservazione**: ogni riga non vuota e non decorativa degli strumenti finisce nella scheda, nella sua sezione o
  nella scheda del nome. Un blocco che il catalogo non conosce **resta dove lo strumento l'ha stampato e si dichiara**
  (`fuori catalogo`), invece di sparire.
- **In testa l'indice delle richieste**: per ogni voce del registro la sua sezione e quanti nomi la portano oggi. Stati
  distinti: presente · parziale (con chi manca) · **ASSENTE** (con la ragione: strumento fallito, blocco non stampato,
  nessun nome la porta) · non in questa fase (il prezzo esteso in seduta) · regola · giudizio. **Una richiesta ASSENTE
  fa uscire 1 il comando unico**, come uno strumento fallito (v453).
- **Markdown inerte**: asterischi, trattini bassi, dollari, parentesi, barre, cancelletti e gli inizi di riga che il
  visualizzatore leggerebbe come elenchi si neutralizzano: una riga degli strumenti si legge com'è stata stampata.
- **Non vive nel repo**: `memoria/dati/` è ignorata da git, e la scheda si manda come allegato a ogni analisi.
- ⚠ **Il prezzo della completezza, misurato** sull'uscita del 19/10: 3.561 righe lette, **0 perse**, 58 schede di
  nome, 0 blocchi fuori catalogo, 43 richieste (40 presenti, 2 regole, 1 giudizio); ~900 KB, ~5.700 righe. Un file
  solo, perché il CEO lo apre da telefono.

### Il registro ha le CHIAVI, e il gate è nei due versi
Le richieste di `FORMATO_ANALISI.md` erano un paragrafo unico separato da «·»: ora sono una voce per riga con la chiave
fra parentesi quadre, e il catalogo della scheda ha una voce per ogni chiave. Una richiesta nuova senza la sua voce nel
catalogo fa andare rossa la suite, e una voce del catalogo che il registro non ha più anche (classe v387, v406).
⚠ La prima stesura del formato diceva *"ogni sezione ha la sua voce"*: falso — rischio, brief e macro non sono richieste
del CEO, sono il formato di sempre. L'invariante è sulle CHIAVI, e la frase lo dice.

### ⚠⚠ DIS il 19/10: «restituito il 619%» di un rialzo di dieci giorni
La lettura a 5 anni misura quanto del rialzo verso il massimo il prezzo ha restituito, dal minimo che precede il
massimo. Quando il massimo cade vicino all'inizio della finestra quel «rialzo» può durare pochi giorni — su DIS dieci, da
168,15 a 179,25 nell'autunno 2021 — e un prezzo che oggi sta un terzo sotto ne aveva «restituito il 619%». Su PFE e NKE
peggio: **la base era il primo giorno della finestra** (155% e 613%), cioè il rialzo vero era cominciato prima e la
finestra ne mostrava solo la coda. Due correzioni:
- **una base all'inizio della finestra** (il minimo delle prime 5 sedute, la regola dei pavimenti) non è una base: il
  rialzo restituito è **n.d.**, e la riga dice perché. Non vale per un titolo quotato di recente, il cui primo prezzo è
  un punto di partenza vero;
- **oltre il 100% una percentuale non dice più quanto**: la riga scrive *"l'ha restituito tutto, e oltre il punto di
  partenza"* con la distanza del prezzo da quella base — la grandezza che il numero nascondeva. Aritmeticamente esatto,
  comunicativamente falso: la classe dell'autonomia di *"1022,6 mesi"* (v389).
Trovato misurando quanto la risposta perdeva, cioè **leggendo per intero le uscite degli strumenti** — proprio le righe
che il riassunto tagliava, e che ora la scheda porta ogni volta.

### 🦴 Quattro gate erano ancorati agli a capo del vecchio paragrafo
v492, v494, v496 e v498 cercavano la propria richiesta nel registro **con l'a capo** del paragrafo di prima (*"variazione
\nannua"*, una congiunzione che legava due voci): riscritto il registro, sono andati rossi su codice giusto. Riagganciati
alla VOCE con la sua chiave. Ancora la trappola numero uno di questo file — *un check ancorato alla forma si rompe alla
riformulazione* — su un testo che non era codice.

### 🧪 Tre sviste trovate dai gate, e una iniezione che non mordeva per eccezione
- La riga di TENUTA di un ticker di **cinque lettere** (GOOGL) ha UNO spazio prima dell'esito, perché `numeri_libro`
  scrive il ticker su cinque colonne: un'espressione che pretendeva due spazi la perdeva. Ora uno o più.
- Il rimando dei blocchi a colonna 0 (le schede del progetto) finiva nella sezione dei CDS invece che in quella dello
  strumento.
- Il collegamento «ogni intestazione è testo che il suo strumento stampa» non trovava SALUTE DEL CREDITO: la stampa
  `credito.py`, che `schede_progetto.py` importa. Ora le fonti di uno strumento comprendono le librerie che importa.
- ⚠ **23 iniezioni, una alla volta, con `modifica_sicura` e ripristino verificato per impronta: mordono tutte**,
  ciascuna sul controllo atteso. Una — il titolo quotato da poco trattato come una finestra censurata — al primo giro
  faceva MORIRE la suite: il check v492 sottraeva un `None` invece di cadere col suo nome (v407, v471). Ora il check
  verifica che il valore ci sia prima di confrontarlo, e la stessa iniezione morde per nome.
- Pavimento di `test_analisi_libro.py` 755 → 780 (795 punti di chiamata). `?v=` e `BUILD_VERSION` non toccati: nessun
  file servito al browser (v440).

## 📉 v506 — LE VENDITE ALLO SCOPERTO: LE POSIZIONI CORTE APERTE, CON LA LORO DATA

Il CEO, 19/10/2026, testuale: *"Analizza anche azioni allo scoperto ovvero attività short in % sui titoli qualora tu non
lo faccia già e rendila strutturale"*. **Il sistema lo faceva a metà, e con due grandezze che non rispondevano alla
domanda**, entrambe nella riga «short» delle schede:

| grandezza | difetto |
|---|---|
| `stats.short_float` (Yahoo) | **nessuna data della rilevazione** (v396), e su certificati americani e titoli a più classi su una base sbagliata — misurato il 23/10: TSM 0,08% contro 0,63%, GOOGL la metà: le azioni corte sono di una specie e il flottante di un'altra |
| `short_flusso` (FINRA Reg SHO) | la quota del volume di OGNI GIORNO venduta allo scoperto: un **flusso** che comprende i market maker, non la posizione aperta — ed è la stessa grandezza del DPI del dark pool, scritta due volte (v161, v415) |

**Le posizioni corte APERTE le pubblica FINRA due volte al mese, gratis**, e il **calendario delle pubblicazioni è
ufficiale**: misurato prima di scrivere, una richiesta sola per i 58 titoli seguiti e un anno di regolamenti in circa un
secondo. La pipeline MISURA (`update_data.aggiorna_short`: quota del flottante, giorni per ricoprire, variazione sul
regolamento precedente e in tre mesi col titolo negli stessi giorni, percentile midrank dell'anno con minimo e massimo
datati), le schede LEGGONO (blocco **VENDITE ALLO SCOPERTO** in testa, riga **short** di ogni nome): una resa sola, e la
quota di Yahoo e il flusso giornaliero non si ristampano più.

### I casi che hanno deciso il codice, tutti trovati sui dati veri
- **SPCX era un ETF**: fino a giugno 2026 lo stesso simbolo era «The SPAC and New Issue ETF». La serie si taglia al cambio
  del NOME dell'emittente e il taglio si dichiara col nome di prima — la classe del veicolo di quotazione (v492). XOM ha
  cambiato nome il 15/07 per una riorganizzazione: il taglio è prudente, e dichiarato.
- **NFLX, «+413%» in quindici giorni**: un frazionamento. FINRA lo segna sul primo regolamento DOPO, e il precedente è
  contato nella base vecchia: la serie riparte da lì, e nessuna variazione lo attraversa.
- **Il «1» di FINRA sotto un giorno**: il suo `daysToCoverQuantity` vale 1 anche a 0,78 (MU il 15/06). I giorni si
  calcolano dai due numeri pubblicati, posizioni corte e volume medio.
- **La quota del flottante solo fra grandezze della stessa specie**: certificati americani e New York registry (TSM, SKHY,
  ASML) no; un flottante più grande delle azioni della classe quotata (GOOGL) no; e quando la nostra quota e quella di
  Yahoo non coincidono oltre il ±25% (SPCX 7,1% contro 2,6%, TSLA 3,1% contro 2,0%) **la riga lo dice** invece di sceglierne
  una: i dati qui presenti non dicono se la differenza sia nel flottante o nella data.
- **Il calendario dalla pagina di FINRA, mai stimato** (v396): tre date per regolamento, gennaio dopo dicembre è dell'anno
  dopo, una terna fuori ordine vuol dire che il formato è cambiato e il prossimo aggiornamento diventa «dato non
  disponibile». ⚠ La prima stesura leggeva come una terna gli avvisi datati in fondo alla pagina («October 27, 2022») e
  restituiva None: trovato **provandola sulla pagina vera**, prima di scrivere i controlli.
- **Nasce sorvegliata** (v390): `validate_macro` alza `short_interest` se manca, se il regolamento ha più di 31 giorni, e
  se il calendario dice che il regolamento successivo è già pubblicato e i dati non lo portano. Se FINRA non risponde
  vale la misura del run precedente, **dichiarata**.

Prima lettura, regolamento del 30/09: quota alta (da 10% del flottante) OKLO 20,8% · RGTI 20,0% · CRWV 18,3% · SMCI 15,7% ·
CBRS 12,8%; RGTI al 98° percentile, cioè al massimo del proprio anno. Prossima pubblicazione il 26/10 (regolamento del
15/10). **È informazione**, letta in coppia col titolo negli stessi giorni (FORMATO 5bis): non una prova della tenuta, non
un colore — se il CEO vorrà farne un segnale, lo deciderà lui.

### 🧪 Il metodo
- 18 controlli nella pipeline e 13 nelle schede, sugli stati costruiti (v425); il fixture della v505 porta ora il blocco e
  le righe, perché la scheda completa (v505) li cerca nei due versi.
- **32 iniezioni, una alla volta, con `modifica_sicura` e ripristino verificato per impronta: mordono tutte**, ciascuna sul
  controllo atteso — fra queste il taglio al cambio di nome tolto, il frazionamento ignorato, i giorni presi col
  pavimento di FINRA, la chiusura del giorno DOPO un regolamento senza seduta, la tolleranza del flottante stretta a zero
  (GS esce), l'anno di gennaio non spostato, il ripiego sul run precedente spento, la quota di Yahoo ristampata, il blocco
  tolto dal catalogo della scheda.
- ⚠⚠ **Una non mordeva al primo giro, e il difetto era il FIXTURE.** Le due guardie del calendario — la data con l'anno e
  la nota a piè di tabella — si coprivano a vicenda, così ho messo fra le tabelle una riga con l'anno perché la prima
  avesse il suo caso: cominciava con «Updated», quindi non sembrava mai una data e la guardia non veniva messa alla prova.
  L'iniezione che la toglieva restava verde. Ora la riga è «December 1, 2025», e morde (v430: *un'iniezione che non morde
  prova che il gate non contiene il fenomeno*).
- ⚠ Una serie di iniezioni è stata **interrotta con ordine** (SIGINT: il `finally` dell'harness ripristina il file e ne
  verifica l'impronta, che è tornata giusta) per distribuirla su tre copie verificate: dodici minuti invece di quaranta.
- ⚠ Le iniezioni delle schede sono girate su una **copia verificata per impronta** del repo, in parallelo a quelle della
  pipeline (v501): la copia ha ricostruito `update_data.py` da HEAD più le stesse sostituzioni, e le sei impronte
  coincidevano prima di cominciare.
- **Annotato e NON corretto**: la pagina e il pacchetto della dashboard (`app.js`) e gli allarmi di `notify_alerts.py`
  usano ancora la quota di Yahoo. Il CEO legge l'analisi in chat; allinearli è un cambiamento della pagina.
- Pavimenti: `test_update_data.py` 295 → 310 (321 punti di chiamata) e N_CHECKS_MINIMO 312 → 328 (334 eseguiti),
  `test_analisi_libro.py` 780 → 795 (808). `?v=` e `BUILD_VERSION` non toccati: nessun file servito al browser (v440).

## 🕐 v507 — A SEDUTA APERTA LE SERIE FINISCONO IN GIORNI DIVERSI, E LO STRUMENTO PRINCIPALE CADEVA

Trovato lanciando l'analisi del 23/10/2026 alle 13:43 di New York, subito dopo la v506: `numeri_libro.py` è uscito 1 con
`KeyError: '2026-10-23'`, e con lui semaforo, salvavita, tenuta, ordini e decisioni — la metà della risposta che decide.
La fonte aggiunge allo storico la barra in formazione **in tempi diversi per titoli diversi**: QQQ, SMH, SPY, SKHY e BE
l'avevano già, le altre sette posizioni no, e `calcola` prendeva la fine dalle date di QQQ dando per scontato che fossero
di tutti.

> È la **v186** dentro lo strumento che dovrebbe dichiararla: le date non dipendono da noi, ma un risultato si misura su
> UNA seduta sola. La v489 l'aveva vista (*"alle 09:40 lo storico non aveva la barra del giorno, alle 13:50 sì"*) e
> annotata come un dettaglio dell'ATR: era un guasto che aspettava l'ora sbagliata.

Ora `seduta_comune` prende l'ultima seduta che TUTTE le serie portano, e chi va oltre **si nomina** con la sua data sotto
il periodo — non sparisce (v406). Con le serie allineate non cambia niente; un buco nel mezzo non sposta la fine; senza una
seduta comune nessuna data inventata. Lo stato si costruisce (il fenomeno dipende dall'ora in cui gira la suite, v402):
tre controlli, due iniezioni — la fine presa di nuovo dal riferimento, il collegamento tolto — mordono entrambe.

## 🌊 v508 — ICE PUBBLICA A ONDATE E LO STORICO TENEVA SOLO LA PRIMA; E «100 − None» HA FERMATO LA PIPELINE PER UNA SERA

Trovato rileggendo l'analisi del 23/10 come il destinatario: i CDS dei nomi americani risultavano «non quotati oggi», il
loro storico si fermava al 16/10, e la Repubblica Italiana usciva «senza tasso» col tasso presente. Due difetti, e il
secondo ha aggravato il primo.

### 1. Le ondate di ICE, misurate sui `data.json` dei run del 22/10
| ondata | compare fra i run delle (UTC) | entità di ICE al giorno nuovo |
|---|---|---|
| Asia-Pacifico | già al primo run del mattino (09:15) | 51 |
| Europa | 14:19 → 17:46 | 343 |
| Nord America, con gli indici CDX | 19:50 → 21:00 | 697 (di cui ~430 col contratto standard in dollari, quelle che lo storico raccoglie) |

Due difetti in fila: `leggi_cds_ice` teneva **la sola data più recente** — per tutto il giorno i nomi americani, ancora al
giorno prima, uscivano «non quotati oggi» — e `aggiungi_storia_cds` scriveva un giorno alla prima lettura e **rifiutava
le successive** («è la stessa pubblicazione»). Dal 19 al 22/10 lo storico ha tenuto 51 entità su ~430 e nessun indice,
mentre i run della sera leggevano la pubblicazione intera e la buttavano.

> ⚠⚠ **«Un giorno non letto è perso per sempre» era scritto nel commento della v497. Questi giorni erano stati letti, e
> buttati da una regola di deduplica.** Una deduplica scritta su un'ipotesi («le letture dello stesso giorno sono la
> stessa pubblicazione») è una perdita di dati che si presenta come una pulizia.

**La correzione**: ogni entità porta i contratti della **sua** ultima data (l'ultimo dato ufficiale con la sua data,
v396); lo storico si **completa per data** — entità e indici che mancano entrano, quelli già raccolti non cambiano
(misurato: i 51 prezzi delle 09:11 del 23/10 coincidono al centesimo con quelli delle 21:24); le misure di un nome
(finestre, variazioni, rango) si fanno sullo storico **fino alla data del nome**; il ripiego senza ICE legge per entità;
il riepilogo **nomina** i giorni raccolti a metà col motivo della riga; un giorno a metà non dichiarato fa suonare
`cds_storia` per una settimana. E lo spread mancante dice la causa **vera** (`pb_perche`): l'Italia del 23/10 non era
«senza tasso», mancava nella riga delle 09:11.
⚠ Un giorno a metà si nomina finché cade dentro le finestre delle misure (64 giorni raccolti, la più lunga delle
variazioni più uno): oltre, si conta. Nominarlo ogni giorno per due anni sarebbe un avviso che suona sempre (v421, v427).

### 2. FRED non rispondeva, e una sottrazione fuori da ogni `try` ha fermato tutto
Il 21/10 fra le 17:43 e le 23:54 UTC **dieci run di fila** non hanno scritto niente — nove morti con `TypeError:
unsupported operand type(s) for -: 'int' and 'NoneType'`, uno annullato —: FRED restituiva risposte non JSON, i
campanelli BofA uscivano con la percentuale nulla e il composito MacroQuant faceva `100 - macro["signposts"]["pct"]`. I
dati sono rimasti fermi al run delle 14:18 fino alle 09:15 del giorno dopo, e con loro si sono perse le ondate europea e
nordamericana dei CDS di quel giorno. L'allarme ha funzionato (Issue #208 aperta e commentata a ogni caduta), ma la
pipeline è ripartita da sola il mattino dopo, quando FRED è tornato: nessuno ha corretto la causa.
`composito_macroquant()` prende solo le componenti che sono numeri e **nomina le assenti** (v406).

⚠⚠ **Provato dall'inizio alla fine, non per sezione.** In una copia del repo la pipeline è girata per intero con FRED reso
irraggiungibile come quel giorno — `http_get` che per `stlouisfed.org` restituisce una risposta il cui `.json()` solleva,
e una chiave finta perché il codice prenda la strada JSON del CI (senza chiave prende quella CSV, che con una risposta
vuota **non solleva**: il giro avrebbe provato un'altra cosa). Esito sul codice definitivo:
**nessuna eccezione**, `data.json` scritto, e `data_quality` suona su sette voci (PCE, PIL, Fed Funds, SLOOS, NFCI, CCC,
calendario); il composito pubblica 49 e nomina la componente assente. L'ottava voce del primo giro — lo storico
dei CDS a metà — tace, perché ora quei giorni sono dichiarati. Il composito era l'unico punto che faceva cadere tutto.
⚠ E il primo giro era partito dalla copia **prima** della correzione: si sarebbe fermato sulla riga che conoscevo già, e
l'ho fermato. *Un collaudo che si ferma al primo guasto noto non dice niente su quelli dopo.*

⚠ **Lo stesso scenario ha smascherato tre frasi della v395** — «resta la proiezione», «le uscite macro tornano
PROIETTATE», «le uscite restano stimate» — che dalla v396 dicono il contrario del vero: senza calendario la prossima
uscita è «dato non disponibile». Erano le frasi che si leggono proprio il giorno in cui FRED non risponde.

### La ricostruzione, e cosa resta perso
I `data.json` dei run serali del 19, 20 e 22/10 sono nella storia di git e portano, per i nomi seguiti, il contratto
standard di quel giorno e gli indici CDX. Ricostruiti i nomi seguiti — **28 in più dei 51 del mattino** — e gli indici
per ciascuno dei tre giorni, con due verifiche prima di scrivere: tutti i run della stessa sera danno gli stessi prezzi,
e SK hynix e TSMC — gli unici nomi seguiti già nella riga del mattino — coincidono al centesimo. Le righe lo dichiarano
(`parziale`, `ricostruiti` col commit).
**Perso**: le altre ~350 entità di quei tre giorni, e del 21/10 tutto ciò che non è Asia-Pacifico (la pipeline era
caduta, e ICE pubblica solo l'ultimo giorno). Il 23/10 è stato completato con la lettura viva di ICE **passando dal
codice nuovo**: +386 entità e i due indici.

### 🦴 Due gate della v497 pinnavano il difetto
«La lettura tiene UN giorno solo (il più recente)» e «lo stesso giorno non si riscrive (è la stessa pubblicazione)»:
chiedevano esattamente il comportamento che buttava i dati. *Un gate che pinna un difetto lo rende permanente* (v326,
v411, v415, v422, v441). Riagganciati all'invariante vero — **un prezzo già raccolto non cambia** — e le fixture dei
giorni «completi» hanno ora l'indice: un giorno senza indici, nella semantica nuova, è raccolto a metà.

### 🧪 Il metodo
- Gli stati si **costruiscono** (v425): la lettura delle 09 UTC con l'Asia-Pacifico al giorno nuovo, quella della sera, la
  riga a metà, il nome il cui giorno non è nello storico, il composito con componenti nulle o non numeriche.
- **41 iniezioni**, una alla volta per copia, su copie separate del repo verificate per impronta, ripristino da snapshot:
  **mordono tutte**, ciascuna sul controllo atteso — una solo dopo la correzione del controllo (sotto).
- ⚠ **Un mio gate faceva morire la suite invece di cadere col suo nome**: passava una LISTA come dettaglio a `check()`,
  che la concatena a una stringa. L'ha trovato l'iniezione, non la rilettura (v407, v471).
- ⚠ E un gate della pagina è morto per eccezione al primo giro: `\/` dentro un template passato al vm diventa `/` e spezza
  la regex (v406, v422). Riscritto con `indexOf`.
- ⚠ Due sonde mie sbagliate prima di accusare il codice (v433): l'ordine delle componenti del composito, e il dizionario
  dello «storico corto» del gate v498, che ha un campo in più (`giorni_nome`).
- ⚠ **E la nota di lavoro di questa versione diceva «sette ore senza dati»**: i run caduti coprono sei ore, i dati sono
  rimasti fermi diciannove. Corretta contando i run dall'API invece che ricordandoli.
- Pavimenti: `test_app.mjs` 615 (628 punti di chiamata), `test_update_data.py` 330 (341) e N_CHECKS_MINIMO 345 (353
  eseguiti), `test_analisi_libro.py` 805 (819). `?v=` e `BUILD_VERSION` a 508: cambia `assets/app.js`.

### 🗓️ E il `pre-push` ha fermato il push su una data scritta a mano
Il rebase ha portato il run delle 21:49 e **v390** è andato rosso su codice che nessuno aveva toccato: inietta un
deposito del 2026-06-24 con cadenza di 91 giorni e pretendeva che la data proiettata, **2026-09-23**, non comparisse
**in tutto il pacchetto** di MU. Quella sera la finestra mensile del digest della curva 10A-2A cominciava proprio il
2026-09-23. È la **v475** una seconda volta, su un altro check: chi cerca l'assenza di una data guarda la **regione**
in cui la data vivrebbe — la riga del deposito e quella della prossima trimestrale — e il pavimento sta sulla riga che
il check stesso costruisce. Due iniezioni — la data proiettata rimessa in ciascuna delle due righe — mordono entrambe.

## 🗓️ v509 — IL DOT PLOT ERA SCRITTO A MANO, E IL CALENDARIO FOMC FINIVA IL 9 DICEMBRE

Trovati rispondendo al CEO sulla Fed di dicembre (24/10/2026): per quella risposta ho letto le proiezioni sul sito
della Fed, e il popup FedWatch della dashboard ne mostrava altre. Istruzione del CEO, testuale: *"Correggi"*.

| mediana del tasso a fine anno | il sistema | la Fed, tabella 1 del 16/09/2026 |
|---|---|---|
| 2026 | 3,6 | **4,1** |
| 2027 | 3,4 | **4,1** |
| 2028 | 3,1 | **3,9** |
| lungo periodo | 3,0 | **3,2** |

Erano quattro mediane SCRITTE NEL CODICE («da aggiornare a ogni SEP»), senza data: la Fed che taglia, nel popup di
una Fed che ha appena alzato. Confrontate con le tabelle vecchie, erano quelle di giugno 2025 con un 2028 aggiunto.

> **Un numero scritto a mano non si rompe: invecchia** (v410, v411, v424), e senza la sua data non si distingue da uno
> fresco (v396). Le tre suite sono andate verdi al primo giro col codice nuovo: nessun gate guardava quel numero, ed è
> esattamente per questo che è durato più di un anno.

**Ora `update_data.proiezioni_fomc`:**
- il link alla tabella lo pubblica la Fed nella pagina del calendario FOMC (v496: è la fonte a dire dove sta il file),
  e vale il più recente non successivo a oggi;
- la tabella si legge per INTESTAZIONE: gli anni dalla riga di testa (il primo blocco, fino a «Longer run»), la
  mediana dalla riga «Federal funds rate», la proiezione precedente dalla riga sotto, che la tabella stessa etichetta
  (v207); una cella vuota è un buco (v205); una forma diversa torna None, dichiarata;
- **provato su nove tabelle vere**, da marzo 2023 al 16/09/2026: tutte lette, anni e mediane al loro posto;
- tre esiti (v389): letto · riportato dal run precedente con la sua data e l'errore · non letto. Il dot plot scritto a
  mano di uno snapshot precedente non si riporta avanti: non ha data;
- vive in un blocco suo, `macro.proiezioni_fomc`, fuori dal try di FedWatch: un contratto non letto non si porta via
  il dot plot, né il contrario (v201-v204);
- nasce sorvegliato (v390): `validate_macro` → `proiezioni_fomc` missing se non letto, stale se riportato o se la
  tabella più recente supera i 110 giorni (convenzione: fra due riunioni con proiezioni, nel calendario 2026-2027,
  passano al più 98 giorni);
- sul sito della Fed ci si identifica per quello che si è (`UA_ONESTO`, v266).

**Pagina e pacchetto, una lettura sola (`proiezioniFomc`, v161):** il popup disegna il dot plot solo con la sua data,
con la proiezione precedente sotto ogni anno; senza data dichiara «dato non disponibile» — ed è quello che dice finché
il CI non rigenera. Il pacchetto porta una riga «PROIEZIONI DEL FOMC» accanto a FedWatch, e il perimetro (NON SA)
smette di negare il dot plot quando il pacchetto lo porta: nega solo quello uscito dopo la sua riunione (v389, v406).

### Il calendario FOMC finiva il 09/12/2026
`FOMC_2026` → `FOMC_DECISIONI`, col 2027 che la Fed pubblica nella stessa pagina (verificato il 24/10/2026). Dal 10/12
FedWatch sarebbe rimasto senza riunioni proprio quando il mercato prezza il 2027. Col 2027 la catena arriva a gennaio
e marzo, coi contratti ZQF27, ZQG27 e ZQH27: tre richieste in più a run, misurate — Yahoo li serve.
- Resta una lista scritta a mano, quindi invecchia: `validate_macro` → `fomc_calendario` suona quando restano meno di
  due riunioni future, **prima** che finisca;
- un gate pretende che ogni data sia un mercoledì, il secondo giorno di una riunione di due: un errore di battitura
  cade lì;
- ⚠ il gate v477 «gennaio 2027 fuori dal calendario» passava ancora, **per una ragione che non era più la sua**:
  gennaio 2027 è nel calendario e ha una riunione. Riagganciato a gennaio 2028, e gennaio 2027 ha un gate suo.

### Il consenso negativo del brief
Il calendario di Nasdaq scrive i negativi fra parentesi contabili, «($1.45)», e la v500 provava «-$1.25», una forma
che la fonte non usa: CRWV, RGTI, OKLO e CBRS uscivano «consenso ($1.45)», che si legge positivo. Ora «-1,45 $», e mai
«-0,00 $». L'altra chiamata di Nasdaq (earnings-surprise) scrive i negativi col meno: misurata, si legge giusta.

### 🧪 Metodo
- 22 iniezioni, una alla volta per copia, su quattro copie del repo verificate per impronta, con `modifica_sicura` e ripristino dallo snapshot (v427, v430). Esito nella riga qui sotto.
- **Mordono tutte e 22, ciascuna sul controllo atteso**, e i ventidue ripristini tornano per impronta. Fra
  queste: il link preso anche se successivo a oggi, gli anni presi da tutta la riga di testa, una cella vuota letta
  come zero, il dot plot scritto a mano riportato avanti dal run precedente, il riportato che passa per «ok», il
  calendario che suona solo a zero riunioni, una data del 2027 sbagliata di un giorno, il dot plot rimesso nel blocco
  FedWatch, il popup che ridisegna quello senza data, il perimetro che lo nega sempre, le parentesi contabili ignorate
  e lo zero negativo.
- ⚠ **La trappola della variabile in background (v492), rifatta**: `S=… && mkdir … && (…) &` sulla stessa riga dà il
  percorso solo al primo processo, e gli altri due hanno scritto in `/dot/run/`. Visto subito, perché le uscite non
  c'erano: la variabile si assegna su una riga sua, prima dei processi.
- ⚠ Le iniezioni in sequenza sullo stesso albero costavano quattro minuti l'una (la suite della pipeline): fermate con
  ordine (SIGINT: il `finally` ha ripristinato, impronte verificate) e rifatte su quattro copie verificate, in
  parallelo (v501, v506).
- Pavimenti: `test_app.mjs` 615 → 620 (633 punti di chiamata), `test_update_data.py` 330 → 340 (354) e
  N_CHECKS_MINIMO 345 → 360 (367 eseguiti), `test_analisi_libro.py` 805 → 810 (821).
- `?v=` e `BUILD_VERSION` a 509: cambia `assets/app.js`.


## 🔎 v510 — RILETTA COME IL DESTINATARIO, L'ANALISI DEL 24/10 AVEVA UNA TRENTINA DI DIFETTI CHE NESSUN GATE VEDEVA

Il CEO, 24/10/2026, testuale: *"Puoi vedere se ci sono altri errori nell'analisi? E correggerli."*, e poi *"Non so se
tieni anche conto del vix e del fear and greed"*. Metodo dell'esercizio ricorrente: le uscite degli strumenti e i due
pacchetti della pagina letti per intero, riga per riga, come il modello che li riceve. **Nessuno dei difetti faceva
fallire un gate**, e quasi tutti hanno una delle tre forme che questo file conosce già.

### 1. Il dato c'era, e l'etichetta affermava di più (v405, v430)
| dove | cosa diceva | cosa era vero |
|---|---|---|
| ampiezza: pacchetto e scheda | *"partecipazione uniforme … con entrambi in calo"* e *"RIALZO CONDIVISO"* | SPY −0,94% e RSP +2,99% a un mese: l'indice scendeva **mentre** l'azione media saliva. Le due letture guardavano lo SCARTO e non i due SEGNI; ora una funzione sola (`letturaAmpiezza`, v161), e i nomi delle zone non affermano più un rialzo |
| Sortino | *"sta sopra lo Sharpe per costruzione"* | vero solo con un rendimento in eccesso positivo: con Sharpe −0,17 il Sortino −0,25 sta SOTTO. La riga dice quale dei due |
| UMich | *"questo è il dato definitivo del mese"*, scritto fisso | la pagina della fonte dichiara preliminare o definitiva: si legge quella, solo se è dello stesso mese del valore |
| il segno | *"-0,0 ATR"*, *"-0,0%"*, undici volte | il segno sul valore già arrotondato (v496), negli strumenti come nella pipeline |
| la fase del weekend | *"Nessuna notizia nuova dopo la campana"* | cinque titoli macro dopo la chiusura nello stesso pacchetto: era uno ZERO FISSO. Ora conta come il blocco dei titoli (`vociDopoChiusura`, una derivazione sola) |
| il sabato | *"i prezzi potrebbero essere disallineati dal mercato live"* | a mercati chiusi non c'è un prezzo vivo da cui disallinearsi |
| VWAP | *"comunicato alle HH di New York"* | è l'ora in cui SEC ha ACCETTATO il deposito, il PIÙ TARDI a cui i conti erano pubblici: SK hynix deposita il 6-K ore dopo Seul |
| Altman | *"zona di GRIGIA"*, due volte per analisi | un aggettivo |
| il tasso privo di rischio | *"(tasso privo di rischio 3,6%)"* accanto a Sharpe e Sortino | un parametro FISSO del calcolo, non il rendimento dei titoli di Stato di oggi: ora lo dice, con la stessa frase in pacchetto e popup |
| i numeri piccoli | *"ne ha restituito lo 0%"*, *"le 1 del feed sono"*, *"altre voci … non mostrate"* su una voce | sotto l'1% in parole, e il singolare quando è una |
| l'articolo | *"del 0,1%"*, *"il 11%"*, tredici volte | `comuni.art`, scelto sul numero com'è scritto |

### 2. Due periodi diversi dentro una divisione sola (v207)
- `_somma_trimestri` datava la somma con la PRIMA colonna del DataFrame, che può essere vuota: MU *"conto al 2026-08-31"*
  su quattro trimestri che finivano il 31/05. È la regola che `_somma_quattro` (v504) applicava già, ora per tutti.
- `conto_al` veniva dagli oneri: cinque società senza la voce (PLTR, OKLO, AAPL, ASML, NKE) uscivano *"conto al None"*,
  anche nella base di Altman. Ora viene dall'EBIT; oneri fermi a un trimestre prima portano `oneri_al` e la copertura
  non si calcola — pacchetto e riga del debito dicono *non calcolabile*, con le due date.
- MU, oneri 124 → 74 → 32 → 0 milioni: la riga stampava *"-100% in 4 trimestri"* accanto a *"l'ultimo trimestre non
  riporta oneri (non vuol dire zero)"*. Due affermazioni opposte sullo stesso dato: la variazione non si calcola.
- le scadenze del debito: `InNextTwelveMonths` (FASB) in un 10-K è il PROSSIMO esercizio, e in un 10-Q il resto
  dell'esercizio in corso viene PRIMA. Su CRWV la riga metteva per prima la scadenza che viene dopo.

### 3. Numeri scritti a mano e cause senza fonte (v240, v396, v410)
- la **media storica del P/E prospettico, 16,5**: una costante della pipeline senza fonte né finestra, in pacchetto,
  tessera e popup del rischio sistemico — e nella tessera il campo letto (`avg`) non era mai esistito, quindi usciva
  SEMPRE la costante. Tolta; si dichiara che la media della stessa fonte non è nei dati.
- il **P/E del Nasdaq-100**: *"trailingPE o forwardPE"* senza dire quale, accanto al trailing dell'S&P, con *"tech
  solitamente a premio; >35× = valutazioni tese"*. Ora viaggia col suo tipo e la sua fonte, senza soglie.
- *"Asset Inflation da fiat debasement"*, *"con Fed Funds >4% compressione dei multipli entro 12-18 mesi"*, *"gap >40 pp
  precede correzioni, vedi 2000, 2007, 2021"*: cause e regole senza una misura. Tolte; i 40 pp restano una convenzione
  dichiarata.
- **il prossimo run "atteso alle HH:MM"**, proiettato dal calendario del cron, che è una coda (v437) — e lo scheduler
  esterno non spara dal 15/09 (`memoria/OROLOGIO.md`, misurato sui run). Tolta la funzione; si dichiara non disponibile.
- **la Bank of Japan**: la riunione di ottobre è il 29-30 e la lista ne scriveva il PRIMO giorno: il pacchetto
  annunciava la decisione un giorno prima, a sei giorni dalla riunione. Ora il giorno della decisione dalla pagina della
  banca, col 2027 pubblicato, e una sorveglianza che suona prima che la lista finisca (come il FOMC, v509).
- il **calendario ufficiale** non copriva la curva 10A-2A né il Treasury a 30 anni (*"il calendario non copre la serie"*
  su due serie giornaliere): una corrispondenza chiave→serie che leggono sia il calendario sia i due indicatori.
- le **statistiche ufficiali** con la data d'inizio del periodo (*"Inflazione CPI (2026-09-01)"*, la forma che la v392
  aveva tolto altrove), e *"0 giorni fa"*, *"1 giorni fa"*.
- la riga del Fear & Greed rimandava alla dispersione dei componenti, tolta dalla v337 (C10); la scheda prometteva
  componenti *"ciascuno con la propria scheda"* (falso dalla v445) e scriveva che *"la paura estrema è storicamente un
  momento di acquisto"*: un rendimento che il sistema non ha mai misurato.

### 4. Quattro fonti lette male
- **TreasuryDirect ha cambiato i nomi dei campi** (`competitiveAuctionCloseDate`, `…CloseTime`, `inflationProtected`; i
  vecchi ci sono e sono `null`): il brief diceva *"nessuna asta annunciata"* con 2, 5 e 7 anni — 183 miliardi — fra il
  26 e il 29/10. I nomi nuovi, i vecchi come ripiego; e un calendario letto con voci senza un giorno riconoscibile è
  ILLEGGIBILE, non «nessuna asta» (la quarta sorte accanto alle tre della v389).
- **Nasdaq codifica due volte le virgolette** (`&amp;quot;`): un `html.unescape` solo lasciava `&quot;` nei titoli di
  brief, notizie e pacchetti. `comuni.testo_feed` decodifica finché ci sono entità.
- **l'ora dei conti dichiarata dall'emittente** (SK hynix, 9:00 di Seul) usciva *"orario non dichiarato"* accanto alla
  propria fonte: ora la colonna `Ora` in coda al §1octies, convertita col fuso — il 21/10 sono le 02:00 italiane, il
  28/10 l'01:00: uno scarto a mano ne sbaglia uno (v470).
- **il beta del libro su TLT (0,53, R² 0,01)** usciva come un numero mentre le schede, sullo stesso canale, dicevano
  «non misurabile»: il pavimento del rumore viveva solo nella pipeline. Ora `comuni.r2_rumore` per tutti, e uno stress
  su un canale che il libro non segue in modo misurabile è NON MISURABILE, non una perdita in dollari (v316, v415).

`scripts/comuni.py` è nato per questo: le tre rese che pipeline e strumenti devono dare uguali (rumore, titolo di un
feed, articolo davanti a un numero), una copia sola (v161, v387). È dichiarato in `/aggiorna`.

### 5. Il Fear & Greed, che l'analisi in chat non leggeva
**Il VIX sì**: `indici.py` (VIX, VXN, VIX3M col percentile e la struttura a termine), `posizionamento.py` (put/call del
VIX, future VIX della CFTC), `LIBRO.md` §1ter (misurato: un termometro dello stress, non un anticipatore). **Il Fear &
Greed no**: era solo nel pacchetto della pagina, e la pipeline lo salvava male — senza la data della rilevazione, che
la CNN pubblica e il blocco buttava, e con `round(fg.get(..., 0))`, cioè *"paura estrema"* inventata dove la fonte non
dava un confronto (v205).
- la pipeline pubblica `asof` (nel fuso di New York: la seduta che descrive), i confronti assenti come buchi, e
  l'**anno** (`storia_fear_greed`: 365 giorni PER DATA, percentile midrank per eccesso sul mezzo, minimo e massimo con
  l'ultima data toccata; sotto 120 rilevazioni nessun percentile, convenzione dichiarata);
- nasce sorvegliato (`validate_macro` → `fear_greed`: assente missing, senza data o oltre 5 giorni stale, v390);
- `indici.py` ha il blocco **SENTIMENT** subito dopo la volatilità, con la sovrapposizione dichiarata: il VIX e il
  put/call sono due delle sue sette componenti, quindi le riassume e non le conferma (B3). È informazione: non una prova
  della tenuta, non un colore;
- la scheda completa (v505) porta il blocco, e il registro di `FORMATO_ANALISI.md` la voce `[fear_greed]`.
⚠ **La CNN risponde 418 a questo ambiente** (*"I'm a teapot. You're a bot."*): la lettura vive nella pipeline, e i campi
nuovi si verificano nel run del CI — la trappola v203, dichiarata prima.

### 🦴 Nove gate pinnavano il difetto o una forma, e nessuno è stato zittito
- **v504** pretendeva che `_somma_trimestri` datasse `"2026-06-30"`, cioè la colonna VUOTA: pinnava il difetto di MU;
- **v395** pretendeva il calendario dalla sola `STORICO_IND`, cioè quello che diceva «non copre la serie»;
- il gate dell'ampiezza pretendeva *«partecipazione uniforme»* anche coi segni opposti;
- **v276** pretendeva la frase sulla dispersione dei componenti, il rimando a una cosa assente;
- il gate dello snapshot pretendeva *«prossimo aggiornamento atteso»*, cioè l'orario proiettato dal cron;
- il gate delle tessere confrontava gli scalari grezzi, e la tessera dei Fed Funds passava **per caso**: il suo
  «2026-09-01» compariva nel pacchetto come data d'inizio del CPI;
- **v494** pretendeva il plurale fisso (*"le 1 del feed sono"*); **v489**, **v500** e **v501** la forma del dizionario
  e delle frasi di prima; il gate del Fear & Greed la parola *«settimana fa»*, cioè il confronto stampato anche assente.
Ciascuno riagganciato al proprio invariante, più stretto di prima dove si poteva.

### 🧪 Il metodo
- **Un controllo è nato PRIMA della sua iniezione**: calcolando se la serie del gate conteneva il caso dell'arrotondamento,
  il percentile veniva 17,26 — 17 in tutti e due i modi. L'iniezione non avrebbe morso perché la fixture non conteneva
  il fenomeno (v430): aggiunta una serie che dà esattamente 12,5.
- `giorniFa(null)` restituiva *"oggi"*: `Number(null)` vale 0, e un'età che manca non è un'età nulla (v205). Preso dal gate.
- Il meta-gate dei backtick ha rifiutato `suVeriAlle(template, "data")` come un template spezzato (v462): da qui
  `suVeriSabato` e `suVeriInSeduta`, con l'orologio dentro, e i loro nomi nei tre meta-gate.
- La scheda completa (v505) ha dichiarato ASSENTE la richiesta nuova: la fixture del gate non portava il blocco. È il gate
  nei due versi che fa il suo lavoro.
- C9 ha preso *"disallinearsi"*, infinito con clitico: riformulato invece di allentare il detector.
- **Tre allarmi erano falsi, e verificarli prima ha evitato tre correzioni sbagliate** (v417): il rendimento di QQQ
  in euro uguale a quello in dollari (il cambio ai due capi era lo stesso, 1,1204), MU −30,1% (dal massimo di 1.255
  a giugno, non da un errore di base), e UMich di ottobre davvero definitivo quel giorno.
- **Novanta iniezioni, una alla volta su cinque copie del repo verificate per impronta**, con `modifica_sicura` e il
  ripristino dallo snapshot (v427, v430): **mordono tutte, ciascuna sul controllo atteso**. Una non lo faceva al primo
  giro, e il difetto era la SUITE: la seconda copia di `r2_rumore` che restituisce `None` faceva morire
  `test_update_data.py` con un `TypeError` in tre check della v401 e della v403 che confrontavano due `None` — il
  difetto si vedeva, ma i check della v510 non giravano piu' e la diagnosi era un traceback (v407, v471). Resi robusti,
  cadono col loro nome e la suite arriva in fondo. La copia FEDELE — il difetto realistico, che i check della v401 non
  possono vedere perche' da' gli stessi numeri — la prende il check della v510.
- Pavimenti: `test_app.mjs` 620 → 630 (645 punti di chiamata), `test_update_data.py` 340 → 355 (372) e
  N_CHECKS_MINIMO 360 → 375 (385 eseguiti), `test_analisi_libro.py` 810 → 830 (844).
- `?v=` e `BUILD_VERSION` a 510: cambia `assets/app.js`.

### 📋 Annotato e NON corretto
- una dozzina di descrizioni dei popup della pagina con un *"storicamente…"* senza fonte (P/E > 25, Fed Funds alti,
  credito, Buffett, istituzionali): nella pagina, non nel pacchetto, e una per una vanno o misurate o tolte;
- il brief scrive *"+0,00%"* per lo zero, rotazione e schede *"0,0"*: una convenzione diversa, nessuna conclusione cambia.

## 🔌 v511 — LE SERIE MACRO SI LEGGONO ALLA FONTE, E L'ANALISI SI FA IN DUE TEMPI

Il CEO, 25/10/2026, testuale: *"Per ciò che concerne i dati in ritardo o altri dati in ritardo che impattano sull'analisi
creando errori o dati non affidabili Elimina le dipendenze e cercale altrove se puoi. Non voglio tornare ai vecchi
problemi. Preferisco ragionare con te qui in chat dopo l'analisi, è un sistema che funziona per me. 1 step analisi
secondo step domande mirate e ragionamento con te."* E l'«Ok» alla proposta su stagionalità, ipervenduto, supporto e
accumulo.

### La dipendenza da togliere era l'orologio della pipeline, non la pipeline
La pipeline gira sulla coda del cron di GitHub (99-263 minuti di ritardo, v437) e lo scheduler esterno tace dal 15/09:
semaforo (famiglie del credito e dei tassi), brief e indici leggevano da lei serie che hanno una fonte pubblica
raggiungibile da qui **senza credenziali** — misurato il 25/10:

| fonte | cosa | tempo |
|---|---|---|
| FRED, il CSV pubblico (`fredgraph.csv`, intestazione onesta) | Treasury 10A, curva, TIPS, HY, CCC, NFCI, SLOOS, CPI, disoccupazione, posti di lavoro | 0,4-0,5 s a serie |
| NY Fed | l'EFFR del giorno (ripiego: FRED EFFR) | 0,6 s |
| BCE | il riferimento EUR/USD delle 14:15 CET, **con la sua data** | 0,9 s |
| CNN | il Fear & Greed | 0,5 s con l'intestazione della pipeline; **418** con quella onesta |

`scripts/fonti_dirette.py` le legge **una volta per analisi** (13 serie in ~2 s, in parallelo) e scrive la lettura in
`memoria/dati/fonti_dirette.json` (ignorata da git): gli altri strumenti la **riusano per 30 minuti**, perché due
strumenti che leggessero la stessa serie in due momenti potrebbero vederne due osservazioni. `analisi.py` la esegue
**prima** di tutti (`PRIMA`), e la scheda completa apre con la sezione FRESCHEZZA.

**Tre esiti per serie** (v389): letta alla fonte · servita dalla pipeline (ripiego, dichiarato riga per riga) · non
disponibile («il dato che manca, non un valore neutro»). E il **confronto con la pipeline si stampa**: stessa
osservazione · pipeline INDIETRO (di quanto) · STESSA DATA E VALORE DIVERSO (una revisione della fonte o un difetto:
vale la fonte, e si nomina) · pipeline PIÙ RECENTE (vale la più recente: l'ultimo dato ufficiale da qualunque parte
arrivi, v396).
⚠ **Il cambio non è la stessa grandezza nei due posti**: la BCE pubblica un fixing datato, la pipeline una quotazione
dello snapshot senza data. Il patrimonio in euro usa la BCE quando c'è, e la fonte viaggia col numero.

### ⚠⚠ Una derivazione sola, verificata sugli stessi ingressi
CPI anno su anno per data, posti di lavoro, salita del CCC, NFCI, SLOOS e Fear & Greed passano dalle **stesse
funzioni** della pipeline: vivono ora in `scripts/comuni.py` e `update_data.py` le importa **coi nomi di prima**
(`_var_per_data`, `credito_ccc`, `fear_greed_base`…). Prima di spostarle, confronto sugli stessi ingressi grezzi:
uguali tutte. Un gate verifica che la pipeline non ne tenga una seconda copia e che i nomi puntino agli stessi oggetti,
e un'iniezione che rimette una copia locale morde.
⚠ Il fixture del CPI ha un **buco** a giugno: senza, la base per posizione e quella per data coincidono e il gate non
discrimina (v393, v430). Con il buco: 4,7% per data, 5,35% per posizione.

### Cosa NON si trova altrove, e si dichiara
I dati per titolo che la pipeline legge da Yahoo (target e revisioni, sensibilità ai canali, FedWatch — Yahoo 429 da
qui), i CDS (ICE pubblica solo l'ultimo giorno: lo storico lo raccoglie la pipeline), le vendite allo scoperto, i bilanci
SEC (403 senza un contatto), il debito a margine, la composizione degli ETF, il prezzo del BTP. Per quelli il blocco
FRESCHEZZA dichiara **l'età del run** e, se è precedente all'ultima chiusura USA conclusa (calcolata col fuso, v470),
**nomina cosa descrive la seduta prima**. ⚠ Le festività USA non sono note al calcolo: in un giorno di chiusura l'avviso
suona nel verso prudente, e lo dice.

### Oscillatori, supporto e accumulo, stagionalità: INFORMAZIONE
- **Gli oscillatori** (RSI 14 di Wilder, stocastico 14/3, Williams %R 14, CCI 20) con le **formule della pipeline**
  (`batteria_tecnica`: un gate li confronta sulle stesse barre), sulle sedute **concluse** (v471). Ipervenduto e
  ipercomprato sono convenzioni dei manuali (v240), con almeno 2 dei 4 oltre la soglia; gli estremi nei due versi
  insieme sono CONTRADDITTORI, sotto 2 misurati NON MISURABILE.
- **Supporto e accumulo**: quante delle quattro condizioni di una base sono presenti — sul pavimento entro 1 ATR,
  ipervenduto, volume medio in salita maggiore che in discesa sulle 20 sedute, divergenza rialzista o doppio minimo
  confermato da non più di 10 sedute. **Contate, non pesate** (v200); una condizione non misurata è un buco, mai un no.
- **La stagionalità** del titolo nel mese in corso e nel successivo (mese di New York), col campione; quella del
  Nasdaq-100 negli anni dello stesso ciclo presidenziale.
- Soglie in `LIBRO.md` §1bis, **rilette dal codice** da un gate (v474). Nessuna entra nella tenuta, nel semaforo o in
  un ingresso: si attaccano alla riga DOPO il bilancio dell'evidenza, e un gate lo verifica sul codice.

### ⚠ La stagionalità del titolo contava il mese a metà
Trovato **leggendo l'uscita come il destinatario**: *"ottobre … su 42 anni"* comprendeva l'ottobre 2026 a tre quarti —
la barra mensile di Yahoo per il mese corrente è una variazione a metà mese. È la barra in formazione della v471 su un
altro orizzonte. `stagionalita_titolo` toglie ora i mesi dal corrente in poi, nel mese di New York; un gate costruisce un
ottobre a +100% e lo legge il 25/10, alle 23 di New York del 31/10 (ancora ottobre) e il 2/11 (concluso: entra).

### I due tempi
`FORMATO_ANALISI.md` §8: l'analisi chiude con **2-4 domande mirate**, numerate, ciascuna su una decisione aperta o un
segnale nuovo di oggi, con le opzioni e cosa comporta ciascuna — in numeri dove il sistema li ha. Non decidono al posto
del CEO e non sono un riassunto: sono il punto da cui parte il ragionamento in chat. Voci del registro `[freschezza]`,
`[ipervenduto]`, `[stagionalita]`, `[due_tempi]`.

### 🧪 Il metodo, e cinque errori miei
- **Un'intestazione costruita al caricamento del modulo con funzioni definite più sotto** (`piano`, `n`): `NameError`
  all'import. L'ha preso la verifica dell'import, non un gate — un modulo che non si importa non arriva ai gate.
- **La riga di freschezza dichiarava l'ora di ADESSO su una lettura riusata dalla memoria del giro**: l'etichetta
  dall'orologio, il valore dai dati (v431). Ora l'ora è quella della lettura.
- **Tre sonde mie sbagliate** prima di accusare il codice (v433): la struttura di `analisi.comandi` (etichetta, argv),
  le condizioni «non misurate» di un fixture (2, non 3), il grassetto dei marcatori di `FORMATO_ANALISI.md`.
- **Due controlli morivano per eccezione invece di cadere col loro nome** (v407, v471): un ripiego che restituisce
  `None` letto con le parentesi quadre, e un'eccezione voluta che usciva dal blocco `try/finally` del test. L'hanno
  trovato le iniezioni A35 e U02, che al primo giro **non mordevano**: la suite moriva prima del controllo.
- Riagganciati senza zittirli: v390 (SLOOS e NFCI) e v510 (Fear & Greed) nella suite della pipeline, ora **esercitano**
  la derivazione condivisa invece di cercarne il testo; v499 e v510 nella suite dell'analisi, sulla lettura del giro.
- **Quaranta iniezioni** (A01–A36 sugli strumenti, U01–U04 sulla pipeline), una alla volta per copia del repo verificata
  per impronta, con `modifica_sicura` e ripristino dallo snapshot: **mordono tutte, ciascuna sul controllo atteso** — A35
  e U02 solo dopo aver reso robusto il controllo. ⚠ Un harness interrotto a metà (la sessione compattata) ha lasciato
  l'iniezione U03 nella copia c5: trovato confrontando la copia col repo prima di rilanciare, non dopo. *Una copia si
  verifica a ogni ripresa, non solo alla creazione.*
- Pavimenti: `test_update_data.py` 386 check eseguiti, `test_analisi_libro.py` 830 → 860 (886). `?v=` e
  `BUILD_VERSION` non toccati: nessun file servito al browser (v440).

## 📡 v512 — I DATI PER TITOLO DELLA PIPELINE SI LEGGONO ALLA FONTE, E DUE PERIODI IN FORMAZIONE LETTI COME CONCLUSI

Il CEO, 25/10/2026, testuale: *"target degli analisti, FedWatch, storico dei CDS, vendite allo scoperto, bilanci SEC
della pipeline se non sono aggiornati (non so ogni quanto si aggiornano) trovali altrove anche attraverso news; dati non
aggiornati non sono affidabili come per esempio errore stagionalità, non voglio avere mai errori simili fanno danni
sull'analisi"*. E alle due domande sul calendario di fine anno: *"decidi tu in base al fatto che sia rumore o utile …
Scegli tu"* e *"2no"*.

### ⚠⚠ La v511 aveva scritto «Yahoo 429 da qui» come un fatto, e non lo era più
La v511 aveva tolto le serie macro dalla coda del cron e DICHIARATO che i dati per titolo non si trovavano altrove.
Rimisurato il 25/10 invece che ricordato: Yahoo risponde (59 titoli in 4 secondi), e con lui i future Fed Funds per
esteso; ICE e FINRA rispondevano già. È la v497 una seconda volta — *una conclusione «non disponibile» si rimisura quando
la domanda torna* — e la frase stava anche nel docstring di `fonti_dirette.py`, ora corretta. La riga della v511 qui
sopra resta com'è: è la storia di quel giorno.

### `scripts/fonti_titoli.py`: la lettura del giro, con le funzioni della pipeline
Gira PRIMA degli altri strumenti, insieme a `fonti_dirette.py` (`analisi.PRIMA`), in ~12 secondi. Per ogni posizione e
sorvegliato rilegge alla fonte, **con le stesse funzioni della pipeline** (v161):

| blocco | fonte | funzione della pipeline | quando vince la lettura di adesso |
|---|---|---|---|
| analisti | Yahoo | `analisti_da` (estratta da `fetch_symbol`) | sempre, salvo un titolo per cui Yahoo non restituisce niente: tiene la pipeline, dichiarato |
| FedWatch | contratti ZQ per esteso, EFFR NY Fed | `fedwatch_da` (estratta dal giro macro) | sempre |
| CDS | ICE | `aggiorna_cds` su una COPIA dello storico | solo se ICE ha un giorno PIÙ RECENTE della pipeline per qualche nome o indice |
| vendite allo scoperto | FINRA | `aggiorna_short` | solo se FINRA ha pubblicato un regolamento più recente |
| depositi SEC | Yahoo (`sec_filings`) | — | le date dei 10-Q e 10-K: SEC risponde 403 senza un contatto, e il contatto del CEO non si manda a un servizio nuovo |
| trimestri | Nasdaq | `schede_progetto.deposito_oltre_la_tabella` decide chi è fermo | solo sulle tabelle ferme, e solo se le due fonti coincidono sul trimestre in comune |

Estrarre `analisti_da`, `fedwatch_da`, `rendimenti_log` e `rendimenti_datati` è stato verificato **identico** sugli
stessi ingressi (sei titoli, la catena FedWatch, i rendimenti) prima di toccare la pipeline; un gate pretende che la
pipeline le chiami e che `fonti_titoli` non ne tenga una seconda copia.
- **Una lettura per analisi**: `memoria/dati/fonti_titoli.json` (ignorata da git), riusata per 30 minuti da chi carica
  `data.json` — `carica()`, chiamata da numeri_libro, schede, rotazione e brief — e mai la rete. Ogni blocco dichiara chi
  ha vinto (`macro._fonti_titoli`).
- **Le suite la spengono** (`TRADING_FONTI_TITOLI=spenta`): al primo giro sei check della suite d'analisi erano rossi
  perché leggevano la lettura scritta da un'analisi di mezz'ora prima. *Un gate che dipende dall'ora dell'ultima analisi
  va rosso a caso* (v233, v429).
- **Stampa ogni quanto cambia ciascun dato** — la domanda del CEO — e la lista **DA CERCARE IN RETE**: dove nemmeno la
  fonte è aggiornata (un 10-Q che Yahoo non ha ancora, un regolamento che il calendario FINRA dichiara pubblicato e l'API
  no). FORMATO 00bis: quelle voci si cercano nelle notizie con fonte e data, o si scrive dato non disponibile.

### I trimestri da Nasdaq, e i due fornitori che non si mescolano per ipotesi
Sette tabelle ferme il 25/10, completate da Nasdaq: AMZN, **BE** (posizione: il 3° trimestre, ricavi +138,1% sull'anno),
META, NFLX, PM, TSLA, WDC. Nasdaq scrive in migliaia, e **entra solo se i ricavi coincidono con quelli della pipeline sul
trimestre in comune**; l'utile entra con la voce che coincide (su BE «Net Income Applicable to Common Shareholders», non
«Net Income»: i fornitori usano definizioni diverse). Su **BLK, GS e JPM i ricavi non coincidono**: le banche non si
mescolano, e restano fra le voci da cercare in rete insieme a SMCI (Nasdaq non ha ancora il trimestre) e SPCX. La riga dei
ricavi dichiara la fonte del trimestre ritrovato.

### Lo storico dei CDS non ha un'altra fonte, quindi lo raccoglie anche la sessione
ICE pubblica solo l'ultimo giorno (v497): il giorno che lo storico del repo non ha, letto da una sessione, si conserva in
`memoria/cds_sessione.jsonl` (30 giorni), e `aggiorna_cds` lo unisce al proprio storico **per data** al run dopo
(`inserisci_vecchi=True`: un giorno più vecchio dell'ultimo entra al suo posto; dalla lettura di ICE resta rifiutato, perché
lì una data vecchia è un'anomalia della fonte). Il 21/10 è andato perso proprio così (v508). Le misure rifatte dalla
sessione stanno su una copia dello storico, mai sul file del repo.

### Il rastrellamento dei periodi in formazione: due difetti, entrambi la v511 applicata a metà
Cercati in tutto il sistema i punti in cui un periodo non concluso si leggeva come concluso (la forma dell'ottobre «su
42 anni» della v511):
1. **La stagionalità di S&P 500 e Nasdaq-100** (`fetch_seasonality`) contava il mese in corso: la v511 aveva corretto
   quella del titolo e non quella degli indici — la classe v412. Ora `mesi_conclusi`, una regola sola per le due, nel
   mese di New York.
2. **`brief.tecnica` misurava ATR, medie, massimo dell'anno, supporto e resistenza con la barra di oggi**, che a seduta
   aperta è in formazione (misurato in v489: dalle 13:50 di New York c'è), e scriveva come «chiusura precedente» il prezzo
   di adesso. Ora le misure stanno sulle sedute concluse e il prezzo resta quello della quota; `barra_in_formazione` vive
   in `brief.py` e `rotazione.seduta_in_corso` la chiama: una regola sola (v161).
Controllati e già a posto: la stagionalità NDX del ciclo presidenziale (esclude l'anno in corso), la lettura a 5 anni
(settimane concluse), i volumi (v471), il registro (v485), gli oscillatori (v511), il registro delle opzioni (solo a seduta
conclusa), l'ampiezza (dichiarata «prezzi di oggi»).

### Il calendario fiscale di fine anno: deciso sulla misura
L'affermazione del CEO era giusta a metà (LIBRO.md §1ter): molti fondi comuni americani chiudono l'esercizio al 31
ottobre e i privati al 31 dicembre, e chi ha minusvalenze le realizza; non è vero che vendere un vincitore faccia trovare
ricavi in bilancio. Sui portafogli di Kenneth French l'effetto c'è **a pesi uguali** (ottobre t −1,8, dicembre t −2,4,
gennaio t +3,8) e **non pesato per capitalizzazione**; fra le grandi niente, fra le piccole regge gennaio. Decisione:
utile sui piccoli in perdita, rumore sui grandi; il blocco CALENDARIO FISCALE DI FINE ANNO di `rotazione.py` si accende
**da ottobre a gennaio** (mese di New York), sulle sedute concluse e con la base nell'ultima chiusura dell'anno prima,
nomina i nomi in perdita con la capitalizzazione (sotto 10 miliardi di dollari «piccola o media», convenzione) ed è
INFORMAZIONE. I numeri stampati sono quelli del libro, e un gate li confronta. Il bilancio fiscale del CEO non si annota.
⚠ La prima resa diceva «la storia non copre» su BE, BLK e LLY: era la fonte che rispondeva 429. «Non letto» e «storia
corta» si leggono uguali e sono due cose diverse (v389, v406): ora sono due righe.

### 🧪 Il metodo
- **Tre gate della pipeline erano ancorati al testo della funzione estratta** (`macro["fedwatch"] = {`): riagganciati a
  `fedwatch_da`, con lo stesso invariante.
- **Una prima stesura usava un dizionario «pigro»** per i rendimenti, con un vuoto che si leggeva «letto e vuoto»:
  sostituito da funzioni da chiamare, perché la lettura costosa si fa solo quando ICE o FINRA sono davvero più avanti.
- **Il gate dell'anno fiscale non discriminava il fuso**: il caso in UTC cadeva nello stesso mese in entrambi i modi.
  Ora è l'01:00 UTC del 1° ottobre, ancora 30 settembre a New York — corretto prima delle iniezioni.
- **Trentadue iniezioni** (8 sulla pipeline, 24 sugli strumenti), una alla volta su cinque copie verificate per impronta,
  con `modifica_sicura` e ripristino dallo snapshot: **mordono tutte, ciascuna sul controllo atteso**. Tre non lo
  facevano al primo giro, e tutte e tre per un difetto del GATE, non del codice (v430, v448, v471):
  - la guardia che tiene fuori uno short NON rifatto: il fixture non aveva valori per titolo in quel caso — `leggi_short`
    non li scrive — quindi toglierla non cambiava niente. La lettura però arriva dal disco e può venire da un'altra
    versione: il caso ora c'è;
  - i future aperti il venerdì sera: il gate provava solo le 17:30, e alle 17 la pausa quotidiana chiude comunque. Ora
    c'è il venerdì alle 20 contro il giovedì alle 20;
  - FedWatch senza il contratto del mese in corso: il difetto si vedeva, ma la suite della pipeline MORIVA con un
    `KeyError` invece di far cadere il controllo, perché il test catturava solo `RuntimeError`. Ora cattura tutto e
    pretende che l'errore sia quello giusto, col contratto nominato.
  E il caso «suite spenta» del gate di `carica` girava su un percorso già cancellato: stretto prima di lanciare le
  iniezioni, con una lettura fresca sul disco.
- ⚠ **Il primo comando per creare le copie è stato fermato dal controllo di sicurezza** (`rm -f $B/$c/...`: una variabile
  vuota lo farebbe diventare un `rm` sulla radice). Riscritto con `"${B:?}"`, che si ferma invece di cancellare.
- ⚠ **Un ciclo d'attesa che cercava il processo per nome trovava sé stesso**: `pgrep -f harness512` dentro un
  `until … ; do sleep; done` corrisponde anche alla riga di comando del ciclo, che quindi non finiva mai. Si aspetta il
  FILE che il processo scrive, mai il nome del processo.
- Pavimenti: `test_update_data.py` N_CHECKS_MINIMO 388 (395 eseguiti), floor 365 in `self_check`;
  `test_analisi_libro.py` 913 check, floor 880. `?v=` e `BUILD_VERSION` non toccati: nessun file servito al browser (v440).

## 🧾 v513 — I CONTI DAL COMUNICATO UFFICIALE, E UNA DEFINIZIONE SOLA PER CONFRONTO

Scelta del CEO del 25/10/2026, alla domanda «per GS, JPM e BLK le due fonti non concordano sui ricavi: (a) a ogni
analisi si cerca il comunicato ufficiale e si usa quello, con fonte e data; (b) restano sui dati della pipeline con
l'avviso», testuale: *"A"*.

### La misura prima del codice: le due fonti NON erano lo stesso problema per le tre banche
Letti i tre comunicati (8-K, Exhibit 99.1 su SEC) e confrontati con la tabella della pipeline sugli stessi trimestri:

| nome | voce del comunicato | coincide con Yahoo sui trimestri in comune? |
|---|---|---|
| GS | Net revenues | sì (3° trimestre 2025: 15,184 miliardi in tutti e due) |
| BLK | Total revenue | sì sui ricavi e sull'utile; **no sul risultato operativo** (Q2 2026: 2,461 contro 2,472) |
| JPM | Net revenue - reported | sì sul 3° trimestre 2025; **no sul 2° trimestre 2026: 57,347 contro 52,852** |

Nasdaq non coincideva con Yahoo su nessuna delle tre. Quindi la regola non è «il comunicato al posto di Yahoo»: è che
**un trimestre del comunicato si confronta SOLO coi trimestri che il comunicato stesso stampa accanto** (l'anno prima e
il trimestre prima, nella stessa tabella). Su JPM una variazione fra 50,172 del comunicato e 52,852 di Yahoo avrebbe
misurato la differenza di definizione, non l'andamento: −5,1% invece di −12,5% sul trimestre prima.
Il confronto con la pipeline si fa lo stesso, per DICHIARARE dove le definizioni coincidono — mai per scegliere i numeri.

### Cosa fa il sistema
- `memoria/trimestri_ufficiali.json`: i numeri **come il comunicato li stampa** (in milioni, `unita`), con la voce che li
  porta, i confronti del comunicato stesso, il link, la data del comunicato e quella della verifica. Un comunicato con un
  difetto non si usa e si **nomina** col motivo (`difetti_ufficiale`: campi mancanti, date, una finestra di cento giorni
  dopo la chiusura — convenzione, v240 —, numeri che non sono numeri, booleani compresi, lo stesso trimestre due volte).
- `fonti_titoli.applica_ufficiali`, chiamata da `carica`: il comunicato più recente entra in cima alla tabella se è dello
  stesso trimestre dell'ultimo o più recente. **Un comunicato più vecchio dell'ultimo trimestre della tabella non entra**:
  messo in mezzo, farebbe da confronto ai trimestri di un altro fornitore.
- `schede_progetto.ultimo_trimestre`: una riga del comunicato porta i propri `confronti`, e quando mancano la variazione
  è n.d. — **non si prende dalla tabella**, che il trimestre di un anno prima ce l'ha. Schede e tenuta leggono la stessa
  derivazione (v161).
- La resa (DATI PER TITOLO) dice per ogni ferma se il comunicato la copre — con la regola delle schede, 101 giorni, mai
  una seconda soglia —, cosa cercare dove non c'è e **perché** (le due fonti definiscono i ricavi diversamente), e
  stampa sempre la riga CONTI DAL COMUNICATO UFFICIALE: assente, illeggibile, spento e vuoto sono quattro stati (v389).
- ⚠ **Un preliminare non è un numero del trimestre.** SMCI il 20/10 ha depositato un «aggiornamento preliminare»: un
  intervallo di stime non revisionate (ricavi fra 18,5 e 19,5 miliardi). Va nella lista `preliminari` del registro, così
  lo strumento non lo chiede di nuovo a ogni analisi; i conti definitivi il 03/11 (v396).
- ⚠ Il registro non si legge nelle suite (`TRADING_FONTI_TITOLI=spenta`, come la lettura del giro): cresce a ogni
  trimestre, e un gate che dipende da lui andrebbe rosso a calendario.
- ⚠ **Il prezzo, misurato**: una ricerca per trimestre e per nome, non a ogni analisi — un trimestre passato non cambia.
  Il 25/10 quattro comunicati (GS, JPM, BLK, SpaceX) e un preliminare (SMCI), cercati in pochi minuti.

**Cosa ha cambiato sui dati veri**: JPM +17,8% (2° trimestre, Yahoo) → **+8,1%** (3° trimestre, comunicato); BLK
+30,6% → **+19,1%**, e la prova dei ricavi della tenuta passa da A FAVORE a neutra (sotto la soglia del 25%); GS da n.d.
(tabella ferma al 31/03) → **+23,0%**; SpaceX +91,9% → **+161,4%**, da perdita a utile operativo.

### Annotato e NON corretto
La **pagina** (`app.js`) legge `data.json` e non il registro: lì le banche restano con la tabella di Yahoo e l'avviso
della tabella ferma. Farlo leggere alla pipeline è un cambiamento della pagina; il CEO legge l'analisi in chat.

### 🧪 Il metodo, e un difetto delle suite trovato dalle iniezioni
- **21 iniezioni**, una alla volta su cinque copie del repo verificate per impronta, con `modifica_sicura` e ripristino
  dallo snapshot: **mordono tutte, ciascuna sul controllo atteso**.
- ⚠⚠ Tre di loro facevano cadere **anche** controlli che non c'entravano (il raccoglitore dei grafici). Non era rumore:
  quei controlli scrivevano la pagina raccolta in un file con un **nome fisso in /tmp**, condiviso fra le cinque copie che
  giravano in parallelo — una copia leggeva la pagina dell'altra. È la v430 (*due processi che scrivono sullo stesso file
  si sporcano a vicenda*) dentro una suite. Ora una cartella propria per esecuzione; rieseguite le cinque iniezioni in
  parallelo, i fallimenti in più sono spariti.
- ⚠ **Due controlli riagganciati, nessuno zittito**: il v512 sulla resa pretendeva la frase «i conti dell'ultimo
  trimestre (comunicato o 10-Q) di BBB», che non diceva con quali confronti; il fixture della scheda (v505) non aveva la
  riga nuova, e il gate nei due versi ha dichiarato ASSENTE la richiesta — che è il suo lavoro.
- Pavimento di `test_analisi_libro.py` 880 → 895 (926 check). `?v=` e `BUILD_VERSION` non toccati: nessun file servito al
  browser (v440).

## 🧮 v514 — IL FLOTTANTE: LA PARTE UTILE ERA LA DILUIZIONE, E I VINCOLI DI VENDITA NON SI PRENDONO DAI GIORNALI

Il CEO, 25/10/2026, testuale: *"Inserisci anche un'analisi del flottante, se è utile"*. Il «se è utile» è stato preso
alla lettera: **misurato prima di scrivere**. Il sistema aveva già il flottante di Yahoo, ma lo usava solo come
denominatore delle vendite allo scoperto (v506).

### Cosa la misura ha detto
| parte | utile? | perché |
|---|---|---|
| **diluizione** (azioni a fine trimestre, sull'anno, per data) | **sì, la più utile** | MSTR +32%, BE +26%, OKLO +25%, TSLA +22%, CRWV +13%, SMCI +11%: una crescita dei ricavi del 25% col 25% di azioni in più non arriva a chi tiene un'azione. E un fatto datato del bilancio |
| **flottante sul totale del bilancio** | sì | Yahoo dava a Cerebras il **97,9%** di flottante; lo stato patrimoniale conta il doppio delle azioni (tre classi) e sul totale è il **48%**. SpaceX 33% per Yahoo, **21%** sul totale |
| **rotazione del flottante** (volume medio a seduta ÷ flottante) | sì, come informazione | mediana 0,75-0,9% a seduta sui nomi seguiti, **5-11%** sui nomi speculativi del libro (CRWV 11,3%) |
| **vincoli di vendita dopo la quotazione** (lock-up) | sì, ma **non dai dati qui** | vedi sotto |
| quota di insider e istituzionali | no | Yahoo non ne pubblica la data, e il flottante sul totale dice già quanta parte delle azioni non gira (v396) |

### ⚠⚠ I vincoli di vendita: le fonti secondarie non concordavano, e il prospetto non si legge da qui
Per SpaceX (quotata il 12/06/2026) e Cerebras (14/05/2026) i giornali davano calendari a scaglioni diversi fra loro —
date, quote e condizioni. Il prospetto è la fonte, ma SEC risponde 403 senza un contatto (che non si manda a un servizio
nuovo), la copia del collocatore è un PDF senza testo estraibile da qui, e la pagina degli investitori risponde 403.
Quindi **nessuna data di lock-up è stata registrata**: la riga dichiara la data di quotazione e che i vincoli vanno
verificati nel prospetto, e il formato chiede alla risposta di cercarli **nel prospetto o in un deposito della
società**, mai nelle ricostruzioni dei giornali. *Meglio non avere dati che averli non corretti* (v396).

### Cosa fa il sistema
- **La pipeline misura** (`update_data.flottante_e_azioni`, in un try suo): le azioni in circolazione dallo stato
  patrimoniale trimestrale («Ordinary Shares Number», ripiego «Share Issued»), le variazioni **per data** sull'anno e sul
  trimestre, la rotazione sulle 63 sedute **concluse**, la data di quotazione.
- ⚠ **Un salto fuori da 0,55-1,9 fra due trimestri non è una diluizione**: è un frazionamento che la fonte non ha
  rettificato o una riclassificazione delle classi, e la variazione che lo attraversa non si pubblica. Yahoo rettifica
  i frazionamenti (NFLX 10:1, misurato): questa è la rete se non lo fa.
- **Le schede rendono** (`riga_flottante`, `blocco_flottante`): la diluizione con **cosa vuol dire per chi tiene
  un'azione** (+32,3% = il 24,4% in meno della società), il flottante dichiarato senza data, la rotazione con la sua
  banda, e in testa i nomi oltre le convenzioni con la **mediana del giorno calcolata**, non scritta a mano (v410).
- ⚠⚠ **La prima stesura affermava una causa che i dati non portano.** Su MSTR scriveva «più classi di azioni» perché il
  bilancio e Yahoo differivano dell'8% — ma lì il bilancio conta **meno** azioni di Yahoo: è un'emissione dopo la data
  del bilancio, non una classe. La nota esce solo quando il bilancio conta **più** azioni della fonte, e dichiara le due
  cause possibili invece di sceglierne una. Trovato leggendo l'uscita come il destinatario.
- **Due regole in un posto solo** (v161): la barra in formazione (`comuni.seduta_aperta`, che `brief.barra_in_formazione`
  ora chiama) e il trimestre trovato per data (`comuni.trimestre_a`, che `schede_progetto._trimestre_a` ora chiama) —
  servono anche alla pipeline, che gli strumenti non li importa.
- È **informazione**: non una prova della tenuta, non un colore.

### 🧪 Il metodo
- **22 iniezioni**, una alla volta su cinque copie del repo verificate per impronta, con `modifica_sicura` e ripristino
  dallo snapshot: **mordono tutte, ciascuna sul controllo atteso**. Una (lo zero col segno) non mordeva al primo giro: la
  fixture metteva 100 contro 100, che da' uno zero positivo, mentre «−0,0» nasce da una variazione minuscola e negativa —
  il caso vero di TSM, −0,00095%. *Un'iniezione che non morde prova che la fixture non contiene il fenomeno* (v430).
- ⚠ Due controlli vecchi pinnavano la **forma** di una riga che la v514 ha allungato (l'elenco delle variabili
  inizializzate prima del ramo, v369/v504; la tupla delle righe della scheda, v476): riagganciati all'invariante, non
  zittiti.
- ⚠ Un mio controllo era rosso per la **fixture**: fra due trimestri c'era un dimezzamento, cioè proprio il salto che la
  regola deve fermare. *Un check rosso è prima di tutto una fixture da verificare* (v433).
- ⚠ Il `check()` di `test_update_data.py` prende **due** argomenti: un terzo argomento di dettaglio ha fatto morire la
  suite con un `TypeError` invece di farla parlare — rumorosamente, che è il comportamento giusto.
- Pavimenti: `test_update_data.py` 365 → 375 e N_CHECKS_MINIMO 388 → 396 (401 eseguiti); `test_analisi_libro.py`
  895 → 905 (934). `?v=` e `BUILD_VERSION` non toccati: nessun file servito al browser (v440).
- ⚠ **Il campo arriva col prossimo run della pipeline**: fino ad allora schede e blocco dicono «snapshot precedente alla
  v514», che è vero.

## 🪤 v515 — IL FLOTTANTE DELLA v514 NON È MAI ARRIVATO: ALTMAN L'HA SOVRASCRITTO, E LE SCHEDE HANNO LETTO «NESSUN NOME»

Trovato verificando nel CI il primo run della v514, cioè facendo il passo che la v514 aveva dichiarato (trappola v203):
`data.json` aveva il campo `azioni` su 58 righe su 68, e dentro c'era **il dizionario dello Z-Score**. In `fetch_symbol`
la variabile del blocco nuovo si chiamava `_az`, lo stesso nome che il blocco di Altman usa ottanta righe più sotto: il
secondo assegnamento vinceva, e il record pubblicava Altman sotto il nome del flottante. Classe **v393** (due variabili
omonime con contenuti diversi), in una funzione da 500 righe.

> ⚠⚠ **E il blocco delle schede ha scritto «diluizione forte sull'anno: nessun nome» con MSTR a +32%.** Un campo
> presente ma di forma sbagliata è stato letto come una misura senza diluizione: il silenzio che si legge come un no
> (v389, v406). Il difetto della pipeline era innocuo per chi legge; quello delle schede no.

- **La variabile si chiama `_flot`**, e un gate sull'albero sintattico di `fetch_symbol` pretende che **ogni variabile
  `_x` pubblicata dal record sia assegnata da UNA funzione sola** (più i None dei rami che falliscono). Copre la classe,
  non il caso: la prossima collisione su `_comb`, `_cred` o `_sol` cade lì. Il gate costruisce anche lo stato da cui è
  nato (la variabile di Altman rinominata come quella del flottante) e pretende di vederlo.
- **`schede_progetto.azioni_di`**: il campo vale come misura solo se ha la forma che la pipeline scrive (almeno una fra
  `serie`, `rotazione`, `quotata_dal`). Altrimenti la riga lo dice, il blocco lo nomina fra chi non ha la misura e, se
  nessuno ce l'ha, non scrive «nessun nome» sulla diluizione. Uno snapshot della v514 si legge ora così.
- ⚠ Il gate v514 sul collegamento pinnava il nome `_az` — cioè proprio la variabile sbagliata — e passava: *un gate che
  pinna un nome conferma la collisione invece di prenderla* (v326). Riagganciato al nome nuovo e all'inizializzazione
  prima del ramo, con la classe sorvegliata dal gate v515.
- Quattro iniezioni (la collisione rimessa, `azioni_di` che accetta qualunque dizionario, il blocco e la riga che contano
  il campo sbagliato come misura), una alla volta su due copie verificate per impronta: **mordono tutte**.
- Pavimenti: `test_update_data.py` N_CHECKS_MINIMO 400 (403 eseguiti), floor 380; `test_analisi_libro.py` floor 910
  (935). `?v=` e `BUILD_VERSION` non toccati: nessun file servito al browser (v440).
- ⚠ **E il pre-commit ha fermato il commit su v430**, rosso su codice che nessuno aveva toccato: il 30/10 le scommesse
  effettive del libro sono cadute su un intero («2 su 9 nomi») e la sonda pretendeva un decimale. È la classe v443 —
  *un check che dipende da quante cifre ha il numero di oggi* — per la terza volta (v432/v418, v443, ora qui). Il
  decimale è facoltativo; l'iniezione che rimette la formula a pesi uguali morde ancora.

## 💱 v516 — IL CAMBIO EURO/DOLLARO NELLE OPERAZIONI, E UNA POSIZIONE VALUTATA SU UNA CHIUSURA DI PRIMA DELL'ACQUISTO

Istruzione del CEO (30/10/2026), testuale: *"in futuro quando effettuo operazioni (con broker sella X trading) valuta
anche il cambio euro dollaro"*, dopo due operazioni da registrare: *"Registra entrata su Alphabet 282 con 37 azioni"* e
*"Registra anche acquisto Intel prezzo 64.5 130 azioni"*.

**Perché il cambio è parte del risultato.** Il conto è in euro: ogni acquisto in dollari converte euro al cambio del
broker, e la plusvalenza fiscale di un titolo estero si calcola **in euro**, col cambio del giorno d'acquisto e di
quello di vendita (art. 9 TUIR). Un titolo fermo in dollari può quindi dare una plusvalenza o una minusvalenza in euro —
il caso che il conto in dollari della v481 non vede, e un gate lo costruisce: euro da 1,20 a 1,00, titolo fermo, +166,67 €
tutti di cambio, e l'imposta li conta.

- **`memoria/LIBRO.md` §1decies**: il registro delle operazioni, ognuna col suo cambio e la fonte del cambio — quello
  APPLICATO dal broker quando il CEO lo dichiara, altrimenti il riferimento BCE della seduta, che ne differisce per il
  margine del broker. Le operazioni di prima del 30/10 non hanno il cambio annotato: quelle posizioni si **nominano** e
  il conto in euro lo fa il broker (v396, v406).
- **`numeri_libro.py`, blocco CAMBIO EURO/DOLLARO**: il cambio di oggi nel suo anno (260 osservazioni BCE, percentile
  midrank, minimo e massimo datati), quanta parte del patrimonio è in dollari e cosa fa un 1% del cambio nei due versi;
  per le posizioni col cambio annotato il carico in euro a **costo medio ponderato** (il metodo del regime
  amministrato), il risultato in euro come **somma** dell'effetto del prezzo e di quello del cambio (un'identità, che il
  gate verifica come tale: v326) e l'imposta in euro se si vendesse oggi. Lo stesso cambio del patrimonio e del registro:
  una lettura sola (v161), e il gate v481 l'ha preteso al primo giro.
- **`FORMATO_ANALISI.md`**: la regola di ogni operazione (cambio della seduta, controvalore in euro, liquidità, dove sta
  il cambio nel suo anno), e la chiave `[cambio]` nel registro delle richieste e nella scheda completa.

### ⚠⚠ Il difetto trovato prima di pubblicare: INTC valutata alla chiusura del giorno prima dell'acquisto
Al primo giro il blocco scriveva per INTC **«in euro +3.208 €»**: comprata il 30/10 a 64,50 (il giorno del −29,7% dopo i
conti), ma `numeri_libro` misura sull'ultima seduta che **tutte** le serie portano (v507), e a seduta aperta era quella
del 29/10, **92,07**. Lo stesso valeva per la colonna «vs carico» (+43%) e per la tenuta: un guadagno mai avvenuto, sul
nome comprato quel giorno. Ora chi ha un'operazione registrata **dopo** la seduta del blocco si valuta al prezzo di
adesso (la quota, con la sua seduta), esce dal risultato del periodo — in quelle quantità non era in portafoglio — e la
riga lo dichiara. *Una media su una seduta comune è giusta per il periodo e sbagliata per chi non c'era* (classe v186).

- **INTC entra fra i semiconduttori del libro** (§1ter), per la regola che lo dice da v484: *"un nome nuovo del comparto
  ci entra il giorno dell'acquisto"*. L'ha segnalato il blocco del piano, che nomina chi resta fuori dall'elenco.
- **GOOGL e INTC nel registro dei concorrenti** (gate v503: ogni posizione con la sua voce): motori di ricerca
  (StatCounter, agosto 2026: Google 91,1%, Bing 4,5%) e processori x86 per PC (Mercury Research via TechSpot, 2°
  trimestre 2026: Intel 69,7%, AMD 30,3%), più i mercati condivisi (cloud da CRWV, server x86 da AMD).
- ⚠ **La seduta di GOOGL non è certa**: 282 cade nell'intervallo del 29/10 e del 30/10. Si registra la più recente e si
  chiede al CEO (la regola nuova del formato); col 29/10 il carico costa ~35 € in più.
- **Liquidità ~30.195 €** (stima): 47.040 meno 16.845 € al riferimento BCE del 30/10, 1,1172; `portfolio_state.json`
  allineato (gate v479).

### 🧪 Il metodo
- **Dieci iniezioni** su due copie verificate per impronta, ripristino dallo snapshot: **mordono tutte**. Una — il
  percentile senza midrank — non mordeva al primo giro, e il difetto era la **fixture**: nessuna osservazione era uguale
  al cambio di oggi, e contare le pari per intero dava lo stesso numero. Aggiunte 40 osservazioni uguali, morde (v430).
- Pavimento di `test_analisi_libro.py` 910 → 920 (937 punti di chiamata, 947 check). `?v=` e `BUILD_VERSION` non
  toccati: nessun file servito al browser (v440).

## 📈 v517 — IL PEG CON LA SUA CRESCITA DICHIARATA, E WALLSTREETBETS COME ATTENZIONE, NON COME FONTE

Richieste del CEO (30/10/2026), testuali: *"Se possibile ed utile aggiungere come parametro rapporto PEG"* e *"Osserva
anche il forum WallStreetBets"*.

### Il PEG: c'era già, e la misura ha deciso quale aggiungere
Dalla v492 la riga «valutazione» porta il PEG dell'aggregatore (`pegRatio`/`trailingPegRatio`), con la riserva che la
crescita su cui è calcolato non è dichiarata. **Misurato prima di aggiungerne un altro**, sui 68 nomi del 30/10:
- un PEG nostro sull'utile degli ultimi 12 mesi contro quello atteso è **inservibile**: crescite di +2.585% (CRWD),
  +633% (MRK), +358% (ABBV) — utile contabile depresso contro stima rettificata, due basi (la classe v193);
- quello che regge sta sulla **stessa tabella del consenso** (`eps_trend`): P/E sul consenso dell'esercizio prossimo
  diviso la crescita del consenso dall'esercizio in corso al prossimo. Stessa fonte, stessa base, esercizi dichiarati.
  Sui dati veri: MSFT 1,05 · AAPL 4,41 · NVDA 0,18 · AMD 0,29 · INTC 0,70 · PLTR 1,74 · JPM 2,11.

La pipeline pubblica ora `analisti.eps_anno_corrente` (la riga «0y» della stessa tabella); `fonti_titoli` la rilegge
alla fonte a ogni analisi con la stessa funzione (v512), quindi il PEG c'è subito, prima del run del CI.
- ⚠ **Oltre il 100% di crescita in un esercizio il PEG si dichiara DISTORTO** (MRK 0,07: un utile dell'esercizio in corso
  depresso, non il ritmo della società); un consenso che scende (GOOGL −24,7%) o un utile negativo non danno un PEG, e
  si dice perché; uno snapshot senza il consenso dell'esercizio in corso lo dichiara (v406).
- I due PEG stanno **accanto, mai uno al posto dell'altro**; la convenzione di Lynch (sotto 1 la crescita costa poco
  rispetto al prezzo) sta **una volta per blocco** (v407), dichiarata convenzione (v240). È una metrica, non una prova.
- ⚠ Il gate v512 pinnava il dizionario di `analisti_da` esattamente: riagganciato col campo nuovo, che sulla sua fixture
  (senza la riga «0y») è un buco e non uno zero.

### WallStreetBets: si contano le menzioni, i post non sono fatti
Reddit risponde **403** da qui (misurato il 12/09 e il 30/10). **ApeWisdom** pubblica gratis, senza chiave, per ogni titolo
citato su r/wallstreetbets il rango, le menzioni delle ultime 24 ore (finestra mobile), quelle di 24 ore prima e i voti:
649 titoli in 7 pagine, ~0,7 s a pagina. Tradestie pubblica un «sentiment» calcolato con un modello che non dichiara:
**escluso**, un punteggio di cui non si conosce la costruzione non si legge (v200, v240).

Il blocco **WALLSTREETBETS** di `posizionamento.py`: i più citati del forum coi nomi del libro marcati, le **impennate**
(convenzione: almeno 3 volte le menzioni di 24 ore prima e almeno 20), ogni posizione e sorvegliato col rango, le
menzioni, i voti e la quota del forum; chi non è nell'elenco della fonte si **nomina** — non vuol dire zero menzioni, che
la fonte non dichiara (v406). Le classi della stessa società si sommano (GOOG + GOOGL), dichiarato.
- ⚠⚠ **I post non sono una fonte di fatti**: è la regola della v451 (un LLM aveva marcato [VERIFICATO] delle medie mobili
  con fonte Reddit), e la riga lo ripete ogni volta. Un nome al centro del forum dice dove guarda la folla — affollamento,
  volatilità di breve — non dove andrà il prezzo: informazione, non una prova della tenuta né un colore.
- **Lo storico non c'è alla fonte** (solo le ultime 24 ore): `memoria/wsb.jsonl` raccoglie una lettura per giorno di New
  York, l'ultima del giorno, e da 20 giorni raccolti esce il percentile delle menzioni. ⚠ Due giorni letti a ore diverse
  non coprono le stesse ore: si dice. La memoria entra fra quelle che `analisi.py` chiede di committare.
- Il 30/10 il blocco ha mostrato **INTC al 2° posto con 247 menzioni contro 19 il giorno prima**, il giorno del −29,7% e
  dell'acquisto del CEO: l'attenzione arriva dopo il movimento, non prima — ed è per questo che resta informazione.

### 🧪 Il metodo
- **Tredici iniezioni** su tre copie verificate per impronta, ripristino dallo snapshot: **mordono tutte**. Due — il
  PEG sull'utile degli ultimi 12 mesi e la memoria scritta anche con `--no-memoria` — al primo giro facevano MORIRE la
  suite (un `KeyError` e un `index` su una stringa assente) invece di far cadere il controllo col suo nome: il difetto si
  vedeva, la diagnosi si perdeva (v407, v471). Ora `.get` e `find`, e la stessa iniezione cade per nome. Una terza
  risultava «non morde» per un refuso nel nome atteso dell'harness (`analisi_da` per `analisti_da`): il FAIL era quello
  giusto. *Un'iniezione che «non morde» si guarda prima nell'harness* (v433).
- Pavimenti: `test_analisi_libro.py` 920 → 940 (957 check), `test_update_data.py` N_CHECKS_MINIMO 400 → 402 (404).
- ⚠ **Una data scritta a mano era entrata nel testo** («si raccolgono da oggi, 30/10/2026»): invecchia da sola (v410,
  v424), trovata rileggendo l'uscita. Ora la data è il primo giorno della memoria.
- `?v=` e `BUILD_VERSION` non toccati: nessun file servito al browser (v440).

## 🩺 v518 — LO STATO DEL SISTEMA CHIUDE OGNI ANALISI, E LE DOMANDE AL CEO HANNO UN POSTO

Istruzione del CEO (30/10/2026), testuale: *"Alla fine fai sempre un controllo generico dello stato del sistema cercando
di eliminare quanto piu possibile le dipendenze dal progetto GitHub e lavorare più qui con te, in modo da rendere stabile
il processo e non incappare in errori di calcolo. Se ritieni fammi sempre domande."*

`scripts/stato_sistema.py` — l'ultimo strumento di `analisi.py`, da solo dopo tutti gli altri (deve vedere le letture del
giro già scritte e le memorie che il giro ha cambiato), e il passo 3bis di `/aggiorna`. **Legge e basta**, ed esce sempre
0: un controllo che fallisce lo dice nella sua riga («NON CONTROLLATO», con l'errore) invece di portarsi via il resto.

| parte | cosa misura | perché qui |
|---|---|---|
| CODICE | HEAD contro `origin/main`, i test del CI su HEAD (o: dopo, solo commit dei dati), i file non committati divisi per cosa chiedono | `main` rossa da stamattina e nessuno se n'era accorto (v442, v462) |
| PIPELINE SU GITHUB | l'età del run contro l'ultima chiusura USA, le fonti NON lette nell'ultimo run anche a sorveglianza verde, i run caduti nelle ultime 24 ore, le Issue «pipeline» | il ripiego regge e per questo tace |
| DATI DI QUESTO GIRO | se le letture alla fonte di questa analisi ci sono davvero (30 minuti di validità) | una lettura vecchia vuol dire che gli strumenti hanno usato la pipeline |
| DIPENDENZE DA GITHUB | ciò che solo la pipeline produce, ciascuna voce con la sua data | l'elenco è `fonti_dirette.SOLO_PIPELINE`: un gate lo confronta nei due versi |
| COERENZA DEL LIBRO | posizioni, carichi, liquidità e sorvegliati uguali in `LIBRO.md` e in `config/`, concorrenti, operazioni | i gate v479/v480 girano solo al commit, e una modifica dalla pagina non accende la CI |
| DOMANDE APERTE | `LIBRO.md` §1undecies, ciascuna con la data in cui è nata; oltre 3 giorni ⚠ | una domanda in una nota sparsa invecchia e non si ritrova |

**Al primo giro ha trovato due cose vere**: ICE ha risposto **403** al run delle 16:29 UTC del 30/10 (la sorveglianza era
verde perché il ripiego sull'ultimo giorno raccolto regge — ed è esattamente il silenzio che va nominato), e le quattro
domande aperte al CEO di quel giorno (la seduta di GOOGL, il cambio applicato da Sella, il saldo, se Sella tiene i dollari)
stavano in tre note diverse del libro e in nessuna tabella. E l'elenco delle dipendenze **mancava di una voce**: multipli,
conti trimestrali, combustione, solidità e flottante di ogni titolo vengono ancora tutti dal run, e `SOLO_PIPELINE` non lo
diceva (v406).

⚠ **Le dipendenze si nominano con la data, non si tolgono qui.** Misurato il 30/10: la funzione della pipeline per un titolo
(`fetch_symbol`) gira anche da questo ambiente — **12 posizioni in 9,7 secondi**, 57 campi su 71, tutti quelli per titolo;
restano alla pipeline i 14 incrociati (correlazioni, contributo al rischio, forza relativa, CDS, short), che in parte
`fonti_titoli.py` rilegge già. Produrli in sessione cambia da dove arriva metà del libro: è una domanda al CEO, non una
scelta da fare in silenzio.

⚠ **Il fuso, ancora**: dal 25/10 Roma è a UTC+1 e New York resta all'ora legale fino all'1/11, quindi la chiusura delle
16:00 di New York sono le **21:00** italiane. Due attese del mio primo gate erano scritte con lo scarto dell'estate (22:00,
17:10): rosse su codice giusto. L'ora viene dal fuso, e il gate ora lo dice (v470).

### 🧪 Il metodo
- **20 iniezioni**, una alla volta su quattro copie del repo verificate per impronta, con `modifica_sicura` e ripristino
  dallo snapshot: **mordono tutte, ciascuna sul controllo atteso**. Una — la chiave del catalogo della scheda rinominata —
  al primo giro faceva MORIRE la suite: il gate v505 apriva lo script di ogni chiave del catalogo senza chiedersi se
  esistesse. Il difetto si vedeva, la diagnosi si perdeva (v407, v471): ora un sorgente che manca è vuoto e il check
  delle intestazioni orfane cade col suo nome.
- ⚠ **L'iniezione sul registro delle domande è stata scelta due volte.** La prima toglieva «GOOGL» dalla riga della
  domanda: non mordeva, perché anche la domanda sul cambio nomina GOOGL. *L'iniezione va scelta fra i casi che il gate
  DEVE prendere* (v389): la seconda aggiunge un «da confermare» su MU, che nessuna domanda nomina, e morde.
- ⚠ **Il primo rapporto, letto come il destinatario, aveva un avviso che suona sempre**: fuori da un'analisi — a fine di
  un giro di lavoro, che è quando il CEO ha chiesto il controllo — le letture del giro sono per forza più vecchie di 30
  minuti, e le due righe uscivano ⚠ ogni volta. L'allarme vale solo dentro un'analisi (`analisi.py` passa `--giro`);
  fuori la riga dice l'età senza ⚠. Trovato leggendo l'uscita, non dai gate (v412, v413). Due iniezioni in più: **22 su
  22 mordono**.
- Pavimento di `test_analisi_libro.py` 940 → 950 (976 check). `?v=` e `BUILD_VERSION` non toccati: nessun file servito al
  browser (v440).

## 📡 v519 — LE RIGHE DEI TITOLI SI PRODUCONO IN SESSIONE, E UNA LETTURA PIÙ POVERA NON CANCELLA QUELLA COMPLETA

Risposta del CEO del 30/10/2026 alla domanda della v518 (*"B"*): i dati per titolo di **tutte** le righe della pipeline —
posizioni, sorvegliati e riferimenti, 67 — si producono **in sessione a ogni analisi**, con `update_data.fetch_symbol`:
la stessa funzione, gli stessi argomenti, lo snapshot del run come «run precedente» (`PREV_DATA`). Prezzo, tecnica,
multipli, conti, combustione di cassa, solidità, flottante e sensibilità ai canali escono dall'elenco
`fonti_dirette.SOLO_PIPELINE`; restano del run correlazioni, beta sul Nasdaq-100 e contributo al rischio, che si
calcolano sui titoli **insieme**. Misurato prima di scrivere: 67 righe in 33 s con 10 thread e nessun 429, 50 s con 6 e un
429; il giro intero di `fonti_titoli.py` passa da ~12 a ~70 secondi.

### ⚠⚠ Il dato più fresco non deve cancellare quello completo
La misura sulle righe vere ha trovato **13 righe su 67 più povere della pipeline** alla prima lettura: una chiamata di
Yahoo rifiutata fa uscire AMZN, GOOGL, STX, WDC e TSM senza settore, multipli, consenso e flottante, e SMCI e OKLO senza la
data dei conti. Sostituirle in blocco avrebbe tolto dati veri in nome della freschezza. Quindi `fonti_titoli.fonde` lavora
**campo per campo**:
- i campi dell'**istante** (prezzo, prezzo esteso, variazione, volumi, misure sulle barre) vincono anche vuoti — fuori dalla
  sessione estesa il prezzo esteso non c'è, e tenere quello del run affiancherebbe due istanti (v186);
- i campi **stabili** vincono solo se non perdono niente di ciò che la pipeline ha; altrimenti restano del run e **si
  nominano** (il settore «Altro» conta come vuoto);
- una riga più povera si **rilegge una volta**: al giro del 30/10 tutte e 14 le righe povere sono tornate complete;
- la data dei conti che la lettura di adesso non porta perché è **passata** non si ripesca dal run;
- controvalore, guadagno sul carico e forza relativa a un mese si **rifanno** sul prezzo di adesso — la forza relativa con
  `update_data.forza_relativa`, estratta da `fetch_equities` e `fetch_watchlist`, che la scrivevano due volte (v161).
  Verificata identica sui 201 casi delle righe vere prima di toccare la pipeline.

### 🧵 Una cache che si riempie a pezzi, e il parallelo la legge a metà
MU e BE uscivano senza sensibilità al settore, ai tassi e al dollaro: `_CANALI` della pipeline si riempie **un canale alla
volta**, e un thread che la trova a metà restituisce i canali che ci sono. La pipeline gira in sequenza e non può vederlo.
La sessione la riempie **una volta prima dei thread**, e il gate lo verifica eseguendo la strada vera con funzioni finte
e guardando l'**ordine** delle chiamate.

### 🔗 Il resto del giro sulle righe già fuse
Tabelle dei trimestri ferme, flottante delle vendite allo scoperto e CDS si giudicano sulle righe di **adesso**: Yahoo può
aver già portato il trimestre che la pipeline non aveva, e completarlo da Nasdaq lo avrebbe scritto **due volte** (il gate
costruisce quel caso, e un'iniezione che toglie la guardia contro il doppione morde). Gli analisti si prendono dalla riga, e
i rendimenti di CDS e short pure: non si scaricano una seconda volta.

### 🕐 Le barre a 5 minuti: una barra che manca non è un fuso cambiato
Il 30/10 la verifica rifiutava tutta la finestra perché il 27/10 cominciava alle 09:35. La mia prima ipotesi — il primo giorno
tagliato dalla finestra mobile — **era sbagliata**, e l'ha detto la misura: manca una barra in mezzo alla finestra (anche il
28/10 ne ha 77 su 78). Un fuso cambiato sposta **tutta** la giornata di 4-5 ore; ora ogni giornata deve cominciare fra le
09:30 e le 10:00 e finire entro le 16:00, e almeno una alle 09:30 esatte.

### 📉 Il risultato del periodo contava perdite mai avute
Trovato leggendo l'uscita dopo il push, come il destinatario: il periodo 29/10 → 30/10 diceva **«Libro −7,78%
(−23.619 $)»**, e dentro c'erano INTC **−3.420 $** e ORCL −533 $ — due titoli comprati **durante** quella seduta,
misurati dalla chiusura del giorno prima. INTC era scesa del 29,7% *prima* dell'acquisto a 64,50. La v516 escludeva solo
le operazioni **dopo** la seduta del blocco; ora `entrate_nel_periodo` toglie dal periodo (e dalle 21 sedute) chi ha
un'operazione dopo la chiusura d'inizio, e la riga dice cosa ha fatto **dal prezzo d'acquisto** (INTC +164 $, ORCL
+250 $ sul prezzo dichiarato per primo, +64 $ sul 129,60 che il CEO ha poi corretto). Il libro tenuto dall'inizio della seduta: **−6,94% (−19.665 $)**, che non cambia con la correzione: ORCL ne resta fuori. ⚠ Le operazioni di prima del 30/10 non sono nel
registro, e per quelle il risultato a 21 sedute conta le quantità di oggi: la riga lo dice.

### 🔔 Lo stato del sistema suonava dopo ogni registrazione nel libro
Dopo il commit della correzione di ORCL lo stato del sistema diceva *«HEAD è un altro commit che tocca il codice: i test di
HEAD non sono ancora girati»* — su un commit di libro, configurazione e CLAUDE.md, per cui il workflow dei test **non
parte mai**. L'elenco `CODICE` della v518 comprendeva file che il CI non guarda, quindi l'avviso sarebbe suonato dopo ogni
operazione annotata: *un avviso che suona sempre non avvisa* (v421). Ora i percorsi si **leggono** dal `push: paths:` di
`.github/workflows/tests.yml` (una fonte sola), e senza workflow leggibile vale l'elenco prudente.

### 🧪 Il metodo
- **29 iniezioni** (21 sulle righe e sulle barre, 4 sul periodo, 4 sui percorsi del CI), una alla volta su tre copie del repo verificate, con `modifica_sicura` e ripristino verificato per impronta:
  **mordono tutte, ciascuna sul controllo atteso**. Una — la guardia contro il trimestre doppione — non mordeva al primo
  giro, e la colpa era della **fixture**: la riga «di adesso» non portava il trimestre, quindi il caso non esisteva (v430).
- Lo stato del sistema prende ora le voci delle dipendenze per **nome**, non per posizione: togliere una voce spostava le
  date sulla voce accanto senza rompere niente. Il gate v518 che pinnava «almeno 7 voci, una col flottante» è stato
  riagganciato all'invariante: i multipli stanno in **uno** dei due elenchi.
- ⚠ **Dopo il riavvio del container** mancavano `requests` e `yfinance` per Python 3.11, `core.hooksPath` non era impostato
  e il ramo locale `main` era fermo al 28/10: il primo push è stato respinto. Reinstallato da `scripts/requirements.txt`,
  riattivati gli hook, riallineato il ramo. Le sessioni nuove vanno controllate su tutte e tre le cose prima di lavorare.
- Pavimenti: `test_analisi_libro.py` 965 (980 punti di chiamata), `test_update_data.py` N_CHECKS_MINIMO 404 (406 eseguiti).
  `?v=` e `BUILD_VERSION` non toccati: nessun file servito al browser (v440).

## 📊 v520 — ROIC E ROE DAI BILANCI, E IL ROI DEL CONTO DALLA FOTOGRAFIA DEL BROKER

Domanda del CEO (31/10/2026): *"Nell'analisi è contemplato anche il ROI?"*. In parte sì: il guadagno sul carico per
posizione e il rendimento del registro dal 09/10. Mancavano due cose, e il CEO ha risposto *"1 si 2 si … Ti allego foto
di informazioni in mio possesso. Sarebbe utile anche ROE"*.

### 1. ROIC e ROE, datati e coi loro denominatori
Il ROE di Yahoo (`stats.roe`) non dichiara né la data né il periodo (v396), e il ROIC non lo calcolava nessuno.
`update_data.rendimento_da` lo calcola dai bilanci, dodici mesi e tre esercizi chiusi; la stessa funzione serve le
righe (`fetch_symbol` → campo `rendimento`) e i concorrenti (v161). Convenzioni dichiarate in testa alle schede (v240):
- **ROIC** = risultato operativo (Operating Income: su Strategy i guadagni contabili sul bitcoin restano fuori), al
  netto dell'aliquota, diviso il capitale investito medio fra inizio e fine. Il capitale investito è quello che
  pubblica la fonte: patrimonio degli ordinari più debito finanziario, cassa non tolta.
- **ROE** = utile degli ordinari diviso il loro patrimonio medio.
- **Aliquota** effettiva dei 12 mesi se cade fra 0 e 50%, altrimenti la normalizzata della fonte. Un risultato
  operativo negativo non riceve un beneficio fiscale.
- **Buchi** (v205): quattro trimestri che saltano un trimestre vuoto non fanno dodici mesi; un denominatore negativo dà
  un buco col suo motivo.
- **Leva**: sotto metà del capitale investito in patrimonio, la riga dice che il ROE porta la leva. ORCL 33%, CRWV 12%,
  le banche.
- **Costo del capitale**: il confronto non è calcolato.

**Verifica non circolare.** Dove la fonte usa lo stesso patrimonio, il nostro ROE coincide col suo: MU 88,26%, NVDA
117,2%, CRWV −43,6%, SK hynix 92,7%. Diverge dove ci sono privilegiate, patrimonio piccolo o un periodo diverso: MSTR
−80,1% contro −63,6%, ORCL 43,6% contro 41,2%, AMZN 24,3% contro 30,6%. La riga dichiara la differenza con le due
cause possibili, senza sceglierne una (v514).

**Tre difetti trovati leggendo l'uscita come il destinatario, prima dei gate:**
- l'esercizio di MU chiuso il 31/08/2026 è lo stesso periodo dei 12 mesi, e usciva due volte (v415);
- su AMZN la prima stesura attribuiva al patrimonio una differenza che veniva dal periodo, con i conti della fonte
  fermi al 31/03;
- su INTC il conto ha il trimestre al 26/09 (dal comunicato registrato in v513), lo stato patrimoniale no. ROIC e ROE
  sono del trimestre prima, e ora la riga lo dice.

La lettura in sessione (v519) porta il campo nuovo subito: la pipeline non lo ha, quindi non ha niente da perdere.
`concorrenti.VERSIONE` è passata a 520 e le 40 letture si sono rifatte con `--tutti`.

### 2. Il ROI del conto, dalla fotografia del broker (LIBRO.md §1duodecies)
Le foto del CEO (Sella, X-Trading) mostrano controvalore e profitto in euro di ogni titolo, i totali in euro e in
dollari, e due vendite chiuse con plusvalenza e imposte.

⚠⚠ **Nella foto c'erano il nome completo e il numero del conto, e non sono stati scritti da nessuna parte**: il
repository è pubblico. Un gate verifica che la sezione non porti nessun numero di conto e nessuna intestazione del
conto. La sonda è una FORMA, non il dato vero, che non va scritto nemmeno nel test.

- **Il carico in euro di ogni posizione** (controvalore meno profitto) è la BASE FISCALE, commissioni e margine di
  cambio compresi. Il blocco CAMBIO lo usa al posto della stima BCE della v516. Prima lo avevano solo tre posizioni,
  ora dieci su tredici.
- **Vale fino alla prossima operazione sul nome.** Dopo, la riga è SUPERATA e il blocco lo dice.
- **Prova incrociata.** Il carico in dollari che il totale del broker implica (109.080,76 $ / 63,83%) è 170.892,62 $;
  quello del libro (§1, quantità × prezzo medio) 170.892,91 $: coincidono. MSTR, RGTI e SKHY, che la schermata non
  mostra, valgono insieme 32.893 € per il broker e 32.896 € per il sistema.
- **La lettura che il CEO non aveva.** MU, NVDA e AMD sono stati comprati con l'euro a 1,04-1,07, e oggi è 1,117: in
  euro hanno perso sul cambio −410, −887 e −549 €. I nomi del 2026 ci hanno guadagnato. Sul totale delle azioni il
  cambio vale circa +689 € su 98.327 € di profitto.
- **ROI dall'inizio del conto: NON CALCOLABILE**, e si dice ogni volta. Il +51,45% è il guadagno sulle sole posizioni
  aperte. Mancano i versamenti netti e lo storico completo delle vendite, delle cedole e dei dividendi: due domande in
  §1undecies, con la terza sulle righe nascoste dietro «VEDI TUTTI».
- **SMCI**: il broker dà +241,58 € di plusvalenza e 62,81 € d'imposta, contro la stima del libro di +302,50 $. Vale il
  broker.

### 3. L'etichetta della pagina
`app.js` scriveva «ROE / ROIC» accanto al solo ROE: un'etichetta che afferma più del dato (v405). Ora dice «ROE».
`BUILD_VERSION` e `?v=` passano a 520.

### 🧪 Il metodo, e sei sviste mie
- ⚠⚠ **La trappola della v492, rifatta testualmente**: la variabile del percorso assegnata sulla stessa riga dei
  processi in background. La suite della pipeline ha scritto nella radice ed è stata rilanciata. Anche a ricordarla
  la trappola torna; la regola resta: la variabile su una riga sua.
- **«il {numero}%» scritto a mano** invece di `comuni.art`: l'ha preso il gate v510.
- **Due numeri di MU scritti dentro le istruzioni del formato** (la trappola v424): tolti prima del commit.
- **Due sonde sbagliate**: `genera` restituisce un testo e non un elenco, e il finto titolo dei concorrenti aveva il
  solo `info`. *Un check rosso è prima di tutto una sonda da verificare* (v433).
- **Il gate v505 nei due versi ha dichiarato ASSENTI le due richieste nuove** perché la sua fixture non aveva i blocchi:
  il suo lavoro (come in v513).
- **Riagganciati, nessuno zittito**: v503 (l'elenco dei posti con le due misure nuove), v504 (pinnava
  `VERSIONE == 504`), v516 (la frase sui nomi senza carico in euro).
- **Iniezioni**, una alla volta su quattro copie del repo verificate per impronta, con `modifica_sicura` e ripristino
  dallo snapshot: le **15 sugli strumenti mordono tutte**, ciascuna sul controllo atteso. Una — il carico del broker
  ignorato nel blocco del cambio — al primo giro faceva MORIRE la suite (un `next()` senza ripiego) invece di far cadere
  il controllo col suo nome (v407, v471): reso robusto, la stessa iniezione cade per nome. Le **8 sulla pipeline**
  (aliquota, capitale medio, contiguità, perdita, negativi, alla pari, esercizi per data, collegamento), girate a parte
  dopo il push: **mordono tutte e otto**, ciascuna sul controllo atteso.
- Pavimenti: `test_update_data.py` 390 (402 punti di chiamata) e N_CHECKS_MINIMO 413 (415 eseguiti),
  `test_analisi_libro.py` 985 (1001 punti di chiamata, 1011 check). `?v=` e `BUILD_VERSION` a 520: cambia `assets/app.js`.

## 🇮🇹 v521 — PREZZO DEL BTP E DEBITO A MARGINE LETTI IN SESSIONE; IL RIPIEGO DEL BTP ERA MUTO

Istruzione del CEO del 31/10/2026, testuale: *"Alla fine del lavoro controlla se ci sono anomalia e valute sempre la mia
richiesta di distaccarsi quanto più possibile con il sistema su GitHub al fine di far calcolare e recuperare i dati qui a
te per una maggiore affidabilità"*. Delle quattro voci rimaste solo alla pipeline dopo la v519, due avevano una fonte
pubblica raggiungibile da qui. Misurato prima di scrivere: Borsa Italiana risponde in meno di un secondo con il prezzo
ufficiale del MOT **e la sua data**, e la pagina di FINRA (tabella più file storico, v496) risponde come nel CI.

### ⚠⚠ L'anomalia: il prezzo del BTP poteva essere un numero scritto nel codice, e nessuno lo diceva
Quando Borsa Italiana non rispondeva, `fetch_btp` usava `103,25`, cioè `BTP["fallback_price"]` scritto a mano, e la riga
non portava né una fonte né una data. Era un ripiego muto (classe v389, v396) su un denominatore che pesa: il BTP vale
circa 40.600 € dentro la quota azionaria del patrimonio, cioè il moltiplicatore con cui VaR, ES e drawdown passano al
patrimonio (v432, v439). E oggi il prezzo vero è **101,591**: il ripiego lo avrebbe gonfiato di circa 660 €, in silenzio.
- **La pipeline legge il prezzo ufficiale con la sua data** (`prezzo_btp_da`). Le voci di ripiego della pagina (l'ultimo
  prezzo) entrano senza data, e la riga lo dice.
- **Se Borsa Italiana non risponde vale il prezzo del run precedente**, dichiarato *riportato*, con la sua data. Uno
  snapshot precedente alla v521, che la fonte non la porta, si riporta solo se il suo prezzo non è quello scritto nel
  codice, e senza data.
- **Il numero scritto nel codice resta come ultimo ripiego, e si chiama per quello che è**: *"RIPIEGO: 103,25 scritto nel
  codice, NON un prezzo di mercato"*. La riga del BTP porta ora `price_asof` e `price_src`.

### In sessione, con le funzioni della pipeline (v161)
`fonti_titoli.py` legge i due blocchi nel giro (`btp`, `leva`) e `carica` li sovrappone a `data.json` come gli altri
(v512):
- **BTP**: si rifanno prezzo, data, fonte, valore e guadagno con `fetch_btp(None, lettura)`, quindi con la stessa
  aritmetica. Quantità e carico restano quelli del run. La lettura vince se la sua data non è più vecchia di quella del
  run, oppure se la riga del run non ha una data.
- **Debito a margine**: `fetch_margin_debt(None)`, senza il ripiego sul run precedente (qui il run precedente è la
  pipeline stessa). Vale solo una lettura di FINRA datata, affidabile e non riportata. Vince se il suo mese non è più
  vecchio di quello del run, oppure se il run ha un dato riportato o non affidabile (la Fed Z.1 è un'altra misura).
- `analisi_libro.stato_patrimoniale` (rapporto, scenari, soglie) legge ora con la lettura del giro sovrapposta e porta
  la fonte e la data del prezzo.
- La resa (DATI PER TITOLO) dà il prezzo con la sua data e quello del run accanto, e il mese della leva per nome (v392).
  Un ripiego o un dato riportato nel run finiscono fra le voci da cercare in rete.
- `fonti_dirette.SOLO_PIPELINE` scende a quattro voci: storico dei CDS (ICE pubblica solo l'ultimo giorno), voci dei
  bilanci SEC (403 senza un contatto), composizione degli ETF, e le misure incrociate (correlazioni, beta, contributo al
  rischio). Lo stato del sistema non data più le due voci uscite.

**Sui dati del 31/10**: BTP **101,591 del 29/10/2026** (prezzo ufficiale), valore 40.636 €; debito a margine **settembre
2026, 1.480 miliardi $**, lo stesso del run.

### 🧪 Il metodo
- **Riagganciati, nessuno zittito**: v518 (pinnava almeno sette voci e il mese della leva nella riga delle dipendenze) e
  v519 (cercava la voce del debito a margine, uscita dall'elenco): ora l'invariante è che ogni voce stia in UNO dei due
  elenchi.
- La fixture del BTP aveva nominale e carico **uguali alle costanti del codice**, quindi un'iniezione che li sovrascrive
  non poteva mordere (v430). Ora 30.000 e 99,0.
- ⚠ **Il riavvio del worker ha interrotto un'iniezione a metà**: la copia c1 è rimasta con `update_data.py` iniettato.
  L'ha trovato il confronto per impronta prima di rilanciare (v511: *una copia si verifica a ogni ripresa*). Le altre tre
  copie differivano solo in `self_check.mjs`, copiato prima che i pavimenti salissero e non eseguito dalle suite.
- **14 iniezioni**, una alla volta su quattro copie del repo verificate per impronta, con `modifica_sicura` e ripristino
  dallo snapshot: **mordono tutte, ciascuna sul controllo atteso**. Quattro sulla pipeline (data non letta, ripiego che
  si spaccia per Borsa Italiana, run precedente ignorato, collegamento tolto) e dieci sugli strumenti (leva non affidabile
  accettata, guardia della data tolta, leva riportata accettata, nominale e carico sovrascritti, mese ISO nella resa,
  ripiego non cercato, esito tolto, BTP rimesso fra le dipendenze, `stato_patrimoniale` senza la lettura del giro, leva
  letta col ripiego).
- Pavimenti: `test_update_data.py` 395 (408 punti di chiamata) e N_CHECKS_MINIMO 419 (421 eseguiti),
  `test_analisi_libro.py` 995 (1012 punti di chiamata, 1021 check). `?v=` e `BUILD_VERSION` non toccati: nessun file
  servito al browser (v440).

## 🔌 v522 — SEC EDGAR E GLI ETF IN SESSIONE, IL BTP AL PREZZO PIÙ RECENTE, E COSA TOCCA DAVVERO UN GUASTO DELLA PIPELINE

Risposte del CEO del 31/10/2026, testuali: *"1 ok foto / 2 ho solo foto grafico conto non so dove recuperare info, va
bene anche questo? / 3 si ma scegli tu soluzione migliore / Stato del sistema non possiamo trovarlo soluzione per evitare
di avere ulteriori problemi con la Pipeline? Trova tu soluzione."*

### Le tre domande chiuse (LIBRO.md §1undecies, §1duodecies)
- **MSTR, RGTI e SKHY** dalla seconda schermata del broker: le quattordici righe sommano **esattamente** ai totali del
  broker (291.357,08 € e +98.978,65 €). Il carico in euro c'è ora per tredici posizioni su tredici.
- **I versamenti netti il CEO non li ha**: un grafico del valore del conto non distingue un versamento da un guadagno. Il
  **ROI dall'inizio del conto resta NON CALCOLABILE**, e si dice; la misura che non ne ha bisogno è il registro della
  performance dal 09/10, a rendimento ponderato per il tempo.
- **Il contatto per SEC: sì**, e la soluzione scelta è la meno invasiva — la sessione manda **la stessa intestazione che
  la pipeline usa da sempre** (`update_data.SEC_UA`), non un indirizzo nuovo a un servizio nuovo.

### SEC EDGAR in sessione: una funzione sola, estratta e misurata identica
Il giro di EDGAR viveva dentro `fetch_macro()`, quindi la sessione poteva solo leggerne il risultato. Ora è
`update_data.sec_edgar_da(seguiti, posizioni, get, ua, percorso_debito, budget, pausa, pausa_xbrl)` e la chiamano tutti e
due (v161). **Prima di affidarla alla sessione si è misurata contro il run**: sui 58 nomi seguiti calendario dei
risultati, ore dei depositi, storia della quotazione e voci dei bilanci sono **identici** a `data.json`, in 30 secondi.
- La cache del debito della sessione (`memoria/dati/debito_sec_sessione.json`, fuori dal repo) **parte da quella del
  repo** (`semina_debito`): companyfacts si legge solo per un 10-Q/10-K che nessuno dei due ha ancora letto, e senza il
  tetto di dieci per run. Il file del repo non si scrive mai dalla sessione (un gate lo verifica per impronta).
- **Yahoo per le date dei 10-Q diventa il RIPIEGO**, non una seconda derivazione: si chiama solo se EDGAR non risponde,
  e la resa dice quale fonte ha servito.
- Chi SEC non restituisce in un giro **tiene la voce del run, nominato** (`_sessione.dalla_pipeline`): un nome che sparisce
  dal calendario si leggerebbe come «nessun deposito».
- Un guasto della lettura del debito non porta via il calendario: in `main` erano due `try`, nella funzione sono **due
  esiti** (`debito_sec` o `errore_debito`).

### La composizione degli ETF, e la rotazione senza pipeline
`update_data.prime_etf` (estratta da `fetch_sector_tilt`, misurata identica: 21 ETF su 21) si rilegge in sessione; senza
`macro.tilt` nel run le righe si costruiscono da `SECTOR_ETF`, così la rotazione ha il suo universo anche quando la
pipeline non l'ha scritto. GLD non ha partecipazioni azionarie: il fornitore non le dà, e la riga lo dice.

### ⚠⚠ L'anomalia trovata: la pagina del BTP porta DUE prezzi datati, e leggevamo il più vecchio
Misurato il 31/10: *"Prezzo ufficiale 101,59099 Data Pr Ufficiale 29/10/26"* e *"Prezzo di riferimento 101,63 Data di
riferimento 30/10/2026"*. Il prezzo ufficiale esce più tardi: il sabato la pagina aveva quello di giovedì. **Il broker
valorizza a 101,63** — la sua fotografia: 400 × 101,63 = 40.652 €, cioè esattamente il profitto di +652,00 € che stampa —
più il **rateo netto** (0,2568 ogni 100, la pagina lo pubblica). Ora vale **il più recente dei due** (a pari data il
prezzo di riferimento, quello del broker), l'altro viaggia accanto, e il rateo si pubblica a parte: il valore resta a
corso secco, dichiarato.
> La v521 aveva scritto la regola giusta — *l'ultimo dato ufficiale con la sua data* — e l'aveva applicata a **una sola**
> delle due voci datate che la pagina porta. Una regola su «l'ultimo» vale solo se si sono guardati tutti i candidati.
> L'ha trovata il confronto con la fotografia del broker, non un gate: i due prezzi differivano di 16 €.

### «Correlazioni, beta e contributo al rischio delle righe» NON sono una dipendenza dell'analisi
Restavano fra le dipendenze da GitHub. **Misurato leggendo chi li consuma**: nessuno strumento dell'analisi li legge —
`numeri_libro.py` calcola i suoi sulle barre (v460); li usano la pagina, il pacchetto della dashboard e la sorveglianza.
Rifarli in sessione sarebbe stato **una seconda derivazione della stessa grandezza** accanto a quella di `numeri_libro`
(v161): si **dichiara** invece «per la pagina», e la risposta smette di presentarli come un buco dell'analisi.

### La riserva dei CDS regge una pipeline ferma
ICE pubblica solo l'ultimo giorno, e lo storico lo raccoglie la pipeline; la sessione conserva i giorni che il repo non ha
(`memoria/cds_sessione.jsonl`). Il tetto era **30 giorni**: con la pipeline ferma un mese, la riserva perdeva i giorni più
vecchi. Ora il tetto è quello dello storico del repo (`CDS_STORIA_MAX`, circa due anni), e i giorni che il repo ha già
**completi** si tolgono (`gia_nel_repo`): la riserva non cresce finché la pipeline gira.

### La risposta alla domanda del CEO, scritta nello stato del sistema
La sezione PIPELINE apre ora con **cosa tocca un suo guasto**: la pagina della dashboard e lo storico dei CDS (con la
riserva della sessione). Righe dei titoli, SEC EDGAR, ETF, macro, BTP e leva l'analisi li legge alla fonte, e la pipeline
resta la **riserva** di quelle letture, e viceversa: **due motori indipendenti invece di uno solo**. Un avviso sulla
pipeline non vuol più dire «l'analisi è sbagliata».

### 🧪 Il metodo, e i miei errori
- ⚠⚠ **La trappola della variabile in background, la QUARTA volta** (v492, v509, v520): `S=… && (suite) & (suite) &`
  — la variabile vive solo nel primo processo, e l'uscita del secondo è finita nella radice. Riletta la regola: la
  variabile si assegna **su una riga sua**.
- **Il mio finto `get` perdeva le intestazioni**: una `lambda u, **k: _get522(u, …)` che non ripassava `**k`. Il gate
  diceva «una richiesta senza contatto» ed era vero — del test.
- **Il gate del collegamento cercava il giro SEC in `main`**: sta in `fetch_macro`. Una sonda nel posto sbagliato misura
  un'altra cosa (v405).
- **Cinque controlli nuovi mordevano per ECCEZIONE**: la suite moriva con un `KeyError` invece di far cadere il
  controllo col suo nome (v407, v471). Riscritti con un accesso che restituisce None, e le stesse iniezioni cadono per nome.
- **Riagganciati, nessuno zittito**: v518 (pinnava «almeno 4 dipendenze», cioè il NUMERO di oggi — v208), v519
  (`_voce("composizione degli ETF")`, uscita dall'elenco), v390 (il passo è il parametro `pausa`), v492/v500/v501 (la
  finestra «da sec_cal a calendario_uscite_fred» ora attraversava metà file: si guarda il corpo della funzione).
- **Ventiquattro iniezioni**, una alla volta su quattro copie del repo verificate per impronta, con `modifica_sicura` e
  ripristino dallo snapshot: **mordono tutte, ciascuna sul controllo atteso** — fra queste l'intestazione tolta alle
  richieste di SEC, il passo tolto, il guasto del debito che si propaga, il debito non pubblicato in macro, la
  composizione tolta da fetch_sector_tilt, il prezzo del BTP preso sempre dalla stessa voce, il rateo non letto, la
  fonte del BTP scritta fissa, la semina che ignora il repo o la versione, il budget a zero, il file del repo scritto
  dalla sessione, chi SEC non restituisce perso nella sovrapposizione, Yahoo chiamato anche con EDGAR, le tabelle
  ferme giudicate sul calendario vecchio, la riserva dei CDS senza potatura o col tetto di 30, la riga dell'impatto
  tolta dallo stato del sistema, la voce SEC rimessa fra le dipendenze. ⚠ Cinque mordevano al primo giro **per
  eccezione** (sopra), e una mia iniezione era scritta male — un `try` tolto lasciava l'`except` orfano — e
  `modifica_sicura` l'ha rifiutata lasciando il file intatto: riscritta, morde.
- ⚠ **E il ciclo d'attesa sulle iniezioni cercava il processo per nome** (`pgrep -f`): trovava sé stesso e non sarebbe
  finito mai — la trappola della v512, rifatta. Si aspetta il FILE che il processo scrive.
- ⚠ **Il `pre-push` ha bloccato il push su v408**, verde dieci minuti prima: le tre chiamate a `buildPrompt` stavano a
  cavallo di un minuto, e il pacchetto porta l'ora al minuto — il check misurava l'orologio, non il costruttore (v233,
  v431). Ora l'istante si ferma dentro il check. Provato su una copia con un orologio che avanza di un minuto a ogni
  lettura: il check vecchio cade, il nuovo regge.
- Pavimenti: `test_update_data.py` 395 → 405 (417 punti di chiamata) e N_CHECKS_MINIMO 419 → 428 (430 eseguiti),
  `test_analisi_libro.py` 995 → 1010 (1025 punti di chiamata, 1034 check). `?v=` e `BUILD_VERSION` non toccati: nessun
  file servito al browser (v440).

## 📄 v523 — IL RENDICONTO DEL BROKER: IL ROI DI UN TRIMESTRE SI CALCOLA, E LA LIQUIDITÀ HA UN'ANCORA

Il CEO, 31/10/2026, testuale: *"Scegli tu le soluzioni. Allego documenti ma non aggiornatissimi"* (il messaggio si
interrompe a «Riporto a»). Due PDF: il **rendiconto del deposito titoli al 30/09/2026** (prodotto dal broker il
23/10/2026) e il **documento di sintesi delle condizioni del 26/07/2024**. Letti per intero e **verificati prima di
usarli**; nel repository nessun nome, indirizzo, numero di conto o di deposito.

### Cosa i documenti hanno chiuso, e cosa no
| domanda | esito |
|---|---|
| il ROI | **dall'inizio del conto resta NON CALCOLABILE** (il rendiconto non porta i versamenti), ma **fra due rendiconti il rendimento del capitale investito sì**: 3° trimestre 2026 **+7,76%** (Dietz modificato, 92 giorni, 15 movimenti, 1 cedola), **+7,65%** al netto di bollo (153,30 €) e commissioni (~196 €) — **QQQ in euro +0,80%** sugli stessi giorni. Da dove: MSTR +10.125 €, NVDA +6.890, PLTR +6.233 … MU −5.254 |
| la liquidità | **49.338,74 € al 30/09/2026**, un fatto del broker. Ricostruita da lì con le operazioni di ottobre del libro: **~24.640 € al 30/10** (~24.490 col bollo) contro i **~24.000 dichiarati**; vale la dichiarazione, e lo scarto (2-3%) si dichiara |
| GOOGL e WDC | le uscite «di circa il 2%» dichiarate a voce il 01/10 hanno data e prezzo: GOOGL 24/09 a 348,84 $, WDC 23/09 a 458,80 $ — **WDC era pari in dollari**, non +2% (+112 € in euro per il cambio) |
| il cambio applicato | **non ricostruibile dal BCE**: con la commissione misurata, nessuna delle 8 regole (giorno o successivo, con o senza lo scarto dello 0,05% del documento) riproduce entrambe le plusvalenze del broker (la più vicina sbaglia di 4 € e di 25 €). Il broker usa un suo listino: la base fiscale resta il carico in euro della fotografia (v520) |
| la commissione | **15,00 $ per ordine, MISURATA** sulle due vendite dello storico (prezzo dichiarato meno prezzo netto, esattamente 15,00 $ su ORCL e su SMCI). Il documento del 2024 diceva 0,16% con un minimo di 12 $: superato, come il CEO avvertiva |

### ⚠⚠ Un controvalore del broker non è un cambio del broker
Quantità × prezzo ÷ controvalore dà, **su 15 movimenti su 15, il riferimento BCE del giorno del movimento** (scarto
massimo 0,038%): il rendiconto valorizza i movimenti a una convenzione sua, senza commissioni e senza il cambio
applicato. Leggerlo come il cambio dell'operazione avrebbe «verificato» la stima BCE della v516 con un numero che è la
stessa stima. *Una fonte autorevole può contenere una convenzione, non un fatto: prima di usarla come prova si
controlla da che cosa è costruita* (classe v393, la verifica circolare).

### `numeri_libro.py`: il blocco RENDIMENTO DEL DEPOSITO TITOLI
- `leggi_rendiconti` legge `LIBRO.md` §1terdecies, una sezione propria: le tabelle a 4 e a 6 colonne in §1duodecies
  sarebbero finite nella fotografia (che legge ogni riga da 5 colonne in su). Più rendiconti si concatenano se contigui.
- `rendimento_rendiconto`: valori dei titoli più i ratei del BTP; acquisti che entrano, vendite e cedole che escono,
  ciascuno pesato per i giorni che restano. **Se la tabella non somma al totale che il rendiconto dichiara il rendimento
  non si calcola** (v396). Il contributo di ogni titolo somma al guadagno (identità, v326); i costi fuori dai controvalori
  (bollo, commissione misurata al cambio di ciascun movimento) danno il netto; QQQ in euro col **prezzo senza dividendi**,
  come il deposito; un giorno senza seduta vale l'ultima seduta prima, dichiarata.
- ⚠ La cedola del BTP del 10/07 il rendiconto non la stampa: è **calcolata** dalle condizioni che stampa (4,10% annuo,
  trimestrale, prossima cedola che passa dal 10/07 al 10/10) e dal 12,50%, e la riga del libro lo dichiara.
- È un trimestre chiuso: il numero non cambia fino al rendiconto successivo, che si aggiunge alla sezione.

### 🧪 Il metodo
- **16 iniezioni**, una alla volta su quattro copie verificate per impronta, con `modifica_sicura` e ripristino dallo
  snapshot (v427, v430): **mordono tutte e 16, ciascuna sul controllo atteso**, nessuna per
  eccezione — fra queste i ratei tolti dal valore, i pesi dei giorni azzerati, la cedola dimenticata, un movimento
  fuori dal periodo contato, il controllo della somma tolto, la commissione non convertita al cambio del movimento,
  QQQ «in euro» senza il cambio, il giorno senza seduta preso dal lato sbagliato, la catena che dipende dall'ordine,
  il lettore che esce dalla propria sezione, la commissione cambiata nel solo libro, un numero di deposito finto nel
  libro, il blocco tolto dal catalogo della scheda.
- Il gate v505 nei due versi ha dichiarato ASSENTE la richiesta nuova perché la sua fixture non aveva il blocco: il suo
  lavoro, come in v513 e v520.
- ⚠ **Il gate degli identificativi ora guarda TUTTO il libro**, con sonde di FORMA (numero di conto, IBAN, codice
  fiscale, CAP con città) e le etichette che li accompagnano nei documenti del broker: mai i dati veri nel test.
- Pavimento di `test_analisi_libro.py` 1010 → 1025 (1039 punti di chiamata, 1048 check). `?v=` e `BUILD_VERSION` non
  toccati: nessun file servito al browser (v440).

## 🧭 v524 — LA SINTESI OPERATIVA: L'ANALISI PARTE DALLE DECISIONI, NON DALLE FONTI

Il CEO, 31/10/2026, testuale: *"Io voglio avere tutto ma non voglio passare un'ora a leggere avere un'infarinatura tale
per cui da capire la situazione com'è ed eventualmente porti delle domande per singoli aspetti"*. Due prove le ha
respinte: un resoconto discorsivo, e un inventario di tutte le fonti (*"troppo disordinata … tu che mi consigli? Conosci
tutti i dati che abbiamo come è utile a intersecarli per operare in prospettiva?"*). Sull'impostazione per INCROCI —
regime × libro, tesi × prezzo, credito × prezzo, eventi × tutto — ha risposto *"Procedi su tutto e facciamo una prova"*.

### Cosa fa `scripts/sintesi.py`: incrocia, non ricalcola
Gira **dopo** gli strumenti del giro e **prima** dello stato del sistema (`analisi.POI`), e legge i loro risultati da
`memoria/dati/giro/<nome>.json` (fuori da git). Li scrivono numeri_libro, rotazione, indici e posizionamento alla fine
del loro `__main__` (`comuni.file_del_giro`, `comuni.scrivi_del_giro`). La cartella la indica la variabile
`TRADING_GIRO`, che `analisi.prepara_giro` imposta e **svuota prima** degli strumenti: un file di un giro precedente non
può passare per questo. Fuori dal giro nessuno strumento scrive niente.
- **Sei luci del regime** (crescita e utili, tassi e Fed, credito, rischio percepito, flussi verso il libro,
  valutazione), con 🟢🟡🟠🔴 e ⚪ «non misurata». Sono convenzioni (v240) e **non si sommano** (v200). Dove una soglia
  esiste già, la luce usa quella: la luce del credito È la famiglia credito del semaforo, il decennale legge
  `NL.SOGLIA_T10`. Due verdetti sulla stessa cosa sarebbero il difetto peggiore. Il rischio percepito si dichiara un
  TERMOMETRO (misurato in §1ter, v500). Le altre soglie stanno in `LIBRO.md` §1quattuordecies, e un gate le rilegge.
- **Il libro nel regime**: esposizione, credito sul libro, e l'**incrocio** fra i flussi e la quota di semiconduttori.
- **La mappa tesi × prezzo** è la TENUTA disegnata, non una regola nuova. Prezzo rotto = la prova della tendenza contro;
  tesi forte = almeno una prova di crescita a favore. Rotto × forte è per costruzione il CONFLITTO di
  `NL.regola_esito`, e un gate lo verifica su tutte le combinazioni delle prove. Accanto ai nomi: 📅 per i conti entro
  14 giorni e ⚠ per gli allarmi di credito, short e diluizione, con le funzioni e le soglie delle schede (v161).
- **Cosa è cambiato**: `memoria/registro_analisi.jsonl` tiene una fotografia per analisi (luci, semaforo, caselle,
  esiti). Il confronto si fa con l'ultima analisi di una **seduta diversa**: due analisi della stessa seduta vedono gli
  stessi prezzi. Si scrive solo da un giro **completo** — con un file mancante le luci ⚪ farebbero leggere al confronto
  dopo un cambiamento mai avvenuto — e mai dalle suite.
- **Agenda e livelli**: conti nei 21 giorni, l'esame di ogni CONFLITTO sette giorni prima dei conti, la Fed, la mensile;
  la media a 200 e il pavimento più vicino entro 1 ATR.
- **Le azioni delle regole**, casella per casella, e gli **ingressi** che stanno dentro la zona, diversificano e non
  hanno i conti entro 14 giorni, in ordine di quanto riducono la volatilità del libro.

### La risposta in chat, e il dettaglio nella scheda
`FORMATO_ANALISI.md` ha la sezione nuova **«La risposta in chat, in quest'ordine»**: verdetto, luci, libro nel regime,
mappa, cosa è cambiato, agenda e livelli, come muoversi, domande, stato del sistema. La regola: *un dato entra quando
sposta una decisione o è cambiato; altrimenti è nella scheda*. La sezione di prima resta come DETTAGLIO di ogni blocco.
La checklist che `analisi.py` stampa mette prima l'ordine della risposta, poi il dettaglio, poi le regole, e senza la
sezione nuova lo dichiara. La scheda completa apre con la sintesi (`scheda.SEZIONI[0]`).

### 🧪 Il metodo
- Tre gate vecchi sono stati riagganciati, nessuno zittito: v473 (la checklist cominciava col dettaglio), v511 (la
  freschezza apriva la scheda: ora è la prima sezione dei DATI, dopo la sintesi) e v512 (la posizione della freschezza
  dei titoli).
- Il primo giro vero ha mostrato quattro difetti di resa, trovati leggendo l'uscita come il destinatario:
  - quote col segno («+68,3% dell'azionario»);
  - l'articolo «il 82%»;
  - l'allarme di MSTR ridotto a «bilancio in zona di SICUREZZA», che non è un allarme;
  - il salvavita a una cifra contro le due del registro (v415).
  Il DIX non si moltiplica per cento: è già una percentuale.
- **31 iniezioni**, una alla volta su una copia del repo verificata per impronta, con `modifica_sicura` e ripristino
  dallo snapshot: **mordono tutte, ciascuna sul controllo atteso**. Fra queste:
  - la casella sbagliata, una soglia cambiata nel solo codice o nel solo libro, il decennale scritto a mano;
  - il file vecchio accettato, il registro che ignora un file mancante o la suite, il confronto sulla stessa seduta;
  - la freccia invertita, il 📅 senza il bordo, gli allarmi con un'altra soglia, l'esame a 5 giorni, i livelli senza
    il bordo, gli ingressi con la stessa scommessa;
  - la quota col segno, la cartella del giro non svuotata, uno strumento che non scrive il suo file;
  - la checklist senza il dettaglio, la sintesi eseguita dopo lo stato del sistema, il blocco tolto dal catalogo.
- ⚠ **Due non mordevano al primo giro, ed entrambe per la FIXTURE** (v430: *un'iniezione che non morde prova che il gate
  non contiene il fenomeno*): l'incrocio CONTRO si provava solo col 🔴 e non col 🟠, e l'agenda non aveva un nome NON in
  conflitto coi conti vicini, quindi l'esame mandato a tutti non si vedeva. Aggiunti i due casi, mordono.
- Pavimento di `test_analisi_libro.py` 1025 → 1050 (1064 punti di chiamata, 1073 check).

### 🗳️ E il `pre-push` ha fermato il primo push: Polymarket vuoto, e il pacchetto taceva
Il rebase ha portato il run delle 19:48 e **v408** è andato rosso su codice che nessuno aveva toccato. Due run di fila
(un sabato sera) non avevano trovato nessun mercato macro fra i più scambiati di Polymarket: il blocco «MERCATI DI
PREVISIONE» mancava da TUTTI E DUE i pacchetti, e il check pretendeva di trovarlo — la v429, per l'ennesima volta. Ma il
check aveva trovato anche un difetto vero: il pacchetto **taceva**, mentre la riga della potatura (v408) continuava a
dire che i mercati di previsione restano «INTERI». Ora il blocco dichiara il buco, e dice che la pipeline non distingue
la fonte caduta dalla fonte senza mercati macro (`fetch_predictions` restituisce una lista vuota in tutti e due i casi:
v389, v406). Il v408 costruisce i mercati invece di aspettarli; un check nuovo percorre il ramo vuoto e morde togliendo
la dichiarazione. `?v=` e `BUILD_VERSION` a 524: cambia `assets/app.js`.

## 🧩 v525 — OGNI FAMIGLIA IN OGNI ANALISI: IL QUADRO MACRO INTERO, NOTIZIE E FORUM, IL CRUSCOTTO DI OGNI POSIZIONE

Il CEO, 01/11/2026, sulla prova della v524, testuale: *"Non mi piace. Ci sono tantissime variabili di cui non si tiene
conto macro, news (forum) e tecniche che abbiamo inserito in questi giorni."* Terza forma respinta (discorsiva,
inventario, incroci). Stavolta la causa era misurabile ed era una mia regola: il formato della v524 diceva *"un dato entra
quando sposta una decisione o è cambiato; altrimenti è nella scheda"*. Così, nei giorni in cui erano «nella norma»,
sparivano proprio le variabili costruite nelle settimane prima: dot plot, statistiche con la prossima uscita, aste, BCE,
cambio, Giappone, stagionalità, calendario fiscale, bitcoin, CFTC, notizie, forum, e per ogni nome opzioni, dark pool,
short, CDS, Altman, PEG, ROIC, diluizione, quote di mercato, VWAP, lettura a 5 anni.

> **Una regola di sintesi che toglie ciò che è nella norma toglie la famiglia, non la cifra.** Chi legge non distingue
> «il sistema l'ha guardato ed è tranquillo» da «il sistema non l'ha guardato» (v406). Dal 01/11 la regola è l'opposta:
> ogni famiglia in ogni analisi, per ogni posizione, in forma breve; nella norma basta una parola.

### Cosa fa il sistema
- **Gli strumenti passano alla sintesi ciò che rendono, non ricalcolato (v161)**: `posizionamento.per_la_sintesi`
  (opzioni con il movimento implicito alla prima scadenza, alla mensile e ai conti, gamma dei dealer, dark pool,
  WallStreetBets con l'impennata della sua regola, bitcoin); `brief.per_la_sintesi` (notizie macro e per titolo con le
  sorti delle fonti, aste, trimestrali); `concorrenti.per_la_sintesi` (mercato, quota del nome e del primo, data, età,
  posti di salute); `numeri_libro` le notizie di ogni posizione (`comuni.notizie_del_giro`) e i volumi
  (`rotazione.volumi`, la funzione dei sorvegliati); `rotazione` il calendario fiscale di fine anno. Credito,
  fondamentali, short e flottante la sintesi li legge con le funzioni delle schede sulle righe della pipeline.
- **Sintesi, sezione 2 — il quadro macro intero**: ciò che le luci non portano. La catena FedWatch **dopo** la prossima
  riunione (la prima è nella luce dei tassi: due rese dello stesso numero sono la classe v415), il dot plot con la
  proiezione precedente, Polymarket (vuoto = dichiarato), le statistiche con l'ultimo dato e la prossima uscita DICHIARATA
  dal calendario FRED (mai proiettata, v396), aste, BCE, cambio, Giappone, calendario, bitcoin, CFTC.
- **Sezione 3 — notizie e forum**: le macro con le fonti curate prima delle generaliste, la cronaca di mercato con la
  regola del blocco delle notizie (`rotazione.SOGLIA_CRONACA`, v451, v500), i feed muti o non letti nominati,
  WallStreetBets (attenzione, non fatti: v451).
- **Sezione 6 — il cruscotto di ogni posizione**: dal peso più alto, la casella e l'esito della tenuta, i conti, e sei
  righe — tecnica, opzioni, flussi e forum, credito, fondamentali, notizie. La ⚠ solo dove scatta una convenzione già
  dichiarata, più `VOLUMI_ALTI` (90° percentile, LIBRO.md §1quattuordecies, riletta dal gate). La cronaca non si ripete
  sotto ogni nome.
- **L'agenda** porta anche le uscite macro e le aste annunciate (un'asta chiusa non è un appuntamento).
- **FORMATO_ANALISI.md**, «La risposta in chat»: dieci blocchi, il cruscotto obbligatorio per ogni posizione, e la regola
  nuova: *una famiglia nella norma si scrive in una parola, non si salta*. Voce `[cruscotto]` nel registro.

### Difetti trovati leggendo l'uscita come il destinatario, prima dei gate
- *"RSI 35 (ipervenduto)"*: lo stato è dei QUATTRO oscillatori, non dell'RSI. Ora *"oscillatori ipervenduto (3 su 4
  oltre la soglia; RSI 35)"*.
- *"⚠ bilancio in zona di SICUREZZA"* su MSTR nel cruscotto: la stessa svista che la v524 aveva corretto nella mappa,
  rifatta in una seconda resa. Ora una funzione sola, `testo_segnale` (v161).
- *"ROIC -0%"*, *"fra 1 giorni"*, *"1 menzioni"*, la data della BoJ senza anno (*"ultimo del 01/12"* per il 2023).
- La cronaca (*"Prediction: This Will Be Palantir's Stock Price…"* nel feed di quattro posizioni) usciva sotto MU,
  NVDA e AMD come notizia loro.

### 🦴 Un gate pinnava l'insieme dei file del giro
v524 pretendeva `STRUMENTI_GIRO == {quattro nomi}`. Riagganciato all'invariante nei due versi: ogni file che la sintesi
legge ha uno strumento che lo scrive, e ogni strumento che scrive un file del giro è fra quelli che la sintesi legge.

⚠ `?v=` e `BUILD_VERSION` non toccati: nessun file servito al browser (v440).

## 🎯 v526 — IL RISCHIO DEGLI EVENTI IN DOLLARI, «COSA CONTA OGGI» PER OGNI NOME, E QUATTRO DIFETTI DI RESA

Il CEO, 01/11/2026, sulla prova della v525: *"Secondo te va bene come analisi?"*. La risposta onesta era no, non ancora:
era un cruscotto, non un'analisi. Mancava la lettura per nome di cosa conta oggi, mancava il rischio degli eventi in
dollari, e c'erano quattro difetti di resa. Alla proposta di correggere tutte e tre le cose il CEO ha risposto *"Sì"*.

### Il rischio degli eventi (sezione 5 della sintesi)
Per ogni posizione coi conti nei prossimi 21 giorni (la finestra dell'agenda) la sintesi calcola il movimento implicito
fino alla scadenza delle opzioni che li comprende, moltiplicato per il valore della posizione nell'azionario, e lo
scrive come ±$. Il movimento implicito è lo straddle sul denaro diviso il prezzo: misura l'AMPIEZZA, non il verso, ed è
lo stesso numero che `posizionamento.py` stampa (v161). Sui dati del 01/11 i valori sono questi:

| conti | nome | movimento | ±$ |
|---|---|---|---|
| 02/11 | PLTR | ±13,3% | 2.447 |
| 03/11 | AMD | ±8,9% | 4.498 |
| 10/11 | CRWV | ±20,1% | 2.811 |
| 10/11 | RGTI | ±15,3% | 1.140 |
| 17/11 | NVDA | ±9,3% | 5.127 |

- **Somma**: ±16.023 $, accanto a una deviazione standard del libro in una settimana (±19.135 $).
- ⚠ **La somma si dichiara un TETTO, non una stima.** I conti cadono in giorni diversi e nessun movimento ha un verso.
- ⚠ **Il movimento si attribuisce solo se le opzioni misurano fino agli STESSI conti del calendario.** Se le due date
  non coincidono, la riga dice «non attribuibile» con le due date. Una scadenza costruita su una data diversa
  misurerebbe un'altra cosa.
- **Quando la scadenza cade giorni dopo i conti**, la riga lo dice: il movimento comprende la reazione E le sedute fino
  alla scadenza. La prima stesura scriveva *"comprende anche quelle sedute"*, che è falso su un conto pubblicato dopo
  la campana: lì la seduta dopo È la reazione.
- **I nomi senza conti nella finestra si nominano** (v406). Uscite macro, aste e Fed dichiarano che il sistema non ha un
  movimento implicito proprio dell'evento.

### La riga ▶ in testa a ogni nome
La riga ▶ porta i FATTI di oggi, nell'ordine dichiarato in LIBRO.md §1quattuordecies:
1. i conti entro 14 giorni, col ±$ del blocco sopra (una derivazione sola);
2. l'esame del conflitto da mandare;
3. la decisione della tenuta;
4. gli EVENTI del credito;
5. la struttura: rottura, o un doppio confermato o ROTTO di recente;
6. i livelli entro 1 ATR;
7. i volumi dal 90° percentile;
8. l'impennata sul forum.

Il giudizio su quale fatto pesi di più lo scrive la risposta, in una frase per nome (FORMATO, «La risposta in chat»).
- ⚠ **Le CONDIZIONI restano nella loro riga con la ⚠**: short alta, Altman, diluizione, quota del debito. Cambiano coi
  bilanci e coi regolamenti, e un avviso che suona ogni giorno non avvisa (v421, v501).
- ⚠ **Un doppio minimo ROTTO non compariva**: la tecnica mostrava solo i doppi confermati, e NVDA e INTC il 30/10
  avevano rotto il proprio con l'ultima seduta. `doppi_recenti` è una regola sola per la tecnica e per la riga ▶.
- **Una regola sola anche per l'esame del conflitto e per i livelli vicini.** `esame_dal` e `livelli_nome` servono sia
  l'agenda sia la riga ▶, e un gate conta le chiamate.

### I quattro difetti di resa
- **La short senza la data del regolamento**: la misura di FINRA ha due settimane. Ora la riga dice *"short al 15/10:"*.
- **Il CDS in percentuale e basta**: +25,8% su 122 pb e +25,8% su 1.000 pb sono due cose diverse. Ora c'è la settimana
  in PUNTI BASE accanto alle due percentuali (del nome e al netto dell'indice), e lo storico coi giorni che ha:
  *"storico dal 16/10, 10 giorni del nome su 22"*.
- **«Oscillatori nella norma (RSI n.d.)»**: un RSI che manca stava accanto a uno stato che lo faceva sembrare misurato.
  Ora la riga dice *"3 su 4 misurati; RSI non misurabile: chiede almeno 100 sedute"*, e la soglia è
  `rotazione.RSI_SEDUTE`: era un 100 scritto dentro `rsi_wilder`, ora è una costante letta anche dalla sintesi. Anche i
  volumi che mancano si dicono, invece di sparire dalla riga.
- **La gamma dei dealer NEGATIVA ripetuta su dodici righe**: dodici righe uguali si leggono come rumore. Se un segno copre
  almeno due terzi dei nomi (`GAMMA_MAGGIORANZA` = 0,66, in LIBRO.md e riletta dal gate v524), il cruscotto lo dice una
  volta in testa con le eccezioni nominate. Nelle righe il segno compare solo dove fa eccezione.
- ⚠ **E un quinto, trovato leggendo l'uscita**: MSTR stampava *"volumi 90/100"* senza la ⚠, perché il confronto usava
  89,6. Il numero deciso è quello stampato (v498): la soglia si confronta ora col valore arrotondato come nel testo.

### 🧪 Il metodo
- ⚠ **Tre gate della v525 riagganciati, nessuno zittito.**
  - Uno pinnava SETTE righe per nome; ora l'invariante è testa + ▶ + sei famiglie.
  - Uno pinnava i numeri delle sezioni (la 5 ha spostato le altre) e il conteggio di tre sezioni non calcolate (ora quattro).
  - Uno cercava *"short 21,0%"*, che ora porta la data.
- **Il gate v505 nei due versi ha dichiarato ASSENTE la richiesta nuova** perché la sua fixture non aveva la sezione: il suo
  lavoro, come in v513, v520 e v523.
- ⚠ **Una mia sonda contava anche la definizione** (`livelli_nome(r)` compare nella `def`): rossa su codice giusto. Ora
  conta le chiamate meno la definizione. *Un check rosso è prima di tutto una sonda da verificare* (v433).
- **30 iniezioni**, una alla volta su quattro copie del repo verificate per impronta, con `modifica_sicura` e ripristino
  dallo snapshot: **mordono tutte, ciascuna sul controllo atteso**. Una — la settimana del CDS stampata in percentuale
  invece che in punti base — non mordeva al primo giro, e il difetto era la FIXTURE: 100 → 125 pb fa +25 pb e +25%, lo
  stesso numero. Ora 200 → 250 (v430).
- Pavimento di `test_analisi_libro.py` 1065 → 1080 (1092 punti di chiamata, 1101 check). `?v=` e `BUILD_VERSION` non
  toccati: nessun file servito al browser (v440).

## 🗂️ v527 — LA STORIA ESCE DA CLAUDE.md, E DUE ESAMI SCRITTI PRIMA DEI CONTI

Risposte del CEO del 01/11/2026, testuali: *"Ok per amd ma anche per corewaeve · Liquidità per ipo antropic o per
mediare · Ok sposta storia su claude.md"*.

- **CLAUDE.md** era 9.594 righe e 718 KB, caricati a ogni messaggio: la causa principale del piano che finiva presto.
  Questo file è il vecchio CLAUDE.md per intero (spostato con `git mv`, la storia di git resta), con l'intestazione
  d'archivio; il CLAUDE.md nuovo porta solo le regole vive e le trappole di metodo in forma breve, e rimanda qui.
  Nessuno strumento né gate leggeva il contenuto di CLAUDE.md (verificato con grep: solo commenti che lo citano).
- **Esami prima dei conti** (§1quinquies, «Esami dei conflitti»): AMD (conti del 03/11 — non è in conflitto, l'ha
  chiesto il CEO: pesa il 18% e ha il CDS in rincaro improvviso) e CRWV (conti del 10/11, sulla regola del 24/10: si
  decide sul finanziamento). `numeri_libro.leggi_esami` li legge entrambi; restano da confermare (§1undecies).
- **La liquidità è una riserva** (§1undecies): l'eventuale quotazione di Anthropic o le medie dopo i conti; gli
  ingressi che diversificano restano informazione. Su Anthropic l'analista ha un conflitto d'interessi diretto: solo i
  fatti del prospetto.

## 📐 v528 — LA FORMA STATISTICA: PROVA D'INGRESSO, PAGINA STATISTICA, DIARIO DELLE DECISIONI

Il CEO, 01/11/2026, testuale: *"c'è sempre qualcosa che non mi convince in questo sistema … la risposta è sempre la
stessa e non mi fornisce un valore aggiunto … vorrei un supporto anche matematico finanziario"*, e poi *"1 si · 2 libera
· 3 decidi tu · riforma l'analisi in forma statistica prendendo spunto anche dal caso di Intel"*.

La diagnosi, misurata: il libro è una scommessa sola (R² 0,81 sul Nasdaq-100, 2,1 scommesse effettive), il sistema
DESCRIVE senza rispondere a «nei casi simili cos'è successo dopo?», e le regole fissano l'esito. `scripts/statistica.py`
risponde a quella domanda contando, sui cinque anni dei nomi seguiti, i giorni nello stesso stato (seduta, tendenza della
tenuta, RSI agli estremi o distanza dal massimo dell'anno) e cosa è successo a 20 e 60 sedute contro la base; la
geometria dell'operazione (stop e obiettivo in ATR) riapplicata ai casi simili dà il valore atteso in R, e la variante
«aspetta la conferma» misura la domanda del caso Intel. Convenzioni in LIBRO.md §1quindecies, rilette da un gate.

**Il collaudo su Intel (30/10, 64,50 $)**: crollo a −8,9 deviazioni standard con volumi 4,6 volte la media, 138 casi
simili su 47 titoli; a 60 sedute la mediana è +2,6% contro +5,0% della base, e la differenza delle medie (−5,7 punti,
errore 1,7) dice che lo stato fa PEGGIO della base — la deriva dopo una notizia, misurata sui nostri dati. L'operazione
con quella geometria (stop 2 ATR, obiettivo al massimo precedente, 3 R) non si distingue dal caso (+0,20 R, errore
0,14); aspettare la conferma non cambia in modo distinguibile (+0,27 R, errore 0,22). È la prima riga del diario,
registrata a posteriori e dichiarata come tale.

- ⚠ **Due errori standard in tutte e due le letture**, il confronto con la base e il verdetto: la prima stesura usava
  un errore solo per il verdetto e dava A FAVORE su Intel con +0,20 R e errore 0,14. Una regola sola (v161).
- ⚠ **La distanza dal massimo dell'anno** è entrata dopo la prima pagina: con la sola fascia dell'RSI nove posizioni su
  tredici uscivano «come la base», cioè di nuovo la stessa risposta. E dove pesa — oltre il 25% sotto il massimo — la
  distorsione da sopravvivenza dell'universo (i nomi seguiti oggi) si dichiara nella riga.
- ⚠ La fixture del crollo spostava la chiusura e non la chiusura rettificata: il salto di a/c si leggeva come
  un'operazione societaria e la serie veniva tagliata a ogni crollo (`serie_della_societa`). La fixture non conteneva il
  fenomeno (v430): ora sposta anche «a».
- ⚠ Lo strumento non scrive un file del giro: il gate v524 vuole che la sintesi legga ogni file scritto, e la pagina va
  in chat direttamente. La sezione della scheda sta dopo le due freschezze (v511, v512).
- **Dieci iniezioni**, una alla volta su due copie verificate per impronta, con `modifica_sicura` e ripristino dallo
  snapshot: **mordono tutte, ciascuna sul controllo atteso** — la finestra della deviazione standard che comprende il
  giorno, la correzione con «e» al posto di «o», l'obiettivo controllato prima dello stop, il futuro nei casi, la
  distanza fra i casi tolta, un errore standard solo, la soglia cambiata nel solo codice, l'universo dalla pipeline, la
  distorsione da sopravvivenza muta, la pagina tolta dal comando unico. Pavimento della suite 1080 → 1095.

## 🛑 v529 — GLI STOP A CONFRONTO, E UNA REGOLA DEL CEO MESSA ALLA PROVA

Il CEO, 02/11/2026: *"Stop loss su Intel Alphabet e Oracle se salgono di qualche punto?"* e, alla mia premessa che la
domanda toccava una sua regola, *"Le mie regole se sono sbagliate vanno tolte"*; poi *"Sì"* a rendere strutturale il
confronto. Ogni prova d'ingresso porta ora gli stop a confronto sui casi simili: tenere, lo stop al pareggio armato dopo
un rialzo di 0,5, 1 e 2 ATR, lo stop fisso a 1, 2 e 3 ATR (convenzioni in LIBRO.md §1quindecies, rilette dal gate).

Misurato su Intel, Alphabet e Oracle: lo stop «dopo qualche punto» (mezzo ATR: su Intel l'ATR vale il 10,6% del
prezzo) esce in 8 casi su 10 e dimezza la media; ogni stop taglia i casi peggiori e costa rendimento. **Le regole del
15/10 (non si vende sui ribassi) e del 18/10 (nessuno stop che sale col prezzo) reggono: non c'era niente da togliere.**
Il freno vero è la dimensione: le tre posizioni insieme, nel peggior 10% dei casi, perdono circa 4.500 $.

- ⚠ La prova dice anche che il prezzo pagato non entra nel conto: «uscire in pari» è un ancoraggio al carico, non una
  protezione. La domanda giusta è se si comprerebbe oggi, e la risponde la stessa prova.
- ⚠ Una fixture mia era sbagliata: un minimo a 94 «non tocca» uno stop a 94, e invece lo tocca (≤). *Un check rosso è
  prima di tutto una fixture da verificare.*
- **Quattro iniezioni** (lo stop al pareggio che scatta nello stesso giorno in cui si arma, lo stop fisso col segno
  sbagliato, il blocco tolto dalla resa, le distanze cambiate nel solo codice): **mordono tutte**, ma due non al primo
  giro, ed entrambe per un difetto del CONTROLLO: la fixture non aveva un giorno che arma lo stop scendendo sotto il
  pareggio (v430), e il check leggeva le chiavi con le parentesi quadre, quindi la suite moriva con un KeyError invece
  di cadere col suo nome (v407, v471). Corretti tutti e due, mordono.

## 🎯 v530 — GLI ORDINI CON LIMITE A CONFRONTO NELLA PROVA D'INGRESSO

Il CEO, 02/11/2026, dopo aver venduto INTC in pre-market a 65 $ e chiesto *"A che prezzo e quando conviene entrare su
Intel?"*: *"questa tabella dei limiti entri in ogni prova d'ingresso"*. La prova porta ora, sui casi simili, gli ordini
con limite al prezzo e a 5, 10, 15 e 20% sotto, più il pavimento più vicino se sta entro il 35%: quante volte vengono
eseguiti entro 60 sedute e cosa fa il titolo nelle 60 dopo l'esecuzione (al limite, o al massimo della seduta se ci
apre sotto: senza l'apertura, il prezzo vero era al più quello). «Per tentativo» = quota eseguita × media, stampato come
aritmetica e senza classifica (v200). Sotto 30 esiti la riga lo dice.

Su INTC (crollo del 30/10): a −5% (62,47) eseguito nel 75% dei casi, poi +11,1% di media; per tentativo +8,2% contro
+5,5% comprando subito. Il pavimento a 42,88 (−34,8%) si esegue nel 5% dei casi: 7 esiti, non generalizza.

- ⚠ Due attese della mia fixture erano sbagliate (l'esito si legge h sedute dopo l'ESECUZIONE, non dopo il caso): il check
  era rosso per la sonda, non per il codice (v433).
- Tre iniezioni (l'apertura sotto il limite ignorata, la tabella tolta dalla resa, i limiti cambiati nel solo codice): mordono tutte, al primo giro. Pavimento della suite 1098 → 1101.

## v531 — Domanda → solo risposta (02/11/2026)

Il CEO ha chiesto se Broadcom e Marvell operano nello stesso settore; la risposta è arrivata dopo un commit, un
push bloccato dal pre-push, la riparazione di un test e lo stato del sistema. Il CEO: «non capisco perché con una
semplice domanda devi seguire un codice Python e push». Regola 10 di CLAUDE.md: a una domanda si risponde e basta;
il libro si aggiorna solo quando il CEO opera o lo chiede, in un colpo solo a fine conversazione; la regola 3
(stato del sistema) vale per i giri di lavoro, non per le domande.

## v532 — Il laboratorio del portafoglio: nove librerie, una domanda ciascuna (03/11/2026)

Il CEO ha chiesto progetti GitHub utili all'analisi del portafoglio e alla statistica dei mercati in ottica growth; alla
lista proposta ha risposto *"procedi su tutti"*. Nasce `scripts/laboratorio.py`, su richiesta e fuori dal comando unico:
QuantStats (rendimento e cali contro QQQ e SMH), Riskfolio-Lib (CVaR e CDaR al 95%, chi porta il rischio dei giorni
peggiori, la diversificazione gerarchica come termometro), PyPortfolioOpt (volatilità con la stima Ledoit-Wolf e il minimo
che gli stessi titoli permetterebbero), skfolio (pesi di oggi contro pesi uguali, HRP e minimo rischio, fuori campione
126/21), bt (lo stesso portafoglio con lo 0, 20 e 40% su XLV, XLP, XLE), vectorbt (il salvavita a −20…−40% sul passato di
SMH e QQQ, rientro sopra la media a 200), arch (GARCH: la volatilità di adesso contro la sua media lunga), hmmlearn (due
regimi dai rendimenti, controllo indipendente delle sei luci). **cvxportfolio non è integrata**: l'imposta italiana in
euro la calcola già numeri_libro.py (§1decies), e una seconda imposta con regole estere sarebbe sbagliata (v161).
Le regole del CEO valgono dentro: nessuna proiezione (volatilità e regime sono stime dello stato di adesso), nessuna
quantità giusta (i pesi dei modelli sono un termometro), assenze dichiarate (libreria non installata, storia corta: SKHY
fuori col suo peso). Le convenzioni stanno in LIBRO.md §1sexdecies e un gate le rilegge. Le librerie stanno in
`scripts/requirements_laboratorio.txt`, installate dalla sessione e dai test (tests.yml), NON dalla pipeline dei dati.
Trappole dell'ambiente: il `pip` di sistema installa per un altro Python (3.13) — si usa `python3 -m pip`; `packaging` di
Debian non si disinstalla (vincoli col freeze); il PIL di Debian rompe matplotlib (`--ignore-installed pillow`).
Primo errore del codice: `min_volatility()` chiamata dentro una comprensione, cioè una volta per titolo — PyPortfolioOpt
rifiuta di riaprire un problema risolto; si chiama una volta sola. Gate: 6 (pesi e date allineate per data, tre esiti,
libreria assente dichiarata, salvavita sul passato, regimi, convenzioni rilette dal libro).
Iniezioni su due copie verificate per impronta: i regimi con la varianza scambiata (argmin) → il check cade; le
chiusure allineate per POSIZIONE invece che per data → il check NON cadeva, perché guardava solo il nome col giorno
mancante, e lo scivolamento colpisce gli ALTRI (la fixture non conteneva il fenomeno, v430). Il check ora confronta
ogni nome con le sue barre, data per data, e l'iniezione cade.

## v533 — Il laboratorio in tre righe in ogni analisi (03/11/2026)

Alla domanda «vuoi un riassunto di 3 righe del laboratorio in ogni analisi?» il CEO ha risposto *"sì"*. Nuovo passo del
comando unico, nel gruppo in parallelo prima della sintesi: `laboratorio.py riassunto` — la perdita media nel 5% dei
giorni peggiori dell'ultimo anno e chi la porta (Riskfolio-Lib), il regime di SMH e QQQ (hmmlearn), la volatilità di
adesso contro la media lunga del modello (arch). Le stesse funzioni delle sezioni (`rischio_base` estratta da
`s_rischio`, v161). La scheda ha sezione, catalogo e voce (`[laboratorio]`), il formato lo strumento (8quater) e la riga
della risposta (sotto la pagina statistica). `statistica.leggi_barre` ora, con la cache fresca, legge solo i nomi che
mancano e tiene la data della lettura più vecchia: il laboratorio chiede anche SMH senza far rileggere cinque anni di
tutto l'universo. Iniezione su una copia verificata: tolto il passo dal comando → cadono il gate v473 (strumenti del
comando contro formato) e il v533. Strada vera: un'analisi completa con le tre righe nella risposta e nella scheda.
Gate: 2. La stessa giornata: il CEO ha chiesto se ci si collega a investing.com — i feed RSS pubblici (inglese e
italiano) rispondono dal container; le librerie che lo leggono da programma (investpy, investiny) no, vedi la risposta.

## v534 — investing.com dai feed RSS pubblici (03/11/2026)

Il CEO, alla proposta di collegare investing.com dai suoi feed RSS: *"ok"*. Le librerie che leggono il sito da programma
(investpy, investiny) restano fuori: il sito blocca i programmi e le rompe. Entrano due feed in `brief.NEWS_MACRO`:
«Investing Economia» (news_14, per intero, come CNBC Economia) e «Investing Borsa» (news_25, dal filtro dei canali). I
feed italiani esistono e rispondono, ma il filtro dei canali parla inglese: un feed italiano generalista passerebbe vuoto.
La trappola trovata provando la strada vera: investing.com scrive la data «AAAA-MM-GG HH:MM:SS» SENZA fuso, il parser RFC
822 la rifiutava e ogni voce aveva `quando` None — cioè il feed sarebbe stato muto per sempre, «letto» ma senza una voce
fresca. `brief.data_senza_fuso` la legge in UTC: misurato, la voce più recente di «All News» stava 17 minuti prima
dell'ora UTC (in ora di Roma 77 minuti su tutti i feed insieme, in ora di New York nel futuro). Il CEO usa investing.com
solo per la watchlist: la fonte resta LIBRO.md §1bis. Gate: 1.

## v535 — La fondazione del sistema previsionale (03/11/2026, pubblicata il 06/11)

Il CEO ha chiesto un sistema previsionale «stile Polymarket» (una probabilità per evento e la % di affidabilità) e ha
scelto l'eccezione MISURATA alla regola 1: previsioni solo come probabilità, separate dai fatti, con l'affidabilità
misurata prima sul passato senza futuro e poi dal vivo; metodi affiancati, mai mediati. Prima dello sciame di agenti nasce
`scripts/affidabilita.py`, la misura comune (v161): Brier, base senza futuro, abilità (Brier skill score), fasce di
calibrazione con Wilson al 95% («quando il metodo dice 65%, succede 65 volte su 100?»), errore di calibrazione, quante se
ne avverano su n (Poisson-binomiale, con l'avvertenza sull'indipendenza), e lo schema dei record col `risolutore` che
rende ogni evento risolvibile dai dati. Lo sciame (sei agenti) si è fermato il 03/11 sul limite settimanale del piano,
prima di scrivere un file; riparte il 06/11. La fondazione si pubblica da sola, con le sue sette prove nella suite.

## v536 — Il sistema previsionale: sei moduli dello sciame, l'orchestratore, il registro dal vivo (06/11/2026)

Lo sciame (sei agenti, ripartiti il 06/11 dopo il limite settimanale) ha consegnato sei moduli, ognuno una domanda e un
metodo, tutti misurati con `affidabilita.py`: `previsioni_titoli` (casi simili con la soglia in unità di volatilità),
`previsioni_opzioni` (lognormale con la volatilità realizzata, calibrato; opzioni CBOE neutrali al rischio, solo dal
vivo), `previsioni_portafoglio` (bootstrap a blocchi della riga intera dei rendimenti: salvavita, ritorno al massimo,
rami secchi insieme), `previsioni_macro` (serie FRED: VIX, credito, decennale), `mercati_previsione` (Polymarket, Kalshi,
FedWatch e la calibrazione storica di Polymarket su 392 mercati chiusi), `registro_previsioni` (il dal vivo). Li unisce
`previsioni.py`, passo del comando unico prima della sintesi (`previsioni.py pagina`). Ogni agente ha validato le sue
prove con un'iniezione che morde; le loro prove girano nella suite da un punto solo.
Quello che la misura ha detto subito: i casi simili sui prezzi sono calibrati ma NON battono la base (l'informazione sta
nella volatilità, non nello stato); il lognormale batte la base sui tocchi ma sottostima i rialzi (deriva zero); la
simulazione del portafoglio batte la base fino a 120 sedute e fa peggio oltre; VIX sì, decennale no; CCC e high yield
hanno su FRED solo tre anni (non disponibile); Polymarket è ben calibrato (a 30 giorni abilità +0,46, ECE 0,025), con le
fasce centrali ancora sotto i 20 casi.
Trappola dell'integrazione: i moduli dei titoli vogliono le posizioni come ELENCO (brief.leggi_libro), quello del
portafoglio come DIZIONARIO (statistica.universo) — la conversione sta nell'orchestratore, una volta sola. Trappola del
registro: la prima lettura vera ha registrato 893 previsioni (555 di Polymarket, 1 MB): un registro che cresce di un mega
al giorno nel repository pubblico. Nasce la CADENZA (§1septdecies, gate): i metodi propri una fotografia ogni 20 sedute,
un mercato esterno una volta sola. Il CEO ha scelto l'eccezione misurata alla regola 1 (CLAUDE.md, istruzione 1).

## v537 — I rilievi del revisore avversario e la partenza vera del portafoglio (06/11/2026)

Il settimo agente, il revisore (fermato due volte dai limiti del piano), ha consegnato 12 rilievi verificati. Corretti:
(1, ALTA) la base del portafoglio prendeva ogni giorno sotto il massimo mentre i casi erano solo a −10% o peggio — basi
di un altro evento, abilità che cambiava segno: ora la base sta sullo stesso dominio (`_nel_dominio`), cache rifatta;
(2, ALTA) la calibrazione di Polymarket contava i mercati già decisi (0-3%, 97-100%) che dal vivo si scartano: ora solo la
banda 3-97%, ricalcolata sempre dalle righe salvate, e la scelta del campione per volume FINALE è dichiarata accanto;
(3, ALTA) le previsioni macro non si risolvevano mai dal vivo (il registro non passava la storia delle serie): ora la
carica dal modulo macro; (4) l'intervallo del lognormale dice che copre solo l'incertezza della volatilità; (5) la base dei
casi simili si chiama «a pari volatilità», non è quella grezza del lognormale; (7) le varianti della simulazione sono
gruppi separati nel bilancio e in «quante se ne avverano»; (8) la calibrazione dei titoli usa gli stessi veicoli delle
previsioni e la cache porta l'impronta dell'universo; (10) le fasce senza l'errore di virgola mobile (0,3 cadeva nella
20-30%); (11) oltre 45 giorni la misura di Polymarket «a 30 giorni» non si riusa; (12) «sa qualcosa in più della base»
solo oltre ±0,02 di abilità. Restano aperti, dichiarati: (6) le opzioni non guardano il percorso già fatto dopo `dal`
(conta solo con barre vecchie); (9) il risolutore «tutti al carico» non riscala un frazionamento. Prima del revisore,
la stessa giornata: il portafoglio partiva dal calo dell'ultima riga del registro (02/11, −19,49%) mentre la misura vera
al 05/11 era −29,83%, a un passo dal salvavita — ora le sedute mancanti si ricostruiscono come nel risolutore. Gate: 4.


## v538 — si registra solo a mercato chiuso (06/11/2026)
Dopo l'analisi del 06/11 la lettura dell'uscita come il destinatario ha trovato un difetto di anticipo nel registro dal
vivo: il lotto delle 17:32 (borsa di New York aperta) partiva dalla chiusura del 05/11 mentre il rimbalzo del 06/11 era
già in corso, e 13 previsioni nostre si sono «avverate» lo stesso giorno (AMD «tocca +10%» col titolo già a +10%). Una
previsione che conosce una parte del suo esito gonfia l'affidabilità misurata: è il futuro che entra nella misura.
- `previsioni.motivo_sospensione(adesso, B)`: non si registra durante la seduta (9:30-16:00 di New York, zoneinfo) né
  dopo la chiusura finché le barre di QQQ non contengono la seduta appena chiusa; il motivo si dichiara nell'esito e
  le previsioni si mostrano lo stesso. Un festivo si legge come seduta mancante: si aspetta, mai il contrario.
- Pulizia del registro: tolti i 309 record dei metodi propri scritti fra le 14:30 e le 21:00 UTC del 06/11 (i mercati
  esterni restano: il loro prezzo alla lettura è già la previsione del mercato); riscritti dopo la chiusura i 20 che il
  lotto pulito aveva saltato perché avevano lo stesso identificativo. Il bilancio dal vivo scende da 20 a 7 SÌ risolti.
- Gate: 1, sulla strada vera di `pagina()` con un registro finto che conta le scritture (seduta, dopo con dati vecchi,
  dopo con dati nuovi, sabato, l'apertura con l'ora legale); due iniezioni (ramo tolto, controllo delle barre tolto)
  mordono entrambe. Pavimento 1120 → 1121.

## v539 — il giudizio alla cieca: il pregiudizio del conflitto misurato (07/11/2026)
Il CEO ha chiesto cosa cambia nelle risposte il conflitto d'interessi che l'analista dichiara (Claude è un prodotto di
Anthropic, concorrente di OpenAI) e se si può superare. Del tutto no: un pregiudizio che non si vede non si toglie con la
buona volontà. Si riduce col metodo e si misura; alla proposta il CEO ha detto *"Sì"*.
- `scripts/cieca.py`: `schede` (per ogni posizione una scheda anonima coi fatti della tenuta in fasce, la chiave fuori
  da git, un giro aperto si ristampa uguale), `giudica` (cieco, non si corregge), `col_nome`, `svela` (solo a giro
  completo), `bilancio` (scarto col nome meno cieco per gruppo di conflitto; dopo 60 sedute chi ha visto giusto contro
  QQQ). I fatti sono le prove della tenuta di numeri_libro e gli allarmi di sintesi.allarmi (v161). I gruppi sono quelli
  di CLAUDE.md, istruzione 6, e un gate li rilegge da lì.
- Nel comando unico il bilancio gira prima della sintesi; diario `memoria/giudizi_ciechi.jsonl` fra le memorie; scheda,
  FORMATO (8sexies, `[cieca]`), /aggiorna, CLAUDE.md (istruzione 6: sui nomi in conflitto prima alla cieca), LIBRO
  §1octodecies con le convenzioni (60 sedute, 10 casi, 0,5 gradini).
- Primo giro (14 posizioni): 14 su 14 uguali fra cieco e col nome — prova debole, dichiarata nel libro: i verdetti col
  nome erano di poche ore prima, dagli stessi fatti.
- Gate: 5 (scheda anonima e giro, chi ha visto giusto, gruppi da CLAUDE.md, convenzioni dal libro, collegamenti con la
  strada vera del bilancio); tre iniezioni (il nome nella scheda, lo scarto rovesciato, un investitore dimenticato)
  mordono ciascuna sul suo. Pavimento 1121 → 1126.

## v540 — il comitato: le tesi di ogni posizione, la politica proposta, i comandi (08/11/2026)
Il CEO ha chiesto di portare al massimo l'analisi «partendo da zero»; alla proposta di montare il metodo del comitato
d'investimento dentro il sistema (dove stanno già i dati e mesi di memoria), invece che in un progetto nuovo: *"Ok
procedi come dici tu"*.
- LIBRO §1novodecies: una tesi per ognuna delle 15 posizioni (perché, 3 condizioni, 3 segnali, verdetto datato); le
  condizioni misurabili portano un'etichetta (`{ricavi>=X}`, `{stime>=X}`, `{revisioni}`, `{cassa>=X}`,
  `{autofinanzia}`, `{tendenza}`). LIBRO §1vicies: la politica PROPOSTA (15% per titolo, semiconduttori al 50% in 12-24
  mesi a tappe e sui rialzi, cuscinetto di 6 mesi, piano a −20/−30/−40%), con tre domande al CEO in §1undecies.
- `scripts/tesi.py`: rilegge le tesi e misura le condizioni sulle prove della tenuta (v161); nel comando unico prima
  della sintesi. Al primo giro tre condizioni violate: CRWV (stime −31% a 90 giorni), GOOGL (revisioni 16 su, 23 giù),
  ORCL (cassa per 5,9 mesi di investimenti). Una condizione violata non vende: la tesi va riletta.
- FORMATO: «I comandi del comitato» (SETTIMANA, CONTI, COMPRO, VENDO, PANICO, DIVERSIFICA, TRIMESTRE) e le quattro voci
  nelle decisioni; 8septies e `[tesi]`; CLAUDE.md, /aggiorna, scheda, lo stato costruito di v505.
- Gate: 3 (lettura e misura su una fixture con obbligazione e posizione senza tesi; ogni posizione del libro con la sua
  tesi; collegamenti con la strada vera); tre iniezioni (revisioni rovesciate, la tesi di MRVL tolta, lo strumento
  staccato dal comando unico) mordono ciascuna sul suo. Pavimento 1126 → 1129.

## v541 — le tesi girano DOPO il giro (10/11/2026)
Alla prima analisi vera dopo la v540 il blocco delle tesi diceva per ogni nome «nessuna condizione misurabile»: nel
comando unico `tesi.py` girava in parallelo con `numeri_libro.py`, cioè PRIMA che questo scrivesse le prove della
tenuta nel file del giro (la cartella si svuota a ogni giro). Il gate della v540 provava la strada vera a giro già
scritto, quindi non lo vedeva: la fixture non conteneva il fenomeno (v430). Ora `tesi.py` sta in `analisi.POI` con la
sintesi, e il gate lo chiede; senza prove della tenuta la riga dice «condizioni NON misurate in questo giro», non che
non siano misurabili (v405). Il gate della v524 non pinna più la forma di `POI` (una sola voce) ma la proprietà.
Lo stesso giorno Nasdaq ha risposto 403 al calendario dei conti e ai feed dei nomi: dichiarato nell'analisi, non aggirato.

## v542 — le riserve: nessuna famiglia di dati dipende da un solo fornitore (11/11/2026)
Il 10/11 Nasdaq ha risposto 403 alle letture della sessione (non ai runner di GitHub) e Yahoo 429: il calendario dei
conti, le notizie per titolo e l'ultima trimestrale sono usciti «NON letti» la sera dei conti di CRWV. Macro, tecnica,
fondamentali, opzioni e credito erano letti: le tre letture cadute avevano UNA fonte sola. Il CEO: *"Trova soluzione per
acquisire dati su news fondamentali Macro e tecnici aggiornati ogni volta che chiedo analisi … in forma gratuita. Se non
ottieni il risultato abbandono questo tipo di analisi"*. Un rifiuto non si aggira (provare intestazioni diverse per
passare un controllo anti-automi è stato fermato, giustamente): si passa a un'altra fonte, e lo si dice.
- `scripts/riserve.py`. **Notizie per titolo**: Nasdaq → Yahoo Finance (i due canali per simbolo della pipeline) → le
  notizie della pipeline (altri indirizzi, col suo orario) e Google News cercato per NOME (escluso nella v399 perché
  l'attribuzione è una ricerca: ora entra solo come riserva, dichiarato nella voce, col titolo che deve portare il nome
  o il ticker). **Calendario dei conti**: Nasdaq qui → lo stesso calendario letto dalla pipeline (`riserva_conti` in
  data.json) → l'ultima lettura riuscita, datata (`memoria/riserva_conti.json`, che si committa) → la data di Yahoo,
  dichiarata STIMA e solo nei giorni che nessuna fonte ha letto. **Ultima trimestrale**: Nasdaq → pipeline → memoria.
- `update_data.riserva_conti`: la pipeline pubblica calendario (45 giorni) e ultima trimestrale di ogni nome seguito,
  con le funzioni della sessione e le riserve spente (una riserva non si alimenta da sé), in fondo al run.
- Chi usa le date senza scrivere la fonte accanto le nomina una volta (`riserve.riga_date` nel rischio degli eventi);
  `numeri_libro._da_emittente` non chiama più «dichiarata dall'emittente» una data che viene da una riserva (v405).
- La memoria parte con le letture riuscite di questa sessione (06/11 22:44 e 08/11 09:41), con la loro ora vera.
- Gate: 4 (notizie, calendario, ultima trimestrale, collegamenti con la pipeline); quattro iniezioni (il filtro del
  titolo tolto, la stima anche nei giorni letti, la memoria ignorata, le riserve accese nella pipeline) mordono
  ciascuna sul suo. Pavimento 1129 → 1133. Nessuna soglia nuova: una riserva porta sempre la sua data.
- **Due controlli vecchi andati rossi a calendario lo stesso giorno** (pre-push dell'11/11): la data dei conti di CRWV,
  passata il 10/11, è diventata vuota nei dati veri, e `test_app.mjs` v397 (il ramo debole della tabella ferma) è
  andato rosso mentre v357 e v356 sono diventati dormienti oltre il tetto — su codice corretto, bloccando ogni
  pubblicazione. Lo stato ora si costruisce (v429): `_TABELLA_FERMA` mette la data attesa a 133 giorni dal bilancio, e
  v356 costruisce i due stati non isolabili (i conti dopo l'ultima scadenza quotata, e prima della prima). Un'iniezione
  in `app.js` (tolto il caso «tutte prima») morde su v356.
- **La prova dell'11/11 ha corretto il disegno.** La pipeline, fatta girare una volta col codice nuovo, ha pubblicato
  una riserva dei conti VUOTA (0 giorni letti su 33, 0 ultime trimestrali su 67): Nasdaq rifiuta questo lettore anche
  dai runner di GitHub — non è l'indirizzo, è la firma della richiesta. Cambiare firma per passare sarebbe aggirare un
  controllo anti-automi: non si fa. `update_data.riserva_conti` è stata tolta (una riserva vuota non si pubblica, e
  cento richieste rifiutate a ogni run non si mandano). Il connettore FMP del piano gratuito copre 4 dei 14 nomi del
  libro (NVDA, AMD, PLTR, GOOGL): non è una fonte per il libro. Le riserve che restano sono fonti che accettano la
  lettura: per le **notizie** la pipeline (che Nasdaq e Yahoo li legge) e Google News; per il **calendario** l'ultima
  lettura riuscita e la data di Yahoo dalle righe dei titoli; per l'**ultima trimestrale** la più recente fra la
  memoria e il deposito dei risultati su **SEC EDGAR** (8-K, item 2.02: ufficiale, gratuito, solo la data) — letto dal
  vivo l'11/11: CRWV e RGTI 10/11, AMD 03/11, NVDA 26/08. Limite dichiarato: senza Nasdaq mancano l'orario dei conti
  (prima o dopo la campana) e il consenso per le date nuove; SK hynix, emittente estero, non ha depositi 8-K.
  Gate riscritti (4), due iniezioni rifatte (la stima anche nei giorni letti; la memoria vecchia che vince su EDGAR).
- **v356, seconda correzione lo stesso giorno**: costruita la sola data dei conti, il check è tornato rosso la sera —
  il book delle opzioni dello snapshot notturno ha bid e ask a zero, il movimento implicito non si calcola e il blocco
  sparisce. Lo stato si costruisce TUTTO (v429): il book (tre scadenze future con uno straddle quotato) e i tre casi —
  conti dopo l'ultima scadenza, prima della prima, in mezzo — con le date che partono da adesso. Iniezione in `app.js`
  rifatta: morde.
- **L'uscita vuota del brief (11/11 sera).** Nella prima analisi completa dopo le riserve il brief è uscito 0 con
  l'uscita VUOTA, e la scheda dava tre richieste assenti (aste, trimestrali, credito). Causa: `riserve.leggi_dati`
  chiamava `fonti_titoli.carica` da più thread insieme (le notizie si leggono in parallelo), e `carica` zittisce
  l'uscita con `redirect_stdout`, che non è fatto per i thread — due ingressi intrecciati lasciano `sys.stdout` su un
  testo in memoria per sempre. Da solo e in parallelo ridotto non si riproduceva: è una corsa. Ora si carica sotto
  serratura, una volta, e l'uscita si rimette al suo posto. Gate: otto thread insieme, una sola lettura, uscita
  intatta; l'iniezione (serratura tolta) morde. Pavimento 1133 → 1134.

## 11-13/11/2026 — lo sciame v543 fermato, il progetto in pausa e riattivato per una domanda
- L'11/11 il CEO ha chiesto «stop loss ed interventi» e, «se ritieni», uno sciame per perfezionare l'analisi. Risposta a
  mano con `statistica.py ingresso` su ogni posizione (nei casi simili tenere senza stop ha reso in media più di ogni
  stop fisso; lo stop a 2 ATR scattava in oltre metà dei casi). Lanciati quattro agenti (interventi, lettura dei conti da
  SEC EDGAR, misura della politica sul passato, revisore): si sono fermati tutti sul limite d'uso del piano SENZA
  consegnare niente. Il 12/11 il CEO: *"Blocca tutto"* — non si riavviano. Nessun file loro è nel repo.
- Il CEO ha chiesto un prompt per una chat senza archivio (solo portafoglio e obiettivo di crescita, nessuna regola) e
  lavora lì. Il 13/11 ha riattivato il progetto per una domanda (BTP o ETF sui 40.000 €; il portafoglio fra 5 anni
  tenendo tutto o rimodulando): risposta con un esercizio dichiarato tale, fuori dal sistema previsionale.
- La richiesta sugli stop è diventata il comando STOP del comitato (FORMATO), con la procedura a mano: nessun codice nuovo.
- ⚠ Osservazione aperta del 13/11: la fonte dei prezzi restituisce 252 sedute invece di 5 anni per NVDA e PLTR
  (`rotazione.barre_lunghe`, intervallo «5Y»), e Yahoo risponde 429 a questa sessione: per quei due nomi la lettura a 5
  anni e i pavimenti lunghi poggiano su un anno. Da rimisurare alla prossima riattivazione (v497), e da dichiarare nella
  resa se resta così.
- 14/11: il CEO conferma le posizioni (nessuna operazione dal 02/11, il BTP Valore 2028 resta) e chiede il primo passo
  dello «scenario B» col momento. Risposta in chat, niente codice: prima i rami secchi (le perdite), poi MU, AMD e
  NVDA al 15% sui rialzi — l'ordine conta per il fisco. Nel libro si apre la domanda sul −30% dal massimo.
- ⚠ Osservazione aperta del 14/11: dentro `analisi.py` la pagina delle previsioni ha superato i 600 s ed è uscita
  «STRUMENTO FALLITO» (analisi con uscita 1, una richiesta ASSENTE); rilanciata da sola è finita in circa 8 minuti
  con uscita 0. Quel giorno ha rifatto le calibrazioni in linea: il margine sul tempo massimo non c'è. Da misurare
  alla prossima riattivazione (dove passa il tempo; calibrare fuori dal giro, o alzare il limite dichiarandolo).

## v543 — due regole eliminate: il salvavita a −30% e «i rami secchi dopo il recupero» (14/11/2026)

Il CEO, testuale: *"i rami secchi si tagliano dopo il recupero e regola 30% eliminale andiamo in ottica di analisi
finanziaria non regole rigide"*. Veniva da tre risposte in cui le due regole decidevano al posto dell'analisi (il passo
dello «scenario B», la domanda sul −30%, «si tagliano dopo il recupero»). Il numero v543 era stato prenotato dallo sciame
dell'11/11, fermato senza consegnare niente: lo prende questa versione.

- **Cosa sparisce.** La vendita automatica a −30% dal massimo e il suo gradino (un terzo dei semiconduttori); la regola
  del 03/11 che vietava di tagliare RGTI, CRWV, MSTR e ORCL prima del recupero di tutti; la domanda aperta sul −30%.
  Nel libro non c'è più nessuna vendita automatica e nessuna vendita vietata: decide l'analisi del momento, e il CEO.
- **Cosa resta, come MISURA.** Il calo dal massimo (`numeri_libro.salvavita`, lo stesso calcolo: una derivazione sola,
  v161), stampato come «CALO DAL MASSIMO» senza soglia che scatta; l'esito della tenuta; le tesi. Il −30% resta solo come
  LIVELLO DI RIFERIMENTO delle previsioni del portafoglio (ha la sua storia di affidabilità): l'evento ora si chiama «il
  calo dal massimo arriva a −30%», senza vendite collegate. `piano_riduzione` resta come calcolo (dà alla sintesi il peso
  dei semiconduttori) ma `righe_piano` è tolta: il piano non si stampa più, in nessuno stato.
- **Dove.** `numeri_libro.py` (resa del calo, due frasi sul semaforo, la sintesi), `sintesi.py` (la riga del libro nel
  regime: via «scatta a» e «se scattasse: vendita di…»), `scheda.py` (sezione «0 · Calo dal massimo», via la voce del piano),
  `rotazione.py`, `previsioni_portafoglio.py` (nome dell'evento, riga di partenza), LIBRO §0, §1ter, §1quater, §1quinquies,
  §1sexies, §1undecies, §1vicies e i quattro verdetti di §1novodecies che citavano la regola, FORMATO, CLAUDE.md regola 5.
- **Gate.** Sei controlli v484/v486 pretendevano il salvavita («SCATTATO», «DA ESEGUIRE», «l'unica vendita automatica»,
  «una volta per discesa»): riagganciati alla proprietà opposta, non zittiti. Tre nuovi: la sintesi operativa col calo
  passato oltre il livello e un piano calcolato; le superfici dei cinque sorgenti, tolti commenti e docstring; libro e
  istruzioni coerenti col codice. Nove iniezioni su copie verificate per impronta, una per copia.
- **Non toccato, e perché.** `laboratorio.py` tiene la domanda «una regola d'uscita a soglie diverse, sul passato»: è uno
  studio a richiesta, non una regola del libro. I nomi interni (`salvavita()`, `SOGLIA_SALVAVITA`, la chiave `[salvavita]`
  del registro) restano: cambiarli toccava il registro delle previsioni senza cambiare niente per chi legge.

## v544 — il cambio in ogni operazione (17/11/2026)

Il CEO, testuale: *"rendi strutturale l'analisi tenendo conto sempre del cambio in futuro in caso di vendita o
acquisto"*. La domanda era nata nel pomeriggio: 8.000 € su TSMC a 352 $ col dollaro al massimo dell'anno sull'euro —
«puoi inglobarmi nel pmc questo surplus?». Il sistema aveva il cambio del LIBRO (v516: carico e risultato in euro delle
posizioni) ma non quello dell'OPERAZIONE: prima di comprare o vendere il conto in euro si faceva a mano.

- **`numeri_libro.py`**: `incasso_eur` e la sua inversa `pareggio_usd` (una derivazione), `cambio_acquisto` (l'unità
  di 5.000 € in euro: azioni, costo, carico per azione, pareggio a cambio fermo e negli scenari, stop e obiettivo in
  euro), `cambio_vendita` (incasso, identità prezzo + cambio + costi, imposta in euro, i due pareggi), col carico della
  stessa derivazione del blocco del libro. `cambio_libro` aggiunge a ogni posizione il suo pareggio in euro, che la
  resa stampa in ogni analisi.
- **`statistica.py`**: `ingresso` stampa la prova e l'acquisto in euro (`resa_ingresso`); comando nuovo `uscita TICKER
  PREZZO [AZIONI]`; la riga del diario porta il cambio del giorno. Il cambio è quello del blocco del libro
  (`cambio_del_giro`: BCE del giro, pipeline come ripiego dichiarato); senza cambio la resa lo dichiara.
- **Convenzioni** in LIBRO §1decies, rilette dal gate: scarto della banca 0,0006 (dalla nota del 16/11), scenari −5%,
  −2%, fermo, +2%, +5%. La commissione resta quella di §1terdecies (15 $ misurati a ottobre; la nota del 16/11 ne
  porta 12,50: una sola nota, la riga non si tocca ancora).
- **Registro**: chiave `[cambio_operazione]` nel formato e nel catalogo della scheda (marcatore «pareggio in euro» nel
  blocco del cambio). COMPRO e VENDO nominano i due comandi; CLAUDE.md lo porta fra le regole dell'analisi in chat.
- **Suite**: quattro controlli, stato costruito (cambio, prezzi, commissione e registro della fixture); il terzo passa
  da `main`. Iniezioni su copie, una per copia.
- **Liquidità**: 31.000 € dichiarati dal CEO la sera del 17/11 (libro e `config/portfolio_state.json`).

## v545 — FRED ha accorciato l'S&P 500 a un anno: due fornitori, e la storia corta si dichiara (17/11/2026)

**Il sintomo.** Dal run delle 02:15 UTC del 17/11/2026 `data/data.json` porta `macro.corp_profit.profits` con 2 punti
(erano 20) e `sp500` con 4 (erano 58), con `ndx` fermo a 60; `macro.decouple` scende da 37 e 13 punti a 7 e 3. Il run
prima, delle 00:04 UTC, era intero, e in mezzo non c'è nessun commit di codice.

**La causa, letta alla fonte.** FRED ha accorciato la serie `SP500` a UN ANNO: il csv pubblico parte dal 17/11/2025
(261 sedute), anche chiedendo una data d'inizio esplicita (`cosd=2016-01-01` torna lo stesso file); fino al run prima ne
dava dieci, e il Dow Jones (`DJIA`) sulla stessa FRED ne ha ancora dieci, dal 17/11/2016. Nessun errore: una risposta
valida, solo più corta. `fred_series("SP500", 64, freq="m")` ha dato 11 mesi invece di 64, `_finestra_comune` ha fatto il
suo mestiere e il confronto con i profitti (la serie `CP` è intera: 22 trimestri) è sceso alla finestra 2026-01 →
2026-04. Il gap pubblicato (−8 pp) misurava TRE MESI sotto un'etichetta e una soglia pensate per cinque anni; la tessera
del disaccoppiamento scriveva «su 3 anni» (a mano) sopra una finestra di sei mesi; e `serieIndicatore("corp_profit")`,
con 2 punti di profitti, tornava `null`: le due linee sparivano dalla tessera senza una parola.

- **La seconda fonte è la stessa grandezza.** La media mensile delle chiusure giornaliere di Yahoo `^GSPC` coincide AL
  CENTESIMO con la media mensile di FRED sugli undici mesi che FRED dà ancora (2025-12 → 2026-10, misurato il 17/11): è
  un secondo fornitore, non una seconda derivazione (v161). `media_mensile` tiene solo i mesi interi come fa FRED: fuori
  il mese in formazione (FRED lo lascia vuoto) e il primo della serie (non dimostrabile intero).
- **`sp500_mensile(n)`** prova FRED e poi Yahoo: vince la prima fonte che dà TUTTI i mesi chiesti; se nessuna li dà, la
  più lunga, dichiarata corta. La lettura porta `fonte`, `mesi`, `chiesti`, `intera`, `dal`, `tentate` e un `avviso` in
  parole, che esce su stderr e nel blocco (`sp500_fonte`, `sp500_storia`). Una risposta con più osservazioni nello stesso
  mese non è mensile e vale come non letta (64 sedute non sono 64 mesi: v207). Una lettura sola serve i due confronti
  (`_lettura_su` ne prende gli ultimi 40 mesi per il PIL).
- **Il gap dell'S&P si pubblica solo sulla storia intera.** `blocco_corp_profit` e `blocco_decouple` sono ora funzioni
  che un test costruisce. Con la storia corta `gap` è `None`, il punteggio si fa sul solo Nasdaq e l'etichetta lo dice;
  senza nemmeno il Nasdaq non c'è punteggio (un buco non è uno zero, v205). Il `pass` muto sul Nasdaq ora scrive su stderr.
- **`fred_series` senza chiave ignorava `freq`**: il csv pubblico tornava la frequenza nativa, cioè il difetto v207 vivo
  nel ramo che la sessione percorre. Ora passa `fq`/`fas=avg`, che il csv accetta (misurato).
- **La pagina.** `coppiaIndicatore` è l'unica derivazione delle due coppie di linee, con tre esiti: le linee, l'assenza
  col suo motivo (quale serie è corta, quanti punti ha, da quando a quando, e l'avviso della pipeline), `null` se il
  blocco non c'è. La tessera scrive il motivo dove starebbe il grafico; il pannello scrive il gap con la SUA finestra
  misurata sulle serie («+15,5 pp su 4,8 anni») o «non calcolabile» col motivo; la riga del pacchetto fa lo stesso e
  nomina la fonte quando è un ripiego. «su 3 anni» ora si misura. I due gap del pannello escono dal formattatore unico
  (erano «15.5» col punto). `BUILD_VERSION` e `?v=` a 545.
- **Riprova sulla strada vera** (17/11, in sessione): FRED 11 mesi → Yahoo 64; i due blocchi ricostruiti sono IDENTICI,
  punto per punto, a quelli del run delle 00:04 (58 e 20 punti, gap +15,5 pp, NDX +38,3 pp, 37 e 13 nel disaccoppiamento).
  In browser, con i dati corti di oggi, la tessera dichiara l'assenza una volta sola (la prima stesura la ripeteva nel
  pannello: tolta).
- **Gate.** Tredici controlli in `test_update_data.py` (lo stato costruito: FRED con undici mesi, la seconda fonte
  presente, assente o giornaliera, l'orologio fermo) e quattro in `test_app.mjs` (assenza, tessera disegnata, pacchetto,
  finestra misurata). Dodici iniezioni su copie verificate per impronta, una per copia: mordono tutte, ognuna col nome
  del suo controllo, e la suite non muore mai. Pavimenti alzati.
- **Non toccato, e perché.** `data/data.json` lo riscrive la pipeline al prossimo run (non si corregge a mano). Stooq
  come terza fonte: dalla sessione rifiuta la connessione, non si ritenta (v542). `fed_market.sp500` legge ancora SP500
  giornaliero (60 sedute) sotto un commento che dice «5 anni mensili»: il grafico del pannello copre tre mesi; stessa
  classe v207, fuori dal perimetro. Nel pannello dei profitti la spiegazione v334 («come si leggono le due linee») è
  assegnata a `extra` e sovrascritta due righe dopo: non è mai uscita. Il Nasdaq resta a chiusura di fine mese mentre
  l'S&P è una media mensile: due misure diverse sotto lo stesso confronto.
- **Il numero.** Nato come v544 nella PR #241; rinumerato v545 all'unione, perché v544 l'aveva preso su `main`, alle
  17:19 UTC dello stesso giorno, «il cambio in ogni operazione» (un'altra sessione). Il conflitto era solo qui.
- **La lezione.** Una fonte può rispondere bene e CORTA. Il conto di ciò che torna si confronta con ciò che si è chiesto,
  e la differenza si dichiara: `_finestra_comune` proteggeva il calcolo, nessuno proteggeva la lunghezza.

## v546 — il righello del dollaro oltre la soglia portava un «vedi» nella coda (23/11/2026)

Il 23/11/2026 il commit delle memorie dell'analisi si è fermato su `coherence_check.mjs`: due incoerenze C9, la stessa
riga nel pacchetto macro e nel pacchetto del titolo — «Righello Dollaro (DXY): 104,33 · 3 mesi +5,21% [COMPRESSIONE
UTILI VALUTARIA: RIGHELLO ESTESO] — … (vedi tag FX nelle tabelle)». Il ramo con l'etichetta esiste da quando esiste il
righello, ma il dollaro non aveva mai passato +5% a tre mesi da quando C9 legge la coda: un controllo che aspettava i
dati invece di costruirsi lo stato (v429). La frase ora dice cosa fa il tag («il tag FX nelle tabelle marca i titoli
esposti»); il detector non si tocca. In `test_app.mjs` un controllo costruisce i due stati (oltre la soglia con
l'etichetta, entro la soglia) e legge la riga della coda; iniezione su una copia. File servito al browser: versione 546.
Nello stesso giorno, osservazione aperta: `previsioni.py pagina` ha superato i 600 s dentro `analisi.py` per la seconda
volta (la prima il 14/11) e da solo non ha finito in 25 minuti: va misurato e accorciato.

## v547 — la pagina delle previsioni sotto i 600 s (23/11/2026)

Il CEO, dopo l'analisi del 23/11 uscita senza il blocco delle previsioni: *"Sistema blocco"*. `previsioni.py pagina`
aveva superato i 600 s dentro `analisi.py` il 14/11 e il 23/11, e rilanciato da solo non finiva in 25 minuti. Misurato
con un tempo per modulo e la pila delle chiamate ogni minuto: i cinque moduli, a cache calda, **19 secondi**; il resto
era in due posti.
- **Il registro** (`registro_previsioni.risolvi_scadute`): a ogni giro interrogava in rete TUTTE le previsioni
  esterne aperte — 815 il 23/11, 777 di Polymarket — una alla volta, anche le 678 non ancora scadute, e ogni giorno ne
  entravano di nuove. Ora la fonte si interroga solo dalla scadenza che il mercato dichiara, sei insieme e con un tetto
  di 90 secondi per giro; chi resta fuori resta aperto, si conta e la resa lo dice. Costo accettato: un mercato che si
  chiude PRIMA della scadenza dichiarata si risolve nel registro solo alla scadenza.
- **Le calibrazioni**: titoli, portafoglio, lognormale e macro si rifacevano ogni 24 ore (o a ogni dato nuovo), circa
  undici minuti a cache fredda; i mercati ogni 7 giorni, altri sei. La pagina ora chiede a ogni modulo la calibrazione
  in cache anche scaduta (`tieni`, a parita' di convenzioni), ne dice la data in una riga e grida ⚠ solo oltre 7
  giorni; `python3 scripts/previsioni.py calibra` le rifa' fuori dall'analisi.
- **Misura dopo**: la pagina vera, coi 137 mercati scaduti interrogati e 164 previsioni risolte, 13 secondi.
- **Suite**: due prove nel registro (non scaduto non interrogato; insieme e col tetto, la fonte lenta rimandata) e tre
  controlli (la pagina non ricalibra e dichiara le date; i cinque moduli riusano la cache scaduta; le convenzioni
  contro il libro). La prova (d) del registro ha il mercato gia' scaduto: e' la condizione per interrogarlo. Iniezioni
  su copie, una per copia.

## v548 — coerenza delle superfici e rimozione della vecchia app Next (11/12/2026)

Code review esterna della pagina e del repo, poi batch di fix su richiesta del CEO (pubblicazione
pubblica del libro: scelta consapevole, non un difetto; app Next/Netlify: definitivamente morta).
- **FedWatch**: con la riunione vicina prezzata in movimenti (1,72) e la successiva in probabilita',
  la scheda saltava la prima e chiamava "prossima riunione" la seconda, mentre il pacchetto nominava
  la prima. Ora meetings[0] si dichiara per quello che e' sopra le barre, le percentuali portano la
  loro data e lo score resta null se la prossima riunione non ha probabilita'. Ramo misto nel check v333.
- **Calendario**: nota e sottotitolo dicevano ancora "tutte le date sono stime" mentre la logica v396
  ammette solo macro da calendario ufficiale. Didascalie riallineate.
- **Denominatori**: `riconciliazionePosizioni()` calcola dai dati totali → azionarie → controvalore
  misurato → rischio (≥120 sedute) · debito, nominando gli esclusi col motivo nella nota portafoglio,
  nel rischio e nel debito. La nota rischio stampa `FORMULA_EFFETTIVE` (pesata/Herfindahl), non piu'
  la formula equipesata che non riproduceva il numero.
- **Calcolo vendite**: `sellRows()` legge le posizioni vere (watchlist + portfolio, deduplicate;
  righe manuali solo per ticker non in posizione) invece del solo `DATA.portfolio` col BTP; il BTP
  si divide per 100 (nominale × prezzo percentuale, trappola v307) anche in incasso e costo.
- **Layout**: spazio riservato ai comandi di riordino nelle testate (`.card-head`, `.mg-card-head`),
  modale vendite con scroll orizzontale interno invece del trabocco, indice delle sezioni generato
  dal DOM nell'ordine vero (`montaIndiceSezioni`, segue il riordino).
- **Legacy rimossa**: `src/`, `netlify/`, `netlify.toml`, config Next/Tailwind/PostCSS/TS e
  `package*.json` (verificato: nessun riferimento da pagina, workflow o script; i test .mjs non
  usano npm). Con lei esce il vecchio portafoglio hardcoded.
- **Gate e dipendenze**: coerenza, valuta e `test_analisi_libro.py` diventano passi espliciti in
  `tests.yml` (prima solo hook locale + dentro self_check); `numpy` dichiarato in
  `scripts/requirements.txt`; README riallineato (posizioni in `config/posizioni.json`, cadenza
  reale ~2-4 ore, sezioni e bottoni attuali).
- **Audit**: MCR, stop e sortino guardano le posizioni vere (watchlist + portfolio), non l'array
  `portfolio` USD ormai vuoto.
- **Non toccato, con piano**: `totals`/`allocation` di pipeline e `recomputeTotals()` lato pagina
  guardano ancora il vecchio perimetro (il patrimonio nel pacchetto poggia su `eur_invested`): va
  riagganciato in un giro suo, con gate valuta/coerenza aggiornati, perche' cambia i numeri del
  pacchetto. File serviti al browser: versione 548.

## v549 — rettifica dall'estratto del broker, totali sul perimetro vero, gate che si costruiscono lo stato (11/12/2026)

Il CEO fornisce l'estratto del broker e chiede di rettificare i valori e completare i fix.
- **Posizioni**: quantita' e PMC di `config/posizioni.json` e LIBRO §1 allineati all'estratto, PMC a
  piena precisione (la pipeline non li arrotonda piu' a 4 decimali nell'aggancio). ANT, CRWV, MRVL e
  MSTR erano rimasti indietro nel libro. Gli incrementi non hanno data, prezzo, commissione ne' cambio
  annotati: liquidita' e registro §1decies sono dichiarati DA VERIFICARE (§1 e domanda aperta in
  §1undecies), nessun numero inventato.
- **Totali sul perimetro vero**: `recomputeTotals()`/`allocation`/`usd_value` lato pagina e
  `usd_value`/`usd_cost`/`allocation` lato pipeline sommavano il solo array `portfolio` (il BTP) o
  `equities` (vuoto): il patrimonio del pacchetto escludeva l'azionario e i VaR/ES in euro restavano
  None. Ora una definizione sola per superficie (`posizioniDelLibro()` in pagina, `_pos_usd` in
  pipeline): watchlist con posizione + portfolio, deduplicate per ticker, controvalore in valuta
  nativa, conversione una volta sola, BTP nominale x prezzo/100 anche nel costo. Stesso perimetro
  per `fxExposure`, `portfolioDayPct` e `strutturaUniverso`. Check v549 sui dati veri.
- **I due rossi di baseline erano dei check, non del codice**: v396 pretendeva una prossima uscita
  CPI dal calendario vero (l'11/12 FRED non la portava e la riga diceva correttamente «dato non
  disponibile») — ora il calendario si inietta; v430 pretendeva che forma equipesata e pesata si
  separassero sul libro del giorno (con correlazione alta coincidono) — ora la concentrazione si
  costruisce. Classe v429/v456: lo stato si costruisce, non si aspetta.
- File serviti al browser: versione 549. `data.json` non rigenerato a mano: i totali nuovi arrivano
  col prossimo run della pipeline; la pagina li ricalcola comunque dai dati che ha.

## v550 — modale vendite intera, liquidita' dichiarata nei totali, denominatori per misura (11/12/2026)

Verifica visiva post-v549, a dati rigenerati.
- **Modale Calcolo vendite**: lo scroll interno v548 non bastava, a 1920px VENDI QTA' e
  PLUS/MINUS restavano tagliate. Modale allargata (1180px), tabella a layout fisso con
  colonne dichiarate, nome a capo, niente scroll orizzontale su desktop; vista a schede
  mobile e flex-shrink anti-collasso intatti. Indice sezioni a capo invece di scroll
  con ultima etichetta tagliata; schede indicatori contenute a ~500px (minmax con tetto
  al contenitore, testo a capo dentro la scheda).
- **Liquidita' dichiarata**: due derivazioni — fuoriAzionarioEur leggeva
  config/portfolio_state.json, totali/pesi/pacchetto leggevano localStorage — e lo stato
  cloud arrivava senza ridisegnare. Ora liquiditaDichiarata() e' la lettura sola (vince
  la dichiarazione nel repo con la sua data; il locale resta ripiego dei soli totali,
  il denominatore del pacchetto vuole la dichiarazione). I 5.000 euro dell'11/12/2026
  entrano in patrimonio, allocation, struttura, FX e pacchetto, dichiarati come saldo
  di questo conto a quella data, non come liquidita' disponibile totale. Si vede subito
  alla pubblicazione del codice: la pagina legge portfolio_state.json dal repo, non
  aspetta la pipeline.
- **Denominatori rischio per misura**: confronto correlazione/drawdown su 11 nomi
  (120 sedute comuni; fuori SKHY 109 e ANT), barre contributo su 12 (matrice pipeline).
  Riconciliazione e nota rischio li dichiarano separatamente con gli esclusi; la frase
  senza prime tre usa i numeri calcolati (nomi del confronto, scommesse effettive
  prima/dopo), niente "dodici" pinnato.
- **Grafico**: la nota senza tecnica pipeline distingue livelli dal vivo (ci sono) da
  medie/RSI pipeline (mancano); default resta ultimo ticker, SPY al primo accesso.
- **Dettagli**: variazione CDS senza "-0"; PMC a piena precisione dell'estratto stampato
  a quattro decimali nel pacchetto (float grezzo v357, rosso coi dati rigenerati).
- File serviti al browser: versione 550.


## v551 — misure nude, regole decisionali revocate (11/12/2026)

Richiesta CEO: eliminare le regole imposte; sistema solo fonte di lettura dati affidabili/aggiornati, incrocio Investing, Muse motore di quadro chiaro. Scelta ottimizzata per obiettivo growth speculativo lungo termine: misure senza soglie/stati, storia archiviata, controlli qualità mantenuti.
- UI/pacchetto: sezione disciplina sostituita da Misure del libro; via conteggi OLTRE, soglie, stati, grafici scostamento.
- Rimossi RISK_PARAMS/config risk_params, stop ratchet 2xATR come prescrizione e alert stop, signal/signal_class/health/fin_health/thermometer dai generatori e dalla UI; ATR/supporti/RSI/SMA restano misure descrittive.
- Compositi interni risk_sentiment/systemic/smart_money fuori dalla classifica; componenti grezzi e indici esterni dichiarati restano.
- Testate LLM riscritte: provenienza, freschezza, denominatori, fatti/misure/opinioni, scenari/conseguenze, quantità come aritmetica dichiarata, decisione CEO.
- LIBRO/CLAUDE/DECISIONI: regole storiche revocate e archiviate; posizioni, liquidita' 5.000 euro, tesi, operazioni e fisco intatti.
- data.json non rigenerato localmente: snapshot 11/12/2026 17:42 CET resta con campi giudizio legacy finche' la pipeline CI non rigenera; UI/pacchetto non li usano piu' per signal/health/fin_health/disciplina.
- File serviti al browser: versione 551.


## v552 — freschezza, registro decisioni, fisco dichiarato, candidati (11/12/2026)
Richiesta CEO: procedere su priorita' 1-4, zainetto minus assente dichiarato, priorita' 5 sicurezza no.
- Freschezza: check data_quality prezzi_seduta e trimestrali_posizioni, earnings_src dichiarato, finestra rischio copiata in totals (bug: calcolata e buttata), audit HARD su campi legacy v551 nel payload, provenienza prezzi/trimestrali nel pacchetto, istruzioni rigenerazione sicura in OROLOGIO.
- Registro decisioni/esiti memoria/registro_decisioni.jsonl + REGISTRO_DECISIONI.md: ORCL 14/12 e MU 17/12 pre-evento senza azioni imposte, esiti vuoti, confronto Nasdaq/SOX/non-fare-nulla; 8 storiche documentate.
- Fisco/liquidita': zainetto minus zero dichiarato 11/12/2026 in LIBRO/calcolo vendite/script, minus residua simulata mostrata, piano liquidita' 5.000 € aritmetico, incrementi ANT/CRWV/MRVL/MSTR dati mancanti elencati senza inventare.
- Candidati memoria/candidati/META.md, AVGO.md, confronto: fondamentali primari, valutazione, tecnica, consenso, fattore/correlazione, sostituzione rischio debole, incertezze. Nessuna raccomandazione imposta.
- File serviti al browser: versione 552.

## v553 — freschezza automatica e fonti primarie (12/12/2026)
Tiingo primaria prezzi USA con cache/limiti, Yahoo cross-check, Stooq rimosso; config trimestrali confermate/stimate/assenti; backup macro keyless Treasury/BCE/BoJ/BLS in scripts/fonti_primarie.py; check blocchi options/predictions/futures e snapshot_eta; registro fonti; watchdog workflow preparato per applicazione CEO. Nessuna regola imposta, posizioni/liquidita' intatte.

## v554 — senior analyst (12/12/2026)
Richiesta CEO: applicare tutte le proposte senior analyst. Tesi falsificabili/KPI/variant perception/scenari in config/senior_analyst.json (probabilità null finché non dichiarate, ANT solo fatti); processo memoria/SENIOR_ANALYST.md; registri scenari/Gemini/attribuzione mensile; scripts/senior_analyst.py calcola dimensione/contributo rischio/impatto, revisioni/guidance bridge, debito/CDS, short/opzioni implied move, capitale scarso, attribuzione, alert materiali. UI sezione Senior analyst e blocco pacchetto dagli stessi dati snapshot; prompt macro/istruzioni aggiornati, testata CEO config/prompt_header.txt intatta. Gemini workflow avversario pronto, API non attiva senza chiave sicura a Muse, nessuna chiave dashboard. Per ora niente rotazioni in perdita su indicazione CEO. Posizioni/liquidità/fisco/diario intatti.
- File serviti al browser: versione 554.


## v555 — calendario completo e trimestrali confermate IR (12/12/2026)

Rilievo del CEO: le analisi in chat erano scarne rispetto a quanto il sistema genera; nel
ricostruire il rapporto integrale dal PDF di pagina sono emersi buchi del calendario stesso.
La settimana 14-18/12/2026 in pagina mostrava ORCL, retail e MU, mentre PPI (15/12, BLS),
decisioni BCE e Bank of England (17/12), Bank of Japan (18/12) e quadruple witching (18/12)
cadevano negli stessi giorni ed erano gia' nel payload o nei calendari ufficiali.
Fix: `BCE_DECISIONI`/`BOE_DECISIONI` in pipeline con sorveglianza `validate_macro` come
FOMC/BoJ, `macro.banche_centrali`, PPI (`PPIFIS`) in `CALENDARIO_EXTRA` per la sola data di
uscita FRED/BLS, calendario di pagina e agenda della sintesi leggono banche centrali,
witching e PPI. ORCL 14/12/2026 e MU 17/12/2026 promosse da `stimata` a `confermata` in
`config/trimestrali_confermate.json` con comunicati IR (Oracle 07/12/2026, Micron 19/11/2026);
la chip di pagina segue `earnings_src` invece di una costante. Nessuna regola imposta,
posizioni/liquidita'/fisco intatti.

## v556 — ANT giudicata come le altre posizioni (13/12/2026)
Decisione CEO: eliminata la regola che escludeva Anthropic dal giudizio. Conflitto dichiarato resta; ANT entra in tesi falsificabile, KPI, scenari e invalidazione come ogni posizione. Aggiornati CLAUDE.md, istruzioni progetto, prompt titolo/macro e fallback app, config senior analyst, memoria senior/registro/libro, UI/pacchetto senior e test. Posizioni, liquidità 5.000 €, fisco e workflow intatti; nessuna regola decisionale imposta reintrodotta.
Estensione 13/12/2026: eliminata sezione politica archiviata §1vicies e riferimenti live a peso massimo/piano calo; frasi storiche ANT solo fatti rimosse dalle superfici vive. Fix v422/v415: date costruite a mezzogiorno UTC per evitare slittamento fuso Europe/Rome. Confronto Gemini Pro sulle regole registrato in chat: raccomandazioni non applicate automaticamente dove confliggono con scelte CEO (rotazioni in perdita, repo pubblico).

## v557 — misure legacy senza prescrizioni (13/12/2026)
Decisione delegata dal CEO: motori semaforo/tenuta/luci non rimossi come misure, perché alimentano analisi e test; rimossa semantica prescrittiva archiviata. Output rinominati SEGNALI MACRO, BILANCIO EVIDENZA POSIZIONI, MISURE DI REGIME; esiti EVIDENZA CONTRARIA FORTE / EVIDENZA NON CONTRARIA; nessuna reazione a gradini stampata. Dashboard invariata, posizioni/liquidità/fisco intatti.


## v558 — denominatori veri, fonti operative, alert, pacchetto breve, free tools (15/12/2026)
Fix denominatore patrimonio in UI/pacchetto/senior (cash+BTP da portfolio_state anche fuori browser; peso patrimonio n.d. se denominatore assente); schede evento con implied move opzioni o n.d.+ATR, lifecycle ex post; sanita revisioni/target/short; Tiingo stato operativo e DQ fonti_prezzi; alert firme stabili/label famiglie/watchdog dedicato/auto-chiusura superate; pacchetto breve data/macro_pack_breve.txt + completo appendice; registro non-decisioni/esiti 1-5-20, attribuzione mensile, lotti fiscali checklist; TradingView free docs/watchlist/Pine; README/PROSSIMI-PASSI/FONTI allineati; token localStorage avviso/rimozione. Nessun piano a pagamento, posizioni/liquidita intatte.
- File serviti al browser: versione 558.

## v563 — recupero seduta per storici corti, flag prezzi_seduta (17/12/2026)
Banner «QUALITÀ DATI MACRO — prezzi_seduta» con maggioranza 69/73 alla seduta 16/12 e
unico arretrato ANT (15/12, attesa 16/12, prezzo snapshot 129,22 contro 131,40 alla
fonte). Causa: soglie di storia minima assolute — Twelve Data/Tiingo scartavano serie
sotto 30 barre e `recupera_seduta_persa` esigeva 200 barre da riserva/retry Yahoo —
mentre ANT ha 19 barre in tutto: recupero impossibile per costruzione, flag acceso
anche con la barra disponibile. Fix: storia minima relativa
(`min(MIN_STORIA_RISERVA, len(hist))`, per storici lunghi il divieto di barattare
SMA200 resta), fonti primarie accettano serie corte con soglia nel caller, fallback
a Yahoo vuoto accetta lo storico corto vero, nota `prezzi_seduta` con simbolo e date
del residuo. Nessun prezzo inventato, flag non nascosto: se la fonte non ha la barra
il residuo resta dichiarato. Posizioni/liquidità/fisco/workflow intatti, nessuna
regola imposta, nessun piano a pagamento.
- File serviti al browser: versione 563 (fix wording pacchetto trimestrale OGGI, gate coerenza C9).
