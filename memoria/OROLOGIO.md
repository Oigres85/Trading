# OROLOGIO — perché i dati non arrivavano all'ora dichiarata, e dove vive l'orario adesso

> Sintesi in una riga: **il cron di GitHub non è un orario, è una coda.** Misurato su 100 run,
> ogni esecuzione parte in ritardo di **99–263 minuti**, sempre, e il ritardo varia di 2,7 volte.
> Quindi l'orario è uscito da GitHub: lo scheduler chiama dall'esterno, e il run parte in
> **6 secondi**.

## 1. La misura, prima di qualunque proposta

Cento run schedulati fra l'01/09 e il 09/09/2026, letti dall'API di GitHub. L'aggancio
slot→run non è un'ipotesi: nei due giorni di **weekend** ci sono esattamente 11 slot e 11 run, e
qualunque altro accoppiamento produrrebbe un run **prima** del proprio slot, che è impossibile.

| cron (UTC) | ora italiana che doveva servire | ritardo misurato | ora reale |
|---|---|---|---|
| 04:00 | 06:00 | +245 / +263 min | ~10:10 |
| 08:00 | 10:00 | +219 / +238 min | ~13:40 |
| 13:30 | 15:30 | +159 / +171 min | ~18:10 |
| 15:00 | 17:00 | +122 / +146 min | ~19:05 |
| 19:00 | 21:00 | +108 / +116 min | ~22:50 |
| 21:00 | 22:00 |  +99 / +103 min | ~00:40 del giorno dopo |

**Nessuna delle sei ore richieste è mai stata servita.** Il file `update-data.yml` le dichiarava
in un commento: era un'etichetta che affermava più del dato, la classe che questo progetto paga
da versioni, qui dentro al nostro stesso repository.

⚠ **Il ritardo non si compensa spostando il cron indietro.** Varia da 99 a 263 minuti:
sottrarre una costante a una distribuzione sposta l'errore, non lo toglie. E non era un problema
di run **saltati** — la diagnosi che avevo dato ieri era sbagliata: i run partono quasi tutti
(11 su 11 nei weekend, 14-15 su 16 nei feriali), semplicemente **ore dopo**.

## 2. La misura che ha deciso il disegno

Lo stesso workflow, chiamato dall'esterno con `workflow_dispatch` il 09/09 alle 09:28:13 UTC:
**run creato alle 09:28:19**, cioè in ≤ 6 secondi, compresa la latenza della chiamata.

| canale | ritardo |
|---|---|
| `schedule` (cron di GitHub) | **99 – 263 minuti** |
| `workflow_dispatch` (chiamata esterna) | **≤ 6 secondi** |

Sono due code diverse dentro GitHub, e solo la prima è congestionata. Quindi non serve spostare
la *pipeline* fuori da GitHub: serve spostarne l'**orologio**. È anche l'unico pezzo che può
uscire oggi a costo zero e senza toccare una riga di codice — `workflow_dispatch` è già attivo.

## 3. La ricetta — cinque minuti, una volta sola

**a) Il permesso, il più stretto possibile.**
GitHub → Settings → Developer settings → **Personal access tokens → Fine-grained tokens** →
*Generate new token*:
- **Repository access**: *Only select repositories* → `Oigres85/Trading` — e nessun altro
- **Permissions → Repository permissions → Actions**: *Read and write* — e nient'altro
- Scadenza: un anno (segnarsela; alla scadenza lo scheduler smette e i cron di rete restano)

Questo permesso consente **solo** di far partire un workflow. Non consente di leggere i secret,
non consente di scrivere codice. ⚠ Il token non va mai incollato nel repository né in chat: vive
solo dentro lo scheduler.

**b) Lo scheduler: [cron-job.org](https://cron-job.org)** — gratuito, senza carta, risoluzione al
minuto, e soprattutto con **fuso orario Europe/Rome nativo**: imposta l'ora italiana e l'ora
legale la gestisce lui, quindi sparisce il doppione CEST/CET che oggi raddoppia ogni riga.

Un job per ciascuna delle sei ore (06:00 · 10:00 · 15:30 · 17:00 · 21:00 · 22:00), tutti uguali:

```
URL     POST  https://api.github.com/repos/Oigres85/Trading/actions/workflows/update-data.yml/dispatches
Headers Accept: application/vnd.github+json
        Authorization: Bearer IL_TUO_TOKEN
        X-GitHub-Api-Version: 2022-11-28
        Content-Type: application/json
Body    {"ref":"main"}
Fuso    Europe/Rome
```

Risposta attesa: **204 No Content**. Un 404 quasi sempre significa permesso mancante, non URL
sbagliato — GitHub risponde 404 anche quando la risorsa esiste ma il token non la può vedere.

## ⚠⚠ Stato: SPENTO dal 15/09/2026 alle 17:00 (ora italiana) — era acceso dal 09/09

Misurato il 24/10/2026 sui 400 run `workflow_dispatch` più recenti, letti dall'API di GitHub: **54** cadono entro due
minuti da uno dei sei orari dello scheduler, il primo il 15/06 e **l'ultimo il 15/09 alle 17:00:54**. Da allora i run
`workflow_dispatch` sono soltanto quelli lanciati a mano dalle sessioni di lavoro, a orari qualunque; i dati arrivano
dalla sola coda del cron di GitHub, cioè con 99-263 minuti di ritardo sull'orario scritto (§1).

**La causa non si vede da qui**: lo storico dei job vive su cron-job.org, che da questo ambiente non si raggiunge. Le
tre cose da guardare nell'ordine, nella pagina del job:
- il **codice di risposta** delle ultime esecuzioni — `401` vuol dire token non più valido (cancellato o rigenerato),
  `403` un permesso mancante, `404` di solito anche quello (GitHub risponde 404 a chi non può vedere la risorsa);
- se il job risulta **disattivato** — uno scheduler può fermare da sé un job che fallisce di continuo: va riattivato
  DOPO aver sistemato il token, altrimenti si ferma di nuovo;
- se la **notifica di fallimento** era accesa (punto qui sotto): se lo era e non è arrivato niente, il problema è
  l'indirizzo della notifica, non il job.

⚠ **Conseguenza nel sistema (v510)**: la pagina e il pacchetto scrivevano ancora «prossimo run atteso alle HH:MM»,
proiettato dal calendario del cron — un orario che il cron non rispetta e che lo scheduler non garantiva più. La
proiezione è stata tolta: il prossimo run si dichiara non disponibile (istruzione permanente del CEO, v396).

### Com'era quando funzionava (09/09-15/09)

| scatto | ritardo sull'orario dichiarato |
|---|---|
| 15:30 → partito 15:30:40 | **40 secondi** |
| prova → partita 16:18:12 | **12 secondi** |
| (per confronto) cron di GitHub | **99 – 263 minuti** |

Catena provata da capo a fondo: lo scheduler chiama, GitHub risponde `204`, la pipeline gira e
i dati freschi sono su `main` **due minuti e mezzo dopo**.

> ⚠⚠ **L'UNICO BANCO DI PROVA VALIDO È UN JOB VERO.** Il proxy di rete dell'ambiente di sviluppo
> **sostituisce l'header `Authorization`**: misurato il 09/09, un token *inventato* — e perfino
> nessun token — ottiene `200` e l'identità del CEO. Quindi da lì dentro **non si può dire nulla**
> sui permessi di un token esterno, e il `403 "Resource not accessible by integration"` che si
> ottiene è quello dell'integrazione della sessione, non del token che si crede di provare.
> Per collaudare un token: si crea un job usa-e-getta due minuti nel futuro, si legge il suo
> storico, lo si cancella. È la strada che il token percorrerà davvero.

⚠ **`401` e `403` dicono due cose diverse, e la differenza è la diagnosi**: `403` = token valido a
cui manca un permesso; **`401` = token non più valido** (cancellato o rigenerato). È stato il
passaggio da 403 a 401 a smascherare che il token nei job era stato invalidato, non depotenziato.

⚠ **Accendere la notifica di fallimento del job** (*Notify me when… the job fails*). Senza, il
giorno che il token scade o GitHub rifiuta, lo scheduler **muore in silenzio** e i dati tornano
in ritardo senza che nessuno lo sappia: è esattamente il guasto della v433, dove l'allarme della
pipeline non poteva suonare perché mancava un'etichetta. Un orologio che si ferma deve dirlo.

⚠ **Il fuso vive DENTRO il singolo job** (`schedule.timezone`), non solo nelle impostazioni
dell'account — verificato sullo schema pubblicato dell'API. Impostarlo sul job è la forma robusta:
se un domani si tocca l'account, i sei job restano ancorati a Europe/Rome per conto proprio.

**b-bis) La stessa cosa in dieci secondi, se si preferisce l'API alla UI.** Console → Settings →
**API** → genera una chiave, poi un `PUT https://api.cron-job.org/jobs` per ciascuna delle sei ore
con `Authorization: Bearer <chiave>` e il corpo `{"job": {…}}` — schema in
<https://docs.cron-job.org/rest-api.html>, `requestMethod: 1` è POST. Il limite dichiarato è
**5 richieste al secondo**. ⚠ La chiave API è un segreto quanto la password: dà accesso all'intero
account, non al solo job.

**c) Alternative, con il loro difetto scritto accanto** (nessuna è meglio, sono ripieghi):
- *Cloudflare Workers Cron* — gratis e affidabile, ma il cron è **in UTC**: l'ora legale torna a
  mano, cioè torna il problema che stiamo togliendo.
- *Il Mac di casa* (`launchd`) — nessun terzo e nessun token in giro, ma aggiorna **solo quando
  il Mac è acceso**: alle 06:00 non lo è.
- *Nessuno scheduler, la pagina si aggiorna da sola quando la apri* — a costo zero e senza
  token nuovi, ma non copre l'unico caso che conta davvero, cioè trovare i dati **già pronti**.

## 4. Come si verifica che funzioni — misurando, non fidandosi

Dopo tre giorni, questo comando dice l'ora vera di ogni run e da quale canale è partito:

```bash
gh run list --workflow=update-data.yml --limit 60 \
  --json createdAt,event --jq '.[] | "\(.createdAt)  \(.event)"'
```

I run `workflow_dispatch` devono cadere **al minuto** delle sei ore italiane. Se ci cadono per
una settimana, allora — e solo allora — si potano i 12 cron di rete lasciandone due o tre.
⚠ **Non si cambiano le due cose insieme**: se si toglie il cron mentre si accende lo scheduler
esterno, e i dati smettono di arrivare, non si sa quale delle due sia stata.

## 5. «Uscire totalmente da GitHub» — il costo, misurato

L'orologio esce oggi. Il **resto** del sistema è GitHub in modo molto più profondo di quanto si
veda dalla pagina, e vale la pena avere il conto davanti prima di decidere:

| pezzo | cosa dipende da GitHub | cosa costerebbe uscire |
|---|---|---|
| la pagina viva | GitHub Pages serve `main` | spostare l'hosting (Netlify, Cloudflare Pages) — fattibile |
| lettura dei dati | 7 chiamate a `raw.githubusercontent` | segue l'hosting |
| **la persistenza** | **8 file di `config/` scritti dal browser con la Contents API** — diario, override macro, testata del prompt, ordine sezioni, parametri di rischio, posizioni, watchlist, stato patrimoniale | **è il "backend" del progetto: uscire vuol dire riscriverlo** |
| la pipeline | Actions esegue `update_data.py` 16 volte al giorno | serve una macchina accesa, ~90 secondi a run |
| gli allarmi | GitHub Issue è il canale unico | serve un canale nuovo |

Le prime due righe sono un trasloco. La terza è una **riscrittura**, ed è la parte che il
congelamento vieta: *meglio un sistema stabile ridotto che ampio ma da cui emergono
costantemente bug*.

> La conclusione onesta è che «uscire da GitHub» e «avere i dati all'ora giusta» sembravano la
> stessa cosa e non lo sono. Rotto era l'orologio, e l'orologio esce **gratis, oggi, senza
> toccare il codice**. Il resto non è rotto: costa, e non risolverebbe niente che non sia già
> risolto qui sopra.


## 6. Rigenerazione sicura e freschezza (v552, 11/12/2026)
- Rigenerare solo via pulsante/workflow_dispatch su main in CI (secret FRED/Tiingo solo lì); mai run locale nel worktree di lavoro: senza secret calendario FRED manca, backup prezzi degrada, EURUSD puo' cadere su fallback, e un timestamp fresco su dati degradati e' il degrado peggiore.
- Prova locale solo in copia usa-e-getta, poi audit_data.py e diff data_quality.alerts contro ultimo snapshot CI; non committare.
- Dopo run CI verificare: updated_at avanzato, data_quality check prezzi_seduta/trimestrali_posizioni, campi legacy signal/health/fin_health assenti (audit HARD), finestra rischio dichiarata, macro_pack BUILD/data nuovi.
- Scheduler esterno spento dal 15/09/2026; cron GitHub ritardati 99-263 min: nessun orario prossimo run dichiarabile. Riaccendere cron-job.org con notifica fallimento resta la mossa per orari veri (decisione CEO, fuori codice).
- Backup prezzi: Tiingo free in CI e' il backup vero; Stooq da considerare non affidabile senza chiave; date trimestrali yfinance = stime non confermate emittente (earnings_src dichiarato), incrocio Investing/SEC.

## 7. v553 (12/12/2026)
- Tiingo primaria prezzi USA, Yahoo cross-check; backup macro keyless Treasury/BCE/BoJ/BLS; registro fonti memoria/FONTI.md.
- Allarmi blocchi options/predictions/futures + snapshot_eta in data_quality; watchdog dead-man preparato in docs/WORKFLOW_WATCHDOG_V553.md da applicare dal CEO (permesso Workflows assente a Muse).
- Scheduler esterno resta gate CEO: token nuovo fine-grained solo Actions inserito da lui in cron-job.org (mai chat/repo), slot 23:15 Europe/Rome post-chiusura + notifica fallimento.
