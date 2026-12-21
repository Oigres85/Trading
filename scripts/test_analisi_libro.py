# -*- coding: utf-8 -*-
"""Test di analisi_libro.py. Nessuna rete: dati sintetici costruiti per far scattare
esattamente le trappole gia' pagate sul campo."""
import math, os, re, sys
from pathlib import Path
import numpy as np, pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parent))
# v512 — chi carica data.json vi sovrappone la lettura alla fonte del giro (scripts/fonti_titoli.py) se ce n'e' una di
#   meno di trenta minuti: le suite non devono dipendere da un'analisi fatta mezz'ora prima. I check della v512 la
#   esercitano costruendola, con la variabile tolta dove serve.
os.environ["TRADING_FONTI_TITOLI"] = "spenta"
import analisi_libro as A

FALLITI = []; ESEGUITI = []
def check(nome, ok, extra=""):
    ESEGUITI.append(nome)
    print(("PASS  " if ok else "FAIL  ") + nome + (("\n      ↳ " + extra) if not ok and extra else ""))
    if not ok: FALLITI.append(nome)

rng = np.random.default_rng(7)
idx = pd.bdate_range("2026-01-01", periods=200)

def serie(n, corr=0.4, semi=0):
    """n serie con correlazione approssimativa `corr` fra loro."""
    r = np.random.default_rng(semi)
    comune = r.normal(0, .02, len(idx))
    out = {}
    for i in range(n):
        e = r.normal(0, .02, len(idx))
        out[f"T{i}"] = 100 * np.cumprod(1 + math.sqrt(corr) * comune + math.sqrt(1 - corr) * e)
    return pd.DataFrame(out, index=idx)

# ── 1. le scommesse effettive vedono i pesi ────────────────────────────────────────────
px = serie(6, .4)
tk = list(px.columns)
eq = {t: 1 / len(tk) for t in tk}
conc = {t: (.6 if t == tk[0] else .4 / (len(tk) - 1)) for t in tk}
m_eq = A.misura(tk, px, eq, bench=None)
m_cc = A.misura(tk, px, conc, bench=None)
check("le scommesse effettive scendono se il libro e' concentrato",
      m_cc["eff"] < m_eq["eff"] - .1, f"equipesato {m_eq['eff']:.2f} · concentrato {m_cc['eff']:.2f}")
# ⚠ v571: le scommesse usano i pesi MEDI del NAV a quote costanti nella
# finestra, non i pesi finali: con pesi finali uguali i medi non lo sono
# (i prezzi derivano), quindi eff segue 1/((1-rho)*HH_medi + rho), e la
# formula classica equipesata resta il caso HH=1/k.
k = len(tk); rho = m_eq["rho"]
hh_medi = sum(v ** 2 for v in m_eq["pesi_medi"].values())
generale = 1 / ((1 - rho) * hh_medi + rho)
check("v571 eff dai pesi medi NAV: formula generale con HH dei pesi medi",
      abs(m_eq["eff"] - generale) < 1e-9 and abs(hh_medi - 1 / k) > 1e-6,
      f"{m_eq['eff']:.6f} vs {generale:.6f}, HH medi {hh_medi:.4f} vs 1/k {1/k:.4f}")

# ── 2. un nome con storia corta non deve troncare gli altri ────────────────────────────
px2 = serie(5, .4, semi=3)
px2["CORTO"] = np.nan
px2.loc[px2.index[-30:], "CORTO"] = 100 + np.arange(30)   # solo 30 sedute
lunghi = [t for t in px2.columns if px2[t].notna().sum() >= A.MIN_SEDUTE]
check("il filtro esclude il nome con storia corta", "CORTO" not in lunghi and len(lunghi) == 5)
m2 = A.misura(lunghi, px2, {t: 1 / len(lunghi) for t in lunghi}, bench=None)
check("escludendolo, la finestra resta lunga (non troncata a 30 sedute)",
      m2["sedute"] > 150, f"sedute usate: {m2['sedute']}")

# ── 3. il contributo al rischio somma a 1 ──────────────────────────────────────────────
check("i contributi al rischio sommano a 1", abs(sum(m_cc["contrib"].values()) - 1) < 1e-9,
      f"somma {sum(m_cc['contrib'].values()):.6f}")
check("la posizione piu' pesante porta il contributo maggiore",
      max(m_cc["contrib"], key=m_cc["contrib"].get) == tk[0])

# ── 3bis. v571 NAV quote costanti: niente pesi finali sulla storia ─────────────
# Prezzi costruiti: A raddoppia presto poi piatto, B piatto poi volatile.
# Col vecchio metodo (pesi finali ribilanciati) il contributo di A restava
# ancorato al peso finale; col NAV q_i costanti conta la storia vera dei
# controvalori. Verifica contro formula indipendente Σq_i·P_i,t.
idx571 = pd.bdate_range("2026-01-01", periods=120)
r571 = np.random.default_rng(5)
pa571 = 100 * np.cumprod(1 + np.concatenate([r571.normal(.01, .03, 60),
                                             r571.normal(0, .001, 60)]))
pb571 = 50 * np.cumprod(1 + np.concatenate([r571.normal(0, .001, 60),
                                            r571.normal(0, .03, 60)]))
px571 = pd.DataFrame({"A": pa571, "B": pb571}, index=idx571)
q571 = {"A": 10.0, "B": 40.0}
val571 = {t: q571[t] * px571[t].iloc[-1] for t in "AB"}
w571 = {t: val571[t] / sum(val571.values()) for t in "AB"}
m571 = A.misura(["A", "B"], px571, w571, bench=None)
nav571 = q571["A"] * pa571 + q571["B"] * pb571
comp571 = {t: q571[t] * np.diff(px571[t].values) / nav571[:-1] for t in "AB"}
rnav571 = comp571["A"] + comp571["B"]
att571 = {t: float(np.cov(comp571[t], rnav571, ddof=1)[0, 1] / np.var(rnav571, ddof=1))
          for t in "AB"}
check("v571 contributo NAV quote costanti = Euler indipendente Σq_i·P_i,t",
      all(abs(m571["contrib"][t] - att571[t]) < 1e-12 for t in "AB")
      and abs(sum(m571["contrib"].values()) - 1) < 1e-12,
      f"{m571['contrib']} vs {att571}")
check("v571 vol/drawdown dal NAV quote costanti, finestra dichiarata",
      abs(m571["vol"] - float(np.std(rnav571, ddof=1) * math.sqrt(252))) < 1e-12
      and abs(m571["dd_max"] - float((nav571 / np.maximum.accumulate(nav571) - 1).min())) < 1e-12
      and m571["da"] == str(idx571[1].date()) and "NAV quote costanti" in m571["metodo"],
      f"vol {m571['vol']:.4f} dd {m571['dd_max']:.4f} da {m571['da']}")
# v572: vol_matrice = sqrt(w'Σw) pesi finali, distinta dalla vol NAV realizzata
_R571 = np.log(px571 / px571.shift(1)).dropna()
_sd571 = {t: float(_R571[t].std() * math.sqrt(252)) for t in "AB"}
_rho571 = float(_R571["A"].corr(_R571["B"]))
_vm571 = math.sqrt(sum(w571[a] * w571[b] * _sd571[a] * _sd571[b]
                       * (1.0 if a == b else _rho571) for a in "AB" for b in "AB"))
check("v572 vol_matrice pesi finali = sqrt(w'Sigma w) indipendente, distinta da vol NAV",
      abs(m571["vol_matrice"] - _vm571) < 1e-12 and abs(m571["vol_matrice"] - m571["vol"]) > 0.001,
      f"matrice {m571['vol_matrice']:.4f} attesa {_vm571:.4f} NAV {m571['vol']:.4f}")
check("v571 pesi medi finestra dai controvalori NAV, non solo finali",
      abs(m571["pesi_medi"]["A"]
          - float(np.mean(q571["A"] * pa571 / nav571))) < 1e-12
      and abs(m571["pesi_medi"]["A"] - w571["A"]) > 0.01,
      f"medio {m571['pesi_medi']['A']:.3f} finale {w571['A']:.3f}")

# ── 4. degrada dichiarando, invece di inventare ────────────────────────────────────────
check("senza benchmark la correlazione al ribasso resta n.d. invece di essere stimata male",
      m_eq["eff_giu"] is None and m_eq["sedute_giu"] == 0)

# ── 5. la volatilita' e' annualizzata e plausibile ─────────────────────────────────────
check("la volatilita' e' annualizzata (serie a 2% giornaliero → ~30%)",
      .20 < m_eq["vol"] < .45, f"vol {m_eq['vol']*100:.1f}%")

# ── 5bis. un NaN non deve mai finire nell'uscita pubblicata ────────────────────────────
# ⚠ successo davvero: yfinance ha restituito una colonna vuota per NVDA e ORCL, float(NaN)*qta
#   ha reso NaN il controvalore, poi il totale, poi la quota — e il file conteneva
#   "quota_azionaria": NaN. Un NaN pubblicato e' peggio di un errore: sembra un numero.
check("_n() converte NaN e None in null, non li propaga",
      A._n(float("nan")) is None and A._n(None) is None and A._n("x") is None
      and A._n(0.12345) == 0.1235)
srcA = (Path(__file__).resolve().parent / "analisi_libro.py").read_text(encoding="utf-8")
check("i nomi senza prezzo utilizzabile sono esclusi dal totale, non lo avvelenano",
      "senza_prezzo" in srcA and "non (tot_az == tot_az)".replace("non ", "not ") in srcA)
check("nessun round() nudo nell'uscita compatta: passa tutto da _n()",
      srcA[srcA.index("def compatto("):].count("round(") == 0)

# ── 5ter. l'eta' delle posizioni si dichiara: e' l'unico punto in cui la dashboard resta
#          indispensabile, e un file vecchio produce numeri esatti su un libro che non esiste
check("l'eta' del file delle posizioni entra nell'analisi e nell'uscita compatta",
      "posizioni_giorni" in srcA and "posizioni_al" in srcA
      and srcA.count("posizioni_giorni") >= 3)
check("sopra i 7 giorni la stampa avverte, non si limita a mostrare la data",
      "g > 7" in srcA and "un libro che non hai piu'" in srcA)

# ── 5quater. gli scenari a fattore: un beta senza R² e' mezzo numero ───────────────────
srcS = (Path(__file__).resolve().parent / "scenari.py").read_text(encoding="utf-8")
check("ogni riga di scenario porta il proprio R², non solo il beta",
      'R² {r2:.3f}' in srcS and "R2_MIN" in srcS)
check("uno scenario in cui quasi nessun nome ha un legame misurabile si dichiara inaffidabile",
      "SCENARIO NON AFFIDABILE" in srcS and "peso_buono" in srcS)
check("i nomi con R² basso restano NEL conto, dichiarati: toglierli fingerebbe che non si muovano",
      "il contributo e' comunque incluso" in srcS)

# ── 5quinquies. la seduta incompleta si dichiara, non sparisce ─────────────────────────
# ⚠ trovato da una sessione su telefono: "venerdi' manca anche se il CI ha girato". Il dropna()
#   scarta l'ultima riga se UN SOLO nome non ha ancora la barra, e l'analisi finiva un giorno
#   prima senza dirlo. E' la trappola n.1 applicata alle DATE invece che ai titoli.
check("la seduta scartata perche' incompleta viene dichiarata",
      "sedute_scartate" in srcA and "NON USATA" in srcA)
check("le righe incomplete NON vengono tenute (mischierebbero giorni diversi)",
      "mischierebbe giorni diversi" in srcA and ".dropna()" in srcA)

# ── 5sexies. senza rete si degrada sui valori pubblicati, dichiarandolo ────────────────
check("esiste il degrado su data/libro.json invece della traccia di errore",
      "def da_pubblicato(" in srcA and "NON CALCOLATO ORA" in srcA)
check("il degrado NON ricalcola: rimette i valori pubblicati nella forma di stampa()",
      "Non ricalcola nulla" in srcA)

# ── 5septies. soglie.py: arriva fino al confine e non lo attraversa ────────────────────
srcT = (Path(__file__).resolve().parent / "soglie.py").read_text(encoding="utf-8")
check("le barre vuote si tolgono prima di calcolare i livelli",
      srcT.count('dropna()') >= 3 and "il NaN\n    si propaga" in srcT.replace("\r", ""))
check("ogni livello dichiara da dove viene",
      "convenzione di Fibonacci, non una previsione" in srcT and "resistenza recente" in srcT)
check("esiste la soglia di anomalia, calcolata dalla storia del titolo stesso",
      "SOGLIA DI ANOMALIA" in srcT and "dd_p10" in srcT)
# ⚠ il confine: misure si', imperativi no. Se una di queste parole entra, il file ha cambiato natura.
_VIETATE = ["consiglio di vendere", "ti consiglio", "dovresti vendere", "dovresti comprare",
            "raccomando", "conviene vendere", "conviene comprare", "esci a ", "entra a "]
check("nessun imperativo operativo nel testo prodotto da soglie.py",
      not [v for v in _VIETATE if v in srcT.lower()],
      ", ".join(v for v in _VIETATE if v in srcT.lower()))
check("il file dichiara esplicitamente cosa non fa",
      "NON FA:" in srcT and "non propone quantita'" in srcT)

# ── 5octies. rapporto.py: un comando per tutto il libro ────────────────────────────────
srcR = (Path(__file__).resolve().parent / "rapporto.py").read_text(encoding="utf-8")
check("il rapporto dichiara TRE eta' separate: prezzi, fondamentali, posizioni",
      "prezzi e tecnica:" in srcR and "fondamentali:" in srcR and "posizioni:" in srcR)
check("il rapporto degrada sui valori pubblicati invece di fallire",
      "da_pubblicato()" in srcR and "(Exception, SystemExit)" in srcR)
# ⚠ la prima stesura indovinava i nomi delle chiavi macro e ne stampava tre su otto, in silenzio
check("se legge meno di 4 voci macro lo dichiara, invece di stampare quel che trova",
      "stampate < 4" in srcR and "le chiavi potrebbero essere" in srcR)
check("il rapporto dice che notizie e trimestrali NON sono dentro",
      "si cercano in rete" in srcR)

# ── 5novies. il rapporto arricchito e i grafici ────────────────────────────────────────
srcR2 = (Path(__file__).resolve().parent / "rapporto.py").read_text(encoding="utf-8")
for et in ("CASSA", "DEBITO", "CONTO", "FLUSSO", "SHORT", "CANALI", "STAGION.", "TARGET", "CONSENSO+"):
    check(f"il rapporto pubblica il blocco {et}", et in srcR2)
# ⚠ la chiave era `positivi_pct`, non `pos_pct`: il .get() con default 0 stampava "0% positivi"
#   su medie positive. Un default silenzioso su una chiave sbagliata e' peggio di un KeyError.
check("la stagionalita' usa la chiave vera (positivi_pct), non un default silenzioso",
      "positivi_pct" in srcR2 and "pos_pct" not in srcR2)
# ── 5b. i grafici vengono RACCOLTI dalla dashboard, non ridisegnati (v385) ─────────────
# ⚠⚠ grafici.py disegnava a mano tre SVG in Python mentre la dashboard ha gia' il proprio
#   sistema di grafici in app.js: DUE IMPLEMENTAZIONI DELLA STESSA DOMANDA, la classe che in
#   questo progetto ha gia' fatto divergere usRegularSessionOpen (v161), i rami FedWatch (v207)
#   e la consegna del pacchetto (v316). Ora si raccoglie l'HTML vero della dashboard.
#   I check ESEGUONO lo script sui dati veri invece di leggerne il sorgente: un check ancorato
#   al testo si e' rotto NOVE volte qui dentro.
import subprocess, tempfile
srcG = (Path(__file__).resolve().parent / "grafici.mjs").read_text(encoding="utf-8")
# v513 — una cartella PROPRIA per ogni esecuzione: con un nome fisso in /tmp due suite in parallelo (le copie delle
#   iniezioni) leggevano l'una la pagina dell'altra, e tre controlli del raccoglitore cadevano senza un difetto (v430)
_out = Path(tempfile.mkdtemp()) / "test_grafici_raccolti.html"
_r = subprocess.run(["node", str(Path(__file__).resolve().parent / "grafici.mjs"), str(_out)],
                    capture_output=True, text=True, cwd=str(Path(__file__).resolve().parent.parent))
_pag = _out.read_text(encoding="utf-8") if _out.exists() else ""
check("il raccoglitore gira sui dati veri e produce una pagina", _r.returncode == 0 and len(_pag) > 5000,
      f"exit {_r.returncode}, {len(_pag)} byte · {_r.stderr[:120]}")
check("la pagina porta grafici VERI presi dalla dashboard, non segnaposto",
      _pag.count("<svg") >= 3 and 'data-da="#' in _pag, f"{_pag.count(chr(60)+'svg')} svg")
# ⚠ v233: si estraggono <svg> E <table> — le tabelle sono l'analisi finanziaria e di rischio
check("si raccolgono anche le tabelle, non solo i grafici", _pag.count("<table") >= 1)
check("la pagina dei grafici funziona in tema chiaro e scuro",
      "prefers-color-scheme: dark" in srcG and "data-theme=dark" in srcG)
check("ogni pagina di grafici porta la propria data e i propri avvisi",
      "snapshot pipeline" in _pag and "matrice al" in _pag and "posizioni al" in _pag)
check("la pagina dichiara che i grafici sono RACCOLTI e non ridisegnati",
      "RACCOLTI dalla dashboard" in _pag)
# ⚠ NIENTE REGISTRO DI ID SCRITTO A MANO: un elenco fisso di bersagli invecchia da solo e in
#   silenzio (C10, red team I6, MACRO_CARD_BY_PANEL che copriva 7 pannelli su 37).
check("le funzioni da eseguire si RICAVANO dal sorgente, non sono elencate a mano",
      "src.matchAll" in srcG and "function\\s+(render" in srcG)
# ⚠ un allarme sempre acceso e' un allarme che nessuno legge: cripto e cambi hanno
#   legittimamente una seduta diversa dalle azioni ogni fine settimana (classe C14)
check("l'avviso sulle sedute diverse esclude cripto e cambi, che hanno un altro calendario",
      "calendarioUSA" in srcG and "-USD$|=X$" in srcG)
# ⚠ una pagina senza grafici NON e' un successo: uscire 0 sarebbe "verde per assenza"
check("senza grafici raccolti lo script esce 1 invece di fingere un successo",
      "if (!blocchi.length) process.exit(1)" in srcG)
check("il raccoglitore non disegna: nessun SVG scritto a mano nel sorgente",
      "<svg viewBox" not in srcG)
_out.unlink(missing_ok=True)

# ── 5c. ogni blocco raccolto dice come si chiama (v387) ────────────────────────────────
# ⚠ Cinque riquadri senza intestazione: il CEO vedeva i grafici della dashboard e non poteva
#   sapere quale fosse quale. Un blocco senza nome non e' meno grave di un titolo che mente —
#   e' la stessa classe, l'etichetta che non fa il suo lavoro.
check("ogni blocco raccolto porta un'intestazione", _pag.count("<h3>") >= _pag.count('data-da="#'))
# ⚠⚠ LA PROPRIETA' CHE CONTA, e si prova cambiando index.html: il titolo si RICAVA dal markup.
#   Con una mappa selettore→titolo scritta dentro grafici.mjs questo check passerebbe lo stesso
#   ma la pagina mentirebbe al primo rinomino — la classe C10 (il registro che invecchia da
#   solo). Qui la sezione viene rinominata davvero e si verifica che la pagina la segua.
_idx = Path(__file__).resolve().parent.parent / "index.html"
_orig_idx = _idx.read_text(encoding="utf-8")
_MARCA = "Il rischio del libro, e con che cosa si confronta"
assert _MARCA in _orig_idx, "iniezione a vuoto: intestazione di riferimento non in index.html"
try:
    _idx.write_text(_orig_idx.replace(_MARCA, "TITOLO CAMBIATO PER PROVA"), encoding="utf-8")
    _r2 = subprocess.run(["node", str(Path(__file__).resolve().parent / "grafici.mjs"), str(_out)],
                         capture_output=True, text=True,
                         cwd=str(Path(__file__).resolve().parent.parent))
    _pag2 = _out.read_text(encoding="utf-8") if _out.exists() else ""
finally:
    _idx.write_text(_orig_idx, encoding="utf-8")
check("rinominando la sezione in index.html il titolo del blocco cambia con lei",
      "TITOLO CAMBIATO PER PROVA" in _pag2 and _MARCA not in _pag2, f"exit {_r2.returncode}")
check("nessuna mappa selettore→titolo scritta a mano dentro il raccoglitore",
      "titoloDi" in srcG and "MARKUP.indexOf" in srcG and _MARCA not in srcG)

# ── 6. le posizioni si leggono dalla FONTE, non dallo snapshot della pipeline ──────────
src = (Path(__file__).resolve().parent / "analisi_libro.py").read_text(encoding="utf-8")
# ⚠⚠ v439 — TRENTADUESIMA ROTTURA DI UN CHECK ANCORATO A UNA STRINGA LETTERALE, e aveva
#   torto: pretendeva che "data.json" non comparisse MAI nel sorgente, ed e' andato rosso
#   quando `stato_patrimoniale` ha cominciato a leggere da li' il PREZZO del BTP — che non e'
#   una posizione. L'invariante scritto nel commento qui sopra e in DECISIONI.md e' piu'
#   stretto e piu' vero: le POSIZIONI non devono venire dalla pipeline, cosi' che se la
#   pipeline muore l'analisi continui a dire la verita'. Ora si guarda il CORPO della funzione
#   che le legge, e si pretende che ogni lettura della pipeline abbia il proprio ripiego.
def _corpo_di(sorgente, nome):
    """Il corpo di una funzione di primo livello, fino alla prossima a colonna zero."""
    i = sorgente.find(f"def {nome}(")
    assert i >= 0, f"funzione {nome} non trovata"
    resto = sorgente[i:]
    j = resto.find("\ndef ", 1)
    return resto[:j] if j > 0 else resto

_corpo_pos = _corpo_di(src, "carica_posizioni")
check("le posizioni vengono da config/posizioni.json, non da data/data.json",
      "config\" / \"posizioni.json" in src and "data.json" not in _corpo_pos)
# ⚠ e una lettura della pipeline che NON ha ripiego reintrodurrebbe la dipendenza dall'altra
#   porta: se data.json manca, lo script deve degradare dichiarando, non fallire (v203).
_letture_pipe = [n for n in ("carica_posizioni", "stato_patrimoniale")
                 if "data.json" in _corpo_di(src, n)]
check("ogni lettura della pipeline in analisi_libro.py porta il proprio ripiego dichiarato",
      all("except" in _corpo_di(src, n) for n in _letture_pipe),
      extra=f"funzioni che leggono la pipeline: {_letture_pipe or 'nessuna'}")
check("la soglia di esclusione e' dichiarata come costante, non sparsa nel codice",
      "MIN_SEDUTE = " in src and src.count("MIN_SEDUTE") >= 2)
# ⚠ yfinance e' la dipendenza unica di questa strada e oggi ha restituito colonne vuote su due
#   chiamate a un minuto di distanza: senza ritentativo il libro cambia forma per fortuna.
check("il download ritenta prima di arrendersi a una colonna vuota",
      "for tentativo in range(" in src and "ritento" in src)

# ── 7. il prezzo piu' fresco vince, e l'altro si dichiara (v382) ───────────────────────
# ⚠ Nato dal 29/08/2026: libro.json fermo al 27/08 (dropna listwise: 12 nomi senza barra il 28)
#   mentre data.json, gia' aperto dal rapporto per i fondamentali, portava il 28. MRVL era sceso
#   del 10,3% in mezzo. I check sono sulle PROPRIETA' delle due funzioni pure, non su stringhe
#   del sorgente: un check ancorato al testo si e' rotto sette volte in questo progetto.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import rapporto as RP

# ⚠⚠ v383 — SI CONFRONTANO LE SEDUTE, NON GLI OROLOGI. La prima stesura confrontava
#   `updated_at` (quando la pipeline ha girato) con la seduta di libro.json, ed era sbagliata:
#   il 29/08/2026 due run hanno ripubblicato il 27 dopo che quattro avevano il 28, quindi uno
#   snapshot con l'orologio piu' avanti portava una seduta piu' INDIETRO.
VEN = {"price": 216.62, "price_asof": "2026-08-28"}     # MRVL venerdi', dopo la trimestrale
GIO = {"price": 241.45, "price_asof": "2026-08-27"}     # MRVL giovedi'

p, sed, sc, arr = RP.prezzo_da_usare(241.45, VEN, "2026-08-27")
check("una seduta piu' recente nello snapshot vince, e la sua data viene dichiarata",
      p == 216.62 and sed == "2026-08-28" and arr is False)
check("lo scarto dichiarato e' quello vero fra le due fonti",
      sc is not None and abs(sc - (216.62 / 241.45 - 1) * 100) < 1e-9, f"scarto {sc}")
check("uno scarto oltre soglia su un caso reale viene segnalato",
      abs(sc) > RP.SCARTO_PREZZO, f"{sc:.2f}% contro soglia {RP.SCARTO_PREZZO}")

# ⚠ IL CASO CHE L'OROLOGIO SBAGLIAVA: snapshot generato DOPO ma su una seduta PRECEDENTE
p2, sed2, sc2, arr2 = RP.prezzo_da_usare(216.62, GIO, "2026-08-28")
check("uno snapshot ARRETRATO non spodesta libro.json e viene segnalato come tale",
      p2 == 216.62 and sed2 == "2026-08-28" and sc2 is None and arr2 is True)

p3, _, sc3, arr3 = RP.prezzo_da_usare(241.45, GIO, "2026-08-27")
check("sulla STESSA seduta non si cambia fonte e non si dichiara nessuno scarto",
      p3 == 241.45 and sc3 is None and arr3 is False)

# ⚠ price_asof e' None sui LIVE override (cripto, futures, indici esteri): senza data non si
#   confronta niente, e si resta sulla fonte dichiarata invece di indovinare.
for descr, riga in (("senza price_asof", {"price": 216.62}),
                    ("con price_asof nullo", {"price": 216.62, "price_asof": None}),
                    ("senza prezzo", {"price_asof": "2026-08-28"})):
    p4, _, sc4, arr4 = RP.prezzo_da_usare(241.45, riga, "2026-08-27")
    check(f"una riga {descr} non spodesta libro.json ne' inventa uno scarto",
          p4 == 241.45 and sc4 is None and arr4 is False)
check("senza la seduta di libro.json non si sceglie e non si segnala",
      RP.prezzo_da_usare(241.45, VEN, None) == (241.45, None, None, False))

# ⚠ MU si e' mosso dello 0,27%: sotto soglia, la riga NON deve sporcare il rapporto
_, _, sc5, _ = RP.prezzo_da_usare(935.39, {"price": 932.86, "price_asof": "2026-08-28"}, "2026-08-27")
check("uno scarto sotto soglia resta calcolato ma non supera la soglia di segnalazione",
      sc5 is not None and abs(sc5) < RP.SCARTO_PREZZO, f"{sc5:.2f}%")

# ⚠ OTTAVA volta in questo progetto che un check ancorato a una STRINGA del sorgente si rompe:
#   la prima stesura pretendeva che "updated_at" non comparisse dopo prezzo_da_usare, ma quel
#   campo serve legittimamente altrove (l'eta' dei fondamentali). La proprieta' vera e' che un
#   OROLOGIO nella riga non cambia la scelta: solo la seduta conta.
check("la seduta viene letta da price_asof, e un orologio nella riga non cambia la scelta",
      RP.seduta_snapshot(VEN) == "2026-08-28" and RP.seduta_snapshot({}) is None
      and RP.prezzo_da_usare(241.45, {**VEN, "updated_at": "2099-01-01T00:00:00Z"}, "2026-08-27")
          == RP.prezzo_da_usare(241.45, VEN, "2026-08-27")
      and RP.prezzo_da_usare(216.62, {**GIO, "updated_at": "2099-01-01T00:00:00Z"}, "2026-08-28")
          == RP.prezzo_da_usare(216.62, GIO, "2026-08-28"))

# ── 9. la pipeline dichiara quando ripubblica una seduta piu' vecchia (v383) ───────────
srcU = (Path(__file__).resolve().parent / "update_data.py").read_text(encoding="utf-8")
import update_data as UD
UD.PREV_DATA = {"watchlist": [{"ticker": "MRVL", "price_asof": "2026-08-28"}]}
check("una seduta ARRETRATA rispetto al run precedente viene riconosciuta e datata",
      UD.seduta_arretrata("MRVL", "2026-08-27") == "2026-08-28")
check("una seduta uguale o piu' avanti non viene segnalata",
      UD.seduta_arretrata("MRVL", "2026-08-28") is None
      and UD.seduta_arretrata("MRVL", "2026-08-29") is None)
check("un titolo mai visto prima non produce un falso allarme",
      UD.seduta_arretrata("PIPPO", "2026-08-27") is None)
check("senza price_asof (live override) non si segnala niente",
      UD.seduta_arretrata("MRVL", None) is None)
# ⚠ un titolo puo' passare da watchlist a portafoglio fra due run: il confronto non deve
#   perdersi proprio quando la posizione viene aperta
UD.PREV_DATA = {"portfolio": [{"ticker": "MRVL", "price_asof": "2026-08-28"}]}
check("il confronto trova il titolo anche se ha cambiato lista fra i due run",
      UD.seduta_arretrata("MRVL", "2026-08-27") == "2026-08-28")
UD.PREV_DATA = {}
check("senza snapshot precedente non si segnala niente",
      UD.seduta_arretrata("MRVL", "2026-08-27") is None)
# ⚠⚠ L'ALLARME DEVE RESTARE ACCESO. Al secondo run arretrato di fila, price_asof del run
#   precedente porta gia' la data vecchia: senza memoria del flag l'allarme tacerebbe proprio
#   mentre il sistema e' ancora indietro. Il 29/08/2026 la regressione e' durata quattro run.
UD.PREV_DATA = {"watchlist": [{"ticker": "MRVL", "price_asof": "2026-08-27",
                               "price_asof_arretrata_da": "2026-08-28"}]}
check("al secondo run arretrato di fila l'allarme resta acceso, non tace",
      UD.seduta_arretrata("MRVL", "2026-08-27") == "2026-08-28")
check("e si spegne da solo quando la seduta persa viene recuperata",
      UD.seduta_arretrata("MRVL", "2026-08-28") is None
      and UD.seduta_arretrata("MRVL", "2026-08-31") is None)
# ⚠ la pipeline DICHIARA, non rattoppa: splicciare un prezzo piu' recente su tecnica calcolata
#   senza quella barra darebbe una riga a due eta' (la classe che coherence_check sorveglia)
check("la pipeline dichiara la regressione invece di riscrivere il prezzo",
      "price_asof_arretrata_da" in srcU and "NON SI RATTOPPA IL PREZZO" in srcU)

# ── 10. la fonte di riserva scatta anche quando manca UNA SOLA seduta (v384) ───────────
# ⚠⚠ backup_daily (Stooq → Tiingo) esisteva da sempre ma era agganciata al solo `hist.empty`,
#   cioe' Yahoo che non risponde affatto. Il caso reale del 29/08/2026 era l'opposto: Yahoo
#   risponde con un anno di barre e ne manca UNA, l'ultima. Il piano B non poteva scattare.
#   Qui si prova senza rete, sostituendo backup_daily: cosi' il ramo si esercita davvero
#   invece di essere solo letto (la lezione v234: un ramo mai raggiunto non e' una protezione).
def _storico(fine, barre):
    idx = pd.bdate_range(end=fine, periods=barre)
    return pd.DataFrame({"Open": 100.0, "High": 101.0, "Low": 99.0,
                         "Close": 100.0, "Volume": 1000.0}, index=idx)

YAHOO_GIO = _storico("2026-08-27", 250)      # Yahoo si ferma a giovedi'
RISERVA_VEN = _storico("2026-08-28", 250)    # la riserva ha venerdi'
RISERVA_CORTA = _storico("2026-08-28", 40)   # ha venerdi' ma quasi nessuna storia

def _con_riserva(ritorno):
    """Sostituisce backup_daily e ritorna (hist, price_src) di recupera_seduta_persa."""
    orig = UD.backup_daily
    UD.backup_daily = lambda tk: ritorno
    try:
        return UD.recupera_seduta_persa("MRVL", YAHOO_GIO, "yahoo")
    finally:
        UD.backup_daily = orig

UD.PREV_DATA = {"watchlist": [{"ticker": "MRVL", "price_asof": "2026-08-28"}]}
h, src = _con_riserva((RISERVA_VEN, "stooq"))
check("quando manca UNA seduta la riserva viene provata e la seduta si recupera",
      UD.ultima_seduta(h) == "2026-08-28" and src == "stooq")
check("si sostituisce TUTTO lo storico, non il solo prezzo (niente riga a due eta')",
      len(h) == len(RISERVA_VEN) and h is not YAHOO_GIO)

# ⚠ non si baratta la storia per una seduta: SMA200 e i massimi a 52 settimane valgono di piu'
h2, src2 = _con_riserva((RISERVA_CORTA, "stooq"))
check("una riserva troppo corta NON sostituisce Yahoo: non si perde SMA200 per un giorno",
      UD.ultima_seduta(h2) == "2026-08-27" and src2 == "yahoo")
check("la soglia di storia minima e' una costante dichiarata, non un numero sparso",
      isinstance(UD.MIN_STORIA_RISERVA, int) and UD.MIN_STORIA_RISERVA >= 200)

# ⚠ una riserva che si ferma dove si ferma Yahoo non e' un recupero: non va spacciata per tale
h3, src3 = _con_riserva((_storico("2026-08-27", 250), "stooq"))
check("una riserva ferma alla stessa seduta non viene spacciata per un recupero",
      UD.ultima_seduta(h3) == "2026-08-27" and src3 == "yahoo")
h4, src4 = _con_riserva(None)
check("se la riserva non risponde si tiene Yahoo e la regressione resta dichiarata",
      UD.ultima_seduta(h4) == "2026-08-27" and src4 == "yahoo")

# ⚠ nessuna seduta persa = nessuna chiamata alla riserva. Un fetch inutile per titolo per run
#   e' un costo vero su una fonte gratuita e rate-limited.
UD.PREV_DATA = {"watchlist": [{"ticker": "MRVL", "price_asof": "2026-08-27"}]}
_chiamate = []
_orig = UD.backup_daily
UD.backup_daily = lambda tk: _chiamate.append(tk) or (RISERVA_VEN, "stooq")
try:
    h5, src5 = UD.recupera_seduta_persa("MRVL", YAHOO_GIO, "yahoo")
finally:
    UD.backup_daily = _orig
check("senza seduta persa la riserva non viene nemmeno interrogata",
      _chiamate == [] and src5 == "yahoo" and h5 is YAHOO_GIO)

# ⚠ il recupero e' AGGANCIATO alla guardia: le due cose devono leggere la stessa memoria,
#   altrimenti divergono (due implementazioni della stessa domanda — gia' successo tre volte)
# ⚠ NONA rottura di un check ancorato a una stringa del sorgente: la prima stesura cercava
#   "seduta_gia_pubblicata" nei primi 400 caratteri dopo `def seduta_arretrata`, e la docstring
#   e' piu' lunga di cosi'. La proprieta' vera si prova SENZA leggere il sorgente: si mette la
#   seduta buona SOLO nel flag, e si verifica che la vedano entrambe. Se una delle due leggesse
#   solo `price_asof` (qui il 25, piu' VECCHIO di Yahoo) non scatterebbe ne' l'allarme ne' il
#   recupero — cioe' il difetto si manifesterebbe, invece di nascondersi in una stringa.
UD.PREV_DATA = {"watchlist": [{"ticker": "MRVL", "price_asof": "2026-08-25",
                               "price_asof_arretrata_da": "2026-08-28"}]}
check("guardia e recupero leggono la STESSA memoria, flag di arretramento compreso",
      UD.seduta_gia_pubblicata("MRVL") == "2026-08-28"
      and UD.seduta_arretrata("MRVL", "2026-08-27") == "2026-08-28"
      and UD.ultima_seduta(_con_riserva((RISERVA_VEN, "stooq"))[0]) == "2026-08-28")
check("la riserva NON viene usata su indici, futures e cripto (simbologia diversa su Tiingo)",
      "riserva_possibile = currency ==" in srcU and "price_src == \"yahoo\"" in srcU)
check("la soglia di dichiarazione e' una costante, non sparsa nel codice",
      isinstance(RP.SCARTO_PREZZO, (int, float)) and srcR.count("SCARTO_PREZZO") >= 3)

# ── 8. gli scenari non fingono un ripiego che non esiste (v382) ────────────────────────
srcS = (Path(__file__).resolve().parent / "scenari.py").read_text(encoding="utf-8")
import scenari as SC
check("scenari.py non muore piu' con un traceback quando la rete manca",
      "except (Exception, SystemExit)" in srcS and "non_si_puo" in srcS)
# ⚠ la PROPRIETA' che conta: spiega senza produrre numeri di scenario inventati
import io, contextlib, logging
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    SC.non_si_puo(RuntimeError("meno di tre titoli con storia sufficiente"))
uscita = buf.getvalue()
check("quando non puo', scenari.py dichiara la causa e cosa servirebbe",
      "NON CALCOLABILI" in uscita and "RuntimeError" in uscita and "rendimenti giornalieri" in uscita)
check("e dichiara ESPLICITAMENTE che un ripiego su libro.json non esiste",
      "NON c'e' un ripiego" in uscita and "libro.json" in uscita)
check("non stampa nessuna riga di scenario quando non ha i dati per calcolarla",
      "sull'azionario" not in uscita and "beta" not in uscita.lower().replace("i beta verso", ""))
check("il codice d'uscita dice la verita': non esce 0 senza aver prodotto scenari",
      "sys.exit(main() or 0)" in srcS and "return 1" in srcS)

# ── 9. il muro di yfinance: riassunto per CAUSA, non silenzio (v387) ───────────────────
# ⚠ La dichiarazione del ripiego ESISTEVA gia' ed era corretta — stava pero' in fondo a ~200
#   righe che yfinance scrive su stderr, e quelle righe dicono "possibly delisted" di societa'
#   vive. E' la classe v315 (una dichiarazione che c'e' e non si trova non e' una dichiarazione)
#   applicata all'output di un comando. Qui NON si prova che il rumore sparisce: si prova che
#   la CAUSA sopravvive, che e' l'unica cosa che il muro faceva perdere.
import rumore_yf as RY
_racc = RY.RaccoltaYF()
_racc.righe = (["Failed to perform, curl: (7) CONNECT tunnel failed, response 403"] * 3
               + ["$MU: possibly delisted; no price data found"] * 5
               + ["Cookie/crumb fetch failed (ConnectionError), continuing without crumb"] * 2
               + ["qualcosa che non abbiamo mai visto"])
_r = _racc.riassunto()
check("il riassunto NON perde messaggi: le classi coprono tutto cio' che e' arrivato",
      sum(int(x.split()[0]) for x in _r) == len(_racc.righe))
# ⚠ LA PROPRIETA' CHE IL DIFETTO VIOLAVA: col muro, l'ultima cosa letta erano 13 "delisted".
#   La causa vera (la rete) deve venire PRIMA, e il delisting essere dichiarato conseguenza.
check("la causa di rete viene prima del delisting, che e' dichiarato una conseguenza",
      "403" in _r[0] and any("delisting" in x and "conseguenza" in x for x in _r))
check("un messaggio mai visto non viene inghiottito: viene contato e citato",
      any("non classificati" in x and "mai visto" in x for x in _r))
check("senza proteste il riassunto e' vuoto — non inventa una causa",
      RY.RaccoltaYF().riassunto() == [])

# ⚠ COMPORTAMENTALE: si prova sul logger VERO, non rileggendo il sorgente. Un messaggio
#   emesso mentre la cattura e' attiva deve finire nella raccolta e NON su stderr; e dopo
#   il ripristino deve tornare a propagare, altrimenti zittiremmo yfinance per sempre.
_lg = logging.getLogger("yfinance")
# ⚠ QUESTO CHECK E' ANDATO ROSSO E AVEVA RAGIONE. scripts/update_data.py alza lo stesso
#   logger a CRITICAL quando viene importato, e questa suite lo importa: il messaggio spariva
#   PRIMA di arrivare a qualunque handler. In produzione la cattura funzionava solo perche'
#   rapporto.py non importa la pipeline — cioe' per l'ordine degli import, non per costruzione.
#   Qui la condizione ostile si RIPRODUCE apposta, invece di essere aggirata.
_lg.setLevel(logging.CRITICAL)
# ⚠ LA PROPRIETA' E' "torna ESATTAMENTE com'era", non "torna vuoto". La prima stesura asseriva
#   handlers == [], e si e' rotta appena la pipeline ha cominciato a tenere la propria raccolta
#   attiva: l'assunzione era sul valore, non sull'invariante. Si fotografa lo stato e si verifica
#   che il ripristino lo rimetta, chiunque altro abbia toccato il logger prima.
_stato_prima = (list(_lg.handlers), _lg.propagate, _lg.level)
_prima_p = _lg.propagate
_err = io.StringIO()
_racc2, _ripristina = RY.zittisci_yfinance()
with contextlib.redirect_stderr(_err):
    _lg.error("possibly delisted; no price data found")
_ripristina()
check("mentre la cattura e' attiva il messaggio va nella raccolta, non su stderr",
      _racc2.righe == ["possibly delisted; no price data found"] and _err.getvalue() == "")
check("dopo il ripristino il logger torna ESATTAMENTE com'era: handler, propagate, livello",
      (list(_lg.handlers), _lg.propagate, _lg.level) == _stato_prima)
_lg.setLevel(logging.NOTSET)
check("il ripristino avviene anche quando analizza() esplode: e' in un finally",
      "finally:" in srcR and "ripristina()" in srcR)
# ⚠ UNA COPIA SOLA. La raccolta serve al rapporto E alla pipeline: due implementazioni della
#   stessa domanda divergono al primo ritocco (classe v161/v207, pagata piu' volte). Il check
#   verifica che nessuno dei due la reimplementi in casa.
_srcU_txt = (Path(__file__).resolve().parent / "update_data.py").read_text(encoding="utf-8")
check("la raccolta ha UNA fonte sola, importata sia dal rapporto sia dalla pipeline",
      "from rumore_yf import" in srcR and "from rumore_yf import" in _srcU_txt
      and "class RaccoltaYF" not in srcR and "class RaccoltaYF" not in _srcU_txt)

# ── 10. il comando /aggiorna non resta indietro rispetto al sistema (v387) ─────────────
# ⚠⚠ Il modo in cui un comando smette di essere utile non e' rompersi: e' RESTARE INDIETRO.
#   Prima di questa versione /aggiorna citava 5 script su 22 — backtest_signals, backtest_diary
#   ed emit_macro_pack esistevano, funzionavano, e nessuno li eseguiva mai. Un comando che cita
#   uno script rimosso, o che ignora uno strumento nuovo, degrada in silenzio: e' la classe del
#   registro fisso (C10, red team I6, MACRO_CARD_BY_PANEL) applicata a un comando.
_CMD = Path(__file__).resolve().parent.parent / ".claude" / "commands" / "aggiorna.md"
_cmd = _CMD.read_text(encoding="utf-8")
_scripts = sorted(p.name for p in (Path(__file__).resolve().parent).glob("*.py"))
_scripts += sorted(p.name for p in (Path(__file__).resolve().parent).glob("*.mjs"))
# ⚠ L'ANCORAGGIO VA CHIUSO: `update_data.py` e' sottostringa di `test_update_data.py`, quindi
#   un `in` semplice dichiarava citato uno script mai nominato e vietato uno consentito. E' la
#   trappola gia' scritta due volte in CLAUDE.md (`mg-card` che matcha `mg-card-head`,
#   `sc-fonte` che matcha `sc-fonte-qualsiasi`), e il check l'ha ripetuta appena scritto.
def _nominato(nome, testo):
    return re.search(r"(?<![\w-])" + re.escape(nome), testo) is not None
_ignoti = [s for s in _scripts if not _nominato(s, _cmd)]
check("ogni script del repo e' o eseguito da /aggiorna o dichiarato fuori, con la sua ragione",
      not _ignoti, f"mai nominati: {', '.join(_ignoti)}")
# ⚠ e il verso opposto: un comando che cita uno script inesistente promette un passo che non
#   avviene. Verde per assenza di esecuzione, la trappola gia' pagata in v205 e v226.
_citati = sorted(set(re.findall(r"scripts/([A-Za-z0-9_]+\.(?:py|mjs))", _cmd)))
_fantasmi = [s for s in _citati if not (Path(__file__).resolve().parent / s).exists()]
check("nessuno script citato dal comando e' un fantasma", not _fantasmi, f"assenti: {_fantasmi}")
# ⚠ IL DIVIETO E' STRUTTURALE, non una buona intenzione: il CEO ha chiesto che nessun
#   aggiornamento parta da solo. Se un domani qualcuno mette update_data.py fra i passi da
#   eseguire, questo check lo trova — la riga deve stare SOLO nella sezione dei divieti.
_divieto = _cmd.split("## Cosa questo comando NON fa")[-1]
_passi = _cmd.split("## Cosa questo comando NON fa")[0]
check("update_data.py compare solo fra i divieti, mai fra i passi da eseguire",
      _nominato("update_data.py", _divieto) and not _nominato("update_data.py", _passi))
check("anche notify_alerts e log_verdict stanno solo fra i divieti: scrivono fuori",
      all(_nominato(x, _divieto) and not _nominato(x, _passi)
          for x in ("notify_alerts.py", "log_verdict.mjs")))
# ⚠ e il gate della pipeline deve restare fra i PASSI: e' l'unico modo di sapere OGGI che la
#   pipeline di domani e' rotta, invece di scoprirlo dall'eta' il giorno dopo (v369).
check("test_update_data.py resta invece fra i passi: sorveglia la pipeline senza eseguirla",
      _nominato("test_update_data.py", _passi))
check("il divieto di armare trigger e schedulazioni e' scritto, non sottinteso",
      "trigger" in _divieto.lower() and "schedulazion" in _divieto.lower())
# ⚠ il backtest e' l'unica forma di "previsione" che questo sistema ammette, e va letto come
#   curriculum misurato, non come profezia: il comando deve chiedere il campione REALE.
check("il comando chiede il campione REALE dei backtest, non le osservazioni sovrapposte",
      "campione REALE" in _cmd and "5 titoli distinti" in _cmd)
check("il comando impone R² accanto al beta: un canale sotto 0,05 non si racconta",
      "R²" in _cmd and "0,05" in _cmd)


# ═══ v439 — LE TRE CORREZIONI DEL GIRO DEL 09/09 ═════════════════════════════════════════
# ⚠ Tutti e tre COSTRUISCONO lo stato che misurano invece di aspettarlo dai dati del giorno:
#   un check che vale finche' i dati lo concedono va rosso da solo (v429, v431, v435).

# --- 1. il BTP si valorizza a MERCATO, non al carico ---
# La quota azionaria e' il MOLTIPLICATORE con cui ogni misura di rischio passa al patrimonio:
# se il BTP entra al costo dentro un totale che e' a mercato, quel moltiplicatore mescola due
# convenzioni. L'invariante non e' un numero, e' che il prezzo VINCA sul carico quando c'e'.
import json as _json
_ROOT = Path(__file__).resolve().parent.parent
_orig_stato = (_ROOT / "config" / "portfolio_state.json").read_text(encoding="utf-8")
_orig_dati = (_ROOT / "data" / "data.json").read_text(encoding="utf-8")
try:
    _st = {"cash": {"v": 1000, "at": "x"}, "btp": {"v": {"qty": 40000, "pmc": 100}, "at": ""}}
    (_ROOT / "config" / "portfolio_state.json").write_text(_json.dumps(_st), encoding="utf-8")
    _dd = _json.loads(_orig_dati)
    _dd["portfolio"] = [{"ticker": "BTP-V28", "price": 110.0, "qty": 40000}]
    (_ROOT / "data" / "data.json").write_text(_json.dumps(_dd), encoding="utf-8")
    import importlib as _il; _il.reload(A)
    _sp = A.stato_patrimoniale()
    check("v439 il BTP entra al PREZZO di mercato, non al carico",
          _sp and abs(_sp["btp"] - 44000.0) < 0.01 and _sp.get("btp_base") == "prezzo di mercato",
          extra=f"ottenuto {_sp}")
    # ⚠ e il ripiego sul carico deve restare, DICHIARATO: senza riga di pipeline il BTP non
    #   puo' sparire dal denominatore — sarebbe un patrimonio piu' piccolo del vero.
    _dd["portfolio"] = []
    (_ROOT / "data" / "data.json").write_text(_json.dumps(_dd), encoding="utf-8")
    _il.reload(A)
    _sp2 = A.stato_patrimoniale()
    check("v439 senza la riga della pipeline si ripiega sul carico E lo dichiara",
          _sp2 and abs(_sp2["btp"] - 40000.0) < 0.01 and "carico" in (_sp2.get("btp_base") or ""),
          extra=f"ottenuto {_sp2}")
finally:
    (_ROOT / "config" / "portfolio_state.json").write_text(_orig_stato, encoding="utf-8")
    (_ROOT / "data" / "data.json").write_text(_orig_dati, encoding="utf-8")
    import importlib as _il2; _il2.reload(A)

# --- 2. portfolio_state.json non ospita una seconda copia del libro ---
# Le posizioni vivono in config/posizioni.json e in memoria/LIBRO.md. Una copia in piu' non si
# rompe: invecchia in silenzio, ed e' come RGTI ci e' rimasta a 595 quote contro 463.
_stato_chiavi = set(_json.loads(_orig_stato))
check("v439 portfolio_state.json porta solo cassa e BTP, non una copia delle posizioni",
      "holdings" not in _stato_chiavi and {"cash", "btp"} <= _stato_chiavi,
      extra=f"chiavi trovate: {sorted(_stato_chiavi)}")

# --- 3. riconciliazione: la barra in formazione non e' una cache vecchia ---
# ⚠ Le due cause hanno rimedi diversi e uno dei due NON ESISTE: a mercato aperto rigenerare la
#   raccolta e' lavoro sprecato. L'ora si INIETTA, cosi' il check non dipende da quando gira
#   (v402: un ramo temporale che nessun test puo' esercitare non e' una protezione).
sys.path.insert(0, str(_ROOT / "scripts"))
import riconciliazione as _ric
from datetime import datetime as _dt, timezone as _tz
_aperto = _dt(2026, 9, 9, 17, 30, tzinfo=_tz.utc)    # 13:30 ET, campana non suonata
_chiuso = _dt(2026, 9, 9, 21, 30, tzinfo=_tz.utc)    # 17:30 ET, seduta finita
check("v439 a sessione aperta la barra di oggi risulta IN FORMAZIONE",
      _ric.barra_in_formazione("2026-09-09", _aperto) is True)
check("v439 a sessione chiusa la stessa barra risulta CHIUSA",
      _ric.barra_in_formazione("2026-09-09", _chiuso) is False)
check("v439 una seduta che non e' oggi e' sempre chiusa, a qualunque ora",
      _ric.barra_in_formazione("2026-09-08", _aperto) is False
      and _ric.barra_in_formazione("2026-09-08", _chiuso) is False)
# ⚠ il COLLEGAMENTO, non solo il controllo: togliendo la riga che aggancia la funzione al
#   messaggio i tre check qui sopra restano verdi e il gate torna a dare il rimedio sbagliato
#   (lezione v399 — il check provava il controllo, non il collegamento).
_src_ric = (_ROOT / "scripts" / "riconciliazione.py").read_text(encoding="utf-8")
_corpo_ric = "\n".join(l for l in _src_ric.splitlines() if not l.lstrip().startswith("#"))
check("v439 il messaggio del gate e' agganciato a barra_in_formazione, non solo definito",
      "barra_in_formazione(seduta_pipe)" in _corpo_ric
      and "IN FORMAZIONE" in _corpo_ric and "cache della raccolta e' indietro" in _corpo_ric)


# ═══ v440 — I GATE DELLO STRUMENTO NUOVO ═════════════════════════════════════════════════
# ⚠⚠ `scripts/conseguenze.py` e' nato ieri e nessun check lo guardava: *una fonte che nessun
#   gate sorveglia puo' morire il giorno in cui nasce* (v390). E qui il costo sarebbe piu' alto
#   che altrove, perche' e' lo strumento che il CEO usa per decidere QUANTO muovere: un numero
#   sbagliato qui non produce un'analisi imprecisa, produce un ordine sbagliato.
# ⚠ I check guardano PROPRIETA' che una formula sbagliata non puo' soddisfare per caso — non i
#   valori che mi aspetto, che si possono sbagliare insieme al codice (v326).
import subprocess as _sp, re as _re
_CONS = _sp.run([sys.executable, str(_ROOT / "scripts" / "conseguenze.py")],
                capture_output=True, text=True, cwd=str(_ROOT))
_out = _CONS.stdout
check("v440 conseguenze.py esegue e parla", _CONS.returncode == 0 and len(_out) > 500,
      extra=f"exit {_CONS.returncode}, {len(_out)} caratteri, stderr: {_CONS.stderr[:200]}")

_lib = _json.loads((_ROOT / "data" / "libro.json").read_text(encoding="utf-8"))
_dati = _json.loads((_ROOT / "data" / "data.json").read_text(encoding="utf-8"))
_px = {r["ticker"]: float(r["price"]) for r in
       ((_dati.get("watchlist") or []) + (_dati.get("portfolio") or []))
       if r.get("ticker") and isinstance(r.get("price"), (int, float))}
_pos = {r["ticker"]: r for r in
        _json.loads((_ROOT / "config" / "posizioni.json").read_text(encoding="utf-8"))["posizioni"]}

# --- 1. la ricostruzione COINCIDE con cio' che la pipeline pubblica ---
# ⚠⚠ E' il check che rende affidabile tutto il resto: l'effetto di una mossa si calcola
#   RIFACENDO sqrt(w' S w) dalla matrice, non scalando la volatilita' pubblicata (v391 — un
#   numero plausibile e divergente e' peggio di uno dichiarato mancante). Se la ricostruzione
#   non riproduce il punto di partenza, ogni "dopo la mossa" e' costruito su una base diversa.
#   Misurato il 09/09: 49,30% contro 49,30%, scarto 0,000 pp.
sys.path.insert(0, str(_ROOT / "scripts"))
import conseguenze as _C
_v0 = _C.vol_libro(_lib["pesi"], _lib["correlazioni"], _lib["volatilita_nome"])
_s0 = _C.scommesse(_lib["pesi"], _lib["correlazioni"])
# ⚠ v484 — la tolleranza viene dall'ARROTONDAMENTO PUBBLICATO, non da una costante: libro.json scrive le
#   correlazioni a 2 decimali, le volatilita' a 3 e i pesi a 4, e da quegli arrotondamenti la ricostruzione puo'
#   scostarsi fino al limite qui sotto (derivata prima, caso peggiore). Il 09/09 lo scarto era 0,000 pp e la
#   tolleranza fissa a 0,05 pp reggeva; il 14/10, con SKHY nella matrice su 67 sedute, lo scarto e' 0,054 pp —
#   dentro un limite di ~0,19 pp — e il check e' andato rosso su codice corretto (la classe v429: un check che
#   vale finche' i dati lo concedono). Una formula sbagliata sbaglia di punti interi, non di decimi.
def _limite_arrotondamento(pesi, corr, vol_nome, vol):
    t = [k for k in pesi if k in vol_nome and k in corr]
    w = {k: pesi[k] for k in t}; s = {k: vol_nome[k] for k in t}
    dv2 = sum(2 * w[i] * w[j] * s[i] * s[j] * 0.005 for a, i in enumerate(t) for j in t[a + 1:])
    for k in t:
        m = abs(sum(w[j] * s[j] * (corr[k].get(j) if corr[k].get(j) is not None else 0) for j in t))
        dv2 += 2 * w[k] * m * 0.0005 + 2 * s[k] * m * 0.00005
    return dv2 / (2 * vol) + 0.00005
_lim440 = _limite_arrotondamento(_lib["pesi"], _lib["correlazioni"], _lib["volatilita_nome"], _lib["volatilita"])
# ⚠ v572 — dal NAV a quote costanti (v571) la "volatilita" pubblicata e' la REALIZZATA
#   della serie NAV (pesi derivanti), NON sqrt(w'Σw) coi pesi finali: il 21/12/2026
#   68,61% contro 69,90% ricostruita, e questo check e' andato rosso in CI su codice
#   corretto nel metodo ma con due grandezze sotto la stessa etichetta. Ora libro.json
#   pubblica anche volatilita_matrice_pesi_finali e l'identita' si verifica contro
#   QUELLA. Transizione dichiarata (come C18): finche' il run pipeline post-v572 non
#   rigenera libro.json il campo manca; in quel caso si pretende il metodo NAV
#   dichiarato e uno scarto spiegato (<5pp, non un errore di formula), e dal primo
#   libro rigenerato il confronto torna duro entro il limite di arrotondamento.
_vol_matrice_pub = _lib.get("volatilita_matrice_pesi_finali")
if isinstance(_vol_matrice_pub, (int, float)):
    _ok440 = (_v0 is not None and abs(_v0 - _vol_matrice_pub) <= _lim440 and _lim440 < 0.005)
    _extra440 = f"ricostruita {_v0}, matrice pubblicata {_vol_matrice_pub}, limite {_lim440:.5f}"
else:
    _ok440 = (_v0 is not None and "NAV quote costanti" in (_lib.get("metodo_rischio") or "")
              and abs(_v0 - _lib["volatilita"]) < 0.05 and _lim440 < 0.005)
    _extra440 = (f"transizione dichiarata: volatilita_matrice assente (libro pre-v572), "
                 f"ricostruita {_v0}, NAV pubblicata {_lib['volatilita']}, limite {_lim440:.5f}")
check("v440 la volatilita' ricostruita dalla matrice riproduce quella a pesi finali pubblicata, entro l'errore che "
      "l'arrotondamento pubblicato consente (e il limite stesso resta piccolo: sotto mezzo punto)",
      _ok440, extra=_extra440)
check("v572 conseguenze etichetta le due volatilita' distinte (matrice pesi fermi vs realizzata NAV)",
      "a pesi di oggi (matrice)" in _out and "realizzata NAV quote costanti" in _out,
      extra="intestazione conseguenze senza le due etichette")
check("v440 le scommesse effettive ricostruite riproducono quelle pubblicate",
      _s0 is not None and abs(_s0 - _lib["scommesse_effettive"]) < 0.01,
      extra=f"ricostruite {_s0}, pubblicate {_lib['scommesse_effettive']}")

# --- 2. il numero di azioni PORTA DAVVERO ALLA SOGLIA (giro di andata e ritorno) ---
# ⚠ Si legge dall'OUTPUT vero e si riapplica ai prezzi veri: un check che ricalcolasse la
#   formula confermerebbe la mia stessa assunzione invece di misurare la proprieta' (v326).
_SOGLIA = _C.SOGLIE["nome"][0]
_tot = sum(_px[t] * _pos[t]["qta"] for t in _lib["pesi"] if t in _px and t in _pos)
_mosse = _re.findall(r"▸ (\w+) — oggi[^\n]*\n\s+per arrivare al \d+%: ([\d.,]+) azioni su ([\d.,]+)", _out)
def _num(s): return float(s.replace(",", ""))
_esiti, _passi = [], []
for _tk, _m, _q in _mosse:
    _p = _px.get(_tk)
    if not _p: continue
    _qn = _num(_q) - _num(_m)
    _nuovoTot = _tot - _num(_m) * _p
    _esiti.append((_tk, _qn * _p / _nuovoTot))
    _passi.append(_p / _nuovoTot)          # quanto pesa UNA azione sul libro dopo la mossa
# ⚠ Con le azioni INTERE il peso non cade esattamente sulla soglia: l'invariante e' che la
#   RAGGIUNGA (stia sotto) e che non la superi di piu' di quanto vale una singola azione —
#   spostarne una in meno la lascerebbe sopra, una in piu' sarebbe di troppo.
check("v440 le azioni da spostare portano il peso alla soglia, a meno di un'azione intera",
      len(_esiti) >= 1 and all(w <= _SOGLIA + 1e-9 and (_SOGLIA - w) < _passo
                               for (_, w), _passo in zip(_esiti, _passi)),
      extra=f"pesi risultanti: {[(t, round(w*100, 3)) for t, w in _esiti]} contro {_SOGLIA*100}%")

# --- 3. il PREZZO a cui la soglia si raggiunge da sola la raggiunge davvero ---
# Il ramo "senza operare" e' quello che evita una vendita: se il prezzo e' sbagliato, il CEO
# aspetta un livello che non riporta niente dove dice.
_prezzi = _re.findall(r"▸ (\w+) —[\s\S]*?si raggiunge se \w+ scende a ([\d.,]+) \$", _out)
_esitiP = []
for _tk, _ps in _prezzi:
    _p, _q = _px.get(_tk), (_pos.get(_tk) or {}).get("qta")
    if not (_p and _q): continue
    _altri = _tot - _q * _p
    _nuovo = _num(_ps)
    _esitiP.append((_tk, _q * _nuovo / (_altri + _q * _nuovo)))
check("v440 il prezzo 'senza operare' porta il peso alla soglia, non a un altro livello",
      len(_esitiP) >= 1 and all(abs(w - _SOGLIA) < 0.005 for _, w in _esitiP),
      extra=f"pesi a quel prezzo: {[(t, round(w*100, 2)) for t, w in _esitiP]}")

# --- 3bis. le cifre stampate sono coerenti fra loro: non si vende mezza azione ---
# ⚠⚠ E' il difetto chiuso in v440: le azioni si stampavano arrotondate e controvalore,
#   plusvalenza e imposta si calcolavano sul numero con la virgola. Il CEO leggeva "29 azioni"
#   accanto al controvalore di 28,94. Classe v433/v415 — due derivazioni della stessa
#   grandezza, una arrotondata e una no — su uno strumento che dice QUANTO muovere.
_coer = _re.findall(r"▸ (\w+) — oggi[^\n]*\n\s+per arrivare al \d+%: ([\d.,]+) azioni su [\d.,]+\s+\(([\d.,]+) \$", _out)
check("v440 il controvalore stampato e' le azioni STAMPATE per il prezzo, non una frazione",
      len(_coer) >= 1 and all(abs(_num(c) - _num(m) * _px[t]) < 1 for t, m, c in _coer if t in _px),
      extra=f"terne (titolo, azioni, controvalore): {_coer}")

# --- 4. il conto fiscale e' il 26% della plusvalenza di CIO' CHE SI MUOVE ---
# ⚠ Non della posizione intera: e' l'errore naturale, e darebbe un'imposta 2-3 volte piu' alta
#   su MU. L'aliquota e' un FATTO (partecipazioni non qualificate), non una convenzione nostra.
_fisc = _re.findall(r"▸ (\w+) —[\s\S]*?plusvalenza ([\d.,]+) \$ → imposta ([\d.,]+) \$", _out)
check("v440 l'imposta e' il 26% della plusvalenza delle sole azioni spostate",
      len(_fisc) >= 1 and all(abs(_num(i) - _num(p) * _C.ALIQUOTA) < 2 for _, p, i in _fisc)
      and all(abs(_num(p) - (_px[t] - _pos[t]["pmc"]) * _num(dict((a, b) for a, b, c in _mosse)[t])) < 2
              for t, p, i in _fisc if t in _px and t in _pos),
      extra=f"coppie plus/imposta: {_fisc}")

# --- 5. le tre cose che il sistema NON sa restano dichiarate in testa ---
# ⚠⚠ E' la riga che tiene lo strumento dalla parte dei fatti: senza, l'aritmetica si legge come
#   la quantita' GIUSTA invece che come la conseguenza di una soglia. Il divieto di dimensionare
#   e' stato spostato, non tolto (v439), e poggia su questa dichiarazione.
check("v440 lo strumento dichiara in testa i due buchi che nessun numero colma",
      "altri conti" in _out and "fiscale pregressa" in _out
      and "non quale mossa fare" in _out and "nessuno e' una raccomandazione" in _out)

# --- 6. il denominatore delle prime tre e' NOMINATO ---
# La disciplina del pacchetto pubblica la stessa regola su tutti i nomi e da' un numero piu'
# basso: affiancarli senza dirlo e' cio' che il collaudo ordina a chi legge di segnalare (v414).
check("v440 la riga delle prime tre nomina il proprio denominatore e l'altro",
      "denominatore: i" in _out and "nomi DENTRO la matrice" in _out
      and "stessa misura su due insiemi" in _out)


# ═══ v448 — SORVEGLIANZA: il selettore su cui la Routine oraria decide ═══════════════════════
# ⚠⚠ LO STATO SI COSTRUISCE, NON SI ASPETTA. Nessuno di questi fenomeni esiste nello snapshot di
#   oggi (zero voci fuori finestra, zero pipeline ferme, zero movimenti oltre 2x ATR): un check
#   che li leggesse sarebbe verde per ASSENZA DEL FENOMENO, la trappola gia' pagata cinque volte
#   in questo progetto (v196, v229, v421, v429, v431). Qui i dati sono sintetici e contengono il
#   caso per costruzione, a qualunque ora giri la suite.
import datetime as _dt
import subprocess as _sub
import sorveglianza as _S

_ORA = _dt.datetime(2026, 9, 11, 16, 0, tzinfo=_dt.timezone.utc)


def _snap(voci_tk=None, voci_macro=None, righe=None, **kw):
    """Uno snapshot minimo che contiene esattamente il fenomeno da misurare."""
    nt = {"per_titolo": voci_tk if voci_tk is not None else {}, "letto_il": "2026-09-11T15:00:00Z",
          "non_letti": kw.get("non_letti", []), "senza_notizie": kw.get("senza_notizie", [])}
    d = {"updated_at": kw.get("updated_at", "2026-09-11T15:00:00Z"),
         "portfolio": righe or [], "watchlist": [],
         "macro": {"news": ({"voci": voci_macro, "fonti": ["F1"], "fonti_mute": kw.get("mute", []),
                             "fonti_non_lette": kw.get("non_lette", [])}
                            if voci_macro is not None else {}),
                   "credit": {"spread_hy": kw.get("hy", 2.7)},
                   "fedwatch": {"meetings": kw.get("meetings", [])}}}
    if voci_tk is not None or kw.get("forza_nt"):
        d["news_titoli"] = nt
    return d


def _voce(quando, titolo, url="u"):
    return {"quando": quando, "titolo": titolo, "fonte": "Nasdaq", "url": url}


# --- 1. la finestra E' la deduplica: una voce vecchia non rientra all'ora dopo ---
# ⚠ E' il perno dell'intero disegno: la Routine accende una sessione NUOVA a ogni scatto e non ha
#   memoria, quindi senza la finestra la stessa notizia suonerebbe ogni ora finche' resta nel feed
#   (il feed ha una finestra di 14 giorni).
_b = _S.raccogli(_snap(voci_tk={"MU": [_voce("2026-09-11T15:30:00Z", "dentro"),
                                       _voce("2026-09-11T14:00:00Z", "fuori")]}), _ORA, 70, {"MU"})
check("v448 la finestra tiene la voce fresca e lascia fuori quella vecchia",
      [v["titolo"] for v in _b["titoli"]] == ["dentro"],
      extra=f"raccolte: {[v['titolo'] for v in _b['titoli']]}")

# --- 2. l'orologio e' un PARAMETRO, non l'ora in cui gira la suite (v402) ---
_d2 = _snap(voci_tk={"MU": [_voce("2026-09-11T15:30:00Z", "x")]})
check("v448 spostando l'orologio avanti la stessa voce esce dalla finestra",
      len(_S.raccogli(_d2, _ORA, 70, {"MU"})["titoli"]) == 1
      and len(_S.raccogli(_d2, _ORA + _dt.timedelta(hours=3), 70, {"MU"})["titoli"]) == 0)

# --- 3. il marcatore del ticker e' SENSIBILE AL MAIUSCOLO ---
# ⚠ `BE` e `MU` sono parole inglesi comuni: un ancoraggio aperto accenderebbe il marcatore su
#   quasi ogni titolo. E' la trappola mg-card/mg-card-head, gia' pagata quattro volte.
_nomi = {"BE": "Bloom Energy Corporation", "MU": "Micron Technology, Inc."}
check("v448 'be' minuscolo non marca BE, '(BE)' si'",
      _S.nomi_citati("This could be a good day for chips", _nomi) == []
      and "BE" in _S.nomi_citati("Bloom Energy (BE) beats estimates", _nomi),
      extra=f"minuscolo={_S.nomi_citati('This could be a good day for chips', _nomi)}")

# --- 4. una parola generica del nome non accende il marcatore ---
# Difetto vero, visto sul feed del giorno: `Bloom Energy` marcava BE su "PBF Energy and Lennar
# have been highlighted..." perche' si provavano TUTTI i token del nome e "Energy" e' il settore.
check("v448 'PBF Energy' non marca Bloom Energy, 'Bloom' si'",
      _S.nomi_citati("PBF Energy and Lennar have been highlighted", _nomi) == []
      and _S.nomi_citati("Bloom beats on revenue", _nomi) == ["BE"])
# ⚠ Il caso sopra e' il difetto REALE visto sul feed, e da solo non discrimina: lo chiude gia'
#   l'elenco delle parole generiche. Questo secondo caso misura la proprieta' che resta —
#   SOLO il primo token identifica la societa' — con un secondo token che generico non e'.
check("v448 il secondo token del nome non identifica la societa'",
      _S.nomi_citati("Beacon Roofing Supply rises", {"XX": "Alpha Beacon Holdings"}) == []
      and _S.nomi_citati("Alpha Beacon wins contract", {"XX": "Alpha Beacon Holdings"}) == ["XX"])
# ⚠⚠ E il caso PIU' pericoloso del libro di oggi: MSTR si chiama `Strategy Inc`. Senza l'elenco
#   delle parole generiche, ogni titolo che contiene la parola "strategy" — e ne contiene una
#   valanga — marcherebbe MSTR, cioe' il marcatore sarebbe acceso sempre e non direbbe piu'
#   niente. Il ticker resta la strada che funziona.
check("v448 un nome che E' una parola comune non accende il marcatore, il ticker si'",
      _S.nomi_citati("Company outlines new growth strategy", {"MSTR": "Strategy Inc"}) == []
      and _S.nomi_citati("MSTR jumps on buyback", {"MSTR": "Strategy Inc"}) == ["MSTR"])

# --- 5. la stessa voce in piu' feed e' UNA riga, e i feed si sommano ---
# In quanti feed compare e' informazione: uno = notizia sul nome, sei = cronaca di mercato.
_b5 = _S.raccogli(_snap(voci_tk={"MU": [_voce("2026-09-11T15:30:00Z", "cronaca")],
                                 "AMD": [_voce("2026-09-11T15:30:00Z", "cronaca")],
                                 "NVDA": [_voce("2026-09-11T15:31:00Z", "propria")]}),
                  _ORA, 70, {"MU", "AMD", "NVDA"})
_per = {v["titolo"]: v["feed"] for v in _b5["titoli"]}
check("v448 una voce in due feed resta una riga e dichiara entrambi i feed",
      len(_b5["titoli"]) == 2 and sorted(_per["cronaca"]) == ["AMD", "MU"]
      and _per["propria"] == ["NVDA"], extra=str(_per))

# --- 6. il MOVIMENTO non esce nello scatto orario, esce solo dopo la campana ---
# ⚠⚠ `change_pct` e' la variazione dalla chiusura precedente: sopra soglia resterebbe tale per
#   tutta la seduta, quindi nello scatto orario suonerebbe OGNI VOLTA. Un avviso che suona sempre
#   non avvisa (v421, v427). E' una proprieta' della resa, non un dettaglio di stampa.
_righe6 = [{"ticker": "MU", "name": "Micron", "change_pct": -12.0, "atr_pct": 5.0,
            "risk_contrib_pct": 33.7}]
_b6 = _S.raccogli(_snap(righe=_righe6, voci_tk={}), _ORA, 70, {"MU"})
_orario = _S.stampa(_b6, _ORA, 70, False, "2026-08-23")
_dopo = _S.stampa(_b6, _ORA, 70, True, "2026-08-23")
check("v448 il movimento oltre soglia esce con --chiusura e NON nello scatto orario",
      "MOVIMENTO OLTRE" not in _orario and "MU:" not in _orario
      and "MOVIMENTO OLTRE" in _dopo and "MU:" in _dopo)

# --- 7. la soglia e' sull'ampiezza DEL TITOLO, non una percentuale uguale per tutti ---
# ⚠ Lezione v210: una soglia percentuale segnala sempre lo stesso nome, quello piu' volatile.
#   Qui i due titoli si muovono dello STESSO 8% e solo quello stretto deve scattare.
_b7 = _S.raccogli(_snap(righe=[
    {"ticker": "LARGO", "change_pct": 8.0, "atr_pct": 7.0},
    {"ticker": "STRETTO", "change_pct": 8.0, "atr_pct": 2.0}], voci_tk={}),
    _ORA, 70, {"LARGO", "STRETTO"})
check("v448 a parita' di variazione scatta solo chi supera la PROPRIA ampiezza",
      [v["tk"] for v in _b7["movimenti"]] == ["STRETTO"],
      extra=str([(v["tk"], round(v["rap"], 2)) for v in _b7["movimenti"]]))

# --- 7b. l'ESCURSIONE e' la seconda meta' della domanda ---
# ⚠⚠ Il caso reale che ha aperto questo ramo: l'11/09 ORCL ha percorso il 10,1% fra minimo e
#   massimo dopo la trimestrale — due volte la propria ampiezza — e ha chiuso a +0,04%. Con la
#   sola variazione da chiusura a chiusura il brief sarebbe stato MUTO sull'unico nome del libro
#   che avesse avuto una giornata. E l'etichetta non afferma una direzione che il dato non
#   porta (v405): un'escursione che chiude piatta dice che il prezzo e' tornato, non dove e'
#   andato.
_b7b = _S.raccogli(_snap(righe=[
    {"ticker": "TORNA", "change_pct": 0.04, "atr_pct": 5.0, "day_high": 166.0,
     "day_low": 150.0, "price": 153.0},
    {"ticker": "FERMO", "change_pct": 0.5, "atr_pct": 5.0, "day_high": 101.0,
     "day_low": 99.0, "price": 100.0}], voci_tk={}), _ORA, 70, {"TORNA", "FERMO"})
_t7b = _S.stampa(_b7b, _ORA, 70, True, "x")
check("v448 l'escursione oltre soglia entra anche con la chiusura piatta, e dichiara il ritorno",
      [v["tk"] for v in _b7b["movimenti"]] == ["TORNA"]
      and "escursione della seduta" in _t7b and "ed e' tornato" in _t7b,
      extra=str([v["tk"] for v in _b7b["movimenti"]]))

# --- 7c. quando le due misure CONCORDANO la riga non dice che il prezzo e' tornato ---
_b7c = _S.raccogli(_snap(righe=[{"ticker": "CROLLA", "change_pct": -14.0, "atr_pct": 5.0,
                                 "day_high": 101.0, "day_low": 85.0, "price": 86.0}],
                         voci_tk={}), _ORA, 70, {"CROLLA"})
_t7c = _S.stampa(_b7c, _ORA, 70, True, "x")
check("v448 con chiusura ed escursione entrambe oltre soglia la riga parla di conferma, non di ritorno",
      "la chiusura conferma la direzione" in _t7c and "ed e' tornato" not in _t7c)

# --- 7d. senza minimo e massimo il titolo non sparisce: resta la chiusura ---
# ⚠ Un ripiego che fa sparire una riga e' peggio del dato mancante (v187, v406).
_b7d = _S.raccogli(_snap(righe=[{"ticker": "SENZA", "change_pct": -13.0, "atr_pct": 5.0}],
                        voci_tk={}), _ORA, 70, {"SENZA"})
check("v448 senza minimo e massimo la soglia sulla chiusura funziona lo stesso",
      [v["tk"] for v in _b7d["movimenti"]] == ["SENZA"]
      and _b7d["movimenti"][0]["rap_esc"] is None)

# --- 8. fonte ASSENTE, fonte NON LETTA e fonte MUTA si dichiarano in tre modi diversi ---
# ⚠⚠ "nessuna notizia" e "la fonte non ha risposto" si leggono uguali e significano l'opposto
#   (v389, v421). E' la classe che ha tenuto le news macro morte per un anno.
_ass = _S.stampa(_S.raccogli(_snap(voci_tk=None), _ORA, 70, {"MU"}), _ORA, 70, False, "x")
_nl = _S.stampa(_S.raccogli(_snap(voci_tk={"MU": []}, non_letti=["SKHY"], senza_notizie=["BE"]),
                            _ORA, 70, {"MU"}), _ORA, 70, False, "x")
check("v448 assente, non letta e muta producono tre dichiarazioni distinte",
      "ASSENTE dallo snapshot" in _ass and "misura che manca" in _ass
      and "NON letti (la fonte non ha risposto): SKHY" in _nl
      and "letti e senza voci: BE" in _nl and "FEED PER-TITOLO: ASSENTE" not in _nl)
# ⚠ La sonda e' stata sbagliata alla prima stesura: cercava "ASSENTE" in tutto il brief, che lo
#   contiene legittimamente nella riga del feed MACRO (in quello scenario macro.news e' vuoto).
#   Un check rosso e' prima di tutto una sonda da verificare contro il testo vero (v433).

# --- 9. la pipeline ferma oltre 24 ore e' un GUASTO dichiarato, non un ritardo ---
_vecchio = _S.stampa(_S.raccogli(_snap(voci_tk={}, updated_at="2026-09-09T15:00:00Z"),
                                 _ORA, 70, {"MU"}), _ORA, 70, False, "x")
check("v448 oltre 24 ore il brief dichiara la pipeline ferma e che i prezzi non sono di adesso",
      "PIPELINE FERMA" in _vecchio and "NON sono quelli di adesso" in _vecchio
      and "49.0 ore" in _vecchio)

# --- 10. ogni soglia stampata si DICHIARA convenzione (v240) ---
# Nel file non esiste nessun limite di movimento e nessuna soglia di spread: sono affermazioni
# del mestiere, e una tacca disegnata senza provenienza e' esattamente il difetto della v240.
_conv = _S.stampa(_S.raccogli(_snap(voci_tk={}, hy=2.7, meetings=[
    {"date": "2026-09-16", "mosse_25bp": 1.97, "prezzata_dal_contratto": True}]),
    _ORA, 70, {"MU"}), _ORA, 70, True, "x")
check("v448 movimento, credito e FOMC dichiarano cosa e' convenzione e cosa e' calcolo nostro",
      "e' una CONVENZIONE" in _conv and "convenzione, non un dato del file" in _conv
      and "nostro calcolo sul future, NON una probabilita'" in _conv)

# --- 11. IL COLLEGAMENTO, non il controllo (v399, v443) ---
# ⚠⚠ I dieci check sopra passano un dizionario costruito a mano: se domani la pipeline
#   rinominasse una chiave, resterebbero tutti verdi e il brief uscirebbe vuoto in silenzio —
#   che e' letteralmente il guasto per cui le news macro sono morte un anno. Questo check legge
#   il data.json VERO e pretende che le chiavi che lo script interroga esistano davvero.
_vero = _S._dati()
_nt_vero = _vero.get("news_titoli") or {}
_mn_vero = (_vero.get("macro") or {}).get("news") or {}
check("v448 le chiavi che il selettore legge esistono nel data.json vero",
      isinstance(_nt_vero.get("per_titolo"), dict) and (len(_nt_vero["per_titolo"]) > 0 or len(_nt_vero.get("non_letti") or []) > 0)
      and isinstance(_mn_vero.get("voci"), list)
      and all("quando" in v and "titolo" in v for v in _mn_vero["voci"][:3])
      and isinstance(((_vero.get("macro") or {}).get("fedwatch") or {}).get("meetings"), list),
      extra=f"per_titolo={len(_nt_vero.get('per_titolo') or {})} macro={len(_mn_vero.get('voci') or [])}")

# --- 12. gira davvero, sui dati veri, ed esce 0 ---
# Un modulo che importa non e' un comando che funziona: la Routine lo invoca da riga di comando.
_run = _sub.run([sys.executable, str(Path(__file__).resolve().parent / "sorveglianza.py"),
                 "--chiusura", "--adesso", "2026-09-11T16:00:00Z"],
                capture_output=True, text=True, cwd=str(Path(__file__).resolve().parent.parent))
check("v448 il comando gira sui dati veri, esce 0 e stampa tutte le sezioni",
      _run.returncode == 0 and "SORVEGLIANZA LIBRO" in _run.stdout
      and "NOTIZIE SUI NOMI DEL LIBRO" in _run.stdout and "MACRO, ultimi" in _run.stdout
      and "MOVIMENTO OLTRE" in _run.stdout and "CREDITO:" in _run.stdout,
      extra=(_run.stderr or "")[-300:])



# ============================ v451 — BRIEF QUOTIDIANO ============================
# Lo strumento nasce SORVEGLIATO: una fonte che nessun check guarda puo' morire il giorno in
# cui nasce (v390) — le news macro sono state morte un anno prima che qualcuno se ne accorgesse.
_BRIEF = Path("scripts/brief.py").read_text(encoding="utf-8")
# ⚠ Chi cerca l'ASSENZA di una costruzione guarda il CODICE: i commenti e le docstring che
# SPIEGANO la misura contengono per forza le stringhe cercate — e' il gate che trova se stesso
# (v213, v240, v393, v395). Qui si tolgono sia i commenti sia le docstring.
def _solo_codice_py(sorgente):
    import ast as _ast
    albero = _ast.parse(sorgente)
    docs = set()
    for nodo in _ast.walk(albero):
        if isinstance(nodo, (_ast.Module, _ast.FunctionDef, _ast.AsyncFunctionDef, _ast.ClassDef)):
            corpo = getattr(nodo, "body", [])
            if corpo and isinstance(corpo[0], _ast.Expr) and isinstance(corpo[0].value, _ast.Constant) \
               and isinstance(corpo[0].value.value, str):
                docs.add(id(corpo[0]))
    righe = sorgente.splitlines()
    fuori = set()
    for nodo in _ast.walk(albero):
        if id(nodo) in docs:
            for n in range(nodo.lineno - 1, nodo.end_lineno):
                fuori.add(n)
    return "\n".join(r.split("#")[0] for i, r in enumerate(righe) if i not in fuori)

_BRIEF_CODICE = _solo_codice_py(_BRIEF)

import importlib.util as _ilu
_sp = _ilu.spec_from_file_location("_bf", "scripts/brief.py")
_bf = _ilu.module_from_spec(_sp); _sp.loader.exec_module(_bf)

check("v451 l'ATR e' quello di WILDER, non la media semplice a 14",
      "def atr_wilder" in _BRIEF_CODICE and "a = (a * (n - 1) + x) / n" in _BRIEF_CODICE)

# Lo stato si COSTRUISCE (v425, v429, v431): barre in cui l'ampiezza CROLLA a meta' serie, dove
# Wilder (memoria lunga) e la media a 14 (memoria corta) devono divergere per costruzione.
_b = [{"t": f"d{i}", "o": 100, "h": 100 + (10 if i < 20 else 1),
       "l": 100 - (10 if i < 20 else 1), "c": 100} for i in range(40)]
_w = _bf.atr_wilder(_b)
_m14 = sum(max(_b[i]["h"] - _b[i]["l"], abs(_b[i]["h"] - _b[i-1]["c"]), abs(_b[i]["l"] - _b[i-1]["c"]))
           for i in range(len(_b) - 14, len(_b))) / 14
check("v451 Wilder ha memoria lunga: su ampiezza in calo sta SOPRA la media a 14",
      _w is not None and _w > _m14 * 1.5, extra=f"wilder={_w:.2f} media14={_m14:.2f}")

# ⚠ NON basta che il NOME esista: il gate deve vedere la DIVISIONE per l'ampiezza, altrimenti
# resta verde su un confronto fatto in percentuale (iniezione che non mordeva, 12/09/2026).
check("v451 la soglia del movimento e' in ATR, mai in percentuale",
      "SOGLIA_ATR" in _BRIEF_CODICE and "non una percentuale" in _BRIEF
      and 'r["escursione_pct"] / r["atr_pct"]' in _BRIEF_CODICE
      and 'abs(q["cp"]) / r["atr_pct"]' in _BRIEF_CODICE)

check("v451 si guarda l'ESCURSIONE oltre alla chiusura (v449)",
      "escursione_pct" in _BRIEF_CODICE
      and 'r.get("escursione_atr")' in _BRIEF_CODICE)

check("v451 le tre sorti di una fonte sono distinte e rese tutte e tre",
      all(x in _BRIEF_CODICE for x in ("titoli_non_letti", "titoli_muti",
                                       "macro_non_lette", "macro_mute"))
      and "NON LETTI (diverso da" in _BRIEF and "letti e senza voci in finestra" in _BRIEF)

check("v451 il filtro macro dichiara di essere a parole e fallibile nei due versi",
      "_e_macro" in _BRIEF_CODICE and "TERMINI_MACRO" in _BRIEF_CODICE
      and "filtro A PAROLE" in _BRIEF and "fallibile in entrambi i versi" in _BRIEF)

# ⚠⚠ WSJ risponde 200 con venti voci ben formate datate GENNAIO 2025. Misurato il 12/09/2026.
check("v451 WSJ resta ESCLUSO e la ragione e' scritta, non dimenticata",
      "feeds.a.dj.com" not in _BRIEF_CODICE and "ESCLUSO DELIBERATAMENTE" in _BRIEF
      and "GENNAIO 2025" in _BRIEF)

check("v451 Reddit, X e StockTwits non sono fonti del brief",
      not any(x in _BRIEF_CODICE for x in ("reddit.com", "//x.com", "twitter.com", "stocktwits")))

# ⚠ RIAGGANCIATO in v452. L'invariante non e' "data.json non compare mai": da v452 il blocco
# macro legge le serie dalla pipeline, che le pubblica con la chiave FRED nei secret di GitHub
# (il repo e' pubblico e l'ambiente delle Routine non eredita variabili: non c'e' altro posto).
# L'invariante vero, scritto nel commento del gate originale, e' piu' stretto: le POSIZIONI non
# devono venire dalla pipeline, cosi' che se la pipeline muore il libro resti vero (v439 —
# stesso riaggancio, stessa ragione, sulla stessa classe).
_CORPO_LIBRO = _BRIEF_CODICE[_BRIEF_CODICE.index("def leggi_libro"):]
_CORPO_LIBRO = _CORPO_LIBRO[:_CORPO_LIBRO.index("\ndef ", 5)]
check("v451 le POSIZIONI vengono da memoria/LIBRO.md, mai dalla pipeline",
      "LIBRO.md" in _CORPO_LIBRO and "data.json" not in _CORPO_LIBRO)
check("v452 il blocco macro legge la pipeline e ne DICHIARA l'eta'",
      "def macro_dalla_pipeline" in _BRIEF_CODICE
      and "updated_at" in _BRIEF_CODICE and "eta_ore" in _BRIEF_CODICE
      and "PIPELINE FERMA DA" in _BRIEF)

# ⚠ RIAGGANCIATO in v452: la chiave FRED non esiste piu' in questo strumento. L'invariante
# che contava non era "senza chiave" ma **senza il dato si dichiara il buco** (v396).
check("v452 senza i dati della pipeline si dichiara il buco invece di tacere",
      "data.json ASSENTE" in _BRIEF_CODICE and "data.json ILLEGGIBILE" in _BRIEF_CODICE
      and "e' il dato che manca" in _BRIEF and "nessun movimento" in _BRIEF)
check("v452 nessuna chiamata diretta a FRED e nessuna chiave nel brief",
      "stlouisfed.org" not in _BRIEF_CODICE and "FRED_API_KEY" not in _BRIEF_CODICE
      and "api_key" not in _BRIEF_CODICE)
# ⚠ Una riga che non porta la data lo DICHIARA invece di prendere quella del run, che sarebbe
#   la data di un'altra cosa (classe v431: l'etichetta dall'orologio e il valore dai dati).
# ⚠ v478 — riagganciato: la frase pretesa era la nota della riga dei Fed Funds, che ora porta
#   la data dell'EFFR del giorno (o il mese della media mensile). L'invariante resta e vale per
#   la riga che una data non ce l'ha davvero: il cambio dello snapshot.
check("v452 una serie senza rilevazione lo dichiara, non eredita la data del run",
      "rilevazione non dichiarata" in _BRIEF
      and "quotazione dello snapshot, non una serie datata" in _BRIEF)

check("v451 l'etichetta del feed dichiara la PROVENIENZA, non l'attribuzione",
      "NON 'notizia su TK'" in _BRIEF and "in_feed" in _BRIEF_CODICE)

check("v451 le variazioni nominano la seduta e non usano un avverbio (v416)",
      "nell'ultima seduta" in _BRIEF and "seduta del {r.get(" in _BRIEF)

check("v451 il brief dichiara il confine: livelli si', quantita' no",
      "Direzione e livelli si', quantita' no" in _BRIEF and "NON conosce: altri conti" in _BRIEF)

# Il libro si legge davvero: un modulo che importa non e' un parser che funziona.
_pos, _cassa, _sorv = _bf.leggi_libro()
# ⚠ v459: il check pretendeva 13 azioni e 10.000 € — i numeri di UN giorno. Il CEO ha chiuso
#   GOOGL e WDC e dichiarato ~50.000 €, e il check e' andato rosso su un parser corretto mentre
#   il difetto vero (la tilde che faceva sparire la liquidita') gli passava accanto. Ora si
#   confronta il parser con un CONTEGGIO INDIPENDENTE dello stesso file, e la liquidita' deve
#   essere letta qualunque forma il CEO le dia (classe v233/v429: lo stato del giorno non e'
#   una proprieta').
_sez_pos, _usd_ind, _liq_ind = False, 0, None
for _r in Path("memoria/LIBRO.md").read_text(encoding="utf-8").splitlines():
    if _r.startswith("## "):
        _sez_pos = "POSIZIONI" in _r.upper()
    if _sez_pos and re.search(r"\|\s*USD\s*\|", _r):
        _usd_ind += 1
    _ml = re.search(r"Liquidit[^:]*:\D*([\d.]+)", _r)
    if _ml and _liq_ind is None:
        _liq_ind = float(_ml.group(1).replace(".", ""))
check("v451 il parser del libro trova tutte le azioni, il BTP e la liquidita'",
      _usd_ind > 0 and len([p for p in _pos if p["valuta"] == "USD"]) == _usd_ind
      and any(p["tk"].startswith("BTP") for p in _pos)
      and _cassa is not None and _cassa == _liq_ind,
      extra=f"parser {len([p for p in _pos if p['valuta'] == 'USD'])} USD contro {_usd_ind}, cassa={_cassa} contro {_liq_ind}")
check("v451 il PMC di NVDA e' quello confermato dal CEO, non quello vecchio",
      any(p["tk"] == "NVDA" and abs(p["pmc"] - 87.1667) < 0.001 for p in _pos))

# --- le trimestrali: dichiarate DALLA FONTE, non proiettate da noi (v396)
check("v451 il calendario NON passa da FMP (le Routine non portano connettori)",
      "api.nasdaq.com/api/calendar/earnings" in _BRIEF_CODICE
      and "mcp__FMP" not in _BRIEF_CODICE and "le Routine non portano connettori" in _BRIEF)

check("v451 i giorni non letti si distinguono da 'nessuna uscita'",
      "giorni_non_letti" in _BRIEF_CODICE
      and "diverso da 'nessuna uscita'" in _BRIEF
      and "non e' 'nessuna trimestrale mai'" in _BRIEF.lower())

# ⚠ Lo stato si COSTRUISCE, non si prende da un file in /tmp: un check che dipende da cosa
#   c'e' sul disco e' verde o rosso a seconda dell'ambiente, non della proprieta' (v425, v429).
import importlib.util as _ilu2
_sp2 = _ilu2.spec_from_file_location("_bp", "scripts/brief_pagina.py")
_bp = _ilu2.module_from_spec(_sp2); _sp2.loader.exec_module(_bp)

_BASE = {
    "ora": "2026-09-12T14:00:00+00:00", "ora_utc": "2026-09-12T12:00:00+00:00",
    "modo": "mattina", "finestra_h": 16.0, "seduta_base": "2026-09-11",
    "cassa_eur": 10000.0, "secondi": 9.9,
    "tecnica": [{"tk": "MU", "barre": 252, "seduta": "2026-09-11", "px": 975.26,
                 "var_pct": -0.22, "atr": 51.84, "atr_pct": 5.32, "peso": 23.2,
                 "sma20": 964.0, "d20_atr": 0.2, "sma50": 930.0, "d50_atr": 0.9,
                 "sma200": 620.0, "d200_atr": 6.8, "supporto20": 887.61, "resistenza20": 1042.40,
                 "supp_atr": 1.7, "res_atr": 1.3, "dmax52_pct": -22.3,
                 "escursione_pct": None, "escursione_atr": None, "var_atr": 0.04}],
    "news": {"per_titolo": [], "macro": [], "macro_scartate": 0, "titoli_non_letti": [],
             "titoli_muti": [], "macro_non_lette": [], "macro_mute": []},
    "macro_fred": {"stato": "CHIAVE ASSENTE", "serie": []},
}

_vuoto = dict(_BASE); _vuoto["trimestrali"] = {"attesi": [], "giorni_non_letti": [], "finestra": 21}
_html = _bp.genera(_vuoto)
check("v451 senza trimestrali la pagina DICHIARA il buco invece di far sparire il blocco",
      "Trimestrali in arrivo" in _html and "Nessuna trimestrale dichiarata dalla fonte" in _html)

_pieno = dict(_BASE)
_pieno["trimestrali"] = {"finestra": 21, "giorni_non_letti": [],
                         "attesi": [{"tk": "MU", "data": "2026-09-30", "quando": "time-after-hours",
                                     "eps_atteso": "$31.17", "trimestre": "Aug/2026", "giorni": 18}]}
_html2 = _bp.genera(_pieno)
check("v451 con una trimestrale la pagina la pubblica con data, orario e consenso",
      "2026-09-30" in _html2 and "dopo la campana" in _html2
      # v500 — RIAGGANCIATO: pretendeva "31.17", cioe' il punto inglese che la v442 ha tolto dall'uscita; il JSON
      #   di prima (senza il campo `orario`) si traduce lo stesso, con la funzione di brief.py
      and "31,17" in _html2 and "31.17" not in _html2 and "fra 18g" in _html2)

check("v451 senza chiave FRED la pagina dichiara il buco, non lo tace",
      "Serie macro assenti" in _html and "e' il dato che manca".replace("e'", "\u00e8") in _html
      or "il dato che manca" in _html)

_PAGINA = Path("scripts/brief_pagina.py").read_text(encoding="utf-8")
check("v451 la pagina non ricalcola e non va in rete: rende gli stessi numeri del testo",
      "atr_wilder" not in _PAGINA and "urllib" not in _PAGINA and "requests" not in _PAGINA)

# ⚠⚠ IL REPO E' PUBBLICO (verificato il 12/09/2026: visibility "public"). Una chiave API
#    committata qui dentro e' una chiave pubblicata. La chiave FRED vive nel prompt delle
#    Routine, che e' privato dell'account, e arriva allo script come variabile d'ambiente.
_CHIAVI_VIETATE = [p for p in Path("config").glob("*key*") if p.is_file()]
check("v451 nessun file di chiavi in config/ (il repo e' pubblico)",
      not _CHIAVI_VIETATE, extra=", ".join(str(p) for p in _CHIAVI_VIETATE))
check("v451 .gitignore blocca comunque config/fred_key.txt",
      "config/fred_key.txt" in Path(".gitignore").read_text(encoding="utf-8"))
# Una chiave FRED e' 32 caratteri esadecimali minuscoli: si cerca la FORMA, non un valore.
import re as _re
_SOSPETTI = []
for _p in list(Path("scripts").glob("*.py")) + list(Path("scripts").glob("*.mjs")) + \
          [Path("CLAUDE.md"), Path("index.html")]:
    if not _p.exists():
        continue
    for _m in _re.finditer(r"(?<![0-9a-f])[0-9a-f]{32}(?![0-9a-f])", _p.read_text(encoding="utf-8")):
        _SOSPETTI.append(f"{_p}:{_m.group()[:6]}...")
check("v451 nessuna stringa con la forma di una chiave API nei sorgenti",
      not _SOSPETTI, extra=" · ".join(_SOSPETTI[:4]))

# ═══ v454 — IL PARSER LEGGE SOLO LA SEZIONE CHE DICHIARA DI LEGGERE ════════════════════
# Trovato il 14/09/2026 misurando il libro: leggi_libro() scorreva il FILE INTERO e raccoglieva
# anche la tabella delle correlazioni (sezione 4), dove "| MU | 0,40 | 0,71 | WDC |" diventava
# quantita' 0,40, PMC 0,71, valuta WDC. 26 righe invece di 14. Nessun effetto sull'uscita solo
# perche' il filtro valuta=="USD" le scartava PER COINCIDENZA — nessuna correlazione si chiama
# "USD". Il gate v451 verificava la PROVENIENZA (le posizioni vengono da LIBRO.md) e non
# l'ESTRAZIONE (quale tabella). Lo stato si COSTRUISCE: si scrive un LIBRO.md finto con una
# tabella estranea della stessa forma, cosi' il check non dipende da cosa contiene il file vero.
import tempfile as _tf, shutil as _sh, importlib as _il
_FINTO = """# LIBRO finto per il gate

## 1. POSIZIONI — confermate

| Ticker | Quantita | PMC | Valuta | Note |
|---|---|---|---|---|
| AAA | 10 | 5,00 | USD | |
| BBB | 20 | 7,50 | USD | |

**Liquidita: 1.000 €**

## 1bis. SORVEGLIATI

| Ticker | Nota |
|---|---|
| ZZZ | candidato |

## 4. Correlazione media e massima per posizione

| Ticker | media | massima | con | a | b | c |
|---|---|---|---|---|---|---|
| AAA | 0,40 | 0,71 | BBB | 2,87 | 2,51 | 4,06 |
| BBB | 0,38 | 0,71 | AAA | 2,44 | 2,01 | 3,08 |
"""
def _leggi_finto():
    import brief as _b
    _d = _tf.mkdtemp()
    import os as _os
    _os.makedirs(_os.path.join(_d, "memoria"), exist_ok=True)
    open(_os.path.join(_d, "memoria", "LIBRO.md"), "w", encoding="utf-8").write(_FINTO)
    _old = _b.RADICE
    try:
        _b.RADICE = _d
        return _b.leggi_libro()
    finally:
        _b.RADICE = _old
        _sh.rmtree(_d, ignore_errors=True)

_POS_F, _CASSA_F, _SORV_F = _leggi_finto()
check("v454 il parser NON raccoglie la tabella delle correlazioni fra le posizioni",
      len(_POS_F) == 2 and {p["tk"] for p in _POS_F} == {"AAA", "BBB"},
      extra=f"{len(_POS_F)} righe: {[p['tk'] for p in _POS_F]}")
# ⚠ La coincidenza da cui il difetto era coperto: nessuna correlazione si chiama "USD". Se un
#   domani ne nascesse una, il filtro valuta cadrebbe. Qui si verifica che le righe estranee non
#   arrivino proprio, non che il filtro le scarti.
check("v454 nessuna riga con valuta che e' un ticker (era la forma del difetto)",
      all(p["valuta"] in ("USD", "EUR") for p in _POS_F),
      extra=str([(p["tk"], p["valuta"]) for p in _POS_F]))
check("v454 i sorvegliati si leggono, e la riga separatore |---| non e' un ticker",
      [s["tk"] for s in _SORV_F] == ["ZZZ"], extra=str([s["tk"] for s in _SORV_F]))
check("v454 la liquidita' continua a leggersi", _CASSA_F == 1000.0, extra=str(_CASSA_F))

# I SORVEGLIATI non devono toccare NESSUN aggregato del libro: il peso si calcola sul solo
# elenco delle posizioni. Un titolo non posseduto che diluisse i pesi sarebbe la classe v439
# (una seconda copia del libro che invecchia da sola), qui in forma peggiore.
_CORPO_MAIN = _BRIEF_CODICE[_BRIEF_CODICE.index("azioni = [p for p in pos"):]
_CORPO_MAIN = _CORPO_MAIN[:_CORPO_MAIN.index("ora_utc = datetime")]
check("v454 il peso e il patrimonio si calcolano SOLO sulle posizioni, mai sui sorvegliati",
      'tot = sum((idx[p["tk"]].get("px") or 0) * p["qta"] for p in azioni)' in _CORPO_MAIN
      and 'for p in azioni:' in _CORPO_MAIN
      and 'for s in sorv:' in _CORPO_MAIN
      and '"peso"' not in _CORPO_MAIN.split("for s in sorv:")[1])
check("v454 i sorvegliati entrano nella tecnica (altrimenti il monitoraggio non esiste)",
      'tickers = [p["tk"] for p in azioni] + [s["tk"] for s in sorv]' in _BRIEF_CODICE)
# E la riga deve DICHIARARE che non sono posizioni: «sorvegliato» e «posseduto» si leggono
# uguali in una tabella di livelli, ed e' la classe v406.
check("v454 il blocco dei sorvegliati dichiara che non sono posizioni",
      "NON in posizione" in _BRIEF and "zero peso" in _BRIEF)

# ═══ v455 — LA PAGINA DEVE SEPARARE I SORVEGLIATI COME LI SEPARA IL TESTO ═══════════════
# La v454 ha diviso posizioni e sorvegliati nel TESTO del brief e ha lasciato indietro la
# PAGINA: `brief_pagina.py` li ordinava per peso (None -> 0) dentro la stessa griglia, cioe'
# in fondo alle posizioni, indistinguibili da una posizione il cui peso non e' stato
# calcolato. Due rese della stessa domanda che divergono (v161, v207, v443), e qui quella
# sbagliata AFFERMA un possesso che non esiste.
# ⚠ Lo stato si COSTRUISCE: oggi i sorvegliati nel libro sono due, domani potrebbero essere
#   zero e il gate sarebbe verde per assenza del fenomeno (v425, v429, v431, v435).
_spp = _ilu.spec_from_file_location("_bp", "scripts/brief_pagina.py")
_bp = _ilu.module_from_spec(_spp); _spp.loader.exec_module(_bp)

def _riga_finta(tk, peso, sorv=False):
    r = {"tk": tk, "px": 100.0, "var_pct": 0.5, "var_atr": 0.2, "escursione_pct": 1.0,
         "escursione_atr": 0.3, "supporto20": 90.0, "resistenza20": 110.0,
         "sma20": 99.0, "sma50": 98.0, "sma200": 95.0, "seduta": "2026-09-14",
         "atr_pct": 2.5, "peso": peso}
    if sorv:
        r["sorvegliato"] = True; r["peso"] = None
    return r

_DATI_F = {"ora": "2026-09-14T15:45:00", "ora_utc": "2026-09-14T13:45:00", "modo": "pomeriggio",
           "finestra_h": 8.0, "seduta_base": "2026-09-14", "cassa_eur": 10000.0, "secondi": 12.0,
           "tecnica": [_riga_finta("AAA", 60.0), _riga_finta("BBB", 40.0),
                       _riga_finta("ZZZ", None, sorv=True)],
           "news": {"per_titolo": [], "macro": [], "titoli_muti": [], "titoli_non_letti": [],
                    "macro_non_lette": [], "macro_scartate": 0},
           "macro_fred": {"stato": "ok", "eta_ore": 1.0, "serie": []},
           "trimestrali": {"attesi": [], "giorni_non_letti": [], "finestra": 21}}
# ⚠ Nessun try/except intorno a `genera`: un'eccezione inghiottita rende il gate verde per
#   assenza del fenomeno invece che per assenza del difetto, ed e' la trappola pagata quattro
#   volte in questo progetto. Se la resa esplode, la suite deve morire rumorosamente.
_HTML_F = _bp.genera(_DATI_F)

_i_pos = _HTML_F.find("Dove sta ogni posizione")
_i_sorv = _HTML_F.find("Sorvegliati")
check("v455 la pagina rende un blocco SORVEGLIATI separato da quello delle posizioni",
      _i_pos > 0 and _i_sorv > _i_pos, extra=f"pos={_i_pos} sorv={_i_sorv}")
_griglia_pos = _HTML_F[_i_pos:_i_sorv] if _i_sorv > _i_pos > 0 else _HTML_F
check("v455 il sorvegliato NON compare fra le posizioni",
      ">ZZZ<" not in _griglia_pos and ">AAA<" in _griglia_pos,
      extra=f"ZZZ tra le posizioni: {_griglia_pos.count('>ZZZ<')}")
check("v455 il sorvegliato compare nel proprio blocco",
      _i_sorv > 0 and ">ZZZ<" in _HTML_F[_i_sorv:])
# Comparire separati non basta: la pagina deve DIRE cosa sono (v406 — «non ho il dato» e
# «ce l'ho e non te lo passo» si leggono uguali, e qui si legge «posizione senza peso»).
check("v455 il blocco dichiara che non sono posizioni e non hanno peso",
      "non in posizione" in _HTML_F.lower() and "zero peso" in _HTML_F.lower())
# Un sorvegliato che si muove resta nell'elenco dei mossi — e' il motivo per cui e' sorvegliato
# — ma li' dev'essere marcato, altrimenti si legge come una posizione che si e' mossa.
_DATI_M = dict(_DATI_F)
_DATI_M["tecnica"] = [_riga_finta("AAA", 100.0), dict(_riga_finta("ZZZ", None, sorv=True),
                                                      var_atr=3.0, escursione_atr=3.2)]
_HTML_M = _bp.genera(_DATI_M)
_i_m = _HTML_M.find(">ZZZ<")
check("v455 un sorvegliato fra i mossi e' marcato come tale",
      _i_m > 0 and "sorvegliato, non in posizione" in _HTML_M[_i_m:_i_m + 400],
      extra=_HTML_M[_i_m:_i_m + 160].replace(chr(10), " "))
# Senza sorvegliati il blocco NON deve comparire: una sezione vuota si legge come un dato
# mancante, ed e' il ramo che il libro percorre ogni volta che il CEO non ne segue nessuno.
_DATI_V = dict(_DATI_F); _DATI_V["tecnica"] = [_riga_finta("AAA", 100.0)]
check("v455 senza sorvegliati il blocco non compare affatto",
      "Sorvegliati" not in _bp.genera(_DATI_V))

# ============================ v459 — LA SEDUTA DELLA QUOTA ============================
# Variazione ed escursione vengono dalla QUOTA; la data stampata veniva dall'ultima barra
# STORICA, che a seduta in corso e' quella di ieri: "seduta del 01/10" su un -10,8% del 02/10.
# Classe v431 (l'etichetta da una fonte, il valore da un'altra). Lo stato si COSTRUISCE: barre
# che finiscono ieri, quota che dichiara oggi — a qualunque ora giri la suite.
_orig_b, _orig_q = _bf.barre, _bf.quota
try:
    _bf.barre = lambda tk: [{"t": f"2026-09-{g:02d}", "o": 100, "h": 101, "l": 99, "c": 100}
                            for g in range(1, 31)] + [{"t": "2026-10-01", "o": 100, "h": 101, "l": 99, "c": 100}]
    _bf.quota = lambda tk: {"p": 90.0, "cp": -10.0, "h": 101.0, "l": 89.0, "td": "2026-10-02", "ms": "open"}
    _tq = _bf.tecnica("ZZZ")
finally:
    _bf.barre, _bf.quota = _orig_b, _orig_q
check("v459 la tecnica porta la seduta dichiarata dalla QUOTA, distinta dall'ultima barra",
      _tq.get("seduta_quota") == "2026-10-02" and _tq.get("seduta") == "2026-10-01",
      extra=str({k: _tq.get(k) for k in ("seduta", "seduta_quota")}))
check("v459 la riga dei mossi stampa la seduta della quota, non quella della barra",
      "seduta del {r.get('seduta_quota') or r.get('seduta'" in _BRIEF_CODICE)


# ============================ v460 — I NUMERI DELL'ANALISI GIORNALIERA ============================
# Lo strumento dice al CEO quanto rischio porta ogni nome: invarianti che una formula sbagliata
# non soddisfa per caso (v326), su dati COSTRUITI, perche' il fenomeno ci sia (v425).
import numeri_libro as NL
_rg = np.random.default_rng(11)
_f = _rg.normal(0, 0.02, 300)
_R = np.column_stack([_f * b + _rg.normal(0, 0.01, 300) for b in (1.8, 1.0, 0.4)])
_w = np.array([0.5, 0.3, 0.2])
_m = NL.misure_rischio(_R, _w)
check("v460 il contributo al rischio somma a 1 (Euler)", abs(sum(_m["mcr"]) - 1) < 1e-9, str(_m["mcr"]))
check("v460 la volatilita' coincide con sqrt(w'Sw) annualizzata",
      abs(_m["vol_ann"] - math.sqrt(_w @ np.cov(_R, rowvar=False) @ _w * 252)) < 1e-12)
_rho = np.corrcoef(_R, rowvar=False)[np.triu_indices(3, 1)].mean()
check("v460 le scommesse effettive usano l'Herfindahl dei pesi VERI, non 1/k (v430)",
      abs(_m["scommesse_eff"] - 1 / ((1 - _rho) * (_w ** 2).sum() + _rho)) < 1e-9
      and abs(_m["scommesse_eff"] - 1 / (1 / 3 + 2 / 3 * _rho)) > 1e-3, f"{_m['scommesse_eff']}")
check("v460 l'ES al 95% non e' minore del VaR al 95%", _m["es95"] >= _m["var95"] > 0)
check("v460 il nome piu' sensibile al fattore porta piu' rischio del suo peso", _m["mcr"][0] > _w[0])
_pnl, _ret = NL.attribuzione({"A": 10, "B": 5}, {"A": 100.0, "B": None}, {"A": 110.0, "B": 50.0})
check("v460 un titolo senza prezzo iniziale e' un buco, non uno zero (v205)",
      _pnl["B"] is None and _pnl["A"] == 100.0 and abs(_ret - 0.10) < 1e-12, str((_pnl, _ret)))
_src_nl = Path(__file__).with_name("numeri_libro.py").read_text()
check("v460 le posizioni vengono da LIBRO.md, mai dalla pipeline (v439)",
      "leggi_libro()" in _src_nl and "data.json" not in _corpo_di(_src_nl, "calcola"))
check("v460 chi e' fuori dalla matrice si NOMINA nella sintesi (v406)",
      "esclusi_matrice" in _corpo_di(_src_nl, "sintesi") and "fuori matrice" in _src_nl)

# ============================ v461 — PRE-MARKET ============================
_rig = {"A": {"px": 100.0, "esteso_px": 103.0, "atr": 2.0, "resistenza20": 102.0, "supporto20": 90.0, "esteso_fase": "Pre-market"},
        "B": {"px": 50.0, "esteso_px": None, "atr": 1.0, "resistenza20": 55.0, "supporto20": 45.0},
        "C": {"px": 20.0, "esteso_px": 19.0, "atr": 0.5, "resistenza20": 25.0, "supporto20": 19.5}}
_o, _p, _r = NL.movimento_esteso(_rig, {"A": 10, "B": 4})
_d = {x["tk"]: x for x in _o}
check("v461 il P&L esteso usa solo le posizioni e il prezzo esteso", abs(_p - 30.0) < 1e-9 and "pnl" not in _d["C"], str((_p, _d["C"])))
check("v461 la base del rendimento esclude chi non e' quotato fuori sessione (buco, non zero)",
      _d["B"]["esteso"] is None and abs(_r - 30.0 / 1000.0) < 1e-12, str((_d["B"], _r)))
check("v461 un prezzo esteso oltre il livello lo dichiara, nei due versi",
      _d["A"]["oltre"] == "SOPRA la resistenza" and _d["C"]["oltre"] == "SOTTO il supporto" and abs(_d["A"]["res_atr"] + 0.5) < 1e-9)

# ============================ v462 — LE SCHEDE DEL PROGETTO ============================
# Lo stato si COSTRUISCE: i dati del giorno possono non contenere una perdita, un canale sotto
# il rumore o un nome mancante, e il check sarebbe verde per assenza del fenomeno (v425, v429).
import schede_progetto as SP
_riga_perdita = SP.riga_revisioni({"eps_ora": -4.33, "eps_90g_fa": -3.37})
check("v462 su una perdita la revisione si legge dalla DIFFERENZA, non dal rapporto (v400)",
      "AMPLIATA" in _riga_perdita and "28" not in _riga_perdita and "salita" not in _riga_perdita, _riga_perdita)
_riga_utile = SP.riga_revisioni({"eps_ora": 12.0, "eps_90g_fa": 10.0})
check("v462 su un utile la revisione porta verso e percentuale", "in salita del 20,0%" in _riga_utile, _riga_utile)
_f = SP.finestra({"beta": 1.42, "r2": 0.02, "r2_soglia": 0.065, "campione": 60})
check("v462 un canale sotto il rumore non pubblica il beta (v316, v415)",
      "non misurabile" in _f and "1,42" not in _f, _f)
_rc = SP.riga_cassa({"combustione": {"fcf_ttm": -13655000000.0, "cashflow_al": "2026-06-30", "mesi_capex": 3.2,
                                     "cassa": 5524000000.0, "debito": 51608000000.0},
                     "credito": {"copertura": -0.03, "oneri_ttm": 1874199000.0}})
check("v462 la cassa esce solo in rapporti, mai in importi (v404, v447)",
      "3,2 mesi" in _rc and "2026-06-30" in _rc and not any(x in _rc for x in ("5524", "51608", "1874", "13655", "mld")), _rc)
_dati = {"updated_at": "2026-10-06T11:36:10Z",
         "watchlist": [{"ticker": "AAA", "name": "A", "price_asof": "2026-10-05"}], "macro": {}}
_g = SP.genera(_dati, ["AAA"], ["ZZZ"])
check("v462 un nome del libro assente dalla pipeline si NOMINA, non si salta (v406)",
      "ZZZ [SORVEGLIATO] — NON E' NELLA PIPELINE" in _g and "1 nome senza dati" in _g, _g[-200:])
_src_sp = Path(__file__).with_name("schede_progetto.py").read_text()
check("v462 i nomi vengono da LIBRO.md, mai dalla pipeline (v439)",
      "brief.leggi_libro()" in _corpo_di(_src_sp, "main"))

# ============================ v464 — IL COSTO DELL'ATTESA ============================
# Lo stato si COSTRUISCE (v425): un calendario con due date per lo stesso nome, un nome senza
# data, un sorvegliato che non deve entrare fra le scadenze del libro.
_cal = {"finestra": 45, "giorni_non_letti": ["2026-10-20"],
        "attesi": [{"tk": "AAA", "data": "2026-10-27", "giorni": 21}, {"tk": "AAA", "data": "2026-11-30", "giorni": 55},
                   {"tk": "BBB", "data": "2026-10-15", "giorni": 9}, {"tk": "ZZZ", "data": "2026-10-08", "giorni": 2}]}
_a = NL.costo_attesa(100000.0, 0.504, 0.05, 0.07, _cal, ["AAA", "BBB", "CCC"])
check("v464 il costo di una seduta e' il patrimonio per la volatilita' su radice di 252",
      abs(_a["seduta_1s"] - 100000 * 0.504 / math.sqrt(252)) < 1e-6, str(_a["seduta_1s"]))
check("v464 la settimana e' la seduta per radice di 5, e la convenzione si dichiara",
      abs(_a["settimana_1s"] - _a["seduta_1s"] * math.sqrt(5)) < 1e-6
      and "radice di 5" in " ".join(NL.righe_attesa(_a)))
check("v464 VaR ed ES in dollari, e l'ES non e' minore del VaR",
      abs(_a["var_usd"] - 5000) < 1e-6 and abs(_a["es_usd"] - 7000) < 1e-6 and _a["es_usd"] >= _a["var_usd"])
check("v464 la scadenza e' la PRIMA trimestrale del nome, ordinata per data, solo per il libro",
      [(s["tk"], s["data"]) for s in _a["scadenze"]] == [("BBB", "2026-10-15"), ("AAA", "2026-10-27")]
      and _a["prima"]["tk"] == "BBB", str(_a["scadenze"]))
_ra = "\n".join(NL.righe_attesa(_a))
check("v464 un nome senza data si NOMINA e non si legge come 'nessuna uscita' (v406)",
      _a["senza_data"] == ["CCC"] and "CCC" in _ra and "non 'nessuna uscita'" in _ra, _ra)
check("v464 i giorni del calendario non letti si dichiarano", "NON letti" in _ra, _ra)
_a0 = NL.costo_attesa(1.0, 0.1, 0.01, 0.02, {"finestra": 45, "attesi": []}, ["AAA"])
check("v464 senza scadenze lo dice invece di tacere", "nessuna trimestrale dichiarata" in "\n".join(NL.righe_attesa(_a0)))
check("v464 il costo dell'attesa entra nella sintesi giornaliera (collegamento, v399)",
      "costo_attesa(" in _corpo_di(_src_nl, "calcola") and "righe_attesa(" in _corpo_di(_src_nl, "sintesi"))

# ============================ v465 — SPREAD CCC NEL BRIEF ============================
import tempfile as _tf, json as _js, os as _os
import brief
_tmp = _tf.mkdtemp()
_os.makedirs(_os.path.join(_tmp, "data"))
_js.dump({"updated_at": "2026-10-06T10:00:00Z", "macro": {"credit_ccc": {
    "valore": 12.11, "data": "2026-10-05", "min_60": 9.69, "salita_60_pp": 2.42, "mese_fa": 10.55}}},
    open(_os.path.join(_tmp, "data", "data.json"), "w"))
_rad = brief.RADICE
brief.RADICE = _tmp
try:
    _mc = brief.macro_dalla_pipeline()
finally:
    brief.RADICE = _rad
_rcc = [s for s in _mc["serie"] if s["nome"].startswith("Spread CCC")]
check("v465 il brief porta lo spread CCC con la sua data e la salita dal minimo",
      # v500 — RIAGGANCIATO: pretendeva "+2.42 pp" col punto inglese; la nota ora e' nella convenzione dell'uscita
      len(_rcc) == 1 and _rcc[0]["data"] == "2026-10-05" and "+2,42 pp" in (_rcc[0]["nota"] or ""),
      str(_rcc))

# ============================ v467 — IL CREDITO ARRIVA AL LIBRO? ============================
# Lo stato si COSTRUISCE (v425, v429): domani il libro puo' non avere nessun nome che brucia cassa.
_tit = [{"tk": "AAA", "peso": 0.5, "pnl_21": 100.0, "valore": 1100.0},     # si autofinanzia, +10%
        {"tk": "BBB", "peso": 0.3, "pnl_21": -100.0, "valore": 900.0},     # brucia cassa, -10%
        {"tk": "CCC", "peso": 0.1, "pnl_21": 0.0, "valore": 300.0},        # brucia cassa, 0%
        {"tk": "DDD", "peso": 0.1, "pnl_21": 50.0, "valore": 300.0}]       # flusso ignoto
_tec = [{"tk": "AAA", "d50_atr": 1.0}, {"tk": "BBB", "d50_atr": -0.5}, {"tk": "CCC", "d50_atr": 0.4},
        {"tk": "DDD", "d50_atr": -2.0}]
_fcf = {"AAA": 5.0, "BBB": -1.0, "CCC": -1.0, "DDD": None}
_c = NL.dipendenti_credito(_tit, _tec, _fcf, {"salita_60_pp": 2.0})
check("v467 il gruppo e' chi ha flusso di cassa NEGATIVO, letto dal segno (v404)",
      [d["tk"] for d in _c["dipendenti"]] == ["BBB", "CCC"] and abs(_c["peso_dipendenti"] - 0.4) < 1e-9, str(_c["dipendenti"]))
check("v467 un nome senza flusso di cassa NON finisce fra gli autofinanziati: si nomina (v406)",
      _c["ignoti"] == ["DDD"] and "DDD" in "\n".join(NL.righe_credito(_c)), str(_c["ignoti"]))
check("v467 rendimento del gruppo = P&L su valore INIZIALE (-100 su 1000 e 0 su 300 = -7,69%)",
      abs(_c["ret21_dipendenti"] - (-100 / 1300)) < 1e-9 and abs(_c["ret21_autofinanziati"] - 100 / 1000) < 1e-9,
      str((_c["ret21_dipendenti"], _c["ret21_autofinanziati"])))
check("v467 la quota sotto la media 50 e' sul PESO del gruppo, non sul numero di nomi (0,3/0,4)",
      abs(_c["quota_sotto_50"] - 0.75) < 1e-9, str(_c["quota_sotto_50"]))
check("v467 tre condizioni vere -> conferma ACCESA, e dichiara di non essere un secondo segnale (B3)",
      _c["arrivato_al_libro"] and "ACCESA" in "\n".join(NL.righe_credito(_c))
      and "non un secondo segnale" in "\n".join(NL.righe_credito(_c)))
_c2 = NL.dipendenti_credito(_tit, _tec, _fcf, {"salita_60_pp": 1.0})
check("v467 con il CCC sotto la soglia del semaforo la conferma e' spenta (la soglia e' la STESSA, 1,5)",
      not _c2["arrivato_al_libro"] and _c2["misurabile"] and NL.SOGLIA_CCC_PP == 1.5)
_c3 = NL.dipendenti_credito(_tit, _tec, _fcf, None)
check("v467 senza CCC la conferma e' NON MISURABILE, non 'spenta' (un buco non e' uno zero)",
      not _c3["misurabile"] and "NON MISURABILE" in "\n".join(NL.righe_credito(_c3)))
_c4 = NL.dipendenti_credito(_tit, _tec, {"AAA": 1.0, "BBB": 1.0, "CCC": 1.0, "DDD": 1.0}, {"salita_60_pp": 2.0})
check("v467 senza nomi che bruciano cassa lo dice invece di tacere",
      _c4["dipendenti"] == [] and "nessuna posizione" in "\n".join(NL.righe_credito(_c4)))
check("v467 il blocco entra nella sintesi giornaliera (collegamento, v399)",
      "dipendenti_credito(" in _corpo_di(_src_nl, "calcola") and "credito_dalla_pipeline(" in _corpo_di(_src_nl, "calcola")
      and "righe_credito(" in _corpo_di(_src_nl, "sintesi"))
_tmp2 = _tf.mkdtemp(); _os.makedirs(_os.path.join(_tmp2, "data"))
_js.dump({"portfolio": [], "watchlist": [{"ticker": "BBB", "combustione": {"fcf_ttm": -3.0}}],
          "macro": {"credit_ccc": {"salita_60_pp": 2.42}}}, open(_os.path.join(_tmp2, "data", "data.json"), "w"))
brief.RADICE = _tmp2
try:
    _f, _cc = NL.credito_dalla_pipeline(["BBB", "ZZZ"])
finally:
    brief.RADICE = _rad
check("v467 la lettura dalla pipeline: segno del flusso e CCC dalle chiavi VERE (v196, v416)",
      _f == {"BBB": -3.0, "ZZZ": None} and _cc == {"salita_60_pp": 2.42}, str((_f, _cc)))

# ============================ v468 — ROTAZIONE SU PREZZI DI OGGI ============================
import rotazione as ROT
check("v468 settore IN TENDENZA solo con prezzo sopra la 200 E media 50 in salita",
      ROT.stato_settore(110, 100, 1.0) == "IN TENDENZA" and ROT.stato_settore(110, 100, -1.0) == "MISTO"
      and ROT.stato_settore(90, 100, -1.0) == "IN RIBASSO" and ROT.stato_settore(None, 100, 1.0) == "NON MISURABILE")
_st = lambda d50, corr, px=110, s200=100, p=1.0: ROT.stato_titolo(px, s200, p, d50, corr)
check("v468 stato del titolo: ogni ramo raggiungibile (v234)",
      _st(0.5, 0.1) == "CANDIDATO" and _st(3.5, 0.1) == "ESTESO" and _st(2.5, 0.1) == "TIRATO"
      and _st(-1.5, 0.1) == "DEBOLE" and _st(0.5, 0.1, p=-0.5) == "DEBOLE"
      and _st(0.5, 0.1, px=90) == "SOTTO LA 200" and _st(0.5, 0.7) == "LEGATO AL LIBRO"
      and _st(None, 0.1) == "NON MISURABILE" and _st(0.5, None).startswith("CANDIDATO (correlazione non"))
check("v468 un nome molto correlato al libro NON e' candidato: non aggiunge una scommessa (v410)",
      _st(0.5, ROT.SOGLIA_CORR) == "LEGATO AL LIBRO" and _st(0.5, ROT.SOGLIA_CORR - 0.01) == "CANDIDATO")
# correlazione allineata per DATA, mai per posizione (v207): stesse serie, una con un buco.
import random as _rnd
_r = _rnd.Random(7)
_date = [f"2026-{m:02d}-{g:02d}" for m in range(1, 7) for g in range(1, 21)]
_a = {t: _r.gauss(0, 0.01) for t in _date}
_b = dict(_a); del _b[_date[100]]   # dentro la finestra delle ultime 60 date: fuori non discrimina
check("v468 correlazione per DATA: un buco in una serie non sfasa le altre (identiche -> 1)",
      abs(ROT.correlazione(_a, _b) - 1) < 1e-9, str(ROT.correlazione(_a, _b)))
check("v468 sotto 30 date comuni la correlazione e' un buco, non un numero",
      ROT.correlazione({t: _a[t] for t in _date[:20]}, _a) is None)
_bp = {"AAA": [{"t": "d1", "c": 100}, {"t": "d2", "c": 110}, {"t": "d3", "c": 121}],
       "BBB": [{"t": "d1", "c": 50}, {"t": "d3", "c": 50}]}
_sl = ROT.serie_libro(_bp, {"AAA": 1, "BBB": 2})
check("v468 serie del libro: un titolo senza la data esce da quella data, non vale zero (v205)",
      abs(_sl["d2"] - math.log(1.1)) < 1e-9, str(_sl))
check("v468 senza la composizione degli ETF lo dice, non tace (v406)",
      "NON DISPONIBILE" in "\n".join(ROT.righe({"universo_assente": True})))
check("v468 i prezzi si scrivono con la virgola decimale (v442)", ROT.prezzo(1045.56) == "1.045,56")
_src_rot = Path(__file__).with_name("rotazione.py").read_text()
check("v468 l'universo viene dalla composizione dichiarata (macro.tilt), non da un elenco a mano (C10)",
      "tilt" in _corpo_di(_src_rot, "raccogli") and "prime" in _corpo_di(_src_rot, "raccogli"))
check("v468 le posizioni vengono da LIBRO.md (v439)", "leggi_libro()" in _corpo_di(_src_rot, "raccogli"))
_fa = (Path(__file__).resolve().parent.parent / "memoria" / "FORMATO_ANALISI.md").read_text()
check("v468 la rotazione e' nel formato dell'analisi giornaliera (collegamento, v399)",
      "rotazione.py" in _fa)

# ============================ v469 — CANDIDATI CON TECNICA, VOLUMI E NOTIZIE ============================
_up = [{"t": f"d{i:03d}", "c": 100 + i, "v": 1000} for i in range(150)]
check("v469 RSI: serie che sale sempre vale 100 (perdita media zero, v316)", ROT.rsi_wilder(_up) == 100.0)
check("v469 RSI sotto 100 barre e' un buco, non un numero (v436)", ROT.rsi_wilder(_up[:99]) is None)
_alt = [{"t": f"d{i:03d}", "c": 100 + (1 if i % 2 else -1), "v": 1000} for i in range(150)]
check("v469 RSI: rialzi e ribassi uguali stanno a 50", abs(ROT.rsi_wilder(_alt) - 50) < 2, str(ROT.rsi_wilder(_alt)))
_vb = [{"t": f"d{i:03d}", "c": 100, "v": 1000} for i in range(100)]
_vb[-1] = {"t": "d099", "c": 100, "v": 3000}
_vo = ROT.volumi(_vb)
check("v469 volume dell'ultima seduta contro la media delle 20 PRECEDENTI (3000/1000 = 3)",
      abs(_vo["vol_ultima_rel"] - 3.0) < 1e-9 and _vo["vol_seduta"] == "d099", str(_vo))
_vb2 = list(_vb); _vb2[-5] = {"t": "d095", "c": 100, "v": None}
check("v469 una seduta senza volume rende il dato non misurabile, non zero (v205)",
      ROT.volumi(_vb2)["vol_ultima_rel"] is None)
_ocand = {"universo_assente": False, "settori": [{"etf": "XXX", "nome": "Prova", "stato": "IN TENDENZA",
          "m1": 1.0, "m3": 5.0, "d50_atr": 1.0, "d200_atr": 2.0, "corr_libro": 0.1, "titoli": [
          {"tk": "AAA", "stato": "CANDIDATO", "nel_libro": False, "px": 10.0, "m1": 1, "m3": 2, "dmax52": -3,
           "rsi": 55, "atr_pct": 2, "sma20": 9.9, "d20_atr": 0.2, "sma50": 9.5, "d50_atr": 1.0, "pend50": 2,
           "sma200": 9, "d200_atr": 2, "supp": 9.5, "supp_atr": 1, "res": 11, "res_atr": 2,
           "vol_ultima_rel": 1.2, "vol_20_su_60": 1.1, "vol_seduta": "2026-10-06", "corr_libro": 0.1},
          {"tk": "BBB", "stato": "ESTESO", "nel_libro": False},
          {"tk": "CCC", "stato": "CANDIDATO", "nel_libro": True}]}]}
# CCC ha i campi completi: se il filtro sul libro cadesse, deve comparire, non far esplodere la resa
_ocand["settori"][0]["titoli"][2] = {**_ocand["settori"][0]["titoli"][0], "tk": "CCC", "nel_libro": True}
_rc = "\n".join(ROT.righe_candidati(_ocand, {"AAA": {"stato": "HTTP 429", "voci": []}}))
check("v469 si elencano SOLO i candidati fuori dal libro, e il settore dichiara quanti su quanti",
      "AAA (" in _rc and "BBB" not in _rc and "CCC (" not in _rc and "candidati 1 su 3" in _rc, _rc)
check("v469 feed non letto e nessuna notizia si leggono DIVERSI (v389)",
      "NON letto" in _rc and "nessuna voce" in "\n".join(ROT.righe_candidati(_ocand, {"AAA": {"stato": "ok", "voci": []}})))
check("v469 la vista dei candidati e' quella di default (collegamento, v399)",
      "righe_candidati(o, notizie_candidati(o))" in _src_rot)


# ============================ v470 — ASTE DEL TESORO USA ============================
# Il 07/10/2026 l'analisi ha scritto tre volte "asta del decennale alle 17:00" presa da un
# calendario web: era l'ora UTC, in Italia erano le 19:00. L'orario ora si legge dalla fonte
# ufficiale (TreasuryDirect, ora di New York) e si converte col FUSO. Lo stato si COSTRUISCE
# (v425, v429): una http finta, nessuna rete, nessuna dipendenza dal giorno in cui gira.
from datetime import datetime as _dt470, timezone as _tz470
_R = _bf.ROMA
_casi_fuso = {("2026-10-07T00:00:00", "19:00"),   # entrambe in ora legale: 6 ore
              ("2026-10-28T00:00:00", "18:00"),   # Roma gia' in ora solare, New York no: 5 ore
              ("2026-11-10T00:00:00", "19:00"),   # entrambe in ora solare: 6 ore
              ("2026-03-10T00:00:00", "18:00")}   # New York gia' in ora legale, Roma no: 5 ore
_esiti_fuso = {(g, (_bf.ora_da_new_york(g, "01:00 PM") or _dt470(2000, 1, 1)).strftime("%H:%M"))
               for g, _ in _casi_fuso}
check("v470 l'ora di New York si converte col FUSO: un +6 o un +5 a mano sbagliano due casi su quattro",
      _esiti_fuso == _casi_fuso, str(sorted(_esiti_fuso)))
check("v470 un'ora illeggibile resta un buco, non un orario indovinato (v199)",
      _bf.ora_da_new_york("2026-10-07T00:00:00", "") is None
      and _bf.ora_da_new_york(None, "01:00 PM") is None)

def _asta(term, orig, giorno, tipo="Note", ora="01:00 PM", mld=None, tips="No", frn="No",
          rend=None, cop=None, cusip=None, rip="No"):
    return {"securityType": tipo, "securityTerm": term, "originalSecurityTerm": orig,
            "auctionDate": giorno + "T00:00:00", "closingTimeCompetitive": ora,
            "offeringAmount": str(int(mld * 1e9)) if mld else "", "tips": tips, "floatingRate": frn,
            "highYield": rend or "", "bidToCoverRatio": cop or "", "cusip": cusip or term + giorno,
            "reopening": rip}

_ANNUNCIATE = [
    _asta("9-Year 10-Month", "10-Year", "2026-10-07", mld=39, cusip="C10", rip="Yes"),
    _asta("29-Year 10-Month", "30-Year", "2026-10-08", tipo="Bond", mld=22, cusip="C30", rip="Yes"),
    _asta("17-Week", "17-Week", "2026-10-07", tipo="Bill", ora="11:30 AM", mld=75),
    _asta("2-Year", "2-Year", "2026-10-08", mld=28, frn="Yes"),
    _asta("5-Year", "5-Year", "2026-10-09", mld=24, tips="Yes"),
    _asta("20-Year", "20-Year", "2026-10-30", tipo="Bond", mld=13),          # fuori finestra
]
_NOTE = [
    _asta("9-Year 11-Month", "10-Year", "2026-09-09", rend="4.8340", cop="2.710000"),
    _asta("10-Year", "10-Year", "2026-08-12", rend="4.2000", cop="2.500000"),
    _asta("3-Year", "3-Year", "2026-10-06", rend="4.9320", cop="2.620000"),
    _asta("3-Year", "3-Year", "2026-09-08", rend="4.4740", cop="2.720000"),
    _asta("5-Year", "5-Year", "2026-09-23", rend="5.0330", cop="2.210000"),  # NOMINALE, non TIPS
]
_BOND = [_asta("29-Year 11-Month", "30-Year", "2026-09-10", tipo="Bond", rend="5.3080", cop="2.610000")]

def _http_finta(annunciate=_ANNUNCIATE, note=_NOTE, bond=_BOND, guasto=None):
    def leggi(url, timeout=20):
        if guasto and guasto in url:
            raise RuntimeError("HTTP 503")
        if "/upcoming" in url:
            return annunciate
        return note if "type=Note" in url else bond
    return leggi

_alle13 = _dt470(2026, 10, 7, 13, 0, tzinfo=_R)
_a = _bf.aste_tesoro(adesso=_alle13, leggi=_http_finta())
_sc = [x["scadenza"] for x in _a["prossime"]]
check("v470 solo note e bond nella finestra: fuori bills, tasso variabile e aste oltre i 7 giorni",
      _sc == ["10 anni", "30 anni", "5 anni indicizzato all'inflazione"], str(_sc))
_d10 = _a["prossime"][0] if _a["prossime"] else {}
check("v470 il decennale porta l'ora italiana DICHIARATA dalla fonte: 07/10 19:00, 39 mld, riapertura",
      _d10.get("quando") == "07/10 19:00" and _d10.get("importo_mld") == 39 and _d10.get("riapertura") is True,
      str(_d10))
check("v470 la riapertura si confronta col PROPRIO titolo (termine originale) e con l'asta piu' recente",
      (_d10.get("precedente") or {}).get("data") == "09/09"
      and (_d10.get("precedente") or {}).get("rendimento") == 4.834, str(_d10.get("precedente")))
_tips = [x for x in _a["prossime"] if "indicizzato" in x["scadenza"]]
check("v470 un titolo indicizzato non si confronta con il nominale della stessa durata",
      len(_tips) == 1 and _tips[0]["precedente"] is None, str(_tips))
check("v470 gli esiti degli ultimi tre giorni escono con l'asta precedente accanto",
      [(x["data"], x["scadenza"], (x["precedente"] or {}).get("data")) for x in _a["concluse"]]
      == [("06/10", "3 anni", "08/09")], str(_a["concluse"]))

_alle20 = _dt470(2026, 10, 7, 20, 0, tzinfo=_R)
_b20 = _bf.aste_tesoro(adesso=_alle20, leggi=_http_finta())
_ch = {x["scadenza"]: x["chiusa"] for x in _b20["prossime"]}
_t20 = "\n".join(_bf.righe_aste(_b20))
check("v470 passata l'ora di chiusura l'asta non si legge piu' come un appuntamento",
      _ch.get("10 anni") is True and _ch.get("30 anni") is False and "CHIUSA" in _t20, str(_ch))
_con_esito = _NOTE + [_asta("9-Year 10-Month", "10-Year", "2026-10-07", rend="5.2500",
                            cop="2.400000", cusip="C10")]
_c = _bf.aste_tesoro(adesso=_alle20, leggi=_http_finta(note=_con_esito))
check("v470 un'asta con l'esito pubblicato sta fra gli esiti e NON anche fra le prossime",
      "10 anni" not in [x["scadenza"] for x in _c["prossime"]]
      and ("07/10", "10 anni") in [(x["data"], x["scadenza"]) for x in _c["concluse"]], str(_c))

# Le tre sorti distinte, per ciascuna delle due letture (v389)
_t_ko = "\n".join(_bf.righe_aste(_bf.aste_tesoro(adesso=_alle13, leggi=_http_finta(guasto="/upcoming"))))
_t_vuoto = "\n".join(_bf.righe_aste(_bf.aste_tesoro(adesso=_alle13, leggi=_http_finta(annunciate=[]))))
_t_esiti = "\n".join(_bf.righe_aste(_bf.aste_tesoro(adesso=_alle13, leggi=_http_finta(guasto="/auctioned"))))
check("v470 calendario NON letto e nessuna asta si leggono DIVERSI",
      "calendario NON letto" in _t_ko and "diverso da 'nessuna asta'" in _t_ko
      and "nessuna asta annunciata" in _t_vuoto and "NON letto" not in _t_vuoto, _t_ko + " || " + _t_vuoto)
check("v470 esiti non letti si dichiarano, e il calendario resta",
      "esiti NON letti" in _t_esiti and "07/10 19:00 ora italiana" in _t_esiti, _t_esiti)
check("v470 senza il blocco il brief lo dice invece di tacerlo",
      "non lette in questo run" in "\n".join(_bf.righe_aste(None)))

# Collegamento, non controllo (v399, v443): la fetch arriva nel brief e nella pagina
check("v470 il brief chiama le aste e le passa alla resa (collegamento)",
      "aste = aste_tesoro()" in _corpo_di(_BRIEF_CODICE, "main")
      and '"aste": aste' in _corpo_di(_BRIEF_CODICE, "main")
      and 'righe_aste(dati.get("aste"))' in _corpo_di(_BRIEF_CODICE, "componi"))
_dati470 = {"ora": _alle13, "ora_utc": _alle13.astimezone(_tz470.utc), "modo": "pomeriggio",
            "finestra_h": 8.0, "tecnica": [], "seduta_base": "2026-10-06", "aste": _a,
            "trimestrali": {"attesi": [], "giorni_non_letti": [], "finestra": 21},
            "news": {"per_titolo": [], "macro": [], "macro_scartate": 0, "titoli_non_letti": [],
                     "titoli_muti": [], "macro_non_lette": [], "macro_mute": []},
            "macro_fred": {"stato": "CHIAVE ASSENTE", "serie": []}}
_testo470 = _bf.componi("pomeriggio", _dati470)
check("v470 il testo del brief porta il blocco e l'ora italiana nell'intestazione",
      "07/10 19:00 ora italiana · 10 anni" in _testo470
      and _testo470.splitlines()[0].endswith("13:00 ora italiana"), _testo470[:300])

# L'ora italiana dal FUSO anche per l'intestazione: il "+2 ore" a mano era giusto solo d'estate
_main470 = _corpo_di(_BRIEF_CODICE, "main")
check("v470 nessuno scarto orario scritto a mano, e nessun 'CEST' fisso nel brief o nella pagina",
      "timedelta(hours=2)" not in _BRIEF_CODICE and "astimezone(ROMA)" in _main470
      and "CEST" not in _BRIEF_CODICE and "CEST" not in _solo_codice_py(_PAGINA))

# ⚠ un modulo proprio: il nome _bp e' stato riusato piu' sotto per un dizionario (v468)
_sp470 = _ilu.spec_from_file_location("_bp470", "scripts/brief_pagina.py")
_pagmod470 = _ilu.module_from_spec(_sp470); _sp470.loader.exec_module(_pagmod470)
_pag470 = dict(_BASE); _pag470["trimestrali"] = {"attesi": [], "giorni_non_letti": [], "finestra": 21}
_pag470["aste"] = _a
_h470 = _pagmod470.genera(_pag470)
_pag470b = dict(_pag470); _pag470b.pop("aste")
check("v470 la pagina rende le STESSE ore del testo, e dichiara il blocco mancante",
      "Aste del Tesoro USA" in _h470 and "07/10 19:00 ora italiana" in _h470
      and "10 anni (riapertura)" in _h470 and "39 mld $" in _h470
      and "Aste non lette in questo run" in _pagmod470.genera(_pag470b))


# ============================ v471 — TARGET, BETA, VOLATILITA', VOLUMI CONCLUSI ============================
# Richiesta del CEO (07/10/2026): nella sezione 7 target, movimento a un mese, volumi e beta.
# E il difetto dei volumi trovato lo stesso giorno: a borsa aperta la barra di OGGI e' in
# formazione e dava 0,03-0,3x la media su tutti i titoli. Lo stato si COSTRUISCE (v425).
from datetime import datetime as _dt471
_NY = ROT.brief.NEW_YORK
_vb471 = [{"t": f"2026-06-{(i % 28) + 1:02d}" if i < 99 else "x", "c": 100, "v": 1000} for i in range(101)]
for _i in range(101):
    _vb471[_i]["t"] = f"2026-{6 + _i // 30:02d}-{(_i % 30) + 1:02d}"
_vb471[-1] = {"t": "2026-10-07", "c": 100, "v": 50}        # la barra di oggi, appena iniziata
_vb471[-2] = {"t": "2026-10-06", "c": 100, "v": 3000}      # l'ultima seduta conclusa
_alle11 = _dt471(2026, 10, 7, 11, 0, tzinfo=_NY)
_alle17 = _dt471(2026, 10, 7, 17, 0, tzinfo=_NY)
check("v471 a borsa aperta la barra di oggi e' in formazione, dopo la campana no",
      ROT.seduta_in_corso(_vb471, _alle11) is True and ROT.seduta_in_corso(_vb471, _alle17) is False
      and ROT.seduta_in_corso(_vb471, _dt471(2026, 10, 8, 11, 0, tzinfo=_NY)) is False)
_v11 = ROT.volumi(_vb471, _alle11)
check("v471 i volumi parlano dell'ultima seduta CONCLUSA, non di quella in corso",
      _v11["vol_seduta"] == "2026-10-06" and abs(_v11["vol_ultima_rel"] - 3.0) < 1e-9, str(_v11))
_v17 = ROT.volumi(_vb471, _alle17)
check("v471 dopo la campana la seduta di oggi e' conclusa e conta",
      _v17["vol_seduta"] == "2026-10-07" and _v17["vol_ultima_rel"] < 0.1, str(_v17))

# Beta: un titolo che fa il doppio del mercato ha beta 2 e R2 1, anche con una data mancante
# (allineamento per DATA, v207); sotto 60 date comuni non e' una misura.
_rm = {f"d{i:03d}": ((i * 37) % 11 - 5) / 1000 for i in range(200)}
_rt = {k: 2 * v for k, v in _rm.items() if k != "d100"}
_b, _r2, _nb = ROT.beta_mercato(_rt, _rm)
check("v471 beta sull'S&P 500 allineato per data, col suo R2",
      _b is not None and abs(_b - 2) < 1e-9 and abs(_r2 - 1) < 1e-9 and _nb == 199, f"{_b} {_r2} {_nb}")
check("v471 sotto 60 date comuni il beta e' un buco, non un numero",
      ROT.beta_mercato({k: _rt[k] for k in list(_rt)[:40]}, _rm)[0] is None)
_alt = {f"d{i:03d}": (0.01 if i % 2 else -0.01) for i in range(250)}
check("v471 volatilita' annua = deviazione giornaliera x radice di 252",
      abs(ROT.vol_annua(_alt) - 0.01 * (250 / 249) ** 0.5 * 252 ** 0.5 * 100) < 1e-6, str(ROT.vol_annua(_alt)))

# Target: dalla pipeline, e se il titolo non e' seguito si DICHIARA (v396)
_tg = ROT.target_pipeline({"watchlist": [{"ticker": "AAA", "analisti": {"target_mediana": 120, "target_min": 90,
                                                                        "target_max": 150}},
                                         {"ticker": "BBB", "analisti": {}}]})
check("v471 il target viene dalla pipeline e chi non ce l'ha non riceve un numero",
      _tg == {"AAA": {"mediana": 120, "min": 90, "max": 150}}, str(_tg))
_rtb_si = ROT.riga_target_beta({"target": _tg["AAA"], "target_dist": 20.0, "beta_spy": 1.5, "r2_spy": 0.3,
                                "sedute_beta": 250, "vol_annua": 40})
_rtb_no = ROT.riga_target_beta({"target": None, "beta_spy": None})
check("v471 la riga porta target con distanza, beta col suo R2 e campione, volatilita'",
      "120,00 (+20,0% dal prezzo)" in _rtb_si and "beta S&P 500 1,50 (R2 0,30, 250 sedute)" in _rtb_si
      and "40%" in _rtb_si, _rtb_si)
check("v471 senza target e senza beta la riga lo dichiara",
      "titolo non seguito dalla pipeline" in _rtb_no and "beta S&P 500 n.d." in _rtb_no, _rtb_no)

# Collegamento, non controllo (v399, v443)
_racc471 = _corpo_di(_src_rot, "raccogli")
check("v471 la scheda riceve la serie dell'S&P 500 e i target, e la watchlist esce di default",
      'rendimenti_per_data(B["SPY"])' in _racc471 and "scheda(tk, B.get(tk), rlibro, rspy, target)" in _racc471
      and "righe_watchlist(o)" in _src_rot.split("if __name__")[-1] and "riga_target_beta(t)" in _corpo_di(_src_rot, "righe_candidati"))

# ============================ v472 — VOLUMI COME PERCENTILE DELL'ANNO ============================
# Il CEO: "non capisco il valore dei volumi (dammi una % da 0 a 100)". Lo stato si COSTRUISCE:
# un anno di volumi crescenti 1..250, cosi' la posizione di ogni seduta e' nota per costruzione.
_vp = [{"t": f"d{i:03d}", "c": 100, "v": 1000 + i} for i in range(250)]
_vpo = ROT.volumi(_vp)
check("v472 la seduta piu' scambiata dell'anno sta vicino a 100, e la media a 20 piu' alta anche",
      _vpo["vol_pct_seduta"] > 99 and _vpo["vol_pct_20"] > 99 and _vpo["vol_campione"] == 250, str(_vpo))
_vp_min = list(_vp); _vp_min[-1] = {"t": "d249", "c": 100, "v": 1}
check("v472 la seduta meno scambiata dell'anno sta vicino a 0",
      ROT.volumi(_vp_min)["vol_pct_seduta"] < 1, str(ROT.volumi(_vp_min)))
_vp_mid = list(_vp); _vp_mid[-1] = {"t": "d249", "c": 100, "v": 1124.5}
check("v472 una seduta a meta' dell'anno sta a 50, cioe' nella norma",
      abs(ROT.volumi(_vp_mid)["vol_pct_seduta"] - 50) < 1, str(ROT.volumi(_vp_mid)["vol_pct_seduta"]))
check("v472 midrank: un anno di volumi tutti uguali da' 50, non 0 ne' 100",
      ROT.percentile_midrank(5, [5] * 100) == 50.0 and ROT.percentile_midrank(5, []) is None)
_vp_buco = list(_vp); _vp_buco[100] = {"t": "d100", "c": 100, "v": None}
_vpb = ROT.volumi(_vp_buco)
check("v472 una seduta senza volume esce dal confronto: un buco non e' uno zero (v205)",
      _vpb["vol_campione"] == 249 and _vpb["vol_pct_seduta"] > 99, str(_vpb))
_rv = ROT.riga_volumi({"vol_seduta": "2026-10-06", "vol_pct_seduta": 12.3, "vol_pct_20": 71.0, "vol_campione": 250})
check("v472 la riga dice cosa significano 0, 50 e 100, e porta i due percentili e il campione",
      "0 = minimo dell'anno, 100 = massimo, 50 = norma" in _rv and "12/100" in _rv and "71/100" in _rv
      and "250 sedute" in _rv and "x la media" not in _rv, _rv)
check("v472 senza dato la riga dice n.d., non zero",
      ROT.riga_volumi({}).count("n.d.") == 3, ROT.riga_volumi({}))

# ============================ v473 — GLI INGRESSI SULLA WATCHLIST E IL COMANDO UNICO ============================
# Il CEO (09/10/2026): "rendi strutturale questa ultima analisi. Quando ti dico aggiorna analisi
# devi darmi tutte le informazioni che ti ho chiesto di rendere strutturali". Lo stato si
# COSTRUISCE (v425, v429): nessuna rete, nessuna dipendenza dal giorno in cui gira la suite.
import random as _rnd473
_g473 = _rnd473.Random(473)
_disaccordi = []
for _ in range(3000):
    _s50 = _g473.uniform(50, 150); _atr = _g473.uniform(0.5, 8)
    _s200 = _s50 + _g473.uniform(-25, 25); _px = _s50 + _g473.uniform(-6, 6) * _atr
    _pend = _g473.uniform(-3, 3); _corr = _g473.uniform(-0.5, 0.9)
    _z = ROT.zona_ingresso({"px": _px, "sma50": _s50, "sma200": _s200, "atr": _atr})
    _dentro = (not _z["vuota"]) and _z["basso"] <= _px <= _z["alto"]
    _cand = ROT.stato_titolo(_px, _s200, _pend, (_px - _s50) / _atr, _corr) == "CANDIDATO"
    if _cand != (_dentro and _pend > 0 and _corr < ROT.SOGLIA_CORR):
        _disaccordi.append((round(_px, 2), round(_s50, 2), round(_s200, 2), round(_atr, 2)))
check("v473 la zona d'ingresso e' la convenzione CANDIDATO tradotta in prezzi: le due letture non divergono",
      not _disaccordi, f"{len(_disaccordi)} disaccordi su 3000, es. {_disaccordi[:3]}")

_base473 = {"px": 100.0, "sma20": 97.0, "sma50": 105.0, "sma200": 110.0, "atr": 2.0, "pend50": -1.0,
            "corr_libro": 0.2, "supp": 95.0, "res": 112.0}
_p1 = ROT.piano_ingresso({**_base473, "sma200": 108.0})
check("v473 sotto la zona il livello e' il bordo basso (qui la media a 200), con distanze in % e in ATR",
      _p1["posizione"] == "sotto" and _p1["zona"]["quale"] == "media a 200"
      and abs(_p1["livello"]["prezzo"] - 108) < 1e-9 and abs(_p1["livello"]["pct"] - 8) < 1e-9
      and abs(_p1["livello"]["atr"] - 4) < 1e-9, str(_p1["livello"]))
check("v473 il primo segnale e' la media piu' vicina sopra il prezzo se viene PRIMA del livello; "
      "il rischio va dall'ingresso allo stop",
      (_p1["primo_segnale"] or ("", {}))[0] == "media 50" and abs(_p1["primo_segnale"][1]["prezzo"] - 105) < 1e-9
      and abs(_p1["rischio"]["pct"] - (95 / 108 - 1) * 100) < 1e-9 and abs(_p1["rischio"]["atr"] + 6.5) < 1e-9,
      str(_p1))
_pv = ROT.piano_ingresso(_base473)
check("v473 zona VUOTA quando la 200 sta oltre 2 ATR sopra la 50: nessun livello inventato, resta il primo segnale",
      _pv["posizione"] == "zona vuota" and _pv["livello"] is None and _pv["rischio"] is None
      and (_pv["primo_segnale"] or ("",))[0] == "media 50", str(_pv))
_p2 = ROT.piano_ingresso({**_base473, "sma200": 90.0})
check("v473 con la 200 piu' in basso il bordo e' la media a 50 meno 1 ATR, e un primo segnale che viene DOPO il livello non esce",
      _p2["posizione"] == "sotto" and _p2["zona"]["quale"] == "media a 50 meno 1 ATR"
      and abs(_p2["livello"]["prezzo"] - 103) < 1e-9 and _p2["primo_segnale"] is None, str(_p2))
_p3 = ROT.piano_ingresso({**_base473, "sma200": 90.0, "px": 112.0, "pend50": 1.0})
check("v473 sopra la zona non si insegue: il livello e' il ritorno sotto la media 50 + 2 ATR",
      _p3["posizione"] == "sopra" and abs(_p3["livello"]["prezzo"] - 109) < 1e-9
      and abs(_p3["livello"]["atr"] + 1.5) < 1e-9 and abs(_p3["rischio"]["pct"] - (95 / 109 - 1) * 100) < 1e-9, str(_p3))
check("v473 una resistenza alla pari col prezzo e' ancora da rompere: sta fra i livelli SOPRA",
      [nm for nm, _ in _p3["sopra"]] == ["resistenza 20s"], str(_p3["sopra"]))
_p4 = ROT.piano_ingresso({**_base473, "sma200": 90.0, "px": 106.0, "pend50": 1.0})
check("v473 dentro la zona: niente livello e niente rischio ripetuto (lo stop e' gia' fra i livelli)",
      _p4["posizione"] == "dentro" and _p4["livello"] is None and _p4["rischio"] is None
      and _p4["distanza_atr"] == 0.0 and _p4["primo_segnale"] is None, str(_p4))
check("v473 senza media a 200 o senza ATR il piano si dichiara non misurabile e non inventa un livello",
      ROT.piano_ingresso({**_base473, "sma200": None})["posizione"] == "non misurabile"
      and ROT.piano_ingresso({**_base473, "atr": None})["posizione"] == "non misurabile")
check("v473 il gruppo lo decide la correlazione in qualunque stato: sotto la 200 ma legato al libro e' la stessa scommessa",
      ROT.gruppo_watchlist({"stato": "SOTTO LA 200", "corr_libro": 0.66}) == "stessa"
      and ROT.gruppo_watchlist({"stato": "SOTTO LA 200", "corr_libro": ROT.SOGLIA_CORR}) == "stessa"
      and ROT.gruppo_watchlist({"stato": "DEBOLE", "corr_libro": ROT.SOGLIA_CORR - 0.01}) == "diversifica"
      and ROT.gruppo_watchlist({"stato": "CANDIDATO", "corr_libro": 0.1}) == "candidato"
      and ROT.gruppo_watchlist({"stato": "ESTESO", "corr_libro": None}) == "ignota")

# La base: minimi crescenti o decrescenti, sulle sedute CONCLUSE (v471)
_bm = [{"t": f"2026-09-{i + 1:02d}", "c": 100, "l": (90 if i == 3 else 92) if i < 10 else (95 if i == 15 else 97)}
       for i in range(20)]
_bm_oggi = _bm + [{"t": "2026-10-09", "c": 100, "l": 80}]
_m11 = ROT.struttura_minimi(_bm_oggi, _dt471(2026, 10, 9, 11, 0, tzinfo=_NY))
_m17 = ROT.struttura_minimi(_bm_oggi, _dt471(2026, 10, 9, 17, 0, tzinfo=_NY))
check("v473 minimi crescenti/decrescenti sulle sedute CONCLUSE: il minimo della seduta in corso puo' ancora scendere",
      ROT.struttura_minimi(_bm)["verso"] == "crescenti" and (_m11 or {}).get("verso") == "crescenti"
      and (_m17 or {}).get("verso") == "decrescenti" and (_m17 or {}).get("ora") == 80, f"{_m11} {_m17}")
check("v473 sotto 20 sedute, o con un minimo mancante, la struttura e' un buco e non un verdetto (v205)",
      ROT.struttura_minimi(_bm[:19]) is None
      and ROT.struttura_minimi(_bm[:-1] + [{"t": "2026-09-20", "c": 100, "l": None}]) is None)
_dm473 = ROT.dal_minimo([{"t": "a", "l": 50}, {"t": "b", "l": 40}, {"t": "c", "l": 45}, {"t": "d", "l": 40},
                         {"t": "e", "l": 48}], 44.0)
check("v473 il minimo dell'anno: l'ULTIMA volta che e' stato toccato, le sedute dopo, e quanto il prezzo ne sta sopra",
      _dm473["data"] == "d" and _dm473["sedute"] == 1 and abs(_dm473["sopra_pct"] - 10) < 1e-9, str(_dm473))

# La trimestrale: Nasdaq per primo (la fonte delle SCADENZE), yfinance solo se diversa, tre esiti (v389)
_tr473 = {"data": "2026-11-05", "giorni": 27}
_rt1 = ROT.riga_trimestrale({"trimestrale": _tr473, "trimestrale_yf": "2026-11-05"}, {"finestra": 45})
_rt2 = ROT.riga_trimestrale({"trimestrale": _tr473, "trimestrale_yf": "2026-11-09"}, {"finestra": 45})
_rt3 = ROT.riga_trimestrale({"trimestrale_yf": "2026-12-02"}, {"finestra": 45, "giorni_non_letti": []})
_rt4 = ROT.riga_trimestrale({}, {"errore": "HTTP 503"})
_rt5 = ROT.riga_trimestrale({}, {"giorni_non_letti": ["2026-10-12", "2026-10-13"]})
check("v473 trimestrale: Nasdaq per primo, la stima yfinance solo se diversa e chiamata col suo nome",
      "2026-11-05 (27 g, calendario Nasdaq)" in _rt1 and "yfinance" not in _rt1
      and "(yfinance) stima 2026-11-09" in _rt2, _rt1 + " || " + _rt2)
check("v473 trimestrale: nessuna data, calendario NON letto e giorni mancanti si leggono DIVERSI (v389)",
      "nessuna data nel calendario Nasdaq a 45 giorni" in _rt3 and "STIMA, non una data confermata" in _rt3
      and "NON letto" in _rt4 and "non vuol dire 'nessuna uscita'" in _rt4
      and "2 giorni del calendario Nasdaq NON letti" in _rt5, " || ".join((_rt3, _rt4, _rt5)))
_orig_cal473 = ROT.brief.calendario_trimestrali
try:
    def _cal_rotto(*a, **k):
        raise RuntimeError("rete giu'")
    ROT.brief.calendario_trimestrali = _cal_rotto
    _cs473 = ROT.calendario_sicuro(["AAA"])
finally:
    ROT.brief.calendario_trimestrali = _orig_cal473
check("v473 un calendario che esplode non si porta via la watchlist: diventa 'NON letto'",
      _cs473["attesi"] == [] and "rete" in _cs473.get("errore", "") and "NON letto" in ROT.riga_trimestrale({}, _cs473),
      str(_cs473))

# La resa: ogni nome in UN gruppo, i conteggi dichiarati, chi non e' letto nominato, la nota del CEO parola per parola
def _w473(tk, **kw):
    d = {"tk": tk, "px": 100.0, "stato": "SOTTO LA 200", "corr_libro": 0.2, "m1": -2.0, "m3": -5.0, "rsi": 45.0,
         "atr_pct": 2.0, "sma20": 97.0, "sma50": 105.0, "sma200": 108.0, "atr": 2.0, "pend50": -1.0,
         "res": 112.0, "supp": 95.0, "minimi": {"ora": 96.0, "prima": 94.0, "verso": "crescenti", "fino_a": "2026-10-08"},
         "dal_minimo": {"minimo": 90.0, "data": "2026-09-01", "sedute": 27, "sopra_pct": 11.1},
         "vol_seduta": "2026-10-08", "vol_pct_seduta": 60.0, "vol_pct_20": 40.0, "vol_campione": 250,
         "target": None, "beta_spy": 1.1, "r2_spy": 0.3, "sedute_beta": 250, "vol_annua": 30.0,
         "trimestrale": {"data": "2026-11-05", "giorni": 27}, "trimestrale_yf": "2026-11-05",
         "analisti": {"eps_ora": 5.0, "eps_90g_fa": 5.5, "su_30g": 1, "giu_30g": 3, "target_mediana": 130.0},
         "in_pipeline": True, "nota": f"regola del CEO su {tk}: niente sotto 95"}
    d.update(kw)
    return d
_o473 = {"watchlist": [_w473("CAND", stato="CANDIDATO", sma200=90.0, px=106.0, pend50=1.0, corr_libro=0.1),
                       _w473("DIVA"), _w473("STES", corr_libro=0.7), _w473("FUOR", in_pipeline=False),
                       {"tk": "NOLE", "errore": "non letto"}],
         "calendario": {"finestra": 45, "giorni_non_letti": []}, "asof_target": "2026-10-09T15:44:12Z"}
_rw473 = ROT.righe_watchlist(_o473)
_tw473 = "\n".join(_rw473)
def _gruppo_di(tk):
    g = None
    for r in _rw473:
        if r.startswith("■ "):
            g = r
        elif r.startswith(f"   {tk} "):
            return g
_nomi473 = [r.split()[0] for r in _rw473 if r.startswith("   ") and not r.startswith("    ") and r.split()[0].isupper()
            and len(r.split()[0]) == 4]
check("v473 ogni nome compare UNA volta, nel suo gruppo, e l'intestazione conta i gruppi",
      sorted(_nomi473) == ["CAND", "DIVA", "FUOR", "STES"]
      and "5 nomi: 1 candidati · 2 diversificano · 1 stessa scommessa · 0 correlazione non misurabile · 1 non letti" in _tw473
      and _gruppo_di("CAND").startswith("■ CANDIDATI") and _gruppo_di("DIVA").startswith("■ DIVERSIFICANO")
      and _gruppo_di("STES").startswith("■ STESSA SCOMMESSA"), _tw473[:600])
check("v473 chi non e' letto si NOMINA, non sparisce (v406)", "■ NON LETTI — 1: NOLE" in _tw473)
check("v473 il livello d'ingresso, il primo segnale e la base escono nella resa",
      "CHIUSURA sopra media a 200 108,00 (+8,0%, +4,0 ATR)" in _tw473
      and "primo segnale, NON un ingresso: chiusura sopra la media 50 105,00" in _tw473
      and "minimi delle ultime 10 sedute concluse CRESCENTI" in _tw473, _tw473)
check("v473 la nota del CEO in LIBRO.md esce parola per parola accanto ai livelli di oggi",
      "«regola del CEO su DIVA: niente sotto 95»" in _tw473)
check("v473 le revisioni passano dalla funzione di schede_progetto, senza ripetere il target, e chi non e' seguito lo dice",
      "ultimi 30 giorni 1 su, 3 giu'" in _tw473 and "target mediano" not in _tw473
      and "revisioni: titolo non seguito dalla pipeline" in _tw473
      and "schede_progetto.riga_revisioni(t.get(\"analisti\"), con_target=False)" in _corpo_di(_src_rot, "righe_ingresso"))
_a473 = {"eps_ora": 5.0, "eps_90g_fa": 5.5, "su_30g": 1, "giu_30g": 3, "target_mediana": 130.0,
         "target_min": 100, "target_max": 150}
check("v473 riga_revisioni: di default porta il target (schede invariate), con_target=False no, e il resto coincide",
      "target mediano" in SP.riga_revisioni(_a473) and "target mediano" not in SP.riga_revisioni(_a473, con_target=False)
      and SP.riga_revisioni(_a473).startswith(SP.riga_revisioni(_a473, con_target=False)))
# Collegamento, non controllo (v399, v443): la raccolta porta nota, trimestrale e revisioni, e la scheda la base
_src_rot473 = Path(__file__).with_name("rotazione.py").read_text()
_racc473 = _corpo_di(_src_rot473, "raccogli")
check("v473 la raccolta passa alla watchlist la nota del CEO, il calendario e le revisioni, e la scheda la base",
      '"nota": s.get("nota")' in _racc473 and 'prima_trim.get(s["tk"])' in _racc473
      and "submit(calendario_sicuro," in _racc473 and "cal = fut_cal.result()" in _racc473
      and '"analisti":' in _racc473
      # v500 — RIAGGANCIATO all'argomento, mai alla parentesi (la svista di v489, v492, v494): la base riceve l'ATR
      and "struttura_minimi(barre" in _corpo_di(_src_rot473, "scheda")
      and "dal_minimo(barre" in _corpo_di(_src_rot473, "scheda"))

# ---- il comando unico ----
import analisi as AN
from datetime import datetime as _dt473
_ny473, _roma473 = AN.NEW_YORK, AN.ROMA
check("v473 la fase dall'ora di New York col fuso: pre-market, seduta, after-hours, chiuso",
      AN.fase(_dt473(2026, 10, 9, 9, 29, tzinfo=_ny473)) == "pre-market"
      and AN.fase(_dt473(2026, 10, 9, 9, 30, tzinfo=_ny473)) == "seduta"
      and AN.fase(_dt473(2026, 10, 9, 15, 59, tzinfo=_ny473)) == "seduta"
      and AN.fase(_dt473(2026, 10, 9, 16, 0, tzinfo=_ny473)) == "after-hours"
      and AN.fase(_dt473(2026, 10, 10, 12, 0, tzinfo=_ny473)) == "chiuso")
# ⚠ dal 25/10 al 01/11 Roma e New York distano 5 ore invece di 6 (v470): un +6 a mano sbaglierebbe qui
check("v473 nella settimana a 5 ore di distanza le 14:45 di Roma sono gia' seduta, le 14:25 no",
      AN.fase(_dt473(2026, 10, 27, 14, 45, tzinfo=_roma473)) == "seduta"
      and AN.fase(_dt473(2026, 10, 27, 14, 25, tzinfo=_roma473)) == "pre-market")
_cm473 = {f: [a for _, a in AN.comandi(f)] for f in ("pre-market", "seduta", "after-hours", "chiuso")}
check("v473 fuori seduta numeri_libro gira due volte (ultima seduta E prezzo esteso), in seduta e a borse chiuse una",
      ["numeri_libro.py", "--esteso"] in _cm473["pre-market"] and ["numeri_libro.py", "--esteso"] in _cm473["after-hours"]
      and ["numeri_libro.py", "--esteso"] not in _cm473["seduta"] and ["numeri_libro.py", "--esteso"] not in _cm473["chiuso"]
      and all(any(x[:3] == ["numeri_libro.py", "--sedute", "1"] for x in v) for v in _cm473.values()), str(_cm473))
check("v473 il brief del pomeriggio solo da sessione aperta in poi",
      ["brief.py", "--pomeriggio"] in _cm473["seduta"] and ["brief.py", "--pomeriggio"] in _cm473["after-hours"]
      and ["brief.py"] in _cm473["pre-market"] and ["brief.py"] in _cm473["chiuso"])
_fa473 = (Path(__file__).resolve().parent.parent / "memoria" / "FORMATO_ANALISI.md").read_text(encoding="utf-8")
_usati473 = {a[0] for v in _cm473.values() for a in v}
_nominati473 = set(re.findall(r"scripts/([a-z_]+\.py)", AN.sezione(_fa473, "## Come si produce") or ""))
check("v473 gli strumenti del comando sono ESATTAMENTE quelli del formato, nei due versi (v387)",
      _usati473 == set(AN.STRUMENTI) == _nominati473, f"comando {sorted(_usati473)} · formato {sorted(_nominati473)}")
check("v473 il formato dice che «Aggiorna analisi» e' il formato COMPLETO e nomina il comando",
      "python3 scripts/analisi.py" in _fa473 and "formato COMPLETO" in _fa473 and "non si salta" in _fa473)
_cl473 = AN.checklist()
check("v473 la checklist stampata e' quella del formato: sezione 7d degli ingressi, registro delle richieste, regole",
      # ⚠ v524 — riagganciato: dal 31/10 la checklist APRE con l'ordine della risposta (la sintesi per incroci) e il
      #   dettaglio di ogni blocco viene dopo; l'invariante e' che il dettaglio del formato ci sia, non che sia in testa
      _cl473 is not None and _cl473.startswith(AN.TITOLO_RISPOSTA) and AN.TITOLO_CHECKLIST in _cl473
      and "7d." in _cl473 and "INGRESSI" in _cl473
      and "ingressi sulla watchlist (09/10)" in _cl473 and AN.TITOLO_REGOLE in _cl473
      and "conflitto di interessi" in _cl473)
import tempfile as _tf473
with _tf473.TemporaryDirectory() as _d473:
    _f473 = Path(_d473) / "F.md"
    _f473.write_text("# x\n\n## Cosa contiene la risposta, in quest'ordine\nMARCATORE-473\n\n## Regole\n- r\n",
                     encoding="utf-8")
    _cl_finta = AN.checklist(_f473)
    _f473.write_text("# x\n\n## Altro\nniente\n", encoding="utf-8")
    _cl_assente = AN.checklist(_f473)
_t_ok473, _c_ok473 = AN.resa([], _cl_finta)
_t_no473, _c_no473 = AN.resa([], _cl_assente)
check("v473 la checklist si LEGGE dal file (collegamento): senza la sezione il comando lo dichiara ed esce 1",
      "MARCATORE-473" in (_cl_finta or "") and _cl_assente is None and _c_ok473 == 0
      and _c_no473 == 1 and "CHECKLIST NON TROVATA" in _t_no473, _t_no473[-300:])
_es473 = AN.esegui([("FINTO OK", [sys.executable, "-c", "print('blocco buono')"]),
                    ("FINTO KO", [sys.executable, "-c",
                                  "import sys; print('mezzo'); sys.stderr.write('guasto-473'); sys.exit(3)"])])
_t_es473, _c_es473 = AN.resa(_es473, "## Cosa contiene la risposta\nx")
check("v473 uno strumento che fallisce si DICHIARA con l'errore, gli altri blocchi restano, e il comando esce 1 (v453)",
      _c_es473 == 1 and "STRUMENTO FALLITO (uscita 3)" in _t_es473 and "guasto-473" in _t_es473
      and "blocco buono" in _t_es473 and "mezzo" in _t_es473
      and [e["etichetta"] for e in _es473] == ["FINTO OK", "FINTO KO"], _t_es473[-500:])

# ============================ v474 — SEMAFORO CALCOLATO, DECISIONI APERTE, REGISTRO, PIANO ============================
# Decisioni del CEO del 09/10/2026: riferimento QQQ; in giallo nessun divieto ma le conseguenze di rischio di ogni
# ingresso; semaforo calcolato, costo delle decisioni aperte, registro della performance, piano per la liquidita'.
# Lo stato si COSTRUISCE (v425, v429): nessuna rete, nessuna dipendenza dal giorno in cui gira la suite.
from datetime import datetime as _dt474, timedelta as _td474, date as _giorno474
import tempfile as _tf474, os as _os474, json as _js474
_NY474 = ROT.brief.NEW_YORK

def _giorni474(fine, n):
    """n date lavorative che finiscono a `fine` (ISO), in ordine."""
    g, out = _giorno474.fromisoformat(fine), []
    while len(out) < n:
        if g.weekday() < 5:
            out.append(g.isoformat())
        g -= _td474(days=1)
    return out[::-1]

def _barre474(chiusure, fine="2026-10-09", vol=None):
    d = _giorni474(fine, len(chiusure))
    v = vol or [1_000_000] * len(chiusure)
    return [{"t": t, "o": c, "h": c * 1.01, "l": c * 0.99, "c": c, "v": vv} for t, c, vv in zip(d, chiusure, v)]

_sale = [100 + i * 0.5 for i in range(250)]            # in salita: media 50 ~213, media 200 ~188
_ALLE17, _ALLE11 = _dt474(2026, 10, 9, 17, 0, tzinfo=_NY474), _dt474(2026, 10, 9, 11, 0, tzinfo=_NY474)

# --- le soglie del codice sono QUELLE scritte nel libro (una regola in due posti diverge, v161/v207) ---
_lib474 = NL.testo_libro()
_s1ter = _lib474[_lib474.find("## 1ter"):_lib474.find("\n## ", _lib474.find("## 1ter") + 1)]
def _soglia474(rx):
    m = re.search(rx, _s1ter)
    return float(m.group(1).replace(",", ".")) if m else None
_dal_libro = {"CCC": (_soglia474(r"salito di \*\*(\d+,\d) punti"), NL.SOGLIA_CCC_PP),
              "HY": (_soglia474(r"\(HY OAS\) sopra (\d+,\d)"), NL.SOGLIA_HY),
              "HY rosso": (_soglia474(r"secondo gradino: sopra (\d+,\d)"), NL.SOGLIA_HY_ROSSO),
              "10 anni": (_soglia474(r"Treasury 10 anni sopra (\d+,\d)%"), NL.SOGLIA_T10),
              "volumi": (_soglia474(r"oltre il (\d+)° percentile"), NL.SOGLIA_VOL_ALTI)}
check("v474 le soglie del semaforo nel codice sono QUELLE di LIBRO.md §1ter, lette dal libro",
      all(a is not None and abs(a - b) < 1e-9 for a, b in _dal_libro.values()), str(_dal_libro))

# --- prezzo: SMH sotto la 50 o sotto la 200, sulle chiusure CONCLUSE ---
_p_su = NL.famiglia_prezzo(_barre474(_sale), _ALLE17)
_p_50 = NL.famiglia_prezzo(_barre474(_sale[:-1] + [205.0]), _ALLE17)
_p_200 = NL.famiglia_prezzo(_barre474(_sale[:-1] + [150.0]), _ALLE17)
check("v474 prezzo: spento sopra le medie, acceso sotto la 50, e sotto la 200 e' il gradino del rosso",
      _p_su["stato"] == "spento" and not _p_su["sotto200"] and _p_50["stato"] == "acceso" and not _p_50["sotto200"]
      and _p_200["stato"] == "acceso" and _p_200["sotto200"], str((_p_su["stato"], _p_50["stato"], _p_200["stato"])))
# a seduta aperta l'ultima barra e' in formazione: il semaforo legge CHIUSURE (v471)
_crollo_oggi = _barre474(_sale[:-1] + [150.0])
check("v474 prezzo: la barra della seduta in corso NON accende il semaforo, la stessa barra a chiusura si'",
      NL.famiglia_prezzo(_crollo_oggi, _ALLE11)["stato"] == "spento"
      and NL.famiglia_prezzo(_crollo_oggi, _ALLE11)["seduta"] == "2026-10-08"
      and NL.famiglia_prezzo(_crollo_oggi, _ALLE17)["stato"] == "acceso")
check("v474 prezzo: con meno di 200 sedute concluse la famiglia e' NON MISURABILE, non spenta",
      NL.famiglia_prezzo(_barre474(_sale[:150]), _ALLE17)["stato"] == "non misurabile")

# --- leader: NVDA, AMD e MU INSIEME sotto la 50, con volumi alti per tutti e tre ---
_giu = _sale[:-1] + [150.0]
_alto = [1_000_000] * 249 + [3_000_000]
_basso = [1_000_000] * 249 + [10]
_L_acc = {"NVDA": _barre474(_giu, vol=_alto), "AMD": _barre474(_giu, vol=_alto), "MU": _barre474(_giu, vol=_alto)}
_L_vol = {**_L_acc, "MU": _barre474(_giu, vol=_basso)}
_L_su = {**_L_acc, "NVDA": _barre474(_sale, vol=_alto)}
_L_buco = {**_L_acc, "MU": []}
_L_buco_su = {**_L_su, "MU": []}
_fl = {k: NL.famiglia_leader(v, _ALLE17) for k, v in
       (("acc", _L_acc), ("vol", _L_vol), ("su", _L_su), ("buco", _L_buco), ("buco_su", _L_buco_su))}
check("v474 leader: tutti e tre sotto con volumi alti = ACCESO; un volume basso = spento ma 'in osservazione'",
      _fl["acc"]["stato"] == "acceso" and _fl["vol"]["stato"] == "spento" and _fl["vol"]["tutti_sotto"],
      str({k: v["stato"] for k, v in _fl.items()}))
check("v474 leader: uno sopra la media basta a dirla spenta; un nome NON misurato la rende non misurabile solo se "
      "gli altri sono tutti sotto",
      _fl["su"]["stato"] == "spento" and _fl["buco"]["stato"] == "non misurabile" and _fl["buco_su"]["stato"] == "spento",
      str({k: v["stato"] for k, v in _fl.items()}))

# --- credito, tassi, fondamentali, leva ---
_cr = lambda ccc, hy: NL.famiglia_credito(None if ccc is None else {"salita_60_pp": ccc},
                                          None if hy is None else {"valore": hy, "data": "2026-10-08"})
check("v474 credito: CCC +1,5 o HY sopra 3,5 accendono; un dato mancante con l'altro spento e' NON MISURABILE; "
      "HY sopra 4,0 e' il gradino del rosso",
      _cr(1.5, 3.0)["stato"] == "acceso" and _cr(1.4, 3.6)["stato"] == "acceso" and _cr(1.4, 3.5)["stato"] == "spento"
      and _cr(None, 3.0)["stato"] == "non misurabile" and _cr(2.0, None)["stato"] == "acceso"
      and _cr(1.0, 4.1)["rosso"] and not _cr(1.0, 4.0)["rosso"])
check("v474 tassi: strettamente sopra 5,4 accende; senza dato non misurabile",
      NL.famiglia_tassi({"valore": 5.41})["stato"] == "acceso" and NL.famiglia_tassi({"valore": 5.4})["stato"] == "spento"
      and NL.famiglia_tassi(None)["stato"] == "non misurabile")
_fo = lambda n, m: NL.famiglia_fondamentali({"NVDA": n, "MU": m})["stato"]
check("v474 fondamentali: piu' tagli che rialzi su ALMENO UNO fra NVDA e MU accende; un nome senza dato e' non misurabile",
      _fo({"su_30g": 46, "giu_30g": 0}, {"su_30g": 1, "giu_30g": 4}) == "acceso"
      and _fo({"su_30g": 46, "giu_30g": 0}, {"su_30g": 4, "giu_30g": 4}) == "spento"
      and _fo({"su_30g": 46, "giu_30g": 0}, None) == "non misurabile"
      and _fo({"su_30g": 0, "giu_30g": 2}, None) == "acceso")
check("v474 leva: il margin debt che scende sul mese accende, dallo STORICO e non dal campo 'qoq' (v326)",
      NL.famiglia_leva({"history": [100, 99], "qoq": 5.0})["stato"] == "acceso"
      and NL.famiglia_leva({"history": [99, 100], "qoq": -5.0})["stato"] == "spento"
      and NL.famiglia_leva({"history": [100]})["stato"] == "non misurabile")

# --- il colore: prezzo e leader sono UNA famiglia (B3); il rosso chiede SMH sotto la 200 E credito sopra 4,0 ---
def _fam474(**accesi):
    f = {k: {"stato": "spento"} for k in ("prezzo", "leader", "credito", "tassi", "fondamentali", "leva")}
    for k, v in accesi.items():
        f[k] = v if isinstance(v, dict) else {"stato": v}
    return f
_c = NL.colore_semaforo
check("v474 colore: una famiglia gialla; prezzo e leader insieme restano UNA (B3); due famiglie diverse arancione",
      _c(_fam474(credito="acceso"))["colore"] == "giallo"
      and _c(_fam474(prezzo="acceso", leader="acceso"))["colore"] == "giallo"
      and _c(_fam474(credito="acceso", tassi="acceso"))["colore"] == "arancione"
      and _c(_fam474())["colore"] == "verde")
check("v474 colore: rosso solo con SMH sotto la 200 E HY sopra 4,0; senza il credito resta il dubbio della guida capex",
      _c(_fam474(prezzo={"stato": "acceso", "sotto200": True}, credito={"stato": "acceso", "rosso": True}))["colore"] == "rosso"
      and _c(_fam474(credito={"stato": "acceso", "rosso": True}))["colore"] == "giallo"
      and _c(_fam474(prezzo={"stato": "acceso", "sotto200": True}))["rosso_possibile"])
_cm = _c(_fam474(tassi="non misurabile"))
check("v474 colore: una famiglia non misurabile rende il colore un MINIMO e si nomina, non diventa 'spenta'",
      _cm["colore"] == "verde" and _cm["minimo"] and _cm["non_misurabili"] == ["tassi"])

# --- la reazione si LEGGE dal libro (v436), e porta la regola nuova del giallo ---
_rz = NL.reazioni_libro(_lib474)
check("v474 la reazione di ogni colore si legge da LIBRO.md §1ter, e il giallo porta la decisione del CEO del 09/10",
      set(_rz) == {"verde", "giallo", "arancione", "rosso"} and "nessun divieto d'ingresso" in _rz["giallo"]
      and "conseguenze di rischio" in _rz["giallo"] and "niente nuovi acquisti di semiconduttori" not in _rz["giallo"],
      str(_rz)[:400])
check("v474 senza la sezione del semaforo nel libro le reazioni mancano, e la resa lo dichiara",
      NL.reazioni_libro("# altro\n## 2. niente\n") == {})

# --- la resa: colore cambiato in cima, invariato, minimo, rosso possibile, reazione non letta ---
_seg474 = {"ccc": {"valore": 12.5, "data": "2026-10-08", "salita_60_pp": 2.8}, "hy": {"valore": 3.15, "data": "2026-10-08"},
           "t10": {"valore": 5.28, "data": "2026-10-07"},
           "analisti": {"NVDA": {"su_30g": 46, "giu_30g": 0}, "MU": {"su_30g": 4, "giu_30g": 1}},
           "margin": {"history": [100, 102], "date": "2026-08-01"}}
_sm474 = NL.semaforo(_barre474(_sale), {k: _barre474(_sale, vol=_alto) for k in NL.LEADER}, _seg474, _ALLE17)
_sm474["reazioni"] = _rz
_r_cambiato = "\n".join(NL.righe_semaforo(_sm474, {"seduta": "2026-10-08", "colore": "verde"}))
_r_uguale = "\n".join(NL.righe_semaforo(_sm474, {"seduta": "2026-10-08", "colore": "giallo"}))
_r_nessuno = "\n".join(NL.righe_semaforo(_sm474, None))
check("v474 resa: giallo dal solo credito; COLORE CAMBIATO quando il registro dice un altro colore, 'invariato' quando no",
      _sm474["colore"] == "giallo" and _sm474["accesi"] == ["credito"] and "COLORE CAMBIATO: da verde" in _r_cambiato
      and "giallo → invariato" in _r_uguale and "n.d." in _r_nessuno.split("colore della seduta precedente")[1][:20],
      _r_cambiato[:300])
check("v474 resa: la reazione del colore esce parola per parola dal libro, e la guida capex si dichiara non calcolata",
      "misura nuda: nessuna reazione prescritta" in _r_uguale
      and "hyperscaler NON è calcolata" in _r_uguale and "agosto 2026" in _r_uguale)
_sm_min = NL.semaforo(_barre474(_sale), {k: _barre474(_sale, vol=_alto) for k in NL.LEADER}, {**_seg474, "t10": None}, _ALLE17)
_sm_min["reazioni"] = {}
_r_min = "\n".join(NL.righe_semaforo(_sm_min, None))
check("v474 resa: un dato mancante rende il colore MINIMO nell'intestazione, nessuna reazione prescritta",
      "(MINIMO)" in _r_min.splitlines()[0] and "colore MINIMO: tassi non misurabile" in _r_min and "misura nuda: nessuna reazione prescritta" in _r_min)
_sm_ar = NL.semaforo(_barre474(_sale[:-1] + [150.0]), {k: _barre474(_sale, vol=_alto) for k in NL.LEADER}, _seg474, _ALLE17)
_sm_ar["reazioni"] = _rz
_r_ar = "\n".join(NL.righe_semaforo(_sm_ar, None, {"MU": 0.35, "AMD": 0.25, "NVDA": 0.12}))
check("v474 resa: SMH sotto la 200 + credito = arancione, il dubbio del rosso si dichiara e si nomina chi pesa nel rischio",
      _sm_ar["colore"] == "arancione" and "il rosso scatta col credito sopra 4,0" in _r_ar and "MU 35,0%" in _r_ar,
      _r_ar[-400:])

# --- la pipeline si legge dalle chiavi VERE (v196, v416) ---
_d474 = {"macro": {"credit_ccc": {"valore": 12.52, "salita_60_pp": 2.82}, "credit": {"spread_hy": 3.15, "date": "2026-10-08"},
                   "tassi": {"scadenze": [{"key": "a2", "value": 4.0}, {"key": "a10", "value": 5.28, "observation_date": "2026-10-07"}]},
                   "margin_debt": {"history": [1, 2], "date": "2026-08-01"}},
         "watchlist": [{"ticker": "NVDA", "analisti": {"su_30g": 46, "giu_30g": 0}}],
         "portfolio": [{"ticker": "MU", "analisti": {"su_30g": 4, "giu_30g": 1}}]}
_sp474 = NL.segnali_pipeline(_d474)
check("v474 segnali dalla pipeline: CCC, HY con la sua data, 10 anni con la sua data, revisioni da watchlist E portafoglio",
      _sp474["hy"] == {"valore": 3.15, "data": "2026-10-08"} and _sp474["t10"] == {"valore": 5.28, "data": "2026-10-07"}
      and _sp474["analisti"]["MU"]["su_30g"] == 4 and _sp474["analisti"]["NVDA"]["su_30g"] == 46
      and _sp474["ccc"]["salita_60_pp"] == 2.82 and NL.segnali_pipeline(None)["hy"] is None, str(_sp474))

# --- collegamento (v399, v443): il semaforo e' calcolato in calcola e stampato PER PRIMO ---
_calc474 = _corpo_di(_src_nl := Path(__file__).with_name("numeri_libro.py").read_text(), "calcola")
_sint474 = _corpo_di(_src_nl, "sintesi")
check("v474 collegamento: calcola produce semaforo, reazioni, decisioni e registro; la sintesi apre col semaforo",
      "semaforo(B[\"SMH\"]" in _calc474 and "reazioni_libro(testo_libro())" in _calc474
      and "costo_decisioni(" in _calc474 and "aggiorna_registro(" in _calc474
      and 0 <= _sint474.find("righe_semaforo(") < _sint474.find("Periodo")
      and "righe_registro(" in _sint474 and "righe_decisioni(" in _sint474)

# ---------------------------------------------------------------- le decisioni aperte
_dec474 = NL.leggi_decisioni(_lib474)
_dd = {d["tk"]: d for d in (_dec474 or [])}
check("v474 la tabella DECISIONI APERTE del libro si legge: RGTI uscita 463, AMD alleggerimento da decidere, livelli e date",
      set(_dd) >= {"RGTI", "AMD"} and _dd["RGTI"]["qta"] == 463 and _dd["RGTI"]["verso"] == "vendita"
      and _dd["RGTI"]["livello"] == 14.41 and _dd["AMD"]["qta"] is None and not _dd["AMD"]["qta_illeggibile"]
      and _dd["AMD"]["livello"] == 645.0 and _dd["RGTI"]["confermata"] == "2026-10-08"
      # v481 — AMD revocata il 14/10 (regola di tenuta): lo stato APERTA segue la colonna Stato, non e' fissato qui
      and all(d["aperta"] == d["stato"].lower().startswith("aperta") for d in _dec474),
      str(_dec474))
_tab474 = ("## 1quinquies. DECISIONI APERTE\n\n| Nome | Decisione | Quantità | Condizione | Livello | Confermata | Stato |\n"
           "|---|---|---|---|---|---|---|\n")
check("v474 sezione assente = None (si legge diversa da 'nessuna decisione'); sezione vuota = []; solo dentro il titolo (v454)",
      NL.leggi_decisioni("## 1. POSIZIONI\n| RGTI | uscita | 463 | chiusura sotto | 14,41 | 2026-10-08 | aperta |\n") is None
      and NL.leggi_decisioni(_tab474) == [] and NL.righe_decisioni(None)[0].startswith("DECISIONI APERTE: sezione NON trovata")
      and NL.righe_decisioni([]) == ["DECISIONI APERTE: nessuna in LIBRO.md §1quinquies"])
_righe_dec = _tab474 + ("| RGTI | uscita | 463 | chiusura sotto | 14,41 | 2026-10-08 | aperta |\n"
                        "| AMD | alleggerimento | da decidere | respinto sotto | 645 | 2026-10-08 | aperta |\n"
                        "| ZZZ | ingresso | 10 | chiusura sopra | 50 | 2026-10-08 | aperta |\n"
                        "| OLD | uscita | 5 | chiusura sotto | 9 | 2026-10-01 | eseguita il 02/10 |\n"
                        "| QQQ | uscita | circa 7 | chiusura sotto | 1 | 2026-10-08 | aperta |\n")
_bd = {"RGTI": [{"t": "2026-10-07", "c": 14.5}, {"t": "2026-10-08", "c": 14.14}, {"t": "2026-10-09", "c": 14.03}],
       "AMD": [{"t": "2026-10-08", "c": 620.68}, {"t": "2026-10-09", "c": 630.68}],
       "ZZZ": [{"t": "2026-10-08", "c": 52.0}, {"t": "2026-10-09", "c": 51.0}]}
_cal474 = {"finestra": 45, "attesi": [{"tk": "RGTI", "data": "2026-11-09", "giorni": 31}]}
_cd = {x["tk"]: x for x in NL.costo_decisioni(NL.leggi_decisioni(_righe_dec), _bd,
                                                {"RGTI": 14.03, "AMD": 630.68, "ZZZ": 51.0, "QQQ": 2.0}, _cal474, _ALLE17)}
check("v474 vendita: effetto = quantita' x (adesso - conferma); RGTI 463 x (14,03 - 14,14) = -50,93 $; condizione valida; 1 seduta",
      abs(_cd["RGTI"]["effetto"] - 463 * (14.03 - 14.14)) < 1e-9 and _cd["RGTI"]["conferma_px"] == 14.14
      and _cd["RGTI"]["vale_ancora"] is True and _cd["RGTI"]["sedute"] == 1 and _cd["RGTI"]["scadenza"]["data"] == "2026-11-09",
      str(_cd["RGTI"]))
check("v474 quantita' da decidere: il conto e' per 10 azioni e lo dice; un acquisto ha il segno opposto",
      _cd["AMD"]["per_unita"] and abs(_cd["AMD"]["effetto"] - 10 * 10.0) < 1e-9
      and abs(_cd["ZZZ"]["effetto"] - 10 * (52.0 - 51.0)) < 1e-9 and "OLD" not in _cd)
check("v474 una quantita' scritta male non diventa in silenzio 10 azioni: si dichiara ILLEGGIBILE",
      _cd["QQQ"]["qta_illeggibile"] and "ILLEGGIBILE" in "\n".join(NL.righe_decisioni([_cd["QQQ"]])))
_rd474 = "\n".join(NL.righe_decisioni(list(_cd.values())))
check("v474 resa: COSTATA per un effetto negativo, FATTO GUADAGNARE per uno positivo, unita' dichiarata, nessuna data inventata",
      "l'attesa è COSTATA 51 $" in _rd474 and "l'attesa ha FATTO GUADAGNARE 100 $" in _rd474
      and "unità di calcolo, non una quantità consigliata" in _rd474 and "1 seduta conclusa dalla conferma" in _rd474
      and "AMD alleggerimento" in _rd474 and "nessuna trimestrale dichiarata dalla fonte" in _rd474, _rd474)
_cd_rientr = NL.costo_decisioni(NL.leggi_decisioni(_righe_dec), _bd, {"RGTI": 15.0}, _cal474, _ALLE17)
_cd_r = {x["tk"]: x for x in _cd_rientr}
check("v474 una condizione RIENTRATA si dice (la decisione resta, la premessa va ridiscussa); una conferma senza barra e' n.d.",
      _cd_r["RGTI"]["vale_ancora"] is False and "RIENTRATA" in "\n".join(NL.righe_decisioni([_cd_r["RGTI"]]))
      and "NON trovata nelle barre" in "\n".join(NL.righe_decisioni(NL.costo_decisioni(
          NL.leggi_decisioni(_righe_dec)[:1], {"RGTI": [{"t": "2026-10-09", "c": 14.0}]}, {"RGTI": 14.0}, _cal474, _ALLE17))))
_bd_oggi = {"RGTI": _bd["RGTI"] + [{"t": "2026-10-12", "c": 13.0}]}
check("v474 le sedute trascorse sono CONCLUSE: la barra della seduta in corso non conta",
      NL.costo_decisioni(NL.leggi_decisioni(_righe_dec)[:1], _bd_oggi, {"RGTI": 13.0}, _cal474,
                         _dt474(2026, 10, 12, 11, 0, tzinfo=_NY474))[0]["sedute"] == 1
      and NL.costo_decisioni(NL.leggi_decisioni(_righe_dec)[:1], _bd_oggi, {"RGTI": 13.0}, _cal474,
                             _dt474(2026, 10, 12, 17, 0, tzinfo=_NY474))[0]["sedute"] == 2)

# ---------------------------------------------------------------- il registro della performance
_pat474 = (1.2, "pipeline, run x", {"BTP": (101.0, "pipeline")})
_b1 = {"AAA": [{"t": "2026-10-09", "c": 100.0}], "BBB": [{"t": "2026-10-09", "c": 50.0}], "QQQ": [{"t": "2026-10-09", "c": 600.0}]}
# v485 — la seduta del 12/10 si registra la SERA stessa (18:00 NY): le barre portano la chiusura confermata dalla
#   quotazione, come le produce brief.barre dopo la campana (il rifiuto delle non confermate e' nei gate v485)
_b2 = {"AAA": [{"t": "2026-10-12", "c": 110.0, "ufficiale": True}], "BBB": [{"t": "2026-10-12", "c": 45.0, "ufficiale": True}],
       "QQQ": [{"t": "2026-10-12", "c": 606.0, "ufficiale": True}]}
_r1 = NL.nuova_riga("2026-10-09", {"AAA": 10, "BBB": 20}, {"BTP": 10000}, _b1, 5000.0, _pat474, "giallo", None, _ALLE17)
# fra le due righe il CEO vende BBB e deposita 20.000 EUR: il TWR non deve vedere ne' l'uno ne' l'altro
_r2 = NL.nuova_riga("2026-10-12", {"AAA": 10}, {"BTP": 10000}, _b2, 25000.0, (1.25, "x", {"BTP": (101.5, "pipeline")}),
                    "arancione", _r1, _ALLE17)
check("v474 la riga salva i prezzi delle posizioni di oggi E di quelle della riga prima (la venduta resta prezzata)",
      _r2["prezzi"] == {"AAA": 110.0, "BBB": 45.0} and _r2["posizioni"] == {"AAA": 10} and _r2["qqq"] == 606.0
      and _r2["semaforo"] == "arancione" and _r2["prezzi_obbligazioni"]["BTP"] == {"prezzo": 101.5, "fonte": "pipeline"})
_tw = NL.twr([_r1, _r2])
_p0 = 2000 / 1.2 + 5000 + 10000 * 101.0 / 100
_p1 = 2000 / 1.25 + 5000 + 10000 * 101.5 / 100
check("v474 TWR: l'intervallo usa le posizioni registrate al suo INIZIO (AAA +10% e BBB -10% a pesi 1:1 = 0), "
      "non quelle di dopo (sarebbe +10%)",
      abs(_tw["libro"]) < 1e-12 and abs(_tw["qqq"] - 0.01) < 1e-12, str(_tw))
check("v474 TWR: il patrimonio usa la liquidita' di INIZIO intervallo: un deposito non e' rendimento; QQQ in euro col cambio",
      abs(_tw["patrimonio"] - (_p1 / _p0 - 1)) < 1e-12
      and abs(_tw["qqq_eur"] - ((606 / 1.25) / (600 / 1.2) - 1)) < 1e-12, str(_tw))
_r3 = dict(_r2, seduta="2026-10-13", prezzi={"AAA": None}, qqq=612.0, posizioni={"AAA": 10})
_r4 = dict(_r2, seduta="2026-10-14", prezzi={"AAA": 121.0}, qqq=618.0)
_tw2 = NL.twr([_r1, _r2, _r3, _r4])
check("v474 TWR: un prezzo mancante salta l'intervallo per il libro E per QQQ (stessi giorni), e lo si nomina",
      _tw2["intervalli"] == 1 and len(_tw2["saltati"]) == 2 and "manca il prezzo di AAA" in _tw2["saltati"][0]
      and abs(_tw2["qqq"] - 0.01) < 1e-12, str(_tw2))
with _tf474.TemporaryDirectory() as _dr474:
    _pr = _os474.path.join(_dr474, "reg.jsonl")
    _e_seduta = NL.registra(_r1, _pr, _ALLE11)
    _e_ok = NL.registra(_r1, _pr, _ALLE17)
    _e_dopp = NL.registra(_r1, _pr, _ALLE17)
    _e_vecchia = NL.registra(dict(_r1, seduta="2026-10-08"), _pr, _ALLE17)
    _e_noqqq = NL.registra(dict(_r2, qqq=None), _pr, _ALLE17)
    with open(_pr, "a", encoding="utf-8") as _fh:
        _fh.write("{rotta\n")
    _lr, _rotte = NL.leggi_registro(_pr)
    _ag = NL.aggiorna_registro(_b2, {"AAA": 10}, {"BTP": 10000}, 25000.0, (1.25, "x", {"BTP": (101.5, "pipeline")}),
                               "giallo", True, _dt474(2026, 10, 12, 18, 0, tzinfo=_NY474), _pr)
    _ag2 = NL.aggiorna_registro(_b2, {"AAA": 10}, {"BTP": 10000}, 25000.0, (1.25, "x", {"BTP": (101.5, "pipeline")}),
                                "giallo", True, _dt474(2026, 10, 12, 18, 5, tzinfo=_NY474), _pr)
check("v474 il registro NON si scrive durante la seduta, ne' due volte, ne' all'indietro, ne' senza QQQ",
      _e_seduta[0] is False and "seduta in corso" in _e_seduta[1] and _e_ok[0] is True and _e_dopp[0] is False
      and _e_vecchia[0] is False and _e_noqqq[0] is False, str((_e_seduta, _e_ok, _e_dopp, _e_vecchia, _e_noqqq)))
check("v474 una riga illeggibile si CONTA e si dichiara, non sparisce in silenzio",
      _rotte == 1 and len(_lr) == 1 and "1 riga del registro illeggibile" in "\n".join(NL.righe_registro(_ag)))
check("v474 aggiorna_registro scrive la seduta conclusa, confronta, e la seconda volta dice 'gia' registrata'",
      _ag["esito"].startswith("scritto") and _ag["twr"]["righe"] == 2 and abs(_ag["twr"]["libro"]) < 1e-12
      and "già registrata" in _ag2["esito"] and [u["semaforo"] for u in _ag["ultime"]] == ["giallo", "giallo"],
      str(_ag["esito"]) + " " + str(_ag2["esito"]))
check("v474 il colore precedente viene dal registro, dalla riga PRIMA della seduta di oggi",
      NL.precedente_semaforo({"ultime": [{"seduta": "2026-10-08", "semaforo": "verde"}, {"seduta": "2026-10-09", "semaforo": "giallo"}]},
                             "2026-10-09") == {"seduta": "2026-10-08", "colore": "verde"}
      and NL.precedente_semaforo({"ultime": []}, "2026-10-09") is None)
_rr474 = "\n".join(NL.righe_registro({"twr": _tw, "esito": None, "rotte": 0}))
check("v474 resa del registro: libro e patrimonio contro QQQ con la differenza, e le convenzioni del TWR dichiarate",
      "libro azionario in dollari 0,00% · QQQ +1,00% · differenza -1,00 punti" in _rr474
      and "patrimonio intero in euro" in _rr474 and "posizioni registrate al suo inizio" in _rr474
      and "1 intervallo," in _rr474, _rr474)
check("v474 senza cambio il patrimonio e' n.d. e il libro si confronta lo stesso",
      NL.twr([dict(_r1, eurusd=None), _r2])["patrimonio"] is None and NL.twr([dict(_r1, eurusd=None), _r2])["libro"] is not None)
check("v474 patrimonio_pipeline: cambio e prezzo del BTP dalla pipeline; senza riga il BTP resta AL CARICO, dichiarato",
      NL.patrimonio_pipeline({"updated_at": "x", "macro": {"markets": [{"key": "EURUSD=X", "value": "1.1204"}]},
                              "portfolio": [{"ticker": "BTP", "price": 101.69}]}, {"BTP": 100.0, "ALT": 99.0})
      == (1.1204, "pipeline, run x", {"BTP": (101.69, "pipeline"), "ALT": (99.0, "carico: la pipeline non ha il prezzo")})
      and NL.patrimonio_pipeline(None, {"BTP": 100.0})[0] is None)

# ---------------------------------------------------------------- il comando unico registra
_cm474 = {f: [a for _, a in AN.comandi(f)] for f in ("pre-market", "seduta", "after-hours", "chiuso")}
check("v474 il giro principale di numeri_libro porta --registra in ogni fase; il prezzo esteso no",
      all(any(x[0] == "numeri_libro.py" and "--sedute" in x and "--registra" in x for x in v) for v in _cm474.values())
      and all("--registra" not in x for v in _cm474.values() for x in v if "--esteso" in x), str(_cm474))
_t474, _ = AN.resa([], "## Cosa contiene la risposta\nx", registro_cambiato=True)
_t474n, _ = AN.resa([], "## Cosa contiene la risposta\nx", registro_cambiato=False)
check("v474 se il registro cambia il comando lo DICE (va committato), e se non cambia tace",
      "REGISTRO DELLA PERFORMANCE AGGIORNATO" in _t474 and "REGISTRO DELLA PERFORMANCE AGGIORNATO" not in _t474n
      and "impronta() != prima" in _corpo_di(Path(__file__).with_name("analisi.py").read_text(), "main"))

# ---------------------------------------------------------------- il piano per la liquidita'
import random as _rnd474
_g474 = _rnd474.Random(474)
_date474 = _giorni474("2026-10-09", 260)
_rq = {t: _g474.gauss(0, 0.01) for t in _date474}
_rl = {t: 2.0 * _rq[t] + _g474.gauss(0, 0.01) for t in _date474}
_rx = {t: 0.5 * _rq[t] + _g474.gauss(0, 0.015) for t in _date474}
_cs = ROT.conseguenze(_rl, _rl, _rq, 280000.0, 5600.0)
_cx = ROT.conseguenze(_rx, _rl, _rq, 280000.0, 5600.0)
_cn = ROT.conseguenze({t: -_rl[t] for t in _date474}, _rl, _rq, 280000.0, 5600.0)
_bx = ROT.beta_mercato({t: _rx[t] for t in sorted(_rx)[-250:]}, _rq)[0]
_bl = ROT.beta_mercato({t: _rl[t] for t in sorted(_rl)[-250:]}, _rq)[0]
check("v474 conseguenze: aggiungere al libro il libro stesso non cambia volatilita' ne' beta",
      abs(_cs["dvol"]) < 1e-9 and abs(_cs["dbeta"]) < 1e-9, str(_cs))
check("v474 conseguenze: il beta e' lineare nei pesi — la variazione e' peso x (beta del titolo - beta del libro), esatta",
      abs(_cx["dbeta"] - _cx["peso"] * (_bx - _bl)) < 1e-9 and abs(_cx["peso"] - 5600 / 285600) < 1e-12, str(_cx))
check("v474 conseguenze: chi va contro il libro abbassa la volatilita' piu' di chi lo diversifica soltanto",
      _cn["dvol"] < _cx["dvol"] < 0, f"{_cn['dvol']} {_cx['dvol']}")
check("v474 conseguenze: sotto 60 date comuni, o senza cambio, non e' una misura (un buco, v205)",
      ROT.conseguenze(dict(list(_rx.items())[:50]), _rl, _rq, 280000.0, 5600.0) is None
      and ROT.conseguenze(_rx, _rl, _rq, 280000.0, None) is None)
_vb = {"tk": "XX", "px": 100.0, "sma20": 99.0, "sma50": 98.0, "sma200": 90.0, "atr": 2.0, "pend50": 1.0, "corr_libro": 0.2,
       "supp": 95.0, "res": 104.0, "stato": "CANDIDATO", "trimestrale": {"data": "2026-10-20", "giorni": 11}}
_vd = ROT.voce_piano(_vb, "watchlist", _rx, _rl, _rq, 280000.0, 5600.0)
_vs = ROT.voce_piano({**_vb, "px": 92.0, "pend50": -0.5}, "watchlist", _rx, _rl, _rq, 280000.0, 5600.0)
_vv = ROT.voce_piano({**_vb, "sma200": 110.0}, "watchlist", _rx, _rl, _rq, 280000.0, 5600.0)
_vstop = ROT.voce_piano({**_vb, "supp": 101.0}, "watchlist", _rx, _rl, _rq, 280000.0, 5600.0)
check("v474 voce del piano: dentro la zona l'ingresso e' il prezzo di adesso, sotto e' il bordo della zona; "
      "perdita allo stop = unita' x (stop / ingresso - 1)",
      _vd["posizione"] == "dentro" and _vd["ingresso"] == 100.0 and abs(_vd["perdita_eur"] - 5000 * (95 / 100 - 1)) < 1e-9
      and _vs["posizione"] == "sotto" and abs(_vs["ingresso"] - 96.0) < 1e-9
      and abs(_vs["perdita_eur"] - 5000 * (95 / 96 - 1)) < 1e-9, str((_vd["ingresso"], _vs["ingresso"])))
check("v474 voce del piano: zona vuota = nessun ingresso inventato; uno stop sopra l'ingresso non da' una perdita",
      _vv["posizione"] == "zona vuota" and _vv["ingresso"] is None and _vv["perdita_eur"] is None
      and _vstop["perdita_eur"] is None and _vstop["ingresso"] == 100.0)
_pv474 = {"voci": [_vd, dict(_vd, tk="YY", gruppo="STESSA SCOMMESSA DEL LIBRO", corr=0.7,
                              conseguenze=dict(_vd["conseguenze"], dvol=0.2), trimestrale={"data": "2026-11-20", "giorni": 42}),
                   _vs, _vv],
          "liquidita": 59000.0, "patrimonio": {"azionario": 256921.0, "liquidita": 59000.0, "obbligazioni": 40676.0,
                                               "totale": 356597.0},
          "cambio": 1.1204, "fonte_cambio": "pipeline, run x", "qqq_assente": False}
_rp474 = ROT.righe_piano({"piano": _pv474})
_tp474 = "\n".join(_rp474)
_op = [r.split()[0] for r in _tp474.split("■ OPERABILI")[1].split("■ CON")[0].splitlines()[1:]]
check("v474 resa del piano: quota della liquidita' sul patrimonio, unita' dichiarata NON quantita' consigliata, quota azionaria",
      "59.000 € dichiarati in LIBRO.md, 16,5% del patrimonio" in _tp474 and "NON una quantità consigliata" in _tp474
      and "da 72,0% a 73,5%" in _tp474, _tp474[:600])
check("v474 resa del piano: operabili per riduzione della volatilita'; la stessa scommessa e' DICHIARATA, non vietata",
      _op == ["XX", "YY"] and "STESSA SCOMMESSA del libro (corr +0,70)" in _tp474
      and "nella stessa scommessa del libro (correlazione da 0,5 in su): YY" in _tp474, str(_op))
check("v474 resa del piano: avvisi col loro livello, zona vuota fra i senza livello, trimestrale vicina segnalata (14 giorni)",
      "avviso: CHIUSURA sopra 96,00" in _tp474 and "XX (zona vuota)" in _tp474
      and "trimestrale 2026-10-20 (11 g) ⚠ entro 14 giorni" in _tp474 and "2026-11-20 (42 g) ⚠" not in _tp474)
check("v474 resa del piano: senza cambio il patrimonio NON e' calcolabile e lo dice, invece di sommare dollari ed euro (v432)",
      ROT.righe_piano({"piano": {**_pv474, "patrimonio": None, "cambio": None}})[0].startswith(
          "PIANO PER LA LIQUIDITÀ — patrimonio NON calcolabile: cambio EUR/USD non letto"))
_racc474 = _corpo_di(_src_rot474 := Path(__file__).with_name("rotazione.py").read_text(), "raccogli")
check("v474 collegamento: la raccolta legge QQQ, il calendario di tutto l'universo, il patrimonio da numeri_libro, "
      "e il piano si stampa",
      '"QQQ"' in _racc474 and "submit(calendario_sicuro, tutti)" in _racc474
      and "numeri_libro.patrimonio_pipeline(" in _racc474 and "numeri_libro.patrimonio_eur(" in _racc474
      and "voce_piano(" in _racc474 and "righe_piano(o)" in _src_rot474.split("if __name__")[-1])

# ---------------------------------------------------------------- il libro e il formato
check("v474 il libro dichiara il riferimento QQQ e il registro; la regola nuova del giallo; la tabella delle decisioni",
      "## 0. OBIETTIVO E RIFERIMENTO" in _lib474 and "**QQQ (Nasdaq 100)**" in _lib474
      and "registro_performance.jsonl" in _lib474 and "## 1quinquies. DECISIONI APERTE" in _lib474)
_cl474 = AN.checklist()
check("v474 la checklist porta il piano per la liquidita' (7e), le decisioni aperte, il registro, e il giallo SENZA divieto",
      "7e." in _cl474 and "PIANO PER LA LIQUIDITÀ" in _cl474 and "DECISIONI APERTE" in _cl474
      and "registro della performance" in _cl474 and "nessun divieto" in _cl474.lower()
      and "in giallo\n   niente nuovi semiconduttori" not in _cl474 and "piano per la liquidità (09/10)" in _cl474)

# ============================ v476 — LIQUIDITA' E RICAVI NEGLI STRUMENTI ============================
# Lo stato si COSTRUISCE: i dati del giorno sono quelli di prima della correzione, e un check che
# li aspetta sarebbe verde per il caso invece che per la proprieta' (v425, v429).
_c476n = {"fcf_ttm": -87.6e6, "cashflow_al": "2026-06-30", "cassa": 27.763e6, "titoli_breve": 365.946e6,
          "liquidita": 393.709e6, "liquidita_base": "aggregato", "mesi_operativi": 77.8, "mesi_capex": 175.9}
_rc476 = SP.riga_cassa({"combustione": _c476n, "credito": {}})
check("v476 schede: l'autonomia ha la LIQUIDITA' come numeratore, con la sua base, e due denominatori dichiarati",
      "la liquidita' (contanti e titoli a breve termine) copre" in _rc476 and "di perdita operativa" in _rc476
      and "di investimenti" in _rc476 and "non si confrontano" in _rc476, _rc476)
check("v476 schede: oltre cinque anni non si stampa il numero (v389), e nessun importo esce (v404)",
      "oltre 5 anni" in _rc476 and "175" not in _rc476 and "77,8" not in _rc476
      and not any(x in _rc476 for x in ("393", "27,7", "365", "mld", "mln")), _rc476)
_rc476v = SP.riga_cassa({"combustione": {"fcf_ttm": -87.6e6, "cashflow_al": "2026-06-30", "cassa": 27.763e6,
                                         "mesi_operativi": 5.5, "mesi_capex": 12.4}, "credito": {}})
check("v476 schede: su uno snapshot precedente la cassa si dichiara come soli contanti",
      "la cassa (soli contanti" in _rc476v and "5,5 mesi" in _rc476v, _rc476v)
check("v476 la base 'solo_cassa' si dichiara, e senza nessun dato la liquidita' e' un buco",
      SP.liquidita_societa({"liquidita": 5.0, "liquidita_base": "solo_cassa", "cassa": 5.0})[2] == "la fonte riporta solo i contanti"
      and SP.liquidita_societa({}) == (None, None, None))
_fmt476, _u476 = SP.scala_importi([13.102e6, 12.008e6, 10.79e6, 7.088e6])
check("v476 la scala si sceglie sul blocco: i ricavi di RGTI non escono piu' '0,0 mld' (v447)",
      _u476 == "mln" and _fmt476(7.088e6) == "7,09", (_u476, _fmt476(7.088e6)))

# i ricavi: il caso RGTI — trimestri in salita, esercizio chiuso in calo
_r476 = {"tv": {"conto_trim": [
            {"trim": "2026-06-30", "ricavi": 5.138e6, "operativo": -28.062e6},
            {"trim": "2026-03-31", "ricavi": 4.4e6, "operativo": -25.951e6},
            {"trim": "2025-12-31", "ricavi": 1.868e6, "operativo": -22.597e6},
            {"trim": "2025-09-30", "ricavi": 1.947e6, "operativo": -20.549e6},
            {"trim": "2025-06-30", "ricavi": 1.801e6, "operativo": -19.882e6}]},
         "financials": [{"year": 2024, "revenue": 10.79e6}, {"year": 2025, "revenue": 7.088e6}]}
_rr476 = SP.riga_ricavi(_r476)
check("v476 ricavi: la variazione e' sullo stesso trimestre dell'anno prima, trovato per DATA",
      "+185,3% sullo stesso trimestre dell'anno prima" in _rr476 and "+16,8% sul trimestre precedente" in _rr476, _rr476)
check("v476 ricavi: quando trimestri ed esercizio puntano in versi opposti, la riga lo dice",
      "VERSI OPPOSTI" in _rr476 and "-34,3% sul 2024" in _rr476 and "perdita operativa AMPLIATA" in _rr476, _rr476)
_r476c = {"tv": {"conto_trim": [{"trim": "2026-06-30", "ricavi": 12.0}, {"trim": "2025-06-30", "ricavi": 10.0}]},
          "financials": [{"year": 2024, "revenue": 30.0}, {"year": 2025, "revenue": 40.0}]}
check("v476 ricavi: quando concordano non grida un disaccordo che non c'e'",
      "VERSI OPPOSTI" not in SP.riga_ricavi(_r476c) and "+20,0%" in SP.riga_ricavi(_r476c))
# ⚠ per DATA, mai per posizione: manca un trimestre, e il quarto elemento NON e' l'anno prima
_r476b = {"tv": {"conto_trim": [{"trim": "2026-06-30", "ricavi": 20.0}, {"trim": "2026-03-31", "ricavi": 18.0},
                                {"trim": "2025-09-30", "ricavi": 15.0}, {"trim": "2025-06-30", "ricavi": 10.0}]}}
check("v476 ricavi: con un trimestre mancante il confronto annuo resta sulla data giusta (v207, v393)",
      "+100,0% sullo stesso trimestre dell'anno prima" in SP.riga_ricavi(_r476b), SP.riga_ricavi(_r476b))
check("v476 ricavi: senza trimestri ne' esercizi la riga non esce, invece di uscire vuota",
      SP.riga_ricavi({}) is None)
_src_sp476 = Path(__file__).with_name("schede_progetto.py").read_text()
_src_rp476 = Path(__file__).with_name("rapporto.py").read_text()
_extra476 = _corpo_di(_src_rp476, "extra")
check("v476 collegamento: le schede stampano i ricavi, e il rapporto usa liquidita' e ricavi dalla lettura unica",
      # v514 — la tupla si e' allungata (riga_flottante): l'invariante e' che i ricavi ci siano, non la sua lunghezza
      "for f in (riga_ricavi, riga_cassa, riga_short" in _corpo_di(_src_sp476, "scheda")
      and "SP.liquidita_societa(cb)" in _extra476 and "SP.riga_ricavi(r)" in _extra476
      and 'cb.get("cassa")' not in _extra476 and "/1e9:.1f} mld" not in _extra476)

# ============================ v477 — INVESTIMENTI NON SEMPRE COSTRUZIONE, E GLI OBBLIGHI ============================
_c477 = {"fcf_ttm": -21749.4e6, "cashflow_al": "2026-06-30", "cassa": 1711.8e6, "titoli_breve": 736.2e6,
         "liquidita": 2448e6, "liquidita_base": "aggregato", "mesi_operativi": 1468.8, "mesi_capex": 1.4,
         "capex_impianti_ttm": -21.2e6, "capex_immateriali_ttm": -21708.2e6, "quota_immateriali_pct": 99.9,
         "investimenti_immateriali_prevalenti": True, "mesi_impianti": 1385.7,
         "dividendi_privilegiate_ttm": -952.3e6, "dividendi_privilegiate_ultimo_trim": -399.6e6,
         "dividendi_privilegiate_trimestri": 4, "mesi_obblighi": 30.2}
_rc477 = SP.riga_cassa({"combustione": _c477, "credito": {}})
check("v477 schede: gli investimenti fatti di attivita' immateriali si dichiarano, con l'autonomia sui soli impianti",
      "1,4 mesi di investimenti (⚠ il 99,9% sono acquisti di attivita' immateriali" in _rc477
      and "non e' un piano di costruzione" in _rc477 and "sui soli impianti oltre 5 anni" in _rc477, _rc477)
check("v477 schede: l'autonomia sulle due uscite (perdita piu' dividendi sulle privilegiate) col ritmo in salita",
      "30,2 mesi di perdita operativa piu' dividendi sulle privilegiate" in _rc477
      and "1,7 volte la media trimestrale" in _rc477 and "tre denominatori diversi, non si confrontano" in _rc477
      and not any(x in _rc477 for x in ("952", "399", "mld", "mln")), _rc477)
_rc477v = SP.riga_cassa({"combustione": {k: v for k, v in _c477.items() if k in (
    "fcf_ttm", "cashflow_al", "cassa", "titoli_breve", "liquidita", "liquidita_base", "mesi_operativi", "mesi_capex")},
    "credito": {}})
check("v477 schede: senza i campi nuovi la riga resta quella di prima, e non afferma una composizione",
      "immateriali" not in _rc477v and "privilegiate" not in _rc477v and "due denominatori diversi" in _rc477v, _rc477v)
_extra477 = _corpo_di(Path(__file__).with_name("rapporto.py").read_text(), "extra")
check("v477 rapporto: la composizione del capex e i dividendi sulle privilegiate sono nella riga CASSA",
      "capex_immateriali_ttm" in _extra477 and "dividendi_privilegiate_ttm" in _extra477
      and "investimenti_immateriali_prevalenti" in _extra477)

# ============================ v478 — IL TASSO EFFETTIVO DI OGGI NEL BRIEF ============================
# `fed_market.current_rate` e' la media MENSILE FEDFUNDS (3,75 a settembre) e il brief la chiamava
# "Fed Funds effettivo" con l'EFFR del giorno a 3,88. Lo stato si COSTRUISCE nei due versi.
def _mc478(macro):
    _t = _tf.mkdtemp()
    _os.makedirs(_os.path.join(_t, "data"))
    _js.dump({"updated_at": "2026-10-14T00:00:00Z", "macro": macro},
             open(_os.path.join(_t, "data", "data.json"), "w"))
    _r = brief.RADICE
    brief.RADICE = _t
    try:
        return brief.macro_dalla_pipeline()["serie"]
    finally:
        brief.RADICE = _r
_s478 = _mc478({"fed_market": {"current_rate": 3.75, "rate_date": "2026-09-01"},
                "fedwatch": {"effr": {"valore": 3.88, "data": "2026-10-09", "fonte": "NY Fed"}}})
_f478 = [s for s in _s478 if s["nome"].startswith("Fed Funds")]
check("v478 brief: con l'EFFR del giorno la riga e' quella, con la sua data e la fonte, e la media mensile non c'e'",
      len(_f478) == 1 and _f478[0]["valore"] == 3.88 and _f478[0]["data"] == "2026-10-09"
      and "EFFR del giorno" in _f478[0]["nome"] and "NY Fed" in (_f478[0]["nota"] or ""), str(_f478))
_s478b = _mc478({"fed_market": {"current_rate": 3.75, "rate_date": "2026-09-01"}})
_f478b = [s for s in _s478b if s["nome"].startswith("Fed Funds")]
check("v478 brief: senza l'EFFR la media mensile si NOMINA col suo mese e non si chiama effettivo",
      len(_f478b) == 1 and "MENSILE" in _f478b[0]["nome"] and "effettivo" not in _f478b[0]["nome"]
      and "settembre 2026" in (_f478b[0]["nota"] or "") and _f478b[0]["data"] is None, str(_f478b))

# ============================ v479 — LA LIQUIDITA' DELLA PAGINA E' QUELLA DEL LIBRO ============================
# config/portfolio_state.json (letto da pagina, pacchetto, conseguenze.py e stato_patrimoniale) e
# memoria/LIBRO.md §1 (letto da numeri_libro.py, rotazione.py e brief.py) annotano la STESSA
# dichiarazione del CEO. La prima e' rimasta a 10.000 € dell'08/08 mentre la seconda diceva
# ~59.000 €: la quota azionaria della pagina usciva circa 84% contro il 71% vero, cioe' il
# moltiplicatore che porta VaR, ES e drawdown dall'azionario al patrimonio (v432). Due copie dello
# stesso numero divergono in silenzio (v410, v439): il gate pretende che coincidano, e se il CEO ne
# aggiorna una il prossimo commit va rosso finche' non si allinea l'altra.
import brief as _b479
_liq_libro479 = _b479.leggi_libro()[1]
_liq_pagina479 = (_json.loads((_ROOT / "config" / "portfolio_state.json").read_text(encoding="utf-8"))
                  .get("cash") or {}).get("v")
check("v479 la liquidita' della pagina (portfolio_state.json) coincide con quella di LIBRO.md",
      isinstance(_liq_libro479, (int, float)) and isinstance(_liq_pagina479, (int, float))
      and abs(_liq_pagina479 - _liq_libro479) < 0.5,
      f"pagina {_liq_pagina479} contro LIBRO.md {_liq_libro479}")

# ============================ v480 — LA WATCHLIST HA DUE COPIE, E DEVONO DIRE GLI STESSI NOMI ============================
# config/ui_watchlist.json decide cosa SEGUE la pipeline (prezzi, target, revisioni, notizie);
# memoria/LIBRO.md §1bis decide cosa LEGGONO gli strumenti dell'analisi (brief, rotazione). Un nome
# scritto in una sola delle due e' seguito e mai letto, oppure letto senza target ne' revisioni — e
# non si rompe niente: la classe v479, una seconda copia che invecchia da sola. I riferimenti si
# riconoscono dalla FORMA del simbolo (v410), non da un elenco; il pavimento sui nomi trovati
# impedisce che il check passi perche' il parser non ha letto niente (v196).
import re as _re480
_ui480 = _json.loads((_ROOT / "config" / "ui_watchlist.json").read_text(encoding="utf-8"))
_pos480, _, _sorv480 = _b479.leggi_libro()
_posiz480 = {p["tk"] for p in _pos480}
_sv480 = {s["tk"] for s in _sorv480}
_resto480 = {t for t in _ui480
             if not _re480.search(r"(^\^|=[XF]$|-(USD|USDT|EUR)$)", t) and t not in _posiz480}
check("v480 ogni sorvegliato di LIBRO.md e' seguito dalla pipeline, e la pipeline non segue nomi che il libro non dichiara",
      len(_sv480) > 0 and _sv480 == _resto480,
      f"solo in ui_watchlist.json: {sorted(_resto480 - _sv480)} · solo in LIBRO.md: {sorted(_sv480 - _resto480)}")
check("v480 ogni posizione di LIBRO.md e' seguita dalla pipeline",
      len(_posiz480) > 0 and _posiz480 <= set(_ui480),
      f"posizioni non seguite: {sorted(_posiz480 - set(_ui480))}")

# ============================ v481-v482 — BILANCIO EVIDENZA POSIZIONI: IL BILANCIO DELL'EVIDENZA ============================
# v481 — decisione del CEO del 14/10/2026 (LIBRO.md §1sexies): si lascia correre, si vende per EVIDENZA.
# v482 — lo stesso giorno: "bisogna valutare l'insieme dei fattori macro news bilanci etc e non solo analisi
# tecnica". Le prove stanno nei DUE versi con la stessa soglia; il CONFLITTO (prezzo contro crescita) non e' una
# vendita. Lo stato si COSTRUISCE (v425, v429): oggi i nomi cadono in certi esiti, domani in altri, e un check sui
# dati del giorno sarebbe verde per il caso (v456).
import conseguenze as _C481, itertools as _it482
_s1sex = _lib474[_lib474.find("## 1sexies"):_lib474.find("\n## ", _lib474.find("## 1sexies") + 1)]
def _num481(rx):
    m = re.search(rx, _s1sex)
    return float(m.group(1).replace(",", ".")) if m else None
_dal_libro481 = {"media lunga": (_num481(r"sotto la media a \*\*(\d+)\*\* sedute"), NL.MEDIA_LUNGA),
                 "media breve": (_num481(r"media a \*\*(\d+)\*\* sotto quella a 200"), NL.MEDIA_BREVE),
                 "EPS a 90 giorni": (_num481(r"mossa di oltre il \*\*(\d+)%\*\*"), NL.SOGLIA_EPS_90),
                 "ricavi": (_num481(r"da \*\*\+(\d+)%\*\*"), NL.SOGLIA_RICAVI),
                 "bilancio corto": (_num481(r"meno di \*\*(\d+)\*\* mesi"), NL.AUTONOMIA_CORTA),
                 "bilancio solido": (_num481(r"da \*\*(\d+)\*\* mesi in su"), NL.AUTONOMIA_SOLIDA),
                 "aliquota": (_num481(r"imposta del \*\*(\d+)%\*\*"), _C481.ALIQUOTA * 100)}
check("v481-v482 le soglie della tenuta nel codice sono QUELLE di LIBRO.md §1sexies, lette dal libro",
      len(_s1sex) > 500 and all(a is not None and abs(a - b) < 1e-9 for a, b in _dal_libro481.values()),
      str(_dal_libro481))
check("v481-v482 ogni esito del codice e' nominato nel libro, e il libro porta le DUE decisioni del CEO parola per parola",
      all(f"**{e}**" in _s1sex for e in NL.ESITI) and "lasciar correre mu può portare a ottimi rendimenti" in _s1sex
      and "se ci sono margini di speculazione, ben venga" in _s1sex
      and "bisogna valutare l'insieme dei fattori macro news bilanci etc e non solo analisi" in _s1sex.replace("\n", " ")
      and "Media perché le avevo a 240" in _s1sex)

# --- tendenza: ROTTA = chiusura sotto la 200 E media 50 sotto la 200; la correzione non e' una rottura ---
_scende = [225 - i * 0.5 for i in range(250)]          # in discesa: media 50 ~113, media 200 ~150
_tz481 = {k: NL.tendenza(_barre474(v), _ALLE17) for k, v in (
    ("sale", _sale), ("sotto50", _sale[:-1] + [205.0]), ("sotto200", _sale[:-1] + [150.0]),
    ("scende", _scende), ("risale", _scende[:-1] + [160.0]), ("fra", _scende[:-1] + [130.0]),
    ("corta", _sale[:150]))}
check("v481 tendenza: intatta in salita, IN CORREZIONE sotto la 50, e un crollo sotto la 200 con la 50 sopra NON e' rotta",
      _tz481["sale"]["stato"] == "intatta" and _tz481["sotto50"]["stato"] == "in correzione"
      and _tz481["sotto200"]["stato"] == "in correzione" and not _tz481["sotto200"]["incrocio"],
      str({k: v["stato"] for k, v in _tz481.items()}))
check("v481 tendenza: ROTTA con la 50 sotto la 200 e la chiusura sotto la 200 (anche sopra la 50); sopra la 200 torna "
      "intatta e dichiara l'incrocio; sotto 200 sedute e' NON MISURABILE",
      _tz481["scende"]["stato"] == "rotta" and _tz481["fra"]["stato"] == "rotta" and _tz481["risale"]["stato"] == "intatta"
      and _tz481["risale"]["incrocio"] and _tz481["corta"]["stato"] == "non misurabile",
      str({k: v["stato"] for k, v in _tz481.items()}))
_oggi481 = _barre474(_scende[:-1] + [160.0, 120.0])
check("v481 tendenza: la barra della seduta in corso NON rompe la tendenza, la stessa barra a chiusura si'",
      NL.tendenza(_oggi481, _ALLE11)["stato"] == "intatta" and NL.tendenza(_oggi481, _ALLE11)["seduta"] == "2026-10-08"
      and NL.tendenza(_oggi481, _ALLE17)["stato"] == "rotta")

# --- le prove fondamentali: tre, ciascuna nei DUE versi con la stessa soglia; il verso dell'EPS dalla DIFFERENZA ---
def _riga481(su=5, giu=1, ora=2.0, prima=1.8, ric=(120.0, 100.0), comb=None, target=None):
    r = {"analisti": {"su_30g": su, "giu_30g": giu, "eps_ora": ora, "eps_90g_fa": prima}}
    if target is not None:
        r["analisti"].update({"target_mediana": target[0], "target_min": target[1], "target_max": target[2]})
    if ric:
        r["tv"] = {"conto_trim": [{"trim": "2026-06-30", "ricavi": ric[0]}, {"trim": "2025-06-30", "ricavi": ric[1]}]}
    if comb is not None:
        r["combustione"] = comb
    return r
_pf482 = lambda k, **kw: NL.prove_fondamentali(_riga481(**kw))[k]["verso"]
check("v482 stime: la perdita attesa che si ALLARGA oltre il 5% e' contro (CRWV -3,37 -> -4,33), che si RIDUCE e' a favore; "
      "dentro il 5% in mezzo (RGTI -0,2011 -> -0,206); un utile +7% a favore, -7% contro; i cambi di segno dal verso",
      _pf482("stime", ora=-4.33, prima=-3.37) == "contro" and _pf482("stime", ora=-0.3, prima=-0.5) == "favore"
      and _pf482("stime", ora=-0.206, prima=-0.2011) == "neutro" and _pf482("stime", ora=1.07, prima=1.0) == "favore"
      and _pf482("stime", ora=0.93, prima=1.0) == "contro" and _pf482("stime", ora=0.96, prima=1.0) == "neutro"
      and _pf482("stime", ora=-0.2, prima=0.5) == "contro" and _pf482("stime", ora=0.2, prima=-0.5) == "favore")
check("v482 revisioni: piu' tagli contro, piu' rialzi a favore, pari in mezzo; ricavi da +25% a favore, in calo contro, "
      "fra 0 e +25% in mezzo",
      _pf482("revisioni", su=1, giu=4) == "contro" and _pf482("revisioni", su=3, giu=1) == "favore"
      and _pf482("revisioni", su=2, giu=2) == "neutro" and _pf482("ricavi", ric=(130.0, 100.0)) == "favore"
      and _pf482("ricavi", ric=(125.0, 100.0)) == "favore" and _pf482("ricavi", ric=(124.0, 100.0)) == "neutro"
      and _pf482("ricavi", ric=(90.0, 100.0)) == "contro")
check("v482 una prova senza dati NON ha verso, mai 'neutro' (v406): stime, revisioni e ricavi mancanti; un nome che la "
      "pipeline non segue non ha nessuna prova fondamentale",
      _pf482("stime", prima=None) is None and _pf482("revisioni", su=None) is None and _pf482("ricavi", ric=None) is None
      and all(v["verso"] is None for v in NL.prove_fondamentali(None).values()))
_r481 = _riga481(ric=(130.0, 100.0))
_yoy481 = NL.prove_fondamentali(_r481)["ricavi"]["yoy"]
check("v481-v482 i ricavi della tenuta sono QUELLI delle schede: una funzione sola per la variazione sull'anno (v161)",
      _yoy481 is not None and abs(_yoy481 - SP.ultimo_trimestre(_r481)["yoy"]) < 1e-12
      and "+30,0% sullo stesso trimestre dell'anno prima" in SP.riga_ricavi(_r481)
      and "schede_progetto.ultimo_trimestre(" in _corpo_di(_src_nl, "prove_fondamentali")
      and "ultimo_trimestre(r)" in _corpo_di(Path(__file__).with_name("schede_progetto.py").read_text(), "riga_ricavi"))

# --- il bilancio: autofinanziato o autonomia sul denominatore che VINCOLA; gli immateriali non sono un cantiere (v477) ---
_pb482 = lambda **c: NL.prova_bilancio({"combustione": c})
_crwv482 = _pb482(fcf_ttm=-13.6e9, ocf_ttm=6.9e9, mesi_capex=3.2, liquidita=5.5e9, liquidita_base="aggregato")
_mstr482 = _pb482(fcf_ttm=-21.7e9, mesi_operativi=1462.3, mesi_capex=1.4, mesi_impianti=1392.2, mesi_obblighi=30.2,
                  investimenti_immateriali_prevalenti=True, quota_immateriali_pct=99.9, liquidita=2.4e9,
                  liquidita_base="aggregato", dividendi_privilegiate_ttm=-952.4e6, dividendi_privilegiate_ultimo_trim=-399.6e6)
check("v482 bilancio: CORTO sotto 12 mesi del denominatore che vincola (CRWV: investimenti, 3,2 mesi); SOLIDO chi si "
      "autofinanzia o da 24 mesi; in mezzo fra i due",
      _crwv482["verso"] == "contro" and _crwv482["denominatore"] == "investimenti" and abs(_crwv482["mesi"] - 3.2) < 1e-9
      and _pb482(fcf_ttm=5.0)["verso"] == "favore" and _pb482(fcf_ttm=5.0)["autofinanzia"]
      and _pb482(fcf_ttm=-1.0, mesi_operativi=77.8, mesi_capex=175.9)["verso"] == "favore"
      and _pb482(fcf_ttm=-1.0, mesi_operativi=18.0)["verso"] == "neutro"
      and _pb482(fcf_ttm=-1.0, mesi_operativi=11.9)["verso"] == "contro" and _pb482(fcf_ttm=-1.0, mesi_operativi=24.0)["verso"] == "favore",
      str(_crwv482))
check("v482 bilancio: su chi COMPRA attivita' immateriali (MSTR) gli investimenti contano sui soli impianti, mai sul "
      "totale (v477); vince la perdita piu' dividendi, col ritmo dell'ultimo trimestre dichiarato",
      _mstr482["verso"] == "favore" and _mstr482["denominatore"].startswith("perdita operativa più dividendi")
      and abs(_mstr482["mesi"] - 30.2) < 1e-9 and _mstr482["ritmo_dividendi"] is not None
      and abs(_mstr482["ritmo_dividendi"] - SP.ritmo_dividendi({"dividendi_privilegiate_ttm": -952.4e6,
                                                                  "dividendi_privilegiate_ultimo_trim": -399.6e6})) < 1e-12,
      str(_mstr482))
check("v482 bilancio: senza flusso di cassa, o chi brucia senza nessuna autonomia, NON ha verso; il ritmo dei dividendi e' "
      "una lettura sola con le schede (v161)",
      _pb482()["verso"] is None and _pb482(fcf_ttm=-1.0)["verso"] is None
      and "schede_progetto.ritmo_dividendi(" in _corpo_di(_src_nl, "prova_bilancio")
      and "ritmo_dividendi(c)" in _corpo_di(Path(__file__).with_name("schede_progetto.py").read_text(), "riga_cassa"))

# --- macro del nome: semaforo arancione/rosso, oppure chi brucia cassa col credito acceso; nessun verso a favore ---
_sem481 = lambda col="giallo", cred="acceso", minimo=False: {"colore": col, "minimo": minimo,
                                                             "famiglie": {"credito": {"stato": cred}}}
_mn481 = lambda fcf, sem: NL.macro_nome(fcf, sem)["stato"]
check("v481 macro: chi brucia cassa col credito acceso e' ACCESA, chi si autofinanzia no; in arancione o rosso e' accesa "
      "per tutti",
      _mn481(-1.0, _sem481()) == "acceso" and _mn481(1.0, _sem481()) == "spento"
      and _mn481(1.0, _sem481("arancione", "spento")) == "acceso" and _mn481(1.0, _sem481("rosso", "spento")) == "acceso"
      and _mn481(-1.0, _sem481(cred="spento")) == "spento")
check("v481 macro: flusso di cassa ignoto col credito acceso, credito non misurato, semaforo MINIMO o assente = NON "
      "MISURABILE, mai spenta",
      _mn481(None, _sem481()) == "non misurabile" and _mn481(-1.0, _sem481(cred="non misurabile")) == "non misurabile"
      and _mn481(1.0, _sem481(minimo=True)) == "non misurabile" and _mn481(1.0, None) == "non misurabile"
      and _mn481(None, _sem481(cred="spento")) == "spento")

# --- l'esito: QUALI prove, non quante (v200). Il CONFLITTO e' prezzo contro crescita, e non e' una vendita ---
_re482 = NL.regola_esito
check("v482 esito: il caso CRWV — tendenza rotta, perdita attesa allargata, bilancio corto e macro accesa, MA ricavi "
      "raddoppiati — e' CONFLITTO, non VENDITA; il caso AMD a 170 (rotta, crescita a favore, nient'altro) idem",
      _re482({"tendenza": "contro", "stime": "contro", "revisioni": "favore", "ricavi": "favore", "bilancio": "contro",
              "macro": "contro"}) == NL.CONFLITTO
      and _re482({"tendenza": "contro", "stime": "favore", "ricavi": "favore", "bilancio": "favore", "macro": "neutro"}) == NL.CONFLITTO)
check("v482 esito: VENDITA solo con l'evidenza tutta da una parte — rotta + un'altra prova contro e NESSUNA crescita a "
      "favore; un bilancio solido da solo non apre un conflitto",
      _re482({"tendenza": "contro", "revisioni": "contro", "ricavi": "neutro", "bilancio": "favore"}) == "EVIDENZA CONTRARIA FORTE"
      and _re482({"tendenza": "contro", "macro": "contro"}) == "EVIDENZA CONTRARIA FORTE"
      and _re482({"tendenza": "contro"}) == "IN OSSERVAZIONE"
      and _re482({"tendenza": "contro", "bilancio": "favore"}) == "IN OSSERVAZIONE"
      and _re482({"tendenza": "neutro", "macro": "contro", "stime": "favore"}) == "IN OSSERVAZIONE"
      and _re482({"tendenza": "favore", "stime": "favore"}) == "EVIDENZA NON CONTRARIA"
      and _re482({"tendenza": "neutro"}) == "EVIDENZA NON CONTRARIA")
# le proprieta' su TUTTE le combinazioni (3^5 x 2): una regola sbagliata non le soddisfa per caso (v326)
_ordine482 = {"favore": 0, "neutro": 1, "contro": 2}
_tutte482 = [dict(zip(NL.PROVE, c)) for c in _it482.product(*(NL.VERSI_POSSIBILI[k] for k in NL.PROVE))]
def _peggiora482(v):
    for k in NL.PROVE:
        for w in NL.VERSI_POSSIBILI[k]:
            if _ordine482[w] > _ordine482[v[k]]:
                yield {**v, k: w}
_viol482 = []
for _v in _tutte482:
    _e = _re482(_v)
    _rotta, _crescita = _v["tendenza"] == "contro", any(_v[k] == "favore" for k in NL.CRESCITA)
    _altre = any(_v[k] == "contro" for k in NL.PROVE if k != "tendenza")
    if (_e == NL.CONFLITTO) != (_rotta and _crescita):
        _viol482.append(("conflitto", _v))
    if (_e == "EVIDENZA CONTRARIA FORTE") != (_rotta and _altre and not _crescita):
        _viol482.append(("vendita", _v))
    if (_e == "EVIDENZA NON CONTRARIA") != (not any(x == "contro" for x in _v.values())):
        _viol482.append(("correre", _v))
    if _e == "EVIDENZA CONTRARIA FORTE" and any(_re482(w) != "EVIDENZA CONTRARIA FORTE" for w in _peggiora482(_v)):
        _viol482.append(("peggiorare toglie la vendita", _v))
check("v482 esito su TUTTE le " + str(len(_tutte482)) + " combinazioni: CONFLITTO se e solo se rotta con crescita a favore; "
      "VENDITA se e solo se rotta, un'altra contro e nessuna crescita; EVIDENZA NON CONTRARIA se e solo se nessuna contro; e "
      "peggiorare una prova non toglie mai una vendita",
      # v498 — RIAGGANCIATO, non zittito: pretendeva 486 (3^5 x 2), cioe' il NUMERO delle famiglie di oggi, ed e'
      #   andato rosso quando il CEO ha aggiunto il CDS (3^6 x 2 = 1458). L'invariante e' che le combinazioni siano
      #   TUTTE: il prodotto dei versi possibili di ogni prova, qualunque sia il numero delle prove
      len(_tutte482) == math.prod(len(NL.VERSI_POSSIBILI[k]) for k in NL.PROVE) and len(_tutte482) >= 486
      and not _viol482, str(_viol482[:3]))

# --- PROVVISORIO: un dato mancante che potrebbe cambiare l'esito si dichiara, coi possibili (era il MINIMO v481) ---
_eb482 = lambda **v: NL.esito_bilancio({k: {"verso": v.get(k)} for k in NL.PROVE})
_skhy482 = _eb482(revisioni="favore", ricavi="favore", bilancio="favore", macro="neutro")
check("v482 provvisorio: la tendenza non misurata (SKHY, 66 sedute) con la crescita a favore lascia correre DICHIARANDO "
      "che col dato potrebbe essere CONFLITTO; tutto misurato non e' provvisorio; nulla misurato e' NON MISURABILE",
      _skhy482["esito"] == "EVIDENZA NON CONTRARIA" and _skhy482["provvisorio"] and NL.CONFLITTO in _skhy482["possibili"]
      and "tendenza" in _skhy482["ignoti"]
      # v498 — «tutto misurato» comprende il CDS: la prova che il CEO ha aggiunto il 17/10/2026
      and not _eb482(tendenza="favore", stime="favore", revisioni="favore", ricavi="favore", bilancio="favore",
                     macro="neutro", cds="neutro")["provvisorio"]
      and _eb482()["esito"] == "NON MISURABILE", str(_skhy482))
_viol482p = []
for _v in _tutte482[::7]:
    for _n in range(1, 4):
        for _ign in _it482.combinations(NL.PROVE, _n):
            _noti = {k: x for k, x in _v.items() if k not in _ign}
            _r = NL.esito_bilancio({k: {"verso": _noti.get(k)} for k in NL.PROVE})
            _compl = {_re482({**_noti, **dict(zip(_ign, c))}) for c in _it482.product(*(NL.VERSI_POSSIBILI[k] for k in _ign))}
            if _compl != {_r["esito"], *_r["possibili"]} or _r["provvisorio"] != (len(_compl) > 1):
                _viol482p.append((_ign, _v))
check("v482 provvisorio: l'esito dichiarato e i possibili sono ESATTAMENTE gli esiti di ogni completamento dei dati "
      "mancanti, mai uno in meno (v474: nessun esito definitivo che un dato mancante cambierebbe)",
      not _viol482p, str(_viol482p[:2]))

# --- l'interesse composto: il pareggio fiscale e' il calo che ridà le stesse azioni dopo l'imposta ---
_pf481 = NL.pareggio_fiscale(953.19, 87.63, 70)
_netto481 = 953.19 - _C481.ALIQUOTA * (953.19 - 87.63)
check("v481 pareggio fiscale: vendere e ricomprare dopo un calo pari al pareggio ridà le STESSE azioni; imposta = "
      "aliquota x plusvalenza; in perdita nessun pareggio e la minusvalenza si dichiara",
      abs(_netto481 / (953.19 * (1 - _pf481["pareggio_pct"] / 100)) - 1) < 1e-12
      and abs(_pf481["imposta"] - _C481.ALIQUOTA * 70 * (953.19 - 87.63)) < 1e-9 and 23.5 < _pf481["pareggio_pct"] < 23.7
      and NL.pareggio_fiscale(77.81, 97.199, 105)["pareggio_pct"] is None
      and abs(NL.pareggio_fiscale(77.81, 97.199, 105)["minus"] - 105 * (97.199 - 77.81)) < 1e-9
      and NL.pareggio_fiscale(None, 10.0, 5) is None)
check("v481 l'aliquota e' un FATTO che vive in conseguenze.py: nessuna copia del numero in numeri_libro",
      "conseguenze.ALIQUOTA" in _corpo_di(_src_nl, "pareggio_fiscale") and "0.26" not in _src_nl)

# --- la media: il caso di AMD reso aritmetica, su un'unita' di calcolo e con le funzioni degli ingressi ---
_rt482 = {f"2026-{m:02d}-{g:02d}": 0.01 * ((m * 31 + g) % 7 - 3) for m in range(1, 10) for g in range(1, 29)}
_rl482 = {t: 0.6 * x + 0.004 * ((i % 5) - 2) for i, (t, x) in enumerate(sorted(_rt482.items()))}
_rq482 = {t: 0.4 * x + 0.002 * ((i % 3) - 1) for i, (t, x) in enumerate(sorted(_rt482.items()))}
_ma482 = NL.media_aritmetica(77.81, 97.199, 105, 0.029, 270_000.0, 1.12, _rt482, _rl482, _rq482, 26)
check("v482 media: azioni INTERE nell'unita' (n x prezzo <= unita' < (n+1) x prezzo), carico nuovo = media ponderata, "
      "fra il prezzo e il carico; il rialzo per tornare al carico si accorcia e il peso sale",
      _ma482 is not None and not _ma482.get("errore")
      and _ma482["azioni"] * 77.81 <= ROT.UNITA_EUR * 1.12 < (_ma482["azioni"] + 1) * 77.81
      and abs((105 + _ma482["azioni"]) * _ma482["carico_dopo"] - (105 * 97.199 + _ma482["azioni"] * 77.81)) < 1e-6
      and 77.81 < _ma482["carico_dopo"] < 97.199 and _ma482["rientro_dopo"] < _ma482["rientro_prima"]
      and abs(_ma482["rientro_prima"] - (97.199 / 77.81 - 1) * 100) < 1e-9
      and _ma482["peso_dopo"] > _ma482["peso_prima"] and _ma482["conseguenze"] is not None, str(_ma482))
check("v482 media: solo per le posizioni IN PERDITA; senza cambio lo dice invece di inventare l'unita' in dollari; "
      "un'azione che costa piu' dell'unita' si dichiara",
      NL.media_aritmetica(953.19, 87.63, 70, 0.2, 270_000.0, 1.12) is None
      and "cambio" in NL.media_aritmetica(77.81, 97.199, 105, 0.03, 270_000.0, None)["errore"]
      and "costa più" in NL.media_aritmetica(9000.0, 9500.0, 1, 0.03, 270_000.0, 1.12)["errore"])
check("v482 media: unita' e conseguenze vengono da rotazione — UNITA_EUR e conseguenze() — e numeri_libro non ne tiene "
      "una copia (una derivazione sola, v161)",
      "rotazione.UNITA_EUR" in _corpo_di(_src_nl, "media_aritmetica")
      and "rotazione.conseguenze(" in _corpo_di(_src_nl, "media_aritmetica") and "5000" not in _src_nl
      and _ma482["conseguenze"] == ROT.conseguenze(_rt482, _rl482, _rq482, 270_000.0, _ma482["spesa"]))

# --- il blocco: ordine per urgenza, decisioni gia' prese contro proposte, conflitti, vendite aperte da ridiscutere ---
_comb_brucia482 = {"fcf_ttm": -1.0, "mesi_capex": 3.0, "liquidita": 1.0, "liquidita_base": "aggregato"}
_bt481 = {"AAA": _barre474(_scende), "BBB": _barre474(_sale), "CCC": _barre474(_sale), "DDD": _barre474(_scende),
          "EEE": _barre474(_scende)}
_vend482 = dict(su=0, giu=4, ora=1.0, prima=1.0, ric=(100.0, 100.0))     # rotta + tagli, nessuna crescita: VENDITA
_rt481 = {"AAA": _riga481(**_vend482), "BBB": _riga481(), "CCC": _riga481(), "DDD": _riga481(**_vend482),
          "EEE": _riga481(su=1, giu=1, ora=1.0, prima=1.0, ric=(150.0, 100.0), comb=_comb_brucia482)}
_dec481 = [{"tk": "AAA", "aperta": True, "verso": "vendita"}, {"tk": "CCC", "aperta": True, "verso": "vendita"},
           {"tk": "BBB", "aperta": False, "verso": "vendita"}, {"tk": "EEE", "aperta": True, "verso": "vendita"}]
_px481 = {k: 100.0 for k in _bt481}
_tn481 = NL.tenuta_posizioni(["BBB", "CCC", "AAA", "DDD", "EEE"], _bt481, _rt481, _sem481(), _px481,
                             {**{k: 50.0 for k in _bt481}, "EEE": 120.0}, {k: 10 for k in _bt481},
                             {"AAA": 0.1, "BBB": 0.2, "CCC": 0.4, "DDD": 0.2, "EEE": 0.1}, _ALLE17, _dec481,
                             {"fx": 1.12, "valore": 5000.0, "rlibro": {}, "rqqq": {}, "rend": {}, "trim": {"EEE": 5}})
_rtn481 = "\n".join(NL.righe_tenuta(_tn481))
check("v481-v482 blocco: in ordine di URGENZA e poi di peso; una vendita gia' aperta si distingue da una da PROPORRE al CEO",
      [r["tk"] for r in _tn481["righe"]] == ["DDD", "AAA", "EEE", "CCC", "BBB"]
      and "con la decisione già aperta (blocco DECISIONI APERTE): AAA" in _rtn481
      and "EVIDENZA CONTRARIA FORTE SENZA decisione aperta: DDD — si PROPONE al CEO" in _rtn481, _rtn481[-900:])
check("v482 blocco: il CONFLITTO si nomina e si lascia al CEO; una vendita APERTA su un nome in conflitto o da lasciar "
      "correre e' una premessa da ridiscutere; una decisione chiusa non conta",
      _tn481["righe"][2]["esito"] == NL.CONFLITTO and f"{NL.CONFLITTO}: EEE" in _rtn481
      and "vendita APERTA che la regola non sostiene da sola: EEE (CONFLITTO — DA VALUTARE), CCC (EVIDENZA NON CONTRARIA)" in _rtn481
      and "BBB (" not in _rtn481.split("non sostiene da sola")[-1])
_riga_eee482 = _rtn481[_rtn481.find("  EEE"):_rtn481.find("  CCC")]
check("v482 resa: contro e a favore su righe proprie; macro e bilancio dello stesso canale dichiarati una prova; la media "
      "sulla posizione in perdita avverte della vendita aperta e della trimestrale vicina",
      "      contro: tendenza ROTTA" in _riga_eee482 and "bilancio CORTO" in _riga_eee482
      and "      a favore: ricavi +50,0%" in _riga_eee482 and "una prova, non due" in _riga_eee482
      and "      media (un'unità di calcolo, non una quantità)" in _riga_eee482
      and "c'è una vendita APERTA su questo nome" in _riga_eee482 and "trimestrale fra 5 giorni" in _riga_eee482,
      _riga_eee482)
check("v482 resa: le notizie si cercano NEI DUE VERSI (catalizzatori e fatti che rompono la tesi) ogni volta; imposta e "
      "pareggio dichiarano dollari e cambio di carico; la media si dichiara unita' di calcolo col caso AMD",
      "notizie: NON calcolate" in _rtn481 and "NEI DUE VERSI" in _rtn481 and "catalizzatori" in _rtn481
      and "il conto vero lo fa il broker in euro col cambio di carico" in _rtn481
      and "pareggio fiscale 13,0%" in _rtn481 and "§1sexies" in _rtn481.splitlines()[0]
      and "NON una quantità" in _rtn481 and "il caso di AMD" in _rtn481)
_rd482 = "\n".join(NL.righe_tenuta(NL.tenuta_posizioni(
    ["FFF"], {"FFF": _barre474(_scende)}, {"FFF": _riga481(ora=-4.33, prima=-3.37, su=3, giu=1, target=(147.5, 39.0, 278.0))},
    _sem481(), {"FFF": 100.0}, {"FFF": 120.0}, {"FFF": 10}, {"FFF": 1.0}, _ALLE17, None, None)))
_ch482 = NL.tendenza(_barre474(_scende), _ALLE17)["chiusura"]
check("v482 resa: stime e revisioni in versi opposti sono la stessa famiglia e si dichiara; il consenso esce come DISTANZA "
      "dalla chiusura e mai col valore del target, che sta nelle schede (v415); senza media dice che non e' calcolata",
      "puntano in versi opposti" in _rd482 and f"mediana {NL._sg((147.5 / _ch482 - 1) * 100)}% dalla chiusura" in _rd482
      and "147,5" not in _rd482 and "278" not in _rd482 and "aritmetica NON calcolata" in _rd482, _rd482)
_tn481_ar = NL.tenuta_posizioni(["BBB"], _bt481, _rt481, _sem481("arancione"), {"BBB": 100.0},
                                {"BBB": 120.0}, {"BBB": 10}, {"BBB": 1.0}, _ALLE17, None)
_rar481 = "\n".join(NL.righe_tenuta(_tn481_ar))
# v486 — RIAGGANCIATO, non zittito: pretendeva che in arancione «la sua reazione vale anche per i nomi da lasciar
#   correre», cioe' la regola che il CEO ha cambiato il 15/10 («non vendi sui ribassi ma sui massimi»). L'invariante
#   che resta e' il resto della riga: in arancione il colore entra nella tenuta come prova CONTRO, e si dice che non
#   e' una vendita — un colore che compare senza dire cosa comporta si legge come un ordine.
check("v481 resa: in arancione il colore e' una prova CONTRO e NON una vendita (v486); in perdita si dichiara la "
      "minusvalenza invece del pareggio; un libro vuoto lo dice",
      "semaforo arancione: è una prova CONTRO per ogni nome (famiglia macro), non una vendita" in _rar481
      and "vale anche per i nomi da lasciar correre" not in _rar481
      and "minusvalenza ~200 $" in _rar481 and _tn481_ar["righe"][0]["esito"] == "IN OSSERVAZIONE"
      and NL.righe_tenuta({"righe": []}) == ["BILANCIO EVIDENZA POSIZIONI: nessuna posizione azionaria"], _rar481)
_tn482_pv = NL.tenuta_posizioni(["GGG"], {"GGG": _barre474(_sale[:120])}, {"GGG": _riga481(prima=None)}, _sem481(),
                                {"GGG": 100.0}, {"GGG": 50.0}, {"GGG": 10}, {"GGG": 1.0}, _ALLE17, None)
_rpv482 = "\n".join(NL.righe_tenuta(_tn482_pv))
check("v482 resa: un esito PROVVISORIO si marca sulla riga coi possibili e si spiega in fondo; le prove non misurate si "
      "nominano",
      _tn482_pv["righe"][0]["provvisorio"] and "EVIDENZA NON CONTRARIA (PROVVISORIO: con i dati mancanti può essere" in _rpv482
      and "esito PROVVISORIO per GGG" in _rpv482 and "non misurate: tendenza NON MISURABILE" in _rpv482, _rpv482)

# --- collegamento (v399, v443): calcola produce la tenuta con decisioni e media, la sintesi la stampa ---
check("v481-v482 collegamento: calcola produce la tenuta di TUTTE le posizioni con le decisioni del libro e la media sulle "
      "serie degli ingressi; il cambio si legge una volta sola per tenuta e registro; la sintesi la stampa",
      "tenuta_posizioni(TK, B, righe_pipeline(pipe), out[\"semaforo\"]" in _calc474
      and "decisioni, media" in _calc474.split("tenuta_posizioni(")[1][:200]   # v489: segue «, pav)»
      and "rotazione.serie_libro(" in _calc474 and "rotazione.rendimenti_per_data(B[\"QQQ\"])" in _calc474
      and _calc474.count("patrimonio_pipeline(") == 1 and "cassa_eur, pat_pipe," in _calc474
      and "righe_tenuta(o[\"tenuta\"])" in _corpo_di(_src_nl, "sintesi"))

# --- la stessa regola sui sorvegliati: rotazione usa la STESSA funzione e la STESSA resa (v161) ---
_src_rot481 = Path(__file__).with_name("rotazione.py").read_text()
_racc481 = _corpo_di(_src_rot481, "raccogli")
check("v481-v482 collegamento: la raccolta calcola il semaforo sugli stessi dati e la tenuta di ogni sorvegliato con la "
      "funzione delle posizioni; SMH e i leader si scaricano sempre",
      '"tenuta": numeri_libro.valuta_tenuta(B.get(s["tk"]), pipe.get(s["tk"]), sem)' in _racc481
      and "numeri_libro.semaforo(B.get(\"SMH\")" in _racc481
      and '"SMH"}' in _racc481 and "set(numeri_libro.LEADER)" in _racc481
      and "riga_tenuta(t['tenuta'])" in _corpo_di(_src_rot481, "righe_ingresso")
      and "numeri_libro.riga_prove(v)" in _corpo_di(_src_rot481, "riga_tenuta")
      and "numeri_libro.etichetta_esito(v)" in _corpo_di(_src_rot481, "riga_tenuta"))
_v481 = NL.valuta_tenuta(_barre474(_scende), _riga481(**_vend482), _sem481(), _ALLE17)
_v482c = NL.valuta_tenuta(_barre474(_scende), _riga481(**{**_vend482, "ric": (150.0, 100.0)}), _sem481(), _ALLE17)
_o481 = {"watchlist": [_w473("SPEC", tenuta=_v481), _w473("OCCA", tenuta=_v482c)],
         "calendario": {"finestra": 45, "giorni_non_letti": []},
         "asof_target": "2026-10-09T15:44:12Z", "semaforo": {"colore": "giallo", "minimo": False}}
_rw481 = "\n".join(ROT.righe_watchlist(_o481))
check("v481-v482 resa dei sorvegliati: CONTRO l'evidenza e' speculativo, ammesso e dichiarato; un CONFLITTO e' il caso "
      "AMD visto da fuori; contro e a favore sulla stessa riga; l'intestazione porta il semaforo",
      "tenuta se fosse in portafoglio (LIBRO.md §1sexies): EVIDENZA CONTRARIA FORTE — un ingresso qui e' speculativo, "
      "CONTRO l'evidenza" in _rw481 and f"tenuta se fosse in portafoglio (LIBRO.md §1sexies): {NL.CONFLITTO}" in _rw481
      and "un'occasione (AMD" in _rw481 and "contro: tendenza ROTTA" in _rw481 and "a favore: ricavi +50,0%" in _rw481
      and "semaforo giallo sugli stessi dati" in _rw481 and set(ROT.LETTURA_INGRESSO) == set(NL.ESITI), _rw481[-1200:])

# --- il piano e il libro: niente vendite a fascia di prezzo, ricerca nei due versi, RGTI da ridiscutere ---
_fmt481 = (_ROOT / "memoria" / "FORMATO_ANALISI.md").read_text(encoding="utf-8")
_s6_481 = _fmt481[_fmt481.find("6. **Tenuta e piano**"):_fmt481.find("7. **Watchlist e rotazione**")]
check("v481-v482 il piano (FORMATO §6) porta il bilancio dell'evidenza, la ricerca nei due versi e la media, e NON ha "
      "piu' vendite a fascia di prezzo; il giallo non prende profitti per prezzo; il registro delle richieste porta le regole",
      "BILANCIO EVIDENZA POSIZIONI" in _s6_481 and "Niente vendite a fascia di prezzo" in _s6_481
      and "nei due versi" in _s6_481 and NL.CONFLITTO in _s6_481 and "aritmetica della media" in _s6_481
      and "compensando la plusvalenza" not in _s6_481
      and "Nessuna presa di profitto per prezzo" in NL.reazioni_libro(_lib474).get("giallo", "")
      # ⚠ v512 — una finestra FISSA di 2.000 caratteri invecchia a ogni voce che il registro guadagna (v409: una distanza
      #   non e' una proprieta'): si cerca dentro il registro intero, fino al titolo dopo
      and "tenuta delle posizioni" in _fmt481.split("Richieste del CEO rese strutturali")[1].split("\n## ")[0]
      and "bilancio dell'evidenza" in _fmt481.split("Richieste del CEO rese strutturali")[1].split("\n## ")[0])
_s5q482 = _lib474[_lib474.find("## 1quinquies"):_lib474.find("## 1sexies")]
check("v482 il libro non afferma piu' che la vendita di RGTI 'regge anche con la regola' — e lo stato delle decisioni NON "
      "si fissa qui: il 14/10 il CEO l'ha revocata, e un gate che pretendeva 'aperta' pinnava una decisione (v481)",
      "regge anche con la regola di tenuta" not in _s5q482)

# ============================ v483 — LE DECISIONI RIMANDATE DI PROPOSITO ============================
# Decisione del CEO del 14/10/2026 sulla media di CRWV: "per ora attendo i conti". Una decisione che aspetta un
# evento si dichiara (LIBRO.md §1quater, regola 4) e lo strumento la riporta a ogni analisi. Lo stato si COSTRUISCE:
# le rimandate del libro cambiano, e un gate che pretendesse CRWV pinnerebbe una decisione (la lezione v481).
_txt483 = (_tab474 + "\n**Rimandate di proposito** (§1quater): spiegazione\nche va a capo.\n\n"
           "- CRWV — la media dopo i conti\n- SKHY — l'ingresso dopo la quotazione piena\n\naltro testo\n"
           "- MU — fuori dalla lista\n## 2. ALTRO\n**Rimandate di proposito**\n- NVDA — fuori dalla sezione\n")
_rr483 = NL.leggi_rimandate(_txt483)
check("v483 le rimandate si leggono solo sotto il loro titoletto e dentro la sezione delle decisioni; la lista finisce alla "
      "prima riga vuota; sezione assente = None, nessuna = []",
      _rr483 == [{"tk": "CRWV", "testo": "la media dopo i conti"}, {"tk": "SKHY", "testo": "l'ingresso dopo la quotazione piena"}]
      and NL.leggi_rimandate("## 1. POSIZIONI\n- CRWV — x\n") is None and NL.leggi_rimandate(_tab474) == [],
      str(_rr483))
_cal483 = {"attesi": [{"tk": "CRWV", "data": "2026-11-09", "giorni": 26}, {"tk": "CRWV", "data": "2026-12-01", "giorni": 48}]}
_rrr483 = "\n".join(NL.righe_rimandate(_rr483, _cal483))
check("v483 ogni rimandata esce con la PRIMA trimestrale dichiarata dalla fonte; senza data nella finestra lo dice e non e' "
      "'nessuna uscita'; senza rimandate il blocco tace, senza sezione lo dichiara",
      "CRWV — la media dopo i conti · prima trimestrale 2026-11-09 (26 g)" in _rrr483 and "2026-12-01" not in _rrr483
      and "SKHY — l'ingresso dopo la quotazione piena · nessuna trimestrale dichiarata dalla fonte nei 45 giorni" in _rrr483
      and NL.righe_rimandate([], _cal483) == [] and "NON trovata" in NL.righe_rimandate(None, _cal483)[0], _rrr483)
_o483 = {"rischio": {"vol_ann": 0.4, "var95": 0.03, "es95": 0.04, "scommesse_eff": 2.0, "mcr": {}, "n_sedute": 250,
                     "beta_libro": {"QQQ": (2.0, 0.8)}},
         "bench": {"QQQ": 0.01, "SMH": 0.02, "SPY": 0.005, "RSP": 0.0}, "inizio": "2026-10-12", "fine": "2026-10-13",
         "sedute": 1, "tot_usd": 270000.0, "ret_libro": 0.01, "pnl_libro": 2700.0, "ret_21": 0.05,
         "bench_21": {"SMH": 0.03, "QQQ": 0.02}, "esclusi_matrice": [], "titoli": [], "stress": {},
         "decisioni": [], "rimandate": _rr483, "calendario": _cal483}
_sint483 = NL.sintesi(_o483)
check("v483 collegamento: calcola legge le rimandate dal libro, e la sintesi le STAMPA — provato eseguendola, non "
      "leggendo il sorgente: un ramo spento che contiene la chiamata passerebbe (v234)",
      'out["rimandate"] = leggi_rimandate()' in _calc474 and "RIMANDATE DI PROPOSITO" in _sint483
      and "CRWV — la media dopo i conti · prima trimestrale 2026-11-09" in _sint483, _sint483[-400:])
_rr483_lib = NL.leggi_rimandate(_lib474)
check("v483 il libro vero si legge: la sezione delle decisioni c'e', e ogni rimandata ha un ticker e un testo (lo stato "
      "delle decisioni non si fissa qui: lo decide il CEO)",
      _rr483_lib is not None and all(r["tk"].isupper() and len(r["testo"]) > 5 for r in _rr483_lib), str(_rr483_lib))


# ============================ v484 — PIANO DI RIDUZIONE, SALVAVITA, SCADENZE DEI CONFLITTI ============================
# Decisioni del CEO del 14/10/2026, sera: «1 tra b e c» (il gradino dell'arancione in proporzione al rischio), «2a»
# (il salvavita a -30% dal massimo dell'azionario), «3a» (ogni CONFLITTO si decide ai conti, con l'esame scritto prima),
# «4b» (il rallentamento della crescita non e' una prova: nessun codice). Lo stato si COSTRUISCE: libro, rischio e
# registro di oggi cambiano, e un gate che leggesse i dati del giorno sarebbe verde per il caso (v429). Le proprieta'
# sono quelle che una formula sbagliata non soddisfa per caso (v326): somma, proporzionalita', tetto, verso dell'imposta.
import copy as _cp484

# --- l'elenco dei semiconduttori si legge dal libro; senza la riga e' None, che si dichiara (v406) ---
_semi484 = NL.semiconduttori_libro(_lib474)
check("v484 l'elenco dei semiconduttori si legge da LIBRO.md §1ter (riga in grassetto, nomi dopo i due punti); senza la "
      "riga e' None, non una lista vuota; la riga sta dentro §1ter e non altrove",
      bool(_semi484) and all(re.fullmatch(r"[A-Z][A-Z0-9\-]*", t) for t in _semi484)
      and NL.semiconduttori_libro("## 1ter. X\n**I semiconduttori del libro** (a, b): MU, NVDA. Altro.\n## 2. Y\n") == ["MU", "NVDA"]
      and NL.semiconduttori_libro("## 1ter. X\nniente\n## 2. Y\n**I semiconduttori del libro** (a): MU.\n") is None,
      str(_semi484))

# --- il piano: un terzo, in proporzione al rischio; fuori matrice per peso; mai oltre la posizione ---
_val484 = {"AAA": 600.0, "BBB": 300.0, "CCC": 100.0, "DDD": 50.0, "FUO": 400.0}
_qty484 = {"AAA": 60, "BBB": 30, "CCC": 10, "DDD": 5, "FUO": 40}
_px484 = {k: 10.0 for k in _val484}
_pmc484 = {"AAA": 5.0, "BBB": 12.0, "CCC": 2.0, "DDD": 10.0, "FUO": 1.0}
_mcr484 = {"AAA": 0.50, "BBB": 0.20, "CCC": 0.05, "FUO": 0.25}            # DDD fuori matrice: senza misura
_p484 = NL.piano_riduzione(["AAA", "BBB", "CCC", "DDD"], _val484, _qty484, _px484, _pmc484, _mcr484)
_r484 = {r["tk"]: r for r in _p484["righe"]}
_quota_ok = abs(sum(r["teorico"] for r in _p484["righe"]) - (600 + 300 + 100 + 50) / 3) < 1e-6
_prop_ok = all(abs(_r484[t]["teorico"] / _mcr484[t] - _r484["AAA"]["teorico"] / _mcr484["AAA"]) < 1e-6 for t in ("BBB", "CCC"))
check("v484 piano: il gradino vale UN TERZO dei semiconduttori presenti; fra quelli misurati si ripartisce in PROPORZIONE "
      "AL RISCHIO (venduto/contributo costante); chi e' fuori matrice si taglia per PESO; chi non e' nell'elenco resta fuori "
      "e si nomina",
      _quota_ok and _prop_ok and _r484["DDD"]["per_peso"] and abs(_r484["DDD"]["teorico"] - 50 / 3) < 1e-9
      and _p484["fuori_piano"] == ["FUO"] and _p484["fuori_elenco"] == [],
      str({t: round(r["teorico"], 3) for t, r in _r484.items()}))
check("v484 piano «tra b e c»: chi porta piu' rischio di quanto pesa si taglia di PIU' di un terzo, chi ne porta meno di "
      "MENO — fra i soli MU e AMD (b) e un terzo di ciascuno (c)",
      _r484["AAA"]["teorico"] / _val484["AAA"] > 1 / 3 > _r484["BBB"]["teorico"] / _val484["BBB"]
      and _r484["CCC"]["teorico"] / _val484["CCC"] < 1 / 3,
      str({t: round(r["teorico"] / _val484[t], 3) for t, r in _r484.items()}))
check("v484 piano: azioni INTERE, le piu' vicine; l'imposta solo sulla plusvalenza delle azioni vendute (aliquota di "
      "conseguenze.py), una posizione in perdita porta la minusvalenza e nessuna imposta",
      _r484["AAA"]["azioni"] == 22 and _r484["BBB"]["azioni"] == 9 and _r484["CCC"]["azioni"] == 2
      and abs(_r484["AAA"]["imposta"] - _C.ALIQUOTA * 22 * 5) < 1e-9 and _r484["BBB"]["imposta"] == 0
      and abs(_r484["BBB"]["minus"] - 18) < 1e-9 and abs(_p484["venduto"] - sum(r["azioni"] * 10 for r in _p484["righe"])) < 1e-9,
      str({t: (r["azioni"], round(r["imposta"], 2), r["minus"]) for t, r in _r484.items()}))
_cap484 = NL.piano_riduzione(["XXX", "YYY"], {"XXX": 30.0, "YYY": 970.0}, {"XXX": 3, "YYY": 97},
                              {"XXX": 10.0, "YYY": 10.0}, {"XXX": 1.0, "YYY": 1.0}, {"XXX": 0.9, "YYY": 0.1})
_rc484 = {r["tk"]: r for r in _cap484["righe"]}
_nul484 = NL.piano_riduzione(["P", "Z"], {"P": 100.0, "Z": 500.0}, {"P": 10, "Z": 50}, {"P": 10.0, "Z": 10.0},
                             {"P": 1.0, "Z": 1.0}, {"P": 0.5, "Z": -0.1})
check("v484 piano: un nome non si vende OLTRE la posizione e l'eccedenza va agli altri; un contributo al rischio nullo o "
      "negativo non si vende; quello che non trova posto si DICHIARA, non sparisce",
      _rc484["XXX"]["azioni"] == 3 and abs(_rc484["YYY"]["teorico"] - (1000 / 3 - 30)) < 1e-6 and not _cap484["non_ripartito"]
      and _nul484["righe"][1]["nullo"] and _nul484["righe"][1]["azioni"] == 0
      and abs(_nul484["non_ripartito"] - 100) < 1e-6,
      str((_rc484, _nul484["non_ripartito"])))
_rng484 = np.random.default_rng(484)
_R484 = _rng484.normal(0, 0.02, (250, 2))
_pr484 = NL.piano_riduzione(["A1", "A2"], {"A1": 700.0, "A2": 300.0}, {"A1": 70, "A2": 30}, {"A1": 10.0, "A2": 10.0},
                            {"A1": 5.0, "A2": 5.0}, {"A1": 0.6, "A2": 0.4}, _R484, ["A1", "A2"])
_C484 = np.cov(_R484, rowvar=False) * 252
_v0 = np.array([700.0, 300.0])
check("v484 piano: il rischio prima e' sqrt(v'Cv) annuo sulla stessa matrice (rifatto qui in modo indipendente), e dopo "
      "la vendita e' minore; senza rendimenti il rischio non si calcola (None)",
      abs(_pr484["rischio"]["prima"] - math.sqrt(_v0 @ _C484 @ _v0)) < 1e-9
      and _pr484["rischio"]["dopo"] < _pr484["rischio"]["prima"] and _p484["rischio"] is None)
# v543 — 14/11/2026: il CEO elimina il salvavita e il suo gradino («andiamo in ottica di analisi finanziaria non
#   regole rigide»). Il piano in parole non esiste piu' (v486 pretendeva «DA ESEGUIRE» col salvavita scattato): resta
#   il CALCOLO, che da' alla sintesi il peso dei semiconduttori. Che la sintesi non stampi nessun piano si prova
#   piu' sotto eseguendola, col calo oltre il livello di riferimento.
check("v543 il piano in parole non esiste piu' (il CEO ha eliminato il salvavita e il suo gradino il 14/11/2026): "
      "nessuna funzione lo rende; il calcolo resta, nome per nome, e da' il peso dei semiconduttori; senza elenco "
      "si dichiara",
      not hasattr(NL, "righe_piano") and _p484.get("peso_semi_prima") is not None
      and {r["tk"]: r["azioni"] for r in _p484["righe"]}.get("AAA") == 22 and "FUO" in _p484["fuori_piano"]
      and bool(NL.piano_riduzione(None, {}, {}, {}, {}, {}).get("errore")),
      str({k: _p484.get(k) for k in ("peso_semi_prima", "venduto", "fuori_piano")}))
_rz484 = NL.reazioni_libro(_lib474)


def _reazione_salvavita486(testo):
    """La riga «- **Reazione**» del calo dal massimo (fino al 14/11/2026: il salvavita) in LIBRO.md §1ter, con le
    sue righe di continuazione."""
    i = testo.find("**Il calo dal massimo**")
    j = testo.find("- **Reazione**", i) if i >= 0 else -1
    if j < 0:
        return ""
    out = []
    for riga in testo[j:].splitlines():
        if out and not riga.startswith("  "):
            break
        out.append(riga.strip())
    return " ".join(out).replace("**", "")


_rsv486 = _reazione_salvavita486(_lib474)
# v486 — RIAGGANCIATO, non zittito: pretendeva «un terzo» nella reazione dell'arancione e «un altro terzo» in quella
#   del rosso. Dopo il 15/10 quelle parole restano nel libro solo come STORIA («Fino al 15/10 l'arancione toglieva un
#   terzo…»), e il check vecchio passava ancora leggendo la storia invece della regola: l'ottava volta che un gate
#   trova la prosa che spiega il cambiamento (v213, v240, v393, v395, v418). Il gradino oggi vive nella reazione del
#   SALVAVITA; arancione e rosso devono dire «nessuna vendita».
# v543 — RIAGGANCIATO: pretendeva nel libro «l'unica vendita automatica» e il gradino di un terzo. Il 14/11/2026 il
#   CEO ha eliminato il salvavita: la reazione scritta nel libro e' l'analisi del momento, e nessuna vendita scatta.
check("v543 il libro dice che NON c'e' nessuna vendita automatica: la reazione al calo dal massimo e' l'analisi "
      "finanziaria del momento (il salvavita e il suo gradino sono eliminati, CEO 14/11/2026); arancione e rosso "
      "dicono «nessuna vendita» (LIBRO.md §1ter, letto dal libro come le soglie del v474)",
      "nessuna vendita automatica" in _rsv486 and "analisi finanziaria" in _rsv486
      and "unica vendita automatica" not in _rsv486 and "scatta una volta" not in _rsv486
      and "nessuna vendita" in _rz484.get("arancione", "") and "nessuna vendita" in _rz484.get("rosso", ""),
      _rsv486[:300] + " | " + str(_rz484.get("arancione", ""))[:200])

# --- il salvavita: sul rendimento ponderato per il tempo, le operazioni non lo falsano; una volta per discesa ---
def _rg484f(seduta, pos, px):
    return {"seduta": seduta, "posizioni": pos, "prezzi": px, "qqq": 100.0}
_reg484 = [_rg484f("2026-10-01", {"A": 10}, {"A": 100.0}), _rg484f("2026-10-02", {"A": 10}, {"A": 110.0}),
           _rg484f("2026-10-05", {"A": 5}, {"A": 110.0}), _rg484f("2026-10-06", {"A": 5}, {"A": 75.0}),
           _rg484f("2026-10-07", {"A": 5}, {"A": 80.0}), _rg484f("2026-10-08", {"A": 5}, {"A": 120.0})]
_sv3 = NL.salvavita(_reg484[:3])
_sv5 = NL.salvavita(_reg484[:5])
_sv6 = NL.salvavita(_reg484)
check("v484 salvavita: la VENDITA di meta' delle azioni a prezzo fermo non e' un calo (rendimento ponderato per il "
      "tempo, posizioni dell'inizio di ogni intervallo) e il massimo e' l'ULTIMA seduta al livello piu' alto; oltre -30% "
      "dal massimo scatta, e la data e' la PRIMA seduta oltre",
      _sv3["calo"] == 0 and _sv3["massimo"] == "2026-10-05" and _sv3["scattato_il"] is None
      and _sv5["scattato_il"] == "2026-10-06" and abs(_sv5["calo"] - (80 / 110 - 1)) < 1e-9
      and abs(_sv5["peggiore"] - (75 / 110 - 1)) < 1e-9,
      str((_sv3, _sv5)))
check("v484 salvavita: scatta UNA volta per discesa (risalire sopra la soglia senza un massimo nuovo non lo riarma) e si "
      "riarma col massimo nuovo; meno di due sedute non si misura; un intervallo senza prezzi si salta e si nomina",
      _sv5["scattato_il"] == "2026-10-06" and _sv6["scattato_il"] is None and _sv6["massimo"] == "2026-10-08"
      and NL.salvavita(_reg484[:1])["stato"] == "non misurabile"
      and NL.salvavita([_reg484[0], _rg484f("2026-10-02", {"A": 10}, {"A": None}), _reg484[2]])["saltati"]
      and NL.salvavita(_reg484[:2], _rg484f("2026-10-02", {"A": 10}, {"A": 50.0}))["provvisoria"] is False
      and NL.salvavita(_reg484[:2], _rg484f("2026-10-05", {"A": 10}, {"A": 50.0}))["scattato_il"] == "2026-10-05",
      str(_sv6))
_m484 = re.search(r"\*\*Livello di riferimento: [−-](\d+)%\*\*", _lib474)
check("v543 il livello di riferimento del calo nel codice e' QUELLO di LIBRO.md §1ter, letto dal libro (v474: un "
      "numero in due posti diverge) — dal 14/11/2026 non e' piu' una soglia che vende",
      _m484 is not None and abs(-int(_m484.group(1)) / 100 - NL.SOGLIA_SALVAVITA) < 1e-9,
      str(_m484.group(0) if _m484 else None))
_rsv5 = "\n".join(NL.righe_salvavita(_sv5))
_rsv3 = "\n".join(NL.righe_salvavita(_sv3))
_parole543 = ("SCATTATO", "scatta", "DA ESEGUIRE", "PIANO DI RIDUZIONE", "va in cima", "soglia", "gradino")
check("v543 resa del calo dal massimo: una MISURA in ogni stato — anche col calo passato oltre il livello di "
      "riferimento (qui -27% dopo un -32%) non c'e' ne' una soglia che scatta ne' una vendita; dice il calo, il "
      "massimo e il peggior calo, e dichiara che non c'e' vendita automatica; non misurabile si dichiara",
      _sv5["scattato_il"] == "2026-10-06" and _rsv5.startswith("CALO DAL MASSIMO") and _rsv3.startswith("CALO DAL MASSIMO")
      and "-27,27% dal massimo del 2026-10-05" in _rsv5 and "peggior calo dal 2026-10-01: -31,82%" in _rsv5
      and "nessuna vendita automatica" in _rsv5 and "nessuna vendita automatica" in _rsv3
      and not [p for p in _parole543 if p in _rsv5 + _rsv3]
      and "NON MISURABILE" in NL.righe_salvavita(NL.salvavita([]))[0], _rsv5 + "\n" + _rsv3)

# --- la scadenza dei conflitti e gli esami scritti prima ---
_txt484 = (_tab474 + "\n**Rimandate di proposito**\n\n- CRWV — la media\n\n**Esami dei conflitti** (§1sexies)\n"
           "spiegazione.\n\n- RGTI — conti del 2026-11-09 · tenere se X · vendere se Y\n- ZZZ — senza data\n\n(altro)\n"
           "- MU — fuori dalla lista\n")
_es484 = NL.leggi_esami(_txt484)
check("v484 gli esami si leggono sotto il loro titoletto con la data dei conti, e finiscono alla riga vuota; rimandate ed "
      "esami non si mescolano; sezione delle decisioni assente = None",
      [e["tk"] for e in _es484] == ["RGTI", "ZZZ"] and _es484[0]["conti"] == "2026-11-09" and _es484[1]["conti"] is None
      and [r["tk"] for r in NL.leggi_rimandate(_txt484)] == ["CRWV"] and NL.leggi_esami("## 1. X\n- RGTI — y\n") is None,
      str(_es484))
_c484 = lambda **kw: {"tk": "X", "esito": NL.CONFLITTO, **kw}
_ts484 = NL.testo_scadenza
check("v484 la scadenza di un CONFLITTO: i conti dichiarati dalla fonte con l'esame da mandare 7 giorni prima; entro 7 "
      "giorni DA SCRIVERE ORA; esame scritto si dice; conti usciti si confrontano; senza data si dichiara (non 'nessuna "
      "uscita'); non calcolata si dice",
      "esame da mandare al CEO dal 2026-11-02 (fra 19 g)" in _ts484(_c484(scadenza={"data": "2026-11-09", "giorni": 26}, esame=None))
      and "DA SCRIVERE ORA" in _ts484(_c484(scadenza={"data": "2026-10-20", "giorni": 6}, esame=None))
      and "esame scritto" in _ts484(_c484(scadenza={"data": "2026-10-20", "giorni": 6}, esame={"conti": "2026-10-20"}), "2026-10-14")
      and "USCITI" in _ts484(_c484(scadenza=None, esame={"conti": "2026-10-20"}), "2026-10-21")
      and "nessuna trimestrale dichiarata dalla fonte nei prossimi 45 giorni" in _ts484(_c484(scadenza=None, esame=None), "2026-10-14", 45)
      and "NON calcolata" in _ts484({"tk": "X", "esito": NL.CONFLITTO}))
_tn484 = NL.con_scadenze(_cp484.deepcopy(_tn481), {"EEE": {"tk": "EEE", "data": "2026-11-09", "giorni": 26}}, [], 45, _ALLE17)
_rtn484 = "\n".join(NL.righe_tenuta(_tn484))
check("v484 resa: la scadenza esce sotto ogni CONFLITTO e sotto nessun altro esito; la riga di chiusura dice che ciascuno "
      "si decide ai propri conti con l'esame scritto prima",
      _rtn484.count("scadenza (LIBRO.md §1sexies") == sum(1 for r in _tn484["righe"] if r["esito"] == NL.CONFLITTO) == 1
      and "si decide coi conti del 2026-11-09 (26 g)" in _rtn484 and "con l'esame scritto prima" in _rtn484, _rtn484[-700:])

# --- collegamento (v399, v443): calcola produce piano, calo ed esami; la sintesi STAMPA il calo sotto il semaforo ---
_o484 = {**_o483, "salvavita": _sv5, "piano": _p484, "semaforo": None}
_sint484 = NL.sintesi(_o484)
check("v543 collegamento: calcola produce il piano (per il peso dei semiconduttori), il calo dal registro e le "
      "scadenze dei conflitti; la sintesi stampa il CALO DAL MASSIMO prima del resto e NESSUN piano di vendita, "
      "nemmeno col calo oltre il livello di riferimento — provato eseguendola, non leggendo il sorgente (v234)",
      'out["piano"] = piano_riduzione(semiconduttori_libro(), val, qty, px, pmc, ris["mcr"], R, lunghi)' in _calc474 and 'out["salvavita"] = salvavita(' in _calc474
      and 'out["esami"] = leggi_esami()' in _calc474 and 'con_scadenze(out["tenuta"], scad, out["esami"]' in _calc474
      and bool(_sv5["scattato_il"]) and bool(_p484.get("venduto"))
      and 0 <= _sint484.find("CALO DAL MASSIMO") < _sint484.find("Periodo ")
      and not [p for p in ("PIANO DI RIDUZIONE", "SCATTATO", "DA ESEGUIRE", "AAA   vendere") if p in _sint484],
      _sint484[:500])
# ⚠ v512 — la fine si cerca DOPO l'inizio: «00bis.» (il passo delle fonti per titolo in «Come si produce») contiene
#   «0bis.», e la prima stesura prendeva quello — l'ancoraggio aperto, nella sonda di un gate (v422)
_i0_484 = _fmt481.find("0. **Semaforo d'uscita**")
_s0_484 = _fmt481[_i0_484:_fmt481.find("\n0bis.", _i0_484)]
check("v543 il formato porta il calo dal massimo nella sezione 0 e dichiara ELIMINATI il salvavita e il suo piano "
      "(nessuna vendita automatica); la scadenza e l'esame dei conflitti restano nella sezione 6, e il registro "
      "delle richieste li elenca (analisi.py stampa la checklist da qui)",
      "CALO DAL MASSIMO" in _s0_484 and "ELIMINATI" in _s0_484 and "nessuna vendita automatica" in _s0_484
      and "SCATTATO" not in _s0_484 and "esame scritto prima" in _s6_481
      and "salvavita" in _fmt481.split("Richieste del CEO rese strutturali")[1][:3500])
_es484_lib = NL.leggi_esami(_lib474)
check("v484 il libro vero si legge: la sezione delle decisioni c'e', e ogni esame ha un ticker (lo stato degli esami non "
      "si fissa qui: lo decide il CEO, v481)",
      _es484_lib is not None and all(e["tk"].isupper() for e in _es484_lib), str(_es484_lib))

# ================================================================ v485 — la chiusura ufficiale dopo la campana
# Misurato il 14/10/2026 alle 16:26 ET: lo storico dava NVDA 223,715 e MU 921,30 dove le chiusure ufficiali
# erano 221,30 e 914,13, e --registra le aveva scritte nel registro. Lo stato si COSTRUISCE (v429): nessun
# check aspetta che la fonte sia lenta proprio mentre gira la suite, e l'orologio si inietta (v402).
import brief as _bf485
from datetime import datetime as _dt485
_NY485 = _bf485.NEW_YORK
_d485 = [{"t": "2026-10-13", "o": 10.0, "h": 11.0, "l": 9.0, "c": 10.5, "v": 1000, "a": 10.5},
         {"t": "2026-10-14", "o": 10.6, "h": 11.2, "l": 10.1, "c": 10.9, "v": 600, "a": 10.9}]
_q485 = {"p": 10.4, "o": 10.6, "h": 11.3, "l": 10.0, "v": 1500, "cp": -0.95, "td": "2026-10-14", "ms": "closed"}
_u485 = _bf485.chiusura_ufficiale(_d485, _q485)
check("v485 dopo la campana l'ultima barra prende chiusura, apertura, massimo, minimo e volume dalla quotazione ed e' "
      "marcata ufficiale; le barre prima restano identiche e l'ingresso non si modifica",
      _u485[-1]["c"] == 10.4 and _u485[-1]["a"] == 10.4 and _u485[-1]["l"] == 10.0 and _u485[-1]["h"] == 11.3
      and _u485[-1]["v"] == 1500 and _u485[-1].get("ufficiale") is True and _u485[0] == _d485[0]
      and _d485[-1]["c"] == 10.9 and "ufficiale" not in _d485[-1], str(_u485))
_aperta485 = _bf485.chiusura_ufficiale(_d485, dict(_q485, ms="open"))
_altra485 = _bf485.chiusura_ufficiale(_d485, dict(_q485, td="2026-10-15"))
_senza485 = _bf485.chiusura_ufficiale(_d485, dict(_q485, p=None))
check("v485 senza conferma la barra resta com'e' e NON marcata: seduta ancora aperta, data diversa, chiusura assente",
      all(x == _d485 and "ufficiale" not in x[-1] for x in (_aperta485, _altra485, _senza485)),
      str((_aperta485[-1], _altra485[-1], _senza485[-1])))

# --- collegamento (v399, v443): brief.barre la usa davvero, e solo la sera stessa (costo: una richiesta in piu') ---
_url485 = []
def _jget485(url, timeout=20):
    _url485.append(url)
    if "/history" in url:
        return {"data": [dict(x) for x in _d485]}
    if "/quotes/" in url:
        return {"data": dict(_q485)}
    raise AssertionError(url)
def _jget_rotta485(url, timeout=20):
    if "/quotes/" in url:
        raise OSError("quotazione non raggiungibile")
    return {"data": [dict(x) for x in _d485]}
_jget_vero485 = _bf485.jget
try:
    _bf485.jget = _jget485
    _sera485 = _bf485.barre("AAA", _dt485(2026, 10, 14, 16, 30, tzinfo=_NY485)); _n_sera485 = len(_url485); _url485.clear()
    _giorno485 = _bf485.barre("AAA", _dt485(2026, 10, 14, 15, 30, tzinfo=_NY485)); _n_giorno485 = len(_url485); _url485.clear()
    _domani485 = _bf485.barre("AAA", _dt485(2026, 10, 15, 8, 0, tzinfo=_NY485)); _n_domani485 = len(_url485); _url485.clear()
    _bf485.jget = _jget_rotta485
    _rotta485 = _bf485.barre("AAA", _dt485(2026, 10, 14, 16, 30, tzinfo=_NY485))
finally:
    _bf485.jget = _jget_vero485
check("v485 collegamento: brief.barre la sera stessa chiede la quotazione e conferma la chiusura; durante la seduta e il "
      "giorno dopo non la chiede e non tocca la barra; se la quotazione non risponde la barra resta NON marcata, senza eccezione",
      _sera485[-1]["c"] == 10.4 and _sera485[-1].get("ufficiale") is True and _n_sera485 == 2
      and _giorno485[-1]["c"] == 10.9 and _n_giorno485 == 1 and _domani485[-1]["c"] == 10.9 and _n_domani485 == 1
      and _rotta485[-1]["c"] == 10.9 and "ufficiale" not in _rotta485[-1],
      str((_n_sera485, _n_giorno485, _n_domani485, _sera485[-1], _rotta485[-1])))

# --- una regola sola per l'ora della campana (v161): sullo stesso giorno 'dopo la campana' e 'seduta in corso' sono complementari ---
_ore485 = [_dt485(2026, 10, 14, h, m, tzinfo=_NY485) for h in range(24) for m in (0, 59)]
check("v485 sullo stesso giorno 'dopo la campana' e' esattamente il complemento di 'seduta in corso'; su un altro giorno "
      "sono entrambi falsi",
      all(_bf485.dopo_la_campana("2026-10-14", a) == (not ROT.seduta_in_corso([{"t": "2026-10-14", "c": 1.0}], a)) for a in _ore485)
      and not any(_bf485.dopo_la_campana("2026-10-13", a) or ROT.seduta_in_corso([{"t": "2026-10-13", "c": 1.0}], a)
                  for a in _ore485))

# --- il registro: la sera stessa scrive solo chiusure confermate; il giorno dopo lo storico e' definitivo ---
_b485 = {"AAA": [{"t": "2026-10-14", "c": 110.0, "ufficiale": True}], "BBB": [{"t": "2026-10-14", "c": 45.0}],
         "QQQ": [{"t": "2026-10-14", "c": 606.0}]}
_b485ok = {k: [dict(x, ufficiale=True) for x in v] for k, v in _b485.items()}
_pat485 = (1.25, "x", {"BTP": (101.5, "pipeline")})
_SERA485, _MATTINA485 = _dt485(2026, 10, 14, 16, 30, tzinfo=_NY485), _dt485(2026, 10, 15, 8, 0, tzinfo=_NY485)
with _tf474.TemporaryDirectory() as _dr485:
    _pr485 = _os474.path.join(_dr485, "reg.jsonl")
    _no485 = NL.aggiorna_registro(_b485, {"AAA": 10, "BBB": 20}, {"BTP": 10000}, 25000.0, _pat485, "arancione", True,
                                  _SERA485, _pr485)
    _n_no485 = len(NL.leggi_registro(_pr485)[0])
    _si485 = NL.aggiorna_registro(_b485ok, {"AAA": 10, "BBB": 20}, {"BTP": 10000}, 25000.0, _pat485, "arancione", True,
                                  _SERA485, _pr485)
    _riga485 = NL.leggi_registro(_pr485)[0]
with _tf474.TemporaryDirectory() as _dr485b:
    _pr485b = _os474.path.join(_dr485b, "reg.jsonl")
    _mat485 = NL.aggiorna_registro(_b485, {"AAA": 10, "BBB": 20}, {"BTP": 10000}, 25000.0, _pat485, "arancione", True,
                                   _MATTINA485, _pr485b)
check("v485 la sera stessa il registro NON scrive chiusure non confermate e nomina quali, QQQ compreso (meglio una riga "
      "in meno che una sbagliata, v396); confermate tutte, scrive",
      _no485["esito"].startswith("non scritto") and "per BBB, QQQ —" in _no485["esito"] and _n_no485 == 0
      and _si485["esito"].startswith("scritto") and len(_riga485) == 1 and _riga485[0]["prezzi"] == {"AAA": 110.0, "BBB": 45.0},
      str((_no485["esito"], _si485["esito"])))
check("v485 il giorno dopo la stessa seduta si scrive con lo storico, senza conferma: e' gia' definitivo (righe scritte 1,5 "
      "e 12 ore dopo la campana: 11 prezzi su 11 coincidono con lo storico del giorno dopo)",
      _mat485["esito"].startswith("scritto") and "2026-10-14" in _mat485["esito"], str(_mat485["esito"]))

# ================================================================ v486 — arancione e rosso non vendono, resta il salvavita
# Decisione del CEO del 15/10/2026, al primo arancione, testuale: «mantenere le posizioni di Mu e amd e gli altri.
# Non vendi sui ribassi ma sui massimi»; poi, alle due domande: «Solo il salvavita» e «Solo col semaforo acceso».
# I colori restano (un segnale, e una prova CONTRO nella tenuta), il gradino si esegue solo col salvavita scattato,
# e nessuna resa deve ancora presentare arancione o rosso come una vendita: un colore letto come un ordine e' la
# classe delle etichette che affermano piu' del dato (v240, v405).
check("v486 semaforo in arancione: la reazione letta dal libro dice «nessuna vendita» e chi pesa nel rischio esce "
      "come informazione, non come le azioni da vendere",
      "nessuna vendita" in _r_ar and "un'informazione, non una vendita" in _r_ar and "le azioni da vendere" not in _r_ar,
      _r_ar[-600:])
check("v486 rotazione: il piano della liquidita' e la watchlist dicono che il semaforo non vieta ingressi in nessun "
      "colore, e non rimandano piu' alla riduzione del gradino in arancione e rosso",
      "il SEMAFORO non vieta ingressi" in _tp474 and "vale prima la riduzione del gradino" not in _tp474
      and "il SEMAFORO non vieta ingressi in nessun colore" in _rw481 and "decide cosa e' ammesso" not in _rw481,
      _tp474[:400])
_q1486 = _lib474[_lib474.find("## 1quinquies"):_lib474.find("\n## ", _lib474.find("## 1quinquies") + 1)]
check("v486 la decisione del 15/10 e' nel libro, con le parole del CEO: nella reazione dell'arancione e fra le "
      "decisioni (§1quinquies) — una decisione riassunta a memoria cambia verso senza rompere niente (v474)",
      "non vendi sui ribassi ma sui massimi" in _rz484.get("arancione", "") and "15/10/2026" in _rz484.get("arancione", "")
      and "NON è stato eseguito" in _q1486 and "15/10/2026" in _q1486
      and "nessuna vendita automatica" in _rsv486,     # v543: il salvavita «una volta per discesa» e' eliminato
      _q1486[-500:])

# ================================================================ v487 — i pavimenti: entrare sui minimi
# Decisione del CEO del 15/10/2026, testuale: «Non voglio entrare quando risalgono, ma voglio entrare sui minimi»;
# poi «Si» a renderli un calcolo con le stesse regole per tutti i titoli (LIBRO.md §1bis). Ogni stato si COSTRUISCE
# (v425, v429): una serie sintetica dove il fenomeno c'e' per costruzione, a qualunque data giri la suite.
from datetime import date as _d487, timedelta as _td487, datetime as _dt487
def _serie487(lows, inizio="2025-01-06", a=None, alto=6.0):
    """Barre sintetiche: minimo dato, massimo = minimo + alto (6 > ogni passo, quindi nessun vuoto non voluto),
    chiusura a meta', volume crescente. `a` = rapporto rettificato/grezzo per barra (default 1)."""
    out, g = [], _d487.fromisoformat(inizio)
    for i, lo in enumerate(lows):
        while g.weekday() >= 5:
            g += _td487(days=1)
        c = lo + alto / 2
        out.append({"t": g.isoformat(), "o": c, "h": lo + alto, "l": lo, "c": c,
                    "a": c * (1.0 if a is None else a[i]), "v": 1000 + i})
        g += _td487(days=1)
    return out
def _V487(fondo):
    return [fondo + 5, fondo + 4, fondo + 3, fondo + 2, fondo + 1, fondo, fondo + 1, fondo + 2, fondo + 3, fondo + 4, fondo + 5]

# --- un minimo di oscillazione sotto il prezzo e' un pavimento; ordine al bordo alto, stop 1 ATR sotto il fondo ---
_s487 = _serie487([100] * 6 + _V487(90) + [100] * 15)
_pv487 = ROT.pavimenti(_s487, 110.0, 2.0)
_z487 = (_pv487 or {}).get("minimi") or [{}]
check("v487 un minimo di oscillazione sotto il prezzo e' un pavimento: un tocco, il rimbalzo nelle 20 sedute dopo, "
      "l'ordine con limite al bordo alto e lo stop una chiusura sotto il fondo meno 1 ATR, con la perdita per 5.000 €",
      len(_pv487["minimi"]) == 1 and _z487[0]["alto"] == 90 and _z487[0]["fondo"] == 90 and len(_z487[0]["tocchi"]) == 1
      and _z487[0]["tocchi"][0]["data"] == _s487[11]["t"] and abs(_z487[0]["tocchi"][0]["rimbalzo_pct"] - (106 / 90 - 1) * 100) < 1e-9
      and _z487[0]["ordine"] == 90 and abs(_z487[0]["stop"] - 88.0) < 1e-9
      and abs(_z487[0]["perdita_eur"] - 5000 * (88 / 90 - 1)) < 1e-9 and not _pv487["vuoti"], str(_z487[0])[:400])
check("v487 un minimo non ancora confermato (meno di 5 sedute dopo) o sopra il prezzo NON e' un pavimento; un tratto "
      "piatto ne da' uno solo, non un tocco per seduta",
      not ROT.pavimenti(_serie487([100] * 20 + [95, 90, 95, 96]), 110.0, 2.0)["minimi"]
      and not ROT.pavimenti(_s487, 85.0, 2.0)["minimi"]
      and len(ROT.pavimenti(_serie487([104] * 8 + [100] * 12 + [104] * 8), 110.0, 2.0)["minimi"]) == 1)

# --- raggruppati entro mezzo ATR: un pavimento e' largo al massimo mezzo ATR ---
_g1 = ROT.pavimenti(_serie487([100] * 6 + _V487(90) + [100] * 6 + _V487(90.8) + [100] * 10), 110.0, 2.0)["minimi"]
_g2 = ROT.pavimenti(_serie487([100] * 6 + _V487(90) + [100] * 6 + _V487(91.2) + [100] * 10), 110.0, 2.0)["minimi"]
_g3 = ROT.pavimenti(_serie487([100] * 6 + _V487(92) + [100] * 6 + _V487(91.4) + [100] * 6 + _V487(90.8) + [100] * 10),
                    110.0, 2.0)["minimi"]
check("v487 minimi entro mezzo ATR sono lo stesso pavimento (due tocchi, ordine al piu' alto, stop sotto il piu' basso); "
      "oltre mezzo ATR sono due pavimenti, il piu' vicino per primo; e la catena non allarga un pavimento oltre mezzo ATR",
      len(_g1) == 1 and len(_g1[0]["tocchi"]) == 2 and _g1[0]["alto"] == 90.8 and _g1[0]["fondo"] == 90
      and abs(_g1[0]["stop"] - 88.0) < 1e-9 and len(_g2) == 2 and _g2[0]["alto"] == 91.2 and _g2[1]["alto"] == 90
      and [(z["alto"], z["fondo"]) for z in _g3] == [(92, 91.4), (90.8, 90.8)],
      str((_g1, _g2, [(z["alto"], z["fondo"]) for z in _g3]))[:400])

# --- i vuoti di prezzo: a parte, e solo quelli mai richiusi; la parte ancora libera ---
_vu487 = ROT.pavimenti(_serie487([100] * 10 + [110] * 10 + [108] * 5), 120.0, 2.0)
_vu487b = ROT.pavimenti(_serie487([100] * 10 + [110] * 10 + [105] * 5), 120.0, 2.0)
check("v487 un vuoto di prezzo mai richiuso si scrive a parte con la sola parte mai scambiata (dal massimo del giorno "
      "prima al minimo toccato da allora); richiuso, sparisce; un vuoto non diventa mai un pavimento",
      len(_vu487["vuoti"]) == 1 and _vu487["vuoti"][0]["fondo"] == 106 and _vu487["vuoti"][0]["alto"] == 108
      and not _vu487["minimi"] and not _vu487b["vuoti"], str((_vu487["vuoti"], _vu487b["vuoti"])))

# --- un'operazione societaria taglia la serie: prima di li' i prezzi non sono confrontabili (WDC, Sandisk) ---
_lw487 = [70] * 6 + _V487(60) + [70] * 13 + [100] * 6 + _V487(90) + [100] * 10
_aw487 = [0.75] * 30 + [1.0] * (len(_lw487) - 30)
_ws487 = _serie487(_lw487, a=_aw487)
_wp487 = ROT.pavimenti(_ws487, 110.0, 2.0)
_wp487s = ROT.pavimenti(_serie487(_lw487), 110.0, 2.0)
check("v487 un salto oltre il 3% del rapporto fra prezzo rettificato e grezzo (uno scorporo) taglia la serie: il minimo "
      "di prima sparisce e la data del taglio si dichiara; senza salto lo stesso minimo e' un pavimento",
      _wp487["taglio"] == _ws487[30]["t"] and [z["alto"] for z in _wp487["minimi"]] == [90]
      and _wp487s["taglio"] is None and 60 in [z["alto"] for z in _wp487s["minimi"]],
      str((_wp487["taglio"], [z["alto"] for z in _wp487["minimi"]], [z["alto"] for z in _wp487s["minimi"]])))

# --- la finestra e' di due anni, per DATA (v207) ---
_lunga487 = _serie487([100] * 6 + _V487(80) + [100] * 700 + _V487(90) + [100] * 10)
_lp487 = ROT.pavimenti(_lunga487, 110.0, 2.0)
check("v487 la finestra e' di due anni per DATA: un minimo di tre anni fa non e' un pavimento, e la serie parte "
      "esattamente due anni prima dell'ultima seduta",
      [z["alto"] for z in _lp487["minimi"]] == [90] and _lp487["da"] >= (_d487.fromisoformat(_lunga487[-1]["t"])
          .replace(year=_d487.fromisoformat(_lunga487[-1]["t"]).year - 2)).isoformat()
      and _lp487["minimo_serie"]["minimo"] == 90, str(([z["alto"] for z in _lp487["minimi"]], _lp487["da"])))

# --- la seduta in corso si toglie: il suo minimo puo' ancora scendere (v471) ---
_sc487 = _serie487([100] * 10 + [95, 94, 93, 92, 91, 90, 91, 92, 93, 94, 95])
_g487 = _d487.fromisoformat(_sc487[-1]["t"])
_in487 = ROT.pavimenti(_sc487, 110.0, 2.0, adesso=_dt487(_g487.year, _g487.month, _g487.day, 11, 0, tzinfo=brief.NEW_YORK))
_fu487 = ROT.pavimenti(_sc487, 110.0, 2.0, adesso=_dt487(_g487.year, _g487.month, _g487.day, 17, 0, tzinfo=brief.NEW_YORK))
check("v487 durante la seduta l'ultima barra e' in formazione e non conferma un minimo; dopo la campana si",
      not _in487["minimi"] and [z["alto"] for z in _fu487["minimi"]] == [90])

# --- i tre piu' vicini, e in coda il piu' toccato se sta piu' in basso e ha piu' tocchi di tutti (il triplo minimo di OKLO) ---
def _coda487(triplo, singolo=None):
    s = [105] * 6
    for f in (99, 97, 95):
        s += _V487(f) + [105] * 6
    for f in triplo:
        s += _V487(f) + [105] * 6
    if singolo is not None:
        s += _V487(singolo) + [105] * 6
    return ROT.pavimenti(_serie487(s), 110.0, 2.0)["minimi"]
_pm487 = _coda487((91.4, 91.7, 92.0))            # subito sotto: 95 - 92 = 3, cioe' 1,5 ATR
_pm487b = _coda487((), singolo=92.0)             # un solo tocco: non e' piu' forte dei mostrati
_pm487c = _coda487((70.0, 70.3, 70.6))           # la base lontana: 95 - 70,6 = 24,4, cioe' 12 ATR (MU a 118, -87%)
check("v487-v488 si mostrano i tre pavimenti piu' vicini e, in coda, quello con PIU' TOCCHI se sta SUBITO SOTTO "
      "(entro 2 ATR dall'ultimo mostrato); a pari tocchi niente; la base lontana di due anni fa non rientra",
      [z["alto"] for z in _pm487] == [99, 97, 95, 92.0] and _pm487[-1].get("piu_toccato") and len(_pm487[-1]["tocchi"]) == 3
      and [z["alto"] for z in _pm487b] == [99, 97, 95] and [z["alto"] for z in _pm487c] == [99, 97, 95],
      str(([z["alto"] for z in _pm487], [z["alto"] for z in _pm487b], [z["alto"] for z in _pm487c])))

# --- la resa: tre esiti distinti (v389) e i vuoti dichiarati come convenzione ---
_r487 = "\n".join(ROT.righe_pavimenti(_pv487))
_rv487 = "\n".join(ROT.righe_pavimenti(_vu487))
check("v487 resa: pavimento con ordine, stop e perdita per 5.000 €; 'nessun pavimento' dice dove sta il minimo della "
      "serie; storico non letto NON e' 'nessun pavimento'; il vuoto e' una convenzione, non una misura",
      "1) 90,00 (" in _r487 and "ordine con limite 90,00" in _r487 and "stop 88,00" in _r487 and "111 € ogni 5.000 €" in _r487
      and "nessun pavimento sotto il prezzo nella finestra: il minimo della serie e' 100,00" in _rv487
      and "convenzione di lettura dei grafici, NON una misura" in _rv487
      and "storico NON letto" in ROT.righe_pavimenti(None)[0]
      and "nessun pavimento sotto il prezzo" not in ROT.righe_pavimenti(None)[0],
      _r487 + "\n" + _rv487)

# --- il piano: SUI PAVIMENTI, per distanza; chi non ha un pavimento e chi non ha lo storico si nominano (v406) ---
def _vp487(tk, atr_dist, giorni=None, pv="ok", ha=True):
    z = {"alto": 90.0, "fondo": 89.0, "tocchi": [{"data": "2026-03-01"}], "ordine": 90.0, "stop": 87.0, "pct": -5.0,
         "atr": atr_dist, "perdita_pct": -3.3, "perdita_eur": -167.0}
    p = None if pv is None else {"minimi": [] if pv == "vuoto" else [z], "vuoti": []}
    return {"tk": tk, "px": 95.0, "gruppo": "DIVERSIFICA", "corr": 0.1, "conseguenze": {"dvol": -0.8},
            "trimestrale": {"data": "2026-10-25", "giorni": giorni} if giorni is not None else None,
            "pavimenti": p, "ha_pavimenti": ha}
_rpp487 = "\n".join(ROT.righe_piano_pavimenti([_vp487("LONT", -2.0, 30), _vp487("VICI", -0.5, 5), _vp487("SENZ", -1.0, pv="vuoto"),
                                                _vp487("NOLE", -1.0, pv=None), _vp487("CAND", -0.1, ha=False)]))
check("v487 piano: il gruppo SUI PAVIMENTI ordina per distanza in ATR, avvisa sui conti vicini, nomina chi non ha un "
      "pavimento e chi non ha lo storico, e lascia fuori i candidati di settore (la decisione riguarda la watchlist)",
      "■ SUI PAVIMENTI" in _rpp487 and _rpp487.find("    VICI") < _rpp487.find("    LONT")
      and "ordine con limite 90,00" in _rpp487 and "stop 87,00: 167 € ogni 5.000 €" in _rpp487
      and "si decide prima se tenerlo aperto" in _rpp487.split("    VICI")[1].split("\n")[0]
      and "si decide prima" not in _rpp487.split("    LONT")[1].split("\n")[0]
      and "nei 2 anni (nessun minimo di oscillazione sotto): SENZ" in _rpp487
      and "storico NON letto (non vuol dire 'nessun pavimento'): NOLE" in _rpp487 and "CAND" not in _rpp487, _rpp487)

# --- il collegamento, ESEGUITO e non letto nel testo (v399, v483) ---
_rac487 = _corpo_di(Path(__file__).with_name("rotazione.py").read_text(), "raccogli")
_ri487 = "\n".join(ROT.righe_ingresso(_w473("PAVX", pavimenti=_pv487), {"finestra": 45}))
_vo487 = ROT.voce_piano({**_vb, "pavimenti": _pv487}, "watchlist", _rx, _rl, _rq, 280000.0, 5600.0)
_vc487 = ROT.voce_piano(_vb, "candidato di settore", _rx, _rl, _rq, 280000.0, 5600.0)
_rpl487 = "\n".join(ROT.righe_piano({"piano": {**_pv474, "voci": _pv474["voci"] + [_vo487]}}))
check("v487 collegamento: la raccolta legge lo storico lungo dei sorvegliati e ne calcola i pavimenti; la riga del "
      "sorvegliato li stampa; la voce del piano li porta e il piano stampa il gruppo SUI PAVIMENTI",
      "ex.map(barre_lunghe" in _rac487 and "pavimenti(BL.get(" in _rac487
      and "pavimenti (LIBRO.md §1bis" in _ri487 and "1) 90,00" in _ri487
      and _vo487["ha_pavimenti"] and not _vc487["ha_pavimenti"] and "■ SUI PAVIMENTI" in _rpl487
      and "    XX " in _rpl487.split("■ SUI PAVIMENTI")[1], _rpl487[-700:])

# --- le soglie stanno nel libro e il codice le rilegge (v474: un numero, un posto) ---
_sez487 = _lib474[_lib474.find("**Ingressi sui minimi: i PAVIMENTI**"):_lib474.find("## 1ter")]
_m487 = {"anni": re.search(r"ultimi \*\*(\d+) anni\*\*", _sez487), "salto": re.search(r"oltre il\s+\*\*(\d+)%\*\*", _sez487),
         "lato": re.search(r"\*\*(\d+) sedute prima e (\d+) dopo\*\*", _sez487),
         "stop": re.search(r"meno \*\*(\d+) ATR\*\*", _sez487),
         "coda": re.search(r"entro \*\*(\d+) ATR\*\* dall'ultimo mostrato", _sez487)}
check("v487 le soglie dei pavimenti si rileggono da LIBRO.md §1bis e coincidono col codice: due anni, salto del 3%, "
      "5 sedute per lato, mezzo ATR, stop 1 ATR sotto il fondo",
      all(_m487.values()) and int(_m487["anni"].group(1)) == ROT.ANNI_PAVIMENTI
      and int(_m487["salto"].group(1)) / 100 == ROT.PAV_SALTO
      and int(_m487["lato"].group(1)) == int(_m487["lato"].group(2)) == ROT.PAV_LATO
      and "entro **mezzo ATR**" in _sez487 and ROT.PAV_LARGHEZZA_ATR == 0.5
      and int(_m487["stop"].group(1)) == ROT.PAV_STOP_ATR and int(_m487["coda"].group(1)) == ROT.PAV_CODA_ATR
      and "Non voglio entrare" in _sez487,
      str({k: (v.group(0) if v else None) for k, v in _m487.items()}))
_cl487 = AN.checklist() or ""
check("v487 il formato porta i pavimenti nella sezione 7 e nel registro delle richieste rese strutturali",
      "7d-bis. **i PAVIMENTI**" in _cl487 and "ingressi sui minimi: i pavimenti di ogni nome" in _cl487
      and "SUI PAVIMENTI" in _cl487)


# ================================================================ v489 — la conversazione del 15/10 resa strutturale
# Il CEO, testuale: «Rendi questa conversazione di oggi parte strutturale dell'analisi globale che ti chiedo». Quel
# giorno: tre ordini con limite inseriti (ORCL, OKLO, SMCI) e la domanda se alzarli per prendere lo storno; la media
# su SK hynix valutata sui pavimenti; i volumi a seduta aperta; i conti di SK hynix che il calendario non portava.
# Ogni stato si COSTRUISCE (v425, v429): la seduta aperta e' un orario fisso, i pavimenti una serie sintetica.
_ny489 = _dt474(2026, 10, 9, 11, 0, tzinfo=_NY474)            # seduta aperta da 90 minuti
_lib489 = ("## 1septies. ORDINI APERTI — x\n\n| Nome | Verso | Quantità | Limite | Inserito | Stato |\n"
           "|---|---|---|---|---|---|\n| AAA | acquisto | 100 | 105,00 | 2026-10-09 | attivo |\n"
           "| BBB | acquisto | 100 | 95,00 | 2026-10-09 | attivo |\n| CCC | acquisto | 100 | 100,00 | 2026-10-09 | attivo |\n"
           "| DDD | acquisto | 50 | 1.200,50 | 2026-10-08 | eseguito il 09/10 |\n## 2. ALTRO\n"
           "| EEE | acquisto | 1 | 1 | x | attivo |\n")
_or489 = NL.leggi_ordini(_lib489)
check("v489 gli ordini aperti si leggono solo dentro il loro titolo: quantità e limite con la virgola e il punto delle "
      "migliaia, lo stato decide se l'ordine è attivo; sezione assente = None, che non è 'nessun ordine'",
      [o["tk"] for o in _or489] == ["AAA", "BBB", "CCC", "DDD"] and _or489[3]["limite"] == 1200.5
      and [o["attivo"] for o in _or489] == [True, True, True, False] and _or489[0]["verso"] == "acquisto"
      and NL.leggi_ordini("## 1. POSIZIONI\n| AAA | acquisto | 1 | 1 | x | attivo |\n") is None, str(_or489))

# --- un pavimento a 100 e uno a 90 sotto il prezzo 110 (ATR 2): il limite sopra, sul e sotto il pavimento vicino ---
_lu489 = _serie487([120] * 6 + _V487(90) + [120] * 6 + _V487(100) + [120] * 15)
_pv489 = ROT.pavimenti(_lu489, 110.0, 2.0)
def _tec489(vp=-2.0, lo=104.0, quota="2026-10-09", px=110.0):
    return {"px": px, "atr": 2.0, "var_pct": vp, "seduta_quota": quota, "minimo_oggi": lo, "vol_oggi": 300_000,
            "quota_ora": "Oct 9, 2026, 11:00 AM EDT", "sma20": 112.0, "sma50": 115.0, "sma200": 118.0}
_b489 = {"AAA": _barre474(_sale, fine="2026-10-08"), "BBB": _barre474(_scende, fine="2026-10-08"),
         "CCC": _barre474(_sale[:150], fine="2026-10-08")}
_rl489 = ROT.rendimenti_per_data(_barre474([100 + i * 0.3 + (i % 7) for i in range(250)], fine="2026-10-08"))
_rq489 = ROT.rendimenti_per_data(_barre474([100 + i * 0.2 + (i % 5) for i in range(250)], fine="2026-10-08"))
_cal489 = {"attesi": [{"tk": "AAA", "data": "2026-10-16", "giorni": 7, "fonte": "calendario Nasdaq"},
                      {"tk": "BBB", "data": "2026-11-20", "giorni": 42,
                       "fonte": "dichiarata dall'emittente: 6-K, depositato il 2026-10-01"}]}
def _vo489(tec=None, ordini=None):
    t = {"AAA": _tec489(), "BBB": _tec489(lo=96.0), "CCC": _tec489()}
    t.update(tec or {})
    return NL.valuta_ordini(_or489 if ordini is None else ordini, _b489, t, {k: _lu489 for k in _b489}, _cal489, {},
                            _sem481(), _rl489, _rq489, 100000.0, 1.12, _ny489)
_o489 = _vo489()
_x489 = {x["tk"]: x for x in _o489["righe"]}
check("v489 STORNO o DISCESA dalla tendenza della tenuta: intatta o in correzione = STORNO, rotta = DISCESA, sotto 200 "
      "sedute NON MISURABILE — e la regola la mappa in un posto solo",
      _x489["AAA"]["natura"] == "STORNO" and _x489["BBB"]["natura"] == "DISCESA"
      and _x489["CCC"]["natura"] == "NON MISURABILE"
      and NL.NATURA == {"intatta": "STORNO", "in correzione": "STORNO", "rotta": "DISCESA"},
      str({k: (v.get("natura"), v.get("tendenza", {}).get("stato")) for k, v in _x489.items()}))
_ri489 = NL.valuta_ordini(_or489[:1], _b489, {"AAA": _tec489(vp=1.0)}, {"AAA": _lu489}, _cal489, {}, _sem481(),
                          _rl489, _rq489, 100000.0, 1.12, _ny489)["righe"][0]
check("v489 alzare il limite è COERENTE solo su uno STORNO con il titolo in calo nella seduta; su uno storno che sale è "
      "comprare la risalita; su una DISCESA non lo è mai",
      _x489["AAA"]["alzare"] == "coerente" and _ri489["alzare"] == "risalita" and _x489["BBB"]["alzare"] == "discesa"
      and _x489["CCC"]["alzare"] == "non misurabile", str((_x489["AAA"]["alzare"], _ri489["alzare"], _x489["BBB"]["alzare"])))
check("v489 lo stop è quello del pavimento SOTTO IL LIMITE, non del pavimento più vicino al prezzo: limite sopra il "
      "pavimento a 100 → stop 98; sul pavimento → stop 98; sotto (95) → il pavimento a 90, stop 88",
      (_x489["AAA"]["posizione"], _x489["CCC"]["posizione"], _x489["BBB"]["posizione"]) == ("sopra", "sul", "sotto")
      and abs(_x489["AAA"]["stop"] - 98) < 1e-9 and abs(_x489["CCC"]["stop"] - 98) < 1e-9
      and abs(_x489["BBB"]["stop"] - 88) < 1e-9 and _x489["BBB"]["pavimento_vicino"]["alto"] == 100,
      str({k: (v.get("posizione"), v.get("stop")) for k, v in _x489.items()}))
check("v489 il rischio fino allo stop si conta dal limite, e col limite alzato al prezzo di adesso è maggiore: alzare il "
      "limite allunga la distanza dallo stop (AAA 700 $ → 1.200 $, BBB 700 $ → 2.200 $)",
      abs(_x489["AAA"]["rischio"] - 700) < 1e-6 and abs(_x489["AAA"]["rischio_mercato"] - 1200) < 1e-6
      and abs(_x489["BBB"]["rischio"] - 700) < 1e-6 and abs(_x489["BBB"]["rischio_mercato"] - 2200) < 1e-6
      and abs(_x489["CCC"]["rischio"] - 200) < 1e-6
      and all(x["rischio_mercato"] > x["rischio"] for x in _x489.values()),
      str({k: (v.get("rischio"), v.get("rischio_mercato")) for k, v in _x489.items()}))
_tc489 = [NL.valuta_ordini(_or489[:1], _b489, {"AAA": t}, {"AAA": _lu489}, _cal489, {}, _sem481(), _rl489, _rq489,
                           100000.0, 1.12, _ny489)["righe"][0]["toccato_oggi"]
          for t in (_tec489(lo=104.0), _tec489(lo=104.0, quota="2026-10-08"), _tec489(lo=106.0))]
check("v489 «il minimo di oggi ha toccato il limite» solo se la quota è DI OGGI e il minimo sta sotto il limite: una "
      "quota di ieri non dice niente sulla seduta di oggi",
      _tc489 == [True, False, False], str(_tc489))
check("v489 i conti entro 14 giorni accendono l'avviso dell'ordine attivo durante i conti; la fonte della data viaggia "
      "con la voce; il volume della seduta col tempo trascorso; gli ordini non attivi si nominano",
      _x489["AAA"]["conti_vicini"] and not _x489["BBB"]["conti_vicini"]
      and abs(_x489["AAA"]["volume"]["pct_media"] - 30) < 1e-9 and _x489["AAA"]["volume"]["minuti"] == 90
      and [o["tk"] for o in _o489["inattivi"]] == ["DDD"], str((_x489["AAA"]["volume"], _o489["inattivi"])))
_sp489 = {"AAA": 100 * 105.0, "BBB": 100 * 95.0, "CCC": 100 * 100.0}
_rt489 = {k: ROT.rendimenti_per_data(_b489[k]) for k in _sp489}
_cm489 = set.intersection(*[set(v) for v in _rt489.values()])
_atteso489 = ROT.conseguenze({d: sum(_sp489[k] * _rt489[k][d] for k in _sp489) / sum(_sp489.values()) for d in _cm489},
                             _rl489, _rq489, 100000.0, sum(_sp489.values()))
check("v489 l'INSIEME degli ordini: la spesa ai limiti, il rischio totale fino agli stop, e le conseguenze sul libro "
      "della serie COMBINATA — le stesse di rotazione.conseguenze (una derivazione, v161)",
      abs(_o489["insieme"]["spesa"] - 30000) < 1e-6 and abs(_o489["insieme"]["rischio"] - 1600) < 1e-6
      and _o489["insieme"]["rischio_completo"] and _o489["insieme"]["conseguenze"] == _atteso489
      and _atteso489 is not None, str(_o489["insieme"]))
_err489 = NL.valuta_ordini([{**_or489[0], "verso": "vendita", "verso_testo": "vendita"}, {**_or489[1], "tk": "ZZZ"}],
                           _b489, {"AAA": _tec489()}, {}, _cal489, {}, _sem481(), _rl489, _rq489, 100000.0, 1.12, _ny489)
check("v489 un ordine di vendita, o senza prezzo, si dichiara non valutabile invece di sparire; senza sezione il blocco "
      "dice None",
      [("errore" in x) for x in _err489["righe"]] == [True, True] and _err489["insieme"] is None
      and NL.valuta_ordini(None, {}, {}, {}, {}, {}, None, {}, {}, 1.0, 1.0, _ny489) is None, str(_err489["righe"])[:300])

# --- la resa degli ordini: tre esiti, la regola, l'avviso del tocco solo dove serve, l'insieme ---
_ro489 = "\n".join(NL.righe_ordini(_o489))
# il blocco di un ordine va dalla sua testa alla testa successiva (due spazi e un ticker): le righe interne
#   hanno sei spazi, quindi la divisione su "a capo + due spazi" le spezzava tutte (la prima stesura)
_blk489 = {tk: re.split(r"\n  (?=[A-Z])", _ro489.split(f"\n  {tk} acquisto")[1])[0] for tk in ("AAA", "BBB", "CCC")}
check("v489 resa degli ordini: STORNO coerente, DISCESA col primo segnale (la media più vicina sopra il prezzo), il "
      "limite sopra/sul/sotto il pavimento, l'avviso del tocco e dei conti solo dove valgono, il volume, l'insieme",
      "STORNO" in _blk489["AAA"] and "alzare il limite è COERENTE" in _blk489["AAA"]
      and "DISCESA" in _blk489["BBB"] and "NON è coerente" in _blk489["BBB"] and "media 20 (112,00)" in _blk489["BBB"]
      and "SOPRA il pavimento più vicino" in _blk489["AAA"] and "SUL pavimento più vicino" in _blk489["CCC"]
      and "SOTTO il pavimento più vicino" in _blk489["BBB"] and "il minimo di oggi" in _blk489["AAA"]
      and "il minimo di oggi" not in _blk489["BBB"] and "conti entro 14 giorni" in _blk489["AAA"]
      and "conti entro 14 giorni" not in _blk489["BBB"] and "dichiarata dall'emittente" in _blk489["BBB"]
      and "seduta IN CORSO: 300 mila azioni finora = 30% di una seduta media, in 90 minuti su 390" in _blk489["AAA"]
      and "INSIEME, se eseguiti tutti ai limiti: 30.000 $ su 3 nomi" in _ro489 and "fino agli stop 1.600 $" in _ro489
      and "DDD (eseguito il 09/10)" in _ro489 and "lo stop resta quello del pavimento sotto il limite" in _ro489,
      _ro489[:1500])
check("v489 resa: senza sezione il blocco lo dichiara; senza ordini attivi lo dice; un ordine non valutabile resta scritto",
      "NON trovata" in NL.righe_ordini(None)[0]
      and "nessuno attivo" in NL.righe_ordini({"righe": [], "insieme": None, "inattivi": []})[0]
      and "non valutabile" in "\n".join(NL.righe_ordini(_err489)))

# --- la media sui pavimenti: solo sotto il carico, con la funzione della media, e il peso al valore di oggi ---
_md489 = {"fx": 1.12, "valore": 100000.0, "trim": {}, "rlibro": {}, "rqqq": {}, "rend": {}}
_mp489 = NL.media_pavimenti(_pv489, 105.0, 10, 0.05, _md489, "PPP", 110.0)
_mpn489 = NL.media_pavimenti(_pv489, 95.0, 10, 0.05, _md489, "PPP", 110.0)
_m100 = NL.media_aritmetica(100.0, 105.0, 10, 0.05, 100000.0, 1.12)
check("v489 la media sui pavimenti prende SOLO i pavimenti sotto il carico, con media_aritmetica (la stessa funzione "
      "della media al prezzo di adesso, v161), e il peso dopo al valore di OGGI (posizione e libro alla stessa data)",
      [x["pavimento"]["alto"] for x in _mp489] == [100, 90] and [x["pavimento"]["alto"] for x in _mpn489] == [90]
      and NL.media_pavimenti(_pv489, 85.0, 10, 0.05, _md489, "PPP", 110.0) == []
      and _mp489[0]["media"]["carico_dopo"] == _m100["carico_dopo"] and _mp489[0]["media"]["azioni"] == _m100["azioni"]
      and abs(_mp489[0]["media"]["peso_dopo"] - (10 * 110.0 + _m100["spesa"]) / (100000.0 + _m100["spesa"])) < 1e-12,
      str(_mp489)[:400])
_tn489 = NL.tenuta_posizioni(["PPP", "RRR"], {"PPP": _b489["AAA"], "RRR": _b489["AAA"]}, {"PPP": _riga481(), "RRR": _riga481()},
                             _sem481(), {"PPP": 110.0, "RRR": 110.0}, {"PPP": 105.0, "RRR": 50.0}, {"PPP": 10, "RRR": 10},
                             {"PPP": 0.05, "RRR": 0.05}, _ny489, [], _md489, {"PPP": _pv489, "RRR": _pv489})
_rt489r = "\n".join(NL.righe_tenuta(_tn489))
_tn489_no = NL.tenuta_posizioni(["PPP"], {"PPP": _b489["AAA"]}, {"PPP": _riga481()}, _sem481(), {"PPP": 110.0},
                                {"PPP": 105.0}, {"PPP": 10}, {"PPP": 0.05}, _ny489, [], _md489)
check("v489 resa della tenuta: ogni posizione porta i pavimenti; sotto il carico la media sui pavimenti con lo stop; chi "
      "ha tutti i pavimenti sopra il carico si nomina una volta in fondo (è un incremento, non una media); senza "
      "pavimenti calcolati la resa tace",
      "pavimenti: 100,00 (-9,1%, 1 tocco) stop 98,00 · 90,00 (-18,2%, 1 tocco) stop 88,00" in _rt489r
      and "media sui pavimenti (sotto il carico 105,00" in _rt489r and "a 100,00 →" in _rt489r and "a 90,00 →" in _rt489r
      and "nessun pavimento sotto il carico per RRR" in _rt489r
      and "pavimenti:" not in "\n".join(NL.righe_tenuta(_tn489_no)), _rt489r[-1800:])

# --- il volume della seduta in corso: solo a seduta aperta, con la quota di oggi, e la media senza la barra in formazione ---
_vb489 = _barre474(_sale, fine="2026-10-08")
_vs489 = lambda t, adesso, b=_vb489: ROT.volume_seduta(t, b, adesso)
_ts489 = {"seduta_quota": "2026-10-09", "vol_oggi": 300_000}
_inc489 = _barre474(_sale, fine="2026-10-09", vol=[1_000_000] * 249 + [5_000_000])
check("v489 il volume della seduta in corso: a seduta aperta, con la quota di oggi, sulle 20 sedute CONCLUSE (la barra in "
      "formazione esce dalla media); prima dell'apertura, dopo la campana, nel fine settimana o con la quota di un altro "
      "giorno è None",
      abs(_vs489(_ts489, _ny489)["pct_media"] - 30) < 1e-9 and _vs489(_ts489, _ny489)["minuti"] == 90
      and abs(_vs489(_ts489, _ny489, _inc489)["pct_media"] - 30) < 1e-9
      and _vs489(_ts489, _dt474(2026, 10, 9, 9, 0, tzinfo=_NY474)) is None
      and _vs489(_ts489, _dt474(2026, 10, 9, 16, 5, tzinfo=_NY474)) is None
      and _vs489({**_ts489, "seduta_quota": "2026-10-10"}, _dt474(2026, 10, 10, 11, 0, tzinfo=_NY474)) is None
      and _vs489({**_ts489, "seduta_quota": "2026-10-08"}, _ny489) is None, str(_vs489(_ts489, _ny489)))
check("v489 la riga dei volumi aggiunge la seduta in corso solo quando c'è",
      "seduta IN CORSO: 300 mila azioni finora = 30%" in ROT.riga_volumi({"vol_seduta_corso": _vs489(_ts489, _ny489)})
      and "IN CORSO" not in ROT.riga_volumi({}))

# --- le date dei conti dichiarate dall'emittente ---
from datetime import date as _gd489, timedelta as _tdd489
_cd489 = ROT.brief.leggi_conti_dichiarati("## 1octies. CONTI DICHIARATI DALL'EMITTENTE\n| Nome | Conti | Fonte | Depositato |\n"
                                          "|---|---|---|---|\n| SKHY | 2026-10-28 | 6-K | 2026-10-14 |\n| XXX | n.d. | x | y |\n"
                                          "## 2. ALTRO\n| ZZZ | 2026-10-29 | a | b |\n")
_cc489 = ROT.brief.con_conti_dichiarati(
    [{"tk": "SKHY", "data": "2026-10-27", "giorni": 12}, {"tk": "MU", "data": "2026-10-20", "giorni": 5}],
    {"SKHY", "MU", "OLD", "FAR"}, _gd489(2026, 10, 15), 45,
    [{"tk": "SKHY", "data": "2026-10-28", "fonte": "6-K", "depositato": "2026-10-14"},
     {"tk": "OLD", "data": "2026-10-10", "fonte": "x", "depositato": "y"},
     {"tk": "FAR", "data": "2026-12-31", "fonte": "x", "depositato": "y"},
     {"tk": "NON", "data": "2026-10-20", "fonte": "x", "depositato": "y"}])
check("v489 le date dichiarate dall'emittente: si leggono solo dentro il loro titolo e solo con una data vera; vince "
      "l'emittente e la data di Nasdaq resta accanto; una data passata, oltre la finestra o di un nome non cercato non "
      "entra; ogni voce porta la sua fonte e l'elenco resta in ordine di data",
      # v510 — la quinta colonna (l'ORA dichiarata) e' facoltativa: senza, l'ora e' None, mai indovinata
      _cd489 == [{"tk": "SKHY", "data": "2026-10-28", "fonte": "6-K", "depositato": "2026-10-14", "ora": None}]
      and ROT.brief.leggi_conti_dichiarati("## 1. POSIZIONI\n") is None
      and [(c["tk"], c["data"]) for c in _cc489] == [("MU", "2026-10-20"), ("SKHY", "2026-10-28")]
      and _cc489[1]["nasdaq"] == "2026-10-27" and _cc489[1]["giorni"] == 13 and "dichiarata dall'emittente" in _cc489[1]["fonte"]
      and _cc489[0]["fonte"] == "calendario Nasdaq", str(_cc489))
_or_tg, _or_lc = ROT.brief._trim_giorno, ROT.brief.leggi_conti_dichiarati
_dd489 = (_dt474.now(_tz.utc).date() + _tdd489(days=3)).isoformat()
try:
    ROT.brief._trim_giorno = lambda g: (g, [], None)
    ROT.brief.leggi_conti_dichiarati = lambda testo=None: [{"tk": "SKHY", "data": _dd489, "fonte": "6-K", "depositato": "x"}]
    _ct489 = ROT.brief.calendario_trimestrali(["SKHY"], giorni=10)
finally:
    ROT.brief._trim_giorno, ROT.brief.leggi_conti_dichiarati = _or_tg, _or_lc
check("v489 collegamento: il calendario delle trimestrali aggiunge davvero le date dichiarate dall'emittente — provato "
      "eseguendolo con Nasdaq muto, non leggendo il sorgente",
      [(a["tk"], a["data"]) for a in _ct489["attesi"]] == [("SKHY", _dd489)], str(_ct489))
check("v489 la trimestrale dice da quale fonte viene, e se Nasdaq dice un'altra data la scrive accanto; la scadenza del "
      "libro marca la data dell'emittente",
      "(13 g, dichiarata dall'emittente: 6-K" in ROT.riga_trimestrale({"trimestrale": _cc489[1]})
      and "il calendario Nasdaq dice 2026-10-27" in ROT.riga_trimestrale({"trimestrale": _cc489[1]})
      and "(5 g, calendario Nasdaq)" in ROT.riga_trimestrale({"trimestrale": {"data": "2026-10-20", "giorni": 5}})
      and "SKHY 2026-10-28 (13 g, dichiarata dall'emittente)" in "\n".join(NL.righe_attesa(NL.costo_attesa(
          100000.0, 0.4, 0.03, 0.04, {"attesi": _cc489, "finestra": 45}, ["SKHY", "MU"])))
      and "MU 2026-10-20 (5 g)" in "\n".join(NL.righe_attesa(NL.costo_attesa(
          100000.0, 0.4, 0.03, 0.04, {"attesi": _cc489, "finestra": 45}, ["SKHY", "MU"]))))

# --- collegamenti: la quota porta la seduta, calcola e sintesi portano ordini e pavimenti ---
_oq489 = ROT.brief.quota
try:
    ROT.brief.quota = lambda tk: {"p": 110.0, "cp": -1.0, "v": 123456, "l": 104.5, "h": 112.0, "td": "2026-10-09",
                                  "u": "Oct 9, 2026, 11:00 AM EDT", "ms": "open"}
    _tq489 = ROT.brief.tecnica("AAA", d=_barre474(_sale, fine="2026-10-08"))
finally:
    ROT.brief.quota = _oq489
check("v489 la tecnica porta dalla quota il volume, il minimo e il massimo della seduta e l'ora dell'aggiornamento",
      tuple(_tq489.get(k) for k in ("vol_oggi", "minimo_oggi", "massimo_oggi", "quota_ora"))
      == (123456, 104.5, 112.0, "Oct 9, 2026, 11:00 AM EDT"), str(_tq489)[:300])
check("v489 collegamento in calcola: gli ordini si leggono dal libro, i loro nomi si scaricano, i pavimenti delle posizioni "
      "vanno alla tenuta e gli ordini si valutano; la scheda dei sorvegliati porta il volume della seduta",
      "ordini = leggi_ordini()" in _calc474 and "set(in_ordine)" in _calc474 and "aperte + in_ordine" in _calc474
      # v492 — riagganciato all'invariante: la chiamata passa i pavimenti dopo decisioni e media (prima pretendeva la
      #   parentesi chiusa subito dopo, e i due argomenti nuovi della lettura a 5 anni lo hanno fatto andare rosso)
      and "decisioni, media, pav" in _calc474 and 'out["ordini"] = valuta_ordini(ordini, B, TEC, BL,' in _calc474
      and '"vol_seduta_corso": volume_seduta(t, barre)' in _corpo_di(Path(ROT.__file__).read_text(), "scheda"))
_o489s = {**_o483, "ordini": _o489}
check("v489 collegamento: la sintesi STAMPA il blocco degli ordini — provato eseguendola",
      "ORDINI APERTI (LIBRO.md §1septies" in NL.sintesi(_o489s) and "AAA acquisto 100 a 105,00" in NL.sintesi(_o489s))
_ma489 = ROT.piano_ingresso({"px": 100.0, "atr": 2.0, "sma20": 104.0, "sma50": 110.0, "sma200": 150.0, "pend50": -1.0})
check("v489 il primo segnale del piano d'ingresso e quello degli ordini vengono dalla stessa funzione: la media più vicina "
      "sopra il prezzo",
      ROT.prima_media_sopra({"px": 100.0, "sma20": 104.0, "sma50": 110.0, "sma200": 150.0}) == ("media 20", 104.0)
      and ROT.prima_media_sopra({"px": 200.0, "sma20": 104.0}) is None
      and (_ma489["primo_segnale"] is None or _ma489["primo_segnale"][0] == "media 20"), str(_ma489.get("primo_segnale")))

# --- il libro e il formato: le sezioni ci sono, si leggono, e le regole coincidono col codice ---
_ol489 = NL.leggi_ordini(_lib474)
_cl489 = ROT.brief.leggi_conti_dichiarati(_lib474)
check("v489 il libro vero si legge: la sezione degli ordini c'è e ogni riga ha quantità, limite e verso leggibili (lo stato "
      "degli ordini non si fissa qui: lo decide il CEO); i conti dichiarati hanno una data e una fonte",
      _ol489 is not None and all(o["qta"] and o["limite"] and o["verso"] for o in _ol489)
      and _cl489 is not None and all(re.match(r"\d{4}-\d{2}-\d{2}$", c["data"]) and len(c["fonte"]) > 3 for c in _cl489),
      str((_ol489, _cl489))[:400])
_sb489 = _lib474[_lib474.find("**Storno o discesa"):_lib474.find("## 1quinquies")]
check("v489 la regola storno/discesa sta in LIBRO.md §1bis con le definizioni del codice: STORNO = tendenza intatta o in "
      "correzione, DISCESA = tendenza rotta, lo stop resta quello del pavimento sotto il limite",
      "**STORNO**" in _sb489 and "intatta o in correzione" in _sb489 and "**DISCESA**" in _sb489
      and "tendenza rotta" in _sb489 and "lo stop resta quello del pavimento sotto il limite" in _sb489
      and "se nella seduta il" in _sb489, _sb489[:300])
_cl489f = AN.checklist() or ""
check("v489 il formato porta gli ordini aperti, la media sui pavimenti, i volumi della seduta, l'ordine d'interesse coi suoi "
      "criteri, e il registro delle richieste del 15/10",
      "il blocco **ORDINI APERTI**" in _cl489f and "**media sui pavimenti**" in _cl489f and "seduta in corso" in _cl489f
      and "7d-ter. **gli ingressi in ordine d'interesse**" in _cl489f and "non un punteggio del sistema" in _cl489f
      and "gli ordini aperti seguiti a ogni analisi" in _cl489f and "le date dei conti dichiarate" in _cl489f)


# ================================================================ v490 — gli ordini giornalieri e la liquidità bloccata
# Il CEO, 15/10/2026 sera: «Ordini giornalieri per ora» e «Liquidità è 56.600 euro senza contare la liquidità bloccata
# per gli ordini non ancora eseguiti». Un ordine giornaliero, dopo la campana della sua seduta, non è più attivo: è
# ESEGUITO o SCADUTO, e lo sa il conto. Senza questo l'analisi del mattino dopo lo mostrava ancora attivo e ne contava la
# spesa come liquidità bloccata (un registro che invecchia da solo, v410). Ogni stato si COSTRUISCE (v425, v429): orari
# fissi, barre sintetiche.
_lib490 = ("## 1septies. ORDINI APERTI — x\n\n| Nome | Verso | Quantità | Limite | Inserito | Stato | Validità |\n"
           "|---|---|---|---|---|---|---|\n| AAA | acquisto | 100 | 105,00 | 2026-10-09 | attivo | giornaliero |\n"
           "| BBB | acquisto | 100 | 95,00 | 2026-10-09 | attivo | Fino a revoca |\n"
           "| CCC | acquisto | 100 | 100,00 | 2026-10-09 | attivo |\n"
           "| DDD | acquisto | 10 | 50,00 | 2026-10-09 | attivo | GTD 20/10 |\n"
           "| EEE | acquisto | 10 | 50,00 | ieri | attivo | giornaliera |\n")
_or490 = NL.leggi_ordini(_lib490)
check("v490 la validità si legge dall'ultima colonna senza spostare le prime sei: giornaliero, fino a revoca, non "
      "dichiarata (None), un testo non riconosciuto resta com'è scritto",
      [o["validita"] for o in _or490] == ["giornaliero", "fino a revoca", None, "gtd 20/10", "giornaliero"]
      and [o["tk"] for o in _or490] == ["AAA", "BBB", "CCC", "DDD", "EEE"] and _or490[1]["limite"] == 95.0
      and all(o["attivo"] for o in _or490) and _or490[3]["validita_testo"] == "GTD 20/10"
      and _or490[0]["inserito"] == "2026-10-09", str(_or490))

_bA490 = _barre474(_sale, fine="2026-10-09")              # la barra del 09/10 ha il minimo a ~222: non tocca 105
_bA490t = [dict(x) for x in _bA490]
_bA490t[-1]["l"] = 104.0                                   # qui la seduta del 09/10 ha toccato il limite (105)
def _vo490(adesso, barre_a=None, cassa=100000.0):
    b = {"AAA": barre_a or _bA490, "BBB": _b489["BBB"], "CCC": _b489["CCC"]}
    t = {"AAA": _tec489(), "BBB": _tec489(lo=96.0), "CCC": _tec489()}
    return NL.valuta_ordini(_or490, b, t, {k: _lu489 for k in b}, _cal489, {}, _sem481(), _rl489, _rq489,
                            100000.0, 1.12, adesso, cassa_eur=cassa)
_in490 = _vo490(_ny489)                                                    # 09/10 alle 11:00: seduta aperta
_ch490 = _vo490(_dt474(2026, 10, 9, 16, 30, tzinfo=_NY474))               # lo stesso giorno, dopo la campana
_lu490 = _vo490(_dt474(2026, 10, 12, 10, 0, tzinfo=_NY474), _bA490t)       # il lunedì dopo
_qu490 = _vo490(_dt474(2026, 10, 9, 16, 30, tzinfo=_NY474), _b489["AAA"])  # senza la barra del 09/10: decide la quota
def _tk490(o):
    return [x["tk"] for x in o["righe"]]
check("v490 un ordine giornaliero è attivo durante la sua seduta e non più dopo la campana — lo stesso giorno e i giorni "
      "dopo; fino a revoca e senza validità dichiarata restano attivi; una data illeggibile non si decide",
      _tk490(_in490) == ["AAA", "BBB", "CCC", "DDD", "EEE"] and _tk490(_ch490) == ["BBB", "CCC", "DDD", "EEE"]
      and _tk490(_lu490) == ["BBB", "CCC", "DDD", "EEE"] and _in490["chiusi"] == []
      and [o["tk"] for o in _ch490["chiusi"]] == ["AAA"] and [o["tk"] for o in _lu490["chiusi"]] == ["AAA"],
      str((_tk490(_in490), _tk490(_ch490), _tk490(_lu490), [o["tk"] for o in _ch490.get("chiusi", [])])))
_c490 = [((o.get("chiusi") or [{}])[0]).get("toccato") for o in (_ch490, _lu490, _qu490)]
check("v490 eseguito o scaduto dal minimo di QUELLA seduta: sopra il limite = scaduto, al limite o sotto = può essere "
      "eseguito; la barra della seduta vince sulla quota, e senza barra decide la quota della stessa seduta",
      _c490 == [False, True, True] and abs(_ch490["chiusi"][0]["minimo_seduta"] - 224.5 * 0.99) < 1e-9
      and _qu490["chiusi"][0]["minimo_seduta"] == 104.0, str(_c490))
_imp490 = 100 * 105 + 100 * 95 + 100 * 100 + 10 * 50 + 10 * 50          # gli acquisti attivi, anche i non valutabili
check("v490 la liquidità bloccata è la spesa ai limiti degli ordini ATTIVI (anche di quelli non valutabili: il broker la "
      "blocca lo stesso), in euro al cambio; la libera è la liquidità di LIBRO.md §1 meno la bloccata; dopo la campana "
      "l'ordine giornaliero non blocca più niente",
      abs(_in490["insieme"]["impegnata_usd"] - _imp490) < 1e-6
      and abs(_in490["insieme"]["impegnata_eur"] - _imp490 / 1.12) < 1e-6
      and abs(_in490["insieme"]["libera_eur"] - (100000.0 - _imp490 / 1.12)) < 1e-6
      and abs(_ch490["insieme"]["impegnata_usd"] - (_imp490 - 100 * 105)) < 1e-6,
      str((_in490["insieme"].get("impegnata_usd"), _ch490["insieme"].get("impegnata_usd"))))
_r490 = "\n".join(NL.righe_ordini(_in490))
check("v490 resa: la testa porta la validità — la scadenza giornaliera in ora italiana, fino a revoca, non dichiarata o "
      "non riconosciuta, la data illeggibile; l'INSIEME porta la liquidità bloccata e la libera",
      "giornaliero: scade alla campana delle 22:00 italiane del 09/10, se non eseguito" in _r490
      and "BBB acquisto 100 a 95,00 (inserito 2026-10-09) · fino a revoca" in _r490
      and "CCC acquisto 100 a 100,00 (inserito 2026-10-09) · validità non dichiarata" in _r490
      and "validità «GTD 20/10» non riconosciuta" in _r490 and "la data d'inserimento non si legge" in _r490
      and f"liquidità bloccata dagli ordini attivi ≈ {NL._it(_imp490 / 1.12, 0)} €" in _r490
      and f"libera ≈ {NL._it(100000.0 - _imp490 / 1.12, 0)} € sui 100.000 € di LIBRO.md §1" in _r490, _r490[:2500])
_rc490 = "\n".join(NL.righe_ordini(_lu490))
_rx490 = "\n".join(NL.righe_ordini(_ch490))
check("v490 resa degli ordini chiusi: fuori dagli attivi, nominati con la loro seduta e col minimo accanto al limite — "
      "ESEGUITO possibile o SCADUTO senza esecuzione",
      "ordini GIORNALIERI di sedute già chiuse: ESEGUITI o SCADUTI" in _rc490
      and ("AAA acquisto 100 a 105,00 (seduta del 2026-10-09) · il minimo della seduta (104,00) ha raggiunto il limite: "
           "può essere stato ESEGUITO") in _rc490
      and f"({NL._it(224.5 * 0.99)}) non ha raggiunto il limite: SCADUTO senza esecuzione" in _rx490
      and "\n  AAA acquisto" not in _rc490 and "\n  AAA acquisto" not in _rx490, _rc490[-1500:])
_nc490 = "\n".join(NL.righe_ordini(_vo490(_ny489, cassa=None)))
check("v490 senza la liquidità di LIBRO.md la libera non si calcola, e lo si dice invece di stamparne una",
      "la liquidità di LIBRO.md §1 non si legge: la libera non si calcola" in _nc490 and "libera ≈" not in _nc490,
      _nc490[-700:])
_dst490 = [NL.chiusura_seduta(g) for g in ("2026-10-15", "2026-10-27", "2026-11-03", "2026-03-10")]
check("v490 la campana in ora italiana viene dal fuso, mai da uno scarto a mano: 22:00 di solito, 21:00 nelle settimane "
      "in cui le due ore legali non coincidono (fine ottobre, marzo); un giorno illeggibile non ha campana",
      [x.hour if x else None for x in _dst490] == [22, 21, 22, 21] and NL.chiusura_seduta("ieri") is None, str(_dst490))
check("v490 la seduta di un giorno finisce alla campana delle 16:00 di New York (la regola di brief.dopo_la_campana, "
      "v485): alle 15:59 no, alle 16:00 sì, il giorno dopo sì, il giorno prima no",
      [NL.seduta_finita("2026-10-09", _dt474(2026, 10, 9, h, m, tzinfo=_NY474)) for h, m in ((15, 59), (16, 0))]
      == [False, True] and NL.seduta_finita("2026-10-09", _dt474(2026, 10, 10, 9, 0, tzinfo=_NY474)) is True
      and NL.seduta_finita("2026-10-09", _dt474(2026, 10, 8, 18, 0, tzinfo=_NY474)) is False)
check("v490 collegamento in calcola: la liquidità di LIBRO.md arriva agli ordini aperti",
      "cassa_eur=cassa_eur" in _calc474.split("valuta_ordini(")[1][:300], _calc474.split("valuta_ordini(")[1][:300])
_lv490 = NL.testo_libro()
_s1_490 = _lv490[_lv490.find("## 1. POSIZIONI"):_lv490.find("\n## 1bis")]
check("v490 LIBRO.md §1 dichiara la liquidità IN TUTTO, bloccata compresa: è la premessa su cui la libera si calcola "
      "togliendo gli ordini attivi",
      any("Liquidità:" in r and "bloccata compresa" in r for r in _s1_490.splitlines()), _s1_490[:300])

# ================================================================ v491 — dopo l'ultima verifica, dalle barre a 5 minuti
# Il 15/10/2026 ORCL, OKLO e SMCI hanno toccato i loro limiti fra le 15:30 e le 15:54 italiane; alle 18:02 il conto li
# mostrava ancora attivi e non eseguiti; dopo, nessuno è più sceso al limite. La resa della v490 diceva «può essere
# stato ESEGUITO, se l'ordine era già sul conto in quel momento»: vera, e incapace di distinguere. L'ultima verifica
# (colonna «Attivo alle») separa il prima dal dopo. Ogni stato si COSTRUISCE (v425, v429): barre sintetiche, orari fissi.
from datetime import timezone as _tz491
def _b5_491(giorno, minimi=None, massimi=None, fino="16:00", base=106.0):
    """Barre a 5 minuti sintetiche di una seduta (ora di New York): minimo `base`, massimo base+1, salvo le eccezioni."""
    g = _giorno474.fromisoformat(giorno)
    t = _dt474(g.year, g.month, g.day, 9, 30, tzinfo=_NY474)
    hh, mm = map(int, fino.split(":"))
    stop = _dt474(g.year, g.month, g.day, hh, mm, tzinfo=_NY474)
    out = []
    while t < stop:
        k = t.strftime("%H:%M")
        lo = (minimi or {}).get(k, base)
        hi = (massimi or {}).get(k, base + 1.0)
        out.append({"dt": t, "o": base, "h": max(hi, lo), "l": lo, "c": base, "v": 1000})
        t += _td474(minutes=5)
    return out
def _ord491(alle="18:02", lim=100.0, verso="acquisto", giorno="2026-10-15"):
    return {"tk": "AAA", "verso": verso, "verso_testo": verso, "limite": lim, "qta": 100, "inserito": giorno,
            "attivo_alle": NL.ora_attivo(alle, giorno), "attivo_alle_testo": alle}
_DV491 = lambda o, **k: NL.dopo_verifica(o, _b5_491(o["inserito"], **k))

_oa491 = [NL.ora_attivo(a, g) for a, g in (("18:02", "2026-10-15"), ("15:40", "2026-10-27"), ("15:40", "2026-11-03"))]
check("v491 «Attivo alle» è ORA ITALIANA e diventa ora di New York dal fuso, mai da uno scarto a mano: 18:02 del 15/10 "
      "= 12:02, 15:40 del 27/10 (la settimana in cui le due ore legali non coincidono) = 10:40, 15:40 del 03/11 = "
      "09:40; un giorno esplicito vince su quello d'inserimento; vuoto, illeggibile o fuori scala = None",
      [x.astimezone(_NY474).strftime("%H:%M") for x in _oa491] == ["12:02", "10:40", "09:40"]
      and NL.ora_attivo("2026-10-14 9.30", "2026-10-15").strftime("%Y-%m-%d %H:%M") == "2026-10-14 09:30"
      and [NL.ora_attivo(a, "2026-10-15") for a in ("", "ieri", "25:00", "18:75")] == [None] * 4,
      str([x.isoformat() for x in _oa491]))

_lib491 = ("## 1septies. ORDINI APERTI — x\n\n| Nome | Verso | Quantità | Limite | Inserito | Stato | Validità | Attivo alle |\n"
           "|---|---|---|---|---|---|---|---|\n| AAA | acquisto | 100 | 105,00 | 2026-10-09 | attivo | giornaliero | 18:02 |\n"
           "| BBB | acquisto | 100 | 105,00 | 2026-10-09 | attivo | giornaliero |  |\n"
           "| CCC | acquisto | 100 | 105,00 | 2026-10-09 | attivo | giornaliero | ieri |\n"
           "| DDD | acquisto | 100 | 95,00 | 2026-10-09 | attivo | giornaliero | 18:02 |\n")
_or491 = NL.leggi_ordini(_lib491)
check("v491 la colonna «Attivo alle» si legge in CODA, dopo la validità, senza spostare le altre: un'ora, una cella "
      "vuota, un testo illeggibile (che resta com'è scritto, per la resa)",
      [o["tk"] for o in _or491] == ["AAA", "BBB", "CCC", "DDD"] and [o["validita"] for o in _or491] == ["giornaliero"] * 4
      and _or491[0]["attivo_alle"].strftime("%Y-%m-%d %H:%M") == "2026-10-09 18:02"
      and _or491[1]["attivo_alle"] is None and _or491[2]["attivo_alle"] is None
      and _or491[2]["attivo_alle_testo"] == "ieri" and _or491[0]["limite"] == 105.0, str(_or491))

_v491 = {"prima": _DV491(_ord491(), minimi={"10:00": 99.0}),
         "dopo": _DV491(_ord491(), minimi={"10:00": 99.0, "13:00": 99.5}),
         "cavallo": _DV491(_ord491(), minimi={"12:00": 99.0}),
         "minuto_dopo": _DV491(_ord491("18:04"), minimi={"12:05": 99.0}),
         "minuto_cavallo": _DV491(_ord491("18:05"), minimi={"12:05": 99.0}),
         "soffio": _DV491(_ord491(), minimi={"13:00": 100.05}),
         "fuori_margine": _DV491(_ord491(), minimi={"13:00": 100.2}),
         "in_arrivo": _DV491(_ord491(), minimi={"10:00": 99.0}, fino="13:00"),
         "dopo_campana": _DV491(_ord491("22:30"), minimi={"10:00": 99.0}),
         "vendita_si": _DV491(_ord491(lim=110.0, verso="vendita"), massimi={"14:00": 111.0}),
         "vendita_no": _DV491(_ord491(lim=110.0, verso="vendita"), minimi={"14:00": 50.0})}
_e491 = {k: (v.get("letto"), v.get("toccato"), v.get("motivo")) for k, v in _v491.items()}
check("v491 dopo l'ultima verifica: un minimo PRIMA non esegue niente (il conto diceva «attivo»), uno DOPO sì; la barra "
      "che contiene l'ora della verifica non decide («cavallo»); l'ora annotata vale per tutto il suo minuto; a meno "
      "di MARGINE_5MIN dal limite non si decide («soffio»), oltre sì; se le barre non arrivano alla campana è «in "
      "arrivo»; dopo la campana non c'è più niente da eseguire; una vendita si esegue sul MASSIMO",
      _e491 == {"prima": (True, False, None), "dopo": (True, True, None), "cavallo": (True, None, "cavallo"),
                "minuto_dopo": (True, True, None), "minuto_cavallo": (True, None, "cavallo"),
                "soffio": (True, None, "soffio"), "fuori_margine": (True, False, None),
                "in_arrivo": (True, None, "in arrivo"), "dopo_campana": (True, False, None),
                "vendita_si": (True, True, None), "vendita_no": (True, False, None)}
      and _v491["prima"]["estremo"] == 106.0 and _v491["dopo"]["estremo"] == 99.5
      and _v491["vendita_si"]["nome"] == "massimo" and _v491["vendita_si"]["estremo"] == 111.0
      and _v491["in_arrivo"]["fino"].strftime("%H:%M") == "13:00", str(_e491))
_nl491 = [NL.dopo_verifica(_ord491(alle=""), _b5_491("2026-10-15")),
          NL.dopo_verifica(_ord491(alle="ieri"), _b5_491("2026-10-15")),
          NL.dopo_verifica(_ord491(), "barre a 5 minuti NON lette (prova)"),
          NL.dopo_verifica(_ord491(giorno="2026-10-20"), _b5_491("2026-10-15"))]
check("v491 quando non si può dire, si dice perché — mai un esito: ora non annotata, ora illeggibile, barre non lette, "
      "seduta fuori dai cinque giorni della fonte",
      [x["letto"] for x in _nl491] == [False] * 4 and "non è annotata" in _nl491[0]["perche"]
      and "«ieri» non si legge" in _nl491[1]["perche"] and _nl491[2]["perche"] == "barre a 5 minuti NON lette (prova)"
      and "non è nelle barre a 5 minuti" in _nl491[3]["perche"] and all("toccato" not in x for x in _nl491),
      str([x.get("perche") for x in _nl491]))

_vera491 = ROT.brief.jget
def _sa491(reale):
    out = []
    for g in ("2026-10-14", "2026-10-15"):
        y, m, d = map(int, g.split("-"))
        base = _dt474(y, m, d, 9, 30, tzinfo=(_NY474 if reale else _tz491.utc))
        out += [{"t": int(base.timestamp()) + 300 * i, "o": 1.0, "h": 2.0, "l": 0.5, "c": 1.0, "v": 10} for i in range(78)]
    return {"status": 200, "data": out}
try:
    ROT.brief.jget = lambda url, timeout=20: _sa491(False)
    _bb491 = ROT.brief.barre_5min("AAA")
    ROT.brief.jget = lambda url, timeout=20: _sa491(True)
    try:
        ROT.brief.barre_5min("AAA")
        _err491 = None
    except ValueError as e:
        _err491 = str(e)
finally:
    ROT.brief.jget = _vera491
check("v491 le barre a 5 minuti portano l'ora di PARETE di New York scritta come UTC, e la lettura si VERIFICA: ogni "
      "giornata deve cominciare alle 09:30; con la codifica cambiata l'ora sbaglierebbe di 4-5 ore e un prezzo di prima "
      "diventerebbe un prezzo di dopo — quindi si dichiara illeggibile, non si usa",
      len(_bb491) == 156 and _bb491[0]["dt"].strftime("%Y-%m-%d %H:%M") == "2026-10-14 09:30"
      and _bb491[0]["dt"].tzinfo is _NY474 and _bb491[-1]["dt"].strftime("%H:%M") == "15:55"
      and _err491 is not None and "09:30" in _err491 and "13:30" in _err491, str((len(_bb491), _err491)))

_chiam491 = []
def _intra491(minimi=None, fino="16:00", errore=None):
    def f(tk):
        _chiam491.append(tk)
        if errore:
            raise RuntimeError(errore)
        return _b5_491("2026-10-09", minimi=minimi, fino=fino)
    return f
def _vo491(adesso, intraday, ordini=None):
    b = {k: _bA490t for k in ("AAA", "BBB", "CCC", "DDD")}          # la seduta del 09/10 ha il minimo a 104
    t = {k: _tec489() for k in b}                                     # la quota del 09/10: minimo di oggi 104
    return NL.valuta_ordini(_or491 if ordini is None else ordini, b, t, {k: _lu489 for k in b}, _cal489, {},
                            _sem481(), _rl489, _rq489, 100000.0, 1.12, adesso, cassa_eur=100000.0, intraday=intraday)
_LUN491 = _dt474(2026, 10, 12, 10, 0, tzinfo=_NY474)
_chiam491.clear()
_s491 = _vo491(_LUN491, _intra491(minimi={"10:00": 104.0}))
_cs491 = {o["tk"]: o for o in _s491["chiusi"]}
_rs491 = "\n".join(NL.righe_ordini(_s491))
check("v491 le barre a 5 minuti si chiedono SOLO quando servono: un limite raggiunto nella seduta E un'ora di verifica "
      "annotata — e una volta per nome; un ordine non toccato (DDD) o senza ora (BBB, CCC) non costa una richiesta",
      _chiam491 == ["AAA"] and _cs491["DDD"]["verifica"] is None and _cs491["DDD"]["toccato"] is False
      and _cs491["AAA"]["verifica"]["toccato"] is False, str(_chiam491))
check("v491 resa degli ordini chiusi: il limite raggiunto PRIMA della verifica e non dopo = SCADUTO, col minimo dopo e "
      "la distanza dal limite; senza ora, o con un'ora illeggibile, resta la frase della v490 e si dice il perché",
      ("AAA acquisto 100 a 105,00 (seduta del 2026-10-09) · il minimo della seduta (104,00) ha raggiunto il limite, ma "
       "prima delle 18:02 italiane, quando l'ordine risultava ancora attivo e non eseguito: dopo, il minimo è stato "
       "106,00 (+1,0% dal limite) → SCADUTO senza esecuzione") in _rs491
      and ("BBB acquisto 100 a 105,00 (seduta del 2026-10-09) · il minimo della seduta (104,00) ha raggiunto il limite: "
           "può essere stato ESEGUITO, se l'ordine era già sul conto in quel momento · l'ora dell'ultima verifica non è "
           "annotata") in _rs491
      and "«Attivo alle» «ieri» non si legge" in _rs491
      and "DDD acquisto 100 a 95,00 (seduta del 2026-10-09) · il minimo della seduta (104,00) non ha raggiunto il limite: "
          "SCADUTO" in _rs491, _rs491[-1600:])
_t491 = "\n".join(NL.righe_ordini(_vo491(_LUN491, _intra491(minimi={"10:00": 104.0, "13:00": 104.5}))))
_x491 = "\n".join(NL.righe_ordini(_vo491(_LUN491, _intra491(errore="rete giù"))))
check("v491 il limite raggiunto anche DOPO la verifica = può essere stato ESEGUITO; barre non lette = la frase della "
      "v490 col perché, MAI uno SCADUTO dedotto da un dato che manca",
      ("il minimo della seduta (104,00) ha raggiunto il limite, e anche DOPO le 18:02 italiane, quando l'ordine "
       "risultava ancora attivo e non eseguito (minimo dopo: 104,50): può essere stato ESEGUITO") in _t491
      and "barre a 5 minuti NON lette (rete giù)" in _x491
      and "AAA acquisto 100 a 105,00 (seduta del 2026-10-09) · il minimo della seduta (104,00) ha raggiunto il limite: " \
          "può essere stato ESEGUITO" in _x491 and "\n    AAA" in _x491
      and "SCADUTO" not in [r for r in _x491.splitlines() if r.strip().startswith("AAA")][0], _x491[-900:])
_or491b = NL.leggi_ordini(_lib491.replace("| giornaliero | 18:02 |\n| BBB", "| giornaliero | 2026-10-08 18:02 |\n| BBB"))
_ab491 = {o["tk"]: o for o in _vo491(_LUN491, _intra491(), _or491b)["chiusi"]}["AAA"]
check("v491 un'ultima verifica di un altro giorno non separa il prima dal dopo di QUESTA seduta: si dichiara",
      _ab491["verifica"]["letto"] is False and "non è della seduta del 2026-10-09" in _ab491["verifica"]["perche"],
      str(_ab491.get("verifica")))
_ALLE14_491 = _dt474(2026, 10, 9, 14, 0, tzinfo=_NY474)              # seduta aperta: l'ordine è ancora attivo
_at491 = NL.valuta_ordini(_or491[:1], {"AAA": _bA490t}, {"AAA": _tec489()}, {"AAA": _lu489}, _cal489, {}, _sem481(),
                          _rl489, _rq489, 100000.0, 1.12, _ALLE14_491, cassa_eur=100000.0,
                          intraday=_intra491(minimi={"10:00": 104.0}, fino="14:00"))
_ra491 = "\n".join(NL.righe_ordini(_at491))
check("v491 durante la seduta: la testa porta l'ultima verifica, e «il minimo di oggi ha toccato il limite» dice se è "
      "successo prima o dopo — finora, fino all'ultima barra letta, in ora italiana",
      _at491["righe"][0]["toccato_oggi"] is True
      and "AAA acquisto 100 a 105,00 (inserito 2026-10-09, attivo e non eseguito alle 18:02 italiane)" in _ra491
      and ("il minimo di oggi (104,00) ha raggiunto il limite, ma prima delle 18:02 italiane, quando l'ordine risultava "
           "ancora attivo e non eseguito: dopo, il minimo è stato 106,00 (+1,0% dal limite), fino alle 20:00 → finora "
           "non eseguito") in _ra491
      and "se l'ordine era già attivo in quel momento" not in _ra491, _ra491[:1400])
check("v491 collegamento in calcola: le barre a 5 minuti arrivano agli ordini aperti",
      "intraday=brief.barre_5min" in _calc474.split("valuta_ordini(")[1][:400], _calc474.split("valuta_ordini(")[1][:400])
_lv491 = NL.testo_libro()
_s7_491 = _lv491[_lv491.find("## 1septies"):_lv491.find("\n## 1octies")]
check("v491 LIBRO.md §1septies ha la colonna «Attivo alle» in coda e ogni ora scritta si legge: un'ora illeggibile "
      "farebbe tornare la resa al dubbio della v490 senza che nessuno se ne accorga",
      "| Validità | Attivo alle |" in _s7_491
      and all(o["attivo_alle"] is not None or not o["attivo_alle_testo"].strip() for o in (NL.leggi_ordini() or [])),
      _s7_491[:400])

# ================================================================ v492 — lettura a 5 anni, veicolo di quotazione, P/E
# Decisione del CEO del 16/10/2026: "Si" alla lettura a 5 anni in ogni ingresso, "inoltre inserisci anche il fattore P/e
# come metrica di analisi delle azioni". Gli stati si COSTRUISCONO (v425, v429): oggi OKLO ha il veicolo nello storico e
# SKHY e' quotato da 13 settimane, domani potrebbero non esserci piu' nomi cosi'.
_d492 = _giorno474
def _giorni492(n, inizio="2021-10-18"):
    g, out = _d492.fromisoformat(inizio), []
    while len(out) < n:
        if g.weekday() < 5:
            out.append(g.isoformat())
        g += _td474(days=1)
    return out
def _serie492(chiusure, inizio="2021-10-18", lo=None, hi=None):
    """Barre giornaliere col minimo e il massimo dati (default chiusura -/+ 1%)."""
    return [{"t": t, "o": c, "h": (hi[i] if hi else c * 1.01), "l": (lo[i] if lo else c * 0.99), "c": c, "a": c, "v": 1000}
            for i, (t, c) in enumerate(zip(_giorni492(len(chiusure), inizio), chiusure))]
# un sabato a mezzogiorno di New York: tutte le settimane della serie sono concluse
_DOPO492 = _dt474(2026, 10, 17, 12, 0, tzinfo=_NY474)

# --- le chiusure settimanali: l'ultima seduta della settimana, e la settimana in corso NON entra fino al venerdi' 16:00 ---
_sw492 = _serie492([10 + i for i in range(10)], inizio="2026-10-05")       # due settimane: lun 05/10 - ven 16/10
_venerdi_prima = ROT.settimane_concluse(_sw492, _dt474(2026, 10, 16, 15, 59, tzinfo=_NY474))
_venerdi_dopo = ROT.settimane_concluse(_sw492, _dt474(2026, 10, 16, 16, 0, tzinfo=_NY474))
check("v492 chiusure settimanali: l'ultima seduta della settimana, per data; la settimana in corso entra solo dalle 16:00 "
      "di New York del suo venerdi' — col fuso, non con uno scarto",
      _venerdi_prima == [("2026-10-09", 14)] and _venerdi_dopo == [("2026-10-09", 14), ("2026-10-16", 19)],
      str((_venerdi_prima, _venerdi_dopo)))
_sv492 = _serie492([10, 11, 12, 13], inizio="2026-03-30")                   # lun 30/03 - gio 02/04, venerdi' santo chiuso
check("v492 una settimana senza la seduta del venerdi' (festiva) si chiude lo stesso dopo le 16:00 di quel venerdi', con la "
      "chiusura del giovedi': un giorno di ritardo dichiarato, non un prezzo inventato",
      ROT.settimane_concluse(_sv492, _dt474(2026, 4, 2, 17, 0, tzinfo=_NY474)) == []
      and ROT.settimane_concluse(_sv492, _dt474(2026, 4, 3, 16, 0, tzinfo=_NY474)) == [("2026-04-02", 13)])

# --- le medie a 30, 50 e 200 settimane: la media delle ultime k chiusure, la pendenza su 13, mai su meno settimane ---
_c492 = [50.0 + (i % 7) * 0.5 + i * 0.01 for i in range(1300)]                 # ~260 settimane
_s492 = _serie492(_c492)
_l492 = ROT.lettura_5anni(_s492, 60.0, _DOPO492)
_w492 = [c for _, c in ROT.settimane_concluse(_s492, _DOPO492)]
_att492 = {k: sum(_w492[-k:]) / k for k in (30, 50, 200)}
_pen492 = {k: (sum(_w492[-k:]) / k) / (sum(_w492[-k - 13:-13]) / k) - 1 for k in (30, 50, 200)}
check("v492 le medie settimanali sono la media delle ultime k chiusure settimanali concluse, con la distanza del prezzo e la "
      "pendenza su 13 settimane — ricalcolate qui, a mano, sulle stesse settimane",
      _l492 is not None and all(abs(_l492["medie"][k]["valore"] - _att492[k]) < 1e-9
                                and abs(_l492["medie"][k]["dist_pct"] - (60.0 / _att492[k] - 1) * 100) < 1e-9
                                and abs(_l492["medie"][k]["pend_pct"] - _pen492[k] * 100) < 1e-9 for k in (30, 50, 200)),
      str(_l492 and _l492["medie"]))
_cor492 = ROT.lettura_5anni(_serie492(_c492[:400]), 60.0, _DOPO492)                # ~80 settimane, come CRWV
check("v492 con meno settimane della media, la media e' n.d. e la riga dice quante ne servono e quante ce ne sono — mai "
      "una media calcolata su meno",
      _cor492["medie"][200] is None and _cor492["medie"][50] is not None and _cor492["breve"] is True
      and "200 n.d. (servono 200 settimane, ce ne sono 80)" in "\n".join(ROT.righe_5anni(_cor492)),
      "\n".join(ROT.righe_5anni(_cor492))[:500])

# --- massimo, minimo, posizione e rialzo restituito, su un percorso costruito: da 10 a 100, poi giu' a 40 ---
_p492 = [10.0] * 50 + [10.0 + 90.0 * i / 400 for i in range(1, 401)] + [100.0 - 60.0 * i / 300 for i in range(1, 301)]
_m492 = ROT.lettura_5anni(_serie492(_p492, lo=_p492, hi=_p492), 40.0, _DOPO492)
check("v492 massimo e minimo con la data, posizione nell'intervallo (0 = minimo, 100 = massimo) e quota del rialzo — dal "
      "minimo che precede il massimo al massimo — che il prezzo ha gia' restituito: da 10 a 100 e giu' a 40 = 33/100 e 67%",
      _m492["massimo"]["prezzo"] == 100.0 and _m492["minimo"]["prezzo"] == 10.0
      and abs(_m492["posizione"] - 100 / 3) < 1e-9 and _m492["rialzo"]["restituito_pct"] is not None
      and abs(_m492["rialzo"]["restituito_pct"] - 200 / 3) < 1e-9
      and _m492["rialzo"]["da"] == 10.0 and abs(_m492["dmax_pct"] + 60.0) < 1e-9
      and "posizione nell'intervallo 33/100" in "\n".join(ROT.righe_5anni(_m492))
      and "ne ha restituito il 67%" in "\n".join(ROT.righe_5anni(_m492)), str(_m492 and {k: _m492[k] for k in ("posizione", "rialzo")}))
_r492 = "\n".join(ROT.righe_5anni(ROT.lettura_5anni(_serie492(_p492, lo=_p492, hi=_p492), 120.0, _DOPO492)))
_g492 = "\n".join(ROT.righe_5anni(ROT.lettura_5anni(_serie492(_p492, lo=_p492, hi=_p492), 5.0, _DOPO492)))
check("v492 un prezzo oltre gli estremi lo dice in parole, non con una posizione fuori scala: SOPRA il massimo (e nessun "
      "rialzo restituito), SOTTO il minimo (tutto restituito, e oltre)",
      "SOPRA il massimo" in _r492 and "non ha restituito nulla" in _r492
      and "SOTTO il minimo" in _g492 and "oltre il punto di partenza" in _g492, _r492[-400:] + " || " + _g492[-400:])
_disc492 = [100.0 - 90.0 * i / 1299 for i in range(1300)]
check("v492 se il massimo sta all'inizio della serie non c'e' un rialzo da misurare, e si dice",
      "nessun rialzo da misurare" in "\n".join(ROT.righe_5anni(ROT.lettura_5anni(_serie492(_disc492), 10.0, _DOPO492))))
_in492 = _serie492([20.0] * 1299 + [20.0], lo=[19.8] * 1299 + [2.0])
_in492[-1]["t"] = "2026-10-16"
check("v492 la seduta IN CORSO non entra: il suo minimo puo' ancora scendere, e un minimo di cinque anni non si scrive su "
      "una barra in formazione (v471)",
      ROT.lettura_5anni(_in492, 20.0, _dt474(2026, 10, 16, 12, 0, tzinfo=_NY474))["minimo"]["prezzo"] == 19.8
      and ROT.lettura_5anni(_in492, 20.0, _dt474(2026, 10, 16, 17, 0, tzinfo=_NY474))["minimo"]["prezzo"] == 2.0)

# --- il veicolo di quotazione (SPAC): la serie della societa' di oggi comincia il giorno dopo la sua fine ---
_vg492 = [10.0] * 650 + [30.0 + (i % 5) for i in range(650)]                     # 130 settimane di veicolo, poi la societa'
_sv492b = _serie492(_vg492)
_fine492 = _sv492b[649]["t"]
_V492 = {"verificato": True, "fine": _fine492, "deposito": "2024-05-13"}
_con492 = ROT.lettura_5anni(_sv492b, 31.0, _DOPO492, veicolo=_V492)
_senza492 = ROT.lettura_5anni(_sv492b, 31.0, _DOPO492, veicolo={"verificato": False, "perche": "prova"})
check("v492 VEICOLO DI QUOTAZIONE verificato sul registro SEC: la serie parte dal giorno dopo la sua fine, la media a 200 "
      "settimane non esiste (la societa' ne ha 130) e il minimo non e' quello del veicolo — il caso OKLO, da AltC",
      _con492["da"] > _fine492 and _con492["motivo"] == "veicolo" and _con492["medie"][200] is None
      and _con492["minimo"]["prezzo"] > 20 and _senza492["medie"][200] is not None and _senza492["minimo"]["prezzo"] < 11,
      str((_con492 and _con492["da"], _con492 and _con492["medie"][200], _senza492 and _senza492["minimo"])))
_rv492 = "\n".join(ROT.righe_5anni(_con492, _V492))
_rn492 = "\n".join(ROT.righe_5anni(_senza492, {"verificato": False, "perche": "la pipeline non pubblica ancora il dato del registro SEC"}))
_rok492 = "\n".join(ROT.righe_5anni(_senza492, {"verificato": True, "fine": None, "deposito": None}))
check("v492 la resa dice da dove parte la serie e perche' (8-K con item 5.06 e la sua data); un titolo NON verificato lo "
      "dichiara invece di passare per 'nessun veicolo'; uno verificato senza veicolo non porta l'avviso",
      "VEICOLO DI QUOTAZIONE" in _rv492 and "8-K del 2024-05-13 con item 5.06" in _rv492
      and "storia della quotazione NON verificata — la pipeline non pubblica ancora" in _rn492
      and "NON verificata" not in _rok492 and "VEICOLO" not in _rok492, _rv492[:400])
check("v492 tre esiti distinti: storico NON letto (None) non e' 'nessun livello'",
      ROT.righe_5anni(None) == ["lettura a 5 anni: storico NON letto (o prezzo mancante) — non vuol dire 'nessun livello'"]
      and ROT.lettura_5anni(None, 10.0) is None and ROT.lettura_5anni(_s492, None) is None)
_pv492 = ROT.pavimenti(_serie487([10.5] * 6 + _V487(9.6) + [10.5] * 6 + _V487(30) + [42] * 15), 40.0, 1.0,
                       veicolo={"verificato": True, "fine": _serie487([10.5] * 6 + _V487(9.6) + [10.5] * 6)[-1]["t"],
                                "deposito": "x"})
check("v492 i PAVIMENTI usano la stessa serie della societa': un minimo del veicolo non diventa un pavimento, e la resa "
      "dice che la serie parte dopo il veicolo (una regola sola per pavimenti e lettura a 5 anni, v161)",
      _pv492 is not None and _pv492["taglio_motivo"] == "veicolo"
      and all(z["fondo"] > 20 for z in _pv492["minimi"]) and "VEICOLO DI QUOTAZIONE" in "\n".join(ROT.righe_pavimenti(_pv492)),
      str(_pv492 and [(z["fondo"], z["alto"]) for z in _pv492["minimi"]]))
_a492 = [c * (1.0 if i < 600 else 0.75) for i, c in enumerate([20.0] * 1300)]
_sc492 = [dict(b, a=a) for b, a in zip(_serie492([20.0] * 1300), _a492)]
_both492 = ROT.serie_della_societa(_sc492, {"verificato": True, "fine": _sc492[300]["t"]})
check("v492 lo scorporo dopo la fine del veicolo vince (la serie parte dal piu' recente dei due tagli); senza verifica il "
      "veicolo non taglia niente",
      _both492[2] == "societaria" and _both492[1] == _sc492[600]["t"]
      and ROT.serie_della_societa(_sv492b, {"verificato": False, "fine": _fine492})[2] is None
      and ROT.serie_della_societa(_sv492b, None)[0] == _sv492b, str(_both492[1:]))

# --- la storia della quotazione arriva dalla pipeline: quattro stati, e nessuno passa per 'nessun veicolo' ---
_dq492 = {"macro": {"sec_calendario": {"storia_quotazione": {"per_titolo": {
    "OKL": {"fine_veicolo": "2024-05-09", "deposito": "2024-05-13"}, "MUU": {"fine_veicolo": None, "verificato_dal": "2017-09-06"},
    "EST": {"non_verificabile": "nessun 8-K fra i depositi letti"}}}}}}
check("v492 veicolo_pipeline: verificato con veicolo · verificato senza · non verificabile (con la ragione) · non letto · "
      "pipeline che non lo pubblica ancora",
      ROT.veicolo_pipeline(_dq492, "OKL") == {"verificato": True, "fine": "2024-05-09", "deposito": "2024-05-13"}
      and ROT.veicolo_pipeline(_dq492, "MUU") == {"verificato": True, "fine": None, "deposito": None}
      and ROT.veicolo_pipeline(_dq492, "EST") == {"verificato": False, "perche": "nessun 8-K fra i depositi letti"}
      and ROT.veicolo_pipeline(_dq492, "ZZZ")["perche"] == "SEC EDGAR non letto per questo nome"
      and "non pubblica ancora" in ROT.veicolo_pipeline({}, "OKL")["perche"])

# --- il P/E come metrica: i multipli dell'aggregatore, la perdita detta come perdita, i due utili attesi ---
_pe492 = lambda st, an=None: SP.riga_valutazione({"stats": st, "analisti": an or {}})
_p_ok = _pe492({"pe_ttm": 13.06, "forward_pe": 4.55, "eps_ttm": 71.28, "eps_forward": 204.47, "peg": 0.16},
               {"eps_ora": 204.47})
check("v492 P/E: trailing e prospettico con l'utile per azione; un trailing almeno 2 volte il prospettico si dichiara (le due "
      "letture non si distinguono da qui); il PEG con la sua riserva; nessun avviso dei due utili quando coincidono",
      "P/E ultimi 12 mesi 13,1× (EPS 71,28)" in _p_ok and "P/E prospettico 4,5× (EPS atteso 204,47)" in _p_ok
      and "il trailing e' 2,9 volte il prospettico" in _p_ok and "PEG 0,16" in _p_ok and "⚠" not in _p_ok, _p_ok)
_p_loss = _pe492({"pe_ttm": None, "forward_pe": -37.5, "eps_ttm": -3.12, "eps_forward": -1.86, "ps": 5.06},
                 {"eps_ora": -4.33})
check("v492 un utile NEGATIVO non da' un P/E basso, non da' un P/E: niente multiplo stampato, prezzo/ricavi al suo posto, e "
      "i due utili attesi diversi si dichiarano (v414)",
      "NEGATIVO (EPS -3,12): nessun P/E" in _p_loss and "nessun P/E prospettico" in _p_loss and "-37" not in _p_loss
      and "prezzo/ricavi: 5,06×" in _p_loss and "un altro utile atteso (-4,33)" in _p_loss, _p_loss)
_p_mix = _pe492({"pe_ttm": None, "forward_pe": 3.06, "eps_ttm": -93.26, "eps_forward": 49.49, "ps": 128.5}, {"eps_ora": 13.17})
_p_giu = _pe492({"pe_ttm": 20.0, "forward_pe": 30.0, "eps_ttm": 3.0, "eps_forward": 2.0})
_p_vic = _pe492({"pe_ttm": 30.0, "forward_pe": 20.0, "eps_ttm": 2.0, "eps_forward": 3.0}, {"eps_ora": 3.1})
check("v492 utile passato negativo e atteso positivo: il prospettico esce, il confronto fra i due no; prospettico piu' alto "
      "= utile atteso PIU' BASSO; sotto la soglia del 2 e con utili vicini entro il 5% nessun avviso",
      "P/E prospettico 3,1×" in _p_mix and "volte il prospettico" not in _p_mix and "un altro utile atteso (13,17)" in _p_mix
      and "PIU' BASSO" in _p_giu and "volte il prospettico" not in _p_vic and "⚠" not in _p_vic,
      _p_mix + " || " + _p_giu + " || " + _p_vic)
check("v492 senza utili ne' multipli il P/E e' n.d. e lo si dice; un trailing mancante con l'utile positivo resta n.d.: "
      "il multiplo non si ricalcola qui (v161)",
      "P/E n.d." in _pe492({}) and "P/E ultimi 12 mesi n.d." in _pe492({"eps_ttm": 2.0, "forward_pe": 10.0}))
_rif492 = SP.riferimento_valutazione({"forward_pe": {"value": 19.6, "avg_hist": 16.5, "source": "WSJ (estimate)",
                                                     "fetched_at": "2026-10-15"},
                                      "sp500_pe": {"current": 26.4, "nasdaq_pe": 27.9, "source": "multpl",
                                                   "fetched_at": "2026-10-15"}})
check("v492 il riferimento dell'S&P 500 ha fonte e data; la media storica senza provenienza e il P/E del Nasdaq senza base "
      "dichiarata restano fuori; senza dati lo si dice",
      "prospettico 19,6× [WSJ (estimate), 2026-10-15]" in _rif492 and "ultimi 12 mesi 26,4× [multpl, 2026-10-15]" in _rif492
      and "16,5" not in _rif492 and "27,9" not in _rif492 and "indicativo" in _rif492
      and "n.d. (la pipeline non lo pubblica)" in SP.riferimento_valutazione({}), _rif492)
check("v492 il P/E degli ingressi e' la resa delle schede (una sola, v161); fuori dalla pipeline si dichiara n.d. invece di "
      "cercare il multiplo altrove",
      ROT.riga_valutazione({"in_pipeline": True, "stats": {"pe_ttm": 20.0, "eps_ttm": 2.0}, "analisti": {}})
      == SP.riga_valutazione({"stats": {"pe_ttm": 20.0, "eps_ttm": 2.0}, "analisti": {}})
      and "titolo non seguito dalla pipeline" in ROT.riga_valutazione({"in_pipeline": False}))

# --- collegamenti, ESEGUITI dove si puo' (v399, v483): schede, watchlist, candidati, ordini, tenuta ---
_rsch492 = SP.genera({"watchlist": [{"ticker": "AAA", "name": "A", "stats": {"pe_ttm": 20.0, "eps_ttm": 2.0}},
                                    {"ticker": "BBB", "name": "B", "stats": {"eps_ttm": -1.0}}],
                      "macro": {"forward_pe": {"value": 19.6, "source": "WSJ", "fetched_at": "2026-10-15"}}}, ["AAA"], ["BBB"])
check("v492 collegamento: le schede stampano la riga «valutazione» di ogni nome e il riferimento UNA volta in testa",
      _rsch492.count("valutazione (decisione del CEO del 16/10/2026") == 1 and _rsch492.count("  valutazione: ") == 2
      and "P/E ultimi 12 mesi 20,0×" in _rsch492, _rsch492[:600])
_ri492 = "\n".join(ROT.righe_ingresso(_w473("FIVE", cinque_anni=_m492, veicolo=_V492,
                                            stats={"pe_ttm": 20.0, "eps_ttm": 2.0}), {"finestra": 45}))
check("v492 collegamento: ogni sorvegliato porta la lettura a 5 anni e la riga «valutazione» — provato eseguendo la resa",
      "lettura a 5 anni" in _ri492 and "posizione nell'intervallo 33/100" in _ri492 and "valutazione: P/E ultimi 12 mesi 20,0×" in _ri492,
      _ri492[-1500:])
_oc492 = {**_ocand, "settori": [{**_ocand["settori"][0], "titoli": [
    {**_ocand["settori"][0]["titoli"][0], "cinque_anni": _m492, "veicolo": _V492, "in_pipeline": True,
     "stats": {"pe_ttm": 20.0, "eps_ttm": 2.0}}]}]}
_rc492 = "\n".join(ROT.righe_candidati(_oc492, {"AAA": {"stato": "ok", "voci": []}}))
_rw492 = "\n".join(ROT.righe_watchlist({**_o473, "valutazione_rif": "valutazione (prova del riferimento)"}))
check("v492 collegamento: i candidati di settore portano lettura a 5 anni e P/E, e l'intestazione della watchlist dichiara "
      "le convenzioni a 5 anni e il riferimento dei multipli una volta",
      "lettura a 5 anni" in _rc492 and "valutazione: P/E ultimi 12 mesi 20,0×" in _rc492
      and _rw492.count("lettura a 5 anni (decisione del CEO del 16/10/2026)") == 1
      and _rw492.count("valutazione (prova del riferimento)") == 1, _rc492[-800:])
_src_rac492 = _corpo_di(Path(ROT.__file__).read_text(), "raccogli")
check("v492 collegamento in raccogli: la lettura a 5 anni su sorvegliati E candidati (anche quelli in watchlist), i "
      "pavimenti e la lettura con la storia della quotazione dalla pipeline, il riferimento dei multipli nel risultato",
      'cand = [t for s in settori for t in s["titoli"] if e_candidato(t)]' in _src_rac492
      and 't["cinque_anni"] = lettura_5anni(BL.get(t["tk"]), t.get("px"), veicolo=t["veicolo"])' in _src_rac492
      and 'veicolo=t["veicolo"])' in _src_rac492.split('t["pavimenti"] = pavimenti(')[1][:120]
      and '"veicolo": veicolo_pipeline(d, s["tk"])' in _src_rac492
      and '"valutazione_rif": schede_progetto.riferimento_valutazione(d.get("macro"))' in _src_rac492)
# ⚠ v494 — pinnava la parentesi chiusa dopo storia=storia, e la v494 ha aggiunto la struttura alla stessa chiamata:
#   l'invariante e' che la tenuta riceva cinque anni e storia, non che siano gli ultimi argomenti (la svista della v489,
#   che pinnava «decisioni, media)» e poi «media, pav)»)
check("v492 collegamento in calcola: la storia della quotazione va a pavimenti, lettura a 5 anni, tenuta e ordini",
      "storia = {t: rotazione.veicolo_pipeline(pipe, t) for t in con_pav}" in _calc474
      and "cinque=cinque, storia=storia" in _calc474 and "intraday=brief.barre_5min, storia=storia)" in _calc474
      and "veicolo=storia.get(t))" in _calc474)

# --- gli ordini: la lettura a 5 anni di ogni ordine, e lo STOP del pavimento uguale a quello della watchlist ---
_smc492 = _serie487([40] * 6 + _V487(31.03) + [40] * 6 + _V487(29.90) + [40] * 6 + _V487(29.68) + [40] * 6
                    + _V487(29.0) + [40] * 6 + _V487(28.64) + [40] * 15)
_pz492 = ROT.pavimenti(_smc492, 32.2, 2.44)
_or492 = [{"tk": "SMX", "verso": "acquisto", "verso_testo": "acquisto", "qta": 250.0, "limite": 31.0, "inserito": "2026-10-09",
           "attivo": True, "stato": "attivo", "validita": "fino a revoca", "attivo_alle": None, "attivo_alle_testo": ""}]
_vo492 = NL.valuta_ordini(_or492, {"SMX": _b489["AAA"]}, {"SMX": _tec489(px=32.2) | {"atr": 2.44}}, {"SMX": _smc492},
                          _cal489, {}, _sem481(), _rl489, _rq489, 100000.0, 1.12, _ny489)["righe"][0]
check("v492 lo stop di un ordine col limite DENTRO il pavimento e' lo stop di quel pavimento, lo stesso della watchlist: il "
      "16/10 su SMCI il raggruppamento rifatto sul limite dava 26,34 nell'ordine e 27,46 nella watchlist (v161)",
      _vo492.get("posizione") == "sul" and abs(_vo492["stop"] - _pz492["minimi"][0]["stop"]) < 1e-9
      and abs(_vo492["stop"] - (29.90 - 2.44)) < 1e-9, str((_vo492.get("posizione"), _vo492.get("stop"), _pz492["minimi"][:2])))
_vo492s = NL.valuta_ordini([dict(_or492[0], limite=28.0)], {"SMX": _b489["AAA"]}, {"SMX": _tec489(px=32.2) | {"atr": 2.44}},
                           {"SMX": _smc492}, _cal489, {}, _sem481(), _rl489, _rq489, 100000.0, 1.12, _ny489)["righe"][0]
check("v492 col limite sotto tutte le zone mostrate il pavimento si cerca sotto il limite (ricalcolato li': qui non ce n'e', "
      "e lo stop e' n.d. invece di prendere quello di una zona sopra il limite), e la riga porta la lettura a 5 anni",
      _vo492s.get("posizione") == "sotto" and _vo492s.get("stop") is None and _vo492s.get("cinque_anni") is not None,
      str((_vo492s.get("posizione"), _vo492s.get("stop"))))
_ro492 = "\n".join(NL.righe_ordini({"righe": [dict(_vo492, cinque_anni=_m492, veicolo=_V492)], "insieme": None,
                                    "inattivi": []}))
check("v492 collegamento: la resa degli ordini stampa la lettura a 5 anni di ciascuno",
      "lettura a 5 anni" in _ro492 and "posizione nell'intervallo 33/100" in _ro492, _ro492[-900:])
_tm492 = NL.tenuta_posizioni(["AAA", "BBB"], {"AAA": _b489["AAA"], "BBB": _b489["BBB"]}, {}, _sem481(),
                             {"AAA": 100.0, "BBB": 100.0}, {"AAA": 150.0, "BBB": 50.0}, {"AAA": 10, "BBB": 10},
                             {"AAA": 0.5, "BBB": 0.5}, _ny489, None,
                             {"fx": 1.12, "valore": 2000.0, "trim": {}, "rlibro": _rl489, "rqqq": _rq489, "rend": {}},
                             None, cinque={"AAA": _m492, "BBB": _m492}, storia={"AAA": _V492, "BBB": _V492})
_rtm492 = "\n".join(NL.righe_tenuta(_tm492))
# ⚠ si spezza solo sulle righe di TESTA (due spazi e il nome): le righe interne cominciano con sei spazi, e spezzando
#   su "a capo + due spazi" ogni blocco andava in frantumi (la sonda sbagliata della v489, rifatta)
_blocchi492 = {r.split()[0]: r for r in re.split(r"\n  (?=[A-Z]{3} )", _rtm492) if r[:3] in ("AAA", "BBB")}
check("v492 nella tenuta la lettura a 5 anni accompagna la MEDIA, cioe' le sole posizioni in perdita: AAA (carico 150, "
      "prezzo 100) la porta, BBB (in guadagno) no",
      "lettura a 5 anni" in _blocchi492.get("AAA", "") and "lettura a 5 anni" not in _blocchi492.get("BBB", "x"),
      _rtm492[:1500])

# --- il formato: la richiesta e' registrata, e la sezione 7 la chiede ---
_fmt492 = (Path(__file__).resolve().parent.parent / "memoria" / "FORMATO_ANALISI.md").read_text(encoding="utf-8")
check("v492 FORMATO_ANALISI: la lettura a 5 anni e il P/E sono nel registro delle richieste del 16/10 e nella sezione 7",
      "7d-quater. **la LETTURA A 5 ANNI e il P/E**" in _fmt492
      # v505 — riagganciato alla VOCE del registro (ora ha una chiave), non all'a capo del vecchio paragrafo: il gate
      #   pretendeva «la lettura\na 5 anni», cioe' il punto in cui la riga andava a capo (ancoraggio alla forma)
      and "- `[cinque_anni]` la lettura a 5 anni in ogni ingresso, sulla serie della società di oggi (16/10)" in _fmt492
      and "- `[pe]` il P/E come metrica di ogni azione (16/10)" in _fmt492)


# ================================================================ v494 — la STRUTTURA DELLE OSCILLAZIONI e le notizie
# Il CEO, testuale (17/10/2026): «In generale analizza anche massimi e minimi decrescenti oltre, se possibile,
#   tecnicamente i grafici quando si presenta la possibilità di ingresso o si attivano i parametri di uscita fermo
#   restando che anche le ultimissime news sono importanti». Lo stato si COSTRUISCE (v425, v429, v435): il 16/10 sei
#   nomi avevano chiuso sotto l'ultimo minimo di oscillazione, domani forse nessuno, e un check che leggesse i dati del
#   giorno sarebbe verde per caso.
from datetime import date as _d494, timedelta as _td494, timezone as _tz494


def _giorni494(n, inizio="2025-06-02"):
    d, out = _d494.fromisoformat(inizio), []
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += _td494(days=1)
    return out


def _zz494(punti, passo=7, inizio="2025-06-02", vol=None):
    """Una serie a zig-zag fra i punti dati (chiusure), `passo` sedute per gamba; massimo e minimo all'1% dalla chiusura,
    cosi' i punti di svolta SONO i punti di oscillazione. vol(chiusura di ieri, di oggi) -> volume."""
    c = [float(punti[0])]
    for a, b in zip(punti, punti[1:]):
        c += [a + (b - a) * k / passo for k in range(1, passo + 1)]
    out = []
    for i, (t, x) in enumerate(zip(_giorni494(len(c), inizio), c)):
        out.append({"t": t, "o": x, "h": x * 1.01, "l": x * 0.99, "c": x, "a": x,
                    "v": vol(c[i - 1] if i else x, x) if vol else 1000})
    return out


_ad494 = _dt471(2026, 10, 17, 12, 0, tzinfo=_NY)       # un sabato: nessuna seduta in corso
_st494 = lambda punti, **kw: ROT.struttura(_zz494(punti), punti[-1], 1.0, _ad494, **kw)

# --- i punti: la regola dei pavimenti, una sola (v161) ---
_l494 = [10, 9, 8, 7, 6, 5, 5, 5, 6, 7, 8, 9, 10, 11, 12]
check("v494 perni: il piu' basso di 5 sedute prima e 5 dopo e il PRIMO a toccarlo — un tratto piatto da' un punto solo, "
      "al suo inizio; coi massimi lo stesso a specchio; un buco nella finestra non da' un punto (v205)",
      ROT.perni([{"l": x} for x in _l494], "l") == [5]
      and ROT.perni([{"h": -x} for x in _l494], "h", massimi=True) == [5]
      and ROT.perni([{"l": (None if i == 3 else x)} for i, x in enumerate(_l494)], "l") == [],
      str(ROT.perni([{"l": x} for x in _l494], "l")))
_zzp494 = _zz494([100, 90, 98, 86, 94, 82, 90, 84])
_pvp494 = ROT.pavimenti(_zzp494, 200.0, 1.0, _ad494)
check("v494 collegamento: i pavimenti nascono dai punti di perni — eseguiti, non letti: le date dei tocchi sono "
      "ESATTAMENTE quelle dei minimi di oscillazione",
      'perni(serie, "l")' in _corpo_di(_src_rot473, "pavimenti")
      and sorted(m["data"] for z in _pvp494["minimi"] for m in z["tocchi"])
      == sorted(_zzp494[i]["t"] for i in ROT.perni(_zzp494, "l"))[-len([m for z in _pvp494["minimi"] for m in z["tocchi"]]):]
      and len(ROT.perni(_zzp494, "l")) == 3, str(_pvp494["minimi"]))
_rr494 = [100 + 7 * math.sin(i / 4) + i * 0.05 for i in range(160)]
check("v494 rsi_serie: l'ultimo valore e' rsi_wilder, una derivazione sola (v161); None prima di 14 variazioni",
      abs(ROT.rsi_serie(_rr494)[-1] - ROT.rsi_wilder([{"c": x} for x in _rr494])) < 1e-12
      and ROT.rsi_serie(_rr494)[13] is None and ROT.rsi_serie(_rr494)[14] is not None)

# --- lo stato: il verso degli ultimi due, e quanti di fila ---
_rib494 = _st494([100, 90, 98, 86, 94, 82, 90, 84])
check("v494 massimi e minimi DECRESCENTI = RIBASSISTA, con quanti punti di fila e i due livelli che cambiano la sequenza",
      _rib494["stato"] == "RIBASSISTA" and _rib494["verso_massimi"] == _rib494["verso_minimi"] == "decrescenti"
      and _rib494["fila_massimi"] == 3 and _rib494["fila_minimi"] == 3 and _rib494["rottura"] is None
      and abs(_rib494["su"]["prezzo"] - 90 * 1.01) < 1e-9 and abs(_rib494["giu"]["prezzo"] - 82 * 0.99) < 1e-9
      and [round(x["prezzo"], 2) for x in _rib494["massimi"]] == [98.98, 94.94, 90.9], str(_rib494)[:600])
check("v494 crescenti = RIALZISTA · massimi giu' e minimi su = IN COMPRESSIONE · il contrario = IN ESPANSIONE",
      _st494([80, 90, 84, 94, 88, 98, 92, 96])["stato"] == "RIALZISTA"
      and _st494([80, 100, 82, 96, 84, 92, 86, 90])["stato"] == "IN COMPRESSIONE"
      and _st494([90, 94, 86, 98, 82, 102, 78, 90])["stato"] == "IN ESPANSIONE")
_fila494 = _st494([100, 90, 120, 86, 116, 82, 112, 84])        # massimi: 120 -> 116 -> 112, il primo dopo un minimo
check("v494 «di fila» conta i punti che seguono lo stesso verso, non tutti quelli dell'anno",
      _fila494["fila_massimi"] == 3 and _st494([100, 90, 98, 94, 99, 82, 90, 84])["fila_minimi"] == 2,
      str((_fila494["fila_massimi"], _st494([100, 90, 98, 94, 99, 82, 90, 84])["fila_minimi"])))

# --- alla pari: la regola dei pavimenti, mezzo ATR — e i doppi col loro collo ---
_dm494 = _st494([90, 100, 80, 95, 80.2, 88, 84])
_dmc494 = _st494([90, 100, 80, 95, 80.2, 97])
_dmr494 = _st494([90, 100, 80, 95, 80.2, 88, 77])
_d0 = lambda s, tipo: next((d for d in s["doppi"] if d["tipo"] == tipo), {})
check("v494 due minimi entro mezzo ATR sono ALLA PARI (LATERALE) e fanno un doppio minimo: il collo e' il massimo FRA i "
      "due; l'esito si legge dalla chiusura conclusa — da confermare, confermato sopra il collo, rotto sotto i due minimi",
      _dm494["verso_minimi"] == "alla pari" and _dm494["stato"] == "LATERALE"
      and abs(_d0(_dm494, "minimo").get("collo", 0) - 95 * 1.01) < 1e-9
      and _d0(_dm494, "minimo").get("esito") == "da confermare" and _d0(_dmc494, "minimo").get("esito") == "confermato"
      and _d0(_dmr494, "minimo").get("esito") == "rotto" and _d0(_dmc494, "minimo").get("sedute_dal") == 0,
      str((_dm494["doppi"], _dmc494["doppi"], _dmr494["doppi"])))
check("v494 oltre mezzo ATR due minimi NON sono alla pari: nessun doppio, e il verso e' quello vero",
      not [d for d in _st494([90, 100, 80, 95, 80.7, 88, 84])["doppi"] if d["tipo"] == "minimo"]
      and _st494([90, 100, 80, 95, 80.7, 88, 84])["verso_minimi"] == "crescenti")
_dx494 = _st494([100, 80, 95, 82, 95.2, 78])
check("v494 doppio massimo: il collo e' il minimo FRA i due, confermato con la chiusura sotto il collo, e da quando — "
      "un doppio confermato a fine agosto e' storia, uno confermato ieri e' un segnale",
      _d0(_dx494, "massimo").get("esito") == "confermato" and abs(_d0(_dx494, "massimo")["collo"] - 82 * 0.99) < 1e-9
      and _d0(_dx494, "massimo").get("sedute_dal") == 1, str(_dx494["doppi"]))

# --- la rottura: la chiusura conclusa oltre l'ultimo punto, prima che un punto nuovo la confermi ---
check("v494 ROTTA AL RIBASSO: la chiusura sotto l'ultimo minimo, l'estremo toccato da allora e quante sedute fa",
      _dmr494["rottura"] == "ribasso" and abs(_dmr494["estremo"]["prezzo"] - 77 * 0.99) < 1e-9
      and _dmr494["estremo"]["sedute_dopo"] == 0 and _dmc494["rottura"] == "rialzo" and _dm494["rottura"] is None,
      str((_dmr494["rottura"], _dmr494["estremo"])))
_bo494 = _zz494([100, 90, 98, 86, 94, 82, 90, 84])
_oggi494 = _d494.fromisoformat(_bo494[-1]["t"]) + _td494(days=3 if _d494.fromisoformat(_bo494[-1]["t"]).weekday() == 4 else 1)
_bo494 = _bo494 + [{"t": _oggi494.isoformat(), "o": 84, "h": 84.5, "l": 78, "c": 79, "a": 79, "v": 1000}]
_s11 = ROT.struttura(_bo494, 79.0, 1.0, _dt471(_oggi494.year, _oggi494.month, _oggi494.day, 11, 0, tzinfo=_NY))
_s17 = ROT.struttura(_bo494, 79.0, 1.0, _dt471(_oggi494.year, _oggi494.month, _oggi494.day, 17, 0, tzinfo=_NY))
check("v494 la seduta IN CORSO non rompe la struttura: il suo minimo puo' ancora scendere e la sua chiusura non esiste "
      "(v471); dopo la campana si'",
      _s11["rottura"] is None and _s17["rottura"] == "ribasso", str((_s11["rottura"], _s17["rottura"])))

# --- la divergenza dell'RSI: costruita, e misurata con la definizione stessa ---
def _div494(prima, rimbalzo, seconda, base=120):
    """Un'oscillazione di base, poi due discese al primo e al secondo minimo, ciascuna (passo, sedute), e un rimbalzo
    finale che conferma il secondo minimo."""
    c = [100 + 2 * math.sin(i / 3) for i in range(base)]
    for passo, n in (prima, rimbalzo, seconda, (1.5, 7)):
        c += [c[-1] + passo * k for k in range(1, n + 1)]
    return [{"t": t, "o": x, "h": x * 1.005, "l": x * 0.995, "c": x, "a": x, "v": 1000}
            for t, x in zip(_giorni494(len(c), "2025-03-03"), c)]
_bdv494 = _div494((-3, 8), (2, 6), (-0.9, 14))          # prima discesa ripida, seconda lenta: l'RSI risale (9 -> 24)
_bdn494 = _div494((-1, 12), (1, 5), (-3, 6))            # l'RSI sale di poco (14,0 -> 15,2): sotto i 3 punti e' rumore
_bdc494 = _div494((-3, 8), (2, 6), (-0.9, 14), base=20)  # poche chiusure prima: l'RSI dei punti non c'e'
_dv494 = ROT.struttura(_bdv494, _bdv494[-1]["c"], 1.0, _ad494)
_dvn494 = ROT.struttura(_bdn494, _bdn494[-1]["c"], 1.0, _ad494)
_dvc494 = ROT.struttura(_bdc494, _bdc494[-1]["c"], 1.0, _ad494)
def _atteso494(s):
    a, b = s["minimi"][-2], s["minimi"][-1]
    return (a["rsi"] is not None and b["rsi"] is not None and b["prezzo"] < a["prezzo"] - ROT.PAV_LARGHEZZA_ATR
            and b["rsi"] - a["rsi"] >= ROT.STR_RSI)
check("v494 divergenza RIALZISTA: minimo piu' basso con RSI piu' alto di almeno 3 punti — c'e' quando la definizione lo "
      "dice e solo allora; senza 100 chiusure prima del punto l'RSI non c'e' e la divergenza nemmeno (v436)",
      [d["tipo"] for d in _dv494["divergenze"]] == ["rialzista"] and _atteso494(_dv494)
      and not _dvn494["divergenze"] and not _atteso494(_dvn494)
      and _dvc494["minimi"][-2]["rsi"] is None and not _dvc494["divergenze"],
      str((_dv494["minimi"], _dvn494["minimi"], _dv494["divergenze"])))

# --- i volumi in salita e in discesa ---
_vv494 = _zz494([100, 90, 98, 86, 94, 82, 90, 84], vol=lambda a, b: 200 if b > a else 100)
_sv494 = ROT.struttura(_vv494, 84.0, 1.0, _ad494)
_su494 = sum(1 for a, b in zip(_vv494[-21:], _vv494[-20:]) if b["c"] > a["c"])
_vb494 = [dict(b) for b in _vv494]
_vb494[-3]["v"] = None
check("v494 le ultime 20 sedute concluse: quante in salita e in discesa, e il volume medio delle une contro le altre; un "
      "volume mancante e' un buco, non uno zero (v205)",
      _sv494["volumi"]["su"] == _su494 and _sv494["volumi"]["giu"] == 20 - _su494
      and abs(_sv494["volumi"]["rapporto"] - 2.0) < 1e-9 and ROT.struttura(_vb494, 84.0, 1.0, _ad494)["volumi"] is None,
      str(_sv494["volumi"]))

# --- la finestra, il taglio, i buchi ---
_lunga494 = _zz494([100, 90, 98, 86, 94, 82, 90, 84] * 7, inizio="2024-03-04")
_sl494 = ROT.struttura(_lunga494, 84.0, 1.0, _ad494)
_fv494 = _sl494["fino_a"][:4] + "-" + _sl494["fino_a"][5:]
_vei494 = {"verificato": True, "fine": _lunga494[-60]["t"]}
_sv494v = ROT.struttura(_lunga494, 84.0, 1.0, _ad494, veicolo=_vei494)
check("v494 l'ultimo anno PER DATA (v207): nessun punto prima dell'inizio della finestra; e un veicolo di quotazione "
      "dentro la finestra la taglia e lo dichiara (v492)",
      _sl494["da"] >= _sl494["inizio_finestra"] and all(x["data"] >= _sl494["inizio_finestra"]
                                                        for x in _sl494["massimi"] + _sl494["minimi"])
      and _sl494["taglio"] is None and _sv494v["motivo"] == "veicolo" and _sv494v["da"] > _vei494["fine"]
      and _sv494v["taglio"] is not None, str((_sl494["da"], _sl494["inizio_finestra"], _sv494v["da"])))
check("v494 senza barre, prezzo o ATR la struttura e' None — storico non letto, non 'nessuna struttura' (v389); con un "
      "punto solo per verso e' NON MISURABILE",
      ROT.struttura(None, 1.0, 1.0) is None and ROT.struttura(_zzp494, None, 1.0) is None
      and ROT.struttura(_zzp494, 84.0, None) is None
      and _st494([100, 90, 98, 92])["stato"] == "NON MISURABILE")

# --- la resa ---
_rs494 = "\n".join(ROT.righe_struttura(_rib494))
_rsr494 = "\n".join(ROT.righe_struttura(_dmr494))
check("v494 la resa: lo stato, la sequenza coi punti di fila, i due livelli, e la lettura dei grafici DICHIARATA "
      "convenzione di lettura, non misura (v240)",
      "— RIBASSISTA: massimi DECRESCENTI, gli ultimi 3 di fila" in _rs494 and "una chiusura sopra 90,90" in _rs494
      and "una chiusura sotto 81,18" in _rs494 and "lettura dei grafici (convenzioni di lettura, non misure)" in _rs494, _rs494)
check("v494 la resa della ROTTURA: la chiusura, l'ultimo minimo, l'estremo e quante sedute mancano perche' diventi un "
      "punto; il livello gia' rotto non si ripete come se fosse da rompere; il doppio minimo che non ha tenuto",
      "⚠ ROTTA AL RIBASSO" in _rsr494 and "sta sotto l'ultimo minimo di oscillazione" in _rsr494
      and "nelle prossime 5 sedute concluse" in _rsr494 and "una chiusura sotto" not in _rsr494
      and "il doppio minimo NON ha tenuto" in _rsr494, _rsr494)
check("v494 la resa dei tre esiti (v389): storico NON letto · NON MISURABILE con un punto solo · letta",
      "storico NON letto" in ROT.righe_struttura(None)[0]
      and "NON MISURABILE" in ROT.righe_struttura(_st494([100, 90, 98, 92]))[0]
      and "un punto solo" in ROT.righe_struttura(_st494([100, 90, 98, 92]))[0])

# --- i segnali: ingresso possibile, uscita accesa ---
_ti494 = lambda **kw: {"tk": "AAA", "stato": "SOTTO LA 200", **kw}
check("v494 INGRESSO POSSIBILE = un pavimento entro 1 ATR (la decisione del CEO del 15/10), un candidato, il prezzo nella "
      "zona; la RISALITA no — una chiusura sopra l'ultimo massimo o sopra il collo di un doppio minimo resta un segnale, "
      "e il CEO non la compra",
      ROT.segnali_ingresso(_ti494(pavimenti={"minimi": [{"atr": -0.8, "ordine": 95.0}]}))
      == ["pavimento entro 1 ATR (ordine 95,00)"]
      and ROT.segnali_ingresso(_ti494(pavimenti={"minimi": [{"atr": -1.2, "ordine": 95.0}]})) == []
      and ROT.segnali_ingresso(_ti494(stato="CANDIDATO")) == ["candidato"]
      and ROT.segnali_ingresso(_ti494(struttura={"rottura": "rialzo", "doppi": [
          {"tipo": "minimo", "esito": "confermato", "sedute_dal": 0, "dal": "2026-10-16"}]})) == []
      and ROT.segnali_ingresso({"tk": "X", "errore": "non letto"}) == [])
_doppiom494 = lambda k: {"doppi": [{"tipo": "massimo", "esito": "confermato", "sedute_dal": k, "dal": "2026-10-08"}]}
check("v494 USCITA ACCESA = la tenuta che non lascia correre, la chiusura sotto l'ultimo minimo, massimi e minimi "
      "decrescenti, un doppio massimo sotto il collo da non piu' di 10 sedute — e niente se non c'e' niente",
      NL.segnali_uscita({"esito": "EVIDENZA NON CONTRARIA", "struttura": None}) == []
      and NL.segnali_uscita({"esito": NL.CONFLITTO}) == [f"tenuta: {NL.CONFLITTO}"]
      and NL.segnali_uscita({"esito": "EVIDENZA NON CONTRARIA", "struttura": {"rottura": "ribasso"}})
      == ["chiusura sotto l'ultimo minimo di oscillazione"]
      and NL.segnali_uscita({"esito": "EVIDENZA NON CONTRARIA", "struttura": {"stato": "RIBASSISTA"}})
      == ["massimi e minimi decrescenti"]
      and NL.segnali_uscita({"esito": "EVIDENZA NON CONTRARIA", "struttura": _doppiom494(3)})
      == ["doppio massimo sotto il collo dal 2026-10-08"]
      and NL.segnali_uscita({"esito": "EVIDENZA NON CONTRARIA", "struttura": _doppiom494(ROT.STR_RECENTE + 1)}) == [])
_sl494b = NL.segnali_libro({"righe": [{"tk": "AAA", "esito": "IN OSSERVAZIONE"}, {"tk": "BBB", "esito": "EVIDENZA NON CONTRARIA"}]},
                           {"righe": [{"tk": "CCC", "verso": "acquisto", "limite": 24.0},
                                      {"tk": "DDD", "verso": "vendita", "limite": 50.0}]})
check("v494 i segnali del libro: le posizioni con un'uscita accesa, poi gli ordini d'ACQUISTO attivi (un ordine e' un "
      "ingresso possibile per definizione)",
      _sl494b == {"AAA": ["tenuta: IN OSSERVAZIONE"], "CCC": ["ordine d'acquisto attivo a 24,00"]}, str(_sl494b))

# --- le ultimissime notizie: la finestra, i tre esiti, la copertura del feed ---
_ora494 = _dt471(2026, 10, 17, 10, 0, tzinfo=_tz494.utc)
_chiamate494 = []
def _feed494(tk):
    _chiamate494.append(tk)
    v = lambda ore, tit: {"titolo": tit, "quando": _ora494 - _td494(hours=ore)}
    return {"AAA": (tk, "ok", [v(1, "uno"), v(50, "due"), v(100, "vecchia"), {"titolo": "senza data", "quando": None}]),
            "BBB": (tk, "ok", [v(1, "b1"), v(2, "b2")]), "CCC": (tk, "HTTP 429", []),
            "DDD": (tk, "ok", [])}[tk]
_nr494 = ROT.notizie_recenti(["AAA", "BBB", "CCC", "DDD", "AAA"], adesso=_ora494, leggi=_feed494)
check("v494 notizie: le ultime 72 ore dalla piu' recente, una voce senza data fuori, tre esiti distinti (v389), una "
      "lettura per nome; se il feed restituisce voci tutte dentro la finestra, si dichiara fin dove arriva",
      [v["titolo"] for v in _nr494["AAA"]["voci"]] == ["uno", "due"] and _nr494["AAA"]["copre_da"] is None
      and _nr494["BBB"]["copre_da"] == _ora494 - _td494(hours=2) and _nr494["CCC"]["stato"] == "HTTP 429"
      # v499 — RIAGGANCIATO: il feed letto senza nessuna voce ora si dichiara VUOTO (la fonte non serve il nome), che e'
      #   un quarto esito e non «nessuna voce nella finestra»
      and _nr494["DDD"] == {"stato": "ok", "lette": 0, "copre_da": None, "voci": [], "vuoto": True}
      and sorted(_chiamate494) == ["AAA", "BBB", "CCC", "DDD"], str(_nr494))
_vv = lambda ore, tit: {"titolo": tit, "quando": _ora494 - _td494(hours=ore)}
_news494 = {"AAA": {"stato": "ok", "voci": [_vv(1, "Stocks Plunge")] + [_vv(2 + k, f"AAA propria {k}") for k in range(8)],
                    "copre_da": _ora494 - _td494(hours=9), "lette": 9},
            "BBB": {"stato": "ok", "voci": [_vv(1, "stocks plunge ")], "copre_da": None, "lette": 15},
            "CCC": {"stato": "HTTP 429", "voci": []}, "DDD": {"stato": "ok", "voci": [], "copre_da": None, "lette": 0},
            # v500 — RIAGGANCIATO: la cronaca di mercato comincia da TRE feed (SOGLIA_CRONACA, convenzione); il caso a
            #   due feed ha il suo gate qui sotto
            "FFF": {"stato": "ok", "voci": [_vv(1, "STOCKS PLUNGE")], "copre_da": None, "lette": 15}}
_rn494 = "\n".join(ROT.righe_notizie("NOTIZIE ULTIMISSIME — PROVA", {"AAA": ["x"], "BBB": ["y"], "CCC": ["z"],
                                                                     "DDD": ["w"], "EEE": ["v"], "FFF": ["u"]}, _news494,
                                     altrove={"EEE": "CANDIDATI"}))
check("v494 la resa delle notizie: la STESSA voce nel feed di piu' nomi e' cronaca di mercato, scritta una volta in "
      "fondo (v451); le voci proprie per nome, quelle oltre il tetto CONTATE (v393); feed non letto e nessuna voce "
      "DIVERSI (v389); la copertura del feed dichiarata; chi ha le notizie altrove lo dice",
      _rn494.count("Stocks Plunge") == 1 and "(nel feed di AAA, BBB, FFF)" in _rn494 and "[AAA] " in _rn494
      and "… e altre 2 voci nelle stesse ore, non mostrate" in _rn494 and "+ 1 voce di cronaca di mercato" in _rn494
      # v510 — riagganciato: la sonda pretendeva «le 1 del feed sono», cioe' il plurale fisso su una voce sola
      and "nessuna voce propria: l'unica voce del feed e' cronaca di mercato" in _rn494
      and "feed NON letto (HTTP 429)" in _rn494 and "feed letto, nessuna voce nelle ultime 72 ore" in _rn494
      and "arriva solo fino al" in _rn494 and "notizie: nel blocco CANDIDATI" in _rn494
      and ROT.righe_notizie("T", {}, {}) == ["T: nessun nome con un segnale in questo giro"], _rn494)

# --- collegamenti: eseguiti dove si puo', letti dove la rete serve (v399, v483) ---
_racc494 = _corpo_di(_src_rot473, "raccogli")
_ciclo494 = _racc494[_racc494.find("for t in watch + cand:"):_racc494.find("# v474 — il piano per la liquidita'")]
check("v494 collegamento: la raccolta calcola la struttura per sorvegliati e candidati, sulle stesse barre lunghe dei "
      "pavimenti, e il comando stampa le notizie dei sorvegliati con un ingresso possibile",
      't["struttura"] = struttura(BL.get(t["tk"]), t.get("px"), t.get("atr"), veicolo=t["veicolo"])' in _ciclo494
      and "segnali_watchlist(o)" in _src_rot473.split("if __name__")[-1]
      and "righe_notizie(" in _src_rot473.split("if __name__")[-1])
_ti494r = "\n".join(ROT.righe_ingresso(_w473("STRU", struttura=_rib494)))
_ti494n = "\n".join(ROT.righe_ingresso(_w473("NOST")))
check("v494 collegamento ESEGUITO: la riga di un sorvegliato porta la struttura quando c'e', e tace quando non e' "
      "calcolata; l'intestazione della watchlist la dichiara una volta",
      "struttura delle oscillazioni (ultimo anno" in _ti494r and "struttura delle oscillazioni" not in _ti494n
      and ROT.INTESTAZIONE_STRUTTURA in _tw473, _ti494r[-900:])
_oc494 = {**_ocand, "settori": [{**_ocand["settori"][0], "titoli": [dict(_ocand["settori"][0]["titoli"][0],
                                                                          struttura=_dmr494)]}]}
check("v494 collegamento ESEGUITO: anche i candidati di settore portano la struttura",
      "ROTTA AL RIBASSO" in "\n".join(ROT.righe_candidati(_oc494, {"AAA": {"stato": "ok", "voci": []}})))
_calc494 = _corpo_di(Path(__file__).with_name("numeri_libro.py").read_text(), "calcola")
check("v494 collegamento: calcola passa la struttura alla tenuta, e i segnali con le loro notizie al risultato",
      "rotazione.struttura(BL.get(t)" in _calc494 and "struttura=strutt" in _calc494
      and 'out["segnali"] = segnali_libro(out["tenuta"], out["ordini"])' in _calc494
      # v499 — RIAGGANCIATO: le notizie si leggono per TUTTE le posizioni, coi segnali davanti (nomi_notizie)
      and 'out["nomi_notizie"] = rotazione.nomi_notizie(out["segnali"], TK)' in _calc494
      and 'rotazione.notizie_recenti(list(out["nomi_notizie"])' in _calc494)
check("v494 collegamento ESEGUITO: valuta_ordini da' a ogni ordine la sua struttura (un ordine e' un ingresso), e la "
      "resa degli ordini la stampa",
      "struttura" in _vo492 and "struttura delle oscillazioni" in "\n".join(
          NL.righe_ordini({"righe": [dict(_vo492, struttura=_rib494)], "insieme": None, "inattivi": []})))
_tm494 = NL.tenuta_posizioni(["AAA"], {"AAA": _b489["AAA"]}, {}, _sem481(), {"AAA": 100.0}, {"AAA": 50.0}, {"AAA": 10},
                             {"AAA": 1.0}, _ny489, struttura={"AAA": _dmr494})
_rtm494 = "\n".join(NL.righe_tenuta(_tm494))
_rtm494n = "\n".join(NL.righe_tenuta(NL.tenuta_posizioni(["AAA"], {"AAA": _b489["AAA"]}, {}, _sem481(), {"AAA": 100.0},
                                                         {"AAA": 50.0}, {"AAA": 10}, {"AAA": 1.0}, _ny489)))
check("v494 collegamento ESEGUITO: la tenuta porta la struttura di ogni posizione e la dichiara informazione, non prova "
      "e non vendita; senza struttura calcolata non dice niente",
      "ROTTA AL RIBASSO" in _rtm494 and "non una prova in piu' (B3) — e non vende" in _rtm494
      and "struttura delle oscillazioni" not in _rtm494n, _rtm494[:1200])
_sint494 = NL.sintesi({**_o483, "segnali": {"AAA": ["tenuta: IN OSSERVAZIONE"]},
                       "notizie": {"AAA": {"stato": "ok", "voci": [_vv(3, "AAA wins a contract")], "copre_da": None,
                                           "lette": 15}}})
check("v494 collegamento ESEGUITO: la sintesi stampa il blocco delle ultimissime notizie con il perche' di ogni nome",
      "NOTIZIE ULTIMISSIME — TUTTE LE POSIZIONI" in _sint494          # v499 — riagganciato: tutte, non solo i segnali
      and "AAA — tenuta: IN OSSERVAZIONE" in _sint494 and "AAA wins a contract" in _sint494
      and "NOTIZIE ULTIMISSIME" not in NL.sintesi(_o483), _sint494[-600:])

# --- le soglie stanno nel libro e il codice le rilegge (v474: un numero, un posto) ---
_lib494 = (Path(__file__).resolve().parent.parent / "memoria" / "LIBRO.md").read_text(encoding="utf-8")
_sez494 = _lib494[_lib494.find("**Massimi e minimi: la STRUTTURA DELLE OSCILLAZIONI**"):_lib494.find("## 1ter")]
_m494 = {"anno": re.search(r"nell'\*\*ultimo anno\*\*", _sez494), "mostra": re.search(r"Si mostrano gli \*\*ultimi (\d+)\*\*", _sez494),
         "rsi": re.search(r"almeno \*\*(\d+) punti\*\* di RSI", _sez494), "vol": re.search(r"le ultime (\d+) concluse", _sez494),
         "vicino": re.search(r"entro \*\*(\d+) ATR\*\* dal prezzo", _sez494),
         "recente": re.search(r"da non più di \*\*(\d+) sedute\*\*", _sez494), "ore": re.search(r"ultime \*\*(\d+) ore\*\*", _sez494),
         "lato": re.search(r"(\d+) sedute prima e (\d+) dopo", _sez494)}
check("v494 le soglie della struttura si rileggono da LIBRO.md §1bis e coincidono col codice: un anno, 3 punti per verso, "
      "3 punti di RSI, 20 sedute, 1 ATR, 10 sedute, 72 ore, 5 sedute per lato, alla pari entro mezzo ATR",
      all(_m494.values()) and ROT.ANNI_STRUTTURA == 1 and int(_m494["mostra"].group(1)) == ROT.STR_MOSTRA
      and int(_m494["rsi"].group(1)) == ROT.STR_RSI and int(_m494["vol"].group(1)) == ROT.STR_VOLUMI
      and int(_m494["vicino"].group(1)) == ROT.VICINO_ATR and int(_m494["recente"].group(1)) == ROT.STR_RECENTE
      and int(_m494["ore"].group(1)) == ROT.NOTIZIE_ORE
      and int(_m494["lato"].group(1)) == int(_m494["lato"].group(2)) == ROT.PAV_LATO
      and "entro mezzo ATR" in _sez494 and ROT.PAV_LARGHEZZA_ATR == 0.5 and "massimi e minimi decrescenti" in _sez494,
      str({k: (v.group(0) if v else None) for k, v in _m494.items()}))
_fmt494 = (Path(__file__).resolve().parent.parent / "memoria" / "FORMATO_ANALISI.md").read_text(encoding="utf-8")
check("v494 FORMATO_ANALISI: la struttura e le ultimissime notizie nella sezione 6 e negli ingressi (7d-quinquies), e la "
      "richiesta nel registro del 17/10",
      "7d-quinquies. **la STRUTTURA e le ULTIMISSIME NOTIZIE**" in _fmt494 and "**STRUTTURA DELLE OSCILLAZIONI**" in _fmt494
      and "NOTIZIE ULTIMISSIME** di `numeri_libro.py`" in _fmt494
      # v505 — la voce ha la sua chiave nel registro: si cerca li', non la congiunzione che la legava alla precedente
      and "- `[notizie]` le ultimissime notizie dei nomi con un ingresso possibile o un'uscita accesa (17/10)" in _fmt494)

# ================================================================ v495 — la struttura e' «solo informazione»
# Decisione del CEO del 17/10/2026, alla domanda se la struttura delle oscillazioni dovesse entrare come prova nel bilancio
# dell'evidenza (LIBRO.md §1sexies), testuale: "solo informazione". La proprieta' che la decisione impone: la riga della
# tenuta — esito, prove, esiti possibili, media, fisco — e' la STESSA con qualunque struttura accanto, o senza. La
# struttura e' la famiglia del prezzo, la stessa della tendenza: contarla accanto alla tendenza sarebbe il prezzo che parla
# due volte (B3). Le strutture si costruiscono nei tre versi che contano — ribassista, rotta al ribasso, rialzista — e i
# nomi coprono i tre esiti del bilancio, perche' un gate che guarda un esito solo non vede gli altri (v419, v420).
_tk495 = ["BBB", "CCC", "AAA", "DDD", "EEE"]
def _tn495(st):
    return NL.tenuta_posizioni(_tk495, _bt481, _rt481, _sem481(), _px481, {**{k: 50.0 for k in _bt481}, "EEE": 120.0},
                               {k: 10 for k in _bt481}, {"AAA": 0.1, "BBB": 0.2, "CCC": 0.4, "DDD": 0.2, "EEE": 0.1},
                               _ALLE17, _dec481, {"fx": 1.12, "valore": 5000.0, "rlibro": {}, "rqqq": {}, "rend": {},
                                                  "trim": {"EEE": 5}},
                               struttura=None if st is None else {k: st for k in _tk495})
_senza495 = lambda tn: _json.dumps([{k: v for k, v in r.items() if k != "struttura"} for r in tn["righe"]],
                                   sort_keys=True, default=str)
_ril495 = _st494([80, 90, 84, 94, 88, 98, 92, 96])
_var495 = {n: _tn495(st) for n, st in (("senza", None), ("ribassista", _rib494), ("rotta", _dmr494), ("rialzista", _ril495))}
check("v495 la struttura e' «solo informazione» (CEO, 17/10): esito, prove e il resto della riga della tenuta sono gli "
      "stessi con una struttura ribassista, rotta al ribasso, rialzista o assente — e la struttura c'e' davvero accanto",
      _rib494["stato"] == "RIBASSISTA" and _dmr494["rottura"] == "ribasso" and _ril495["stato"] == "RIALZISTA"
      and all(_senza495(v) == _senza495(_var495["senza"]) for v in _var495.values())
      and all("struttura" in r for n, v in _var495.items() if n != "senza" for r in v["righe"])
      and {r["esito"] for r in _var495["senza"]["righe"]} >= {"EVIDENZA CONTRARIA FORTE", NL.CONFLITTO, "EVIDENZA NON CONTRARIA"},
      str({n: [(r["tk"], r["esito"]) for r in v["righe"]] for n, v in _var495.items()}))

# ============================== v496 — POSIZIONAMENTO: PUT E CALL, SCADENZE, GRANDI OPERATORI, BITCOIN ==============================
# Il CEO, 17/10/2026: «Effettua anche analisi su put e call e sui grandi movimenti che vengono effettuati il week end … Rendi
# sempre tutto strutturale»; alla domanda su quali movimenti: «Scadenza delle opzioni, Posizioni dei grandi operatori, Bitcoin
# nel weekend». E: «Recupera altrove dati variazione annua della leva». Lo stato si COSTRUISCE (v425, v429): nessuna rete.
import posizionamento as PZ
import urllib.error as _ue496
from datetime import date as _d496, datetime as _dt496, timedelta as _td496


def _opz496(tk, scad, tipo, strike, oi, vol, bid, ask, ultimo=None):
    return {"option": f"{tk}{scad[2:4]}{scad[5:7]}{scad[8:10]}{tipo}{int(round(strike * 1000)):08d}",
            "open_interest": oi, "volume": vol, "bid": bid, "ask": ask, "last_trade_price": ultimo}


_O496 = []
for _s496 in ("2026-10-16", "2026-10-23", "2026-11-20", "2026-12-18"):
    for _k496 in (90, 95, 100, 105, 110):
        _O496.append(_opz496("XYZ", _s496, "C", _k496, 10, 1, max(0.05, 100 - _k496) + 2.0, max(0.05, 100 - _k496) + 2.2))
        _O496.append(_opz496("XYZ", _s496, "P", _k496, 10, 1, max(0.05, _k496 - 100) + 1.8, max(0.05, _k496 - 100) + 2.0))
# la mensile di novembre: open interest costruito perche' il max pain sia 100 (2500 a 95 e a 105, 1000 a 100)
for _x496 in _O496:
    if "XYZ261120" in _x496["option"]:
        _x496["open_interest"] = {"C00095000": 100, "C00100000": 300, "P00100000": 300, "P00105000": 100}.get(
            _x496["option"][9:], 0)
# i piu' scambiati: la scadenza della seduta (16/10) ha il volume maggiore ma non conta; fuori dal denaro vincono
# call 110 del 23/10 e put 90 del 20/11
for _x496 in _O496:
    _x496["volume"] = {"XYZ261016C00110000": 9000, "XYZ261016P00090000": 9000, "XYZ261023C00110000": 700,
                       "XYZ261120C00105000": 300, "XYZ261120P00090000": 800, "XYZ261023P00095000": 500,
                       "XYZ261023C00090000": 5000}.get(_x496["option"], _x496["volume"])
_O496.append(_opz496("XYZ1", "2026-11-20", "C", 50, 99999, 99999, 50, 51))       # radice rettificata: fuori
# ⚠ una radice di sole LETTERE diversa dal simbolo: la regex la legge, e solo il controllo della radice la toglie (la
#   prima stesura aveva solo XYZ1, che la regex scarta da se': l'iniezione del controllo tolto non mordeva)
_O496.append(_opz496("XYZQ", "2026-11-20", "P", 60, 88888, 88888, 40, 41))
_CAT496 = {"data": {"current_price": 101.0, "close": 100.0, "iv30": 50.0, "last_trade_time": "2026-10-16T15:59:59",
                    "options": _O496}}
_OGGI496 = _d496(2026, 10, 17)
_ct496 = PZ.contratti(_CAT496, "XYZ")
check("v496 la catena CBOE si legge per radice del simbolo: i contratti di un'altra radice (XYZ1, XYZQ) restano fuori, "
      "scadenza, tipo e strike dal simbolo dell'opzione",
      len(_ct496) == 40 and all(c["strike"] not in (50, 60) for c in _ct496)
      and {"scad": "2026-11-20", "tipo": "P", "strike": 105.0} in [{k: c[k] for k in ("scad", "tipo", "strike")} for c in _ct496])
check("v496 il terzo venerdi' del mese, col calendario (ottobre 2026 il 16, novembre il 20, dicembre il 18)",
      [PZ.terzo_venerdi(2026, m) for m in (10, 11, 12)] == [_d496(2026, 10, 16), _d496(2026, 11, 20), _d496(2026, 12, 18)])
_mens496 = PZ.scadenze_mensili(["2026-10-16", "2026-10-23", "2026-11-20", "2026-12-18"], _OGGI496)
check("v496 le scadenze MENSILI si scelgono fra quelle LISTATE, dopo oggi: novembre a 34 giorni, dicembre trimestrale "
      "(«tre streghe»); una scadenza passata e una settimanale no",
      _mens496 == [{"data": "2026-11-20", "trimestrale": False, "giorni": 34},
                   {"data": "2026-12-18", "trimestrale": True, "giorni": 62}], str(_mens496))
_gf496 = PZ.scadenze_mensili(["2025-04-11", "2025-04-17", "2025-04-25", "2025-05-16"], _d496(2025, 4, 1))
_gf496b = PZ.scadenze_mensili(["2025-04-17", "2025-04-18", "2025-05-16"], _d496(2025, 4, 1))
check("v496 col venerdi' festivo (Venerdi' Santo, 18/04/2025) la mensile e' il giovedi' listato; se il venerdi' e' listato "
      "vince il venerdi', e il giovedi' prima e' una scadenza qualunque",
      [m["data"] for m in _gf496] == ["2025-04-17", "2025-05-16"] and [m["data"] for m in _gf496b] == ["2025-04-18", "2025-05-16"])
check("v496 il max pain e' lo strike a cui il valore delle opzioni in scadenza e' MINIMO (qui 100: 1.000 contro 2.500 a 95 "
      "e a 105), fra gli strike plausibili attorno al prezzo",
      PZ.max_pain(_ct496, "2026-11-20", 100.0) == 100 and PZ.max_pain(_ct496, "2026-11-20", 300.0) is None)
_conti496 = lambda q: PZ.scadenza_dei_conti(["2026-10-23", "2026-11-20"], {"data": "2026-10-23", "quando": q}, _OGGI496)
check("v496 la scadenza che comprende i conti: lo stesso giorno solo se escono prima dell'apertura; dopo la chiusura, o "
      "senza ora dichiarata, la successiva (il verso prudente)",
      _conti496("time-pre-market") == "2026-10-23" and _conti496("time-after-hours") == "2026-11-20"
      and _conti496("time-not-supplied") == "2026-11-20" and PZ.scadenza_dei_conti(["2026-10-23"], None, _OGGI496) is None)
_ps496 = PZ.piu_scambiati(_ct496, 100.0, "2026-10-16")
check("v496 le piu' scambiate: solo FUORI dal denaro (call sopra il prezzo, put sotto), esclusa la scadenza della seduta "
      "(9.000 contratti il 16/10 non contano) e in contratti, non in premio (la call 90 del 23/10 e' nel denaro)",
      (_ps496["C"]["strike"], _ps496["C"]["scad"]) == (110.0, "2026-10-23")
      and (_ps496["P"]["strike"], _ps496["P"]["scad"]) == (90.0, "2026-11-20"), str(_ps496))
_rie496 = PZ.riepilogo(_CAT496, "XYZ", _OGGI496, {"data": "2026-10-23", "quando": "time-after-hours"}, in_seduta=False)
_ries496 = PZ.riepilogo(_CAT496, "XYZ", _OGGI496, None, in_seduta=True)
check("v496 il riepilogo: prezzo di CHIUSURA fuori seduta e quello corrente in seduta; la mensile appena scaduta (16/10) che "
      "l'istantanea porta ancora; la quota d'open interest che scade alla mensile; la seduta dei volumi",
      _rie496["spot"] == 100.0 and _ries496["spot"] == 101.0 and _rie496["mensile_scaduta"] == "2026-10-16"
      and _rie496["mensile"]["data"] == "2026-11-20" and abs(_rie496["mensile"]["quota_oi"] - 800 / (800 + 20 * 10) * 100) < 1e-9
      and _rie496["seduta"] == "2026-10-16" and _rie496["scadenza_conti"] == "2026-11-20" and _rie496["distacco_conti"] == 28)
check("v496 put/call dei VOLUMI su tutta la seduta (compresa la scadenza del giorno), dell'OPEN INTEREST sulle sole scadenze "
      "vive",
      abs(_rie496["pc_vol"] - sum(c["vol"] for c in _ct496 if c["tipo"] == "P") / sum(c["vol"] for c in _ct496 if c["tipo"] == "C")) < 1e-12
      and abs(_rie496["pc_oi"] - sum(c["oi"] for c in _ct496 if c["tipo"] == "P" and c["scad"] >= "2026-10-17")
              / sum(c["oi"] for c in _ct496 if c["tipo"] == "C" and c["scad"] >= "2026-10-17")) < 1e-12)

# --- il movimento implicito e' LO STESSO di app.js: le due lingue sulla stessa catena (v161, il contratto v323) ---
_JS496 = r"""
const fs = require("fs"), vm = require("vm");
const src = fs.readFileSync(process.argv[2], "utf8");
const el = () => ({addEventListener(){}, classList:{add(){},remove(){},toggle(){},contains:()=>false}, style:{}, dataset:{},
  hidden:true, querySelector:()=>el(), querySelectorAll:()=>[], closest:()=>null});
const ctx = {console:{log(){},warn(){},error(){}}, document:{querySelector:()=>el(), querySelectorAll:()=>[],
  getElementById:()=>el(), createElement:()=>el(), addEventListener(){}, body:el()},
  localStorage:{getItem:()=>null, setItem(){}, removeItem(){}}, window:{addEventListener(){}, matchMedia:()=>({matches:false})},
  navigator:{clipboard:{}}, fetch:()=>Promise.reject(new Error("offline")), setInterval:()=>0, clearInterval(){},
  setTimeout:()=>0, clearTimeout(){}, Event:class{}, MutationObserver:class{observe(){}}};
vm.createContext(ctx); vm.runInContext(src, ctx, {filename: "app.js"});
const casi = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
process.stdout.write(JSON.stringify(casi.map(o => vm.runInContext("movimentoImplicito(" + JSON.stringify(o) + ")", ctx))));
"""
def _casojs496(spot, scad):
    cs = [c for c in _ct496 if c["scad"] == scad]
    riga = lambda c: {"strike": c["strike"], "bid": c["bid"], "ask": c["ask"], "iv": 50, "vol": c["vol"], "oi": c["oi"]}
    return {"spot": spot, "expiries": [{"date": scad, "calls": [riga(c) for c in sorted(cs, key=lambda c: c["strike"]) if c["tipo"] == "C"],
                                         "puts": [riga(c) for c in sorted(cs, key=lambda c: c["strike"]) if c["tipo"] == "P"]}]}
_casi496 = [(100.0, "2026-11-20"), (102.5, "2026-11-20"), (97.0, "2026-12-18"), (100.0, "2026-10-23")]
with tempfile.TemporaryDirectory() as _td496d:
    _jsf496, _inf496 = Path(_td496d) / "mi.js", Path(_td496d) / "casi.json"
    _jsf496.write_text(_JS496, encoding="utf-8")
    _inf496.write_text(_json.dumps([_casojs496(s, d) for s, d in _casi496]), encoding="utf-8")
    _rj496 = subprocess.run(["node", str(_jsf496), str(Path(__file__).resolve().parent.parent / "assets" / "app.js"),
                             str(_inf496)], capture_output=True, text=True, timeout=120)
try:
    _js496 = _json.loads(_rj496.stdout)
except ValueError:
    _js496 = None
_py496 = [PZ.movimento_implicito(_ct496, s, d) for s, d in _casi496]
_conf496 = lambda j, p: (j is not None and p is not None and j["scadenze"][0]["strike"] == p["strike"]
                         and abs(j["scadenze"][0]["pct"] - p["pct"]) < 1e-9 and abs(j["scadenze"][0]["straddle"] - p["straddle"]) < 1e-9
                         and (j["scadenze"][0]["putVicino"] or {}).get("strike") == (p["put_vicino"] or {}).get("strike")
                         and (j["scadenze"][0]["callVicino"] or {}).get("strike") == (p["call_vicino"] or {}).get("strike"))
check("v496 il movimento implicito della catena CBOE e' LA STESSA definizione di movimentoImplicito in app.js: stesso strike "
      "(a parita' di distanza il piu' basso), stesso straddle, stessa percentuale, stesso open interest dentro il movimento — "
      "eseguite le due lingue sugli stessi quattro casi",
      _js496 is not None and len(_js496) == 4 and all(_conf496(j, p) for j, p in zip(_js496, _py496)),
      f"js {str(_js496)[:300]} · py {str(_py496)[:300]} · err {_rj496.stderr[-300:]}")

# --- il put/call di mercato: la memoria delle sedute, tre esiti per giorno (v389) ---
_pcj496 = {"ratios": [{"name": "TOTAL PUT/CALL RATIO", "value": "0.92"}, {"name": "EQUITY PUT/CALL RATIO", "value": "0.65"},
                      {"name": "INDEX PUT/CALL RATIO", "value": "1.05"}, {"name": "SPX + SPXW PUT/CALL RATIO", "value": "1.46"},
                      {"name": "CBOE VOLATILITY INDEX (VIX) PUT/CALL RATIO", "value": "0.32"}],
           "EQUITY OPTIONS": [{"name": "VOLUME", "call": 3284761, "put": 2130650, "total": 5415411}]}
check("v496 il file CBOE di una seduta: i rapporti PUBBLICATI dalla borsa (non ricalcolati dai volumi: v415) e i volumi "
      "delle azioni",
      PZ.leggi_pc(_pcj496, "2026-10-16") == {"data": "2026-10-16", "totale": 0.92, "azioni": 0.65, "indici": 1.05, "spx": 1.46,
                                             "vix": 0.32, "azioni_put": 2130650, "azioni_call": 3284761})


def _leggi496(url):
    d = url.split("/")[-1][:10]
    if d == "2026-10-15":
        raise _ue496.URLError("rete")
    if d in ("2026-10-16", "2026-09-07"):
        raise _ue496.HTTPError(url, 403, "Forbidden", {}, None)
    return _json.dumps({"ratios": [{"name": "EQUITY PUT/CALL RATIO", "value": "0.60"}]}).encode()


_mem496 = {}
_ag496 = PZ.aggiorna_pc(_OGGI496, _mem496, leggi=_leggi496, paralleli=2)
check("v496 la memoria del put/call: un 403 VECCHIO e' una borsa chiusa e si registra (non si chiede piu'), un 403 di ieri e' "
      "un file non ancora pubblicato e NON si registra, un errore di rete non e' un'assenza e si conta fra le NON lette",
      _mem496.get("2026-09-07") == {"data": "2026-09-07", "assente": 403} and "2026-10-16" not in _mem496
      and "2026-10-15" not in _mem496 and _ag496["non_lette"] == ["2026-10-15"]
      and _ag496["non_ancora_pubblicate"] == ["2026-10-16"] and _mem496.get("2026-10-14", {}).get("azioni") == 0.60
      and "2026-10-17" not in PZ.giorni_mancanti(_OGGI496, {}) and "2026-10-11" not in PZ.giorni_mancanti(_OGGI496, {}),
      str(_ag496))
_memst496 = {f"2026-09-{g:02d}": {"data": f"2026-09-{g:02d}", "azioni": a, "totale": a + 0.3}
             for g, a in zip(range(1, 31), [0.5 + (i % 7) * 0.05 for i in range(30)])}
_memst496["2026-09-15"] = {"data": "2026-09-15", "assente": 403}
_st496 = PZ.stato_pc(_memst496)
_az496 = [r["azioni"] for k, r in sorted(_memst496.items()) if r.get("azioni") is not None]
_me496 = [sum(_az496[i - 9:i + 1]) / 10 for i in range(9, len(_az496))]
check("v496 lo stato del put/call: percentile midrank dell'ultima seduta fra tutte, media di 10 sedute col suo percentile "
      "fra le medie, le assenze fuori dalla distribuzione",
      _st496["n"] == 29 and _st496["rango"] == int(ROT.percentile_midrank(_az496[-1], _az496) + 0.5)
      and abs(_st496["media"] - _me496[-1]) < 1e-12 and _st496["n_medie"] == 20
      and _st496["rango_media"] == int(ROT.percentile_midrank(_me496[-1], _me496) + 0.5), str(_st496)[:300])

# --- la storia per titolo: si registra solo a seduta conclusa, una volta sola ---
_NY496 = PZ.NEW_YORK
_rr496 = {"XYZ": {"seduta": "2026-10-16", "pc_vol": 0.8, "pc_oi": 1.1, "iv30": 50.0}, "VUO": None}
_reg496 = lambda fase, h, m, mem: PZ.registra_titoli(_rr496, mem, fase, _dt496(2026, 10, 16, h, m, tzinfo=_NY496))
_m1, _m2, _m3, _m4 = [], [], [], []
check("v496 la storia delle opzioni per titolo si scrive solo a seduta CONCLUSA — a borsa chiusa o dalle 16:30 di New York "
      "(dati differiti di 15 minuti) — e una volta sola per seduta",
      _reg496("seduta", 14, 0, _m1) == 0 and _reg496("after-hours", 16, 20, _m2) == 0 and _reg496("after-hours", 16, 40, _m3) == 1
      and _reg496("chiuso", 12, 0, _m4) == 1 and _reg496("chiuso", 12, 0, _m4) == 0 and _m4[0]["data"] == "2026-10-16")
_sto496 = [{"data": f"2026-08-{g:02d}", "tk": "XYZ", "pc_vol": 0.5 + g / 100, "pc_oi": 1.0, "iv30": 40 + g} for g in range(1, 26)]
_testo496 = PZ.storia_titolo(_sto496, "XYZ")
check("v496 sotto 20 sedute registrate la storia DICE quante ce ne sono invece di pubblicare un percentile; da 20 il "
      "percentile dell'ultima seduta fra le registrate",
      "in costruzione: 5 sedute registrate" in PZ.storia_titolo(_sto496[:5], "XYZ")
      and "put/call dei volumi al 98° percentile" in _testo496 and "sulle 25 sedute registrate" in _testo496, _testo496)

# --- i grandi operatori (CFTC): per CODICE, la settimana prima per DATA ---
_hdr496 = ("Market_and_Exchange_Names,Report_Date_as_YYYY-MM-DD,CFTC_Contract_Market_Code,Open_Interest_All,"
           "Dealer_Positions_Long_All,Dealer_Positions_Short_All,Asset_Mgr_Positions_Long_All,Asset_Mgr_Positions_Short_All,"
           "Lev_Money_Positions_Long_All,Lev_Money_Positions_Short_All")
_righe496 = [_hdr496,
             "NASDAQ-100 Consolidated - CME,2026-10-13,20974+,1000,100,300,400,100,50,150",
             "NASDAQ-100 Consolidated - CME,2026-09-29,20974+,1000,100,300,400,100,50,250",
             "NASDAQ-100 Consolidated - CME,2026-10-06,20974+,1000,100,300,400,100,50,200",
             "ALTRO MERCATO,2026-10-13,999999,1000,1,1,1,1,1,1"]
_cot496 = PZ.cot_stato(PZ.cot_righe("\n".join(_righe496)))
_nq496 = _cot496["20974+"]["categorie"]["lev"]
check("v496 CFTC: i mercati per CODICE del regolatore; netto = lunghe meno corte in % dell'open interest; la variazione sulla "
      "rilevazione PRECEDENTE PER DATA (le righe arrivano in disordine); un codice assente si dichiara, non sparisce",
      abs(_nq496["pct"] - (-10.0)) < 1e-9 and abs(_nq496["var_pct"] - 5.0) < 1e-9 and _nq496["n"] == 3
      and _nq496["rango"] == int(ROT.percentile_midrank(-10.0, [-20.0, -15.0, -10.0]) + 0.5)
      and _cot496["20974+"]["precedente"] == "2026-10-06" and _cot496.get("13874+", {}).get("assente") is True,
      str(_cot496)[:400])
_rcot496 = "\n".join(PZ.righe_cot(_cot496, ["2023 (URLError)"]))
check("v496 la resa CFTC dichiara la data del MARTEDI' e la pubblicazione del venerdi', gli archivi non letti, il codice non "
      "trovato, la definizione del percentile e la base su Treasury e bitcoin",
      "martedi' 13/10/2026" in _rcot496 and "archivi NON letti: 2023" in _rcot496 and "codice 13874+ NON trovato" in _rcot496
      and "un corto al 100° percentile e' il MENO corto" in _rcot496 and "operazione sulla BASE" in _rcot496, _rcot496[:600])

# --- il bitcoin dall'ultima chiusura USA ---
_cand496 = PZ.candele_btc([[1792008000, 1, 1, 1, 81000.0, 1], [1792004400, 1, 1, 1, 80000.0, 1], ["x"]])
_camp496 = _dt496(2026, 10, 16, 16, 0, tzinfo=_NY496)          # 20:00 UTC: candela che inizia alle 19:00 UTC
_cand496b = PZ.candele_btc([[int(_camp496.timestamp()) - 3600, 1, 1, 1, 80000.0, 1],
                            [int(_camp496.timestamp()), 1, 1, 1, 80500.0, 1],
                            [int(_camp496.timestamp()) + 60 * 3600, 1, 1, 1, 84000.0, 1]])
check("v496 le candele del bitcoin in ordine di tempo; il prezzo alla campana e' la chiusura della candela che FINISCE alle "
      "16:00 di New York, e una candela mancante e' un buco, non la vicina (v207)",
      [c["t"] for c in _cand496] == [1792004400, 1792008000] and PZ.prezzo_alle(_cand496b, _camp496) == 80000.0
      and PZ.prezzo_alle(_cand496b, _camp496 + _td496(hours=5)) is None)
_bsab496 = _barre474([100.0] * 5, fine="2026-10-16")
_bgio496 = _barre474([100.0] * 5, fine="2026-10-15") + [{"t": "2026-10-16", "o": 1, "h": 1, "l": 1, "c": 1, "v": 1}]
check("v496 l'ultima chiusura USA CONCLUSA: di sabato e' venerdi' alle 16:00 di New York; durante la seduta e' quella di ieri",
      PZ.ultima_chiusura_usa(_bsab496, _dt496(2026, 10, 17, 9, 0, tzinfo=_NY496)) == (_d496(2026, 10, 16), _camp496)
      and PZ.ultima_chiusura_usa(_bgio496, _dt496(2026, 10, 16, 11, 0, tzinfo=_NY496))[0] == _d496(2026, 10, 15))
_ib496 = [100.0]
for _i496 in range(120):
    _ib496.append(_ib496[-1] * (1 + (0.02 if _i496 % 3 == 0 else -0.01)))
_ms496 = [50.0]
for _a496, _b496 in zip(_ib496, _ib496[1:]):
    _ms496.append(_ms496[-1] * math.exp(2 * math.log(_b496 / _a496)))
_btc496 = PZ.bitcoin(_cand496b, _barre474(_ms496, fine="2026-10-16"), _barre474(_ib496, fine="2026-10-16"), 100,
                     _dt496(2026, 10, 19, 6, 0, tzinfo=_NY496))
check("v496 MSTR sul bitcoin: beta e R² MISURATI su IBIT per data (qui costruiti a 2 e 1), il movimento del bitcoin dalla "
      "campana di venerdi' ad adesso, il livello delle 17:00 (future CME) e l'equivalente in dollari sulla posizione",
      _btc496 is not None and abs(_btc496["beta"] - 2.0) < 1e-9 and abs(_btc496["r2"] - 1.0) < 1e-9
      and abs(_btc496["var"] - 5.0) < 1e-9 and _btc496["venerdi"] and _btc496["cme"] == 80500.0
      and abs(_btc496["mstr_equivalente"] - 10.0) < 1e-9
      and abs(_btc496["dollari"] - 0.10 * _ms496[-1] * 100) < 1e-6, str(_btc496)[:400])
_rbtc496 = "\n".join(PZ.righe_btc(_btc496))
check("v496 la resa del bitcoin dice che e' un conto su una relazione misurata, non una previsione dell'apertura, e che il "
      "salto del future CME e' una convenzione di lettura",
      "NON una previsione dell'apertura" in _rbtc496 and "convenzione di lettura" in _rbtc496 and "R² 1,00" in _rbtc496, _rbtc496)

# --- i tre esiti delle rese: senza dati si dice, non si salta (v389) ---
check("v496 senza dati ogni blocco lo DICHIARA: put/call, CFTC, bitcoin, catene, scadenze",
      "NON DISPONIBILE" in "\n".join(PZ.righe_pc(None, {"non_lette": []}))
      and "NON DISPONIBILE" in "\n".join(PZ.righe_cot({}, []))
      and "NON DISPONIBILE: rete giu'" in "\n".join(PZ.righe_btc(None, "rete giu'"))
      and "catena NON letta" in "\n".join(PZ.righe_opzioni({"XYZ": None}, {"XYZ": 10}))
      and "NON DISPONIBILE" in "\n".join(PZ.righe_scadenze({}, _OGGI496)))
_rop496 = "\n".join(PZ.righe_opzioni({"XYZ": _rie496}, {"XYZ": 10}, {"XYZ": "storia delle opzioni in costruzione: 1 seduta registrata"}))
check("v496 la resa delle opzioni: la seduta dei volumi, il movimento implicito fino ai conti col distacco dichiarato quando la "
      "scadenza listata cade oltre una settimana dopo, le piu' scambiate col verso dichiarato ignoto, la storia",
      "seduta del 16/10/2026" in _rop496 and "cade 28 giorni dopo i conti" in _rop496
      and "il verso, comprate o vendute, non e' nei dati" in _rop496 and "1 seduta registrata" in _rop496
      and "volatilita' implicita a 30 giorni 50,0%" in _rop496 and "punti)" not in _rop496.split("XYZ —")[1].split("\n")[0], _rop496[:900])
_rsc496 = "\n".join(PZ.righe_scadenze({"SPY": _rie496}, _OGGI496))
check("v496 la resa delle scadenze: la mensile appena SCADUTA, la prossima mensile e la trimestrale coi giorni",
      "la mensile del 16/10/2026 e' SCADUTA" in _rsc496 and "prossima mensile: 20/11/2026 (fra 34 giorni)" in _rsc496
      and "prossima trimestrale: 18/12/2026 (fra 62 giorni)" in _rsc496, _rsc496)
check("v496 il segno non resta su un movimento che si arrotonda a zero («-0,0%» si legge come un calo)",
      PZ._sg(-0.04) == "0,0" and PZ._sg(0.04) == "0,0" and PZ._sg(0.06) == "+0,1" and PZ._sg(None) == "n.d.")

# --- i collegamenti: il comando unico, il formato, le memorie ---
_cm496 = {f: [a for _, a in AN.comandi(f)] for f in ("pre-market", "seduta", "after-hours", "chiuso")}
check("v496 il comando unico esegue posizionamento.py in ogni fase, e lo dichiara fra gli strumenti",
      all(["posizionamento.py"] in v for v in _cm496.values()) and "posizionamento.py" in AN.STRUMENTI)
_tm496, _ = AN.resa([], "## Cosa contiene la risposta\nx", memorie_cambiate=[AN.MEMORIE[0]])
_tn496, _ = AN.resa([], "## Cosa contiene la risposta\nx", memorie_cambiate=[])
check("v496 se le memorie del posizionamento cambiano il comando lo DICE (vanno committate col registro), altrimenti tace; e "
      "main le confronta prima e dopo il giro",
      "MEMORIA AGGIORNATA: memoria/cboe_putcall.jsonl" in _tm496 and "MEMORIA AGGIORNATA" not in _tn496
      and "memorie_cambiate=[p for p in MEMORIE if impronta(p) != prima_mem[p]]"
      in _corpo_di(Path(__file__).with_name("analisi.py").read_text(), "main"))
_fa496 = (Path(__file__).resolve().parent.parent / "memoria" / "FORMATO_ANALISI.md").read_text(encoding="utf-8")
_cl496 = AN.checklist() or ""
check("v496 il formato porta la sezione 5bis del posizionamento — informazione, non prove — e la richiesta del 17/10 nel registro "
      "delle richieste rese strutturali; la checklist la stampa",
      "5bis. **Posizionamento**" in _cl496 and "È tutto INFORMAZIONE" in _cl496 and "grandi operatori (CFTC)" in _cl496
      # v505 — riagganciato alla voce con chiave: pretendeva «variazione\nannua», l'a capo del vecchio paragrafo
      and "- `[leva]` la variazione annua della leva dal file storico FINRA" in _fa496 and "un'uscita accesa (17/10)" in _fa496)
check("v496 il posizionamento e' dichiarato nel censimento di /aggiorna con la sua ragione (v387)",
      "`scripts/posizionamento.py` resta **fuori**" in (Path(__file__).resolve().parent.parent / ".claude" / "commands" / "aggiorna.md")
      .read_text(encoding="utf-8"))
_main496 = _corpo_di(Path(__file__).with_name("posizionamento.py").read_text(), "main")
check("v496 collegamento in main: le catene delle posizioni E di SPY e QQQ, quattro archivi CFTC, le candele del bitcoin, MSTR "
      "e IBIT, il calendario dei conti; le memorie scritte solo senza --no-memoria",
      # v499 — RIAGGANCIATO: la riga pretendeva la lista scritta ["SPY", "QQQ"]; la gamma dei dealer aggiunge IWM, e la
      #   proprieta' e' che gli ETF degli indici ci siano TUTTI accanto alle posizioni, non la forma della lista
      'simboli = sorted(qta) + [t for t in INDICI_GEX if t not in qta]' in _main496 and {"SPY", "QQQ"} <= set(PZ.INDICI_GEX)
      and "range(ANNI_COT + 1)" in _main496
      and 'brief.barre, "IBIT"' in _main496 and "brief.calendario_trimestrali" in _main496
      and "if not a.no_memoria:\n        scrivi_memoria_pc(memoria)" in _main496 and "righe_opzioni(rie, qta, storia)" in _main496)

# --- la leva: la variazione annua accanto al semaforo, per data ---
_lv496 = NL.famiglia_leva({"storia": [["2026-08-01", 1453832], ["2026-09-01", 1480054]], "yoy": 31.4, "yoy_rango": 82,
                           "yoy_campione": {"n": 345, "dal": "1998-01-01", "al": "2026-09-01"},
                           "yoy_max": {"value": 80.5, "date": "2000-03-01"}, "history": [9, 1]})
check("v496 leva: il mese prima si cerca per DATA nello storico datato (la lista posizionale direbbe un calo che non c'e'), "
      "e un mese mancante e' non misurabile",
      _lv496["stato"] == "spento" and abs(_lv496["var_mese"] - (1480054 / 1453832 - 1)) < 1e-12
      and NL.famiglia_leva({"storia": [["2026-07-01", 1], ["2026-09-01", 2]]})["stato"] == "non misurabile"
      and NL.famiglia_leva({"history": [100, 102], "date": "2026-08-01"})["stato"] == "spento")
check("v496 leva: la variazione annua col suo percentile e il massimo storico, dichiarata contesto e non colore; senza lo "
      "storico FINRA il buco si dice",
      NL.resa_anno_leva(_lv496) == ("sull'anno +31,4% (82° percentile delle 345 variazioni annue da gennaio 1998; massimo "
                                    "+80,5% a marzo 2000) — contesto, non entra nel colore")
      and "NON calcolabile" in NL.resa_anno_leva(NL.famiglia_leva({"history": [1, 2]})))
_seg496 = {**_seg474, "margin": {"storia": [["2026-08-01", 1453832], ["2026-09-01", 1480054]], "yoy": 31.4, "yoy_rango": 82,
                                 "yoy_campione": {"n": 345, "dal": "1998-01-01", "al": "2026-09-01"}}}
_sm496 = NL.semaforo(_barre474(_sale), {k: _barre474(_sale, vol=_alto) for k in NL.LEADER}, _seg496, _ALLE17)
_sm496["reazioni"] = _rz
_rl496 = [r for r in NL.righe_semaforo(_sm496, None) if r.strip().startswith("leva:")]
check("v496 collegamento: la riga della leva nel semaforo porta la variazione annua col percentile",
      len(_rl496) == 1 and "sull'anno +31,4% (82° percentile delle 345" in _rl496[0] and "settembre 2026" in _rl496[0], str(_rl496))


# ============================ v497 — I CDS A 5 ANNI NELLE SCHEDE, E L'ABBINAMENTO NEI DUE VERSI ============================
# L'abbinamento titolo → entita' di ICE e' SCRITTO in config/cds_entita.json (un algoritmo per nome dava Super Micro →
# SUPERVALU). Una terza lista accanto a ui_watchlist.json e LIBRO.md e' un registro che invecchia da solo (C10, v479,
# v480) se nessuno la confronta: qui si confronta nei DUE versi. I riferimenti si riconoscono dalla FORMA (v410).
_cds497 = _json.loads((_ROOT / "config" / "cds_entita.json").read_text(encoding="utf-8"))
_ent497 = _cds497.get("entita") or {}
_azioni497 = {t for t in _ui480 if not _re480.search(r"(^\^|=[XF]$|-(USD|USDT|EUR)$)", t) and t != "BTP-V28"}
_chiavi497 = {t for t in _ent497 if t != "BTP-V28"}
check("v497 ogni azione seguita dalla pipeline e' classificata in config/cds_entita.json (codice ICE o null), e "
      "l'abbinamento non nomina titoli che nessuno segue",
      len(_azioni497) > 20 and _azioni497 == _chiavi497,
      f"non classificate: {sorted(_azioni497 - _chiavi497)} · classificate e non seguite: {sorted(_chiavi497 - _azioni497)}")
check("v497 l'abbinamento ha la data della verifica, ogni valore e' un codice o null, e il BTP punta al sovrano",
      bool(_cds497.get("verificato")) and all(v is None or (isinstance(v, str) and v.strip() == v and v) for v in _ent497.values())
      and _ent497.get("BTP-V28") == "ITALY", str({k: v for k, v in _ent497.items() if not (v is None or isinstance(v, str))}))

# --- la resa nelle schede: lo stato si COSTRUISCE (v425): oggi lo storico ha un giorno, domani ne avra' 60
_meta497 = {"fonte": "ICE Clear Credit", "letto": True, "data": "2026-10-16", "tasso_pct": 3.88, "tasso_fonte": "EFFR del 2026-10-15",
            "recupero": 0.4, "punti_max": 30.0, "storia": {"giorni": 63, "dal": "2026-07-15"},
            "indici": {"IG": {"serie": 47, "pb": 62.0, "var": {"5": {"da": "2026-10-09", "pb": 3.0}}},
                       "HY": {"serie": 47, "pb": 354.0, "var": {}}}}
_q497 = {"ticker": "CRWV", "cds": {"stato": "quotato", "codice": "COREWEI", "entita": "COREWEAVE INC", "contratto": "SNRFOR.USD.XR14",
                                   "cedola_pb": 500, "prezzo": 80.9439, "punti": 19.06, "pb": 1139.1, "indicativo": False,
                                   "data": "2026-10-16", "var": {"5": {"da": "2026-10-09", "pb": 101.4}, "21": {"da": "2026-09-17", "pb": None},
                                                                 "63": {"da": "2026-07-15", "pb": -12.0}},
                                   "storia": {"giorni": 63, "dal": "2026-07-15", "min_pb": 640.2, "min_data": "2026-07-20",
                                              "max_pb": 1139.1, "max_data": "2026-10-16"}}}
_rq497 = SP.riga_cds(_q497, _meta497)
check("v497 la riga del nome quotato: punti base con le migliaia, il fatto (prezzo su cedola, punti pagati), il contratto, "
      "il multiplo dell'indice DELLA STESSA CEDOLA, le variazioni per data con la base, il buco detto, minimo e massimo",
      "1.139 pb" in _rq497 and "prezzo 80,94 su cedola 500 (19,06 punti pagati in anticipo)" in _rq497
      and "[SNRFOR.USD.XR14]" in _rq497 and "3,2 volte l'indice CDX HY" in _rq497 and "5 giorni +101 pb (dal 09/10)" in _rq497
      and "21 giorni n.d. (il 17/09 non era quotato)" in _rq497 and "63 giorni -12 pb (dal 15/07)" in _rq497
      and "minimo 640 pb il 20/07" in _rq497, _rq497)
_neg497 = SP.riga_cds({"cds": {**_q497["cds"], "cedola_pb": 100, "prezzo": 101.03, "punti": -1.03, "pb": 77.0, "var": {}, "storia": {}}}, _meta497)
_ind497 = SP.riga_cds({"cds": {**_q497["cds"], "punti": 41.5, "indicativo": True}}, _meta497)
check("v497 punti ricevuti quando il prezzo e' sopra 100, l'indice IG per la cedola 100, e oltre 30 punti l'avviso che "
      "vale il prezzo",
      "1,03 punti ricevuti in anticipo" in _neg497 and "l'indice CDX IG" in _neg497
      and "oltre 30 punti anticipati lo spread dipende dal recupero" in _ind497, _neg497 + " | " + _ind497)
_ass497 = SP.riga_cds({"cds": {"stato": "assente", "verificato": "2026-10-17", "candidati": ["Micron Technology Inc"]}}, _meta497)
_nq497 = SP.riga_cds({"cds": {"stato": "non quotato oggi", "codice": "SPACEXP"}}, _meta497)
_nc497 = SP.riga_cds({"cds": {"stato": "non classificato"}}, _meta497)
_nd497 = SP.riga_cds({"ticker": "X"}, _meta497)
check("v497 gli altri tre stati e il buco della pipeline si dicono, ciascuno col suo nome (v406): nessun CDS e' una "
      "cosa, il dato che manca un'altra",
      "NESSUN CDS compensato a ICE" in _ass497 and "Micron Technology Inc" in _ass497 and "abbinamento non ancora deciso" in _ass497
      and "assente dalla pubblicazione del giorno" in _nq497 and "dato che manca" in _nq497
      and "NON CLASSIFICATO" in _nc497 and "non porta i CDS" in _nd497)
_testa497 = SP.riferimento_cds({"cds": {**_meta497, "letto": False, "errore": "HTTP 503", "non_classificati": ["NUOVO"]}})
check("v497 l'intestazione dice fonte, giorno, che il fatto e' il prezzo e la convenzione della conversione, gli indici, "
      "lo storico raccolto; se ICE non e' stato letto lo dice, e nomina i titoli da classificare",
      "il FATTO e' il prezzo" in _testa497 and "tasso piatto 3,88%" in _testa497 and "CDX investment grade serie 47 62 pb 5 giorni +3 pb" in _testa497
      and "63 giorni" in _testa497 and "ICE NON letto" in _testa497 and "HTTP 503" in _testa497 and "NUOVO" in _testa497
      and "il dato che manca" in SP.riferimento_cds({}), _testa497)
# il collegamento ESEGUITO (v483): genera() mette la testa una volta, la riga per ogni nome e quella del BTP
_dati497 = {"macro": {"cds": _meta497}, "watchlist": [{"ticker": "CRWV", "name": "CoreWeave", "price_asof": "2026-10-16", **_q497},
                                                      {"ticker": "MU", "name": "Micron", "price_asof": "2026-10-16",
                                                       "cds": {"stato": "assente", "verificato": "2026-10-17"}}],
            "portfolio": [{"ticker": "BTP-V28", "cds": {**_q497["cds"], "entita": "Rep Italy", "cedola_pb": 100, "pb": 63.0, "var": {}, "storia": {}}}]}
_g497 = SP.genera(_dati497, ["CRWV", "MU"], [])
check("v497 collegamento eseguito: genera() stampa l'intestazione dei CDS una volta, la riga CDS di ogni nome e quella "
      "del BTP sul sovrano",
      _g497.count("CDS a 5 anni (richiesta del CEO") == 1 and _g497.count("CDS 5 anni") == 3
      and "BTP-V28 [POSIZIONE, titolo di Stato] — CDS 5 anni 63 pb" in _g497, _g497[:400])

# ============================ v498 — LA PROVA DEL CDS NELLA TENUTA ============================
# Decisione del CEO del 17/10/2026: l'allargamento del CDS diventa una prova della tenuta. La MISURA la fa la pipeline
# (finestra_cds, provata in test_update_data.py); qui la soglia, gli stati, l'esito e la resa. Lo stato si COSTRUISCE
# (v425, v429): lo storico vero ha un giorno, e ogni prova su un mese sarebbe verde per assenza del fenomeno (v196).
def _cds498(eccesso=30.0, stato="misurato", cds_stato="quotato", nome=30.0, indice=0.0):
    if cds_stato != "quotato":
        return {"cds": {"stato": cds_stato}}
    if stato == "storico corto":
        f = {"stato": "storico corto", "n": 21, "giorni": 1, "servono": 22, "dal": "2026-10-16"}
    elif stato != "misurato":
        f = {"stato": stato, "n": 21, "da": "2026-09-16", "a": "2026-10-16", "indice": "IG",
             "perche": "il nome non e' quotato il 2026-09-16"}
    else:
        f = {"stato": "misurato", "n": 21, "da": "2026-09-16", "a": "2026-10-16", "indice": "IG", "pb_da": 100.0,
             "pb_a": 100.0 * (1 + nome / 100), "indice_da": 60.0, "indice_a": 60.0 * (1 + indice / 100),
             "nome_pct": nome, "indice_pct": indice, "eccesso_pct": eccesso}
    return {"cds": {"stato": "quotato", "pb": f.get("pb_a"), "indicativo": False, "finestra": f}}
_s498 = NL.SOGLIA_CDS
_vc498 = lambda e: NL.prova_cds(_cds498(eccesso=e))["verso"]
check("v498 soglia del CDS nei DUE versi con la stessa soglia (v482): oltre la soglia rispetto all'indice CONTRO, oltre "
      "la stessa all'ingiu' A FAVORE, il bordo stesso in mezzo (il numero deciso e' quello stampato, v496)",
      _vc498(_s498 + 0.1) == "contro" and _vc498(_s498) == "neutro" and _vc498(-_s498 - 0.1) == "favore"
      and _vc498(-_s498) == "neutro" and _vc498(0.0) == "neutro")
_p498 = {k: NL.prova_cds(v) for k, v in {
    "assente": _cds498(cds_stato="assente"), "corto": _cds498(stato="storico corto"), "buco": _cds498(stato="buco"),
    "nonclass": _cds498(cds_stato="non classificato"), "nonquot": _cds498(cds_stato="non quotato oggi"),
    "senza": {"analisti": {}}, "vecchio": {"cds": {"stato": "quotato", "pb": 100.0}}}.items()}
_p498["nessuna"] = NL.prova_cds(None)
check("v498 tre casi senza verso e non sono la stessa cosa (v406): chi non ha un CDS e lo storico ancora corto NON SI "
      "APPLICANO; il dato che manca — buco, nome non classificato o non quotato, snapshot senza CDS o senza la misura, "
      "nome non seguito — si', e dice perche'",
      all(p["verso"] is None for p in _p498.values())
      and _p498["assente"].get("applicabile") is False and _p498["corto"].get("applicabile") is False
      and _p498["corto"].get("in_attesa") is True and _p498["corto"].get("giorni") == 1
      and all(_p498[k].get("applicabile", True) is True for k in ("buco", "nonclass", "nonquot", "senza", "vecchio", "nessuna"))
      and "2026-09-16" in _p498["buco"]["perche"] and "v498" in _p498["vecchio"]["perche"]
      and "non classificato" in _p498["nonclass"]["perche"], str(_p498))
_tutto498 = dict(tendenza="favore", stime="favore", revisioni="favore", ricavi="favore", bilancio="favore", macro="neutro")
_eb498 = lambda c: NL.esito_bilancio({**{k: {"verso": v} for k, v in _tutto498.items()}, "cds": c})
_e498 = {k: _eb498(_p498[k]) for k in ("assente", "corto", "buco")}
check("v498 esito: senza CDS o con lo storico ancora corto il nome lascia correre SENZA diventare provvisorio (non e' "
      "un dato che manca); col CDS mancante per un buco e' provvisorio e nomina IN OSSERVAZIONE",
      all(_e498[k]["esito"] == "EVIDENZA NON CONTRARIA" and not _e498[k]["provvisorio"] and "cds" not in _e498[k]["ignoti"]
          for k in ("assente", "corto"))
      and _e498["buco"]["provvisorio"] and "IN OSSERVAZIONE" in _e498["buco"]["possibili"] and "cds" in _e498["buco"]["ignoti"],
      str(_e498))
check("v498 regola: tendenza rotta + CDS contro senza crescita = EVIDENZA CONTRARIA FORTE; il CDS a favore NON e' crescita e "
      "non apre un conflitto; il CDS contro con la tendenza intatta mette in osservazione",
      NL.regola_esito({"tendenza": "contro", "cds": "contro"}) == "EVIDENZA CONTRARIA FORTE"
      and NL.regola_esito({"tendenza": "contro", "cds": "favore"}) == "IN OSSERVAZIONE"
      and NL.regola_esito({"tendenza": "favore", "cds": "contro"}) == "IN OSSERVAZIONE"
      and "cds" in NL.PROVE and "cds" not in NL.CRESCITA and NL.VERSI_POSSIBILI["cds"] == ("contro", "neutro", "favore"))
_vt498 = NL.valuta_tenuta(_barre474(_sale), {**_riga481(), **_cds498(eccesso=_s498 + 5)}, _sem481(), _ALLE17)
check("v498 collegamento eseguito: valuta_tenuta legge il CDS dalla riga della pipeline, e la sua prova entra nell'esito "
      "(EVIDENZA NON CONTRARIA diventa IN OSSERVAZIONE)",
      _vt498["prove"]["cds"]["verso"] == "contro" and _vt498["esito"] == "IN OSSERVAZIONE"
      and NL.valuta_tenuta(_barre474(_sale), {**_riga481(), **_cds498(cds_stato="assente")}, _sem481(), _ALLE17)["esito"]
      == "EVIDENZA NON CONTRARIA", str(_vt498["prove"]["cds"]))
_soglie498 = {"soglia": (_num481(r"di oltre il \*\*(\d+)%\*\* PIÙ"), NL.SOGLIA_CDS),
              "giorni": (_num481(r"in \*\*(\d+)\*\* giorni di compensazione"), UD.CDS_SEDUTE_PROVA)}
check("v498 la soglia e la finestra del CDS nel codice sono QUELLE di LIBRO.md §1sexies, lette dal libro (v474), e il "
      "libro porta la risposta del CEO parola per parola e la misura dello storico che non c'e'",
      all(a is not None and abs(a - b) < 1e-9 for a, b in _soglie498.values())
      and "Si, se poi riesci già a trovare dati storici per iniziarlo già a misurare adesso meglio" in _s1sex.replace("\n", " ")
      and "risponde 403 sia da questo ambiente sia" in _s1sex.replace("\n", " "), str(_soglie498))
# --- la resa nel blocco delle posizioni: la regola una volta, la prova misurata fra le prove, chi non ce l'ha in silenzio
_rt498 = {**_rt481, "AAA": {**_rt481["AAA"], **_cds498(eccesso=30.0)}, "BBB": {**_rt481["BBB"], **_cds498(cds_stato="assente")},
          "CCC": {**_rt481["CCC"], **_cds498(stato="storico corto")}, "EEE": {**_rt481["EEE"], **_cds498(eccesso=30.0)}}
_tn498 = NL.tenuta_posizioni(["BBB", "CCC", "AAA", "DDD", "EEE"], _bt481, _rt498, _sem481(), _px481,
                             {**{k: 50.0 for k in _bt481}, "EEE": 120.0}, {k: 10 for k in _bt481},
                             {"AAA": 0.1, "BBB": 0.2, "CCC": 0.4, "DDD": 0.2, "EEE": 0.1}, _ALLE17, _dec481,
                             {"fx": 1.12, "valore": 5000.0, "rlibro": {}, "rqqq": {}, "rend": {}, "trim": {"EEE": 5}})
_rtn498 = "\n".join(NL.righe_tenuta(_tn498))
def _blk498(tk):
    # il blocco di una posizione: dalla sua riga d'esito alla riga successiva che non e' rientrata
    i = _rtn498.find(f"\n  {tk:5} ")
    if i < 0:
        return ""
    m = re.search(r"\n  \S", _rtn498[i + 1:])
    return _rtn498[i + 1:i + 1 + m.start()] if m else _rtn498[i + 1:]
check("v498 resa: la regola del CDS sta UNA volta in testa al blocco, con chi ha un CDS, chi no, chi non si sa, e quanti "
      "giorni di storico mancano (dalla pipeline, nessuna data proiettata)",
      _rtn498.count("CDS (decisione del CEO del 17/10/2026)") == 1
      and "con un CDS compensato a ICE: AAA, CCC, EEE" in _rtn498 and "senza, e la prova non si applica: BBB" in _rtn498
      and "stato del CDS non noto: DDD" in _rtn498
      and "NON ANCORA IN FUNZIONE: servono 22 giorni di compensazione raccolti, oggi 1 (dal 16/10/2026)" in _rtn498,
      _rtn498[:1500])
check("v498 resa: la prova misurata sta fra le prove contro coi suoi numeri e l'indice; il nome senza CDS non porta una "
      "riga CDS; CDS e bilancio contro insieme si dichiarano lo stesso canale (B3)",
      "CDS +30,0% in 21 giorni di compensazione (100 → 130 pb dal 16/09) contro 0,0% dell'indice CDX IG: +30,0% "
      "rispetto all'indice" in _blk498("AAA") and "CDS" not in _blk498("BBB").replace("CDS compensato", "")
      and NL.NOTA_CDS_CANALE in _blk498("EEE") and NL.NOTA_CDS_CANALE not in _blk498("AAA")
      and "CDS: il run della pipeline non porta i CDS" in _blk498("DDD"), _blk498("AAA") + " || " + _blk498("BBB"))
_o498 = {**_o481, "watchlist": [_w473("SPEC", tenuta=NL.valuta_tenuta(_barre474(_sale), {**_riga481(), **_cds498(cds_stato="assente")},
                                                                      _sem481(), _ALLE17)),
                                _w473("OCCA", tenuta=NL.valuta_tenuta(_barre474(_sale), {**_riga481(), **_cds498(eccesso=-30.0, nome=-30.0)},
                                                                      _sem481(), _ALLE17))]}
_rw498 = "\n".join(ROT.righe_watchlist(_o498))
check("v498 sorvegliati (eseguito, v483): la stessa riga della regola in testa alla watchlist, e la prova del nome nella "
      "sua riga di tenuta — il restringimento a favore",
      _rw498.count("CDS (decisione del CEO del 17/10/2026)") == 1 and "con un CDS compensato a ICE: OCCA" in _rw498
      and "senza, e la prova non si applica: SPEC" in _rw498
      and "a favore: tendenza intatta" in _rw498 and "-30,0% rispetto all'indice" in _rw498, _rw498[-1500:])
check("v498 il formato porta la prova del CDS in §5 e §6 e nel registro delle richieste: non piu' «solo informazione»",
      "è una **prova della tenuta**" in _fa496 and "la tenuta ha una prova in più, il **CDS**" in _fa496
      and "come prova della tenuta, in funzione quando lo storico raccolto basta (17/10)" in " ".join(_fa496.split())
      and "È INFORMAZIONE: non è una prova della tenuta" not in _fa496)

# ============================ v499 — NOTIZIE PER TUTTI, DARK POOL, GAMMA DEI DEALER, INDICI ============================
# Il CEO, 17/10/2026 sera: «Controlla anche che tesla e SpaceX siano in watchlist (per esempio nell'analisi non so se mi
# avresti fornito l'ultima trovata di Mask sull'auto volante tra le News). Valuta se puoi inserimento dei movimenti del
# darkpool. Monitora anche Nasdaq e sep ed il relativo pe e altri parametri di analisi che ritieni utili. Rendi tutt'e
# questi nuovi inserimenti strutturali». Lo stato si COSTRUISCE (v425, v429): nessuna rete.
import indici as IX
import math as _m499
import statistics as _st499
import zlib as _zl499
from datetime import timezone as _tz499

# --- le notizie di TUTTI i nomi, coi segnali davanti ---
_nn499 = ROT.nomi_notizie({"BBB": ["perche'"]}, ["AAA", "BBB", "CCC"])
check("v499 notizie: TUTTI i nomi entrano, chi ha un segnale per primo col suo perche', gli altri con la lista vuota",
      list(_nn499) == ["BBB", "AAA", "CCC"] and _nn499["BBB"] == ["perche'"] and _nn499["AAA"] == [] and _nn499["CCC"] == [],
      str(_nn499))
_ora499 = _dt496(2026, 10, 17, 10, 0, tzinfo=_tz499.utc)


def _feed499(tk):
    v = lambda giorni, tit: {"titolo": tit, "quando": _ora499 - _td496(days=giorni)}  # noqa: E731
    return {"VUO": (tk, "ok", []), "FER": (tk, "ok", [v(20, "f1"), v(40, "f2")]), "VIV": (tk, "ok", [v(1, "v1")]),
            "ERR": (tk, "HTTP 429", []), "LIM": (tk, "ok", [v(13, "l1")])}[tk]


_nf499 = ROT.notizie_recenti(["VUO", "FER", "VIV", "ERR", "LIM"], adesso=_ora499, leggi=_feed499)
check("v499 notizie: un feed letto e VUOTO, e uno FERMO (l'ultima voce oltre 14 giorni prima), si dichiarano — sono «la fonte "
      "non serve il nome», non «niente da dire»; un feed NON letto resta un altro esito (v389); 13 giorni non sono fermo",
      _nf499["VUO"].get("vuoto") is True and "fermo_dal" not in _nf499["VUO"]
      and _nf499["FER"].get("fermo_dal") == _ora499 - _td496(days=20) and not _nf499["FER"].get("vuoto")
      and "vuoto" not in _nf499["VIV"] and "fermo_dal" not in _nf499["VIV"]
      and "vuoto" not in _nf499["ERR"] and "fermo_dal" not in _nf499["ERR"] and "fermo_dal" not in _nf499["LIM"], str(_nf499))
_vq499 = lambda ore, tit: {"titolo": tit, "quando": _ora499 - _td496(hours=ore)}  # noqa: E731
_rn499 = "\n".join(ROT.righe_notizie(
    "NOTIZIE ULTIMISSIME — PROVA", {"SEG": ["ingresso possibile"], "NOS": [], "VUO": [], "FER": []},
    {"SEG": {"stato": "ok", "voci": [_vq499(k + 1, f"seg {k}") for k in range(7)], "copre_da": None, "lette": 15},
     "NOS": {"stato": "ok", "voci": [_vq499(k + 1, f"nos {k}") for k in range(5)], "copre_da": None, "lette": 15},
     "VUO": {"stato": "ok", "voci": [], "copre_da": None, "lette": 0, "vuoto": True},
     "FER": {"stato": "ok", "voci": [], "copre_da": None, "lette": 3,
             "fermo_dal": _dt496(2026, 7, 1, 12, 0, tzinfo=_tz499.utc)}}))
check("v499 resa delle notizie: chi ha un segnale fino a 6 voci col perche', chi non ne ha le 3 piu' recenti (le altre CONTATE, "
      "v393); il feed VUOTO e quello FERMO detti con la data, e la ricerca in rete richiesta",
      _rn499.count("[SEG] ") == 6 and _rn499.count("[NOS] ") == 3 and "un'altra voce nelle stesse ore" in _rn499
      and "altre 2 voci nelle stesse ore" in _rn499 and "NOS — nessun segnale: le voci piu' recenti" in _rn499
      and "il feed del simbolo e' VUOTO" in _rn499 and "il feed del simbolo e' FERMO: l'ultima voce e' del 01/07/2026" in _rn499
      and "SEG — ingresso possibile" in _rn499, _rn499)
_rot499 = Path(__file__).with_name("rotazione.py").read_text(encoding="utf-8")
_mainrot499 = _rot499[_rot499.find('if __name__ == "__main__":'):]
check("v499 rotazione: le notizie di TUTTI i sorvegliati (collegamento, v399) — nomi_notizie sull'intera watchlist, coi segnali "
      "davanti, e il blocco porta il nome nuovo",
      'nomi = nomi_notizie(seg, [t["tk"] for t in o.get("watchlist") or []])' in _mainrot499
      and "notizie_recenti([tk for tk in nomi if tk not in altrove])" in _mainrot499
      and "NOTIZIE ULTIMISSIME — TUTTI I SORVEGLIATI" in _mainrot499)

# --- il dark pool (FINRA) e il DIX ---
_dpt499 = ("Date|Symbol|ShortVolume|ShortExemptVolume|TotalVolume|Market\n20261016|NVDA|1000.4|0|2500|B,Q,N\n"
           "20261016|BRK.B|300|0|1000|Q\n20261016|ZZZ|1|0|0|Q\n20261016|OUT|5|0|10|Q\nriga rotta\n")
_ld499 = PZ.leggi_dp(_dpt499, "2026-10-16", ["NVDA", "BRK-B", "ZZZ", "MANCA"])
check("v499 dark pool: dal file FINRA solo i nomi dell'universo, le classi col punto riportate al trattino, un volume totale "
      "nullo fuori; l'universo CHIESTO resta registrato",
      _ld499 == {"data": "2026-10-16", "u": ["BRK-B", "MANCA", "NVDA", "ZZZ"],
                 "v": {"NVDA": [1000, 2500], "BRK-B": [300, 1000]}}, str(_ld499))
_mem499 = {"2026-10-15": {"data": "2026-10-15", "u": ["NVDA"], "v": {}},
           "2026-10-14": {"data": "2026-10-14", "assente": 403},
           "2026-10-13": {"data": "2026-10-13", "u": ["AMD", "NVDA"], "v": {}}}
check("v499 dark pool: si leggono i giorni che mancano e quelli letti per un universo senza un nome di oggi (il nome nuovo si "
      "riempie all'indietro); una borsa chiusa registrata non si richiede, il fine settimana nemmeno",
      PZ.giorni_dp(_d496(2026, 10, 18), _mem499, ["NVDA", "AMD"], giorni=7) == ["2026-10-16", "2026-10-15", "2026-10-12"],
      str(PZ.giorni_dp(_d496(2026, 10, 18), _mem499, ["NVDA", "AMD"], giorni=7)))
_oggi499 = _d496(2026, 10, 16)
_pre499 = {d: {"data": d, "assente": 404} for d in PZ.giorni_dp(_oggi499, {}, ["AAA"])
           if d not in ("2026-10-16", "2026-10-15", "2026-10-01", "2026-10-02")}


def _leggi_dp499(url):
    d = url[-12:-4]
    if d in ("20261016", "20261001"):
        raise _ue496.HTTPError(url, 403, "x", None, None)
    if d == "20261002":
        raise _ue496.URLError("rete")
    return ("Date|Symbol|ShortVolume|ShortExemptVolume|TotalVolume|Market\n" + d + "|AAA|10|0|40|Q\n").encode()


_ag499 = PZ.aggiorna_dp(_oggi499, _pre499, ["AAA"], leggi=_leggi_dp499)
check("v499 dark pool: un 403 vecchio e' una borsa chiusa e si registra, uno di oggi un file non ancora pubblicato, un errore "
      "di rete una lettura NON riuscita (v389); i file letti entrano in memoria",
      _ag499 == {"nuove": 1, "assenti": 1, "non_lette": ["2026-10-02"], "non_ancora_pubblicate": ["2026-10-16"]}
      and _pre499["2026-10-15"]["v"] == {"AAA": [10, 40]} and _pre499["2026-10-01"] == {"data": "2026-10-01", "assente": 403}
      and "2026-10-16" not in _pre499, str(_ag499))
_ms499 = {}
for _i499 in range(25):
    _g499 = (_d496(2026, 9, 1) + _td496(days=_i499)).isoformat()
    _ms499[_g499] = {"data": _g499, "u": ["AAA"], "v": {"AAA": ([90, 100] if _i499 % 2 == 0 else [100, 1000])}}
_sd499 = PZ.stato_dp(_ms499, "AAA")
_u10_499 = [_ms499[d]["v"]["AAA"] for d in sorted(_ms499)][-10:]
_pond499 = sum(c for c, t in _u10_499) / sum(t for c, t in _u10_499) * 100
_semp499 = sum(c / t * 100 for c, t in _u10_499) / 10
check("v499 dark pool: la media di 10 sedute e' PONDERATA sui volumi (un giorno sottile non pesa come uno pieno: il caso "
      "costruito separa le due medie di oltre 30 punti), l'ultima seduta e' il suo rapporto, il percentile solo da 20 sedute",
      abs(_sd499["media"] - _pond499) < 1e-9 and abs(_pond499 - _semp499) > 30 and _sd499["dpi"] == 90.0 and _sd499["n"] == 25
      and _sd499.get("rango") is not None and PZ.stato_dp(_ms499, "AAA", minimo=30).get("rango") is None
      and PZ.stato_dp(_ms499, "NONC") is None, str(_sd499))
_dix499 = PZ.leggi_dix("date,price,dix,gex\n2026-10-15,6000,0.45,1000000000\n2026-10-16,6010,0.47,-500000000\nrotta,,,\n")
_sx499 = PZ.stato_dix(_dix499)
check("v499 DIX: in percentuale, la GEX della fonte col suo segno, le sedute negative contate; una riga rotta fuori",
      [r["dix"] for r in _dix499] == [45.0, 47.0] and _sx499["gex"] == -500000000.0 and _sx499["gex_negativi"] == 1
      and _sx499["data"] == "2026-10-16" and _sx499["n"] == 2, str(_sx499))
_rd499 = "\n".join(PZ.righe_dp({"AAA": _sd499, "BBB": None, "CCC": PZ.stato_dp(_ms499, "AAA", minimo=30)},
                               {"nuove": 0, "assenti": 0, "non_lette": ["2026-10-02"], "non_ancora_pubblicate": []},
                               None, "HTTP 503"))
check("v499 resa del dark pool: la convenzione dichiarata (la lettura come acquisto e' il modello di SqueezeMetrics), le sedute "
      "non lette dette, un nome senza memoria NON e' «nessuno scambio», un percentile senza storia n.d., il DIX non letto detto",
      "convenzione, non misura" in _rd499 and "1 seduta NON letta per errore di rete: 02/10" in _rd499
      and "BBB: nessuna seduta nella memoria — non vuol dire 'nessuno scambio fuori borsa'" in _rd499
      and "percentile n.d." in _rd499 and "DIX dell'S&P 500: NON letto (HTTP 503)" in _rd499, _rd499)
_rdx499 = "\n".join(PZ.righe_dp({}, {"nuove": 0, "assenti": 0, "non_lette": [], "non_ancora_pubblicate": []}, _sx499))
check("v499 resa del DIX con la storia corta: il percentile della media si dichiara n.d., non «None°»",
      "None" not in _rdx499 and "percentile n.d.: servono 10 sedute per una media" in _rdx499, _rdx499)
# ⚠ la riga della GEX di SqueezeMetrics rimandava alla stima sulle catene «qui sotto»: la v499 ha messo la gamma PRIMA del
#   dark pool, e il rimando e' diventato falso. Un rimando di POSIZIONE invecchia quando cambia l'ordine dei blocchi (C10):
#   si rimanda per NOME, e i due segni si dichiarano possibilmente diversi
_rgx499 = [r for r in _rdx499.splitlines() if "GEX dell'S&P 500" in r]
check("v499 la GEX di SqueezeMetrics rimanda al blocco della gamma per NOME, non per posizione, e dichiara che le due stime "
      "possono avere segni diversi",
      len(_rgx499) == 1 and "GAMMA DEI DEALER" in _rgx499[0] and "qui sotto" not in _rgx499[0] and "qui sopra" not in _rgx499[0]
      and "i due segni possono differire" in _rgx499[0], str(_rgx499))

# --- la gamma dei dealer ---
def _esp499(S, K, T, iv, oi, segno):
    """Il conto di Black-Scholes fatto a parte (tasso zero, senza dividendi): dollari per 1% di movimento."""
    d1 = (_m499.log(S / K) + 0.5 * iv * iv * T) / (iv * _m499.sqrt(T))
    g = _m499.exp(-0.5 * d1 * d1) / (_m499.sqrt(2 * _m499.pi) * S * iv * _m499.sqrt(T))
    return segno * g * oi * 100 * S * S * 0.01


_adesso499 = _dt496(2026, 10, 16, 12, 0, tzinfo=PZ.NEW_YORK)
_T499 = PZ.anni_alla_scadenza("2026-11-20", _adesso499)
_c499 = lambda tipo, k, oi, iv=0.30, scad="2026-11-20": {"scad": scad, "tipo": tipo, "strike": k, "oi": oi, "iv": iv}  # noqa: E731
_g1_499 = PZ.gamma_dealer([_c499("C", 110, 100)], 100.0, _adesso499)
_gp499 = PZ.gamma_dealer([_c499("P", 90, 100)], 100.0, _adesso499)
check("v499 gamma: la convenzione dei dealer LUNGHI le call e CORTI le put — una call sola da' gamma netta POSITIVA uguale al "
      "conto di Black-Scholes fatto a parte, una put sola NEGATIVA; i muri sono i loro strike, nessun cambio di regime",
      _g1_499 and _g1_499["netta"] > 0 and abs(_g1_499["netta"] - _esp499(100.0, 110, _T499, 0.30, 100, 1)) < 1e-6 * _g1_499["netta"]
      and _g1_499["call_wall"] == 110 and _g1_499["put_wall"] is None and _g1_499["flip"] is None
      and _gp499["netta"] < 0 and _gp499["put_wall"] == 90 and _gp499["call_wall"] is None, f"{_g1_499} · {_gp499}")
_cp499 = [_c499("P", 90, 100), _c499("C", 110, 100)]
_g2_499 = PZ.gamma_dealer(_cp499, 100.0, _adesso499)
_f2_499 = _g2_499["flip"]
_sotto499 = PZ.gamma_dealer(_cp499, _f2_499 * 0.99, _adesso499)["netta"] if _f2_499 else None
_sopra499 = PZ.gamma_dealer(_cp499, _f2_499 * 1.01, _adesso499)["netta"] if _f2_499 else None
check("v499 gamma: put sotto e call sopra — il cambio di regime sta FRA i due strike, la gamma netta e' negativa appena sotto e "
      "positiva appena sopra (la definizione, non un numero atteso: v326)",
      _f2_499 is not None and 90 < _f2_499 < 110 and _sotto499 < 0 < _sopra499, f"{_f2_499} · {_sotto499} · {_sopra499}")
_cw499 = [_c499("C", 110, 100), _c499("C", 112, 70, scad="2026-11-20"), _c499("C", 112, 70, scad="2026-11-27")]
_righe499 = {(c["strike"], c["scad"]): abs(_esp499(100.0, c["strike"], PZ.anni_alla_scadenza(c["scad"], _adesso499), c["iv"],
                                                    c["oi"], 1)) for c in _cw499}
_per_riga499 = max(_righe499, key=_righe499.get)[0]
_per_strike499 = {}
for (_k499, _s499), _v499 in _righe499.items():
    _per_strike499[_k499] = _per_strike499.get(_k499, 0) + _v499
_somma499 = max(_per_strike499, key=_per_strike499.get)
check("v499 gamma: la call wall SOMMA tutte le scadenze dello stesso strike (il caso costruito discrimina: per riga vincerebbe "
      "un altro strike)", _per_riga499 != _somma499
      and PZ.gamma_dealer(_cw499, 100.0, _adesso499)["call_wall"] == _somma499, f"{_per_riga499} {_somma499}")
_g4_499 = PZ.gamma_dealer([_c499("C", 110, 100), _c499("C", 105, 0), _c499("P", 95, 50, iv=0), _c499("P", 95, 50, iv=None),
                           _c499("C", 100, 50, scad="2026-10-09")], 100.0, _adesso499)
check("v499 gamma: fuori i contratti senza open interest, senza volatilita' implicita, gia' scaduti; senza contratti utili o "
      "senza prezzo nessuna gamma (None, non una gamma nulla)",
      _g4_499["contratti"] == 1 and PZ.gamma_dealer([_c499("C", 110, 0)], 100.0, _adesso499) is None
      and PZ.gamma_dealer([_c499("C", 110, 100)], None, _adesso499) is None, str(_g4_499))
check("v499 gamma: il tempo alla scadenza arriva alle 16:00 di New York del giorno di scadenza; dopo e' zero",
      abs(PZ.anni_alla_scadenza("2026-11-20", _dt496(2026, 11, 20, 15, 0, tzinfo=PZ.NEW_YORK)) * 365.25 * 24 - 1) < 1e-9
      and PZ.anni_alla_scadenza("2026-11-20", _dt496(2026, 11, 20, 16, 30, tzinfo=PZ.NEW_YORK)) == 0.0)
check("v499 gamma: dollari per 1% nella scala giusta — mai «0 mln $» accanto a un regime (la prima stesura, su RGTI)",
      PZ._miliardi(2.3e9) == "+2,30 mld $" and PZ._miliardi(-4.2e6) == "-4,2 mln $" and PZ._miliardi(94e6) == "+94 mln $"
      and PZ._miliardi(-54321) == "-54 mila $" and PZ._miliardi(-987) == "-987 $" and PZ._miliardi(None) == "n.d.")
_rg499 = "\n".join(PZ.righe_gex({"AAA": None, "BBB": {**_g1_499, "netta": 0.0}, "CCC": _g2_499}, {"AAA": "HTTP 403"}))
check("v499 resa della gamma: la convenzione dichiarata, il NON letto con l'errore, un regime nullo detto NULLA, l'assenza del "
      "cambio di regime detta col suo intervallo",
      "convenzione, non misura" in _rg499 and "AAA: gamma n.d. — HTTP 403" in _rg499 and "(NULLA)" in _rg499
      and "nessun cambio di regime entro ±20%" in _rg499 and "cambio di regime " in _rg499.split("CCC")[1], _rg499)
_mp499 = _corpo_di(Path(__file__).with_name("posizionamento.py").read_text(encoding="utf-8"), "main")
check("v499 collegamento del posizionamento: la gamma su ogni catena letta al prezzo del riepilogo, il dark pool di posizioni, "
      "sorvegliati e ETF degli indici, la memoria scritta solo senza --no-memoria, i due blocchi nella resa",
      'gex[tk] = gamma_dealer(contratti(j, tk), (rie[tk] or {}).get("spot"), adesso)' in _mp499
      and 'universo_dp = list(dict.fromkeys(sorted(qta) + [s["tk"] for s in sorv] + list(INDICI_DP)))' in _mp499
      and "if not a.no_memoria:\n        scrivi_memoria_pc(memoria)\n        scrivi_memoria_pc(memoria_dp, CACHE_DP)" in _mp499
      and "L += righe_gex(gex, errori_cat)" in _mp499 and "L += righe_dp(stati_dp, agg_dp, dix, err_dix)" in _mp499)

# --- gli indici: il testo di un PDF con la sola libreria standard ---
def _pdf499(*contenuti):
    out = b"%PDF-1.7\n"
    for n, c in enumerate(contenuti, 1):
        z = _zl499.compress(c)
        out += f"{n} 0 obj\n<< /Length {len(z)} /Filter /FlateDecode >>\nstream\n".encode() + z + b"\nendstream\nendobj\n"
    return out + b"9 0 obj\n<< /Length 4 >>\nstream\nJUNK\nendstream\nendobj\n%%EOF"


_tp499 = IX.testo_pdf(_pdf499(
    b"BT /F1 9 Tf 1 0 0 1 72 700 Tm [(For Q3 2026, the blended \\(year-over-year\\) earnings growth rate for the S&P 500 "
    b"is 2)] TJ ET\nBT /F1 9 Tf 1 0 0 1 400 700 Tm [(9.0%.)] TJ ET\n"
    b"BT /F1 9 Tf 1 0 0 1 72 688 Tm (seconda riga \\050ok\\051 \\\\ fine) Tj ET\n"))
check("v499 PDF: i blocchi sulla STESSA riga di base si uniscono senza spazio — «2» e «9.0%» tornano «29.0%», con uno spazio "
      "sarebbero due numeri —, un cambio di riga e' un a capo, le sequenze di escape (anche ottali) si leggono, un flusso non "
      "compresso si salta", "for the S&P 500 is 29.0%." in _tp499 and "\nseconda riga (ok) \\ fine" in _tp499
      and "JUNK" not in _tp499, repr(_tp499))
_fs_a499 = IX.leggi_factset(
    "EARNINGS INSIGHT October 16, 2026 Key Metrics Earnings Scorecard: For Q3 2026 (with 9% of S&P 500 companies reporting "
    "actual results), 84% of S&P 500 companies have reported a positive EPS surprise and 67% of S&P 500 companies has reported "
    "a positive revenue surprise. Earnings Growth: For Q3 2026, the blended (year-over-year) earnings growth rate for the\n"
    "S&P 500 is 29.0%. Valuation: The forward 12-month P/E ratio for the S&P 500 is 19.0. This P/E ratio is below the 5-year "
    "average (19.8) but equal to the 10-year average (19.1). Of these companies, 84% have reported actual EPS above estimates, "
    "which is above the 5-year average of 78% and above the 10-year average of 77%. In aggregate, companies are reporting "
    "earnings that are 2.6% below estimates, which is below the 5-year average of 7.5% and below the 10-year average of 8.0%. "
    "The forward 12-month P/E ratio is 19.0 (based on Wednesdays closing price and forward EPS)")
check("v499 FactSet in stagione: ogni misura dalla SUA frase — P/E con le medie della stessa FactSet («and» e «but»), la "
      "pagella in percentuale, la crescita «blended», chi batte le attese con le medie, la sorpresa SOTTO le attese col segno "
      "meno, il giorno del prezzo; una frase che va a capo si legge lo stesso",
      # .get e non []: una frase che il parser perde deve far FALLIRE questo controllo col suo nome, non fermare la suite
      #   con un KeyError (v407, v471) — l'iniezione che toglie «but» dalla regola del P/E lo ha mostrato
      _fs_a499.get("data") == "2026-10-16" and _fs_a499.get("pe") == {"valore": 19.0, "media5": 19.8, "media10": 19.1}
      and _fs_a499.get("giorno_prezzo") == "mercoledi'"
      and _fs_a499.get("pagella") == {"trimestre": "Q3 2026", "riportato": 9, "in_percentuale": True, "utile_sopra": 84,
                                      "ricavi_sopra": 67}
      and _fs_a499.get("crescita") == {"trimestre": "Q3 2026", "tipo": "blended", "valore": 29.0}
      and _fs_a499.get("battono") == {"valore": 84, "media5": 78, "media10": 77}
      and _fs_a499.get("sorpresa") == {"valore": -2.6, "media5": 7.5, "media10": 8.0} and _fs_a499.get("mancano") == [],
      str(_fs_a499))
_fs_b499 = IX.leggi_factset(
    "EARNINGS INSIGHT October 2, 2026 For Q3 2026 (with 19 S&P 500 companies reporting actual results), 16 S&P 500 companies "
    "have reported a positive EPS surprise and 14 S&P 500 companies has reported a positive revenue surprise. For Q3 2026, the "
    "estimated (year-over-year) earnings decline for the S&P 500 is -2.1%.")
check("v499 FactSet a inizio stagione: i CONTEGGI al posto delle percentuali, la crescita solo «estimated» (anche un calo), e "
      "la frase del P/E che manca DICHIARATA fra le mancanti — mai un numero indovinato (v396)",
      (_fs_b499.get("pagella") or {}).get("in_percentuale") is False and (_fs_b499.get("pagella") or {}).get("riportato") == 19
      and _fs_b499.get("crescita") == {"trimestre": "Q3 2026", "tipo": "estimated", "valore": -2.1}
      and "pe" not in _fs_b499 and "battono" not in _fs_b499 and _fs_b499.get("mancano") == ["P/E prospettico"], str(_fs_b499))
_url499 = []


def _fs_leggi499(url):
    d = url[-10:-4]
    _url499.append(d)
    if d == "101626":
        return b"%PDF-1.7 a"
    if d == "101426":
        raise _ue496.URLError("rete")
    if d == "101326":
        return b"<html>non e' un pdf"
    if d == "100926":
        return b"%PDF-1.7 b"
    raise _ue496.HTTPError(url, 404, "x", None, None)


_tr499, _er499 = IX.cerca_factset(_d496(2026, 10, 18), _fs_leggi499)
check("v499 FactSet: i due rapporti piu' recenti dai giorni feriali all'indietro (mai il fine settimana), l'indirizzo con la "
      "data MMGGAA, un 404 e' «quel giorno non c'e'», un errore di rete o una risposta che non e' un PDF si CONTANO (v389); "
      "trovati i due ci si ferma",
      [d for d, _ in _tr499] == ["2026-10-16", "2026-10-09"] and "101826" not in _url499 and "101726" not in _url499
      and any("14/10" in e for e in _er499) and any("13/10" in e and "PDF" in e for e in _er499)
      and not any("15/10" in e for e in _er499) and "100826" not in _url499, f"{_url499} {_er499}")

# --- multpl: la storia della STESSA serie, con le mediane ---
_mesi499 = []
_g499 = _d496(2001, 10, 1)
while _g499 <= _d496(2026, 10, 1):
    _mesi499.append(_g499)
    _g499 = _d496(_g499.year + (_g499.month // 12), _g499.month % 12 + 1, 1)
_val499 = {g: (120.0 if g == _d496(2009, 5, 1) else 20.0 + (i % 7) * 0.1) for i, g in enumerate(_mesi499)}
_lab499 = lambda g: f"{g.strftime('%b')} {g.day}, {g.year}"  # noqa: E731
_html499 = "".join(f"<tr><td>{_lab499(g)}</td><td>" + ("<abbr title='Estimate'>†</abbr>\n" if g >= _d496(2026, 7, 1) else "")
                   + f"{_val499[g]}</td></tr>" for g in reversed(_mesi499))
_html499 = (f"<tr><td>{_lab499(_d496(2026, 10, 16))}</td><td><abbr>†</abbr>\n26.12</td></tr>" + _html499
            + "<tr><td>non una data</td><td>1</td></tr>")
_lm499 = IX.leggi_multpl(_html499)
_sm499 = IX.stato_mensile(_lm499)
_v20_499 = [_val499[g] for g in _mesi499[-240:]]
check("v499 multpl: le MEDIANE della stessa serie mensile (un mese a 120 nel 2009 sposta la media di oltre mezzo punto e la "
      "mediana no), la riga del giorno fuori dalla serie, i mesi stimati dalla fonte (†) contati, percentili e massimo",
      len(_lm499) == len(_mesi499) + 1 and _sm499["data"] == "2026-10-16" and _sm499["valore"] == 26.12 and _sm499["stima"]
      and abs(_sm499["medie"][20]["valore"] - _st499.median(_v20_499)) < 1e-12
      and abs(_st499.mean(_v20_499) - _st499.median(_v20_499)) > 0.3
      and abs(_sm499["medie"][5]["valore"] - _st499.median([_val499[g] for g in _mesi499[-60:]])) < 1e-12
      and _sm499["medie"][5]["stime"] == 4 and _sm499["medie"][20]["dal"] == _mesi499[-240].isoformat()
      and _sm499["rango20"] == PZ._rango(ROT.percentile_midrank(26.12, _v20_499))
      and _sm499["rango_tutto"] == PZ._rango(ROT.percentile_midrank(26.12, list(_val499.values())))
      and _sm499["massimo"] == {"data": "2009-05-01", "valore": 120.0} and IX.stato_mensile([]) is None, str(_sm499)[:600])

# --- WSJ e la storia raccolta del Nasdaq-100 ---
_wt499 = ('{"tradeDate":"2026-10-15T00:00:00","instruments":[{"instrumentId":"1","name":"Russell 2000 Index",'
          '"priceEarningsRatio":"34.62"}]} {"tradeDate":"2026-10-16T00:00:00","instruments":[{"instrumentId":"343343",'
          '"name":"NASDAQ 100 Index","priceEarningsRatio":"30.27","priceEarningsRatioEstimate":"21.45",'
          '"priceEarningsRatio52WeekAgo":"--","ticker":"RIXF"}]}')
_lw499 = IX.leggi_wsj(_wt499)
check("v499 WSJ: il record dell'indice e la seduta del SUO blocco (l'ultima dichiarata prima del record), un campo non numerico "
      "e' un buco (v205), un indice che non c'e' e' None",
      _lw499 == {"data": "2026-10-16", "pe": 30.27, "fwd": 21.45, "pe_52s": None} and IX.leggi_wsj("<html></html>") is None,
      str(_lw499))
_mw499 = {}
_c1_499 = IX.aggiungi_memoria(_mw499, _lw499)
_c2_499 = IX.aggiungi_memoria(_mw499, {**_lw499, "fwd": 99.0})
_c3_499 = IX.aggiungi_memoria(_mw499, {**_lw499, "data": None})
check("v499 memoria degli indici: una riga per SEDUTA del WSJ e mai riscritta (la prima lettura resta), niente senza la seduta "
      "dichiarata — una data indovinata sarebbe una storia falsa (v396)",
      _c1_499 and not _c2_499 and not _c3_499 and _mw499 == {"2026-10-16": {"data": "2026-10-16", "ndx_pe": 30.27,
                                                                          "ndx_fwd": 21.45}}, str(_mw499))
_m3_499 = {f"2026-10-{k:02d}": {"data": f"2026-10-{k:02d}", "ndx_fwd": 20.0 + k} for k in (14, 15, 16)}
_s3_499 = IX.storia_raccolta(_m3_499)
_mlunga499 = {f"r{k:04d}": {"data": f"r{k:04d}", "ndx_fwd": float(k)} for k in range(IX.MIN_STORIA)}
check("v499 storia raccolta: quante sedute, da quando, la precedente; il percentile solo da un anno di sedute",
      _s3_499["n"] == 3 and _s3_499["dal"] == "2026-10-14" and _s3_499["prec"] == ("2026-10-15", 35.0)
      and "rango" not in _s3_499 and IX.storia_raccolta(_mlunga499).get("rango") is not None
      and IX.storia_raccolta({}) == {"n": 0}, str(_s3_499))

# --- volatilita', concentrazione, ampiezza, tassi, premio ---
_v499 = IX.leggi_vol("DATE,OPEN,HIGH,LOW,CLOSE\n10/14/2026,1,1,1,16.0\n10/15/2026,1,1,1,16.46\n10/16/2026,1,1,1,19.99\n"
                     "bad,1,1,1,x\n")
_sv499 = IX.stato_vol(_v499)
_ts499 = IX.struttura_termine(_v499, IX.leggi_vol("DATE,OPEN,HIGH,LOW,CLOSE\n10/14/2026,1,1,1,20.0\n10/16/2026,1,1,1,20.5\n"))
check("v499 volatilita': lo storico CBOE in ordine di data, la variazione sulla seduta prima, il percentile; la struttura a "
      "termine sulle STESSE date (il 15/10 manca al VIX3M e non entra: v207)",
      _v499 == [("2026-10-14", 16.0), ("2026-10-15", 16.46), ("2026-10-16", 19.99)]
      and abs(_sv499["var"] - (19.99 / 16.46 - 1) * 100) < 1e-9 and _sv499["rango"] == 83
      and _ts499["data"] == "2026-10-16" and abs(_ts499["rapporto"] - 19.99 / 20.5) < 1e-12 and _ts499["n"] == 2
      and IX.struttura_termine(_v499, []) is None, str(_ts499))
_ct499 = ('<div>Top 10 Percentage <div class="mt-0.5 text-lg">38.55%</div></div> lastUpdated:"Oct 15, 2026",'
          + ",".join(f'{{no:{i},s:"${tk}",n:"Nome {i}",holdingWeight:{w},holdingShares:1}}' for i, (tk, w) in
                     enumerate([("NVDA", 7.86), ("BRK.B", 1.5)] + [(f"T{k}", 1.0) for k in range(3, 12)], 1)))
_cp499b = IX.leggi_composizione(_ct499)
check("v499 concentrazione: la quota dei primi dieci come la pubblica la pagina, la data dei dati dell'emittente, i primi dieci "
      "nomi (l'undicesimo fuori) con le classi riportate al trattino; una pagina senza dati e' None",
      _cp499b["top10"] == 38.55 and _cp499b["data"] == "2026-10-15" and len(_cp499b["primi"]) == 10
      and _cp499b["primi"][1]["tk"] == "BRK-B" and IX.leggi_composizione("<html></html>") is None, str(_cp499b))
_ba499 = [{"t": f"2026-09-{k:02d}", "c": 100 + k} for k in range(1, 31)]
_bb499 = [{"t": f"2026-09-{k:02d}", "c": 200 + 2 * k} for k in range(1, 31) if k != 29]
_vc499 = IX.variazione_comune(_ba499, _bb499, 21)
check("v499 ampiezza: le due variazioni sulle STESSE sedute, per data (v207) — una seduta che manca a un ETF non sposta la "
      "base dell'altro; storia comune troppo corta → None",
      _vc499 is not None and _vc499["da"] == "2026-09-08" and _vc499["a"] == "2026-09-30"
      and abs(_vc499["uguale"] - (130 / 108 - 1) * 100) < 1e-9 and abs(_vc499["cap"] - (260 / 216 - 1) * 100) < 1e-9
      and IX.variazione_comune(_ba499[:10], _bb499[:10], 21) is None, str(_vc499))
_by499 = [{"t": "2025-12-30", "c": 90}, {"t": "2025-12-31", "c": 100}, {"t": "2026-01-02", "c": 101}, {"t": "2026-10-16", "c": 110}]
check("v499 da inizio anno: dalla chiusura dell'ultima seduta dell'anno prima; senza quella seduta None",
      abs(IX.da_inizio_anno(_by499) - 10.0) < 1e-9 and IX.da_inizio_anno(_by499[2:]) is None)
_tq499 = {"macro": {"tassi": {"scadenze": [{"key": "a2", "value": 4.0, "observation_date": "2026-10-15"},
                                           {"key": "a10", "value": 5.1, "observation_date": "2026-10-15"}]},
                    "indicators": [{"key": "altro", "label": "Tasso reale 10A (TIPS)", "value": "9.99%", "date": "x"},
                                   {"key": "real10", "label": "un altro nome", "value": "2.78%", "date": "2026-10-15"}]}}
check("v499 tassi: dalla pipeline per CHIAVE, non per il nome che si legge (v196), con le loro date; il testo «2.78%» si legge",
      IX.tassi_pipeline(_tq499) == {"nominale": 5.1, "data_nominale": "2026-10-15", "reale": 2.78, "data_reale": "2026-10-15"}
      and IX.tassi_pipeline({}) == {"nominale": None, "data_nominale": None, "reale": None, "data_reale": None})
check("v499 premio sul Tesoro: 100 / P/E prospettico meno i due rendimenti a 10 anni; senza P/E nessun premio",
      IX.premio(20.0, {"nominale": 4.5, "reale": 2.0}) == {"rendimento": 5.0, "nominale": 0.5, "reale": 3.0}
      and IX.premio(None, {}) is None and IX.premio(20.0, {"nominale": None, "reale": 2.0})["nominale"] is None)

# --- la resa: ogni multiplo con la storia della SUA fonte, e i tre esiti ---
_fs2_499 = {"rapporti": [_fs_a499, {**_fs_b499, "data": "2026-10-09", "pe": {"valore": 19.1, "media5": 19.8, "media10": 19.1}}],
            "errori": []}
_rv499 = IX.righe_valutazione(_fs2_499, {"pe": _sm499, "cape": _sm499}, _lw499, _m3_499,
                              {"nominale": 5.1, "data_nominale": "2026-10-15", "reale": 2.78, "data_reale": "2026-10-15"}, {})
_ndx499 = next(r for r in _rv499 if "Nasdaq-100" in r)
check("v499 valutazione: il prospettico contro le medie della STESSA FactSet, gli ultimi 12 mesi contro le mediane della stessa "
      "serie di multpl coi mesi stimati, il Nasdaq-100 SENZA nessuna media (la sua storia e' solo quella raccolta), il premio "
      "dichiarato convenzione",
      any("19,0× · media 5 anni 19,8× · media 10 anni 19,1× — medie della stessa FactSet" in r for r in _rv499)
      and any("mediane della stessa serie mensile: 5 anni" in r and "sono stime della fonte, †" in r for r in _rv499)
      and "media" not in _ndx499.replace("memoria", "") and "52 settimane prima" in _ndx499
      and "storia raccolta: 3 sedute dal 14/10/2026" in _ndx499
      and any("premio sul Tesoro (CONVENZIONE" in r and "= +0,16 punti" in r for r in _rv499), "\n".join(_rv499))
_rvn499 = "\n".join(IX.righe_valutazione({"rapporti": [], "errori": ["14/10 URLError"]}, {"pe": None, "cape": None}, None, {}, {},
                                         {"wsj": "HTTP 403", "multpl_pe": "URLError"}))
_rvf499 = "\n".join(IX.righe_valutazione({"rapporti": [_fs_b499], "errori": []}, {}, None, {}, {}, {}))
check("v499 valutazione, i tre esiti (v389): FactSet NON letto con gli errori, la frase del P/E NON trovata, multpl e WSJ NON "
      "letti — mai «nessun valore» — e senza P/E prospettico nessun premio",
      "rapporto FactSet NON letto nelle ultime tre settimane (14/10 URLError)" in _rvn499
      and "multpl NON letto (URLError)" in _rvn499 and "WSJ NON letto (HTTP 403)" in _rvn499
      and "premio sul Tesoro: n.d." in _rvn499 and "la frase del P/E NON trovata nel rapporto FactSet del 02/10/2026" in _rvf499,
      _rvn499 + "\n" + _rvf499)
_rs499 = "\n".join(IX.righe_stagione(_fs2_499))
_rsb499 = "\n".join(IX.righe_stagione({"rapporti": [_fs_b499]}))
check("v499 stagione: in percentuale con le medie di FactSet e la sorpresa col segno, la crescita «blended» detta per quello che "
      "e' e il rapporto della settimana prima accanto; a inizio stagione i conteggi, e le frasi mancanti dichiarate",
      "hanno riportato il 9% delle societa' · utile sopra le attese: 84% (media 5 anni 78%, 10 anni 77%)" in _rs499
      and "sorpresa aggregata sugli utili -2,6%" in _rs499 and "«blended»: effettivi di chi ha riportato" in _rs499
      and "nel rapporto del 09/10/2026: -2,1% («estimated»), P/E prospettico 19,1×" in _rs499
      and "hanno riportato 19 societa'" in _rsb499 and "utile sopra le attese 16 su 19" in _rsb499
      and "frasi non trovate nel rapporto: P/E prospettico" in _rsb499, _rs499 + "\n" + _rsb499)
_rvv499 = "\n".join(IX.righe_volatilita({"VIX": _sv499, "VXN": None, "VIX3M": _sv499}, _ts499, {"vol_VXN": "HTTP 403"}))
_rc499 = "\n".join(IX.righe_concentrazione({"SPY": _cp499b, "QQQ": None}, ["NVDA", "MU"], {"comp_QQQ": "URLError"}))
_ra499 = "\n".join(IX.righe_ampiezza({}))
_rt499 = "\n".join(IX.righe_tendenza({"SPY": {"tk": "SPY", "errore": "nessuna barra"}, "QQQ": None}))
check("v499 resa: un indice di volatilita' non letto detto con l'errore, la struttura a termine col suo percentile; i titoli "
      "del libro fra i primi dieci nominati; ampiezza e tendenza senza dati dette n.d. e NON lette",
      "VXN: NON letto (HTTP 403)" in _rvv499 and "struttura a termine VIX / VIX3M: 0,98" in _rvv499
      and "nel libro: NVDA" in _rc499 and "Nasdaq-100 (QQQ): composizione NON letta (URLError)" in _rc499
      and _ra499.count("n.d. (storia comune piu' corta)") == 4 and _rt499.count("prezzi NON letti") == 2,
      "\n".join([_rvv499, _rc499, _ra499, _rt499]))
_sn499 = "\n".join(IX.sintesi({"factset": _fs2_499, "multpl": {"pe": _sm499, "cape": _sm499}, "wsj": _lw499, "memoria": _m3_499,
                               "tassi": {}, "vol": {"VIX": _sv499}, "termine": _ts499, "composizione": {"SPY": _cp499b},
                               "libro": ["NVDA"], "barre": {}, "schede": {}, "errori": {}}))
check("v499 sintesi: i sei blocchi in fila — valutazione, stagione, volatilita', concentrazione, ampiezza, tendenza — e la "
      "dichiarazione che e' INFORMAZIONE, non una prova",
      all(x in _sn499 for x in ("VALUTAZIONE —", "STAGIONE DELLE TRIMESTRALI", "VOLATILITA' IMPLICITA", "CONCENTRAZIONE —",
                                "AMPIEZZA —", "TENDENZA —"))
      and "INFORMAZIONE: nessuna di queste misure e' una prova della tenuta" in _sn499, _sn499[:600])

# --- la tendenza di SPY e QQQ con le regole dei titoli (la quota si toglie: nessuna rete) ---
_oq499 = IX.brief.quota
IX.brief.quota = lambda tk: (_ for _ in ()).throw(OSError("niente rete nei gate"))
try:
    _bt499, _g499 = [], _d496(2023, 1, 2)
    for _i499 in range(800):
        while _g499.weekday() >= 5:
            _g499 += _td496(days=1)
        _c499v = 100 + 10 * _m499.sin(_i499 / 20) + _i499 * 0.05
        _bt499.append({"t": _g499.isoformat(), "o": _c499v, "h": _c499v + 1, "l": _c499v - 1, "c": _c499v, "v": 1e6 + _i499})
        _g499 += _td496(days=1)
    _si499 = IX.scheda_indice("SPY", _bt499[-252:], _bt499, _dt496(2026, 10, 17, 12, 0, tzinfo=PZ.NEW_YORK))
    _si0_499 = IX.scheda_indice("SPY", _bt499[-252:], None, _dt496(2026, 10, 17, 12, 0, tzinfo=PZ.NEW_YORK))
finally:
    IX.brief.quota = _oq499
check("v499 tendenza: le stesse funzioni dei titoli (prezzo dalla barra se la quota non c'e', variazioni, medie in ATR, RSI, "
      "volumi, lettura a 5 anni e struttura dalle barre lunghe); senza barre lunghe le due letture sono None, non inventate",
      _si499["px"] == _bt499[-1]["c"] and abs(_si499["s21"] - ROT.variazione(_bt499[-252:], 21)) < 1e-12
      and _si499.get("d50_atr") is not None and _si499.get("rsi") is not None and _si499.get("vol_pct_20") is not None
      and _si499["cinque_anni"] is not None and _si499["struttura"] is not None
      and _si0_499["cinque_anni"] is None and _si0_499["struttura"] is None, str({k: _si499.get(k) for k in ("px", "s21", "anno")}))

# --- i collegamenti: lo strumento nuovo, le memorie, il formato, il censimento ---
_ixsrc499 = Path(__file__).with_name("indici.py").read_text(encoding="utf-8")
_ixmain499, _ixcalc499 = _corpo_di(_ixsrc499, "main"), _corpo_di(_ixsrc499, "calcola")
check("v499 collegamento degli indici (v399): ogni fonte entra in calcola — FactSet, multpl, WSJ, CBOE, composizione, barre di "
      "oggi e a 5 anni, i tassi della pipeline, la memoria — e la memoria si scrive solo senza --no-memoria",
      all(x in _ixcalc499 for x in ("stato_factset, oggi", "URL_MULTPL.items()", "_testo, URL_WSJ", "URL_VOL.format(s=s)",
                                     "URL_COMPOSIZIONE.format(tk=tk.lower())", "brief.barre, tk", "rotazione.barre_lunghe, tk",
                                     # v511 — RIAGGANCIATO: i tassi entrano dalla lettura del giro (la fonte, con la
                                     #   pipeline come ripiego dentro tassi_del_giro), non piu' dalla sola pipeline
                                     "fonti_dirette.del_giro(d)", 'tassi_del_giro(giro["scelta"], d)',
                                     "aggiungi_memoria(mem, wsj)"))
      and 'if not a.no_memoria and o["memoria_cambiata"]:\n        scrivi_memoria(mem)' in _ixmain499)
_cm499 = {f: [a for _, a in AN.comandi(f)] for f in ("pre-market", "seduta", "after-hours", "chiuso")}
check("v499 il comando unico esegue indici.py in ogni fase, lo dichiara fra gli strumenti, e conta fra le memorie da committare "
      "il dark pool e la storia degli indici",
      all(["indici.py"] in v for v in _cm499.values()) and "indici.py" in AN.STRUMENTI
      and {"dark_pool.jsonl", "indici.jsonl"} <= {p.name for p in AN.MEMORIE} and AN.MEMORIE[0].name == "cboe_putcall.jsonl")
_fa499 = (Path(__file__).resolve().parent.parent / "memoria" / "FORMATO_ANALISI.md").read_text(encoding="utf-8")
_cl499 = AN.checklist() or ""
check("v499 il formato: la sezione 5ter degli indici e la gamma e il dark pool in 5bis nella checklist, le notizie di TUTTI i nomi, "
      "e le richieste del 17/10 sera nel registro; /aggiorna dichiara indici.py fuori con la sua ragione (v387)",
      "5ter. **Indici**" in _cl499 and "la **gamma dei dealer**" in _cl499 and "il **dark pool**" in _cl499
      and "le notizie sono di **TUTTE** le posizioni" in _cl499 and "NOTIZIE ULTIMISSIME — TUTTI I SORVEGLIATI" in _cl499
      and "gli indici S&P 500 e Nasdaq-100" in _fa499.split("Richieste del CEO rese strutturali")[1]
      and "`scripts/indici.py` resta **fuori**" in (Path(__file__).resolve().parent.parent / ".claude" / "commands"
                                                   / "aggiorna.md").read_text(encoding="utf-8"))

# ═══ v500 — DEBUG DEL 18/10, IL VWAP DAI CONTI, LA MISURA DEI SEGNALI DI MERCATO ════════════════════════════════
# Il CEO, 18/10/2026: «1 ok tua proposta · 2ok · Dopo fai debug approfondito per controllare che tutto funzioni». Gli
# stati si costruiscono (v425, v429): nessuna rete, nessun dato del giorno.
import copy as _cp500, random as _rnd500
from datetime import datetime as _dt500, date as _d500, timedelta as _td500
import misura_segnali_mercato as MS
import indici as _ix500

# --- il brief: le serie nella convenzione del pacchetto, il periodo detto come periodo, orario e consenso tradotti ---
check("v500 le serie della pipeline nella convenzione del pacchetto: virgola decimale con le cifre della fonte, il testo "
      "della pipeline col solo separatore cambiato, None e i booleani n.d.",
      brief.valore_serie(5.1) == "5,1" and brief.valore_serie(1.1242) == "1,1242" and brief.valore_serie(4) == "4,0"
      and brief.valore_serie(12345.6) == "12.345,6" and brief.valore_serie(3.88, "%") == "3,88%"
      and brief.valore_serie("3.7%") == "3,7%" and brief.valore_serie("+0.35 pp") == "+0,35 pp"
      and brief.valore_serie(None) == "n.d." and brief.valore_serie(True) == "n.d.")
check("v500 il periodo detto come periodo (v392): una mensile «riferito a settembre 2026», un'indagine «indagine di luglio "
      "2026», una giornaliera il giorno, e senza data lo si dice",
      brief.quando_serie("2026-09-01", "mese") == "riferito a settembre 2026"
      and brief.quando_serie("2026-07-01", "indagine") == "indagine di luglio 2026"
      and brief.quando_serie("2026-10-15") == "al 2026-10-15" and brief.quando_serie(None) == "rilevazione non dichiarata")
check("v500 orario della trimestrale e consenso tradotti UNA volta per testo e pagina (v455): «time-not-supplied» non esce "
      "grezzo, un codice nuovo si mostra dichiarato, «$0.82» diventa «0,82 $»",
      brief.orario_trimestrale("time-not-supplied") == "orario non dichiarato"
      and brief.orario_trimestrale("time-pre-market") == "prima della campana"
      and brief.orario_trimestrale(None) == "orario non dichiarato"
      and "(codice della fonte)" in brief.orario_trimestrale("time-xyz")
      and brief.consenso_testo("$0.82") == "0,82 $" and brief.consenso_testo("-$1.25") == "-1,25 $"
      and brief.consenso_testo(None) is None and brief.consenso_testo("N/A") == "N/A")
_bsrc500 = Path(__file__).with_name("brief.py").read_text(encoding="utf-8")
_bpsrc500 = Path(__file__).with_name("brief_pagina.py").read_text(encoding="utf-8")
check("v500 collegamento: il calendario delle trimestrali attacca orario e consenso tradotti, il testo e la pagina li "
      "leggono di li' con lo stesso ripiego, e la tabella macro della pagina usa le rese del brief",
      # v510 — l'ora DICHIARATA dall'emittente (LIBRO.md §1octies) vince sul codice di Nasdaq; senza, lo stesso ripiego
      'x["orario"] = x.get("orario_dichiarato") or orario_trimestrale(x.get("quando"))' in _bsrc500
      and 'x["consenso"] = consenso_testo(x.get("eps_atteso"))' in _bsrc500
      and 'x.get("orario") or brief.orario_trimestrale(x.get("quando"))' in _bpsrc500
      and 'x.get("consenso") or brief.consenso_testo(x.get("eps_atteso"))' in _bpsrc500
      and 's.get("valore_testo") or s["valore"]' in _bpsrc500 and 's.get("quando_testo") or s["data"]' in _bpsrc500)
_mp500 = brief.macro_dalla_pipeline()
_ser500 = _mp500.get("serie") or []
_ingl500 = [s.get("valore_testo") for s in _ser500 if re.search(r"[0-9][.]([0-9]{1,2}|[0-9]{4,})(?![0-9])", str(s.get("valore_testo") or ""))]
check("v500 il blocco macro del brief sui dati veri: nessun valore col punto decimale inglese, e le serie mensili (CPI, "
      "disoccupazione, posti di lavoro) dicono il MESE",
      len(_ser500) >= 5 and not _ingl500
      and sum(1 for s in _ser500 if str(s.get("quando_testo", "")).startswith("riferito a ")) >= 2,
      str(_ingl500) + " " + str([(s.get("nome"), s.get("quando_testo")) for s in _ser500]))

# --- l'ultima trimestrale riportata (Nasdaq): il lettore e i tre esiti ---
_es500 = {"data": {"earningsSurpriseTable": {"rows": [
    {"fiscalQtrEnd": "May 2026", "dateReported": "6/24/2026", "eps": "1.91", "consensusForecast": "1.60", "percentageSurprise": "19.38"},
    {"fiscalQtrEnd": "Aug 2026", "dateReported": "9/30/2026", "eps": "33.19", "consensusForecast": "31.41", "percentageSurprise": "5.67"},
    {"fiscalQtrEnd": "Feb 2026", "dateReported": "non una data", "eps": "1.0", "consensusForecast": "1.0", "percentageSurprise": "0"},
    {"fiscalQtrEnd": "Nov 2025", "dateReported": "12/17/2025", "eps": "N/A", "consensusForecast": "--", "percentageSurprise": ""}]}}}
_lt500 = brief.leggi_ultima_trimestrale(_es500)
check("v500 l'ultima trimestrale RIPORTATA: la piu' recente per data anche se la fonte non le ordina, il trimestre in "
      "italiano, EPS e consenso come numeri, una data illeggibile saltata, una risposta vuota detta «senza righe»",
      _lt500 == {"stato": "ok", "data": "2026-09-30", "trimestre": "agosto 2026", "eps": 33.19, "consenso": 31.41,
                 "sorpresa_pct": 5.67}
      and brief.leggi_ultima_trimestrale({"data": {"earningsSurpriseTable": {"rows": []}}}) == {"stato": "senza righe"}
      and brief.leggi_ultima_trimestrale(None) == {"stato": "senza righe"}, str(_lt500))
_oj500 = brief.jget
def _jget500(url, timeout=20):
    if "/AAA/" in url:
        return _es500
    if "/CCC/" in url:
        return {"data": None}
    raise OSError("rifiutata")
brief.jget = _jget500
try:
    _ut500 = brief.ultime_trimestrali(["aaa", "BBB", "CCC", "AAA", None])
finally:
    brief.jget = _oj500
check("v500 tre esiti per nome (v389): letta, «senza righe», NON letta con la causa; un nome chiesto due volte si legge "
      "una volta, in maiuscolo",
      sorted(_ut500) == ["AAA", "BBB", "CCC"] and _ut500["AAA"]["stato"] == "ok"
      and _ut500["CCC"] == {"stato": "senza righe"} and _ut500["BBB"]["stato"].startswith("NON letto (")
      and "rifiutata" in _ut500["BBB"]["stato"], str(_ut500))

# --- il VWAP dai conti: l'ancora e i suoi stati, costruiti ---
# ⚠ v501 — le ore sono UTC, come EDGAR le scrive: la v500 le aveva scritte come ora di New York, cioe' la fixture
#   codificava l'assunzione sbagliata del codice (misurato su Oracle: indice 16:16:50, JSON 20:16:50Z). Stessi casi,
#   stesse attese: le ore di New York lette dalla riga sono quelle di prima.
_g500 = [d for d in (_d500(2026, 9, 25) + _td500(days=k) for k in range(22)) if d.weekday() < 5]
def _bar500(vol=None, a_da=None):
    out = []
    for k, g in enumerate(_g500):
        c = 100.0 + k
        rap = 0.9 if (a_da and g.isoformat() < a_da) else 1.0
        out.append({"t": g.isoformat(), "o": c, "h": c + 2, "l": c - 1, "c": c, "a": c * rap,
                    "v": (vol or {}).get(g.isoformat(), 1000 + k)})
    return out
_B500 = _bar500()
_DOM500 = _dt500(2026, 10, 18, 12, 0, tzinfo=brief.NEW_YORK)
_TR500 = {"stato": "ok", "data": "2026-09-30", "trimestre": "agosto 2026", "eps": 33.19, "consenso": 31.41,
          "sorpresa_pct": 5.67}
def _anc500(acc, forma="8-K", tr=None, b=None, adesso=None, dep=True):
    d = None if not dep else ([{"forma": forma, "data": acc[:10], "accettato": acc}] if isinstance(acc, str) else acc)
    return ROT.ancora_conti(tr or _TR500, d, b or _B500, adesso or _DOM500)
_a1, _a2, _a3 = _anc500("2026-09-30T20:05:00"), _anc500("2026-09-30T11:00:00"), _anc500("2026-09-30T16:00:00")
_a4 = _anc500("2026-09-29T20:30:00")
_a5 = _anc500("2026-10-03T14:00:00", tr={**_TR500, "data": "2026-10-03"})
check("v500 l'ancora dall'ORA del deposito: dopo le 16:00 di New York la seduta successiva, prima delle 09:30 la stessa, "
      "in mezzo la stessa dichiarata a seduta aperta; il deposito della sera prima muove la seduta del comunicato; un "
      "deposito nel fine settimana muove il lunedi'",
      (_a1["seduta"], _a1["quando"], _a1["ora"], _a1["da_volumi"]) == ("2026-10-01", "dopo la chiusura", "16:05", False)
      and (_a2["seduta"], _a2["quando"]) == ("2026-09-30", "prima dell'apertura")
      and _a3["seduta"] == "2026-09-30" and _a3["quando"].startswith("a seduta aperta")
      and (_a4["seduta"], _a4["quando"]) == ("2026-09-30", "dopo la chiusura")
      and (_a5["seduta"], _a5["quando"]) == ("2026-10-05", "prima dell'apertura"), str([_a1, _a2, _a3, _a4, _a5]))
_a6 = _anc500([{"forma": "6-K", "accettato": "2026-10-01T00:00:00"}, {"forma": "6-K", "accettato": "2026-09-30T10:00:00"}])
_a7 = _anc500([{"forma": "6-K", "accettato": "2026-09-30T10:00:00"}, {"forma": "8-K", "accettato": "2026-09-30T20:05:00"}])
check("v500 l'ancora: un emittente estero prende il PRIMO 6-K della finestra; con un 8-K e un 6-K vince l'8-K, anche se "
      "accettato dopo",
      (_a6["seduta"], _a6["forma"], _a6["ora"]) == ("2026-09-30", "6-K", "06:00")
      and (_a7["seduta"], _a7["forma"]) == ("2026-10-01", "8-K"), str([_a6, _a7]))
_a8 = _anc500("2026-09-25T20:05:00")
_a9 = _anc500(None, dep=False, b=_bar500({"2026-09-30": 500, "2026-10-01": 9000}))
_a10 = _anc500(None, dep=False, b=_bar500({"2026-09-30": 9000, "2026-10-01": 500}))
_a10v = ROT.ancora_conti(_TR500, [], _B500, _DOM500)      # la pipeline pubblica le ore, ma non per questo nome
check("v500 senza l'ora la seduta PIU' SCAMBIATA fra il giorno del comunicato e il successivo, e il perche' distingue la "
      "pipeline che non pubblica le ore (None) da quella che le pubblica ma non ne ha nella finestra (v406)",
      _a8["da_volumi"] and _a8["perche"] == "nessun deposito SEC con l'ora fra il giorno prima e il giorno dopo il comunicato"
      and _a9["da_volumi"] and _a9["seduta"] == "2026-10-01"
      and _a9["perche"] == "la pipeline non pubblica ancora l'ora dei depositi SEC"
      and _a10["seduta"] == "2026-09-30"
      and _a10v["perche"] == "nessun deposito SEC con l'ora fra il giorno prima e il giorno dopo il comunicato",
      str([_a8, _a9, _a10, _a10v]))
_a11 = _anc500("2026-09-30T20:05:00", tr={"stato": "NON letto (HTTP 403)"})
_a12 = ROT.ancora_conti({**_TR500, "data": "2026-10-15"}, [{"forma": "8-K", "accettato": "2026-10-15T20:05:00"}], _B500,
                        _dt500(2026, 10, 16, 12, 0, tzinfo=brief.NEW_YORK))
check("v500 l'ancora: una data NON letta lo dice e non vuol dire «nessuna trimestrale»; la seduta in corso non decide "
      "niente — il comunicato di ieri sera ha la prima seduta ancora aperta, e lo si dice",
      "NON letta" in _a11["errore"] and "non vuol dire 'nessuna trimestrale'" in _a11["errore"]
      and "non e' ancora conclusa" in _a12.get("errore", ""), str([_a11, _a12]))
_v500 = ROT.vwap_conti(_B500, _TR500, [{"forma": "8-K", "accettato": "2026-09-30T20:05:00"}], 120.0, 2.0, _DOM500)
_sel500 = [b for b in _B500 if b["t"] >= "2026-10-01"]
_vw500 = sum((b["h"] + b["l"] + b["c"]) / 3 * b["v"] for b in _sel500) / sum(b["v"] for b in _sel500)
check("v500 il VWAP: prezzo tipico (massimo+minimo+chiusura)/3 pesato sui volumi dalla seduta d'ancora all'ultima "
      "conclusa, e la distanza del prezzo in % e in ATR",
      abs(_v500["vwap"] - _vw500) < 1e-9 and _v500["sedute"] == len(_sel500) and _v500["fino_a"] == "2026-10-16"
      and abs(_v500["dist_pct"] - (120.0 / _vw500 - 1) * 100) < 1e-9 and abs(_v500["dist_atr"] - (120.0 - _vw500) / 2.0) < 1e-9,
      str(_v500))
_bh500 = _cp500.deepcopy(_B500)
_bh500[10]["v"] = None
_bz500 = [{**b, "v": 0} for b in _B500]
_vh500 = ROT.vwap_conti(_bh500, _TR500, [{"forma": "8-K", "accettato": "2026-09-30T20:05:00"}], 120.0, 2.0, _DOM500)
_vz500 = ROT.vwap_conti(_bz500, _TR500, [{"forma": "8-K", "accettato": "2026-09-30T20:05:00"}], 120.0, 2.0, _DOM500)
_vs500 = ROT.vwap_conti(_bar500(a_da="2026-10-08"), _TR500, [{"forma": "8-K", "accettato": "2026-09-30T20:05:00"}],
                        120.0, 2.0, _DOM500)
check("v500 il VWAP non si calcola su un buco (v205), su volumi nulli, ne' a cavallo di un'operazione societaria caduta "
      "DOPO i conti — che prima spostava in silenzio l'ancora al giorno del taglio",
      "buco" in _vh500.get("errore", "") and "volumi nulli" in _vz500.get("errore", "")
      and "operazione societaria" in _vs500.get("errore", "") and "vwap" not in _vs500, str([_vh500, _vz500, _vs500]))
_rv500 = ROT.riga_vwap(_v500)
check("v500 la riga del VWAP: il prezzo, i conti col risultato contro le attese (l'EPS senza segno), il deposito con l'ora "
      "di New York e la seduta d'ancora, le sedute, la distanza e la lettura; gli errori e il «non calcolato» detti",
      _rv500.startswith("VWAP dai conti ") and "conti del 30/09/2026 (agosto 2026: EPS 33,19 contro 31,41 attesi, +5,7%)" in _rv500
      # ⚠ v510 — l'ora e' quella in cui SEC ha ACCETTATO il deposito, il piu' tardi a cui i conti erano pubblici: la
      #   riga la chiamava «comunicato alle», cioe' affermava l'ora del comunicato che il dato non porta
      and "deposito accettato alle 16:05 di New York del 30/09/2026 (8-K su SEC EDGAR), dopo la chiusura → dalla seduta del 01/10/2026" in _rv500
      and "comunicato alle" not in _rv500
      and f"{len(_sel500)} sedute" in _rv500 and "chi ha comprato dopo i conti e' in media in guadagno" in _rv500
      and ROT.riga_vwap(_vs500).startswith("VWAP dai conti: non calcolabile — un'operazione societaria")
      and ROT.riga_vwap(None) == "VWAP dai conti: non calcolato"
      and "perche' la pipeline non pubblica ancora l'ora dei depositi SEC" in ROT.riga_vwap(
          ROT.vwap_conti(_B500, _TR500, None, 120.0, 2.0, _DOM500)), _rv500)
check("v500 le ore della pipeline: None quando non le pubblica (snapshot precedente), {} quando le pubblica senza nomi — "
      "due stati diversi; e una lettura di Nasdaq che si rompe non si porta via la watchlist",
      ROT.ore_depositi_pipeline({"macro": {"sec_calendario": {"ore_depositi": {"per_titolo": {"MU": [1]}}}}}) == {"MU": [1]}
      and ROT.ore_depositi_pipeline({"macro": {"sec_calendario": {}}}) is None
      and ROT.ore_depositi_pipeline({"macro": {"sec_calendario": {"ore_depositi": {}}}}) == {})
_out500 = brief.ultime_trimestrali
brief.ultime_trimestrali = lambda tks: (_ for _ in ()).throw(OSError("giu'"))
try:
    _us500 = ROT.ultime_sicure(["MU", "AMD"])
finally:
    brief.ultime_trimestrali = _out500
check("v500 ultime_sicure: con la fonte giu' ogni nome dice NON letto, invece di far cadere il blocco",
      sorted(_us500) == ["AMD", "MU"] and all(v["stato"].startswith("NON letto") for v in _us500.values()), str(_us500))
_rac500 = _corpo_di(_src_rot473, "raccogli")
_nlsrc500 = Path(__file__).with_name("numeri_libro.py").read_text(encoding="utf-8")
_calc500 = _corpo_di(_nlsrc500, "calcola")
check("v500 collegamento: la raccolta legge le ultime trimestrali INSIEME al calendario, prende le ore dalla pipeline e "
      "calcola il VWAP di ogni sorvegliato sulle barre lunghe dei pavimenti; numeri_libro fa lo stesso per posizioni e "
      "ordini, con la stessa funzione",
      "ex_cal.submit(ultime_sicure" in _rac500 and "ore_sec = ore_depositi_pipeline(d)" in _rac500
      and 't["vwap"] = vwap_conti(BL.get(t["tk"]), ultime.get(t["tk"]), None if ore_sec is None else ore_sec.get(t["tk"], [])' in _rac500
      and "rotazione.ultime_sicure(con_pav)" in _calc500 and "rotazione.ore_depositi_pipeline(pipe)" in _calc500
      and "rotazione.vwap_conti(BL.get(t), ultime.get(t), None if ore_sec is None else ore_sec.get(t, [])" in _calc500
      and 'r["vwap"] = vw.get(r["tk"])' in _calc500 and 'x["vwap"] = vw.get(x["tk"])' in _calc500)
_tnv500 = _cp500.deepcopy(_tn481)
_tnv500["righe"][0]["vwap"] = _v500
_ov500 = _cp500.deepcopy(_o489)
_ok500 = next(x for x in _ov500["righe"] if not x.get("errore"))
_ok500["vwap"] = _vs500
_ti500 = "\n".join(ROT.righe_ingresso(_w473("VWAP", vwap=_v500)))
check("v500 collegamento ESEGUITO: la riga del VWAP esce sotto la posizione, sotto l'ordine e sotto il sorvegliato quando "
      "c'e', e non esce quando non e' calcolata",
      _rv500 in "\n".join(NL.righe_tenuta(_tnv500)) and ROT.riga_vwap(_vs500) in "\n".join(NL.righe_ordini(_ov500))
      and _rv500 in _ti500 and "VWAP dai conti" not in "\n".join(ROT.righe_ingresso(_w473("SENZA"))))

# --- le notizie: due feed restano col nome, tre sono cronaca ---
_news500 = {"AAA": {"stato": "ok", "voci": [_vv(1, "CoreWeave Is Projected to Have a 6.3x Gross Leverage Ratio")],
                    "copre_da": None, "lette": 15},
            "BBB": {"stato": "ok", "voci": [_vv(1, "coreweave is projected to have a 6.3x gross leverage ratio")],
                    "copre_da": None, "lette": 15},
            "CCC": {"stato": "ok", "voci": [_vv(2, "Altro")], "copre_da": None, "lette": 15}}
_rn500 = "\n".join(ROT.righe_notizie("PROVA", {"AAA": ["x"], "BBB": ["y"], "CCC": ["z"]}, _news500))
check("v500 la voce nel feed di DUE nomi resta con ciascuno e dice dove altro compare: cronaca di mercato e' solo quella "
      "nel feed di almeno tre (il 18/10 «6.3x Gross Leverage» su CoreWeave finiva sotto «e' il mercato, non il nome»)",
      ROT.SOGLIA_CRONACA == 3 and "CRONACA DI MERCATO" not in _rn500
      and "(anche nel feed di BBB)" in _rn500 and "(anche nel feed di AAA)" in _rn500, _rn500)

# --- correlazione, base, struttura: il numero deciso e' quello stampato, una regola per «alla pari» ---
_r500 = _rnd500.Random(5)
_ra500 = {f"d{k:03d}": _r500.gauss(0, 1) for k in range(80)}
_rb500 = {k: 0.5 * v + _r500.gauss(0, 1) for k, v in _ra500.items()}
_c500 = ROT.correlazione(_ra500, _rb500)
check("v500 la correlazione esce arrotondata a due cifre dove nasce, cosi' decide lo stesso numero che si stampa (il "
      "18/10 TSLA era «DIVERSIFICA (corr +0,50)»), e 0,50 e' la stessa scommessa",
      _c500 is not None and abs(_c500 * 100 - round(_c500 * 100)) < 1e-9 and ROT.SOGLIA_CORR == 0.5
      and "corr >= SOGLIA_CORR" in _src_rot473, str(_c500))
_bm500 = [{"t": f"2026-09-{k + 1:02d}", "l": (100.0 if k < 10 else 99.6), "h": 105.0, "c": 102.0} for k in range(20)]
check("v500 la base a 10 sedute usa la regola dei pavimenti per «alla pari» (mezzo ATR): due minimi a 0,4 con ATR 1 sono "
      "alla pari, senza ATR decrescenti, con ATR 0,5 decrescenti",
      ROT.struttura_minimi(_bm500, _DOM500, atr=1.0)["verso"] == "alla pari"
      and ROT.struttura_minimi(_bm500, _DOM500)["verso"] == "decrescenti"
      and ROT.struttura_minimi(_bm500, _DOM500, atr=0.5)["verso"] == "decrescenti"
      and "struttura_minimi(barre" in _src_rot473 and "atr=t.get(\"atr\")" in _src_rot473)
check("v500 i candidati per settore dicono nell'uscita cosa sono gli stati (IN TENDENZA anche coi rendimenti negativi)",
      "settore IN TENDENZA = prezzo " in _src_rot473 and "sopra la media a 200 e media a 50 in salita su 20 sedute" in _src_rot473
      and "anche coi rendimenti a 1 e 3 mesi negativi" in _src_rot473 and "IN RIBASSO = sotto la 200" in _src_rot473)

# --- numeri_libro: la convenzione italiana in tutte le rese, e la tendenza che non si legge al rovescio ---
# una specifica di formato DENTRO le graffe (le migliaia «,» o i decimali «.Nf»), non uno slicing come «R[:, i]»
_fmt500 = [l for l in _nlsrc500.splitlines() if re.search(r"[{][^{}]*:[^{}]*(,|[.][1-9])[^{}]*f[}]", l)
           and 'f"{x:,.{d}f}"' not in l]
check("v500 numeri_libro non scrive piu' numeri all'inglese: nessuna formattazione con le migliaia o i decimali fuori "
      "dal formattatore unico, e il segno sul valore gia' arrotondato",
      not _fmt500 and NL._sg(-0.04, 1) == "0,0" and NL._sg(1234.6, 0) == "+1.235" and NL._sg(-2.345, 2) == "-2,35"
      and NL._it(12345.678, 1) == "12.345,7", str(_fmt500))
check("v500 la tendenza intatta con la media 50 ancora sotto la 200 lo dice come un avviso, non come un fatto favorevole "
      "(MSTR, 18/10)",
      "la media 50 resta sotto la 200: il prezzo e' tornato sopra entrambe, le medie no" in _nlsrc500)

# --- la tabella dei trimestri ferma: una regola, due lingue, e la diagnosi detta con la certezza che ha ---
_rt500 = {"tv": {"conto_trim": [{"trim": "2026-06-30"}, {"trim": "2026-03-31"}]}}
_casi500 = [("2026-10-09", None), ("2026-10-10", None), ("2026-10-10", 67), (None, None), ("2026-08-11", None)]
_py500 = [SP.deposito_oltre_la_tabella(_rt500, ({"ultimo_deposito": d, "cadenza_irregolare_gg": irr} if d else {}))
          for d, irr in _casi500]
check("v500 la tabella dei trimestri e' FERMA solo oltre 101 giorni dall'ultimo trimestre (91 del trimestre dopo + 10): "
      "101 no, 102 si'; un deposito fuori ciclo lo dichiara; senza deposito, o a 42 giorni, nessuna diagnosi",
      _py500[0] is None and _py500[1] == {"dep": "2026-10-10", "gg": 102, "trim": "2026-06-30", "irregolare": False}
      and _py500[2]["irregolare"] is True and _py500[3] is None and _py500[4] is None and SP.GIORNI_DEPOSITO_OLTRE == 101, str(_py500))
_tf500 = SP.testo_tabella_ferma(_py500[2])
check("v500 la frase della tabella ferma: un fatto per chi deposita col ciclo, una deduzione dalla data per chi deposita "
      "anche fuori ciclo — e la tenuta la porta (le prove di ricavi e bilancio sono di un trimestre prima)",
      "tabella dei trimestri FERMA al 2026-06-30" in _tf500 and "una deduzione dalla data, non un fatto" in _tf500
      and "deduzione" not in SP.testo_tabella_ferma(_py500[1])
      and '"tabella_ferma": schede_progetto.testo_tabella_ferma(ferma) if ferma else None' in _nlsrc500)
_JS500 = r"""
const fs = require("fs"), vm = require("vm");
const src = fs.readFileSync(process.argv[2], "utf8");
const el = () => ({addEventListener(){}, classList:{add(){},remove(){},toggle(){},contains:()=>false}, style:{}, dataset:{},
  hidden:true, querySelector:()=>el(), querySelectorAll:()=>[], closest:()=>null});
const ctx = {console:{log(){},warn(){},error(){}}, document:{querySelector:()=>el(), querySelectorAll:()=>[],
  getElementById:()=>el(), createElement:()=>el(), addEventListener(){}, body:el()},
  localStorage:{getItem:()=>null, setItem(){}, removeItem(){}}, window:{addEventListener(){}, matchMedia:()=>({matches:false})},
  navigator:{clipboard:{}}, fetch:()=>Promise.reject(new Error("offline")), setInterval:()=>0, clearInterval(){},
  setTimeout:()=>0, clearTimeout(){}, Event:class{}, MutationObserver:class{observe(){}}};
vm.createContext(ctx); vm.runInContext(src, ctx, {filename: "app.js"});
const casi = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
const out = casi.map(c => { vm.runInContext("DATA = " + JSON.stringify({macro: {sec_calendario: {per_titolo: c.per}}}), ctx);
  const f = vm.runInContext("depositoOltreLaTabella('XYZ', '2026-06-30')", ctx);
  return {f: f, certezza: vm.runInContext("certezzaDeposito(" + JSON.stringify(f) + ")", ctx)}; });
process.stdout.write(JSON.stringify(out));
"""
with tempfile.TemporaryDirectory() as _td500d:
    _jsf500, _inf500 = Path(_td500d) / "dep.js", Path(_td500d) / "casi.json"
    _jsf500.write_text(_JS500, encoding="utf-8")
    _inf500.write_text(_json.dumps([{"per": ({"XYZ": {"ultimo_deposito": d, "cadenza_irregolare_gg": irr}} if d else {})}
                                    for d, irr in _casi500]), encoding="utf-8")
    _rj500 = subprocess.run(["node", str(_jsf500), str(Path(__file__).resolve().parent.parent / "assets" / "app.js"),
                             str(_inf500)], capture_output=True, text=True, timeout=120)
try:
    _js500 = _json.loads(_rj500.stdout)
except ValueError:
    _js500 = None
check("v500 la regola della tabella ferma e' LA STESSA in Python e in app.js (v161, il contratto v323): stessi casi, stesse "
      "diagnosi e stessa certezza dichiarata",
      _js500 is not None and len(_js500) == len(_py500)
      and all((j["f"] is None) == (p is None) and (p is None or (j["f"]["gg"] == p["gg"] and j["f"]["dep"] == p["dep"]
                                                                 and j["f"]["irregolare"] == p["irregolare"]))
              for j, p in zip(_js500, _py500))
      and _js500[2]["certezza"].startswith("DEDOTTO DALLA DATA") and _js500[1]["certezza"] == "E' UN FATTO, NON UN SOSPETTO",
      (_rj500.stderr or "")[:300] + str(_js500))

# --- schede: i rimandi al posto della seconda resa ---
_spsrc500 = Path(__file__).with_name("schede_progetto.py").read_text(encoding="utf-8")
check("v500 le schede rimandano invece di ripetere: la data della trimestrale stimata dalla pipeline punta alle SCADENZE e "
      "alle TRIMESTRALI (la fonte e' Nasdaq), l'8-K dice che e' dei risultati, il prospettico di FactSet sta negli INDICI",
      "fonte e' nelle SCADENZE e nelle TRIMESTRALI, calendario Nasdaq)" in _spsrc500
      and "ultimo 8-K con item 2.02 (risultati) su EDGAR" in _spsrc500 and "il blocco INDICI porta il prospettico di FactSet" in _spsrc500)

# --- posizionamento: le medie in un posto solo, e la nostra gamma raccolta per misurarla quando potra' ---
_md500 = PZ.medie_dp([("2026-10-01", [10, 100]), ("2026-10-02", [30, 100]), ("2026-10-05", [90, 300])], m=2)
_pzsrc500 = Path(__file__).with_name("posizionamento.py").read_text(encoding="utf-8")
check("v500 il DPI medio e' PONDERATO sui volumi (somma dello scoperto su somma del totale) e la media semplice del put/call "
      "e' una funzione sola: le usano lo stato pubblicato e la misura",
      _md500 == [("2026-10-02", 20.0), ("2026-10-05", 30.0)] and PZ.medie_semplici([1, 2, 3, 4], 2) == [1.5, 2.5, 3.5]
      and "medie = [v for _, v in medie_dp(righe, m)]" in _corpo_di(_pzsrc500, "stato_dp")
      and "medie = medie_semplici(az, m)" in _corpo_di(_pzsrc500, "stato_pc"))
_rie500 = {"AAA": {"seduta": "2026-10-16", "pc_vol": 0.81234, "pc_oi": 1.12, "iv30": 55.0},
           "BBB": {"seduta": "2026-10-16", "pc_vol": 0.5, "pc_oi": 0.6, "iv30": 30.0}}
_mt500 = []
_nr500 = PZ.registra_titoli(_rie500, _mt500, "chiuso", _DOM500,
                            {"AAA": {"spot": 101.234567, "netta": -1234567.8, "flip": 105.55557}, "BBB": None})
_mt0_500 = []
PZ.registra_titoli(_rie500, _mt0_500, "chiuso", _DOM500)
check("v500 la memoria delle opzioni raccoglie anche la NOSTRA gamma (netta, cambio di regime, il prezzo su cui e' "
      "calcolata): senza, «la misureremo quando la storia lo permette» sarebbe una promessa senza modo di mantenerla; un "
      "titolo senza gamma resta com'era",
      # .get: un campo che manca deve far cadere il controllo col suo nome, non la suite (v407, v471)
      _nr500 == 2 and _mt500[0].get("gex_netta") == -1234568 and _mt500[0].get("gex_spot") == 101.2346
      and _mt500[0].get("gex_flip") == 105.5556 and "gex_netta" not in _mt500[1] and "gex_netta" not in _mt0_500[0]
      and "registra_titoli(rie, memoria_tit, analisi.fase(adesso), adesso, gex)" in _pzsrc500, str(_mt500))
check("v500 il lettore degli storici CBOE legge anche l'SPX, che non ha CLOSE ma una colonna col proprio nome — lo stesso "
      "lettore per la volatilita' e per la misura",
      _ix500.leggi_vol("DATE,SPX\n01/02/1975,70.230000\n", "SPX") == [("1975-01-02", 70.23)]
      and _ix500.leggi_vol("DATE,OPEN,HIGH,LOW,CLOSE\n09/18/2009,1,2,0.5,1.5\n") == [("2009-09-18", 1.5)])

# --- la misura dei segnali: le funzioni pure, sugli stati costruiti ---
check("v500 misura: un episodio e' il PRIMO giorno di un tratto acceso dopo almeno GAP sedute spente; un giorno non "
      "calcolabile (None) conta come spento",
      MS.episodi([False, True, True, False, True], gap=1) == [1, 4] and MS.episodi([False, True, True, False, True], gap=2) == [1]
      and MS.episodi([None, True], gap=1) == [1] and MS.GAP == 20)
_px500 = [100.0, 110.0, 90.0, 95.0]
_do500 = MS.dopo(_px500, 0, avanti=(1, 2), finestra=2, anno=3)
_do3_500 = MS.dopo(_px500, 3, avanti=(1, 2), finestra=2, anno=3)
check("v500 misura: dopo il segnale il rendimento a ogni orizzonte, il calo massimo SOLO con la finestra completa (su meta' "
      "finestra sarebbe piu' piccolo del vero), la distanza dal massimo dell'anno",
      abs(_do500["r1"] - 0.1) < 1e-12 and abs(_do500["r2"] + 0.1) < 1e-12 and abs(_do500["calo"] + 0.1) < 1e-12
      and _do500["gia"] == 0 and _do3_500["r1"] is None and _do3_500["calo"] is None
      and abs(_do3_500["gia"] - (95.0 / 110.0 - 1)) < 1e-12, str([_do500, _do3_500]))
_pxc500 = [100.0] * 70 + [85.0] * 130
_acc500 = [False] * 200
_acc500[60] = True
_cf500 = MS.confronto(_pxc500, _acc500)
_b10_500 = sum(1 for i in range(200 - 63) if min(_pxc500[i:i + 64]) / _pxc500[i] - 1 <= -0.10) / (200 - 63)
check("v571 misura: base CAUSALE — episodio a i=60 con finestra 63 non ha giorni di base conclusi prima, "
      "quindi base/scarti None declassati (mai base in-sample su tutti i giorni); lettura soglia dichiarata",
      _cf500["n"] == 1 and _cf500["completi"] == 1 and _cf500["calo10"]["quota"] == 1.0
      and _cf500["calo10"]["base"] is None and _cf500["calo10"]["scarti"] is None
      and _cf500.get("base_causale") is True
      and MS.lettura({"scarti": 1.9}).endswith("DENTRO IL RUMORE") and MS.lettura({"scarti": 2.1}).endswith("SOPRA la base")
      and MS.lettura({"scarti": -2.5}).endswith("SOTTO la base") and MS.lettura({"scarti": None}) == "non misurabile"
      and MS.RUMORE == 2.0, str(_cf500["calo10"]))
_cali500 = MS.cali([100, 105, 94, 90, 106, 100, 95])
check("v500 misura: un calo finisce quando il prezzo torna sopra il massimo da cui era partito; quello aperto a fine serie "
      "resta, col minimo toccato fin li'",
      [(a, b) for a, b, _c in _cali500] == [(1, 3), (4, 6)] and abs(_cali500[0][2] - (90 / 105 - 1)) < 1e-12, str(_cali500))
_pxa500 = [100, 105, 104, 101, 99, 94, 90, 106]
_ca500 = MS.cali(_pxa500)
def _an500(*accesi_in, nulli=()):
    a = [i in accesi_in for i in range(len(_pxa500))]
    for i in nulli:
        a[i] = None
    return MS.anticipo(_pxa500, _ca500, a)[0]
check("v500 misura: un calo «anticipato» se il segnale si accende entro il giorno in cui tocca il -5% (anche prima del "
      "massimo), «dentro» dopo, «mai» se non si accende; con un giorno non calcolabile nella finestra non si giudica",
      _an500(3)["esito"] == "entro" and abs(_an500(3)["calo_al_segnale"] - (101 / 105 - 1)) < 1e-12
      and _an500(0)["esito"] == "entro" and _an500(0)["calo_al_segnale"] is None
      and _an500(5)["esito"] == "dentro" and _an500()["esito"] == "mai"
      and _an500(3, nulli=(2,))["esito"] == "non calcolabile", str([_an500(3), _an500(5)]))
_pm500 = MS.percentile_mobile([1, 2, 3, 4, 5], n=3, minimo=2)
_pm2_500 = MS.percentile_mobile([1, 2, 3, 4, 50], n=3, minimo=2)
check("v500 misura: il percentile mobile usa solo la storia fino a quel giorno (lui compreso) — cambiare il futuro non "
      "cambia il passato — e sotto il minimo di valori non c'e'",
      _pm500[0] is None and abs(_pm500[1] - 75.0) < 1e-12 and abs(_pm500[2] - 250 / 3) < 1e-9 and _pm500[:4] == _pm2_500[:4],
      str(_pm500))
check("v500 misura: un valore pubblicato vale dal giorno in cui e' USCITO, non da quello che fotografa",
      MS.su_sedute(["2026-01-05", "2026-01-06", "2026-01-09", "2026-01-12"], [("2026-01-06", 10), ("2026-01-09", 20)])
      == [None, 10, 20, 20])
_cs500 = [((_d500(2020, 1, 7) + _td500(weeks=k)).isoformat(), float(k)) for k in range(209)]
_cp500v = MS.cot_percentili(_cs500)
_fin500 = [v for d, v in _cs500 if d > (_d500.fromisoformat(_cs500[-1][0]) - _td500(days=365 * 3)).isoformat()]
check("v500 misura: il percentile dei grandi operatori sulla finestra di cot_stato (gli ultimi 3 anni, per data), dal "
      "venerdi' in cui il rapporto esce, e nessun percentile prima di due anni di rapporti",
      _cp500v[0] == ((_d500(2020, 1, 7) + _td500(days=3)).isoformat(), None) and _cp500v[102][1] is None
      and _cp500v[103][1] is not None
      and abs(_cp500v[-1][1] - ROT.percentile_midrank(208.0, _fin500)) < 1e-12 and len(_fin500) < 209,
      str(_cp500v[-1]) + " " + str(len(_fin500)))
_mv500 = MS.mesi_valutazione([("2000-11-01", 10.0, False), ("2000-12-01", 20.0, False), ("2000-12-15", 99.0, False)], mesi=2)
check("v500 misura: il P/E di un mese vale dal mese dopo (la media dei prezzi del mese si conosce a mese chiuso, anche a "
      "cavallo dell'anno), la riga del giorno resta fuori, e sotto la finestra intera nessun percentile",
      _mv500 == [("2000-12-01", None), ("2001-01-01", 75.0)], str(_mv500))
check("v500 misura: il CSV di FRED senza i giorni vuoti («.»), e FRED si legge con l'intestazione onesta della pipeline "
      "(un «Mozilla» resta senza risposta)",
      MS.leggi_fred("observation_date,NASDAQ100\n2026-01-02,21000.5\n2026-01-05,.\n") == {"2026-01-02": 21000.5}
      and MS.UA_FRED == {"User-Agent": "Trading-dashboard/1.0 (+https://github.com/Oigres85/Trading)", "Accept": "*/*"}
      and 'UA_ONESTO = {"User-Agent": "Trading-dashboard/1.0 (+https://github.com/Oigres85/Trading)",' in
      Path(__file__).with_name("update_data.py").read_text(encoding="utf-8"))
_q500 = MS.quinti([100.0 + k for k in range(130)], [None] * 5 + [float(k % 101) for k in range(125)])
check("v500 misura: i quinti contano i giorni con la finestra completa, il 100 sta nel quinto alto e i None fuori",
      sum(q["n"] for q in _q500) == 130 - 63 - 5 and all(q["calo10"] == 0 for q in _q500 if q["n"]), str(_q500))
_dps500 = [((_d500(2026, 1, 1) + _td500(days=k)).isoformat()) for k in range(200)]
_dpr500 = [(d, [k % 7 + 1, 10]) for k, d in enumerate(_dps500)]
_dpp500 = {d: 100.0 * (1.01 ** k) for k, d in enumerate(_dps500)}
_dpsp500 = {d: 100.0 for d in _dps500}
_os500 = MS.osservazioni_dpi(_dpr500, _dpp500, _dpsp500)
check("v500 misura: il dark pool per titolo usa la media del sistema (POS.medie_dp) e il percentile delle medie dell'anno, "
      "e misura il rendimento in eccesso su SPY nelle 21 sedute dopo",
      len(_os500) == 200 - 9 - 59 - 21 and all(abs(e - (1.01 ** 21 - 1)) < 1e-9 for _r, e, _d in _os500)
      and all(0 <= r <= 100 for r, _e, _d in _os500), str(_os500[:2]))
_pr500 = MS.righe_prove([("a", 0.1, 2.3)] + [("b", 0.05, 0.4)] * 23)
check("v500 misura: il conto dei confronti chiude il rapporto — quanti oltre due errori standard e quanti il caso ne "
      "produce (4,55% a due code): 1 su 24 e' il caso",
      len(_pr500) == 1 and "24 confronti con la base, 1 oltre 2 errori standard" in _pr500[0]
      and "circa 1,1" in _pr500[0] and MS.righe_prove([]) == [], str(_pr500))
_olt500, _oli500 = PZ.leggi_memoria_titoli, _ix500.leggi_memoria
PZ.leggi_memoria_titoli = lambda: [{"data": "2026-10-16", "tk": "MU"}, {"data": "2026-10-17", "tk": "MU", "gex_netta": 5},
                                   {"data": "2026-10-16", "tk": "AMD"}]
_ix500.leggi_memoria = lambda: {"2026-10-16": {"ndx_fwd": 21.4}, "2026-10-17": {"ndx_fwd": None}}
try:
    _ph500 = "\n".join(MS.parte_h({}, {}, False))
finally:
    PZ.leggi_memoria_titoli, _ix500.leggi_memoria = _olt500, _oli500
check("v500 misura: cio' che non ha storia si dichiara con quanta ne e' stata raccolta — la nostra gamma, le opzioni per "
      "titolo, il P/E del Nasdaq-100 — e cosa non si misura perche' non e' un segnale",
      "la nostra gamma dei dealer sulle catene (posizionamento.py): 1 seduta registrata dal 17/10/2026" in _ph500
      and "fino a 2 sedute registrate per titolo" in _ph500 and "1 rilevazione raccolta dal 16/10/2026" in _ph500
      and "non c'e' niente da misurare" in _ph500, _ph500)
_mssrc500 = Path(__file__).with_name("misura_segnali_mercato.py").read_text(encoding="utf-8")
check("v500 misura, collegamento: ogni parte ha la sua funzione e le sue fonti, i lettori sono quelli del sistema (CBOE e "
      "CFTC da posizionamento, gli storici da indici), il conto dei confronti chiude, e /aggiorna la dichiara fuori",
      set(MS.ESEGUI) == set(MS.PARTI) == set(MS.SERVE) and "righe_prove(prove)" in _corpo_di(_mssrc500, "main") and "\nPROVE =" not in _mssrc500
      and "POS.leggi_pc(" in _mssrc500 and "POS._cot(anno)" in _mssrc500 and "IND.leggi_vol(" in _mssrc500
      and "IND.leggi_multpl(" in _mssrc500
      and "`scripts/misura_segnali_mercato.py` resta **fuori**" in (Path(__file__).resolve().parent.parent / ".claude"
                                                                  / "commands" / "aggiorna.md").read_text(encoding="utf-8"))
_lb500 = (Path(__file__).resolve().parent.parent / "memoria" / "LIBRO.md").read_text(encoding="utf-8")
_fa500 = (Path(__file__).resolve().parent.parent / "memoria" / "FORMATO_ANALISI.md").read_text(encoding="utf-8")
check("v500 il libro e il formato: le due decisioni del 18/10 con le parole del CEO, il VWAP con le sue convenzioni, la "
      "misura con la conclusione (informazione), la cronaca da tre feed, e il registro delle richieste",
      "*\"1 ok tua proposta\"*" in _lb500 and "*\"2ok\"*" in _lb500 and "**Il VWAP dall'ultima trimestrale, accanto ai pavimenti**" in _lb500
      and "`scripts/misura_segnali_mercato.py`" in _lb500 and "di almeno **tre** nomi scritta una volta come cronaca" in _lb500
      and "il VWAP dall'ultima trimestrale" in " ".join(_fa500.split("Richieste del CEO rese strutturali")[1].split())
      and "VWAP dall'ultima trimestrale" in (AN.checklist() or ""))

# ============================ v501 — LA SALUTE DEL CREDITO (richieste del CEO del 18/10/2026) ============================
# CDS con rincaro improvviso, allargamento e divergenza dal titolo; Altman con la frequenza storica d'insolvenza per
# orizzonte; il debito dai bilanci. E il difetto della v500 trovato per strada: l'ora di EDGAR e' UTC. Gli stati si
# COSTRUISCONO (v425, v429): lo storico vero dei CDS ha pochi giorni e i companyfacts si leggono solo dal CI.
import credito as CR

# --- l'ora di EDGAR e' UTC (misurato il 18/10 su Oracle: JSON 20:16:50Z, indice "Accepted 16:16:50") ---
_o501 = _anc500("2026-09-30T20:16:50")              # 16:16 di New York: dopo la chiusura
_p501 = _anc500("2026-09-30T13:04:26")              # 09:04: prima dell'apertura (le consegne di Tesla)
_i501 = _anc500("2026-09-30T17:30:00")              # 13:30: a seduta aperta — letta come New York finiva sulla successiva
_m501 = _anc500("2026-10-01T00:02:22")              # 20:02 del 30/09: dopo la chiusura, il giorno del deposito e' il 30
check("v501 l'ora di EDGAR e' UTC e si converte col fuso: 20:16Z e' dopo la chiusura (16:16), 13:04Z prima "
      "dell'apertura (09:04), 17:30Z a seduta aperta (13:30) — non la seduta dopo — e 00:02Z del 01/10 e' la sera del 30",
      (_o501["ora"], _o501["quando"], _o501["seduta"]) == ("16:16", "dopo la chiusura", "2026-10-01")
      and (_p501["ora"], _p501["quando"], _p501["seduta"]) == ("09:04", "prima dell'apertura", "2026-09-30")
      and _i501["ora"] == "13:30" and _i501["quando"].startswith("a seduta aperta") and _i501["seduta"] == "2026-09-30"
      and (_m501["ora"], _m501["giorno_deposito"], _m501["seduta"]) == ("20:02", "2026-09-30", "2026-10-01"),
      str([_o501, _p501, _i501, _m501]))
_gn501 = [d for d in (_d500(2026, 11, 2) + _td500(days=k) for k in range(12)) if d.weekday() < 5]
_bn501 = [{"t": g.isoformat(), "o": 10.0, "h": 11.0, "l": 9.0, "c": 10.0, "a": 10.0, "v": 1000} for g in _gn501]
_dn501 = _dt500(2026, 11, 14, 12, 0, tzinfo=brief.NEW_YORK)
_trn501 = {**_TR500, "data": "2026-11-05"}
_w1 = ROT.ancora_conti(_trn501, [{"forma": "8-K", "accettato": "2026-11-05T21:05:00"}], _bn501, _dn501)
_w2 = ROT.ancora_conti(_trn501, [{"forma": "8-K", "accettato": "2026-11-05T20:30:00"}], _bn501, _dn501)
check("v501 l'ora di EDGAR d'inverno: col fuso New York e' a 5 ore — 21:05Z sono le 16:05 (dopo la chiusura), 20:30Z "
      "le 15:30 (a seduta aperta): uno scarto di 4 ore scritto a mano sbaglierebbe il secondo (v470)",
      (_w1["ora"], _w1["quando"], _w1["seduta"]) == ("16:05", "dopo la chiusura", "2026-11-06")
      and _w2["ora"] == "15:30" and _w2["quando"].startswith("a seduta aperta") and _w2["seduta"] == "2026-11-05",
      str([_w1, _w2]))

# --- Altman: le tabelle trascritte, verificate contro quelle che la fonte pubblica accanto ---
_marg501 = {"AAA": (0.00, 0.00, 0.00, 0.00, 0.01, 0.02, 0.01, 0.00, 0.00, 0.00),
            "AA": (0.00, 0.00, 0.18, 0.05, 0.02, 0.01, 0.03, 0.04, 0.03, 0.04),
            "A": (0.01, 0.02, 0.09, 0.10, 0.07, 0.04, 0.02, 0.22, 0.05, 0.03),
            "BBB": (0.29, 2.26, 1.20, 0.95, 0.46, 0.20, 0.21, 0.15, 0.15, 0.31),
            "BB": (0.89, 2.01, 3.79, 1.95, 2.38, 1.52, 1.41, 1.07, 1.38, 3.07),
            "B": (2.84, 7.62, 7.71, 7.73, 5.71, 4.44, 3.58, 2.03, 1.70, 0.71),
            "CCC": (8.05, 12.36, 17.66, 16.21, 4.87, 11.58, 5.38, 4.76, 0.61, 4.21)}
_sc501 = {r: max(abs(a - b) for a, b in zip(CR.marginali(CR.MORTALITA[r]), _marg501[r])) for r in _marg501}
check("v501 Altman: i tassi CUMULATI trascritti ridanno, riga per riga, i tassi MARGINALI che la fonte pubblica accanto "
      "(entro 0,02 punti, l'arrotondamento della tabella) — un cumulato trascritto male ne rompe due: " + str(_sc501),
      max(_sc501.values()) <= 0.02 and set(CR.MORTALITA) == set(_marg501)
      and all(list(c) == sorted(c) for c in CR.MORTALITA.values()))
_med501 = [m for _, m in CR.BRE]
check("v501 Altman: le mediane per rating scendono dal migliore al peggiore, ogni rating ha la sua riga di mortalita' (o "
      "nessuna per CC/D), e il rating equivalente e' la mediana piu' vicina",
      _med501 == sorted(_med501, reverse=True) and set(CR.RIGA_MORTALITA) == {r for r, _ in CR.BRE}
      and CR.RIGA_MORTALITA["CC/D"] is None and CR.RIGA_MORTALITA["AAA/AA+"] == "AA"
      and CR.rating_equivalente(4.14)[0] == "B" and CR.rating_equivalente(1.96)[0] == "CCC-"
      and CR.rating_equivalente(9.35)[0] == "AAA/AA+" and CR.rating_equivalente(-0.5)[0] == "CC/D"
      and CR.rating_equivalente(5.725)[0] in ("BBB", "BBB-"))
_fw501 = {r: CR.finestra_altman(r) for r in ("BBB", "BB", "B", "CCC")}
_meta_ok = all(CR.MORTALITA[r][f["meta_entro"] - 1] >= CR.MORTALITA[r][-1] / 2
               and (f["meta_entro"] == 1 or CR.MORTALITA[r][f["meta_entro"] - 2] < CR.MORTALITA[r][-1] / 2)
               for r, f in _fw501.items())
check("v501 Altman, il range temporale: l'anno col rischio annuo piu' alto (dai marginali) e il primo anno in cui il "
      "cumulato arriva a meta' di quello a dieci anni: B 4° e 4°, CCC 3° e 3°, BB 3° e 5°, BBB 2° e 3°: " + str(_fw501),
      (_fw501["B"]["picco_anno"], _fw501["B"]["meta_entro"]) == (4, 4)
      and (_fw501["CCC"]["picco_anno"], _fw501["CCC"]["meta_entro"]) == (3, 3)
      and (_fw501["BB"]["picco_anno"], _fw501["BB"]["meta_entro"]) == (3, 5)
      and (_fw501["BBB"]["picco_anno"], _fw501["BBB"]["meta_entro"]) == (2, 3) and _meta_ok)
def _ra501(z=None, settore="Technology", **st):
    s = dict(st)
    if z is not None:
        s["altman_z"] = z
    return {"ticker": "TST", "sector": settore, "stats": s}
_a501 = CR.altman_rischio(_ra501(0.89, altman_al="2026-08-31", altman_base="trimestrale: x",
                                 altman_x=[0.01, -0.05, 0.08, 0.20]))
check("v501 Altman: Z'' 0,89 → zona di PERICOLO, rating equivalente B, frequenze 2,84 / 17,16 / 27,93 / 36,50 a 1, 3, 5 "
      "e 10 anni; gli intermediari non si leggono; senza punteggio n.d.; fuori scala detto: " + str(_a501),
      _a501["zona"] == "PERICOLO" and _a501["bre"] == "B" and _a501["riga"] == "B"
      and _a501["pd"] == {1: 2.84, 3: 17.16, 5: 27.93, 10: 36.50} and abs(_a501["em"] - 4.14) < 1e-9
      and _a501["debole"]["termine"] == CR.TERMINI_ALTMAN[1]
      and CR.altman_rischio(_ra501(0.89, settore="Financial Services"))["stato"] == "non applicabile"
      and CR.altman_rischio(_ra501())["stato"] == "n.d."
      and CR.altman_rischio(_ra501(altman_fuori_scala=33.81))["stato"] == "fuori scala"
      and CR.altman_rischio(_ra501(2.0))["zona"] == "GRIGIA" and CR.altman_rischio(_ra501(2.7))["zona"] == "SICUREZZA"
      and CR.altman_rischio(_ra501(1.1))["zona"] == "GRIGIA")
_ra1 = CR.riga_altman(_a501)
_ra2 = CR.riga_altman(CR.altman_rischio(_ra501(6.1)))
_ra3 = CR.riga_altman(CR.altman_rischio(_ra501(-4.0)))
check("v501 la riga di Altman: zona, base, rating equivalente, frequenze per orizzonte, la finestra del rischio, il "
      "termine piu' debole — e sui riacquisti di azioni la penalizzazione detta; il rischio trascurabile e CC/D senza riga "
      "si dicono; la base mancante si dice",
      "zona di PERICOLO (sotto 1,1)" in _ra1 and "trimestrale: x" in _ra1 and "rating equivalente B " in _ra1
      and "2,8% a 1 anno, 17,2% a 3, 27,9% a 5, 36,5% a 10" in _ra1
      and "rischio annuo massimo nel 4° anno" in _ra1 and "entro il 4° anno" in _ra1
      and "utili non distribuiti NEGATIVI con un EBIT positivo" in _ra1
      and "TRASCURABILE" in _ra2 and "base del bilancio non dichiarata" in _ra2
      and "gia' in procedura" in _ra3 and "rating equivalente CC/D" in _ra3, " || ".join([_ra1, _ra2, _ra3]))

# --- CDS: probabilita' implicite e finestre ---
_pd501 = CR.pd_cds(1121, 0.4)
_lam501 = 0.1121 / 0.6
check("v501 CDS: l'insolvenza implicita neutrale al rischio e' 1 - e^(-lambda·t) con lambda = spread/(1 - recupero); "
      "cresce con l'orizzonte; dati fuori dominio non danno numeri",
      all(abs(_pd501[t] - (1 - math.exp(-_lam501 * t)) * 100) < 1e-9 for t in (1, 3, 5))
      and _pd501[1] < _pd501[3] < _pd501[5] and abs(_pd501[1] - 17.04) < 0.01
      and CR.pd_cds(None, 0.4) is None and CR.pd_cds(100, 1.0) is None and CR.pd_cds(-5, 0.4) is None)
def _fin501(e, n=5, stato="misurato"):
    return {"stato": stato, "n": n, "da": "2026-10-19", "a": "2026-10-26", "eccesso_pct": e, "nome_pct": e,
            "indice_pct": 0.0, "indice": "HY"}
_az_ok = {"stato": "misurato", "mercato": "QQQ", "titolo_pct": 1.0, "mercato_pct": 0.5, "eccesso_pct": 0.5}
_az_giu = {"stato": "misurato", "mercato": "QQQ", "titolo_pct": -4.0, "mercato_pct": 0.5, "eccesso_pct": -4.5}
_vf = lambda *a, **k: CR.valuta_finestra(*a, **k)
check("v501 la finestra: OLTRE la soglia (stretto, come la prova di tenuta) e' RINCARO, oltre la soglia in giu' CALO; "
      "DIVERGENZA se il titolo negli stessi giorni non fa peggio di QQQ, 'concordano' se ha fatto peggio; anomalo dal 95° "
      "percentile del nome anche sotto la soglia; storico corto e buco detti",
      _vf(_fin501(15.1), 15.0, _az_ok)["verso"] == "RINCARO" and _vf(_fin501(15.0), 15.0)["verso"] == "entro"
      and _vf(_fin501(-15.1), 15.0)["verso"] == "CALO"
      and _vf(_fin501(16.0), 15.0, _az_ok)["divergenza"] == "DIVERGENZA"
      and _vf(_fin501(16.0), 15.0, _az_giu)["divergenza"] == "concordano"
      and _vf(_fin501(16.0), 15.0)["divergenza"] == "non misurabile"
      and "divergenza" not in _vf(_fin501(5.0), 15.0, _az_ok)
      and _vf(_fin501(5.0), 15.0, _az_ok, {"finestre": 70, "percentile": 96})["anomalo"] is True
      and _vf(_fin501(5.0), 15.0, _az_ok, {"finestre": 70, "percentile": 96})["divergenza"] == "DIVERGENZA"
      and _vf(_fin501(-5.0), 15.0, None, {"finestre": 70, "percentile": 96})["anomalo"] is False
      and _vf({"stato": "storico corto", "giorni": 3, "servono": 6, "n": 5}, 15.0)["stato"] == "non ancora in funzione"
      and _vf({"stato": "buco", "perche": "x", "n": 5}, 15.0)["stato"] == "non misurabile"
      and _vf(None, 15.0)["stato"] == "n.d.")
_cq501 = {"stato": "quotato", "pb": 1121.0, "indicativo": False, "finestra5": _fin501(18.0), "finestra": _fin501(25.0, 21),
          "azione": {"finestra5": _az_ok, "finestra": _az_giu}, "rango5": {"finestre": 12, "minimo": 60}}
_v501 = CR.valuta_cds(_cq501)
check("v501 valuta_cds: la settimana con la soglia rapida e il suo lato azionario, il mese con la soglia di tenuta e il "
      "suo — ciascuna finestra coi SUOI giorni; un nome non quotato non ha valutazione",
      _v501["rapida"]["soglia"] == CR.SOGLIA_RAPIDA and _v501["mese"]["soglia"] == CR.SOGLIA_MESE
      and _v501["rapida"]["divergenza"] == "DIVERGENZA" and _v501["mese"]["divergenza"] == "concordano"
      and CR.valuta_cds({"stato": "assente"}) is None and CR.valuta_cds(None) is None)
_rc501 = CR.riga_credito_cds({"cds": _cq501}, {"recupero": 0.4})
check("v501 la riga del CDS: insolvenza implicita per orizzonte, la settimana e il mese con nome, indice, eccesso e il "
      "titolo contro QQQ, e la DIVERGENZA detta; 'non ancora in funzione' coi giorni (singolare e plurale): " + _rc501,
      "17,0% a 1 anno, 42,9% a 3, 60,7% a 5" in _rc501 and "RINCARO IMPROVVISO" in _rc501
      and "ALLARGAMENTO" in _rc501 and "⚠ DIVERGENZA" in _rc501 and "concordano" in _rc501
      and "titolo +1,0% contro QQQ +0,5%" in _rc501
      and "(1 giorno raccolto su 22)" in CR.riga_credito_cds({"cds": {**_cq501, "finestra": {"stato": "storico corto",
                                                            "giorni": 1, "servono": 22, "n": 21}}}, {"recupero": 0.4})
      and CR.riga_credito_cds({"cds": {"stato": "assente"}}) is None)

# --- debito ---
_rd501 = {"ticker": "TST", "sector": "Technology",
          "combustione": {"debito": 51.6e9, "valuta": "USD", "bilancio_al": "2026-06-30"},
          "credito": {"debito_corrente": 7.5e9, "debito_lungo": 27.6e9, "oneri_trim": [310e6, 387e6, 536e6, 640e6],
                      "copertura": -0.03, "oneri_var_4trim_pct": 106.1, "valuta": "USD"}}
_x501 = {"deposito": {"forma": "10-Q", "data": "2026-08-12"},
         "scadenze": {"al": "2026-06-30", "forma": "10-Q", "valuta": "USD",
                      "voci": {"resto_esercizio": 2e9, "anno_2": 6e9, "anno_3": 8e9, "oltre_5": 4e9}},
         "tasso": {"valore_pct": 9.1, "al": "2026-06-30", "voce": "LongTermDebtWeightedAverageInterestRate"},
         "equo": {"rapporto_pct": 92.5, "al": "2026-06-30"}, "derivati_tassi": {"voci": [], "n": 0}}
_db501 = CR.riga_debito(_rd501, _x501, (5.5e9, "liquidita'", "x"), ())
check("v501 la riga del debito: i FINANZIAMENTI (senza leasing) come base di quota corrente e costo, i leasing detti a "
      "parte; la quota corrente contro la liquidita'; il costo dall'ULTIMO trimestre annualizzato; dai 10-Q le scadenze in "
      "quote, il tasso, il valore di mercato, i derivati (anche quando non ci sono): " + _db501,
      "debito finanziario 35,1 mld USD (a breve 7,5 mld USD, a lungo 27,6 mld USD" in _db501
      and "con i leasing 51,6 mld USD" in _db501 and "21,4% dei finanziamenti" in _db501
      and "NON copre la quota corrente" in _db501 and f"costo APPROSSIMATO {CR._n(640e6 * 4 / 35.1e9 * 100, 1)}%" in _db501
      # ⚠ v510 — in un 10-Q l'esercizio in corso non e' chiuso: «...InYearTwo» (FASB) e' il 2° esercizio SUCCESSIVO, non
      #   «il 2° anno» da oggi. Il check pinnava i nomi del 10-K su un fixture di 10-Q
      and "10% nel resto dell'esercizio in corso, 30% nel 2° esercizio successivo, 40% nel 3°, 20% oltre il 5°" in _db501
      and "tasso medio ponderato dichiarato 9,10%" in _db501 and "il 92,5% del valore di carico" in _db501
      and "nessuna voce XBRL non dimensionale li nomina" in _db501)
_rt501 = {v: CR.riga_tasso({"valore_pct": 4.25, "al": "2026-06-30", "voce": v}) for v in
          ("LongTermDebtWeightedAverageInterestRate", "DebtWeightedAverageInterestRate",
           "DebtInstrumentInterestRateEffectivePercentage", None)}
check("v501 l'etichetta del tasso segue la VOCE (v240, v405): le due medie ponderate si chiamano media e dicono di quale "
      "debito; il tasso effettivo di uno strumento NON si chiama media e dice che la voce non nomina lo strumento; senza "
      "voce non si afferma una media; senza tasso lo si dice: " + str(_rt501),
      _rt501["LongTermDebtWeightedAverageInterestRate"].startswith("tasso medio ponderato dichiarato 4,25% (debito a lungo")
      and _rt501["DebtWeightedAverageInterestRate"].startswith("tasso medio ponderato dichiarato 4,25% (debito complessivo")
      and "medio" not in _rt501["DebtInstrumentInterestRateEffectivePercentage"]
      and "UNO strumento" in _rt501["DebtInstrumentInterestRateEffectivePercentage"]
      and "non e' la media del debito" in _rt501["DebtInstrumentInterestRateEffectivePercentage"]
      and "medio" not in _rt501[None] and "non e' detto che sia la media" in _rt501[None]
      and all("30/06/2026" in v for v in _rt501.values())
      and CR.riga_tasso(None).startswith("tasso medio ponderato non dichiarato")
      # il collegamento ESEGUITO (v483): la riga del debito stampa l'etichetta della voce, non una sua
      and "tasso effettivo di UNO strumento dichiarato 4,25%" in CR.riga_debito(
          _rd501, {**_x501, "tasso": {"valore_pct": 4.25, "al": "2026-06-30",
                                      "voce": "DebtInstrumentInterestRateEffectivePercentage"}},
          (5.5e9, "liquidita'", "x"), ()))
_db501b = CR.riga_debito({**_rd501, "credito": {**_rd501["credito"], "debito_corrente": None,
                                                "oneri_trim": [124e6, 74e6, 32e6, 0]}}, None, (1e9, "liquidita'", "x"), ())
check("v501 la riga del debito: un trimestre senza oneri non e' un costo zero, una quota a breve assente non e' zero, i "
      "bilanci SEC non ancora letti e gli emittenti esteri si dicono, un intermediario non si legge",
      "costo n.d." in _db501b and "a breve n.d." in _db501b and "non ancora letti" in _db501b
      and "emittente estero" in CR.riga_debito({**_rd501, "ticker": "SKHY"}, None, None, ("SKHY",))
      and "non significativa" in CR.riga_debito({**_rd501, "sector": "Financial Services"}))

# --- segnali e sintesi ---
_rs501 = {**_rd501, "cds": _cq501, "stats": {"altman_z": 0.5}}
_sg501 = CR.segnali(_rs501, None, (5.5e9, "liquidita'", "x"))
check("v501 i segnali: EVENTI (rincaro della settimana, allargamento del mese, la divergenza dove c'e') e CONDIZIONI "
      "(Altman in pericolo, quota corrente oltre la liquidita'); la sintesi li elenca col ruolo, e il vuoto lo dice",
      [t for t, _ in _sg501].count("evento") == 3 and [t for t, _ in _sg501].count("condizione") == 2
      and any("DIVERGENZA credito-azione (settimana)" in x for _, x in _sg501)
      and not any("DIVERGENZA credito-azione (mese)" in x for _, x in _sg501)
      and CR.sintesi([]) == ["SEGNALI DEL CREDITO — eventi (si muovono coi prezzi): nessuno",
                             "SEGNALI DEL CREDITO — condizioni (cambiano coi bilanci): nessuna"]
      and "TST [POSIZIONE] RINCARO IMPROVVISO" in CR.sintesi([("TST", "POSIZIONE", _sg501)])[0]
      and CR.segnali({**_rs501, "sector": "Financial Services"}, None, (5.5e9, "liquidita'", "x"))[-1][0] == "evento")

# --- collegamenti ESEGUITI (v483): schede, brief, pagina ---
_dati501 = {"updated_at": "2026-10-18T12:00:00Z",
            "macro": {"cds": {"recupero": 0.4, "storia": {"giorni": 30}, "data": "2026-10-26"},
                      "debito_sec": {"per_titolo": {"TST": _x501}, "in_attesa": [], "errori": {}, "budget": 10,
                                     "senza_10q": []}},
            "watchlist": [_rs501]}
_out501 = SP.genera(_dati501, ["TST"], [])
check("v501 collegamento: le schede ESEGUITE portano l'intestazione della salute del credito, i SEGNALI in testa e per il "
      "nome le righe del CDS, di Altman e del debito coi dati dei bilanci SEC",
      "SALUTE DEL CREDITO" in _out501 and "SEGNALI DEL CREDITO — eventi" in _out501
      and "TST [POSIZIONE] RINCARO IMPROVVISO" in _out501
      and "  credito (CDS): " in _out501 and "  Altman Z'' 0,50" in _out501 and "  debito: debito finanziario" in _out501
      and "dal 10-Q depositato il 12/08/2026" in _out501
      and 0 <= _out501.find("SEGNALI DEL CREDITO") < _out501.find("\nTST [POSIZIONE] "), _out501[:600])
_tmpd501 = Path(_tf.mkdtemp()) / "data.json"
_tmpd501.write_text(_json.dumps(_dati501), encoding="utf-8")
_cr501 = _bf.credito_dalla_pipeline(["TST", "ALTRO"], percorso=str(_tmpd501))
_cr501ko = _bf.credito_dalla_pipeline(["TST"], percorso=str(_tmpd501) + ".manca")
check("v501 il brief: gli EVENTI del credito (non le condizioni di bilancio, che cambiano coi trimestri) dei nomi del "
      "brief, coi nomi che hanno un CDS; un data.json che manca si dice",
      [tk for tk, _ in _cr501["eventi"]] == ["TST", "TST", "TST"] and _cr501["con_cds"] == ["TST"]
      and not any("Altman" in t for _, t in _cr501["eventi"]) and _cr501ko["stato"].startswith("data.json non leggibile")
      and "non e' 'nessun evento'" in "\n".join(_bf.righe_credito(_cr501ko)))
_dati501b = dict(_dati470); _dati501b["credito"] = _cr501
_t501 = _bf.componi("pomeriggio", _dati501b)
_pag501 = dict(_pag470); _pag501["credito"] = _cr501
_h501 = _pagmod470.genera(_pag501)
check("v501 collegamento: main passa il credito alla resa, e il testo del brief e la pagina portano lo STESSO blocco",
      "cr = credito_dalla_pipeline(tickers)" in _corpo_di(_BRIEF_CODICE, "main")
      and '"credito": cr' in _corpo_di(_BRIEF_CODICE, "main")
      and "CREDITO — i CDS dei tuoi nomi" in _t501 and "TST    RINCARO IMPROVVISO" in _t501
      and "Credito — i CDS dei tuoi nomi" in _h501 and "RINCARO IMPROVVISO del CDS (settimana)" in _h501)
_stb501 = _bf.righe_credito({"stato": "ok", "eventi": [], "con_cds": ["A"], "giorni": 3,
                             "servono": {"finestra5": 6, "finestra": 22}})
check("v501 il brief senza eventi: lo dice, e finche' lo storico non basta dice che il silenzio NON e' 'nessun rincaro'",
      "nessun evento sui 1 nomi" in "\n".join(_stb501) and "la settimana si misura da 6 giorni" in "\n".join(_stb501)
      and "NON vuol dire 'nessun rincaro'" in "\n".join(_stb501))

# --- una soglia, un posto; le convenzioni rilette dal libro ---
_lb501 = (Path(__file__).resolve().parent.parent / "memoria" / "LIBRO.md").read_text(encoding="utf-8")
_sez501 = _lb501.split("## 1novies.")[1].split("\n## ")[0] if "## 1novies." in _lb501 else ""
_num501 = lambda pat: float(re.search(pat, _sez501).group(1).replace(",", ".")) if re.search(pat, _sez501) else None
check("v501 una soglia, un posto: la prova di tenuta usa la soglia del mese di credito.py, e il codice non ne riscrive il "
      "numero",
      NL.SOGLIA_CDS is CR.SOGLIA_MESE and "SOGLIA_CDS = 20" not in Path("scripts/numeri_libro.py").read_text(encoding="utf-8"))
check("v501 le convenzioni del monitor rilette da LIBRO.md §1novies: 5 giorni oltre il 15%, 21 oltre il 20%, il 95° "
      "percentile da 60 settimane, Altman 1,1 / 2,6 / +3,25",
      _num501(r"in \*\*5\*\* giorni di compensazione raccolti di oltre il \*\*(\d+)%\*\*") == CR.SOGLIA_RAPIDA
      and _num501(r"in \*\*21\*\* giorni oltre il \*\*(\d+)%\*\*") == CR.SOGLIA_MESE
      and _num501(r"dal \*\*(\d+)°\*\* percentile") == CR.PERCENTILE_ANOMALO
      and _num501(r"da quando ne bastano (\d+)") == UD.CDS_RANGO_MIN
      and _num501(r"zona di pericolo sotto \*\*(\d,\d)\*\*") == CR.ALTMAN_PERICOLO
      and _num501(r"di sicurezza sopra \*\*(\d,\d)\*\*") == CR.ALTMAN_SICUREZZA
      and _num501(r"\*\*\+(\d,\d+)\*\* = punteggio") == CR.ALTMAN_COSTANTE_EM)
_fa501 = (Path(__file__).resolve().parent.parent / "memoria" / "FORMATO_ANALISI.md").read_text(encoding="utf-8")
check("v501 il formato e il censimento: il blocco SALUTE DEL CREDITO nelle schede e nella risposta, il registro delle "
      "richieste, e la libreria dichiarata in /aggiorna",
      "**SALUTE DEL CREDITO**" in _fa501 and "**La salute del credito**" in _fa501
      and "la salute del credito di ogni nome" in " ".join(_fa501.split("Richieste del CEO rese strutturali")[1].split())
      and "`scripts/credito.py` non è un passo di questo comando" in (Path(__file__).resolve().parent.parent / ".claude"
                                                                      / "commands" / "aggiorna.md").read_text(encoding="utf-8"))

# ═══ v502 — le voci SEC vecchie si dichiarano, e una lettura precedente alla regola lo dice ═══════════════════
_xs502 = {"deposito": {"forma": "10-Q", "data": "2026-08-26"}, "versione": 502,
          "carta_commerciale": {"valore": 2e9, "valuta": "USD", "al": "2026-07-26"},
          "stantii": {"scadenze": "2021-02-26", "tasso": "2018-02-28", "equo": "2013-09-11"},
          "derivati_tassi": {"voci": [], "n": 0}}
_ds502 = CR.riga_debito(_rd501, _xs502, (5.5e9, "liquidita'", "x"), (), 502)
check("v502 la riga del debito NOMINA le voci ferme a bilanci di oltre un anno fa con la data del loro ultimo deposito, "
      "e per quelle non scrive 'non dichiarato' (lo e' stato, anni fa); nessun avviso di versione su una lettura "
      "corrente: " + _ds502,
      "NON pubblicate perche' ferme a bilanci di oltre un anno fa" in _ds502
      and "scadenze del capitale (ultimo deposito 26/02/2021)" in _ds502 and "tasso (ultimo deposito 28/02/2018)" in _ds502
      and "valore di mercato del debito (ultimo deposito 11/09/2013)" in _ds502
      and "tasso medio ponderato non dichiarato" not in _ds502 and "scadenze per anno non dichiarate" not in _ds502
      and "carta commerciale in essere" in _ds502 and "precedente alla regola dell'eta'" not in _ds502)
_dv502 = {v: CR.riga_debito(_rd501, {**_xs502, "versione": v} if v else {k: w for k, w in _xs502.items() if k != "versione"},
                            (5.5e9, "liquidita'", "x"), (), 502) for v in (None, 501, 502)}
# il caso che discrimina (l'iniezione che lo toglieva non mordeva, v430): uno snapshot della pipeline che la versione
# non la pubblica ancora (versione None, lo stato del run precedente alla v502) con una lettura senza versione
_dn502 = CR.riga_debito(_rd501, {k: w for k, w in _xs502.items() if k != "versione"}, (5.5e9, "liquidita'", "x"), (), None)
_dc502 = CR.riga_debito(_rd501, _xs502, (5.5e9, "liquidita'", "x"), (), None)
check("v502 una lettura senza versione, o di una versione diversa da quella della pipeline, DICHIARA che le voci possono "
      "venire da bilanci vecchi — anche quando lo snapshot della pipeline la versione non la pubblica ancora; quella "
      "corrente no",
      "precedente alla regola dell'eta'" in _dv502[None] and "precedente alla regola dell'eta'" in _dv502[501]
      and "precedente alla regola dell'eta'" not in _dv502[502]
      and "precedente alla regola dell'eta'" in _dn502 and "precedente alla regola dell'eta'" not in _dc502)
_r502 = {"ticker": "TST", "sector": "Technology", "combustione": _rd501["combustione"], "credito": _rd501["credito"]}
_sc502 = {v: " ".join(SP.righe_credito(_r502, None, {"per_titolo": {"TST": {**_xs502, "versione": 501}}, "versione": v}))
          for v in (501, 502)}
check("v502 collegamento ESEGUITO (v483): le schede passano alla riga del debito la versione della lettura SEC della "
      "pipeline — una cache rimasta indietro si dichiara, una allineata no",
      "precedente alla regola dell'eta'" in _sc502[502] and "precedente alla regola dell'eta'" not in _sc502[501])

# ═══ v503 — i concorrenti e le quote di mercato: il registro, la salute con le stesse formule, i posti ═════════
import concorrenti as KO
import tempfile as _tf503, hashlib as _hl503
from datetime import date as _d503, timedelta as _td503

_reg503 = KO.carica_registro()
_dif503 = KO.controlla_registro(_reg503)
check("v503 il registro VERO dei concorrenti non ha difetti: " + " · ".join(_dif503), not _dif503 and len(_reg503) >= 5)
_pos503 = [p["tk"] for p in brief.leggi_libro()[0] if p.get("valuta") == "USD"]
check("v503 ogni posizione del libro ha la sua voce nel registro dei concorrenti (FORMATO 7d-ter: un ingresso la riceve "
      "PRIMA) — mancano: " + (", ".join(t for t in _pos503 if t not in _reg503) or "nessuna"),
      len(_pos503) >= 3 and all(t in _reg503 for t in _pos503))

# --- il registro: ogni dichiarazione mancante o incoerente si NOMINA, una voce completa non ha difetti ---
def _m503(**k):
    base = {"mercato": "M", "misura": "quota dei ricavi", "periodo": "2° trimestre 2026", "fonte": "F",
            "url": "https://x", "pubblicato": "2026-09-10", "verificato_il": "2026-10-18", "tipo": "misura",
            "quote": [{"nome": "A", "ticker": "A", "quota_pct": 40}, {"nome": "B", "ticker": "B", "quota_pct": 30}]}
    base.update(k)
    return base
_casi503 = {
    "senza url": ({"A": {"mercati": [_m503(url="")]}}, "manca 'url'"),
    "data illeggibile": ({"A": {"mercati": [_m503(pubblicato="2026/09")]}}, "data di pubblicazione assente o illeggibile"),
    "somma oltre": ({"A": {"mercati": [_m503(quote=[{"nome": "A", "ticker": "A", "quota_pct": 51},
                                                    {"nome": "B", "quota_pct": 51}])]}}, "sommano 102,0"),
    "rimando assente": ({"A": {"mercati": [_m503()], "mercati_condivisi": [{"da": "Z"}]}}, "rimanda ai mercati di Z"),
    "nessuna con quote": ({"A": {"mercati": [_m503(tipo="nessuna")]}}, "'nessuna' quota dichiarata ma con quote"),
    "tipo ignoto": ({"A": {"mercati": [_m503(tipo="forse")]}}, "tipo 'forse' non fra"),
    "nessun mercato": ({"A": {"mercati": []}}, "nessun mercato (ne' suo ne' condiviso)"),
}
_es503 = {k: KO.controlla_registro(v) for k, (v, _) in _casi503.items()}
check("v503 il registro: ogni difetto si NOMINA col suo motivo — link, data leggibile, quote oltre il 100%, rimando a un "
      "nome assente, 'nessuna' con delle quote, tipo ignoto, nessun mercato",
      all(any(_casi503[k][1] in d for d in _es503[k]) for k in _casi503), str(_es503))
_pulito503 = {"A": {"mercati": [_m503()]}, "B": {"mercati_condivisi": [{"da": "A"}]}}
_arr503 = {"A": {"mercati": [_m503(quote=[{"nome": "A", "ticker": "A", "quota_pct": 62}, {"nome": "B", "quota_pct": 33},
                                          {"nome": "C", "quota_pct": 6}])]}}
_due503 = {"A": {"mercati": [_m503(quote=[{"nome": "A", "ticker": "A", "quota_pct": 51},
                                          {"nome": "B", "quota_pct": 50.5}])]}}
check("v503 una voce completa non ha difetti, anche un nome che condivide i mercati di un altro; tre quote arrotondate "
      "dalla fonte possono sommare 101 (mezzo punto per quota), due quote a 101,5 no",
      not KO.controlla_registro(_pulito503) and not KO.controlla_registro(_arr503)
      and any("sommano 101,5" in d for d in KO.controlla_registro(_due503)),
      str([KO.controlla_registro(_pulito503), KO.controlla_registro(_arr503), KO.controlla_registro(_due503)]))
check("v503 la data di pubblicazione: giorno pieno, solo il mese (l'eta' dal primo del mese, per eccesso), e None — mai "
      "un'eta' inventata — su un formato diverso, una data impossibile o l'assenza",
      KO.data_pubblicazione("2026-09-10") == _d503(2026, 9, 10) and KO.data_pubblicazione("2026-05") == _d503(2026, 5, 1)
      and KO.data_pubblicazione("2026/05") is None and KO.data_pubblicazione(None) is None
      and KO.data_pubblicazione("2026-13") is None and KO.data_pubblicazione("2026-02-30") is None)

# --- i mercati condivisi si LEGGONO dal nome che li dichiara (v161), mai copiati ---
_rc503 = {"A": {"mercati": [_m503(mercato="M1"), _m503(mercato="M2")]},
          "B": {"mercati": [_m503(mercato="M3")], "mercati_condivisi": [{"da": "A", "mercato": "M2"}]},
          "C": {"mercati_condivisi": [{"da": "A"}]}}
check("v503 i mercati condivisi si leggono dal nome che li dichiara, anche filtrati per mercato, e sono LO STESSO oggetto "
      "(letto, non copiato: un aggiornamento della quota vale per tutti e due i nomi)",
      [m["mercato"] for m in KO.mercati_di("B", _rc503)] == ["M3", "M2"]
      and [m["mercato"] for m in KO.mercati_di("C", _rc503)] == ["M1", "M2"]
      and KO.mercati_di("C", _rc503)[0] is _rc503["A"]["mercati"][0])

# --- la resa di una quota: mercato, misura, fonte, data, eta'; il nome marcato; cio' che la fonte non pubblica, detto ---
_mm503 = _m503(mercato="server nel mondo", misura="quota dei ricavi dei fornitori", fonte="IDC",
               quote=[{"nome": "Dell", "ticker": "DELL", "quota_pct": 13.4, "un_anno_prima_pct": 7.7},
                      {"nome": "Supermicro", "ticker": "SMCI", "quota_pct": 6.1},
                      {"nome": "ODM", "categoria": True, "quota_pct": 47.8}])
_pub503 = _d503(2026, 9, 10)
_rm503 = {g: "\n".join(KO.righe_mercato(_mm503, "SMCI", _pub503 + _td503(days=g))) for g in (38, 120, 121)}
_rh503 = "\n".join(KO.righe_mercato(_mm503, "HPE", _pub503 + _td503(days=38)))
check("v503 una quota si legge col suo mercato, la misura, la fonte, la data e l'eta'; il nome in esame e' marcato, la "
      "categoria si dichiara, e la somma delle quote elencate e' detta (il resto e' di altri): " + _rm503[38],
      "server nel mondo — quota dei ricavi dei fornitori, 2° trimestre 2026" in _rm503[38]
      and "fonte IDC, pubblicata il 10/09/2026, 38 giorni fa" in _rm503[38] and "Supermicro ◀ 6,1%" in _rm503[38]
      and "Dell 13,4% (un anno prima 7,7%)" in _rm503[38] and "ODM 47,8% [categoria, non una societa']" in _rm503[38]
      and "le quote elencate sommano 67,3%" in _rm503[38] and "link: https://x" in _rm503[38]
      and "NON e' pubblicata" not in _rm503[38])
check("v503 oltre 120 giorni dalla pubblicazione la quota si dichiara DA RIVERIFICARE, a 120 no",
      "DA RIVERIFICARE" not in _rm503[38] and "DA RIVERIFICARE" not in _rm503[120] and "DA RIVERIFICARE" in _rm503[121]
      and "121 giorni fa" in _rm503[121])
check("v503 se la fonte non pubblica la quota del nome in esame lo dice, e non marca nessuno",
      "la quota di HPE NON e' pubblicata da questa fonte" in _rh503 and "◀" not in _rh503)
_ms503 = _m503(tipo="stima", pubblicato="2026-05",
               quote=[{"nome": "Nvidia", "ticker": "NVDA", "quota_min_pct": 70, "quota_max_pct": 85}])
_rs503m = "\n".join(KO.righe_mercato(_ms503, "NVDA", _d503(2026, 6, 15)))
_mn503 = {"mercato": "software di analisi", "tipo": "nessuna", "fonte": "nessun tracker pubblica le quote",
          "verificato_il": "2026-10-18"}
_rn503 = KO.righe_mercato(_mn503, "PLTR", _d503(2026, 10, 18))
check("v503 una STIMA di analisti si dice tale, con l'intervallo e la data a mese dichiarata (l'eta' dal primo del mese) e "
      "senza la somma delle quote; dove una quota pubblica non esiste, una riga sola lo dice con la data della verifica",
      "STIMA di analisti, non una misura di un tracker" in _rs503m and "2026-05 (la fonte dichiara solo il mese)" in _rs503m
      and "45 giorni fa" in _rs503m and "Nvidia ◀ 70-85%" in _rs503m and "sommano" not in _rs503m
      and len(_rn503) == 1 and "NESSUNA QUOTA PUBBLICA VERIFICABILE" in _rn503[0] and "18/10/2026" in _rn503[0])

# --- la salute con le funzioni della pipeline: collegamento ESEGUITO (v483), lo stato COSTRUITO ---
_ud503 = KO._ud()
_nomi_ud503 = ("conto_trimestrale", "credito", "combustione", "altman_voci", "altman_zpp")
_orig503 = {k: getattr(_ud503, k) for k in _nomi_ud503}


class _T503:
    def __init__(self, settore="Technology"):
        self.info = {"shortName": "Test Co", "financialCurrency": "USD", "grossMargins": 0.4567, "sector": settore}


# cinque trimestri: la crescita sull'anno e' sul trimestre di 365 giorni prima (200 contro 100: +100%), il margine
# operativo e la cassa libera sugli ULTIMI QUATTRO (ricavi 690, operativo 70) — il trimestre solo darebbe 15%, cinque 9,5%
_conto503 = [{"trim": "2026-06-30", "ricavi": 200, "operativo": 30}, {"trim": "2026-03-31", "ricavi": 180, "operativo": 20},
             {"trim": "2025-12-31", "ricavi": 160, "operativo": 10}, {"trim": "2025-09-30", "ricavi": 150, "operativo": 10},
             {"trim": "2025-06-30", "ricavi": 100, "operativo": 5}]
try:
    _ud503.conto_trimestrale = lambda t: _conto503
    _ud503.credito = lambda t: {"debito_corrente": 100, "ebit_ttm": 70, "trimestri": 4}
    # v504: i flussi finiscono lo stesso giorno dei ricavi (cashflow_al), o i rapporti non si fanno
    _ud503.combustione = lambda t, m, b: {"fcf_ttm": 69, "trimestri": 4, "liquidita": 250, "cashflow_al": "2026-06-30",
                                          "investimenti_immateriali_prevalenti": True, "quota_immateriali_pct": 99.9}
    _ud503.altman_voci = lambda t, c: (1, 2, 3, 4, 5, 6, None, None)
    _ud503.altman_zpp = lambda *a: {"altman_z": 0.5, "altman_x": [0.05, -0.2, 0.1, 0.3]}
    _sa503 = KO.salute("TST", ticker=_T503(), oggi="2026-10-18")
    # senza debito a breve, tre trimestri di cassa e un intermediario finanziario
    _ud503.credito = lambda t: {"debito_corrente": 0, "ebit_ttm": 70, "trimestri": 4}
    _ud503.combustione = lambda t, m, b: {"fcf_ttm": 69, "trimestri": 3, "liquidita": 250}
    _sb503 = KO.salute("TSF", ticker=_T503("Financial Services"), oggi="2026-10-18")

    def _rompi503(t):
        raise RuntimeError("HTTP 429")
    _ud503.conto_trimestrale = _rompi503
    _sn503 = KO.salute("TSN", ticker=_T503(), oggi="2026-10-18")
    _ud503.conto_trimestrale = lambda t: []
    _ud503.credito = lambda t: {}
    _ud503.combustione = lambda t, m, b: {}
    _sv503 = KO.salute("TSV", ticker=_T503(), oggi="2026-10-18")
finally:
    for _k503, _v503 in _orig503.items():
        setattr(_ud503, _k503, _v503)
check("v503 la salute esce dalle funzioni della pipeline: crescita sul trimestre di un anno prima trovato per data, "
      "margine operativo e cassa libera sugli ultimi QUATTRO trimestri, margine lordo dalla voce di yfinance, liquidita' "
      "sul debito a breve, Altman con zona e rating, gli utili negativi che penalizzano, la quota di immateriali, la "
      "versione: " + str(_sa503),
      _sa503.get("stato") == "letto" and _sa503.get("versione") == KO.VERSIONE and _sa503.get("trim") == "2026-06-30"
      and _sa503.get("ricavi_yoy") == 100.0 and _sa503.get("margine_op_12m") == round(70 / 690 * 100, 1)
      and _sa503.get("fcf_12m_pct") == round(69 / 690 * 100, 1) and _sa503.get("margine_lordo") == 45.7
      and _sa503.get("liq_su_breve") == 2.5 and _sa503.get("altman_z") == 0.5
      and _sa503.get("altman_zona") == "PERICOLO" and isinstance(_sa503.get("altman_rating"), str)
      and _sa503.get("altman_utili_negativi") is True and _sa503.get("immateriali_pct") == 99.9
      and _sa503.get("nome") == "Test Co" and _sa503.get("valuta") == "USD")
check("v503 senza debito a breve lo si dice (non un rapporto infinito), con meno di quattro trimestri di cassa la cassa "
      "libera non si calcola, e su un intermediario finanziario Altman non si applica: " + str(_sb503),
      _sb503.get("senza_debito_breve") is True and "liq_su_breve" not in _sb503 and "fcf_12m_pct" not in _sb503
      and _sb503.get("altman_na") == "Financial Services" and "altman_z" not in _sb503)
check("v503 tre esiti distinti (v389): un errore e' NON letto col suo testo, una fonte senza conti e' vuoto — mai un "
      "'letto' senza misure",
      _sn503.get("stato") == "NON letto" and "HTTP 429" in str(_sn503.get("errore")) and _sv503.get("stato") == "vuoto"
      and "versione" not in _sn503 and "versione" not in _sv503)

# --- la memoria delle letture: chi manca prima, poi i piu' vecchi; il budget; la versione; l'errore che non cancella ---
_mem503 = {"A": {"tk": "A", "stato": "letto", "letto_il": "2026-10-15", "versione": KO.VERSIONE},
           "B": {"tk": "B", "stato": "letto", "letto_il": "2026-10-01", "versione": KO.VERSIONE},
           "C": {"tk": "C", "stato": "letto", "letto_il": "2026-10-16", "versione": KO.VERSIONE - 1},
           "D": {"tk": "D", "stato": "letto", "letto_il": "2026-10-05", "versione": KO.VERSIONE, "x": 1}}


def _lett503(t, oggi=None):
    if t in ("D", "E"):
        return {"tk": t, "stato": "NON letto", "errore": "HTTP 429", "letto_il": oggi}
    return {"tk": t, "stato": "letto", "letto_il": oggi, "versione": KO.VERSIONE}


_ma503, _la503, _aa503, _ea503 = KO.aggiorna_dati(["A", "B", "C", "D", "E", "F"],
                                                  {k: dict(v) for k, v in _mem503.items()}, "2026-10-18", budget=3,
                                                  lettore=_lett503, pausa=0)
check("v503 la memoria: si rilegge chi manca, poi il piu' vecchio, al massimo il budget del giro; una lettura di un'altra "
      "versione si rifa' anche se recente; chi resta indietro si dichiara in attesa; un errore su un nome mai letto resta "
      "NON letto — mai un 'letto': " + str((_la503, _aa503, sorted(_ea503))),
      _la503 == ["F", "B"] and _aa503 == ["D", "C"] and set(_ea503) == {"E"}
      and _ma503["E"].get("stato") == "NON letto" and _ma503["A"]["letto_il"] == "2026-10-15")
_mb503, _lb503, _ab503, _eb503 = KO.aggiorna_dati(["A", "B", "C", "D", "E", "F"],
                                                  {k: dict(v) for k, v in _mem503.items()}, "2026-10-18", tutti=True,
                                                  lettore=_lett503, pausa=0)
check("v503 con --tutti si rilegge anche il fresco, e una rilettura fallita LASCIA la lettura buona precedente, dichiarata "
      "con l'errore e la data: " + str(_mb503.get("D")),
      "A" in _lb503 and "D" not in _lb503 and not _ab503 and set(_eb503) == {"D", "E"}
      and _mb503["D"].get("x") == 1 and _mb503["D"].get("letto_il") == "2026-10-05"
      and _mb503["D"].get("errore_ultimo") == {"il": "2026-10-18", "errore": "HTTP 429"})

# --- il posto per misura, senza punteggio (v200); chi non e' letto non entra nel confronto ---
_dati503 = {"X": {"stato": "letto", "ricavi_yoy": 20, "margine_lordo": 30, "altman_z": 2.0},
            "Y": {"stato": "letto", "ricavi_yoy": 50, "margine_lordo": 20},
            "Z": {"stato": "letto", "ricavi_yoy": 10, "margine_lordo": 40, "altman_z": 1.0},
            "W": {"stato": "NON letto", "ricavi_yoy": 99, "margine_lordo": 99}}
_po503 = KO.posti("X", ["X", "Y", "Z", "W"], _dati503)
check("v503 il posto del nome per ogni misura fra chi ha il dato (1 = il piu' alto), n.d. dove manca, chi NON e' letto "
      "fuori dal confronto, nessun punteggio d'insieme: " + " · ".join(_po503),
      _po503 == ["crescita dei ricavi sull'anno 2° su 3", "margine lordo 2° su 3", "margine operativo 12 mesi: n.d.",
                 "flusso operativo 12 mesi sui ricavi: n.d.", "cassa libera 12 mesi sui ricavi: n.d.",
                 "ciclo di cassa: n.d.", "ROIC 12 mesi: n.d.", "ROE 12 mesi: n.d.", "Altman Z'' 1° su 2",
                 "liquidita' sul debito a breve: n.d."])

# --- la resa di una societa' ---
_rr503 = KO.riga_salute({"tk": "MSTR", "stato": "letto", "letto_il": "2026-10-18", "trim": "2026-06-30",
                         "nome": "Strategy", "ricavi_yoy": -5.0, "fcf_12m_pct": -4364.0, "immateriali_pct": 99.9,
                         "liq_su_breve": 0.05, "altman_na": "Financial Services",
                         "errore_ultimo": {"il": "2026-10-17", "errore": "x"}}, "MSTR")
check("v503 la riga di una societa': il nome marcato, la crescita col segno, la cassa libera di chi compra attivita' "
      "immateriali dichiarata, la liquidita' minima, Altman che non si applica, le date del trimestre e della lettura, la "
      "rilettura fallita: " + _rr503,
      _rr503.startswith("MSTR ◀ Strategy:") and "-5,0%" in _rr503 and "attivita' immateriali" in _rr503
      and "meno di 0,1×" in _rr503 and "settore finanziario" in _rr503 and "trimestre al 30/06/2026" in _rr503
      and "letto il 18/10/2026" in _rr503 and "ultima rilettura fallita il 17/10/2026" in _rr503)
check("v503 una societa' non letta lo dice col suo motivo, e non e' 'nessun dato'",
      KO.riga_salute({"tk": "BBB", "stato": "NON letto", "errore": "HTTP 429"}, "AAA")
      == "BBB: NON letto (HTTP 429) — non e' 'nessun dato', e' la lettura che manca"
      and KO.riga_salute({"tk": "CCC"}, "AAA").startswith("CCC: NON letto (nessuna lettura)"))

# --- Altman: gli utili negativi che penalizzano, con la causa che la fonte non dice (v503 corregge la v501) ---
def _al503(zona, termine=1, ebit=0.1):
    return {"stato": "ok", "zona": zona, "debole": {"termine": CR.TERMINI_ALTMAN[termine], "rapporto": -0.2},
            "ebit_attivo": ebit}


check("v503 gli utili non distribuiti negativi con un EBIT positivo penalizzano Altman fuori dalla zona di sicurezza; "
      "dentro no, e nemmeno con un EBIT negativo o con un altro termine piu' debole",
      CR.utili_negativi_penalizzano(_al503("PERICOLO")) and CR.utili_negativi_penalizzano(_al503("GRIGIA"))
      and not CR.utili_negativi_penalizzano(_al503("SICUREZZA"))
      and not CR.utili_negativi_penalizzano(_al503("PERICOLO", ebit=-0.1))
      and not CR.utili_negativi_penalizzano(_al503("PERICOLO", termine=2))
      and not CR.utili_negativi_penalizzano(None))
_ra503 = CR.riga_altman(CR.altman_rischio({"stats": {"altman_z": 0.5, "altman_x": [0.05, -0.2, 0.1, 0.3]},
                                           "sector": "Technology"}))
_rb503 = CR.riga_altman(CR.altman_rischio({"stats": {"altman_z": 3.0, "altman_x": [0.05, -0.2, 0.1, 0.3]},
                                           "sector": "Technology"}))
check("v503 la riga di Altman dice che gli utili negativi vengono da perdite passate O da riacquisti — la fonte non dice "
      "quale (la v501 li attribuiva tutti ai riacquisti) — e in zona di sicurezza tace: " + _ra503,
      "perdite accumulate in passato o da riacquisti di azioni (la fonte non dice quale)" in _ra503
      and "il segno tipico" not in _ra503 and "perdite accumulate" not in _rb503)

# --- la sintesi: i difetti, chi e' senza registro, i rimandi e gli errori ---
_o503 = {"oggi": "2026-10-18", "posizioni": ["AAA", "QQQ1"], "sorvegliati": ["SSS"], "in_esame": ["AAA"],
         "nomi": {"AAA": {"nome": "Alfa", "concorrenti_quotati": ["BBB"],
                          "mercati": [_m503(quote=[{"nome": "Alfa", "ticker": "AAA", "quota_pct": 10}])]}},
         "dati": {"AAA": {"tk": "AAA", "stato": "letto", "letto_il": "2026-10-18", "ricavi_yoy": 5.0}},
         "letti": ["AAA"], "attesa": ["CCC"], "errori": {"BBB": "HTTP 429"}, "difetti": ["XYZ: manca 'url'"]}
_si503 = "\n".join(KO.sintesi(_o503))
check("v503 la sintesi: i difetti del registro in testa, il nome col suo ruolo, un concorrente senza lettura nominato "
      "come tale, chi e' senza registro (posizioni e sorvegliati), le letture rimandate e quelle fallite: " + _si503[-600:],
      "⚠ REGISTRO CON DIFETTI" in _si503 and "XYZ: manca 'url'" in _si503 and "AAA [POSIZIONE] Alfa" in _si503
      and "BBB: NON letto (nessuna lettura)" in _si503 and "posizioni QQQ1" in _si503 and "sorvegliati 1: SSS" in _si503
      and "rimandate al prossimo" in _si503 and "CCC" in _si503 and "NON lette: BBB (HTTP 429)" in _si503)

# --- calcola ESEGUITA (v483) sul libro vero con un registro e una memoria costruiti: posizioni prima, nessuna lettura ---
_pl503, _, _sl503 = brief.leggi_libro()
_p0503 = next(p["tk"] for p in _pl503 if p.get("valuta") == "USD")
_s0503 = next(s["tk"] for s in _sl503 if s["tk"] not in {p["tk"] for p in _pl503})
_dir503 = Path(_tf503.mkdtemp())
(_dir503 / "reg.json").write_text(_json.dumps({"nomi": {
    _s0503: {"nome": "S", "mercati": [_m503()], "concorrenti_quotati": ["ZZZ2"]},
    _p0503: {"nome": "P", "mercati": [_m503()], "concorrenti_quotati": ["ZZZ1"]}}}), encoding="utf-8")
(_dir503 / "mem.json").write_text(_json.dumps({t: {"tk": t, "stato": "letto", "letto_il": "2026-10-18",
                                                   "versione": KO.VERSIONE}
                                               for t in (_p0503, "ZZZ1", _s0503, "ZZZ2")}), encoding="utf-8")
_imp503 = _hl503.sha256((_dir503 / "mem.json").read_bytes()).hexdigest()
_oc503 = KO.calcola(oggi="2026-10-18", percorso_memoria=_dir503 / "mem.json", registro=_dir503 / "reg.json")
_sc503 = "\n".join(KO.sintesi(_oc503))
check("v503 calcola ESEGUITA: le posizioni del libro prima dei sorvegliati (qualunque sia l'ordine del registro), ciascuna "
      "col suo ruolo, nessuna lettura con la memoria fresca e la memoria non riscritta, le altre posizioni nominate fra "
      "quelle senza registro",
      _oc503["in_esame"] == [_p0503, _s0503] and not _oc503["letti"] and not _oc503["attesa"]
      and f"{_p0503} [POSIZIONE] P" in _sc503 and f"{_s0503} [SORVEGLIATO] S" in _sc503
      and _hl503.sha256((_dir503 / "mem.json").read_bytes()).hexdigest() == _imp503
      and all(t in _sc503.split("SENZA REGISTRO")[1] for t in _pos503 if t != _p0503))

# --- i collegamenti: il comando unico, la memoria, il formato, /aggiorna ---
_cm503 = {f: [a for _, a in AN.comandi(f)] for f in ("pre-market", "seduta", "after-hours", "chiuso")}
check("v503 il comando unico esegue concorrenti.py in ogni fase, lo dichiara fra gli strumenti, e conta la memoria delle "
      "letture fra quelle da committare",
      all(["concorrenti.py"] in v for v in _cm503.values()) and "concorrenti.py" in AN.STRUMENTI
      and "concorrenti_dati.json" in {p.name for p in AN.MEMORIE})
_fa503 = " ".join((Path(__file__).resolve().parent.parent / "memoria" / "FORMATO_ANALISI.md").read_text(encoding="utf-8").split())
_cl503 = " ".join((AN.checklist() or "").split())
_ag503 = (Path(__file__).resolve().parent.parent / ".claude" / "commands" / "aggiorna.md").read_text(encoding="utf-8")
check("v503 il formato: 5quater nella checklist, il passo in «Come si produce», la voce del registro PRIMA di un ingresso "
      "in 7d-ter, la richiesta del 18/10 sera nel registro delle richieste; /aggiorna dichiara concorrenti.py fuori con la "
      "sua ragione (v387)",
      "5quater. **Concorrenti e quote di mercato**" in _cl503
      and "python3 scripts/concorrenti.py" in (AN.sezione((Path(__file__).resolve().parent.parent / "memoria"
                                                            / "FORMATO_ANALISI.md").read_text(encoding="utf-8"),
                                                           "## Come si produce") or "")
      and "riceve PRIMA la sua voce nel registro dei concorrenti" in _fa503
      and "i concorrenti e le quote di mercato di ogni posizione" in _fa503.split("Richieste del CEO rese strutturali")[1]
      and "`scripts/concorrenti.py` resta **fuori**" in _ag503)

# --- i conti trimestrali indietro rispetto al trimestre che la STESSA fonte dichiara chiuso (trovato leggendo l'uscita:
#     Lenovo fermo al 30/09/2025 entrava nei posti accanto a societa' al 2026) ---
from datetime import datetime as _dt503b, timezone as _tz503b
check("v503 i trimestri di ritardo si contano dalla data che la fonte dichiara (91 giorni a trimestre, almeno uno oltre la "
      "tolleranza di 20 giorni), e senza una delle due date non si indovina",
      KO.trimestri_indietro({"trim": "2026-05-31", "trim_dichiarato": "2026-09-03"}) == 1
      and KO.trimestri_indietro({"trim": "2025-09-30", "trim_dichiarato": "2026-06-30"}) == 3
      and KO.trimestri_indietro({"trim": "2026-06-30", "trim_dichiarato": "2026-07-15"}) == 0
      and KO.trimestri_indietro({"trim": "2026-06-30", "trim_dichiarato": "2026-06-28"}) == 0
      and KO.trimestri_indietro({"trim": "2026-06-30"}) == 0 and KO.trimestri_indietro({"trim_dichiarato": "2026-06-30"}) == 0)
_orig503b = {k: getattr(_ud503, k) for k in _nomi_ud503}
try:
    _ud503.conto_trimestrale = lambda t: _conto503
    _ud503.credito = lambda t: {"debito_corrente": 100, "ebit_ttm": 70, "trimestri": 4}
    _ud503.combustione = lambda t, m, b: {"fcf_ttm": 69, "trimestri": 4, "liquidita": 250}
    _ud503.altman_voci = lambda t, c: (1, 2, 3, 4, 5, 6, None, None)
    _ud503.altman_zpp = lambda *a: {}
    _tq503 = _T503()
    _tq503.info["mostRecentQuarter"] = int(_dt503b(2026, 9, 30, tzinfo=_tz503b.utc).timestamp())
    _sq503 = KO.salute("TSQ", ticker=_tq503, oggi="2026-10-18")
finally:
    for _k503, _v503 in _orig503b.items():
        setattr(_ud503, _k503, _v503)
check("v503 la salute porta il trimestre che la fonte dichiara chiuso (mostRecentQuarter, in UTC), e la riga dice il ritardo "
      "dei conti: " + str(_sq503.get("trim_dichiarato")),
      _sq503.get("trim_dichiarato") == "2026-09-30" and _sq503.get("trim") == "2026-06-30"
      and "⚠ conti trimestrali indietro di 1 trimestre: la fonte dichiara chiuso il trimestre al 30/09/2026"
      in KO.riga_salute(_sq503, "TSQ"))
_g503 = {"X": {"stato": "letto", "tk": "X", "ricavi_yoy": 20, "trim": "2026-06-30", "trim_dichiarato": "2026-06-30"},
         "U": {"stato": "letto", "tk": "U", "ricavi_yoy": 30, "trim": "2026-03-31", "trim_dichiarato": "2026-06-30"},
         "V": {"stato": "letto", "tk": "V", "ricavi_yoy": 90, "trim": "2025-09-30", "trim_dichiarato": "2026-06-30"}}
_pg503 = KO.posti("X", ["X", "U", "V"], _g503)
_pv503 = KO.posti("V", ["X", "U", "V"], _g503)
_rg503 = "\n".join(KO.righe_nome("X", {"X": {"nome": "Ics", "concorrenti_quotati": ["U", "V"]}}, _g503,
                                 _d503(2026, 10, 18), "POSIZIONE"))
check("v503 un trimestre di ritardo resta nel confronto (dichiarato), oltre uno no — un altro periodo — e chi ne resta fuori "
      "si NOMINA; se e' il nome in esame, i suoi posti non si calcolano: " + _pg503[0] + " · " + _pv503[0],
      _pg503[0] == "crescita dei ricavi sull'anno 2° su 2" and _pv503[0] == "crescita dei ricavi sull'anno: n.d."
      and "fuori dal confronto perche' i loro conti sono indietro di oltre 1 trimestre (un altro periodo): V" in _rg503
      and "indietro di 3 trimestri" in _rg503 and "indietro di 1 trimestre" in _rg503)

# ============================ v504 — LE DUE SOLIDITA': PATRIMONIALE (STATICA) E OPERATIVA (DALLA CASSA) ============================
# Il CEO, 18/10/2026 sera: «Per i titoli tieni conto della differenza tra solidita' operativa da cash flow e solidita'
# patrimoniale statica. Rendila strutturale. Questo mi fa capire la % di rischio sulla base del rendimento». Gli stati si
# COSTRUISCONO (v425): tre societa' coi numeri misurati il 18/10 — una come Dell (Altman in pericolo, si autofinanzia),
# una come SMCI (Altman in sicurezza, consuma cassa), una come CoreWeave (senza magazzino, fa cassa ma non copre gli
# investimenti) — piu' i casi limite. La pipeline misura (update_data.solidita_operativa), qui si legge.
_fp504 = {k: "2026-07-31" for k in ("utile_12m", "ricavi_12m", "var_magazzino_12m", "riacquisti_12m", "dividendi_12m")}
_tr504 = {k: 4 for k in _fp504}
_dell504 = {"ticker": "DELL", "sector": "Technology", "currency": "USD", "valuta_bilancio": "USD",
            "stats": {"altman_z": 0.89, "altman_x": [-0.025, 0.079, 0.121, -0.011], "altman_al": "2026-07-31",
                      "altman_base": "trimestrale: x", "market_cap": 287e9, "forward_pe": 15.0},
            "combustione": {"ocf_ttm": 12.15e9, "fcf_ttm": 8.56e9, "trimestri": 4, "patrimonio": -1.43e9,
                            "valuta": "USD", "liquidita": 11.57e9},
            "credito": {"debito_corrente": 8.5e9},
            "solidita": {"bilancio_al": "2026-07-31",
                         "giorni": {"al": "2026-07-31", "crediti": 45, "magazzino": 52, "fornitori": 122, "ciclo": -25},
                         "giorni_anno_prima": {"al": "2025-07-31", "crediti": 46, "magazzino": 27, "fornitori": 103,
                                               "ciclo": -30},
                         "ocf_ultimo_trim": 2.225e9, "ocf_ultimo_al": "2026-07-31", "utile_12m": 11.38e9,
                         "ricavi_12m": 151.2e9, "var_magazzino_12m": -14.31e9, "riacquisti_12m": -9.11e9,
                         "dividendi_12m": -1.57e9, "trimestri": dict(_tr504), "fine_periodo": dict(_fp504),
                         "utili_non_distribuiti": 10.065e9, "azioni_proprie": 20.01e9, "valuta": "USD"}}
_fps504 = {k: "2026-06-30" for k in ("utile_12m", "ricavi_12m", "var_magazzino_12m")}
_smci504 = {"ticker": "SMCI", "sector": "Technology", "currency": "USD", "valuta_bilancio": "USD",
            "stats": {"altman_z": 6.77, "altman_x": [0.687, 0.189, 0.100, 0.936], "altman_al": "2026-06-30",
                      "altman_base": "trimestrale: x", "market_cap": 20.78e9, "forward_pe": 5.94},
            "combustione": {"ocf_ttm": -6.81e9, "fcf_ttm": -6.97e9, "trimestri": 4, "patrimonio": 14.48e9,
                            "valuta": "USD", "liquidita": 7.52e9},
            "credito": {"debito_corrente": 2.0e9},
            "solidita": {"bilancio_al": "2026-06-30",
                         "giorni": {"al": "2026-06-30", "crediti": 50, "magazzino": 128, "fornitori": 22, "ciclo": 156},
                         "giorni_anno_prima": {"al": "2025-06-30", "crediti": 35, "magazzino": 82, "fornitori": 22,
                                               "ciclo": 95},
                         "ocf_ultimo_trim": 0.747e9, "ocf_ultimo_al": "2026-06-30", "utile_12m": 2.23e9,
                         "ricavi_12m": 39.06e9, "var_magazzino_12m": -8.88e9,
                         "trimestri": {k: 4 for k in _fps504}, "fine_periodo": dict(_fps504),
                         "utili_non_distribuiti": 5.65e9, "valuta": "USD"}}
_crwv504 = {"ticker": "CRWV", "sector": "Technology", "currency": "USD", "valuta_bilancio": "USD",
            "stats": {"altman_z": -1.07, "altman_x": [-0.148, -0.05, -0.001, 0.12], "market_cap": 36e9,
                      "forward_pe": -20.0},
            "combustione": {"ocf_ttm": 6.9e9, "fcf_ttm": -14.6e9, "trimestri": 4, "valuta": "USD"},
            "solidita": {"bilancio_al": "2026-06-30",
                         "giorni": {"al": "2026-06-30", "crediti": 90, "magazzino": None, "fornitori": 377,
                                    "ciclo": None, "motivo": "senza_magazzino"},
                         "ocf_ultimo_trim": 0.679e9, "ocf_ultimo_al": "2026-06-30", "utile_12m": -1.93e9,
                         "ricavi_12m": 7.57e9, "trimestri": {"utile_12m": 4, "ricavi_12m": 4},
                         "fine_periodo": {"utile_12m": "2026-06-30", "ricavi_12m": "2026-06-30"}, "valuta": "USD"}}
_aD504, _aS504, _aC504 = CR.altman_rischio(_dell504), CR.altman_rischio(_smci504), CR.altman_rischio(_crwv504)

check("v504 lo stato OPERATIVO viene dai SEGNI dei flussi dei 12 mesi, senza soglie: consuma cassa (operativo negativo), "
      "si autofinanzia (operativo e libera positivi), fa cassa ma non copre gli investimenti (operativo positivo, libera "
      "negativa); tre trimestri non fanno 12 mesi, e senza cassa libera non si dice",
      CR.stato_operativo({"ocf_ttm": -1, "fcf_ttm": -2, "trimestri": 4}) == CR.OPERATIVA_CONSUMA
      and CR.stato_operativo({"ocf_ttm": 5, "fcf_ttm": 1, "trimestri": 4}) == CR.OPERATIVA_AUTOFINANZIA
      and CR.stato_operativo({"ocf_ttm": 5, "fcf_ttm": 0, "trimestri": 4}) == CR.OPERATIVA_AUTOFINANZIA
      and CR.stato_operativo({"ocf_ttm": 5, "fcf_ttm": -1, "trimestri": 4}) == CR.OPERATIVA_NON_COPRE
      and CR.stato_operativo({"ocf_ttm": 5, "fcf_ttm": 1, "trimestri": 3}) is None
      and CR.stato_operativo({"ocf_ttm": 5, "trimestri": 4}) is None and CR.stato_operativo(None) is None
      and CR.stato_operativo({"ocf_ttm": -1, "trimestri": 4}) == CR.OPERATIVA_CONSUMA)
check("v504 lo stato PATRIMONIALE segue le zone di Altman (sicurezza FORTE, grigia INTERMEDIA, pericolo DEBOLE); senza "
      "un punteggio non c'e'",
      CR.stato_patrimoniale(_aS504) == "FORTE" and CR.stato_patrimoniale(_aD504) == "DEBOLE"
      and CR.stato_patrimoniale({"stato": "ok", "zona": "GRIGIA"}) == "INTERMEDIA"
      and CR.stato_patrimoniale({"stato": "n.d."}) is None and CR.stato_patrimoniale(None) is None)
_combo504 = {(p, o): CR.divergenza_solidita(p, o) for p in ("FORTE", "INTERMEDIA", "DEBOLE", None)
             for o in (CR.OPERATIVA_AUTOFINANZIA, CR.OPERATIVA_NON_COPRE, CR.OPERATIVA_CONSUMA, None)}
check("v504 le solidita' DIVERGONO solo in due casi su sedici: bilancio forte che consuma cassa, bilancio debole che si "
      "autofinanzia — e ciascuno dice cosa vuol dire: " + str([k for k, v in _combo504.items() if v]),
      sorted(k for k, v in _combo504.items() if v) == sorted([("FORTE", CR.OPERATIVA_CONSUMA),
                                                               ("DEBOLE", CR.OPERATIVA_AUTOFINANZIA)])
      and "non e' l'insolvenza" in _combo504[("FORTE", CR.OPERATIVA_CONSUMA)]
      and "struttura del bilancio" in _combo504[("DEBOLE", CR.OPERATIVA_AUTOFINANZIA)])

# --- da dove viene un circolante negativo, e da dove viene un patrimonio negativo ---
_lenovo504 = {"giorni": {"al": "2025-09-30", "crediti": 55, "magazzino": 45, "fornitori": 85, "ciclo": 15}}
_cfD504 = CR.circolante_dai_fornitori(_aD504, _dell504["solidita"])
_cfL504 = CR.circolante_dai_fornitori(_aD504, _lenovo504)
check("v504 un capitale circolante negativo che NASCE dal ciclo di cassa (Dell: -25 giorni) e' credito dei fornitori, e "
      "la riga lo dice coi tre pezzi; con il ciclo positivo (Lenovo: +15) NON viene dai fornitori, e lo dice; in zona di "
      "sicurezza, con il circolante positivo o senza ciclo non si dice niente: " + str([_cfD504, _cfL504]),
      (_cfD504 or {}).get("dai_fornitori") is True and "-25 giorni" in _cfD504["testo"]
      and "i fornitori sono pagati in 122" in _cfD504["testo"] and "i clienti pagano in 45" in _cfD504["testo"]
      and (_cfL504 or {}).get("dai_fornitori") is False and "NON nasce dal ciclo di cassa (+15" in _cfL504["testo"]
      and CR.circolante_dai_fornitori({**_aS504, "x": [-0.05, 0.3, 0.2, 0.5]},
                                      {"giorni": {"al": "2026-06-30", "crediti": 30, "magazzino": 20, "fornitori": 90,
                                                  "ciclo": -40}}) is None
      and CR.circolante_dai_fornitori({**_aD504, "x": [0.01, 0.1, 0.1, 0.1]}, _dell504["solidita"]) is None
      and CR.circolante_dai_fornitori(_aD504, {"giorni": {"motivo": "senza_magazzino"}}) is None
      and CR.circolante_dai_fornitori(_aD504, None) is None)
_pnD504 = CR.patrimonio_negativo(_aD504, _dell504["combustione"], _dell504["solidita"])
_soltsy504 = {k: v for k, v in _dell504["solidita"].items() if k != "azioni_proprie"}
check("v504 un patrimonio netto negativo con utili non distribuiti POSITIVI non viene da perdite (Dell: le azioni proprie "
      "valgono 20,0 mld), senza azioni proprie nella fonte viene da altre voci, con utili negativi almeno in parte da "
      "perdite, senza utili non si legge; con il patrimonio positivo o in sicurezza non si dice: " + str(_pnD504),
      "NEGATIVO (-1,4 mld USD)" in str(_pnD504) and "non viene da perdite" in str(_pnD504)
      and "le azioni proprie riacquistate valgono 20,0 mld USD" in str(_pnD504)
      and "altre voci del patrimonio" in str(CR.patrimonio_negativo(_aD504, _dell504["combustione"], _soltsy504))
      and "perdite accumulate" in str(CR.patrimonio_negativo(_aD504, None, {"utili_non_distribuiti": -5e9}))
      and "non si legge" in str(CR.patrimonio_negativo(_aD504, None, {}))
      and CR.patrimonio_negativo({**_aD504, "x": [-0.025, 0.079, 0.121, 0.2]}, None, _dell504["solidita"]) is None
      and CR.patrimonio_negativo({**_aS504, "x": [0.1, 0.1, 0.1, -0.2]}, None, _dell504["solidita"]) is None)
_raD504 = CR.riga_altman(_aD504, _dell504["solidita"], _dell504["combustione"])
check("v504 la riga di Altman dice da dove vengono il circolante e il patrimonio negativi quando ha la solidita' "
      "operativa; senza, resta quella di prima (chi la chiamava senza argomenti non cambia): " + _raD504,
      "capitale circolante NEGATIVO che nasce dal ciclo di cassa" in _raD504 and "non viene da perdite" in _raD504
      and CR.riga_altman(_aD504) == _raD504.split(" · capitale circolante NEGATIVO")[0]
      and "circolante NEGATIVO" not in CR.riga_altman(_aD504))

# --- il rendimento del prezzo: accanto al rischio, mai fuso ---
_skhy504 = {**_dell504, "valuta_bilancio": "KRW", "currency": "USD", "stats": {**_dell504["stats"], "cross_currency": True}}
check("v504 il rendimento del prezzo di oggi: la cassa libera sulla capitalizzazione SOLO nella stessa valuta (SKHY: "
      "bilancio in won, prezzo in dollari → n.d., due unita' diverse), l'utile atteso sul prezzo come inverso del P/E "
      "prospettico, e un utile atteso negativo detto per quello che e': " + str(CR.rendimento_prezzo(_dell504)),
      "cassa libera 12 mesi +3,0% della capitalizzazione" in str(CR.rendimento_prezzo(_dell504))
      and "utile atteso 6,7% del prezzo" in str(CR.rendimento_prezzo(_dell504))
      and "n.d. (bilancio in KRW, prezzo in USD" in str(CR.rendimento_prezzo(_skhy504))
      and "% della capitalizzazione" not in str(CR.rendimento_prezzo(_skhy504))
      and "utile atteso NEGATIVO" in str(CR.rendimento_prezzo(_crwv504))
      and "cassa libera 12 mesi -33,5% della capitalizzazione" in str(CR.rendimento_prezzo(_smci504))
      and CR.rendimento_prezzo({"stats": {}, "combustione": {}}) is None)

# --- la riga che le mette accanto, e la cassa dell'attivita' ---
_rsD504, _rsS504, _rsC504 = CR.riga_solidita(_dell504), CR.riga_solidita(_smci504), CR.riga_solidita(_crwv504)
check("v504 la riga delle due solidita': Dell DEBOLE e SI AUTOFINANZIA → DIVERGONO; SMCI FORTE e CONSUMA CASSA → "
      "DIVERGONO; CoreWeave DEBOLE e FA CASSA MA NON COPRE → concordano, nessun avviso; il rischio storico e il "
      "rendimento accanto; un intermediario finanziario non si legge: " + _rsS504,
      "PATRIMONIALE (il bilancio a una data): DEBOLE" in _rsD504 and "SI AUTOFINANZIA — flusso operativo +8,0% dei ricavi"
      in _rsD504 and "DIVERGONO" in _rsD504 and "27,9% a 5 anni" in _rsD504 and "rendimento del prezzo di oggi" in _rsD504
      and "FORTE" in _rsS504 and "CONSUMA CASSA — flusso operativo -17,4% dei ricavi" in _rsS504 and "DIVERGONO" in _rsS504
      and "TRASCURABILE (0,40% a 10 anni)" in _rsS504
      and "FA CASSA MA NON COPRE GLI INVESTIMENTI" in _rsC504 and "DIVERGONO" not in _rsC504
      and "non significativa" in CR.riga_solidita({**_dell504, "sector": "Financial Services"}))
_caS504, _caD504, _caC504 = (CR.riga_cassa_attivita(_smci504), CR.riga_cassa_attivita(_dell504),
                             CR.riga_cassa_attivita(_crwv504))
check("v504 la cassa dell'attivita': l'utile che NON diventa cassa (SMCI), il ciclo coi tre pezzi e un anno prima, il "
      "magazzino che assorbe, l'ultimo trimestre col suo giorno; Dell col flusso 1,07 volte l'utile, il ciclo negativo e "
      "agli azionisti il 125% della cassa libera; CoreWeave senza magazzino e con l'utile negativo: " + _caS504,
      "utile netto 12 mesi 2,2 mld USD: NON e' diventato cassa" in _caS504
      and "ciclo di cassa 156 giorni al 30/06/2026 (crediti 50 + magazzino 128 - fornitori 22)" in _caS504
      and "un anno prima 95 giorni (al 30/06/2025)" in _caS504 and "il magazzino ha assorbito 8,9 mld USD" in _caS504
      and "ultimo trimestre 747,0 mln USD (al 30/06/2026)" in _caS504 and "(-17,4% dei ricavi)" in _caS504
      and "ne vale 1,07 volte" in _caD504 and "NEGATIVO: i clienti pagano prima che si paghino i fornitori" in _caD504
      and "agli azionisti in 12 mesi 10,7 mld USD (riacquisti 9,1 mld USD, dividendi pagati 1,6 mld USD) = 125% della "
          "cassa libera" in _caD504
      and "non si calcola senza un magazzino materiale" in _caC504 and "i clienti pagano in 90 giorni" in _caC504
      and "negativo, il confronto col flusso non si legge" in _caC504)
_dis504 = {**_dell504, "solidita": {**_dell504["solidita"],
                                    "fine_periodo": {**_fp504, "utile_12m": "2026-04-30", "ricavi_12m": "2026-04-30"},
                                    "trimestri": {**_tr504, "dividendi_12m": 2}}}
_caX504 = CR.riga_cassa_attivita(_dis504)
check("v504 flusso, ricavi e utile si confrontano SOLO se finiscono lo stesso giorno (la fonte puo' essere indietro col "
      "conto e non coi flussi): periodi diversi → niente rapporto, e la riga lo dice; una voce su due trimestri non fa "
      "12 mesi; senza la solidita' della pipeline (snapshot precedente) lo dice: " + _caX504,
      CR.ocf_su_ricavi(_dis504) is None and "periodi diversi, il confronto non si fa" in _caX504
      and "ne vale" not in _caX504 and "% dei ricavi" not in _caX504
      and "dividendi pagati: la fonte porta 2 trimestri, non 12 mesi" in _caX504
      and "(snapshot precedente alla v504)" in CR.riga_cassa_attivita({**_dell504, "solidita": None})
      and abs(CR.ocf_su_ricavi(_dell504) - 12.15 / 151.2 * 100) < 1e-9)
_sgD504, _sgS504, _sgC504 = CR.segnali(_dell504), CR.segnali(_smci504), CR.segnali(_crwv504)
check("v504 i segnali in testa al blocco: Altman in pericolo con l'attivita' che si autofinanzia lo dice nella stessa "
      "condizione; il bilancio in sicurezza che consuma cassa e' una condizione nuova; dove concordano nessun 'ma'; sono "
      "CONDIZIONI, non eventi (il brief delle due letture non le porta): " + str([_sgD504, _sgS504]),
      any("ma l'attivita' SI AUTOFINANZIA (flusso operativo +8,0% dei ricavi in 12 mesi)" in t for _, t in _sgD504)
      and any("bilancio in zona di SICUREZZA (Altman 6,77) ma l'attivita' CONSUMA CASSA (flusso operativo -17,4%" in t
              for _, t in _sgS504)
      and any("Altman in zona di PERICOLO" in t for _, t in _sgC504) and not any(" ma " in t for _, t in _sgC504)
      and all(tipo == "condizione" for tipo, _ in _sgD504 + _sgS504 + _sgC504))
_rcD504 = SP.righe_credito(_dell504)
check("v504 collegamento ESEGUITO (v483): le schede mettono la riga delle due solidita' in testa al blocco del nome, "
      "passano la solidita' operativa alla riga di Altman (senza, il circolante non si spiega) e chiudono con la cassa "
      "dell'attivita': " + str([x[:40] for x in _rcD504]),
      _rcD504[0].startswith("solidita': PATRIMONIALE") and any(x.startswith("Altman Z''") and
                                                               "nasce dal ciclo di cassa" in x for x in _rcD504)
      and _rcD504[-1].startswith("cassa dell'attivita' (solidita' operativa)"))

# --- il confronto coi concorrenti: due misure in piu', e il ciclo dove piu' basso e' meglio ---
_dc504 = {"X": {"stato": "letto", "ciclo": 156, "ocf_12m_pct": -17.4},
          "Y": {"stato": "letto", "ciclo": -25, "ocf_12m_pct": 8.0},
          "Z": {"stato": "letto", "ciclo": 20, "ocf_12m_pct": 16.0}}
check("v504 il posto per misura: per il ciclo di cassa 1 = il PIU' BASSO (meno giorni fra fornitori pagati e clienti "
      "incassati), per il flusso operativo il piu' alto: " + " · ".join(KO.posti("X", ["X", "Y", "Z"], _dc504)),
      "ciclo di cassa 3° su 3" in KO.posti("X", ["X", "Y", "Z"], _dc504)
      and "ciclo di cassa 1° su 3" in KO.posti("Y", ["X", "Y", "Z"], _dc504)
      and "flusso operativo 12 mesi sui ricavi 3° su 3" in KO.posti("X", ["X", "Y", "Z"], _dc504)
      and KO.PIU_BASSO_MEGLIO == ("ciclo",))
check("v504 la resa delle misure nuove: il ciclo negativo dice chi finanzia, senza magazzino non si calcola, flussi e "
      "ricavi su periodi diversi non si confrontano; Altman dice da dove viene il circolante",
      KO._misura_txt("ciclo", -25, {}) == "-25 giorni (i fornitori finanziano l'attivita')"
      and KO._misura_txt("ciclo", 156, {}) == "156 giorni"
      and KO._misura_txt("ciclo", None, {"senza_magazzino": True}).startswith("non si calcola")
      and "periodi diversi" in KO._misura_txt("ocf_12m_pct", None, {"periodi_diversi": {"ricavi": "2026-03-31",
                                                                                      "flussi": "2026-06-30"}})
      and "periodi diversi" in KO._misura_txt("fcf_12m_pct", None, {"periodi_diversi": {"ricavi": "2026-03-31",
                                                                                      "flussi": "2026-06-30"}})
      and "nasce dal ciclo di cassa" in KO._misura_txt("altman_z", 0.89, {"altman_zona": "PERICOLO", "altman_rating": "B",
                                                                          "altman_circolante_fornitori": True})
      and "NON nasce" in KO._misura_txt("altman_z", 0.74, {"altman_zona": "PERICOLO", "altman_rating": "B",
                                                           "altman_circolante_fornitori": False}))
_orig504 = {k: getattr(_ud503, k) for k in _nomi_ud503 + ("solidita_operativa",)}
try:
    _ud503.conto_trimestrale = lambda t: _conto503
    _ud503.credito = lambda t: {"debito_corrente": 100, "ebit_ttm": 70, "trimestri": 4}
    _ud503.combustione = lambda t, m, b: {"ocf_ttm": 80, "fcf_ttm": 69, "trimestri": 4, "liquidita": 250}
    _ud503.altman_voci = lambda t, c: (1, 2, 3, 4, 5, 6, None, None)
    _ud503.altman_zpp = lambda *a: {"altman_z": 0.5, "altman_x": [-0.05, 0.2, 0.1, 0.3]}
    _ud503.solidita_operativa = lambda t, c: {"ocf_ultimo_al": "2026-06-30",
                                              "giorni": {"al": "2026-06-30", "crediti": 45, "magazzino": 52,
                                                         "fornitori": 122, "ciclo": -25}}
    _so504 = KO.salute("TSO", ticker=_T503(), oggi="2026-10-18")
    _ud503.solidita_operativa = lambda t, c: {"ocf_ultimo_al": "2026-09-30",
                                              "giorni": {"al": "2026-06-30", "motivo": "senza_magazzino"}}
    _sx504 = KO.salute("TSX", ticker=_T503(), oggi="2026-10-18")
finally:
    for _k504, _v504 in _orig504.items():
        setattr(_ud503, _k504, _v504)
check("v504 la salute di ogni concorrente porta flusso operativo sui ricavi e ciclo di cassa con le funzioni della "
      "pipeline, e Altman dice se il circolante nasce dai fornitori; quando flussi e ricavi finiscono in trimestri "
      "diversi i due rapporti NON si fanno — vale anche per la cassa libera della v503 — e il perche' resta: "
      + str([_so504, _sx504]),
      _so504.get("ocf_12m_pct") == round(80 / 690 * 100, 1) and _so504.get("fcf_12m_pct") == round(69 / 690 * 100, 1)
      and _so504.get("ciclo") == -25 and _so504.get("ciclo_al") == "2026-06-30"
      and _so504.get("altman_circolante_fornitori") is True and _so504.get("versione") == KO.VERSIONE >= 504
      and "ocf_12m_pct" not in _sx504 and "fcf_12m_pct" not in _sx504 and _sx504.get("senza_magazzino") is True
      and _sx504.get("periodi_diversi") == {"ricavi": "2026-06-30", "flussi": "2026-09-30"})

# --- le regole stanno in un posto: le convenzioni rilette da LIBRO.md, e il formato le chiama ---
_lib504 = (_RADICE_AL if "_RADICE_AL" in dir() else Path(__file__).resolve().parent.parent).joinpath(
    "memoria", "LIBRO.md").read_text(encoding="utf-8")
_sez504 = _lib504.split("**Le due solidità — patrimoniale e operativa**")[1].split("\n## ")[0] \
    if "**Le due solidità — patrimoniale e operativa**" in _lib504 else ""
_gt504 = re.search(r"×\s+\*\*(\d+,\d+)\*\*\s+giorni", _sez504)
_mg504 = re.search(r"magazzino di almeno\s+\*\*(\d+)\*\*\s+giorni", _sez504)
check("v504 le convenzioni rilette da LIBRO.md §1novies coincidono con quelle del codice: i giorni del trimestre (91,25), "
      "il magazzino materiale (5 giorni), i tre stati operativi coi loro nomi: "
      + str([_gt504 and _gt504.group(1), _mg504 and _mg504.group(1)]),
      bool(_gt504 and _mg504) and float(_gt504.group(1).replace(",", ".")) == UD.GIORNI_TRIMESTRE
      and float(_mg504.group(1)) == UD.MAGAZZINO_MATERIALE_GIORNI
      and all(f"**{s}**" in _sez504 for s in (CR.OPERATIVA_AUTOFINANZIA, CR.OPERATIVA_NON_COPRE, CR.OPERATIVA_CONSUMA))
      and all(f"**{s}**" in _sez504 for s in ("FORTE", "INTERMEDIA", "DEBOLE")))
_fmt504 = (Path(__file__).resolve().parent.parent / "memoria" / "FORMATO_ANALISI.md").read_text(encoding="utf-8")
check("v504 il formato dell'analisi chiama le due solidita' (le righe delle schede, la regola di lettura, il registro "
      "delle richieste rese strutturali) e il confronto coi concorrenti porta il ciclo di cassa",
      "la riga **solidità**" in _fmt504 and "**cassa dell'attività**" in _fmt504 and "**Le due solidità**" in _fmt504
      and "le due solidità di ogni nome" in _fmt504 and "ciclo di cassa (v504)" in _fmt504)

# ============================ v505 — LA SCHEDA COMPLETA (decisione del CEO del 19/10/2026: «B») ============================
# Il CEO: «Ho la sensazione che questa analisi si apriva di tante parti strutturali che ci diceva di inserire, ma che in
# realta' non ci sono vengono riportate in questo report». Misurato: 16 richieste su 43 per intero nella risposta. Gli
# strumenti le avevano calcolate tutte: si perdevano nel riassunto. Ora la completezza la porta la scheda, scritta dallo
# script; questi controlli verificano che il registro e il catalogo coincidano, che nessuna riga si perda, e che cio' che
# manca si dica. Lo stato si COSTRUISCE (v425, v429): uscite finte nel formato degli strumenti, nessuna rete.
import scheda as SC
from collections import Counter as _Cnt505
import tempfile as _tmp505

# --- 1. il registro nei DUE versi (v387, v406) ---
_reg505 = SC.leggi_registro() or []
_chiavi505 = [k for k, _ in _reg505]
check("v505 il registro delle richieste di FORMATO_ANALISI.md e il catalogo della scheda coincidono nei DUE versi: ogni "
      "voce del registro ha la sua voce nel catalogo, e il catalogo non ne ha una che il registro non ha piu': "
      + str((sorted(set(_chiavi505) - set(SC.REGISTRO)), sorted(set(SC.REGISTRO) - set(_chiavi505)))),
      len(_reg505) >= 40 and len(_chiavi505) == len(set(_chiavi505)) and set(_chiavi505) == set(SC.REGISTRO))
_vuote505 = [k for k, v in SC.REGISTRO.items() if not (v.sezioni or v.marcatori or v.regola or v.righe)]
_sez_ignote505 = sorted({s for v in SC.REGISTRO.values() for s in v.sezioni} - set(SC.TITOLI))
_tipi_ignoti505 = sorted({m.tipo for v in SC.REGISTRO.values() for m in v.marcatori} - set(SC.ETICHETTE_TIPI))
_sez_blocchi505 = {b.sezione for s in SC.CATALOGO.values() for b in s.blocchi} | {s.sezione for s in SC.CATALOGO.values()}
_nomi_tipi505 = {n.tipo for s in SC.CATALOGO.values() for b in s.blocchi for n in b.nomi} | \
    {n.tipo for s in SC.CATALOGO.values() for n in s.nomi_col0}
check("v505 il catalogo e' chiuso su se stesso: ogni voce porta almeno una sezione, un marcatore o una regola; ogni sezione "
      "citata esiste e qualche blocco la riempie; ogni tipo di blocco per nome ha la sua etichetta — e nessuna sezione o "
      "tipo resta senza chi lo produce: " + str((_vuote505, _sez_ignote505, _tipi_ignoti505,
                                                sorted(set(SC.TITOLI) - _sez_blocchi505), sorted(set(SC.ETICHETTE_TIPI) - _nomi_tipi505))),
      not _vuote505 and not _sez_ignote505 and not _tipi_ignoti505 and _sez_blocchi505 <= set(SC.TITOLI)
      and set(SC.TITOLI) <= _sez_blocchi505 and _nomi_tipi505 == set(SC.ETICHETTE_TIPI))

# --- 2. il collegamento: le intestazioni e i marcatori del catalogo sono testo che gli strumenti stampano ---
_cartella505 = Path(__file__).resolve().parent
def _fonti505(k):
    """Il sorgente dello strumento piu' quello delle librerie del repo che importa: le intestazioni della salute del
    credito le stampa schede_progetto.py attraverso credito.py (una libreria sola, v501)."""
    # v518 — una chiave del catalogo senza il suo script (uno strumento rinominato, una chiave scritta male) e' un sorgente
    #   VUOTO: le sue intestazioni risultano orfane e il check qui sotto cade col suo nome, invece di far morire la suite
    #   (l'iniezione C01 della v518 l'ha trovato: il difetto si vedeva, la diagnosi si perdeva — v407, v471)
    f = _cartella505 / f"{k.replace('_esteso', '')}.py"
    if not f.exists():
        return ""
    s = f.read_text(encoding="utf-8")
    libs = set(re.findall(r"^\s*(?:import|from)\s+([a-z_]+)", s, re.M))
    return s + "".join((_cartella505 / f"{x}.py").read_text(encoding="utf-8") for x in sorted(libs)
                       if (_cartella505 / f"{x}.py").exists())
_sorgenti505 = {k: _fonti505(k) for k in SC.CATALOGO}
_tutto505 = "\n".join(_sorgenti505.values()) + "\n".join(
    (_cartella505 / f).read_text(encoding="utf-8") for f in ("credito.py",))
def _letterale505(rx):
    s = re.sub(r"\[(?:\\.|[^\]])*\]", "\x00", rx)
    s = re.sub(r"[*+?]|\{\d+,?\d*\}", "\x00", s)
    s = re.sub(r"\\(.)", r"\1", s)
    for c in "^$().":
        s = s.replace(c, "\x00")
    return max(s.split("\x00"), key=len).strip()
_orfane505 = [(k, alt) for k, spec in SC.CATALOGO.items() for b in spec.blocchi for alt in b.regex.split("|")
              if _letterale505(alt) and _letterale505(alt) not in _sorgenti505[k]]
_marc_orfani505 = sorted({m.testo for v in SC.REGISTRO.values() for m in v.marcatori if m.testo and m.testo not in _tutto505}
                         | {t for v in SC.REGISTRO.values() for _, t in v.righe if t not in _tutto505})
check("v505 collegamento: ogni intestazione del catalogo e' testo che il SUO strumento stampa, e ogni marcatore e' testo "
      "che uno strumento stampa — una riformulazione nello strumento fa cadere questo, non svuota la scheda in silenzio: "
      + str((_orfane505, _marc_orfani505)),
      not _orfane505 and not _marc_orfani505 and len([1 for s in SC.CATALOGO.values() for b in s.blocchi]) >= 30)

# --- 3. uscite finte nel formato degli strumenti: posizioni AAA e BBB, sorvegliato WWW ---
_POS505, _SORV505 = ["AAA", "BBB"], ["WWW"]
_U505 = {
    # v511 — la freschezza dei dati: lo strumento che gira per primo, e la sua richiesta nel registro
    "fonti_dirette": [
        "FRESCHEZZA DEI DATI — letta alla fonte il 19/10/2026 alle 07:29 ora italiana (New York 01:29), in 1,7 s",
        "  Serie macro: la fonte letta adesso; la pipeline e' il ripiego, e ogni riga porta la PROPRIA rilevazione.",
        "  Treasury 10A                                  4,96%   rilevazione 2026-10-16   FRED DGS10",
        "                                         pipeline: stessa osservazione",
        "  -> 13 su 13 lette alla fonte, 0 dalla pipeline, 0 non disponibili",
        "  PIPELINE (data/data.json): run del 2026-10-18T22:52:13Z, 8,6 ore fa — dopo l'ultima chiusura USA"],
    # v512 — i dati per titolo letti alla fonte: il secondo strumento che gira per primo
    "fonti_titoli": [
        "DATI PER TITOLO — LA PIPELINE E LA FONTE LETTA ADESSO (v512)",
        "  run della pipeline 2026-10-18T22:52:13Z (8,6 ore fa) · lettura alla fonte 19/10 07:29 ora italiana (6,1 s)",
        "  · ANALISTI: letti adesso per 3 titoli; rispetto al run della pipeline nessuna differenza",
        "  · CONTI DAL COMUNICATO UFFICIALE (memoria/trimestri_ufficiali.json, v513): nessun comunicato registrato",
        "  DA CERCARE IN RETE — dove nemmeno la fonte e' aggiornata o raggiungibile (con fonte e data):",
        "    · niente: le fonti lette adesso sono allineate o piu' avanti della pipeline"],
    "numeri_libro_esteso": [
        "FUORI SESSIONE rispetto all'ultima chiusura · libro -10 $ (-0,39%)", "POSIZIONI",
        "  AAA       10,05  -1,07%     -19 $ · res +3,7 ATR · supp +0,9 ATR",
        "  BBB   non quotato fuori sessione", "RIFERIMENTI",
        "  QQQ      707,87  -0,27% · res +5,2 ATR · supp +0,1 ATR", "SORVEGLIATI",
        "  WWW       30,00  -0,50% · res +1,0 ATR · supp +0,5 ATR"],
    "numeri_libro": [
        "SEGNALI MACRO — 🟠 ARANCIONE · famiglie accese: prezzo", "  prezzo: SMH chiusura 539,79 — ACCESO",
        "  leva: margin debt FINRA di settembre 2026 +1,8% sul mese — spento · sull'anno +31,4%",
        "CALO DAL MASSIMO (LIBRO.md §1ter: una misura, nessuna vendita automatica) — azionario -12,79% dal massimo",
        "Periodo 2026-10-15 -> 2026-10-16 (1 seduta) · azionario 1.000 $", "Libro -1,00% · QQQ -0,50%",
        "REGISTRO DELLA PERFORMANCE contro QQQ — dal 2026-10-09", "  libro azionario in dollari -1% · QQQ -0,5%",
        "Vol 40,0% · VaR95 4,0% · ES95 5,0%", "Beta libro: QQQ 2,0 (R² 0,8)",
        "  AAA   peso  60,0% rischio  70,0%  periodo -10 $  vs carico +5%",
        "  BBB   peso  40,0% rischio  30,0%  periodo -5 $  vs carico -3%",
        "Stress Nasdaq 100 -10%: -100 $ (-10,0%) · R² 0,8", "COSTO DELL'ATTESA: seduta tipica ±10 $",
        "SCADENZE (prima trimestrale dichiarata dalla fonte): AAA 2026-10-22 (3 g, dichiarata dall'emittente)",
        # v516 — il cambio euro/dollaro e la riga di un nome col carico in euro (copiata nella sua scheda)
        "CAMBIO EURO/DOLLARO (v516) — EUR/USD 1,1172 (BCE, del 2026-10-30)",
        "  BBB   carico 1.000 $ a EUR/USD 1,1172 = 895 € · oggi 890 € · in euro -5 € = prezzo -5 € + cambio 0 €",
        # v520 — il ROI del conto dalla fotografia del broker
        "ROI DEL CONTO (v520, richiesta del CEO del 31/10/2026) — dalla fotografia del broker del 31/10/2026 alle 08:04",
        "  posizioni APERTE (azioni e BTP): carico 1.000 € → controvalore 1.100 € · +100 € = +10,00% sul carico",
        # v523 — il rendimento del deposito titoli fra due rendiconti del broker
        "RENDIMENTO DEL DEPOSITO TITOLI (v523) — dai rendiconti trimestrali del broker (LIBRO.md §1terdecies)",
        "  dal 30/06/2026 al 30/09/2026: +7,76% · guadagno +23.000 € su un capitale medio di 296.264 €",
        "DECISIONI APERTE: nessuna in LIBRO.md §1quinquies", "RIMANDATE DI PROPOSITO — si riprendono all'evento",
        "  BBB — l'uscita: in pari", "ORDINI APERTI: nessuno attivo in LIBRO.md §1septies",
        "CREDITO SUL LIBRO — chi brucia cassa: 40,0% · BBB", "BILANCIO EVIDENZA POSIZIONI — bilancio dell'evidenza",
        "  regola: EVIDENZA CONTRARIA FORTE = tendenza ROTTA e un'altra prova CONTRO",
        "  AAA   IN OSSERVAZIONE · peso 60,0%", "      contro: macro ACCESA",
        "      struttura delle oscillazioni (ultimo anno) — LATERALE", "         una chiusura sopra 10 fa un massimo crescente",
        # v511 — oscillatori, supporto e accumulo, stagionalita' del titolo: dentro il blocco del nome
        "      oscillatori (seduta del 2026-10-16): RSI 14 45,0 · stocastico 14/3 (%K) 50,0 — NELLA NORMA",
        "      supporto e accumulo: 1 condizioni su 4 — SI sul pavimento: pavimento 9,00 a 0,8 ATR",
        "      stagionalita' del titolo (storico mensile della pipeline): ottobre media +1,0%",
        "      pavimenti: 9,00 (-10%, 1 tocco) stop 8,50", "      VWAP dai conti 10,50 — conti del 11/08/2026",
        "  BBB   CONFLITTO — DA VALUTARE · peso 40,0%", "      contro: tendenza ROTTA",
        "      struttura delle oscillazioni (ultimo anno) — RIBASSISTA",
        "      oscillatori (seduta del 2026-10-16): RSI 14 25,0 · stocastico 14/3 (%K) 10,0 — IPERVENDUTO",
        "      supporto e accumulo: 2 condizioni su 4 — SI ipervenduto: 2 oscillatori su 4 oltre la soglia",
        "      stagionalita' del titolo: la pipeline non la pubblica (meno di 8 anni di storico mensile)",
        "      scadenza (LIBRO.md §1sexies, decisione del CEO del 14/10/2026): si decide coi conti",
        "      media (un'unità di calcolo, non una quantità): 10 azioni a 5,00 $",
        "      lettura a 5 anni — dal 2021-10-18 · 261 settimane concluse",
        "      pavimenti: 4,00 (-20%, 2 tocchi) stop 3,50", "      media sui pavimenti (sotto il carico 6,00): a 4,00",
        "      VWAP dai conti 5,50 — conti del 06/08/2026",
        "NOTIZIE ULTIMISSIME — TUTTE LE POSIZIONI E GLI ORDINI D'ACQUISTO ATTIVI",
        "  AAA — nessun segnale: le voci piu' recenti", "      [AAA] 19/10 00:30 Titolo uno",
        "  BBB — tenuta: CONFLITTO — DA VALUTARE", "      [BBB] 18/10 10:16 Titolo due",
        "  CRONACA DI MERCATO — 1 voce nel feed di almeno 3 nomi", "      [AAA,BBB,CCC] 17/10 13:50 Stocks fall"],
    "brief": [
        "BRIEF MATTINA — 19/10/2026 07:29 ora italiana", "=" * 66,
        "OLTRE LA PROPRIA AMPIEZZA (soglia 1,5x ATR — non una percentuale, v210)",
        "  WWW    seduta del 2026-10-16: escursione 10,20% = 2,8x", "         SMA20 -1,2 ATR · supporto 20s 28,00",
        "TRIMESTRALI DICHIARATE DALLA FONTE — prossimi 21 giorni",
        "  AAA    2026-10-22 (fra 3g) · dopo la campana · consenso 0,56 $",
        "ASTE DEL TESORO USA — note e bond, prossimi 7 giorni (TreasuryDirect)", "  nessuna asta annunciata",
        "CREDITO — i CDS dei tuoi nomi: rincaro improvviso (settimana)", "  nessun evento sui 2 nomi",
        "DOVE STA OGNI POSIZIONE (livelli misurati — la decisione resta sul tuo grafico)",
        "  AAA     10,00 · -5,63% nell'ultima seduta", "MACRO — i canali che toccano QUESTO libro (1 voce in finestra)",
        "  [16/10] Fed holds rates", "-" * 66, "Prezzi: stockanalysis.com, ultima barra 2026-10-16."],
    "schede_progetto": [
        "Dati del progetto: run della pipeline 2026-10-18T22:52:13Z (6,6 ore fa).",
        "CDS a 5 anni (richiesta del CEO del 17/10/2026) — ICE Clear Credit", "  CDX IG 64 pb",
        "SALUTE DEL CREDITO (richiesta del CEO del 18/10/2026)", "SEGNALI DEL CREDITO — eventi (si muovono coi prezzi): nessuno",
        "BTP-V28 [POSIZIONE, titolo di Stato] — CDS 5 anni 64 pb",
        # v506 — le vendite allo scoperto: il blocco in testa e la riga «short:» di ogni nome
        "VENDITE ALLO SCOPERTO — le posizioni corte APERTE di ogni nome (FINRA, short interest consolidato)",
        "  regolamento del 30/09/2026, pubblicato il 09/10/2026 · prossimo: regolamento del 15/10/2026, pubblicazione il "
        "26/10/2026 (calendario FINRA)", "  quota alta (da 10% del flottante): BBB 21,0%",
        "  POSIZIONI", "    BBB 21,0% (molto alta) · 3,9 giorni", "    AAA 2,3% (bassa) · 1,1 giorni",
        "  SORVEGLIATI", "    WWW 1,0% (bassa) · 2,0 giorni",
        # v514 — flottante e diluizione: il blocco in testa e la riga «flottante:» di ogni nome
        "FLOTTANTE E DILUIZIONE — le azioni in circolazione dai bilanci trimestrali (per data), il flottante e quanto ne "
        "gira a seduta (v514)", "  diluizione forte sull'anno: BBB +20,0% (in posizione)", "",
        "AAA [POSIZIONE] Alfa Inc. — prezzo pipeline del 2026-10-16",
        "  valutazione: P/E ultimi 12 mesi 10,0× · PEG sull'esercizio prossimo 0,50 (P/E 10,0× sul consenso)",
        "  rendimento del capitale (12 mesi al 30/06/2026): ROIC 20,0% · ROE 30,0%",
        "  short: posizioni corte aperte al 30/09/2026 (FINRA) · 2,3% del flottante (bassa)",
        "  flottante: azioni in circolazione al 30/06/2026: 100,0 milioni di azioni · +1,0% sull'anno",
        "  CDS 5 anni: NESSUN CDS compensato a ICE", "  solidita': PATRIMONIALE: FORTE", "  Altman Z'' 5,00: zona di SICUREZZA",
        "  debito: debito finanziario 1,0 mld USD", "",
        "BBB [POSIZIONE] Beta Inc. — prezzo pipeline del 2026-10-16", "  valutazione: utile NEGATIVO",
        "  rendimento del capitale (12 mesi al 30/06/2026): ROIC -5,0% · ROE n.d. (patrimonio degli azionisti negativo)",
        "  short: posizioni corte aperte al 30/09/2026 (FINRA) · 21,0% del flottante (molto alta)",
        "  flottante: azioni in circolazione al 30/06/2026: 120,0 milioni di azioni · +20,0% sull'anno",
        "  CDS 5 anni 900 pb",
        "  solidita': PATRIMONIALE: DEBOLE", "  Altman Z'' -1,00: zona di PERICOLO", "  debito: debito finanziario 2,0 mld USD", "",
        "WWW [SORVEGLIATO] Www Corp. — prezzo pipeline del 2026-10-16", "  valutazione: P/E 20×",
        "  rendimento del capitale (12 mesi al 30/06/2026): ROIC 10,0% · ROE 12,0%",
        "  short: posizioni corte aperte al 30/09/2026 (FINRA) · 1,0% del flottante (bassa)",
        "  flottante: azioni in circolazione al 30/06/2026: 50,0 milioni di azioni · -3,0% sull'anno",
        "  CDS 5 anni: NESSUN CDS", "  solidita': lettura non significativa", "  Altman: NON APPLICABILE",
        "  debito: lettura non significativa"],
    "rotazione": [
        "CANDIDATI PER SETTORE — prezzi di oggi", "■ XLE Energia — IN TENDENZA · 1m +5,8%",
        "   XOM (Exxon Mobil, 5% dell'ETF) 178,98 · 1m +9,6%", "",
        "WATCHLIST DEL LIBRO E INGRESSI — 1 nomi", "   prezzi di oggi (stockanalysis.com)",
        "■ CANDIDATI — zona, pendenza e correlazione soddisfatte — 1",
        "   WWW    30,00 · CANDIDATO · DIVERSIFICA (corr +0,40) · 1m +6,3%",
        "      ingresso: prezzo DENTRO la zona 28,00-31,00", "      struttura delle oscillazioni (ultimo anno) — RIALZISTA",
        "      oscillatori (seduta del 2026-10-16): RSI 14 60,0 — NELLA NORMA",
        "      supporto e accumulo: 0 condizioni su 4 — no sul pavimento",
        "      stagionalita' del titolo (storico mensile della pipeline): ottobre media -0,5%",
        "      pavimenti (LIBRO.md §1bis, decisione del CEO del 15/10/2026) — minimi di oscillazione",
        "         1) 28,50 (-5%) · 1 tocco → ordine con limite 28,50 · stop 27,00",
        "      VWAP dai conti 29,00 — conti del 29/07/2026", "      lettura a 5 anni — dal 2021-10-18 · 261 settimane concluse",
        "      volumi (0 = minimo dell'anno, 100 = massimo, 50 = norma): seduta conclusa 32/100 · target analisti (pipeline) "
        "mediana 35,00 · beta S&P 500 1,20 (R2 0,50, 250 sedute) · volatilita' annua 30%",
        "      valutazione: P/E 20×",
        "      rendimento del capitale (12 mesi al 30/06/2026): ROIC 10,0% · ROE 12,0%",
        "      tenuta se fosse in portafoglio (LIBRO.md §1sexies): EVIDENZA CONTRARIA FORTE — un ingresso qui e' speculativo, "
        "CONTRO l'evidenza: ammesso, e si dichiara tale", "",
        "CALENDARIO FISCALE DI FINE ANNO — fuori finestra: si accende da ottobre a gennaio (decisione del 25/10/2026)", "",
        "NOTIZIE ULTIMISSIME — TUTTI I SORVEGLIATI", "  WWW — candidato · prezzo dentro la zona d'ingresso",
        "      [WWW] 19/10 01:00 Titolo tre", "", "PIANO PER LA LIQUIDITÀ — 45.000 € dichiarati in LIBRO.md",
        "■ OPERABILI ADESSO — 1", "    WWW (watchlist) 30,00 · DIVERSIFICA (corr +0,40) · per 5.000 €: volatilità -1,10 punti",
        "    XOM (candidato di settore, XLE Energia) 178,98 · DIVERSIFICA (corr -0,39)",
        "■ SENZA LIVELLO OGGI — zona vuota o non misurabile — 2", "    WWW (zona vuota) · ZZZ (non misurabile)"],
    "posizionamento": [
        "POSIZIONAMENTO — 19/10/2026 07:29 ora italiana", "PUT/CALL DI MERCATO — CBOE", "  seduta del 16/10/2026 · azioni 0,65",
        "SCADENZE DELLE OPZIONI — le date che la borsa LISTA", "  prossima mensile: 20/11/2026",
        "OPZIONI SULLE POSIZIONI — catene complete CBOE", "  AAA — prezzo 10,00 · volatilita' implicita a 30 giorni 59,3%",
        "    put/call: volumi 0,89", "  BBB — prezzo 5,00 · volatilita' implicita a 30 giorni 89,5%", "    put/call: volumi 1,60",
        "  movimento implicito = prezzo dello straddle diviso il prezzo", "GAMMA DEI DEALER (GEX) — stima",
        "  AAA 10,00 · gamma netta -100 mln $ per 1% (NEGATIVA)", "  SPY 763,25 · gamma netta -11,95 mld $ per 1% (NEGATIVA)",
        "DARK POOL — vendite allo scoperto sui mercati fuori borsa", "  AAA: DPI 49,1% il 16/10 (49° percentile dell'anno)",
        "  WWW: DPI 53,1% il 16/10 (88° percentile dell'anno)", "GRANDI OPERATORI — CFTC, Traders in Financial Futures",
        "  Nasdaq-100: fondi a leva -10%", "BITCOIN DALL'ULTIMA CHIUSURA USA — il bitcoin scambia anche di notte",
        "  MSTR: sensibilita' 1,5",
        # v517 — WallStreetBets: il blocco e la riga di un nome (copiata nella sua scheda)
        "WALLSTREETBETS — l'attenzione dei piccoli investitori (ApeWisdom su r/wallstreetbets)",
        "  AAA   [in posizione] 3° · 120 menzioni (24 ore prima: 40)"],
    "indici": ["INDICI — S&P 500 e Nasdaq-100 (decisione del CEO del 17/10/2026)",
               "VALUTAZIONE — ogni multiplo con la storia DELLA SUA fonte", "  S&P 500 prospettico 22,0×",
               # v510 — il Fear & Greed: il registro lo cerca nella sezione degli indici (la richiesta del 24/10)
               "SENTIMENT — CNN Fear & Greed, dalla pipeline: il composito della CNN su 0-100, non una misura nostra",
               "  Fear & Greed (CNN): 21 su 100, giudizio della fonte «paura estrema» · rilevazione del 23/10/2026",
               # v511 — la stagionalita' del Nasdaq-100 negli anni dello stesso ciclo presidenziale
               "STAGIONALITA' DEL NASDAQ-100 — storico mensile della pipeline: una media su N anni, non una previsione",
               "  ottobre: media +1,7% su 40 anni (1986-2025)",
               "TENDENZA — gli ETF SPY e QQQ"],
    "concorrenti": ["CONCORRENTI E QUOTE DI MERCATO (richiesta del CEO del 18/10/2026)", "", "AAA [POSIZIONE] Alfa",
                    "  mercato: acceleratori", "     Alfa ◀ 70%", "", "BBB [POSIZIONE] Beta", "  mercato: cloud", "",
                    "SENZA REGISTRO (concorrenti e quote non ancora cercati): sorvegliati 1: WWW",
                    "letture: 0 nuove in questo giro"],
    # v540 — le tesi: un blocco solo, nella sua sezione
    "tesi": ["TESI (v540) — tre condizioni e tre segnali per posizione (LIBRO.md §1novodecies)",
             "  NVDA: 2 su 2 misurabili rispettate · 1 da leggere ai conti"],
    # v539 — il giudizio alla cieca: un blocco solo, nella sua sezione
    "cieca": ["GIUDIZIO ALLA CIECA (v539) — il pregiudizio del conflitto misurato: il verdetto col nome contro quello alla cieca",
              "  1 giri svelati, 14 nomi giudicati alla cieca"],
    # v536 — le previsioni: un blocco solo, nella sua sezione
    "previsioni": ["PREVISIONI (v536) — 06/11/2026 17:00 ora italiana · eccezione MISURATA alla regola 1 (CEO, 03/11/2026)",
                   "  236 previsioni di oggi da 5 moduli su 5"],
    # v533 — il laboratorio in tre righe: un blocco solo, nella sua sezione
    "laboratorio": ["LABORATORIO IN TRE RIGHE (v533) — 03/11/2026 14:29 ora italiana · il dettaglio: python3 scripts/laboratorio.py",
                    "  giorni peggiori: nel 5% dei giorni peggiori dell'ultimo anno il portafoglio di oggi ha perso in media 6,3% al giorno"],
    # v528 — la pagina statistica: un blocco solo, nella sua sezione
    "statistica": ["PAGINA STATISTICA (v528) — per ogni posizione lo stato di oggi e i casi simili, contro la BASE",
                   "  AAA   seduta normale, tendenza intatta · 100 casi su 10 titoli · a 60 +5,0% → come la base"],
    # v524 — la sintesi operativa: un blocco solo, che va nella sua sezione in testa alla scheda
    "sintesi": ["SINTESI OPERATIVA (v524) — 31/10/2026 21:24 ora italiana · ultima seduta conclusa 30/10/2026", "",
                "1 · IL REGIME — sei famiglie", "  🟢 CRESCITA E UTILI — favorevole", "      utili +30,2%",
                # v526 — il rischio degli eventi: la richiesta [rischio_eventi] la cerca per riga
                "5 · IL RISCHIO DEGLI EVENTI — i conti delle posizioni nei prossimi 21 giorni",
                "  03/11 fra 2 giorni · AAA 20,0% dell'azionario · ±10,0% fino alla scadenza del 06/11 → ±2.000 $"],
    # v518 — lo stato del sistema, l'ultimo strumento del giro: tutte le sue intestazioni stanno nel catalogo
    "stato_sistema": ["STATO DEL SISTEMA — 30/10/2026 18:22 ora italiana",
                      "  esito: 1 punto da guardare (le righe con ⚠) · 1 domanda aperta al CEO", "",
                      "CODICE — main, i test, i file non committati", "  HEAD fc9af23 = origin/main", "",
                      "PIPELINE SU GITHUB — dipendenza esterna", "  ⚠ fonte NON letta nell'ultimo run: cds_ice", "",
                      "DATI DI QUESTO GIRO — letti qui, alla fonte", "  serie macro (fonti_dirette.py): letta", "",
                      "DIPENDENZE DA GITHUB CHE RESTANO — con la sua data", "  prezzo del BTP: 30/10 17:29", "",
                      "COERENZA DEL LIBRO — le copie confrontate", "  coincidono", "",
                      "DOMANDE APERTE AL CEO — memoria/LIBRO.md §1undecies", "  GOOGL: la seduta"],
}
def _es505(uscite=None, codici=None):
    u = dict(_U505, **(uscite or {}))
    return [{"etichetta": k, "argv": ["python3", f"scripts/{k.replace('_esteso', '')}.py"] + (["--esteso"] if k.endswith("_esteso") else []),
             "codice": (codici or {}).get(k, 0), "uscita": "\n".join(u[k]), "errore": ""} for k in u]
_r505 = SC.raccogli(_es505(), set(_POS505 + _SORV505))
_in505 = _Cnt505(x for k in _U505 for x in _U505[k] if x.strip() and not SC.decorativa(x))
_fuori505 = _Cnt505()
for _v in _r505.sezioni.values():
    _fuori505.update(_v)
for _d in _r505.schede.values():
    for _bl in _d.values():
        for _b in _bl:
            _fuori505.update(_b)
_perse505 = [x for x, k in _in505.items() if _fuori505[x] < k]
check("v505 CONSERVAZIONE: ogni riga stampata dagli strumenti finisce nella scheda — nella sua sezione o nella scheda del "
      "suo nome — e le sole righe di decorazione («====», «----») restano fuori: " + str(_perse505[:5]),
      not _perse505 and _r505.righe_lette == sum(_in505.values()) and not _r505.fuori_catalogo)

_aaa505 = _r505.schede["AAA"]["tenuta"][0]
check("v505 SPOSTA: il blocco di AAA nella TENUTA va nella sua scheda con tutte le righe piu' rientrate; nella sezione resta "
      "la sola riga d'apertura come sommario, e il blocco di BBB comincia dove comincia la sua riga",
      _aaa505[0] == "  AAA   IN OSSERVAZIONE · peso 60,0%" and _aaa505[-1] == "      VWAP dai conti 10,50 — conti del 11/08/2026"
      and len(_aaa505) == 9 and "  AAA   IN OSSERVAZIONE · peso 60,0%" in _r505.sezioni["tenuta"]
      and "      contro: macro ACCESA" not in _r505.sezioni["tenuta"]
      and _r505.schede["BBB"]["tenuta"][0][0] == "  BBB   CONFLITTO — DA VALUTARE · peso 40,0%")
check("v505 un nome si riconosce SOLO dentro il blocco che lo prevede: la riga di BBB fra le decisioni RIMANDATE resta li', "
      "e la cronaca di mercato (un nome che non e' del libro) resta nella sezione delle notizie",
      "  BBB — l'uscita: in pari" in _r505.sezioni["decisioni"] and "rimandate" not in _r505.schede["BBB"]
      and "  CRONACA DI MERCATO — 1 voce nel feed di almeno 3 nomi" in _r505.sezioni["notizie_posizioni"]
      and "      [AAA,BBB,CCC] 17/10 13:50 Stocks fall" in _r505.sezioni["notizie_posizioni"])
check("v505 COPIA: le righe delle tabelle (dark pool, gamma, prezzo esteso, peso e rischio, piano) restano nella loro "
      "tabella E si copiano nella scheda del nome; un ticker fuori dal libro (SPY, QQQ, XOM) resta solo nella tabella",
      "  AAA: DPI 49,1% il 16/10 (49° percentile dell'anno)" in _r505.sezioni["dark_pool"]
      and _r505.schede["AAA"]["dark_pool"] == [["  AAA: DPI 49,1% il 16/10 (49° percentile dell'anno)"]]
      and "  SPY 763,25 · gamma netta -11,95 mld $ per 1% (NEGATIVA)" in _r505.sezioni["gamma"]
      and "SPY" not in _r505.schede and "QQQ" not in _r505.schede and "XOM" not in _r505.schede
      and _r505.schede["BBB"]["premarket"] == [["  BBB   non quotato fuori sessione"]]
      and _r505.schede["WWW"]["mossi"] == [["  WWW    seduta del 2026-10-16: escursione 10,20% = 2,8x",
                                            "         SMA20 -1,2 ATR · supporto 20s 28,00"]])
check("v505 una riga che elenca PIU' nomi («WWW (zona vuota) · ZZZ (non misurabile)») non si attribuisce al primo: resta "
      "nella tabella del piano, e la scheda di WWW porta solo la sua riga",
      _r505.schede["WWW"]["liquidita"] == [["    WWW (watchlist) 30,00 · DIVERSIFICA (corr +0,40) · per 5.000 €: volatilità -1,10 punti"]]
      and "    WWW (zona vuota) · ZZZ (non misurabile)" in _r505.sezioni["liquidita"])
check("v505 i blocchi a colonna 0 (schede del progetto, concorrenti) vanno nelle schede dei nomi e la sezione dello strumento "
      "li elenca in un rimando; la riga del BTP (la Repubblica Italiana) resta nella sezione dei CDS; il gruppo della "
      "watchlist accompagna il nome",
      _r505.rimandi.get("schede_testa") == ["AAA", "BBB", "WWW"] and _r505.rimandi.get("concorrenti") == ["AAA", "BBB"]
      and "BTP-V28 [POSIZIONE, titolo di Stato] — CDS 5 anni 64 pb" in _r505.sezioni["cds"]
      and _r505.schede["WWW"]["schede"][0][-1] == "  debito: lettura non significativa"
      and _r505.gruppi.get("WWW") == "CANDIDATI"
      and "SENZA REGISTRO (concorrenti e quote non ancora cercati): sorvegliati 1: WWW" in _r505.sezioni["concorrenti"])

# --- 4. la copertura delle richieste, sullo stato costruito ---
_cop505 = SC.copertura(_r505, _reg505, _POS505, _SORV505, "pre-market")
check("v505 copertura: sullo stato costruito ogni richiesta e' presente, una regola o un giudizio — tranne la gamma, che "
      "manca a BBB e lo dice per nome («parziale», non «presente»): "
      + str({k: c["stato"] for k, c in _cop505.items() if c["stato"] not in ("presente", "regola", "giudizio")}),
      set(_cop505) == set(_chiavi505) and _cop505["gamma"]["stato"] == "parziale"
      and any("1 su 2 — mancano: BBB" in x for x in _cop505["gamma"]["conteggi"])
      and all(c["stato"] in ("presente", "regola", "giudizio") for k, c in _cop505.items() if k != "gamma")
      and _cop505["memorie"]["stato"] == "regola" and _cop505["ordine_interesse"]["stato"] == "giudizio")
check("v505 il prezzo esteso esiste solo prima dell'apertura e dopo la chiusura: in seduta la richiesta e' «non in questa "
      "fase», non ASSENTE",
      SC.copertura(_r505, _reg505, _POS505, _SORV505, "seduta")["premarket"]["stato"] == "non in questa fase")
_r505f = SC.raccogli(_es505({"posizionamento": []}, {"posizionamento": 1}), set(_POS505 + _SORV505))
_cop505f = SC.copertura(_r505f, _reg505, _POS505, _SORV505, "pre-market")
check("v505 uno strumento FALLITO: le sue richieste sono ASSENTI e la ragione dice NON DISPONIBILE — strumento fallito, "
      "non «nessuna riga»: " + str(_cop505f["cftc"]["perche"]),
      all(_cop505f[k]["stato"] == "ASSENTE" for k in ("opzioni", "cftc", "bitcoin", "dark_pool", "gamma"))
      and "strumento fallito (posizionamento)" in " ".join(_cop505f["cftc"]["perche"]) and _r505f.falliti)
_r505m = SC.raccogli(_es505({"posizionamento": [x for x in _U505["posizionamento"] if "GRANDI OPERATORI" not in x
                                                and "fondi a leva" not in x]}), set(_POS505 + _SORV505))
_cop505m = SC.copertura(_r505m, _reg505, _POS505, _SORV505, "pre-market")
check("v505 un blocco che lo strumento non ha stampato, a strumento riuscito: la richiesta e' ASSENTE con «nessuna riga "
      "nelle uscite di oggi»",
      _cop505m["cftc"]["stato"] == "ASSENTE" and "nessuna riga nelle uscite di oggi" in " ".join(_cop505m["cftc"]["perche"])
      and _cop505m["bitcoin"]["stato"] == "presente")
_r505v = SC.raccogli(_es505({k: [x for x in v if "VWAP dai conti" not in x] for k, v in _U505.items()}),
                     set(_POS505 + _SORV505))
_cop505v = SC.copertura(_r505v, _reg505, _POS505, _SORV505, "pre-market")
check("v505 una richiesta che vive DENTRO i blocchi per nome e che nessun nome porta piu' (il VWAP tolto dalle righe): "
      "ASSENTE, coi nomi attesi contati — e il riepilogo esce 1 e la nomina",
      _cop505v["vwap"]["stato"] == "ASSENTE" and any("0 su 2" in x for x in _cop505v["vwap"]["conteggi"])
      and SC.sommario(_cop505v, _r505v, "x.md")[1] == 1
      and any("RICHIESTA SENZA RIGHE OGGI: vwap" in x for x in SC.sommario(_cop505v, _r505v, "x.md")[0])
      and SC.sommario(_cop505, _r505, "x.md")[1] == 0)
_r505l = SC.raccogli(_es505({"numeri_libro": [x for x in _U505["numeri_libro"] if not x.strip().startswith("leva:")]}),
                     set(_POS505 + _SORV505))
check("v505 la variazione annua della leva vive DENTRO il semaforo: senza la sua riga la richiesta e' ASSENTE anche se il "
      "semaforo c'e'",
      SC.copertura(_r505l, _reg505, _POS505, _SORV505, "pre-market")["leva"]["stato"] == "ASSENTE"
      and _cop505["leva"]["stato"] == "presente")
_r505u = SC.raccogli(_es505({"rotazione": _U505["rotazione"] + ["NUOVO BLOCCO MISTERIOSO — una riga che nessuno conosce",
                                                               "  il suo contenuto"]}), set(_POS505 + _SORV505))
check("v505 un blocco che il catalogo non conosce: resta dove lo strumento l'ha stampato (nessuna riga persa) e si "
      "DICHIARA fuori catalogo, nella scheda e nel riepilogo",
      _r505u.fuori_catalogo == [("rotazione", "NUOVO BLOCCO MISTERIOSO — una riga che nessuno conosce")]
      and "  il suo contenuto" in _r505u.sezioni["liquidita"]
      and any("fuori catalogo" in x for x in SC.sommario(SC.copertura(_r505u, _reg505, _POS505, _SORV505, "pre-market"),
                                                         _r505u, "x.md")[0]))
check("v505 GOOGL ha una lettera in piu': numeri_libro scrive f\"  {tk:5} ...\" e dopo un ticker di cinque lettere resta UNO "
      "spazio solo — il nome si riconosce dalla parola che segue, non dall'incolonnamento",
      "GOOGL" in SC.raccogli(_es505({"numeri_libro": ["BILANCIO EVIDENZA POSIZIONI — x", "  GOOGL IN OSSERVAZIONE · peso 5,0%",
                                                       "      contro: nessuna"]}), {"GOOGL"}).schede)

# --- 5. la resa: Markdown inerte, rientri come annidamento, e nessuna riga persa nella resa ---
check("v505 Markdown inerte: asterischi, trattini bassi, dollari, parentesi quadre, barre, maggiore/minore, cancelletti e "
      "tilde restano caratteri; una riga che comincia con «1)» o «- » non diventa un elenco",
      SC.md_testo("*a* _b_ $5 [x] | <y> #z ~w") == r"\*a\* \_b\_ \$5 \[x\] \| \<y\> \#z \~w"
      and SC.md_testo("1) 28,50 (-5%)") == r"1\) 28,50 (-5%)" and SC.md_testo("- meno") == r"\- meno"
      and SC.md_elenco(["A", "  b", "      c", "  d"]) == ["- A", "  - b", "    - c", "  - d"])
_md505, _c505, _rr505, _ = SC.genera(_es505(), fase="pre-market", quando="19/10/2026 07:29 ora italiana",
                                     posizioni=_POS505, sorvegliati=_SORV505)
_mancanti505 = [x for x in _in505 if SC.md_testo(x) not in _md505]
check("v505 la resa porta ogni riga (resa inerte) e l'indice con ogni voce del registro: " + str(_mancanti505[:3]),
      not _mancanti505 and all(f"**{k}**" in _md505 for k in _chiavi505)
      and "## Le schede per nome" in _md505 and "#### AAA — in portafoglio" in _md505
      and "#### WWW — sorvegliato · CANDIDATI" in _md505 and _md505.index("#### AAA") < _md505.index("#### WWW"))

# --- 6. il collegamento con analisi.py: la stampa del giro e la sua rilettura, la scrittura, il codice d'uscita ---
_esan505 = [dict(e, argv=[sys.executable, str(AN.RADICE / "scripts" / e["argv"][1].split("/")[-1])] + e["argv"][2:],
                 secondi=1) for e in _es505()]
_stampa505, _ = AN.resa(_esan505, "CHECKLIST",
                        "ANALISI DEL LIBRO — 19/10/2026 07:29 ora italiana · New York 01:29 · fase: PRE-MARKET · 8 strumenti")
_riletti505 = SC.esiti_da_testo(_stampa505)
check("v505 collegamento con analisi.py: la sua stampa si rilegge — stessi strumenti, stessi codici, stesse uscite — e la "
      "testa da' data e fase (la scheda si rifa' da un giro salvato con --da)",
      [SC.chiave_strumento(e["argv"]) for e in _riletti505] == list(_U505)
      and all(a["uscita"].strip() == "\n".join(_U505[k]).strip() for a, k in zip(_riletti505, _U505))
      and SC.testa_da_testo(_stampa505) == ("19/10/2026 07:29", "pre-market"))
with _tmp505.TemporaryDirectory() as _d505:
    _p505 = Path(_d505) / "scheda.md"
    _ri505, _co505, _pp505 = AN.scrivi_scheda(_esan505, "pre-market", _dt474(2026, 10, 19, 1, 29, tzinfo=_NY474), _p505)
    _scritta505 = _p505.exists() and "# Scheda completa dell'analisi — 19/10/2026 07:29" in _p505.read_text(encoding="utf-8")
try:                       # se la funzione sollevasse, il check deve cadere col suo nome, non far morire la suite (v407)
    _ko505 = AN.scrivi_scheda(None, "pre-market", _dt474(2026, 10, 19, 1, 29, tzinfo=_NY474), "/nonesiste/x.md")
except Exception as _e505:
    _ko505 = ([f"ECCEZIONE {type(_e505).__name__}"], 0, None)
check("v505 analisi.py scrive la scheda e il suo riepilogo; una scheda che non si scrive NON solleva: si dichiara ed esce 1",
      _scritta505 and _pp505 == _p505 and _ri505 and _ri505[0].startswith("SCHEDA COMPLETA")
      and _ko505[1] == 1 and _ko505[0][0].startswith("⚠ SCHEDA COMPLETA NON SCRITTA"))
check("v505 il codice d'uscita del comando unico porta quello della scheda, e il riepilogo sta PRIMA della checklist",
      AN.resa(_esan505, "CL", scheda_righe=["SCHEDA COMPLETA x"], scheda_codice=1)[1] == 1
      and AN.resa(_esan505, "CL", scheda_righe=["SCHEDA COMPLETA x"], scheda_codice=0)[1] == 0
      and AN.resa(_esan505, "CL", scheda_righe=["SCHEDA COMPLETA x"])[0].index("SCHEDA COMPLETA x")
      < AN.resa(_esan505, "CL", scheda_righe=["SCHEDA COMPLETA x"])[0].index("CHECKLIST DELLA RISPOSTA"))
_main505 = _corpo_di((Path(__file__).resolve().parent / "analisi.py").read_text(encoding="utf-8"), "main")
check("v505 collegamento in main: il giro scrive la scheda e passa riepilogo e codice alla resa",
      "scrivi_scheda(esiti, f, adesso)" in _main505 and "scheda_righe=sc_righe" in _main505
      and "scheda_codice=sc_codice" in _main505)

# --- 7. il formato e il censimento ---
_fa505 = (Path(__file__).resolve().parent.parent / "memoria" / "FORMATO_ANALISI.md").read_text(encoding="utf-8")
_cl505 = AN.checklist() or ""
check("v505 il formato: la risposta in due parti (chat e scheda), la regola di consegna stampata nella checklist, e il "
      "registro con le chiavi; /aggiorna dichiara scheda.py fuori con la sua ragione (v387)",
      "**Dal 19/10 la risposta ha DUE parti**" in _fa505 and "**La SCHEDA COMPLETA si manda SEMPRE come allegato**" in _cl505
      and "- `[scheda]` la SCHEDA COMPLETA di ogni analisi" in _fa505
      and "`scripts/scheda.py` resta **fuori**" in (Path(__file__).resolve().parent.parent / ".claude" / "commands"
                                                    / "aggiorna.md").read_text(encoding="utf-8"))

# --- 8. la lettura a 5 anni: il rialzo da misurare deve cominciare dentro la finestra (DIS, NKE, PFE il 19/10) ---
_pfe505 = [41 + 20.7 * i / 40 for i in range(41)] + [61.7 - 32.1 * i / 1258 for i in range(1, 1259)]
_l505p = ROT.lettura_5anni(_serie492(_pfe505), 29.58, _DOPO492)
_t505p = "\n".join(ROT.righe_5anni(_l505p))
check("v505 se la finestra di cinque anni si apre GIA' al livello da cui sale il rialzo verso il massimo, quel rialzo e' "
      "cominciato prima e la sua base non si vede: la quota restituita e' n.d. e si dice perche' — non «155%»",
      _l505p["breve"] is False and _l505p["rialzo"]["censurato"] is True and _l505p["rialzo"]["restituito_pct"] is None
      and "rialzo restituito n.d. (la finestra si apre gia' al livello" in _t505p and "restituito il" not in _t505p, _t505p[-400:])
_dis505 = ([172 - 3.85 * i / 9 for i in range(10)] + [168.15 + 11.1 * i / 6 for i in range(1, 7)]
           + [179.25 - 68.66 * i / 1284 for i in range(1, 1285)])
_l505d = ROT.lettura_5anni(_serie492(_dis505), 110.59, _DOPO492)
_t505d = "\n".join(ROT.righe_5anni(_l505d))
check("v505 oltre il 100% una percentuale non dice piu' quanto (DIS il 19/10: «619%» di un rialzo di dieci giorni): la riga "
      "dice che e' restituito tutto, e di quanto il prezzo sta sotto il punto di partenza — la grandezza che il numero "
      "nascondeva",
      _l505d["rialzo"]["censurato"] is False and _l505d["rialzo"]["restituito_pct"] > 400
      and "l'ha restituito tutto, e oltre il punto di partenza (il prezzo ne dista -33,6%)" in _t505d
      and "%" not in _t505d.split("l'ha restituito tutto")[0][-40:], _t505d[-400:])
_breve505 = ROT.lettura_5anni(_serie492([41 + 20.7 * i / 40 for i in range(41)] + [61.7 - 32.1 * i / 600 for i in range(1, 601)],
                                        inizio="2024-01-02"), 29.58, _DOPO492)
check("v505 su un titolo quotato da meno di cinque anni il primo prezzo E' un punto di partenza vero: il rialzo si misura",
      _breve505["breve"] is True and _breve505["rialzo"]["censurato"] is False
      and _breve505["rialzo"]["restituito_pct"] is not None)

# ============================ v506 — VENDITE ALLO SCOPERTO: la resa nelle schede ============================
# Il CEO, 19/10/2026: "Analizza anche azioni allo scoperto ovvero attività short in % sui titoli qualora tu non lo faccia
# già e rendila strutturale". La pipeline misura (update_data.aggiorna_short), le schede leggono: una resa sola. Lo stato
# si COSTRUISCE (v425): misure finte nel formato della pipeline, nessuna rete.
_si506 = {"stato": "misurato", "data": "2026-09-30", "q": 65_671_238, "adv": 16_795_161, "regolamenti": 24,
          "dal": "2025-10-15", "giorni": 3.91, "pct_flottante": 20.02, "pct_yahoo": 19.76,
          "var1": {"da": "2026-09-15", "pct": 5.3, "titolo_pct": -4.9},
          "var3m": {"da": "2026-06-30", "pct": 12.0, "titolo_pct": 80.3},
          "rango": 98, "min": {"q": 39_726_621, "d": "2025-10-31"}, "max": {"q": 65_671_238, "d": "2026-09-30"}}
_rs506 = SP.riga_short({"short_interest": _si506})
check("v506 la riga «short:» porta le posizioni corte APERTE con la data del regolamento, la quota del flottante con la "
      "sua banda, le azioni, i giorni per ricoprire, le due variazioni col titolo negli stessi giorni e il percentile con "
      "minimo e massimo DATATI con l'anno: " + _rs506,
      _rs506.startswith("short: posizioni corte aperte al 30/09/2026 (FINRA)")
      and "20,0% del flottante (molto alta)" in _rs506 and "65,7 milioni di azioni" in _rs506
      and "3,9 giorni di scambi per ricoprirle" in _rs506
      and "+5,3% sul regolamento precedente (dal 15/09), il titolo negli stessi giorni -4,9%" in _rs506
      and "+12,0% in tre mesi (dal 30/06), il titolo negli stessi giorni +80,3%" in _rs506
      and "98° percentile dei 24 regolamenti dell'anno (minimo 39,7 milioni di azioni il 31/10/2025, massimo 65,7 "
          "milioni di azioni il 30/09/2026)" in _rs506 and "Yahoo" not in _rs506)
check("v506 sotto un giorno di scambi si dice «meno di un giorno» col numero, mai «0,8 giorni» letto come quasi uno",
      "meno di un giorno di scambi per ricoprirle (0,78)" in SP.riga_short({"short_interest": {**_si506, "giorni": 0.78}}))
check("v506 la quota del flottante non si calcola su basi di specie diversa, e la riga dice PERCHE'",
      all(SP.FLOTTANTE_ND[k] in SP.riga_short({"short_interest": {**{x: y for x, y in _si506.items() if x != "pct_flottante"},
                                                                   "flottante_nd": k}}) for k in ("certificati", "classi", "assente"))
      and "quota del flottante non calcolabile" in SP.riga_short({"short_interest": {
          **{x: y for x, y in _si506.items() if x != "pct_flottante"}, "flottante_nd": "certificati"}}))
_y506 = {k: SP.quota_short({"pct_flottante": 7.07, "pct_yahoo": y}) for k, y in (("lontana", 2.65), ("vicina", 6.5),
                                                                                  ("sopra", 9.0))}
check("v506 due rese della stessa quota che NON coincidono si dichiarano (SPCX: 7,1% contro il 2,6% di Yahoo), e quando "
      "coincidono entro la tolleranza no — nei due versi: " + str(_y506),
      "Yahoo ne pubblica il 2,6%" in _y506["lontana"] and "Yahoo" not in _y506["vicina"]
      and "Yahoo ne pubblica il 9,0%" in _y506["sopra"])
check("v506 le bande della quota (convenzione): sotto 5 bassa, da 5 moderata, da 10 alta, da 20 molto alta — e il segno "
      "si mette sul valore arrotondato (nessun «-0,0»)",
      [SP.banda_short(x) for x in (4.99, 5.0, 9.99, 10.0, 19.99, 20.0, 45.0)]
      == ["bassa", "moderata", "moderata", "alta", "alta", "molto alta", "molto alta"]
      and SP._sg1(-0.04) == "0,0" and SP._sg1(0.04) == "0,0" and SP._sg1(-1.26) == "-1,3" and SP._sg1(2) == "+2,0")
_tg506 = SP.riga_short({"short_interest": {**_si506, "regolamenti": 8, "rango": None, "rango_min": 12,
                                           "tagli": [{"motivo": "nome", "dal": "2026-06-15",
                                                      "prima": "The SPAC and New Issue ETF"}], "riportato": True}})
check("v506 i tagli della serie si dichiarano (il simbolo riusato col nome di prima), il percentile assente dice quanti "
      "regolamenti servono — la soglia arriva col dato — e un ripiego sul run precedente si dice: " + _tg506,
      "percentile dell'anno n.d. (8 regolamenti, ne servono 12)" in _tg506
      and "serie dal 15/06/2026: prima lo stesso simbolo era «The SPAC and New Issue ETF»" in _tg506
      and "misura del run precedente: FINRA non ha risposto in questo run" in _tg506)
_stati506 = {k: SP.riga_short(v) for k, v in (("snapshot", {}), ("nessuno", {"short_interest": {"stato": "nessun dato"}}),
                                              ("nonletto", {"short_interest": {"stato": "non letto"}}))}
check("v506 TRE assenze, tre frasi diverse (v406): snapshot precedente, nessun dato FINRA, NON letto — nessuna si legge "
      "«nessuno e' corto»: " + str(_stati506),
      "snapshot precedente alla v506" in _stati506["snapshot"] and "il dato che manca" in _stati506["snapshot"]
      and "FINRA non ha posizioni corte segnalate" in _stati506["nessuno"]
      and "non vuol dire «nessuno scommette contro»" in _stati506["nessuno"]
      and "NON lette" in _stati506["nonletto"] and len(set(_stati506.values())) == 3
      and all(v.startswith("short: ") for v in _stati506.values()))

# --- il blocco in testa: date, calendario, convenzioni, selezioni, tabella ---
_righe506 = {"AAA": {"short_interest": dict(_si506)},
             "BBB": {"short_interest": {**_si506, "pct_flottante": 2.3, "rango": 15, "giorni": 1.06}},
             "CCC": {"short_interest": {k: v for k, v in _si506.items() if k != "pct_flottante"} | {"flottante_nd": "classi"}},
             "WWW": {"short_interest": {**_si506, "pct_flottante": 12.8, "rango": 50}},
             "ZZZ": {"short_interest": {"stato": "nessun dato"}}}
_meta506 = {"short_interest": {"regolamento": "2026-09-30", "pubblicato": "2026-10-09", "letto": True,
                               "prossimo": {"regolamento": "2026-10-15", "pubblicazione": "2026-10-26"},
                               "calendario": "letto"}}
_b506 = "\n".join(SP.blocco_short(_righe506, ["BBB", "AAA", "CCC"], ["ZZZ", "WWW"], _meta506))
_pos506 = [_b506.find(x) for x in ("  POSIZIONI", "    AAA ", "    BBB ", "    CCC ", "  SORVEGLIATI", "    WWW ", "    ZZZ ")]
check("v506 il blocco in testa: regolamento, pubblicazione e prossimo dal calendario FINRA; le bande dichiarate come "
      "convenzione; il flusso giornaliero rimandato al DPI; quota alta e vicine al massimo dell'anno; la tabella per "
      "gruppo, dalla quota piu' alta e coi n.d. in fondo: " + _b506[:600],
      _b506.startswith("VENDITE ALLO SCOPERTO")
      and "regolamento del 30/09/2026, pubblicato il 09/10/2026 · prossimo: regolamento del 15/10/2026, pubblicazione il "
          "26/10/2026 (calendario FINRA)" in _b506
      and "una convenzione del mestiere, non un dato" in _b506 and "è il DPI del blocco DARK POOL" in _b506
      and "quota alta (da 10% del flottante): AAA 20,0% · WWW 12,8%" in _b506
      and "vicine al massimo del proprio anno (dal 90° percentile dei regolamenti): AAA 98°" in _b506
      and all(p >= 0 for p in _pos506) and _pos506 == sorted(_pos506)
      and "    ZZZ nessun dato FINRA nell'ultimo anno" in _b506 and "    CCC quota n.d." in _b506)
_b506c = "\n".join(SP.blocco_short(_righe506, ["AAA"], [], {"short_interest": {**_meta506["short_interest"],
                                                                                "prossimo": None, "calendario": "non letto",
                                                                                "letto": False, "errore": "HTTP 500"}}))
_b506d = "\n".join(SP.blocco_short(_righe506, ["AAA"], [], {"short_interest": {**_meta506["short_interest"], "prossimo": None}}))
check("v506 senza calendario la prossima pubblicazione e' «dato non disponibile» col perche' (non letto, o oltre il "
      "calendario pubblicato) — mai una data stimata (v396) — e un FINRA non letto si dichiara in testa",
      "prossima pubblicazione: dato non disponibile (calendario FINRA non letto in questo run)" in _b506c
      and "⚠ FINRA non letto in questo run (HTTP 500): vale la misura del run precedente" in _b506c
      and "prossima pubblicazione: dato non disponibile (oltre il calendario che FINRA ha pubblicato)" in _b506d)
check("v506 uno snapshot senza il blocco della pipeline lo DICE, invece di stampare una tabella vuota",
      "snapshot precedente alla v506" in "\n".join(SP.blocco_short(_righe506, ["AAA"], [], {})))

# --- una resa sola, e il collegamento ESEGUITO ---
_src506 = Path(__file__).with_name("schede_progetto.py").read_text(encoding="utf-8")
check("v506 le schede NON ristampano la quota di Yahoo senza data ne' il flusso giornaliero (il DPI del dark pool): una "
      "resa sola della grandezza (v161, v415)",
      "short_float" not in _src506 and "short_flusso" not in _src506)
_dati506 = {"updated_at": "2026-10-23T14:02:09Z", "watchlist": [
    {"ticker": "AAA", "name": "Alfa", "price_asof": "2026-10-22", "short_interest": dict(_si506)},
    {"ticker": "WWW", "name": "Www", "price_asof": "2026-10-22", "short_interest": {"stato": "nessun dato"}}],
    "macro": dict(_meta506)}
_g506 = SP.genera(_dati506, ["AAA"], ["WWW"])
_i506 = [_g506.find(x) for x in ("VENDITE ALLO SCOPERTO", "AAA [POSIZIONE]", "WWW [SORVEGLIATO]")]
_blocchi506 = [b for b in _g506.split("\n\n") if "[POSIZIONE]" in b or "[SORVEGLIATO]" in b]
check("v506 collegamento: genera() stampa il blocco PRIMA delle schede dei nomi, e la scheda di OGNI nome ha la sua "
      "riga «short:» (anche chi non ha dati, che lo dice)",
      all(i >= 0 for i in _i506) and _i506 == sorted(_i506) and len(_blocchi506) == 2
      and all("\n  short: " in b for b in _blocchi506))
_fa506 = (_ROOT / "memoria" / "FORMATO_ANALISI.md").read_text(encoding="utf-8")
check("v506 il formato: la riga short nella voce delle schede, la lettura in coppia col titolo nella 5bis e la voce "
      "[short] nel registro, informazione e non una prova",
      "il blocco **VENDITE ALLO SCOPERTO** in testa e la riga **short** di ogni nome" in _fa506
      and "posizioni corte in aumento col titolo in salita" in _fa506.replace("\n   ", " ")
      and "- `[short]` le vendite allo scoperto di ogni posizione e sorvegliato" in _fa506)

# ============================ v507 — UNA SEDUTA SOLA PER TUTTE LE SERIE ============================
# Il 23/10/2026 alle 13:43 di New York la fonte aveva gia' la barra del giorno per QQQ, SMH, SPY, SKHY e BE e non per le
# altre sette posizioni: la fine presa da QQQ faceva cadere numeri_libro (KeyError) e con lui semaforo, salvavita,
# tenuta e ordini. Lo stato si COSTRUISCE: il fenomeno dipende dall'ora in cui gira la suite (v402, v429).
_sc507 = {"QQQ": {"2026-10-21": 1, "2026-10-22": 1, "2026-10-23": 1}, "AAA": {"2026-10-21": 1, "2026-10-22": 1},
          "BBB": {"2026-10-21": 1, "2026-10-22": 1, "2026-10-23": 1}}
_dq507, _av507 = NL.seduta_comune(_sc507, ["2026-10-21", "2026-10-22", "2026-10-23"])
check("v507 a seduta aperta le serie finiscono in giorni diversi: la fine e' l'ultima seduta che TUTTE portano, e chi va "
      "oltre si nomina con la sua data (il 23/10 alle 13:43 la fine di QQQ faceva cadere l'intero strumento): "
      + str((_dq507, _av507)),
      _dq507 == ["2026-10-21", "2026-10-22"] and _av507 == {"QQQ": "2026-10-23", "BBB": "2026-10-23"})
_pari507 = NL.seduta_comune({"QQQ": {"a": 1, "b": 1}, "AAA": {"a": 1, "b": 1}}, ["a", "b"])
_buco507 = NL.seduta_comune({"QQQ": {"a": 1, "b": 1, "c": 1}, "AAA": {"a": 1, "c": 1}}, ["a", "b", "c"])
check("v507 con le serie allineate niente cambia e nessuno si nomina; un buco nel mezzo non sposta la fine; senza una "
      "seduta comune nessuna data inventata",
      _pari507 == (["a", "b"], {}) and _buco507 == (["a", "b", "c"], {})
      and NL.seduta_comune({"QQQ": {"a": 1}, "AAA": {"b": 1}}, ["a"]) == ([], {}))
_src507 = Path(__file__).with_name("numeri_libro.py").read_text(encoding="utf-8")
_calc507 = _corpo_di(_src507, "calcola")
check("v507 collegamento: calcola prende la fine da seduta_comune, la passa alla resa, e la resa nomina chi va oltre",
      'dq, avanti = seduta_comune(S, [x["t"] for x in B["QQQ"]])' in _calc507 and '"avanti": avanti' in _calc507
      and "hanno gia' una barra piu' recente nello storico della fonte" in _src507)

# ============================ v508 — ICE A ONDATE: la resa dei CDS nelle schede, nel brief e nella regola ============================
# ICE pubblica lo stesso giorno a ondate (Asia-Pacifico, Europa, Nord America con gli indici); dal 19 al 22/10/2026 la
# pipeline teneva solo la prima. La pipeline ora porta la data di ogni nome, i giorni raccolti a meta' coi loro motivi e la
# causa vera di uno spread mancante (provati in test_update_data.py); qui la resa. Lo stato si COSTRUISCE (v425).
_mot508a = "solo l'ondata Asia-Pacifico di ICE e, ricostruiti dal data.json del run della sera, i nomi seguiti e gli indici CDX"
_mot508b = "solo l'ondata Asia-Pacifico di ICE: la sera la pipeline era caduta"
_meta508 = {**_meta497, "data": "2026-10-23", "date": {"2026-10-23": 343, "2026-10-22": 354},
            "indici": {"IG": {"serie": 47, "pb": 61.0, "data": "2026-10-22", "var": {}}},
            "storia": {"giorni": 6, "dal": "2026-10-16", "in_corso": "2026-10-23",
                       "parziali": ["2026-10-19", "2026-10-20", "2026-10-21", "2026-10-22"],
                       "parziali_motivi": {"2026-10-19": _mot508a, "2026-10-20": _mot508a, "2026-10-21": _mot508b,
                                           "2026-10-22": _mot508a},
                       "ricostruiti": {"2026-10-19": "data.json del run delle 22:46 UTC (commit 51ea54b)"}}}
_t508 = SP.riferimento_cds({"cds": _meta508})
check("v508 l'intestazione dei CDS dice che ICE pubblica per area (quante entita' per giorno), da' all'indice la sua data, "
      "nomina i giorni raccolti a meta' raggruppati per motivo con le fonti delle ricostruzioni, e il giorno in corso",
      "ultima pubblicazione letta: giorno di compensazione 23/10" in _t508
      and "343 entita' al 23/10, 354 entita' al 22/10" in _t508 and "61 pb [al 22/10]" in _t508
      and "19/10, 20/10, 22/10: " + _mot508a in _t508 and "21/10: " + _mot508b in _t508
      and "ricostruiti da: 19/10 ← data.json del run delle 22:46 UTC (commit 51ea54b)" in _t508
      and "il 23/10 e' in corso" in _t508, _t508)
_t508v = SP.riferimento_cds({"cds": {**_meta508, "storia": {**_meta508["storia"], "parziali_recenti": ["2026-10-21"],
                                                              "parziali_vecchi": 3}}})
check("v508 quando lo storico separa i giorni a meta' recenti dai vecchi, l'intestazione nomina solo i recenti (coi "
      "loro motivi) e conta i vecchi; le fonti delle ricostruzioni seguono i nominati",
      "21/10: " + _mot508b in _t508v and "19/10, 20/10, 22/10" not in _t508v and "ricostruiti da" not in _t508v
      and "piu' 3 giorni raccolti a meta' piu' vecchi" in _t508v, _t508v)
_t508b = SP.riferimento_cds({"cds": {**_meta497, "date": {"2026-10-16": 697}}})
check("v508 con una pubblicazione sola, completa, l'intestazione non parla di ondate ne' di giorni a meta'",
      "per area" not in _t508b and "raccolti a meta'" not in _t508b and "in corso" not in _t508b, _t508b)
_r508 = SP.riga_cds({"cds": {**_q497["cds"], "data": "2026-10-22", "ultima_ice": "2026-10-23"}}, _meta508)
check("v508 la riga del nome ancora al giorno prima lo dice (alle 09 UTC un nome americano e' ancora a ieri) e dice che "
      "le sue misure finiscono quel giorno; un nome al giorno nuovo non lo dice",
      "ICE ha gia' pubblicato il 23/10 per altre aree: questo nome e' ancora al 22/10" in _r508
      and "per altre aree" not in SP.riga_cds(_q497, _meta508), _r508)
_pbn508 = SP.riga_cds({"cds": {**_q497["cds"], "pb": None,
                               "pb_perche": "il giorno del prezzo (2026-10-23) non e' nello storico raccolto"}}, _meta508)
_pbt508 = SP.riga_cds({"cds": {**_q497["cds"], "pb": None}}, {**_meta508, "tasso_pct": None})
_pbx508 = SP.riga_cds({"cds": {**_q497["cds"], "pb": None}}, _meta508)
check("v508 lo spread n.d. con la causa VERA dichiarata dalla pipeline; 'mancava il tasso' solo quando il tasso manca "
      "davvero (il 23/10 la Repubblica Italiana lo diceva col tasso presente); senza causa dichiarata non se ne inventa una",
      "non e' nello storico raccolto; resta il prezzo" in _pbn508 and "mancava il tasso" not in _pbn508
      and "nel run mancava il tasso" in _pbt508 and "non dichiara perche'" in _pbx508 and "mancava il tasso" not in _pbx508,
      _pbn508 + " | " + _pbt508 + " | " + _pbx508)
_rb508 = brief.righe_credito({"stato": "ok", "eventi": [], "con_cds": ["CRWV"], "giorni": 6,
                              "servono": {"finestra5": 6, "finestra": 22}, "parziali": ["2026-10-19", "2026-10-21"]})
check("v508 il brief dice quanti giorni dello storico dei CDS sono raccolti a meta' e quali: un 'nessun evento' su giorni "
      "non letti non vuol dire 'nessun rincaro'",
      any("6 giorni (di cui 2 raccolti a meta': 19/10, 21/10" in x for x in _rb508), " | ".join(_rb508))
with tempfile.TemporaryDirectory() as _d508:
    _f508 = Path(_d508) / "data.json"
    _f508.write_text(_json.dumps({"macro": {"cds": {"storia": {"giorni": 70, "parziali": ["2026-01-01", "2026-10-20"],
                                                               "parziali_recenti": ["2026-10-20"]}}},
                                  "watchlist": [{"ticker": "CRWV", "cds": {"stato": "quotato",
                                                                           "finestra": {"stato": "storico corto", "n": 21, "servono": 22}}}]}),
                     encoding="utf-8")
    _cb508 = brief.credito_dalla_pipeline(["CRWV"], str(_f508))
check("v508 collegamento: il brief legge i giorni raccolti a meta' dal riepilogo della pipeline",
      _cb508.get("parziali") == ["2026-10-20"] and _cb508.get("giorni") == 70, str(_cb508))
_p508 = NL.prova_cds({"cds": {"stato": "quotato", "pb": 100.0, "finestra": {"stato": "storico corto", "n": 21, "giorni": 6,
                                                                            "servono": 22, "dal": "2026-10-16", "giorni_nome": 3}}})
_p508b = NL.prova_cds({"cds": {"stato": "quotato", "pb": 100.0, "finestra": {"stato": "storico corto", "n": 21, "giorni": 6,
                                                                             "servono": 22, "dal": "2026-10-16", "giorni_nome": 6}}})
check("v508 la prova del CDS non ancora in funzione dice in quanti dei giorni raccolti c'e' il nome, quando non sono tutti: "
      "un giorno raccolto a meta' conta fra i giorni dello storico, non per lui",
      "il nome in 3" in _p508["perche"] and _p508.get("in_attesa") and "il nome in" not in _p508b["perche"],
      _p508["perche"] + " | " + _p508b["perche"])

# ═══ v509 — IL CONSENSO NEGATIVO DEL CALENDARIO DI NASDAQ USCIVA GREZZO, E SI LEGGEVA POSITIVO ═══════════════
# Il calendario scrive i negativi fra parentesi contabili, «($1.45)»; la v500 provava solo «-$1.25», che la fonte
# non usa. Lo stato si COSTRUISCE: la riga del calendario con la forma vera di Nasdaq, la rete non c'e'.
check("v509 le parentesi contabili del calendario di Nasdaq sono un MENO: «($1.45)» → «-1,45 $», e mai «-0,00 $»",
      brief.consenso_testo("($1.45)") == "-1,45 $" and brief.consenso_testo("($0.07)") == "-0,07 $"
      and brief.consenso_testo("($0.00)") == "0,00 $" and brief.consenso_testo("$0.82") == "0,82 $"
      and brief.consenso_testo("(n.d.)") == "(n.d.)",
      str([brief.consenso_testo(x) for x in ("($1.45)", "($0.07)", "($0.00)", "$0.82", "(n.d.)")]))
_vtg509, _vcd509 = brief._trim_giorno, brief.leggi_conti_dichiarati
try:
    brief._trim_giorno = lambda g: (g, [{"symbol": "CRWV", "time": "time-not-supplied", "epsForecast": "($1.45)",
                                         "fiscalQuarterEnding": "Sep/2026"}], None)
    brief.leggi_conti_dichiarati = lambda *a, **k: []
    _cal509 = brief.calendario_trimestrali(["CRWV"], giorni=5)
finally:
    brief._trim_giorno, brief.leggi_conti_dichiarati = _vtg509, _vcd509
check("v509 collegamento: il calendario attacca il consenso negativo gia' tradotto, che testo e pagina leggono di li'",
      bool(_cal509["attesi"]) and all(x.get("consenso") == "-1,45 $" for x in _cal509["attesi"]),
      str([x.get("consenso") for x in _cal509["attesi"]]))

# ═══ v510 — I DIFETTI TROVATI LEGGENDO L'ANALISI DEL 24/10/2026 COME IL DESTINATARIO (strumenti) ════════════════
# Ogni stato si COSTRUISCE (v425): i dati del giorno possono non contenerlo domani.
import comuni as CM
from datetime import datetime as _dt510, timezone as _tz510, date as _gd510, timedelta as _td510

# --- l'articolo davanti a un numero, un posto solo ---
_art510 = {(p, t): CM.art(p, t) for p, t in (("il", "11%"), ("il", "8,1%"), ("il", "1,2%"), ("il", "0,5%"), ("il", "89,7%"),
                                             ("il", "92,5%"), ("il", "18%"), ("il", "1.436,1"), ("il", "11.400"),
                                             ("del", "0,4%"), ("del", "27,8%"), ("del", "80%"), ("il", "+5%"))}
check("v510 l'articolo davanti a un numero si sceglie sul numero com'e' scritto: «l'11%», «l'8,1%», «l'1,2%», «lo 0,5%», "
      "«l'89,7%», ma «il 92,5%», «il 18%», «il 1.436,1»; «l'11.400»; «dello 0,4%», «del 27,8%», «dell'80%»; un segno "
      "davanti non elide: " + str(_art510),
      [_art510[k] for k in (("il", "11%"), ("il", "8,1%"), ("il", "1,2%"), ("il", "0,5%"), ("il", "89,7%"),
                            ("il", "92,5%"), ("il", "18%"), ("il", "1.436,1"), ("il", "11.400"), ("del", "0,4%"),
                            ("del", "27,8%"), ("del", "80%"), ("il", "+5%"))]
      == ["l'11%", "l'8,1%", "l'1,2%", "lo 0,5%", "l'89,7%", "il 92,5%", "il 18%", "il 1.436,1", "l'11.400",
          "dello 0,4%", "del 27,8%", "dell'80%", "il +5%"])
_FONTI510 = {n: (Path(__file__).with_name(n).read_text(encoding="utf-8")) for n in
             ("numeri_libro.py", "schede_progetto.py", "rotazione.py", "posizionamento.py", "credito.py", "brief.py",
              "concorrenti.py", "indici.py")}
_fissi510 = {n: re.findall(r"(?<![A-Za-z'])(?:il|del|lo|dello) \{(?:_it|_n|n2|_n2|piano|_sg|n)\(",
                           "\n".join(r.split("#")[0] for r in s.splitlines()))
             for n, s in _FONTI510.items()}
check("v510 nessun articolo SCRITTO A MANO davanti a un numero formattato negli strumenti (tredici volte in un'analisi "
      "sola: «del 0,1%», «il 11%»): passa da comuni.art: " + str({k: v for k, v in _fissi510.items() if v}),
      not any(_fissi510.values()))

# --- i titoli dei feed, una funzione sola ---
check("v510 il titolo di un feed si decodifica finche' ci sono entita' (Nasdaq scrive «&amp;quot;»), senza tag e senza "
      "spazi doppi; la usano pipeline e brief (una funzione, due consumatori)",
      CM.testo_feed("Is &amp;quot;Off the Charts.&amp;quot;  Nvidia") == 'Is "Off the Charts." Nvidia'
      and CM.testo_feed("&amp;lt;b&amp;gt;Due&amp;lt;/b&amp;gt; &amp;amp;amp; tre") == "Due & tre"
      and CM.testo_feed(None) == "" and brief.testo_feed is CM.testo_feed and UD.testo_feed is CM.testo_feed)
_xml510 = ("<rss><channel><item><title>Is &amp;quot;Off the Charts.&amp;quot; Nvidia's run over?</title>"
           "<pubDate>Fri, 23 Oct 2026 14:00:00 GMT</pubDate><link>x</link></item></channel></rss>")
_vb510 = brief._voci_rss(_xml510, "Prova")
check("v510 collegamento: il brief legge i titoli con testo_feed — il parser XML toglie un livello solo e usciva «&quot;»: "
      + str(_vb510), len(_vb510) == 1 and _vb510[0]["titolo"] == "Is \"Off the Charts.\" Nvidia's run over?")

# --- il pavimento del rumore, uno per pipeline e strumenti; il beta del libro sotto il rumore non e' un numero ---
check("v510 il pavimento del rumore e' UNA funzione (comuni.r2_rumore) per pipeline e strumenti",
      NL.r2_rumore is CM.r2_rumore and UD.r2_rumore is CM.r2_rumore and "def r2_rumore" not in _FONTI510["numeri_libro.py"])
_tb510 = (NL.testo_beta("TLT", 0.53, 0.01, 250), NL.testo_beta("QQQ", 2.0, 0.8, 250))
check("v510 il beta del libro sotto il pavimento del rumore non si pubblica come numero (era «TLT 0,53 (R² 0,01)» mentre le "
      "schede dicevano «non misurabile»); sopra si', col suo R²: " + str(_tb510),
      _tb510[0].startswith("TLT non misurabile (R² 0,01, sotto il rumore 0,015 su 250 sedute)") and "0,53" not in _tb510[0]
      and _tb510[1] == "QQQ 2,00 (R² 0,80)")
_o510 = {**_o483, "rischio": {**_o483["rischio"], "beta_libro": {"QQQ": (2.0, 0.8), "TLT": (0.53, 0.01)}},
         "stress": {"Treasury lunghi -8%": {"pnl": -10922.0, "pct": -0.04, "r2": 0.01},
                    "Nasdaq -10%": {"pnl": -54000.0, "pct": -0.2, "r2": 0.8}}}
_sint510 = NL.sintesi(_o510)
check("v510 collegamento: la sintesi stampa il beta del libro e gli stress col pavimento del rumore — uno stress su un "
      "canale che il libro non segue in modo misurabile e' NON MISURABILE, non una perdita in dollari",
      "TLT non misurabile" in _sint510 and "Stress Treasury lunghi -8%: NON MISURABILE" in _sint510
      and "10.922" not in _sint510 and "Stress Nasdaq -10%: -54.000 $" in _sint510, _sint510[-900:])

# --- le scadenze del debito coi nomi del documento (FASB): 10-Q e 10-K non sono la stessa cosa ---
_x510k = {**_x501, "scadenze": {**_x501["scadenze"], "forma": "10-K",
                                "voci": {"entro_12_mesi": 2e9, "anno_2": 6e9, "anno_3": 8e9, "oltre_5": 4e9}}}
_db510k = CR.riga_debito(_rd501, _x510k, (5.5e9, "liquidita'", "x"), ())
check("v510 in un 10-K «InNextTwelveMonths» e' il PROSSIMO esercizio e «InYearTwo» il 2°; in un 10-Q il resto "
      "dell'esercizio in corso viene PRIMA dell'esercizio successivo (su CRWV la riga metteva prima la scadenza che viene "
      "dopo): " + _db510k,
      "10% nel prossimo esercizio, 30% nel 2° esercizio, 40% nel 3°, 20% oltre il 5°" in _db510k
      and CR.nomi_scadenze("10-Q")[0] == ("resto_esercizio", "nel resto dell'esercizio in corso")
      and CR.nomi_scadenze("10-Q")[1] == ("entro_12_mesi", "nell'esercizio successivo")
      and CR.nomi_scadenze("10-K/A") is CR.SCADENZE_NOMI_10K and CR.nomi_scadenze(None) is CR.SCADENZE_NOMI_10K
      and "nei 12 mesi" not in _db510k)

# --- «zona GRIGIA», non «zona di GRIGIA» ---
_rg510 = CR.riga_altman(CR.altman_rischio(_ra501(2.0)))
check("v510 Altman: «zona GRIGIA» (un aggettivo), «zona di PERICOLO» e «zona di SICUREZZA» — usciva «zona di GRIGIA» due "
      "volte per analisi: " + _rg510,
      "zona GRIGIA" in _rg510 and "zona di GRIGIA" not in _rg510 and CR.testo_zona("PERICOLO") == "zona di PERICOLO"
      and CR.testo_zona("SICUREZZA") == "zona di SICUREZZA" and CR.testo_zona("GRIGIA") == "zona GRIGIA"
      and "zona di {a['zona']}" not in _FONTI510["credito.py"])

# --- oneri ed EBIT su periodi diversi: la riga dice che non si dividono ---
_rd510o = {**_rd501, "credito": {k: v for k, v in _rd501["credito"].items() if k != "copertura"}}
_rd510o["credito"].update({"conto_al": "2026-06-30", "oneri_al": "2026-03-31"})
_db510o = CR.riga_debito(_rd510o, _x501, (5.5e9, "liquidita'", "x"), ())
check("v510 la riga del debito: oneri ed utile operativo su periodi diversi → «n.d.» con le due date, mai un rapporto "
      "fra due periodi (v207): " + _db510o,
      "utile operativo / oneri n.d.: nella fonte gli oneri si fermano al 31/03/2026 e l'utile operativo al 30/06/2026"
      in _db510o and "utile operativo / oneri -" not in _db510o)

# --- le aste del Tesoro coi nomi dei campi che la fonte scrive OGGI, e una lettura illeggibile dichiarata ---
def _asta510(term, orig, giorno, tipo="Note", ora="01:00 PM", mld=None, tips="No", rend=None, cop=None, cusip=None):
    # come TreasuryDirect dal 24/10/2026: i nomi vecchi ci sono e sono vuoti
    return {"securityType": tipo, "securityTerm": term, "originalSecurityTerm": orig, "auctionDate": None,
            "closingTimeCompetitive": None, "tips": None, "competitiveAuctionCloseDate": giorno + "T00:00:00",
            "competitiveAuctionCloseTime": ora, "inflationProtected": tips, "floatingRate": "No",
            "offeringAmount": str(int(mld * 1e9)) if mld else "", "highYield": rend or "", "bidToCoverRatio": cop or "",
            "cusip": cusip or term + giorno, "reopening": "No"}
_ann510 = [_asta510("2-Year", "2-Year", "2026-10-26", mld=69), _asta510("5-Year", "5-Year", "2026-10-27", mld=70),
           _asta510("5-Year", "5-Year", "2026-10-28", mld=25, tips="Yes"), _asta510("7-Year", "7-Year", "2026-10-29", mld=44)]
_fat510 = [_asta510("5-Year", "5-Year", "2026-09-24", rend="3.9000", cop="2.300000")]
_leggi510 = lambda ann: (lambda url, timeout=20: ann if "/upcoming" in url else (_fat510 if "type=Note" in url else []))
_a510 = brief.aste_tesoro(adesso=_dt510(2026, 10, 24, 18, 0, tzinfo=brief.ROMA), leggi=_leggi510(_ann510))
_q510 = [(x["quando"], x["scadenza"], x["importo_mld"]) for x in _a510["prossime"]]
check("v510 aste: il giorno e l'ora dai campi che il Tesoro scrive oggi (competitiveAuctionClose…, inflationProtected) — "
      "prima «nessuna asta annunciata» con 208 miliardi in arrivo; 13:00 di New York = 18:00 in Italia nella settimana a "
      "cinque ore: " + str(_q510),
      _q510 == [("26/10 18:00", "2 anni", 69), ("27/10 18:00", "5 anni", 70),
                ("28/10 18:00", "5 anni indicizzato all'inflazione", 25), ("29/10 18:00", "7 anni", 44)]
      and (_a510["prossime"][1]["precedente"] or {}).get("data") == "24/09" and _a510["prossime"][2]["precedente"] is None
      and _a510["calendario"] == "ok")
_il510 = brief.aste_tesoro(adesso=_dt510(2026, 10, 24, 18, 0, tzinfo=brief.ROMA),
                           leggi=_leggi510([{"securityType": "Note", "securityTerm": "2-Year", "floatingRate": "No"}]))
_ti510 = "\n".join(brief.righe_aste(_il510))
check("v510 aste: un calendario letto con voci senza un giorno riconoscibile e' ILLEGGIBILE, non «nessuna asta» — la "
      "quarta sorte accanto alle tre della v389: " + _ti510,
      "letto ma ILLEGGIBILE: 1 aste" in _ti510 and "nessuna asta annunciata" not in _ti510)

# --- l'ora dei conti dichiarata dall'emittente, nel suo fuso, convertita col fuso ---
_od510 = {(g, c): brief.ora_dichiarata(g, c) for g, c in (("2026-10-28", "09:00 Asia/Seoul"),
                                                          ("2026-10-21", "09:00 Asia/Seoul"),
                                                          ("2026-11-05", "09:00 Asia/Seoul"),
                                                          ("2026-10-28", "10:00 America/New_York"),
                                                          ("2026-10-28", "16:30 America/New_York"),
                                                          ("2026-10-28", "alle 9 di mattina"),
                                                          ("2026-10-28", "09:00 Marte/Olimpo"), ("ieri", "09:00 Asia/Seoul"))}
check("v510 l'ora dei conti dichiarata (SK hynix: «9:00 di Seul») si converte col FUSO: il 21/10 sono le 02:00 italiane e "
      "le 20:00 del 20 a New York, il 28/10 l'01:00 e le 20:00 del 27, il 05/11 l'01:00 e le 19:00 del 04 — uno scarto a "
      "mano ne sbaglia almeno uno; prima dell'apertura, a seduta aperta, dopo la chiusura; una cella illeggibile e' "
      "(None, None): " + str(_od510),
      _od510[("2026-10-28", "09:00 Asia/Seoul")][0] == "time-pre-market"
      and "01:00 ora italiana del 28/10 e 20:00 a New York del 27/10" in _od510[("2026-10-28", "09:00 Asia/Seoul")][1]
      and "02:00 ora italiana del 21/10 e 20:00 a New York del 20/10" in _od510[("2026-10-21", "09:00 Asia/Seoul")][1]
      and "01:00 ora italiana del 05/11 e 19:00 a New York del 04/11" in _od510[("2026-11-05", "09:00 Asia/Seoul")][1]
      and _od510[("2026-10-28", "10:00 America/New_York")][0] is None
      and "a seduta di New York aperta" in _od510[("2026-10-28", "10:00 America/New_York")][1]
      and _od510[("2026-10-28", "16:30 America/New_York")][0] == "time-after-hours"
      and all(_od510[k] == (None, None) for k in (("2026-10-28", "alle 9 di mattina"), ("2026-10-28", "09:00 Marte/Olimpo"),
                                                 ("ieri", "09:00 Asia/Seoul"))))
_cd510 = brief.leggi_conti_dichiarati("## 1octies. CONTI DICHIARATI DALL'EMITTENTE\n"
                                      "| Nome | Conti | Fonte | Depositato | Ora |\n|---|---|---|---|---|\n"
                                      "| SKHY | 2026-10-28 | 6-K | 2026-10-14 | 09:00 Asia/Seoul |\n"
                                      "| ABC | 2026-10-30 | comunicato | 2026-10-20 |  |\n")
_cc510 = brief.con_conti_dichiarati([], {"SKHY", "ABC"}, _gd510(2026, 10, 24), 45, _cd510)
check("v510 la quinta colonna del §1octies e' l'ORA dichiarata (in coda: le prime quattro non si spostano), vuota = None; "
      "la voce prende il codice della seduta e il testo dell'ora — e senza ora resta «orario non dichiarato»: " + str(_cc510),
      [c["ora"] for c in _cd510] == ["09:00 Asia/Seoul", None]
      and _cc510[0]["tk"] == "SKHY" and _cc510[0]["quando"] == "time-pre-market"
      and "01:00 ora italiana del 28/10" in _cc510[0].get("orario_dichiarato", "")
      and _cc510[1]["tk"] == "ABC" and _cc510[1]["quando"] == "" and "orario_dichiarato" not in _cc510[1])
_vtg510, _vcd510 = brief._trim_giorno, brief.leggi_conti_dichiarati
_dd510 = (_dt510.now(_tz510.utc).date() + _td510(days=3)).isoformat()
try:
    brief._trim_giorno = lambda g: (g, [], None)
    brief.leggi_conti_dichiarati = lambda *a, **k: [{"tk": "SKHY", "data": _dd510, "fonte": "6-K", "depositato": "x",
                                                     "ora": "09:00 Asia/Seoul"}]
    _ct510 = brief.calendario_trimestrali(["SKHY"], giorni=10)
finally:
    brief._trim_giorno, brief.leggi_conti_dichiarati = _vtg510, _vcd510
check("v510 collegamento: il calendario delle trimestrali porta l'ora DICHIARATA al posto di «orario non dichiarato» — "
      "provato eseguendolo con Nasdaq muto: " + str(_ct510.get("attesi")),
      len(_ct510["attesi"]) == 1 and "ora dichiarata dall'emittente" in _ct510["attesi"][0].get("orario", ""))

# --- il segno sul valore GIA' arrotondato, e lo zero senza segno ---
check("v510 il segno si mette sul valore arrotondato: mai «-0,0» (undici volte in un'analisi sola), e lo zero non porta "
      "segno negli strumenti di rotazione e delle schede",
      ROT.n(-0.04) == "0,0" and ROT.n(0.04) == "0,0" and ROT.n(0.06) == "+0,1" and ROT.n(-0.06) == "-0,1"
      and ROT.n(-0.04, 1, "%") == "0,0%" and ROT.n(None) == "n.d."
      and SP._segno(-0.04) == "0,0" and SP._segno(0.06) == "+0,1" and brief.sgn(-0.001) == "+0,00%")

# --- il rialzo restituito: l'articolo sul numero, e un valore che si arrotonda a zero in parole ---
_m510 = {px: ROT.lettura_5anni(_serie492(_p492, lo=_p492, hi=_p492), px, _DOPO492) for px in (90.1, 99.73, 80.8)}
_r510 = {px: "\n".join(ROT.righe_5anni(l)) for px, l in _m510.items()}
check("v510 rialzo restituito: «ne ha restituito l'11%» (era «il 11%»), «il 21%», e sotto l'1% in parole invece di «lo 0%»",
      "ne ha restituito l'11%" in _r510[90.1] and "ne ha restituito il 21%" in _r510[80.8]
      and "ne ha restituito meno dell'1%" in _r510[99.73] and "restituito lo 0%" not in _r510[99.73],
      " | ".join(x[-260:] for x in _r510.values()))

# --- il deposito a seduta aperta non dice l'ora del comunicato ---
_ac510 = ROT.ancora_conti({**_TR500, "data": "2026-10-01"}, [{"forma": "8-K", "accettato": "2026-10-01T15:05:00"}], _B500,
                          _DOM500)
check("v510 VWAP: un deposito accettato a seduta aperta dice che i conti erano pubblici AL PIU' TARDI a quell'ora — non che "
      "il comunicato sia uscito a seduta aperta (SK hynix deposita il 6-K ore dopo Seul): " + str(_ac510),
      "al piu' tardi a quell'ora" in str(_ac510.get("quando")) and "mescola il prima e il dopo" not in str(_ac510))

# --- le voci non mostrate al singolare ---
_nw510 = {"AAA": {"stato": "ok", "voci": [_vv(2 + k, f"AAA propria {k}") for k in range(7)], "copre_da": None, "lette": 7}}
_rn510 = "\n".join(ROT.righe_notizie("NOTIZIE — PROVA", {"AAA": ["x"]}, _nw510))
check("v510 una voce non mostrata si dice al singolare: «un'altra voce ... non mostrata», non «non mostrate»: " + _rn510[-300:],
      "… e un'altra voce nelle stesse ore, non mostrata" in _rn510 and "non mostrate" not in _rn510)

# --- il Fear & Greed nell'analisi: data, confronti, anno, sovrapposizione, e la sua assenza detta ---
_dfg510 = {"updated_at": "2026-10-24T13:04:16Z", "macro": {"fear_greed": {
    "score": 21, "rating": "extreme fear", "asof": "2026-10-23", "prev_close": 20, "week_ago": None, "month_ago": 33,
    "year_ago": 28, "components": [{"label": "Momentum S&P 500"}, {"label": "Volatilità (VIX)"},
                                   {"label": "Opzioni Put/Call"}],
    "storia": {"n": 251, "da": "2025-10-24", "a": "2026-10-23", "rango": 9, "minimo": {"valore": 4, "data": "2026-04-07"},
               "massimo": {"valore": 79, "data": "2026-07-20"}}}}}
_fg510 = IX.fear_greed_pipeline(_dfg510)
_rfg510 = "\n".join(IX.righe_sentimento(_fg510))
_dfg510b = {"updated_at": "2026-10-24T13:04:16Z", "macro": {"fear_greed": {"score": 21, "rating": "extreme fear",
                                                                            "components": []}}}
_rfg510b = "\n".join(IX.righe_sentimento(IX.fear_greed_pipeline(_dfg510b)))
_dfg510c = {"macro": {"fear_greed": {"score": 50, "rating": "neutral", "asof": "2026-10-23",
                                     "components": [{"label": "Momentum S&P 500"}]}}}
_rfg510c = "\n".join(IX.righe_sentimento(IX.fear_greed_pipeline(_dfg510c)))
check("v510 Fear & Greed nell'analisi (il CEO: «non so se tieni conto del fear and greed» — non lo faceva): il punteggio "
      "col giudizio della fonte, la data della rilevazione, i SOLI confronti che la fonte porta, l'anno; che VIX e "
      "put/call sono sue componenti gia' lette a parte (B3); che e' informazione: " + _rfg510,
      "Fear & Greed (CNN): 21 su 100, giudizio della fonte «paura estrema» · rilevazione del 23/10/2026" in _rfg510
      and "la seduta prima 20 · un mese fa 33 · un anno fa 28" in _rfg510 and "settimana fa" not in _rfg510
      and "None" not in _rfg510 and "9° percentile (251 rilevazioni dal 24/10/2025 al 23/10/2026)" in _rfg510
      and "il VIX e il put/call sono due delle sue 3 componenti" in _rfg510
      and "non l'ha misurato" in _rfg510 and "e' INFORMAZIONE" in _rfg510)
check("v510 Fear & Greed: senza data lo dice con l'ora di lettura in ora italiana; senza storico lo dice; senza componenti non "
      "afferma sovrapposizioni; con componenti diverse dice che non si sovrappone; senza blocco e' «il dato che manca», non "
      "«neutrale»",
      "la data della rilevazione non e' in questi dati: letto dalla pipeline il 24/10/2026 alle 15:04 ora italiana" in _rfg510b
      and "storico non pubblicato dalla pipeline" in _rfg510b and "la composizione non e' in questi dati" in _rfg510b
      and "la fonte non porta i confronti" in _rfg510b
      and "non compaiono il VIX ne' il put/call" in _rfg510c
      and "NON nei dati della pipeline" in "\n".join(IX.righe_sentimento(IX.fear_greed_pipeline({})))
      and "e' il dato che manca" in "\n".join(IX.righe_sentimento(None)), _rfg510b + " || " + _rfg510c)
_six510 = "\n".join(IX.sintesi({"tassi": {}, "vol": {}, "termine": None, "composizione": {}, "libro": [], "barre": {},
                                "schede": {}, "errori": {}, "fear_greed": _fg510}))
_src_ix510 = Path(__file__).with_name("indici.py").read_text(encoding="utf-8")
check("v510 collegamento: la sintesi degli indici stampa il Fear & Greed SUBITO DOPO la volatilita' (ne riassume due "
      "componenti), e calcola lo legge dalla pipeline",
      "SENTIMENT — CNN Fear & Greed" in _six510
      and _six510.index("VOLATILITA' IMPLICITA") < _six510.index("SENTIMENT — CNN Fear & Greed") < _six510.index("CONCENTRAZIONE")
      # v511 — RIAGGANCIATO: calcola lo legge dalla lettura del giro (la CNN alla fonte, la pipeline come ripiego)
      and 'fear_greed_del_giro(giro["scelta"], d' in _src_ix510, _six510[:400])
check("v510 la scheda completa porta il blocco SENTIMENT nella sezione degli indici (non «fuori catalogo»), e il registro "
      "ha la voce del Fear & Greed",
      any(re.match(b.regex, "SENTIMENT — CNN Fear & Greed, dalla pipeline") for b in SC.CATALOGO["indici"].blocchi)
      and "fear_greed" in SC.REGISTRO and ("indici", "Fear & Greed (CNN):") in SC.REGISTRO["fear_greed"].righe)


# ============================== v511 — LE FONTI DIRETTE, GLI OSCILLATORI, LA STAGIONALITA', I DUE TEMPI ==============================
# Decisione del CEO del 25/10/2026, testuale: «Per ciò che concerne i dati i ritardo o altri dati in ritardo che impattano
# sull'anaslisi creando errori o dati non affidabili Elimina le dipendenze e cercale altrove se puoi. Non voglio tornare ai
# vecchi problemi … 1 step analisi secondo step domande mirate e ragionamento con te.» E l'«Ok» alla proposta su
# stagionalita', ipervenduto, supporto e accumulo. Lo stato si COSTRUISCE (v425, v429): nessuna rete, nessun orologio vero.
import fonti_dirette as FD
import comuni as _cm511
import json as _js511, tempfile as _tf511
from datetime import datetime as _dt511, timedelta as _td511, timezone as _tz511
_SRC_UD511 = (_ROOT / "scripts" / "update_data.py").read_text(encoding="utf-8")
_COD_UD511 = _solo_codice_py(_SRC_UD511)

# --- una derivazione sola: la pipeline IMPORTA da comuni.py, non ne tiene una copia (v161) ---
_CONDIVISE511 = (("distanza_mesi", "_distanza_mesi"), ("mese_meno", "_mese_meno"), ("var_per_data", "_var_per_data"),
                 ("delta_mensile", "delta_mensile"), ("rango_midrank", "_rango_midrank"), ("credito_ccc", "credito_ccc"),
                 ("nfci_da", "nfci_da"), ("sloos_da", "sloos_da"), ("numero_o_none", "_numero_o_none"),
                 ("data_fg", "_data_fg"), ("storia_fear_greed", "storia_fear_greed"), ("fg_intero", "_fg_intero"),
                 ("fear_greed_base", "fear_greed_base"), ("fredgraph", "fredgraph"))
_dup511 = [loc for nome, loc in _CONDIVISE511 if re.search(rf"^def {re.escape(loc)}\(", _COD_UD511, re.M)]
_diverse511 = [loc for nome, loc in _CONDIVISE511 if getattr(UD, loc, None) is not getattr(_cm511, nome)]
check("v511 una derivazione sola: le funzioni che pipeline e fonti dirette condividono vivono in comuni.py, e la pipeline "
      "le IMPORTA coi nomi di prima — nessuna seconda definizione in update_data.py",
      not _dup511 and not _diverse511, f"ridefinite: {_dup511} · non le stesse: {_diverse511}")
# ⚠ la serie ha un BUCO (giugno): per posizione la base starebbe a dicembre 2025, per data e' gennaio 2026 — senza il
#   buco le due letture coinciderebbero e il check non discriminerebbe (v393, v430)
_sh511 = ([("2025-12-01", 299.0)] + [(f"2026-{m:02d}-01", 300.0 + m) for m in range(1, 13) if m != 6]
          + [("2027-01-01", 315.0)])
_cc511 = [(f"2026-{1 + i // 28:02d}-{1 + i % 28:02d}", 10 + i / 100) for i in range(260)]
check("v511 la fonte diretta dà le STESSE voci della pipeline sugli stessi ingressi (CCC, NFCI, SLOOS, CPI per data, posti "
      "di lavoro): la stessa domanda alla stessa fonte non può dare due risposte (v161)",
      FD.da_fred("ccc", _cc511) == {**UD.credito_ccc(_cc511), "fonte": "FRED BAMLH0A3HYC"}
      and {k: v for k, v in FD.da_fred("nfci", _cc511[-60:]).items() if k != "fonte"} == UD.nfci_da(_cc511[-60:])
      and {k: v for k, v in FD.da_fred("sloos", _cc511[-20:]).items() if k != "fonte"} == UD.sloos_da(_cc511[-20:])
      and (FD.da_fred("cpi", _sh511)["valore"], FD.da_fred("cpi", _sh511)["mesi"]) == UD._var_per_data(_sh511, 12)[::2]
      and FD.da_fred("nfp", _sh511)["valore"] == UD.delta_mensile(_sh511)[0] and FD.da_fred("t10", []) is None)
check("v511 il CSV di FRED: il «.» dei giorni senza dato è un buco e non entra (v205), l'intestazione non è un dato",
      _cm511.fredgraph("observation_date,DGS10\n2026-10-21,4.95\n2026-10-22,.\n2026-10-23,4.96\n")
      == [("2026-10-21", 4.95), ("2026-10-23", 4.96)] and _cm511.fredgraph("") == [] and _cm511.fredgraph(None) == [])
check("v511 le intestazioni sono quelle della pipeline (v500): FRED e BCE con quella onesta, la CNN con quella del browser — "
      "e le componenti della CNN sono le chiavi che la pipeline legge",
      FD.UA_ONESTO == UD.UA_ONESTO and FD.UA == UD.UA
      and all(f'"{k}"' in _SRC_UD511 for k in FD.CNN_COMPONENTI) and len(FD.CNN_COMPONENTI) == 7)
_cnn511 = {"fear_and_greed": {"score": 20.6, "rating": "extreme fear", "timestamp": "2026-10-24T02:00:00+00:00",
                              "previous_close": 22.0, "previous_1_week": None, "previous_1_month": 40, "previous_1_year": 28},
           "market_volatility_vix": {"rating": "fear"}, "put_call_options": {"rating": "extreme fear"},
           "junk_bond_demand": {"score": 3}}
_fg511 = FD.da_cnn(_cnn511)
check("v511 la CNN letta alla fonte: la derivazione della pipeline (punteggio, data della seduta a New York, confronti "
      "assenti come buchi) e le componenti che la risposta porta davvero",
      _fg511["valore"] == 21 and _fg511["data"] == "2026-10-23" and _fg511["week_ago"] is None
      and _fg511["componenti"] == ["put_call_options", "market_volatility_vix"] and _fg511["fonte"] == "CNN",
      str(_fg511)[:300])

# --- la scelta: i sette stati, ciascuno detto ---
_dv = {"t10": {"valore": 4.96, "data": "2026-10-23", "fonte": "FRED DGS10"},
       "hy": {"valore": 3.40, "data": "2026-10-23", "fonte": "FRED X"},
       "ccc": {"valore": 13.4, "data": "2026-10-23", "fonte": "FRED Y"},
       "curva": {"valore": 0.31, "data": "2026-10-22", "fonte": "FRED T10Y2Y"},
       "eurusd": {"valore": 1.1193, "data": "2026-10-23", "fonte": "BCE"}}
_pv = {"t10": {"valore": 4.96, "data": "2026-10-23", "fonte": "pipeline"},
       "hy": {"valore": 3.38, "data": "2026-10-22", "fonte": "pipeline"},
       "ccc": {"valore": 13.1, "data": "2026-10-23", "fonte": "pipeline"},
       "curva": {"valore": 0.33, "data": "2026-10-23", "fonte": "pipeline"},
       "nfci": {"valore": -0.5, "data": "2026-10-16", "fonte": "pipeline"},
       "eurusd": {"valore": 1.1204, "data": None, "fonte": "pipeline: snapshot"}}
_sc511 = FD.scegli(_dv, _pv)
check("v511 la scelta: stessa osservazione · pipeline INDIETRO · stessa data e valore diverso (vale la fonte, coi numeri "
      "nella convenzione del pacchetto) · pipeline PIU' RECENTE (vale la piu' recente: l'ultimo dato ufficiale, v396) · non "
      "letta alla fonte (ripiego) · assente da entrambe (nessuna voce) · il cambio, che non è la stessa grandezza",
      _sc511["t10"]["esito"] == "fonte" and _sc511["t10"]["confronto"] == "pipeline: stessa osservazione"
      and _sc511["hy"]["esito"] == "fonte" and "INDIETRO" in _sc511["hy"]["confronto"] and "2026-10-22" in _sc511["hy"]["confronto"]
      and _sc511["ccc"]["esito"] == "fonte" and "STESSA DATA, VALORE DIVERSO" in _sc511["ccc"]["confronto"]
      and "13,10% contro 13,40%" in _sc511["ccc"]["confronto"]
      and _sc511["curva"]["esito"] == "pipeline" and _sc511["curva"]["valore"] == 0.33
      and "PIU' RECENTE" in _sc511["curva"]["confronto"]
      and _sc511["nfci"]["esito"] == "pipeline" and _sc511["nfci"]["confronto"] == "non letta alla fonte in questo giro"
      and "sloos" not in _sc511 and "effr" not in _sc511
      and _sc511["eurusd"]["esito"] == "fonte" and "un'altra grandezza" in _sc511["eurusd"]["confronto"],
      _js511.dumps(_sc511, default=str)[:900])

# --- una lettura per analisi: la memoria del giro si riusa per 30 minuti, poi si rilegge; mai un'eccezione ---
_d511 = Path(_tf511.mkdtemp())
_orig_laf511 = FD.leggi_alla_fonte
_chiamate511 = []
try:
    def _laf511():
        _chiamate511.append(1)
        return {"t10": {"valore": 5.0, "data": "2026-10-23", "fonte": "FRED DGS10"}}, {}
    FD.leggi_alla_fonte = _laf511
    _ora511 = _dt511(2026, 10, 14, 7, 45, tzinfo=_tz511.utc)
    _p511 = _d511 / "fd.json"
    _l0 = FD.leggi(percorso=_p511, adesso=_ora511)
    _l1 = FD.leggi(percorso=_p511, adesso=_ora511 + _td511(minutes=20))
    _n_riuso511 = len(_chiamate511)
    _l2 = FD.leggi(percorso=_p511, adesso=_ora511 + _td511(minutes=31))
    _l3 = FD.leggi(percorso=_p511, adesso=_ora511 + _td511(minutes=32), forza=True)
    _l4 = FD.leggi(percorso=_p511, adesso=_ora511 - _td511(minutes=5))      # una memoria scritta «nel futuro»
    _p511.write_text("{non json", encoding="utf-8")
    _l5 = FD.leggi(percorso=_p511, adesso=_ora511)
finally:
    FD.leggi_alla_fonte = _orig_laf511
check("v511 una lettura per analisi: entro 30 minuti la memoria del giro si riusa (due strumenti non vedono due "
      "osservazioni diverse), oltre si rilegge, forza rilegge, una memoria «nel futuro» o rotta si rilegge",
      _n_riuso511 == 1 and _l1["letto"] == _l0["letto"] and len(_chiamate511) == 5
      and _l2["letto"] != _l0["letto"] and _l5["diretta"]["t10"]["valore"] == 5.0, f"chiamate {len(_chiamate511)}")

class _Risp511:
    def __init__(self, testo="", js=None):
        self.text, self._js = testo, js
    def json(self):
        if self._js is None:
            raise ValueError("non json")
        return self._js
_orig_get511 = FD._get
try:
    def _rotto511(url, intestazioni, timeout=20):
        raise ConnectionError("rete giù")
    FD._get = _rotto511
    # un'eccezione qui deve far cadere il CHECK col suo nome, non la suite (v407, v471)
    try:
        _v_rotto, _e_rotto = FD.leggi_alla_fonte()
    except Exception as _e:  # noqa: BLE001
        _v_rotto, _e_rotto = None, {"_eccezione": repr(_e)}
    FD._get = lambda url, intestazioni, timeout=20: _Risp511("observation_date,X\n")
    try:
        _v_vuoto, _e_vuoto = FD.leggi_alla_fonte()
    except Exception as _e:  # noqa: BLE001
        _v_vuoto, _e_vuoto = None, {"_eccezione": repr(_e)}
finally:
    FD._get = _orig_get511
check("v511 una fonte che non risponde è un ESITO, non un'eccezione: tutte e tredici nominate con la loro causa; e una "
      "fonte che risponde senza osservazioni non passa per un valore",
      _v_rotto == {} and set(_e_rotto) == set(FD.ORDINE) and all("ConnectionError" in e or "NY Fed" in e for e in _e_rotto.values())
      and _v_vuoto == {} and _e_vuoto.get("t10") == "la fonte ha risposto senza osservazioni utilizzabili",
      str(_e_rotto)[:300] + " || " + str(_e_vuoto)[:300])

# --- la resa: NON DISPONIBILE, l'ora della LETTURA, i periodi, l'avviso sul run precedente all'ultima chiusura ---
_g511 = {"scelta": FD.scegli({"cpi": {"valore": 3.7, "data": "2026-09-01", "mesi": 12, "fonte": "FRED CPIAUCNS"},
                               "sloos": {"valore": 0.0, "data": "2026-07-01", "fonte": "FRED DRTSCILM"},
                               "nfp": {"valore": 29, "data": "2026-09-01", "mesi": 2, "fonte": "FRED PAYEMS"}}, {}),
         "lettura": {"letto": "2026-10-14T07:45:00+00:00", "secondi": 2.1, "errori": {"t10": "ConnectionError: rete giù"}},
         "run": "2026-10-13T19:00:00Z", "eta_ore": 13.2}
_s511 = "\n".join(FD.sintesi(_g511, adesso=_dt511(2026, 10, 14, 8, 10, tzinfo=_tz511.utc)))
check("v511 la freschezza: l'ora è quella della LETTURA (non di adesso), il mese si scrive come mese (v392), un'assente è "
      "«il dato che manca», un posti di lavoro su due mesi lo dice, e un run precedente all'ultima chiusura USA nomina cosa "
      "porta solo la pipeline",
      "il 14/10/2026 alle 09:45 ora italiana (New York 03:45)" in _s511
      and "riferito a settembre 2026" in _s511 and "indagine di luglio 2026" in _s511
      and "Treasury 10A" in _s511 and "NON DISPONIBILE — ne' la fonte (ConnectionError: rete giù)" in _s511
      and "(su 2 mesi: la base esatta non c'e')" in _s511
      and "PRECEDENTE all'ultima chiusura USA (13/10 16:00 di New York)" in _s511
      and all(x in _s511 for x in FD.SOLO_PIPELINE) and "3 su 13 lette alla fonte" in _s511, _s511[:1500])
_s511b = "\n".join(FD.sintesi({**_g511, "run": "2026-10-13T21:30:00Z", "eta_ore": 10.0},
                              adesso=_dt511(2026, 10, 14, 8, 10, tzinfo=_tz511.utc)))
_s511c = "\n".join(FD.sintesi({**_g511, "run": None, "eta_ore": None}, adesso=_dt511(2026, 10, 14, 8, 10, tzinfo=_tz511.utc)))
check("v511 la freschezza nei due versi: un run DOPO l'ultima chiusura non suona; senza pipeline lo dice e nomina cosa manca",
      "PRECEDENTE" not in _s511b and "dopo l'ultima chiusura USA (13/10 16:00 di New York)" in _s511b
      and "ASSENTE o illeggibile" in _s511c, _s511b[-700:])
_uc511 = lambda *a: FD.ultima_chiusura_usa(_dt511(*a, tzinfo=_tz511.utc)).astimezone(_tz511.utc).strftime("%Y-%m-%d %H:%M")
check("v511 l'ultima chiusura USA col FUSO (v470): il sabato è il venerdì, prima delle 16 di New York è il giorno prima, "
      "e la settimana di fine ottobre (5 ore di scarto da Roma) come quella di novembre (ora solare a New York)",
      _uc511(2026, 10, 24, 10, 0) == "2026-10-23 20:00" and _uc511(2026, 10, 26, 15, 0) == "2026-10-23 20:00"
      and _uc511(2026, 10, 26, 21, 0) == "2026-10-26 20:00" and _uc511(2026, 11, 2, 22, 0) == "2026-11-02 21:00",
      str([_uc511(2026, 10, 24, 10, 0), _uc511(2026, 10, 26, 21, 0), _uc511(2026, 11, 2, 22, 0)]))
check("v511 le rese nella convenzione del pacchetto (virgola, v442): curva col segno e in punti, posti di lavoro col segno, "
      "cambio a quattro cifre",
      FD.valore_testo("curva", {"valore": 0.31}) == "+0,31 pp" and FD.valore_testo("nfp", {"valore": -23}) == "-23K"
      and FD.valore_testo("eurusd", {"valore": 1.1193}) == "1,1193" and FD.valore_testo("t10", {"valore": None}) == "n.d.")
_pipe511 = {"updated_at": "2026-10-24T23:12:27Z", "macro": {
    "tassi": {"scadenze": [{"key": "a10", "value": 4.96, "observation_date": "2026-10-22"}]},
    "indicators": [{"key": "cpi", "value": "3.7%", "date": "2026-09-01", "span_mesi": 12},
                   {"key": "nfp", "value": "+29K", "date": "2026-09-01"}],
    "credit": {"spread_hy": 3.4, "date": "2026-10-22"},
    "markets": [{"key": "EURUSD=X", "value": 1.1204}], "fear_greed": {"score": 21, "asof": "2026-10-23"}}}
_dp511 = FD.dalla_pipeline(_pipe511)
check("v511 il ripiego legge dalla pipeline le stesse serie, ciascuna con la SUA data; il cambio dello snapshot non ha data",
      _dp511["t10"] == {"valore": 4.96, "data": "2026-10-22", "fonte": "pipeline"} and _dp511["cpi"]["valore"] == 3.7
      and _dp511["nfp"]["valore"] == 29 and _dp511["hy"]["data"] == "2026-10-22" and _dp511["eurusd"]["data"] is None
      and _dp511["fear_greed"]["data"] == "2026-10-23" and FD.dalla_pipeline(None) == {}, str(_dp511)[:500])

# --- i collegamenti: chi legge la scelta del giro, e chi la stampa per primo ---
_scsem511 = {"ccc": {"valore": 13.4, "data": "2026-10-23", "salita_60_pp": 2.0, "fonte": "FRED BAMLH0A3HYC", "esito": "fonte"},
             "hy": {"valore": 3.3, "data": "2026-10-22", "fonte": "pipeline", "esito": "pipeline"},
             "t10": {"valore": 4.96, "data": "2026-10-23", "fonte": "FRED DGS10", "esito": "fonte"}}
_pipesem511 = {"macro": {"credit_ccc": {"valore": 12.0, "data": "2026-10-20", "salita_60_pp": 0.5},
                         "credit": {"spread_hy": 3.1, "date": "2026-10-20"},
                         "tassi": {"scadenze": [{"key": "a10", "value": 4.8, "observation_date": "2026-10-20"}]},
                         "margin_debt": {"history": [1, 2]}}, "watchlist": []}
_seg511 = NL.segnali_pipeline(_pipesem511, _scsem511)
_seg511p = NL.segnali_pipeline(_pipesem511)
check("v511 il semaforo: credito e tassi dalla scelta del giro (la fonte, o il ripiego dichiarato), la leva e gli analisti "
      "dalla pipeline; senza la scelta tutto dalla pipeline",
      _seg511["ccc"]["valore"] == 13.4 and _seg511["ccc"]["esito"] == "fonte" and _seg511["t10"]["valore"] == 4.96
      and _seg511["hy"]["esito"] == "pipeline" and _seg511["margin"] == {"history": [1, 2]}
      and _seg511p["ccc"]["valore"] == 12.0 and _seg511p["t10"]["valore"] == 4.8, str(_seg511)[:400])
_sm511 = NL.semaforo(_barre474(_sale), {k: _barre474(_sale, vol=_alto) for k in NL.LEADER}, _seg511, _ALLE17)
_sm511["reazioni"] = _rz
_rs511 = "\n".join(NL.righe_semaforo(_sm511, None))
check("v511 il semaforo dice CHI ha servito credito e tassi: la fonte letta adesso, oppure «dalla pipeline (RIPIEGO)» — un "
      "valore di ieri e uno di stamattina non si leggono uguali (v393, v406)",
      "fonti di credito e tassi: CCC FRED BAMLH0A3HYC · HY OAS dalla pipeline (RIPIEGO) · Treasury FRED DGS10" in _rs511,
      _rs511[:1200])
_pat511 = NL.patrimonio_pipeline({"macro": {"markets": [{"key": "EURUSD=X", "value": 1.12}]}, "updated_at": "R"}, {},
                                 {"eurusd": {"valore": 1.1193, "data": "2026-10-23", "fonte": "BCE", "esito": "fonte"}})
_pat511p = NL.patrimonio_pipeline({"macro": {"markets": [{"key": "EURUSD=X", "value": 1.12}]}, "updated_at": "R"}, {},
                                  {"eurusd": {"valore": 1.12, "data": None, "fonte": "pipeline", "esito": "pipeline"}})
check("v511 il patrimonio in euro col riferimento BCE datato quando c'è; altrimenti la quotazione della pipeline, dichiarata",
      _pat511[:2] == (1.1193, "BCE, del 2026-10-23") and _pat511p[:2] == (1.12, "pipeline, run R")
      and NL.patrimonio_pipeline(None, {}, None) == (None, None, {}), str((_pat511[:2], _pat511p[:2])))
_mg511 = brief.macro_del_giorno({"scelta": _sc511, "run": "R", "eta_ore": 30.0})
check("v511 il brief: le serie dalla scelta del giro, quante alla fonte e quante dal ripiego, e le assenti NOMINATE",
      _mg511["dirette"] == 4 and _mg511["ripiego"] == 2 and "SLOOS (banche)" in _mg511["assenti"]
      and "Fed Funds effettivo (EFFR del giorno)" in _mg511["assenti"] and "Fear & Greed (CNN)" not in _mg511["assenti"]
      and any(s["nome"] == "EUR/USD" and "riferimento BCE" in s["nota"] for s in _mg511["serie"]), str(_mg511)[:600])
_ix511 = IX.tassi_del_giro({"t10": {"valore": 4.96, "data": "2026-10-23", "fonte": "FRED DGS10"}}, None)
# un ripiego che restituisce None deve far cadere il CHECK col suo nome, non la suite (v407, v471)
_fgx511 = IX.fear_greed_del_giro({"fear_greed": {**_fg511, "esito": "fonte"}}, None, letto="L") or {}
check("v511 gli indici: il Treasury dalla fonte con data e fonte; il Fear & Greed letto alla CNN dice le componenti che "
      "porta (il VIX e il put/call), senza la fonte il ripiego è dichiarato",
      _ix511["nominale"] == 4.96 and _ix511["data_nominale"] == "2026-10-23" and _ix511["fonte_nominale"] == "FRED DGS10"
      and _fgx511.get("esito") == "fonte" and _fgx511.get("con_vix") and _fgx511.get("con_putcall")
      and _fgx511.get("n_componenti") == 2 and _fgx511.get("punteggio") == 21 and _fgx511.get("data") == "2026-10-23"
      and (IX.fear_greed_del_giro({}, None) is None or IX.fear_greed_del_giro({}, None).get("esito") == "pipeline"),
      str(_fgx511)[:400])
_cnl511 = _solo_codice_py((_ROOT / "scripts" / "numeri_libro.py").read_text(encoding="utf-8"))
_crt511 = _solo_codice_py((_ROOT / "scripts" / "rotazione.py").read_text(encoding="utf-8"))
_cix511 = _solo_codice_py((_ROOT / "scripts" / "indici.py").read_text(encoding="utf-8"))
_cbr511 = _solo_codice_py((_ROOT / "scripts" / "brief.py").read_text(encoding="utf-8"))
_cfd511 = _solo_codice_py((_ROOT / "scripts" / "fonti_dirette.py").read_text(encoding="utf-8"))
_calc511 = _corpo_di(_cnl511, "calcola")
check("v511 collegamenti: numeri_libro, rotazione, indici e brief leggono la SCELTA DEL GIRO (non la sola pipeline) e la "
      "passano a semaforo, patrimonio e credito",
      "fonti_dirette.del_giro(pipe)" in _calc511 and 'segnali_pipeline(pipe, giro["scelta"])' in _calc511
      and 'giro["scelta"])' in _calc511[_calc511.find("patrimonio_pipeline("):][:200]
      and "brief.macro_del_giorno(giro)" in _calc511
      and "fonti_dirette.del_giro(d)" in _corpo_di(_crt511, "raccogli")
      and 'segnali_pipeline(d, giro["scelta"])' in _corpo_di(_crt511, "raccogli")
      and "fonti_dirette.del_giro(d)" in _corpo_di(_cix511, "calcola")
      and "mf = macro_del_giorno()" in _corpo_di(_cbr511, "main"))
check("v511 nessuna chiave FRED nelle fonti dirette: il CSV pubblico non la chiede, e il repository è pubblico",
      "FRED_API_KEY" not in _cfd511 and "api.stlouisfed.org" not in _cfd511 and "fredgraph.csv" in _cfd511)
_coman511 = [c for f in ("pre-market", "seduta", "after-hours", "chiuso") for c in AN.comandi(f)[:1]]
# ⚠ v512 — riagganciato: le fonti che girano per prime sono DUE (fonti_dirette e fonti_titoli); l'invariante e' che la
#   lettura alla fonte stia in testa a ogni fase e che le fonti dirette restino la prima, non che sia una sola
check("v511 il comando unico esegue le fonti dirette PRIMA di tutti gli altri strumenti (che ne riusano la lettura) e la "
      "freschezza apre la scheda",
      AN.PRIMA[0] == "fonti_dirette.py" and all(c[1][0] == "fonti_dirette.py" for c in _coman511) and len(_coman511) == 4
      and "esegui(testa_l) + esegui(" in _solo_codice_py((_ROOT / "scripts" / "analisi.py").read_text(encoding="utf-8"))
      # ⚠ v524 — riagganciato: la scheda apre con la SINTESI OPERATIVA (l'incrocio di tutte le sezioni), e la
      #   freschezza e' la prima sezione dei DATI, subito dopo
      and SC.SEZIONI[0][0] == "sintesi" and SC.SEZIONI[1][0] == "freschezza", str([c[1] for c in _coman511]))

# --- gli oscillatori: le formule della pipeline, sulle sedute concluse ---
import random as _rnd511
_rnd511.seed(511)
_px511, _b511, _g0 = 100.0, [], _dt511(2025, 6, 2)
for _i in range(320):
    _px511 *= 1 + _rnd511.gauss(0, 0.018)
    _h, _lw = _px511 * (1 + abs(_rnd511.gauss(0, 0.01))), _px511 * (1 - abs(_rnd511.gauss(0, 0.01)))
    _b511.append({"t": (_g0 + _td511(days=_i)).date().isoformat(), "o": _px511, "h": _h, "l": _lw, "c": _px511,
                  "v": 1_000_000 + _i})
_hist511 = pd.DataFrame({"Close": [x["c"] for x in _b511], "High": [x["h"] for x in _b511], "Low": [x["l"] for x in _b511],
                         "Open": [x["o"] for x in _b511], "Volume": [x["v"] for x in _b511]})
_bt511 = UD.batteria_tecnica(_hist511)["oscillatori"]
_os511 = ROT.oscillatori(_b511, _dt511(2026, 10, 14, 22, 0, tzinfo=_tz511.utc))
check("v511 gli oscillatori sono quelli della pipeline sulle stesse barre (stocastico %K e %D, Williams %R, CCI 20; RSI di "
      "Wilder sul seme della pipeline, che converge su una serie lunga)",
      all(abs(_os511[a] - _bt511[b]) <= 0.051 for a, b in (("stocastico", "stoch_k"), ("stocastico_d", "stoch_d"),
                                                          ("williams", "williams_r"), ("cci", "cci20")))
      and abs(_os511["rsi"] - _bt511["rsi14"]) <= 0.2,
      str({k: _os511[k] for k in ("rsi", "stocastico", "stocastico_d", "williams", "cci")}) + " || " + str(_bt511))
_bin511 = _b511 + [{"t": "2026-10-14", "o": 1.0, "h": 2.0, "l": 0.5, "c": 0.6, "v": 5}]
_osin511 = ROT.oscillatori(_bin511, _dt511(2026, 10, 14, 15, 0, tzinfo=_tz511.utc))
check("v511 la barra in formazione non entra (v471): a seduta aperta gli oscillatori sono quelli della seduta conclusa; "
      "sotto 30 sedute o senza barre nessun numero",
      _osin511["seduta"] == _b511[-1]["t"] and _osin511 == ROT.oscillatori(_b511, _dt511(2026, 10, 14, 15, 0, tzinfo=_tz511.utc))
      and ROT.oscillatori(_b511[:29]) is None and ROT.oscillatori(None) is None and ROT.oscillatori([]) is None,
      str(_osin511)[:200])
_lo511 = ROT.lettura_oscillatori
check("v511 la lettura degli oscillatori: la soglia vale col suo bordo (≤ e ≥), servono 2 dei 4, gli estremi nei due versi "
      "insieme sono CONTRADDITTORI, sotto 2 misurati NON MISURABILE",
      _lo511({"rsi": 30.0, "stocastico": 20.0, "williams": -50, "cci": 0})["stato"] == "IPERVENDUTO"
      and _lo511({"rsi": 30.01, "stocastico": 20.01, "williams": -79.9, "cci": -99.9})["stato"] == "NELLA NORMA"
      and _lo511({"rsi": 25, "stocastico": 50, "williams": -50, "cci": 0})["stato"] == "NELLA NORMA"
      and _lo511({"rsi": 71, "stocastico": 85, "williams": -10, "cci": 50})["stato"] == "IPERCOMPRATO"
      and _lo511({"rsi": 25, "stocastico": 15, "williams": -10, "cci": 120})["stato"] == "CONTRADDITTORIO"
      and _lo511({"rsi": 25, "stocastico": None, "williams": None, "cci": None})["stato"] == "NON MISURABILE"
      and _lo511(None) is None)
_st511 = {"volumi": {"rapporto": 1.3, "su": 12, "giu": 8}, "divergenze": [],
          "doppi": [{"tipo": "minimo", "esito": "confermato", "sedute_dal": 3, "dal": "2026-10-09"}]}
_pav511 = {"minimi": [{"alto": 100.0, "atr": -0.6}]}
_iperv511 = {"seduta": "2026-10-13", "rsi": 25.0, "stocastico": 12.0, "williams": -88.0, "cci": -130.0}
_sa = lambda p, o, s: [c[1] for c in ROT.supporto_accumulo(p, o, s)]
check("v511 supporto e accumulo: le quattro condizioni una per una, un doppio minimo oltre 10 sedute non è un segnale "
      "nuovo, un pavimento oltre 1 ATR non è «sul pavimento», e quella non misurata è un buco (None), mai un no (v205)",
      _sa(_pav511, _iperv511, _st511) == [True, True, True, True]
      and _sa({"minimi": [{"alto": 100.0, "atr": -1.2}]}, _iperv511,
              {**_st511, "doppi": [{**_st511["doppi"][0], "sedute_dal": 11}], "volumi": {"rapporto": 0.8, "su": 8, "giu": 12}})
      == [False, True, False, False]
      and _sa(None, None, None) == [None, None, None, None]
      and _sa(_pav511, _iperv511, {**_st511, "volumi": {"rapporto": None}})[2] is None)
_ri511 = ROT.righe_ipervenduto_accumulo(_iperv511, _pav511, _st511)
_ri511b = ROT.righe_ipervenduto_accumulo(None, None, {"volumi": {"rapporto": 1.2, "su": 11, "giu": 9}, "divergenze": [], "doppi": []})
check("v511 la resa: RSI e stocastico senza segno, Williams e CCI col loro meno, lo stato e chi è oltre la soglia; il "
      "singolare con una condizione, le non misurate contate, e senza barre «non vuol dire nella norma»",
      "RSI 14 25,0" in _ri511[0] and "stocastico 14/3 (%K) 12,0" in _ri511[0] and "Williams %R 14 -88,0" in _ri511[0]
      and "CCI 20 -130,0" in _ri511[0] and "— IPERVENDUTO" in _ri511[0] and "+" not in _ri511[0]
      and _ri511[1].startswith("supporto e accumulo: 4 condizioni su 4") and "un'informazione, non un ingresso" in _ri511[1]
      and _ri511b[1].startswith("supporto e accumulo: 1 condizione su 4 (2 non misurate)")
      and "non vuol dire 'nella norma'" in _ri511b[0], " || ".join(_ri511 + _ri511b))
_lib511 = (_ROOT / "memoria" / "LIBRO.md").read_text(encoding="utf-8")
_par511 = _lib511[_lib511.find("**Ipervenduto, supporto e accumulo, stagionalità**"):][:2200]
_ipv511 = re.search(r"\*\*Ipervenduto\*\*: RSI \*\*≤ (-?\d+)\*\*, stocastico \*\*≤ (-?\d+)\*\*, Williams \*\*≤ (-?\d+)\*\*, "
                    r"CCI \*\*≤ (-?\d+)\*\*", _par511)
_ipc511 = re.search(r"\*\*ipercomprato\*\*: RSI \*\*≥ (-?\d+)\*\*, stocastico \*\*≥ (-?\d+)\*\*, Williams \*\*≥ (-?\d+)\*\*, "
                    r"CCI \*\*≥ (-?\d+)\*\*", _par511.replace("\n  ", " "))
_alt511 = re.search(r"almeno\s+\*\*(\d+)\*\* dei quattro", _par511)
_atr511 = re.search(r"entro\s+\*\*(\d+) ATR\*\*", _par511)
_vol511 = re.search(r"nelle ultime \*\*(\d+)\*\* sedute", _par511.replace("\n  ", " "))
_rec511 = re.search(r"non più di \*\*(\d+)\*\* sedute", _par511.replace("\n  ", " "))
_k511 = list(ROT.SOGLIE_OSCILLATORI)
check("v511 il libro e il codice: soglie dell'ipervenduto e dell'ipercomprato, il minimo dei quattro, 1 ATR, 20 sedute "
      "dell'accumulo e 10 del segnale — rilette da LIBRO.md §1bis",
      bool(_ipv511 and _ipc511 and _alt511 and _atr511 and _vol511 and _rec511)
      and [float(x) for x in _ipv511.groups()] == [ROT.SOGLIE_OSCILLATORI[k][0] for k in _k511]
      and [float(x) for x in _ipc511.groups()] == [ROT.SOGLIE_OSCILLATORI[k][1] for k in _k511]
      and int(_alt511.group(1)) == ROT.OSC_MINIMO and float(_atr511.group(1)) == ROT.VICINO_ATR
      and int(_vol511.group(1)) == ROT.STR_VOLUMI and int(_rec511.group(1)) == ROT.STR_RECENTE
      and "ipervenduto RSI <= 30, stocastico <= 20, Williams <= -80, CCI <= -100" in ROT.INTESTAZIONE_IPERVENDUTO
      and f"almeno {ROT.OSC_MINIMO} dei quattro" in ROT.INTESTAZIONE_IPERVENDUTO,
      str((_ipv511 and _ipv511.groups(), _ipc511 and _ipc511.groups(), _alt511, _atr511, _vol511, _rec511)))
check("v511 gli oscillatori sono INFORMAZIONE: la tenuta non li legge (si attaccano alla riga DOPO il bilancio "
      "dell'evidenza), e nemmeno la stagionalità",
      "oscillatori" not in _corpo_di(_cnl511, "valuta_tenuta") and "stagionalita" not in _corpo_di(_cnl511, "valuta_tenuta")
      and "oscillatori" not in _corpo_di(_cnl511, "tenuta_posizioni")
      and _calc511.find("tenuta_posizioni(") < _calc511.find('r["oscillatori"] = rotazione.oscillatori(')
      and "\"oscillatori\": oscillatori(barre)" in _corpo_di(_crt511, "scheda"))

# --- la stagionalita': il mese di New York, il successivo che gira a gennaio, il campione accanto ---
_sg511 = [{"mese": 10, "media": 2.1, "mediana": 1.5, "positivi_pct": 80, "campione": 10, "peggio": -9.0, "meglio": 12.0},
          {"mese": 12, "media": -0.4, "mediana": 0.2, "positivi_pct": 60, "campione": 9, "peggio": -14.0, "meglio": 8.0}]
check("v511 la stagionalità del titolo nel mese di NEW YORK (a mezzanotte di Roma del 1/11 a New York è ancora ottobre), e "
      "dicembre gira su gennaio",
      [m for m, _ in ROT.stagionalita_mesi(_sg511, _dt511(2026, 11, 1, 3, 30, tzinfo=_tz511.utc))] == [10, 11]
      and [m for m, _ in ROT.stagionalita_mesi(_sg511, _dt511(2026, 12, 15, 12, 0, tzinfo=_tz511.utc))] == [12, 1])
_rsg511 = ROT.riga_stagionalita(_sg511, _dt511(2026, 10, 14, 12, 0, tzinfo=_tz511.utc))
check("v511 la resa della stagionalità: media, mediana, quota positiva con l'articolo giusto («l'80%»), campione, "
      "peggiore e migliore; un mese senza voce lo dice; senza storico «non vuol dire nessuna stagionalità»",
      "ottobre media +2,1%" in _rsg511 and "positivo l'80% delle volte su 10 anni" in _rsg511
      and "novembre: meno di 8 anni nello storico, nessuna media" in _rsg511 and "non una previsione" in _rsg511
      and "non vuol dire 'nessuna stagionalita''" in ROT.riga_stagionalita(None), _rsg511)
_sn511 = {"mesi": [{"mese": 10, "media": 1.7, "n": 40, "media_mid": 3.94, "n_mid": 10, "pos_mid": 80, "peggio_mid": -8.7,
                    "meglio_mid": 18.9}, {"mese": 11, "media": 2.0, "n": 40}], "dal": 1986, "al": 2025, "ciclo_ora": 2,
          "fonte": "Yahoo ^NDX mensile"}
_rn511 = "\n".join(IX.righe_stagionalita_ndx(_sn511, _dt511(2026, 10, 14, 12, 0, tzinfo=_tz511.utc)))
_rn511b = "\n".join(IX.righe_stagionalita_ndx({**_sn511, "ciclo_ora": 3}, _dt511(2026, 10, 14, 12, 0, tzinfo=_tz511.utc)))
check("v511 il Nasdaq-100: negli anni di midterm la media del ciclo col campione e la dispersione, «meno di 5 osservazioni» "
      "dove non c'è, niente clausola fuori dal midterm, e senza dati «il dato che manca»",
      "ottobre: media +1,70% su 40 anni (1986-2025) · negli anni di midterm +3,94% su 10 anni, positivo l'80%" in _rn511
      and "novembre: media +2,00% su 40 anni (1986-2025) · negli anni di midterm meno di 5 osservazioni" in _rn511
      and "2° del ciclo presidenziale (MIDTERM)" in _rn511 and "midterm" not in _rn511b.split("quest'anno")[0]
      and "e' il dato che manca" in "\n".join(IX.righe_stagionalita_ndx(None)), _rn511)
_six511 = "\n".join(IX.sintesi({"tassi": {}, "vol": {}, "termine": None, "composizione": {}, "libro": [], "barre": {},
                                "schede": {}, "errori": {}, "fear_greed": None, "stagionalita_ndx": _sn511}))
check("v511 la sintesi degli indici stampa la stagionalità del Nasdaq-100 dopo il sentiment, e la scheda completa la porta",
      "STAGIONALITA' DEL NASDAQ-100" in _six511
      and _six511.index("SENTIMENT") < _six511.index("STAGIONALITA' DEL NASDAQ-100")
      and any(re.match(b.regex, "STAGIONALITA' DEL NASDAQ-100 — storico") for b in SC.CATALOGO["indici"].blocchi),
      _six511[:300])

# --- i due tempi: l'analisi, poi le domande mirate ---
_fmt511 = (_ROOT / "memoria" / "FORMATO_ANALISI.md").read_text(encoding="utf-8")
_ag511 = (_ROOT / ".claude" / "commands" / "aggiorna.md").read_text(encoding="utf-8")
check("v511 i due tempi (CEO, 25/10): il formato chiude con le DOMANDE MIRATE, la checklist apre con la freschezza, il "
      "registro ha le quattro chiavi nuove; /aggiorna dichiara fonti_dirette.py fuori con la sua ragione (v387)",
      "\n8. **Il secondo tempo: le DOMANDE MIRATE**" in _fmt511 and "1 step analisi secondo step domande mirate" in _fmt511
      and "00. **Freschezza dei dati**" in _fmt511
      and all(f"[{k}]" in _fmt511 and k in SC.REGISTRO for k in ("freschezza", "ipervenduto", "stagionalita", "due_tempi"))
      and "fonti_dirette.py" in _ag511)

# ══ v512 — I DATI PER TITOLO DELLA PIPELINE, LETTI ALLA FONTE ALL'ORA DELL'ANALISI (scripts/fonti_titoli.py) ══════════
# Il CEO, 25/10/2026: «target degli analisti, FedWatch, storico dei CDS, vendite allo scoperto, bilanci SEC della pipeline
# se non sono aggiornati … trovali altrove anche attraverso news; dati non aggiornati non sono affidabili». Nessuna rete:
# gli stati si COSTRUISCONO (v425) e le letture si sostituiscono con funzioni finte.
import copy as _cp512, datetime as _dtm512, json as _js512, tempfile as _tf512
import fonti_titoli as FT
_UTC512 = _dtm512.timezone.utc

# --- le date dei depositi periodici: l'ultimo di ciascun tipo; le modifiche e gli 8-K restano fuori ---
_dep512 = [{"type": "10-Q", "date": _dtm512.date(2026, 7, 31)}, {"type": "10-Q", "date": _dtm512.date(2026, 4, 30)},
           {"type": "10-Q/A", "date": _dtm512.date(2026, 8, 20)}, {"type": "8-K", "date": _dtm512.date(2026, 10, 2)},
           {"type": "10-K", "date": "2026-02-10"}]
check("v512 i depositi periodici dalla lista di Yahoo: l'ultimo 10-Q e l'ultimo 10-K; un 10-Q/A non e' un trimestre "
      "nuovo e un 8-K non e' un periodico",
      FT.periodici_da(_dep512) == {"10-Q": "2026-07-31", "10-K": "2026-02-10"} and FT.periodici_da(None) == {})

# --- Nasdaq in migliaia, coi negativi col meno e i vuoti come '--' ---
_nq_js512 = {"data": {"incomeStatementTable": {
    "headers": {"value1": "Quarterly Ending:", "value2": "9/30/2026", "value3": "6/30/2026", "value4": "3/31/2026"},
    "rows": [{"value1": "Total Revenue", "value2": "$1,235,837", "value3": "$1,065,365", "value4": "$751,054"},
             {"value1": "Operating Income", "value2": "$225,449", "value3": "$182,237", "value4": "--"},
             {"value1": "Net Income", "value2": "$247,374", "value3": "$200,636", "value4": "$75,000"},
             {"value1": "Net Income Applicable to Common Shareholders", "value2": "$250,271", "value3": "$196,290",
              "value4": "$70,653"}]}}}
_nq512 = FT.trimestri_nasdaq(_nq_js512)
check("v512 Nasdaq: le date dei trimestri dall'intestazione, dal piu' recente; gli importi in migliaia diventano unita', "
      "'-$49,000' e' negativo, '--' e' un buco (mai uno zero)",
      [q["trim"] for q in _nq512] == ["2026-09-30", "2026-06-30", "2026-03-31"]
      and _nq512[0]["voci"]["Total Revenue"] == 1235837000 and _nq512[2]["voci"]["Operating Income"] is None
      and FT._num_nasdaq("-$49,000") == -49000000 and FT._num_nasdaq("--") is None and FT.trimestri_nasdaq({}) == [])

# --- il trimestre mancante: solo se le due fonti coincidono sul trimestre in comune ---
_ct512 = [{"trim": "2026-06-30", "ricavi": 1065365000, "utile": 196290000, "operativo": 182237000},
          {"trim": "2026-03-31", "ricavi": 751054000, "utile": 70653000, "operativo": 72190000}]
_cm512 = FT.completa_trimestri(_ct512, _nq512)
_u512 = (_cm512.get("nuovi") or [{}])[0]
check("v512 la tabella della pipeline ferma al 30/06 e Nasdaq al 30/09: entra il trimestre nuovo con la fonte dichiarata; "
      "l'utile e' quello della voce che COINCIDE sul trimestre in comune (qui «Applicable to Common», non «Net Income»): "
      + str(_cm512),
      _cm512.get("esito") == "completata" and len(_cm512["nuovi"]) == 1 and _u512.get("trim") == "2026-09-30"
      and _u512.get("ricavi") == 1235837000 and _u512.get("operativo") == 225449000 and _u512.get("utile") == 250271000
      and _u512.get("fonte") == "Nasdaq" and _cm512["voci"]["utile"] == "Net Income Applicable to Common Shareholders"
      and _u512.get("margine") == round(250271000 / 1235837000 * 100, 1))
_ct512b = [dict(_ct512[0], ricavi=1_200_000_000), _ct512[1]]
_ct512c = [dict(_ct512[0], utile=123), _ct512[1]]
_cm512b, _cm512c = FT.completa_trimestri(_ct512b, _nq512), FT.completa_trimestri(_ct512c, _nq512)
_cm512d = FT.completa_trimestri([{"trim": "2025-12-31", "ricavi": 5}], _nq512)
check("v512 due fornitori non si mescolano per ipotesi: ricavi diversi sul trimestre in comune → niente si aggiunge (le "
      "banche del 25/10); un utile che nessuna voce riproduce → il trimestre entra SENZA utile; nessun trimestre in "
      "comune → niente",
      _cm512b["nuovi"] == [] and "non coincidono" in _cm512b["esito"]
      and len(_cm512c["nuovi"]) == 1 and _cm512c["nuovi"][0]["utile"] is None and _cm512c["nuovi"][0]["ricavi"]
      and _cm512d["nuovi"] == [] and "nessun confronto" in _cm512d["esito"])

# --- quali tabelle sono ferme: la regola delle schede (v500), col deposito piu' recente fra 8-K e 10-Q/10-K ---
_d512 = {"updated_at": "2026-10-25T14:03:21Z",
         "macro": {"sec_calendario": {"per_titolo": {"BBB": {"ultimo_deposito": "2026-10-22"}}},
                   "debito_sec": {"per_titolo": {"AAA": {"deposito": {"data": "2026-08-05", "forma": "10-Q"}}}},
                   "fedwatch": {"meetings": [{"riunione": "2026-10-28", "prezzata_dal_contratto": True, "mosse_25bp": 0.2,
                                              "hike_prob": 20, "hold_prob": 80}]},
                   "cds": {"data": "2026-10-22", "indici": {"HY": {"data": "2026-10-22"}, "IG": {"data": "2026-10-22"}}},
                   "short_interest": {"regolamento": "2026-09-30",
                                      "prossimo": {"regolamento": "2026-10-15", "pubblicazione": "2026-10-26"}}},
         "portfolio": [],
         "watchlist": [{"ticker": "AAA", "analisti": {"eps_ora": 2.0, "target_mediana": 100.0, "su_30g": 1, "giu_30g": 0},
                        "tv": {"conto_trim": _cp512.deepcopy(_ct512)},
                        "cds": {"stato": "quotato", "data": "2026-10-22"}, "short_interest": {"stato": "misurato", "data": "2026-09-30"}},
                       {"ticker": "BBB", "analisti": {"eps_ora": 1.0}, "tv": {"conto_trim": _cp512.deepcopy(_ct512)}},
                       {"ticker": "CCC", "tv": {"conto_trim": [{"trim": "2026-09-30", "ricavi": 1}]}}]}
_fe512 = FT.ferme(_d512, {"AAA": {"10-Q": "2026-10-23"}, "CCC": {"10-Q": "2026-10-23"}})
check("v512 tabelle ferme: AAA (10-Q del 23/10 oltre i 101 giorni dal 30/06) e BBB (8-K del 22/10), non CCC (la sua "
      "tabella ha gia' il 30/09): " + str(sorted(_fe512)),
      sorted(_fe512) == ["AAA", "BBB"] and _fe512["AAA"]["dep"] == "2026-10-23" and _fe512["BBB"]["dep"] == "2026-10-22")

# --- il CDS: piu' recente nella fonte, per nome e per indice ---
_lett512 = {"data": "2026-10-23", "entita": {"AAAX": {"data": "2026-10-23"}, "BBBX": {"data": "2026-10-22"}},
            "indici": {"HY": {"data": "2026-10-23"}, "IG": {"data": "2026-10-22"}}}
_mappa512 = {"entita": {"AAA": "AAAX", "BBB": "BBBX", "CCC": None}}
_n512, _i512 = FT.cds_piu_recenti(_lett512, _d512, _mappa512)
_d512s = _cp512.deepcopy(_d512)
_d512s["watchlist"][1]["cds"] = {"stato": "quotato", "data": "2026-10-22"}
_n512s, _ = FT.cds_piu_recenti(_lett512, _d512s, _mappa512)
check("v512 CDS: ICE piu' avanti per AAA (23/10 contro il 22/10 della pipeline) e per l'indice HY; BBB, che la pipeline "
      "non quotava, e' piu' recente per definizione; a pari giorno non lo e'; un nome senza CDS resta fuori",
      _n512 == ["AAA", "BBB"] and _i512 == ["HY"] and _n512s == ["AAA"])

# --- la lettura del CDS: a pari giorno nessun ricalcolo; piu' avanti, aggiorna_cds sulla COPIA e con la sessione ---
_vac512, _vl512 = FT._ud().aggiorna_cds, FT._ud().leggi_storia_cds
_chiamate512 = []
def _ac512(righe, macro, **k):
    _chiamate512.append(k)
    for r in righe:
        r["cds"] = {"stato": "quotato", "data": "2026-10-23", "rifatto": True}
    return {"data": "2026-10-23", "letto": True}
try:
    FT._ud().aggiorna_cds = _ac512
    with _tf512.TemporaryDirectory() as _dr512:
        _sess512 = Path(_dr512) / "sess.jsonl"
        _pari512 = FT.leggi_cds(_d512s, None, lettura={"data": "2026-10-22", "entita": {"AAAX": {"data": "2026-10-22"},
                                                                                   "BBBX": {"data": "2026-10-22"}},
                                                        "indici": {"HY": {"data": "2026-10-22"}}, "date": {}},
                                percorso_sessione=_sess512)
        _n_pari512 = len(_chiamate512)
        _avanti512 = FT.leggi_cds(_d512, None, lettura={**_lett512, "date": {"2026-10-23": 1}},
                                  rendimenti=lambda: {"AAA": ([0.01], ["2026-10-23"])}, mercato=lambda: {"2026-10-23": 1.0},
                                  percorso_sessione=_sess512)
finally:
    FT._ud().aggiorna_cds = _vac512
_k512 = _chiamate512[-1] if _chiamate512 else {}
check("v512 CDS letto: a pari giorno «stesso giorno» e nessun ricalcolo; con ICE piu' avanti le misure si rifanno con "
      "aggiorna_cds della pipeline sulla COPIA dello storico (mai data/cds_storia.jsonl) e coi giorni della sessione",
      _pari512["esito"] == "stesso giorno" and _n_pari512 == 0 and _avanti512["esito"] == "rifatto"
      and _avanti512["per_titolo"]["AAA"].get("rifatto") is True
      and Path(_k512.get("percorso_storia")) == FT.STORIA_COPIA and Path(_k512.get("percorso_storia")) != FT._ud().CDS_STORIA
      and _k512.get("percorso_sessione") is not None and _k512.get("mercato") == {"2026-10-23": 1.0})

# --- i giorni conservati per la pipeline: solo cio' che lo storico del repo non ha ---
_ud512 = FT._ud()
_scad512 = _dtm512.date(2031, 12, 20)
_lettc512 = {"data": "2026-10-23", "scadenza": _scad512, "scadenze": {"2026-10-23": _scad512}, "date": {"2026-10-23": 1},
             "entita": {"AAAX": {"nome": "A", "data": "2026-10-23", "contratti": [
                 {"livello": "SNRFOR", "valuta": "USD", "clausola": "XR14", "cedola": 100, "prezzo": 98.5,
                  "scadenza": _scad512}]}},
             "indici": {"IG": {"serie": 47, "versione": 1, "cedola": 100, "prezzo": 99.0, "data": "2026-10-23"}}}
with _tf512.TemporaryDirectory() as _dr512b:
    _sc512 = Path(_dr512b) / "s.jsonl"
    _cons512 = FT.conserva_giorni_cds(_lettc512, 3.88, [{"d": "2026-10-22", "m": "2031-12-20", "p": {}, "i": {}}], _sc512)
    _scritto512 = _ud512.leggi_storia_cds(_sc512)
    _gia512 = FT.conserva_giorni_cds(_lettc512, 3.88, _scritto512, Path(_dr512b) / "t.jsonl")
check("v512 il giorno di ICE che lo storico del repo non ha si CONSERVA per la pipeline, con la sua origine; quello che "
      "lo storico ha gia' non si riscrive",
      _cons512 == ["2026-10-23"] and [r["d"] for r in _scritto512] == ["2026-10-23"]
      and "sessione" in (_scritto512[0].get("origine") or "") and _gia512 == []
      and not (Path(_dr512b) / "t.jsonl").exists())

# --- le vendite allo scoperto: si rifanno solo con un regolamento PIU' RECENTE ---
_vas512 = _ud512.aggiorna_short
_si_ch512 = []
def _as512(nuovo):
    def f(righe, prec, **k):
        _si_ch512.append(prec)
        for r in righe:
            r["short_interest"] = {"stato": "misurato", "data": nuovo}
        return {"letto": True, "regolamento": nuovo, "prossimo": {"regolamento": "2026-10-31", "pubblicazione": "2026-11-10"},
                "pubblicato": "2026-10-26", "calendario": "letto"}
    return f
try:
    _ud512.aggiorna_short = _as512("2026-09-30")
    _sip512 = FT.leggi_short(_d512)
    _n_sip512 = len(_si_ch512)
    _ud512.aggiorna_short = _as512("2026-10-15")
    _sin512 = FT.leggi_short(_d512, rendimenti_di_fn=lambda nomi: {n: ([0.0], ["2026-10-15"]) for n in nomi})
finally:
    _ud512.aggiorna_short = _vas512
check("v512 short: a pari regolamento «stesso regolamento» con UNA lettura; con un regolamento piu' recente le misure si "
      "rifanno (seconda lettura, coi rendimenti e coi precedenti della pipeline)",
      _sip512["esito"] == "stesso regolamento" and _n_sip512 == 1
      and _sin512["esito"] == "rifatto" and _sin512["per_titolo"]["AAA"]["data"] == "2026-10-15"
      and len(_si_ch512) == 3 and (_si_ch512[-1] or {}).get("AAA", {}).get("data") == "2026-09-30")

# --- la sovrapposizione: vince la lettura di adesso dove c'e', resta la pipeline dove manca, e lo si dice ---
_g512 = {"letto": "2026-10-25T16:00:00+00:00", "secondi": 6.1,
         "analisti": {"esito": "letto", "per_titolo": {"AAA": {"eps_ora": 2.5, "target_mediana": 110.0, "su_30g": 2,
                                                               "giu_30g": 0}}, "vuoti": ["BBB"]},
         "fedwatch": {"esito": "letto", "valore": {"meetings": [{"riunione": "2026-10-28", "prezzata_dal_contratto": True,
                                                                 "mosse_25bp": 0.1, "hike_prob": 10, "hold_prob": 90}],
                                                   "effr": {"valore": 3.88, "data": "2026-10-22", "fonte": "NY Fed"},
                                                   "target_range": "3.75–4.00%"}},
         "cds": {"esito": "rifatto", "macro": {"data": "2026-10-23"}, "per_titolo": {"AAA": {"stato": "quotato",
                                                                                          "data": "2026-10-23"}},
                 "ice": {"data": "2026-10-23", "date": {"2026-10-23": 690}}, "nuovi": ["AAA"], "indici_nuovi": ["HY"],
                 "conservati": ["2026-10-23"]},
         # i valori per titolo di uno short NON rifatto: leggi_short non li scrive, ma la lettura arriva dal disco e
         #   puo' venire da un'altra versione — entra solo un regolamento rifatto (senza questo caso la guardia di
         #   sovrapponi non veniva messa alla prova: l'iniezione che la toglieva non mordeva)
         "short": {"esito": "stesso regolamento", "regolamento": "2026-09-30",
                   "per_titolo": {"AAA": {"data": "2026-10-15"}},
                   "prossimo": {"regolamento": "2026-10-15", "pubblicazione": "2026-10-20"}},
         "sec": {"esito": "letto", "per_titolo": {"AAA": {"10-Q": "2026-10-23"}}, "non_letti": []},
         "trimestri": {"esito": "letto", "ferme": _fe512,
                       "per_titolo": {"AAA": _cm512, "BBB": {"esito": "Nasdaq non porta trimestri piu' recenti", "nuovi": []}}}}
_dprima512 = _js512.dumps(_d512, sort_keys=True)
_o512 = FT.sovrapponi(_d512, _g512)
_r512 = {r["ticker"]: r for r in _o512["watchlist"]}
check("v512 sovrapposizione: analisti di AAA dalla fonte, BBB (Yahoo vuoto) tiene la pipeline; CDS rifatto entra, short "
      "a pari regolamento resta; FedWatch dalla fonte; il trimestre di Nasdaq in testa alla tabella; l'originale intatto; "
      "e macro._fonti_titoli dice chi ha vinto: " + str(_o512["macro"].get("_fonti_titoli")),
      _r512["AAA"]["analisti"]["eps_ora"] == 2.5 and _r512["BBB"]["analisti"] == {"eps_ora": 1.0}
      and _r512["AAA"]["cds"]["data"] == "2026-10-23" and _o512["macro"]["cds"] == {"data": "2026-10-23"}
      and _r512["AAA"]["short_interest"]["data"] == "2026-09-30" and _o512["macro"]["short_interest"]["regolamento"] == "2026-09-30"
      and _o512["macro"]["fedwatch"]["meetings"][0]["hike_prob"] == 10
      and _r512["AAA"]["tv"]["conto_trim"][0]["trim"] == "2026-09-30" and _r512["AAA"]["tv"]["conto_trim"][0]["fonte"] == "Nasdaq"
      and _r512["AAA"]["_periodici"] == {"10-Q": "2026-10-23"}
      and _js512.dumps(_d512, sort_keys=True) == _dprima512
      and "fonte per 1 titoli" in _o512["macro"]["_fonti_titoli"]["esiti"]["analisti"]
      and _o512["macro"]["_fonti_titoli"]["esiti"]["short"].startswith("pipeline")
      and "AAA" in _o512["macro"]["_fonti_titoli"]["esiti"]["trimestri"])
_o512n = FT.sovrapponi(_d512, None)
check("v512 senza lettura del giro resta la pipeline, e lo si dice blocco per blocco (non un silenzio che si legge come "
      "«aggiornato»)",
      _o512n["watchlist"][0]["analisti"]["eps_ora"] == 2.0
      and all(v.startswith("pipeline") for v in _o512n["macro"]["_fonti_titoli"]["esiti"].values()))

# --- carica: mai la rete; la lettura del giro solo se di meno di trenta minuti; spenta nelle suite ---
_vcache512, _venv512 = FT.CACHE, os.environ.pop("TRADING_FONTI_TITOLI", None)
try:
    with _tf512.TemporaryDirectory() as _dr512c:
        FT.CACHE = Path(_dr512c) / "ft.json"
        _ora512 = _dtm512.datetime.now(_UTC512)
        FT.CACHE.write_text(_js512.dumps({**_g512, "letto": _ora512.isoformat()}))
        _fresca512 = FT.carica(_cp512.deepcopy(_d512))
        import numeri_libro as _NL512
        _vjson512 = _NL512.json.loads
        _NL512.json.loads = lambda s, *a, **k: _cp512.deepcopy(_d512) if "watchlist" in str(s)[:200000] else _vjson512(s, *a, **k)
        try:
            _da_nl512 = _NL512._carica_pipeline()
        finally:
            _NL512.json.loads = _vjson512
        FT.CACHE.write_text(_js512.dumps({**_g512, "letto": (_ora512 - _dtm512.timedelta(minutes=45)).isoformat()}))
        _vecchia512 = FT.carica(_cp512.deepcopy(_d512))
        # la variabile delle suite si prova con una lettura FRESCA sul disco: senza, «resta la pipeline» passerebbe anche
        #   ignorandola
        FT.CACHE.write_text(_js512.dumps({**_g512, "letto": _ora512.isoformat()}))
        os.environ["TRADING_FONTI_TITOLI"] = "spenta"
        _spenta512 = FT.carica(_cp512.deepcopy(_d512))
finally:
    FT.CACHE = _vcache512
    os.environ["TRADING_FONTI_TITOLI"] = "spenta"
check("v512 carica: la lettura del giro entra se ha meno di trenta minuti (e numeri_libro la vede: il collegamento "
      "ESEGUITO, v483), una di 45 minuti no — resta la pipeline e lo dice; con la variabile delle suite resta la pipeline",
      _fresca512["watchlist"][0]["analisti"]["eps_ora"] == 2.5
      and (_da_nl512 or {}).get("watchlist", [{}])[0].get("analisti", {}).get("eps_ora") == 2.5
      and _vecchia512["watchlist"][0]["analisti"]["eps_ora"] == 2.0
      and _vecchia512["macro"]["_fonti_titoli"]["letto"] is None
      and "_fonti_titoli" not in _spenta512.get("macro", {})
      and _spenta512["watchlist"][0]["analisti"]["eps_ora"] == 2.0)

# --- il collegamento negli strumenti che caricano data.json ---
_src_ft512 = {f: _solo_codice_py((_ROOT / "scripts" / f"{f}.py").read_text(encoding="utf-8"))
              for f in ("numeri_libro", "schede_progetto", "rotazione", "brief", "fonti_titoli")}
check("v512 collegamento: numeri_libro, le schede, la rotazione e il brief (macro ed eventi del credito) caricano data.json "
      "con la lettura del giro sovrapposta",
      "fonti_titoli.carica(d)" in _corpo_di(_src_ft512["numeri_libro"], "_carica_pipeline")
      and "fonti_titoli.carica(dati)" in _corpo_di(_src_ft512["schede_progetto"], "main")
      and "fonti_titoli.carica(d)" in _corpo_di(_src_ft512["rotazione"], "raccogli")
      and "fonti_titoli.carica(d)" in _corpo_di(_src_ft512["brief"], "macro_dalla_pipeline")
      and "fonti_titoli.carica(d)" in _corpo_di(_src_ft512["brief"], "credito_dalla_pipeline"))
check("v512 una derivazione sola: fonti_titoli usa le funzioni della pipeline (analisti, FedWatch, CDS, short, rendimenti) "
      "e non ne tiene una seconda copia",
      all(x in _src_ft512["fonti_titoli"] for x in ("ud.analisti_da(", "ud.fedwatch_da()", "ud.aggiorna_cds(",
                                                    "ud.aggiorna_short(", "ud.rendimenti_datati(", "ud.rendimenti_log(",
                                                    "schede_progetto.deposito_oltre_la_tabella("))
      and "eps_trend" not in _src_ft512["fonti_titoli"] and "np.log(" not in _src_ft512["fonti_titoli"]
      and "catena_fedwatch(" not in _src_ft512["fonti_titoli"])

# --- i future CME: aperti da domenica alle 18 a venerdi' alle 17 di New York, con la pausa delle 17 ---
_NY512 = FT.NEW_YORK
_ap512 = lambda *a: FT.future_aperti(_dtm512.datetime(*a, tzinfo=_NY512))
check("v512 i future CME: chiusi il sabato, la domenica prima delle 18, il venerdi' dalle 17 e nella pausa delle 17; "
      "aperti la domenica dalle 18 e in seduta",
      not _ap512(2026, 10, 24, 12) and not _ap512(2026, 10, 25, 17, 30) and _ap512(2026, 10, 25, 18, 30)
      and not _ap512(2026, 10, 23, 17, 30) and not _ap512(2026, 10, 21, 17, 15) and _ap512(2026, 10, 21, 12)
      # il venerdi' DOPO le 18: alle 17:30 la pausa quotidiana chiude comunque, e quel caso da solo non distingue una
      #   settimana che finisce il venerdi' da una che continua
      and not _ap512(2026, 10, 23, 20, 0) and _ap512(2026, 10, 22, 20, 0))

# --- la resa: le cadenze, i cambi, la cosa da cercare in rete ---
_s512 = FT.sintesi(_d512, _g512, adesso=_dtm512.datetime(2026, 10, 24, 18, tzinfo=_UTC512))
check("v512 la resa: ogni quanto cambia ciascun dato (le cinque fonti e la pipeline), gli analisti CAMBIATI col prima e "
      "dopo, FedWatch col mercato dei future chiuso il sabato e la riunione con la pipeline accanto, il CDS rifatto coi "
      "giorni conservati, il trimestre ritrovato da Nasdaq, e DA CERCARE IN RETE il regolamento FINRA che il calendario "
      "dava pubblicato e l'API no, e la tabella di BBB",
      all(nome in _s512 for _k, nome, _t in FT.CADENZE) and FT.CADENZA_PIPELINE in _s512
      and "CAMBIATI in 1: AAA (utile atteso 2,00 → 2,50; target mediano 100,00 → 110,00; rialzi a 30 g 1 → 2)" in _s512
      and "mercato dei future CHIUSO" in _s512 and "(nel run della pipeline: 0,20)" in _s512
      and "misure rifatte sul giorno nuovo" in _s512 and "conservati in memoria/cds_sessione.jsonl" in _s512
      and "COMPLETATA da Nasdaq: AAA" in _s512 and "verificato sul 30/06/2026" in _s512
      and "il calendario di FINRA dava il regolamento 2026-10-15 pubblicato il 20/10/2026" in _s512
      # v513 — la tabella di BBB si cerca nel COMUNICATO UFFICIALE, coi confronti del comunicato stesso (la frase di prima,
      #   «i conti dell'ultimo trimestre (comunicato o 10-Q)», non diceva con quali confronti)
      and "il comunicato ufficiale di BBB sui risultati depositati il" in _s512
      and "COI CONFRONTI DEL COMUNICATO STESSO" in _s512, _s512[-1500:])
_s512n = FT.sintesi(_d512, {}, adesso=_dtm512.datetime(2026, 10, 24, 18, tzinfo=_UTC512))
check("v512 senza lettura alla fonte la resa lo dice in testa e manda a cercare in rete consenso e FedWatch",
      "NESSUNA lettura alla fonte in questo giro" in _s512n and "ANALISTI: NON letti" in _s512n
      and "probabilita' della prossima riunione Fed" in _s512n)

# --- la riga dei ricavi dichiara la fonte di un trimestre che la tabella della pipeline non portava ---
import schede_progetto as _SP512
_rr512 = _SP512.riga_ricavi({"tv": {"conto_trim": [dict(_u512)] + _ct512 + [{"trim": "2025-09-30", "ricavi": 519000000}]}})
check("v512 la riga dei ricavi dichiara la fonte del trimestre ritrovato: " + str(_rr512),
      "al 2026-09-30, da Nasdaq: la tabella della pipeline non lo porta ancora" in (_rr512 or "")
      and "sullo stesso trimestre dell'anno prima" in (_rr512 or ""))

# --- il comando unico, la scheda, il formato e /aggiorna ---
_coman512 = [AN.comandi(f)[:2] for f in ("pre-market", "seduta", "after-hours", "chiuso")]
_fmt512 = (_ROOT / "memoria" / "FORMATO_ANALISI.md").read_text(encoding="utf-8")
_ag512 = (_ROOT / ".claude" / "commands" / "aggiorna.md").read_text(encoding="utf-8")
check("v512 il comando unico esegue fonti_titoli insieme alle fonti dirette, PRIMA degli altri; la sua memoria dei giorni "
      "di ICE si committa; la scheda ha la sezione e la voce del registro; il formato porta lo strumento, la chiave e la "
      "regola del dato vecchio; /aggiorna lo dichiara fuori con la sua ragione (v387)",
      AN.PRIMA == ("fonti_dirette.py", "fonti_titoli.py") and "fonti_titoli.py" in AN.STRUMENTI
      and all(c[1][1][0] == "fonti_titoli.py" for c in _coman512)
      and any(str(p).endswith("memoria/cds_sessione.jsonl") for p in AN.MEMORIE)
      and [s[0] for s in SC.SEZIONI][1:3] == ["freschezza", "freschezza_titoli"] and "fonti_titoli" in SC.CATALOGO
      and "freschezza_titoli" in SC.REGISTRO and "`python3 scripts/fonti_titoli.py`" in _fmt512
      and "[freschezza_titoli]" in _fmt512 and "Un dato vecchio non si usa come se fosse di oggi" in _fmt512
      and "`scripts/fonti_titoli.py` resta **fuori**" in _ag512)
check("v512 le fonti dirette non dicono piu' «Yahoo 429» come fatto, e rimandano ai dati per titolo letti alla fonte",
      "Yahoo 429" not in _solo_codice_py((_ROOT / "scripts" / "fonti_dirette.py").read_text(encoding="utf-8"))
      and not any("analisti" in x or "vendite allo scoperto" in x for x in FD.SOLO_PIPELINE)
      and "FedWatch" in FD.RILETTI_PER_TITOLO
      and "riletti alla fonte da scripts/fonti_titoli.py" in "\n".join(FD.sintesi(_g511, adesso=_dt511(2026, 10, 14, 8, 10, tzinfo=_tz511.utc))))

# ══ v512 — PERIODI IN FORMAZIONE LETTI COME CONCLUSI: la ricerca in tutto il sistema, e il calendario di fine anno ═══
import rotazione as _R512
_NYz512 = _R512.brief.NEW_YORK
def _barre512(n, ultimo, prezzo=100.0):
    """n barre giornaliere fino al giorno `ultimo` (ISO), una per giorno di calendario: per le misure basta l'ordine."""
    from datetime import date as _d, timedelta as _td
    u = _d.fromisoformat(ultimo)
    return [{"t": (u - _td(days=n - 1 - i)).isoformat(), "o": prezzo, "h": prezzo + 1, "l": prezzo - 1,
             "c": prezzo + (i % 5) * 0.1, "v": 1000} for i in range(n)]
_bt512 = _barre512(260, "2026-10-23")
_bt512.append({"t": "2026-10-26", "o": 100.0, "h": 160.0, "l": 40.0, "c": 150.0, "v": 10})      # la seduta di oggi, a meta'
_vq512 = _R512.brief.quota
_R512.brief.quota = lambda tk: {"p": 150.0}
try:
    _te_aperta512 = _R512.brief.tecnica("ZZZ", d=_bt512, adesso=_dtm512.datetime(2026, 10, 26, 13, tzinfo=_NYz512))
    _te_chiusa512 = _R512.brief.tecnica("ZZZ", d=_bt512, adesso=_dtm512.datetime(2026, 10, 26, 16, 30, tzinfo=_NYz512))
    _te_ref512 = _R512.brief.tecnica("ZZZ", d=_bt512[:-1], adesso=_dtm512.datetime(2026, 10, 26, 13, tzinfo=_NYz512))
finally:
    _R512.brief.quota = _vq512
check("v512 la tecnica a seduta aperta si misura sulle sedute CONCLUSE: ATR, medie, massimo dell'anno e supporto senza la "
      "barra di oggi (che qui ha un'escursione di 120 punti), il prezzo resta quello della quota; dopo la campana la barra "
      "entra; e lo si dichiara",
      _te_aperta512["atr"] == _te_ref512["atr"] and _te_aperta512["sma20"] == _te_ref512["sma20"]
      and _te_aperta512["max52"] == _te_ref512["max52"] and _te_aperta512["supporto20"] == _te_ref512["supporto20"]
      and _te_aperta512["seduta"] == "2026-10-23" and _te_aperta512["chiusura_prec"] == _bt512[-2]["c"]
      and _te_aperta512["px"] == 150.0 and _te_aperta512["in_formazione"] is True
      and _te_chiusa512["in_formazione"] is False and _te_chiusa512["max52"] == 160.0 and _te_chiusa512["seduta"] == "2026-10-26")
check("v512 una regola sola per la barra in formazione: rotazione.seduta_in_corso chiama brief.barra_in_formazione",
      "brief.barra_in_formazione(barre, adesso)" in _corpo_di(_solo_codice_py((_ROOT / "scripts" / "rotazione.py").read_text(encoding="utf-8")), "seduta_in_corso")
      and _R512.seduta_in_corso(_bt512, _dtm512.datetime(2026, 10, 26, 13, tzinfo=_NYz512)) is True
      and _R512.seduta_in_corso(_bt512, _dtm512.datetime(2026, 10, 26, 16, 0, tzinfo=_NYz512)) is False)

# --- il calendario fiscale di fine anno ---
check("v512 la finestra di fine anno: da ottobre a dicembre l'anno in corso, a gennaio quello appena chiuso, fuori spento "
      "(il mese di New York: alle 01 di Roma del 1/10 a New York e' ancora settembre)",
      _R512.anno_fiscale(_dtm512.datetime(2026, 10, 25, 12, tzinfo=_NYz512)) == (2026, True)
      and _R512.anno_fiscale(_dtm512.datetime(2027, 1, 15, 12, tzinfo=_NYz512)) == (2026, True)
      and _R512.anno_fiscale(_dtm512.datetime(2026, 9, 30, 20, tzinfo=_NYz512)) == (None, False)
      and _R512.anno_fiscale(_dtm512.datetime(2026, 10, 1, 2, 0, tzinfo=_UTC512)) == (None, False)
      and _R512.anno_fiscale(_dtm512.datetime(2027, 2, 1, 12, tzinfo=_NYz512)) == (None, False))
_ba512 = [{"t": "2025-12-30", "c": 100.0, "v": 10}, {"t": "2025-12-31", "c": 80.0, "v": 10},
          {"t": "2026-01-02", "c": 70.0, "v": 100}, {"t": "2026-06-01", "c": 50.0, "v": 300},
          {"t": "2026-10-23", "c": 40.0, "v": 100}, {"t": "2026-10-26", "c": 10.0, "v": 5}]
_fa512 = _R512.fine_anno(_ba512, 2026, adesso=_dtm512.datetime(2026, 10, 26, 13, tzinfo=_NYz512))
_vw512 = (70 * 100 + 50 * 300 + 40 * 100) / 500
_fg512 = _R512.fine_anno(_ba512[:-1] + [{"t": "2026-12-31", "c": 45.0, "v": 100}, {"t": "2027-01-14", "c": 54.0, "v": 50}],
                         2026, adesso=_dtm512.datetime(2027, 1, 15, 12, tzinfo=_NYz512))
check("v512 il risultato dell'anno: base l'ultima chiusura dell'anno prima (non il primo giorno), fine l'ultima seduta "
      "CONCLUSA (quella di oggi, a meta', resta fuori), il prezzo medio pesato sui volumi; a gennaio l'anno chiuso e il "
      "mese nuovo finora; senza la fine dell'anno prima un buco: " + str(_fa512),
      _fa512 and _fa512["base_t"] == "2025-12-31" and abs(_fa512["anno_pct"] - (40 / 80 - 1) * 100) < 1e-9
      and _fa512["fine_t"] == "2026-10-23" and abs(_fa512["vwap"] - _vw512) < 1e-9
      and abs(_fa512["dist_vwap_pct"] - (40 / _vw512 - 1) * 100) < 1e-9 and "dopo_pct" not in _fa512
      and _fg512["fine_t"] == "2026-12-31" and abs(_fg512["anno_pct"] - (45 / 80 - 1) * 100) < 1e-9
      and abs(_fg512["dopo_pct"] - (54 / 45 - 1) * 100) < 1e-9
      and _R512.fine_anno([{"t": "2026-03-02", "c": 5.0, "v": 1}], 2026) is None)
_ofa512 = {"fine_anno": {"attivo": True, "anno": 2026, "voci": [
    {"tk": "PIC", "ruolo": "posizione", "cap": 3.8e9, **_fa512},
    {"tk": "GRA", "ruolo": "sorvegliato", "cap": 400e9, **dict(_fa512, anno_pct=-10.0)},
    {"tk": "SU", "ruolo": "sorvegliato", "cap": 50e9, **dict(_fa512, anno_pct=12.0)},
    {"tk": "NEW", "ruolo": "sorvegliato", "cap": 1e9, "assente": "corta"},
    {"tk": "ROT", "ruolo": "sorvegliato", "cap": 1e9, "assente": "non lette"}]}}
_rfa512 = "\n".join(_R512.righe_fine_anno(_ofa512))
_rfa512s = "\n".join(_R512.righe_fine_anno({"fine_anno": {"attivo": False}}))
check("v512 il blocco di fine anno: la misura con fonte, i nomi in PERDITA dal peggiore (non quelli in guadagno), la "
      "capitalizzazione e dove la regolarita' e' misurata o e' rumore, la storia corta e i prezzi non letti detti come "
      "due cose diverse; fuori finestra una riga che dice che e' spento",
      _rfa512.index("  PIC — anno 2026: -50,0%") < _rfa512.index("  GRA — anno 2026: -10,0%") and "  SU —" not in _rfa512
      and "3,8 mld $ (piccola o media" in _rfa512 and "400,0 mld $ (grande: qui e' rumore)" in _rfa512
      and "in perdita sull'anno 2026: 2 su 3 nomi" in _rfa512 and all(m in _rfa512 for m in _R512.FINE_ANNO_MISURA)
      and "storia tagliata: n.d., non uno zero): NEW" in _rfa512 and "non e' 'nessuna perdita'): ROT" in _rfa512
      and _rfa512s.startswith("CALENDARIO FISCALE DI FINE ANNO — fuori finestra") and _rfa512s.count("\n") == 0)
_lib512 = (_ROOT / "memoria" / "LIBRO.md").read_text(encoding="utf-8")
check("v512 i numeri della misura stampati dal blocco sono quelli del libro (§1ter), dove sta il metodo: un numero, un "
      "posto (v436), e la decisione del CEO e' scritta con le sue parole",
      all(x in _lib512 for x in ("ottobre −1,31 (t −1,8)", "dicembre −2,71", "gennaio +7,30 (t +3,8)", "gennaio t +1,6",
                                  "regge solo gennaio (t +2,1)", "2018 −13,0", "+21,6"))
      and "decidi tu in base al fatto che sia rumore o utile" in _lib512 and "*\"2no\"*" in _lib512
      and "1,31 punti al mese" in _R512.FINE_ANNO_MISURA[0] and "t +3,8" in _R512.FINE_ANNO_MISURA[0])
_crt512 = _solo_codice_py((_ROOT / "scripts" / "rotazione.py").read_text(encoding="utf-8"))
check("v512 collegamento: raccogli costruisce il calendario sulle stesse barre (a gennaio le posizioni coi cinque anni), "
      "e la resa lo stampa dopo la watchlist; la scheda lo porta nella sua sezione",
      '"fine_anno": fa,' in _corpo_di(_crt512, "raccogli") and "fine_anno(_serie, _fa_anno)" in _corpo_di(_crt512, "raccogli")
      and "righe_fine_anno(o)" in _crt512[_crt512.index('if __name__ == "__main__":'):]
      and "fine_anno" in SC.REGISTRO and any(t == "fine_anno" for t, _ in SC.SEZIONI)
      and any(b.sezione == "fine_anno" for b in SC.CATALOGO["rotazione"].blocchi))

# ══════════════ v513 — I CONTI DAL COMUNICATO UFFICIALE (scelta del CEO del 25/10/2026: «A») ══════════════
import json as _js513, copy as _cp513, tempfile as _tf513
import brief as _BR513
_dir513 = Path(_tf513.mkdtemp())


def _reg513(comunicati, preliminari=None, nome="r.json"):
    p = _dir513 / nome
    p.write_text(_js513.dumps({"comunicati": comunicati, "preliminari": preliminari or []}), encoding="utf-8")
    return p


_E513 = {"ticker": "BNK", "trim": "2026-09-30", "periodo": "3° trimestre 2026", "valuta": "USD", "unita": 1000000,
         "voci": {"ricavi": "Net revenue - reported", "utile": "Net income"},
         "ricavi": 50172, "ricavi_anno_prima": 46427, "ricavi_trim_prima": 57347,
         "utile": 15305, "utile_anno_prima": 14393, "utile_trim_prima": 21155,
         "fonte": "BNK, 3Q26 Earnings Release", "link": "https://www.sec.gov/x.htm",
         "data_comunicato": "2026-10-13", "verificato_il": "2026-10-25"}
# la tabella di un ALTRO fornitore: il trimestre di un anno prima coincide col comunicato, quello prima NO (52,852 contro
#   57,347 — il caso vero di JPM il 25/10/2026), e c'e' un trimestre di un anno prima che una formula per posizione o per
#   data sulla tabella prenderebbe
_CT513 = [{"trim": "2026-06-30", "ricavi": 52852e6, "utile": 21155e6},
          {"trim": "2026-03-31", "ricavi": 49833e6, "utile": 16494e6},
          {"trim": "2025-12-31", "ricavi": 45796e6, "utile": 13025e6},
          {"trim": "2025-09-30", "ricavi": 46430e6, "utile": 14393e6}]
_D513 = {"updated_at": "2026-10-25T14:00:00Z", "portfolio": [],
         "watchlist": [{"ticker": "BNK", "tv": {"conto_trim": _cp513.deepcopy(_CT513)}}], "macro": {}}

# --- il registro vero ---
_rv513 = FT.leggi_ufficiali()
_pos513, _x513, _sorv513 = _BR513.leggi_libro()
_univ513 = {x["tk"] for x in _pos513} | {x["tk"] for x in _sorv513}
check("v513 il registro vero dei comunicati si legge senza difetti, ogni nome e' del libro, e ogni comunicato porta "
      "link, data, verifica e il confronto sull'anno prima stampato dal comunicato stesso",
      _rv513["stato"] == "letto" and not _rv513["difetti"] and len(_rv513["comunicati"]) >= 1
      and all(e["ticker"] in _univ513 for e in _rv513["comunicati"] + _rv513.get("preliminari", []))
      and all(e.get("ricavi_anno_prima") is not None for e in _rv513["comunicati"]),
      str(_rv513["difetti"]) + " fuori dal libro: " + str([e["ticker"] for e in _rv513["comunicati"]
                                                           if e["ticker"] not in _univ513]))

# --- i difetti, ciascuno col suo motivo ---
_dif513 = {
    "senza link": ({k: v for k, v in _E513.items() if k != "link"}, "manca il campo «link»"),
    "trim illeggibile": (dict(_E513, trim="30/09/2026"), "«trim» non e' una data"),
    "comunicato prima della chiusura": (dict(_E513, data_comunicato="2026-09-29"), "non cade entro"),
    "comunicato troppo tardi": (dict(_E513, data_comunicato="2027-01-15", verificato_il="2027-01-16"), "non cade entro"),
    "verifica prima del comunicato": (dict(_E513, verificato_il="2026-10-12"), "la verifica e' precedente"),
    "link non https": (dict(_E513, link="http://x"), "non e' un indirizzo https"),
    "unita' nulla": (dict(_E513, unita=0), "«unita» non e' un numero positivo"),
    "ricavi negativi": (dict(_E513, ricavi=-5), "«ricavi» non e' positivo"),
    "utile senza voce": (dict(_E513, voci={"ricavi": "Net revenue"}), "manca la voce del comunicato per «utile»"),
    "testo al posto del numero": (dict(_E513, utile="15.305"), "«utile» non e' un numero"),
    "booleano al posto del numero": (dict(_E513, ricavi_trim_prima=True), "«ricavi_trim_prima» non e' un numero"),
}
_mot513 = {}
for _k513, (_e513, _m513) in _dif513.items():
    _mot513[_k513] = (FT.difetti_ufficiale(_e513), _m513)
_dup513 = FT.leggi_ufficiali(_reg513([_E513, dict(_E513)], [{"ticker": "BNK", "deposito": "2026-10-13"}], "dup.json"))
check("v513 ogni difetto del registro e' nominato col suo motivo, il comunicato buono non ne ha, lo stesso trimestre "
      "due volte e un preliminare senza nota non si usano",
      not FT.difetti_ufficiale(_E513) and all(any(m in x for x in dd) for dd, m in _mot513.values())
      and len(_dup513["comunicati"]) == 1 and any("due volte" in "; ".join(m) for _c, m in _dup513["difetti"])
      and any(c.startswith("preliminare") and "«nota»" in "; ".join(m) for c, m in _dup513["difetti"])
      and not _dup513["preliminari"],
      str({k: v[0] for k, v in _mot513.items() if not any(v[1] in x for x in v[0])}) + str(_dup513["difetti"]))
check("v513 un registro che non c'e' e uno illeggibile sono due stati diversi, e nessuno dei due inventa comunicati",
      FT.leggi_ufficiali(_dir513 / "non_c_e.json")["stato"] == "assente"
      and (lambda p: (p.write_text("{rotto", encoding="utf-8"), FT.leggi_ufficiali(p))[1]["stato"])(_dir513 / "rotto.json")
      == "illeggibile")

# --- una definizione sola per confronto ---
_ok513 = FT.leggi_ufficiali(_reg513([_E513]))
_d1 = _cp513.deepcopy(_D513)
_es1 = FT.applica_ufficiali(_d1, _ok513)
_r1 = _d1["watchlist"][0]
_q1 = SP.ultimo_trimestre(_r1) or {}
_atteso_yoy = (50172 / 46427 - 1) * 100
_atteso_qoq = (50172 / 57347 - 1) * 100
_sbagliato_qoq = (50172e6 / 52852e6 - 1) * 100
check("v513 il trimestre del comunicato entra in cima alla tabella e si confronta SOLO coi trimestri del comunicato: "
      "sul trimestre prima la tabella dice 52,852 e il comunicato 57,347, e la variazione e' quella del comunicato",
      _es1.get("BNK", {}).get("esito") == "aggiunto" and _q1.get("trim") == "2026-09-30"
      and _q1.get("yoy") is not None and abs(_q1["yoy"] - _atteso_yoy) < 1e-9
      and _q1.get("qoq") is not None and abs(_q1["qoq"] - _atteso_qoq) < 1e-9
      and abs(_q1["qoq"] - _sbagliato_qoq) > 1 and len(_r1["tv"]["conto_trim"]) == len(_CT513) + 1,
      f"{_q1.get('yoy')} {_q1.get('qoq')} attesi {_atteso_yoy} {_atteso_qoq}")
_d2 = _cp513.deepcopy(_D513)
FT.applica_ufficiali(_d2, FT.leggi_ufficiali(_reg513([{k: v for k, v in _E513.items()
                                                       if not k.endswith(("_anno_prima", "_trim_prima"))}], nome="nc.json")))
_q2 = SP.ultimo_trimestre(_d2["watchlist"][0]) or {}
check("v513 un comunicato che non stampa trimestri di confronto da' variazioni n.d.: non le prende dalla tabella, che "
      "il trimestre di un anno prima ce l'ha",
      _q2.get("trim") == "2026-09-30" and _q2.get("yoy") is None and _q2.get("qoq") is None, str(_q2))
_d3 = _cp513.deepcopy(_D513)
_d3["watchlist"][0]["tv"]["conto_trim"].insert(0, {"trim": "2026-09-30", "ricavi": 48000e6, "utile": 15000e6})
_es3 = FT.applica_ufficiali(_d3, _ok513)
_ct3 = _d3["watchlist"][0]["tv"]["conto_trim"]
_d4 = _cp513.deepcopy(_D513)
_d4["watchlist"][0]["tv"]["conto_trim"].insert(0, {"trim": "2026-12-31", "ricavi": 51000e6, "utile": 15000e6})
_prima4 = _cp513.deepcopy(_d4["watchlist"][0]["tv"]["conto_trim"])
_es4 = FT.applica_ufficiali(_d4, _ok513)
check("v513 sullo STESSO trimestre il comunicato prende il posto della riga dell'altro fornitore; un comunicato PIU' "
      "VECCHIO dell'ultimo trimestre della tabella non entra (messo in mezzo, farebbe da confronto a un'altra "
      "definizione) e si dice; un nome che il sistema non segue non entra",
      _es3["BNK"]["esito"] == "sostituito" and len(_ct3) == len(_CT513) + 1
      and _ct3[0].get("confronti") and abs(_ct3[0]["ricavi"] - 50172e6) < 1
      and sum(1 for x in _ct3 if x["trim"] == "2026-09-30") == 1
      and _es4["BNK"]["esito"] == "superato" and _d4["watchlist"][0]["tv"]["conto_trim"] == _prima4
      and FT.applica_ufficiali(_cp513.deepcopy(_D513), {"comunicati": [dict(_E513, ticker="ZZZ")]})["ZZZ"]["esito"]
      == "non seguito")
_tc513 = FT.testo_confronto(_es1["BNK"])
check("v513 il confronto con la pipeline sugli stessi trimestri DICHIARA quali voci coincidono e quali no, coi due "
      "numeri — e non sceglie: i numeri restano quelli del comunicato",
      "coincidono con la pipeline: ricavi del 30/09/2025, utile del 30/09/2025, utile del 30/06/2026" in _tc513
      and "NON coincidono: ricavi del 30/06/2026 (57,347 contro 52,852 mld USD)" in _tc513
      and "valgono i confronti del comunicato" in _tc513, _tc513)

# --- la resa: coperto, ancora fermo, preliminare, e la frase sulle due definizioni ---
_dS513 = {"updated_at": "2026-10-25T14:00:00Z", "portfolio": [], "macro": {}, "watchlist": [
    {"ticker": "BNK", "tv": {"conto_trim": _cp513.deepcopy(_CT513)}},
    {"ticker": "OLD", "tv": {"conto_trim": [{"trim": "2026-03-31", "ricavi": 10e9}]}},
    {"ticker": "PRE", "tv": {"conto_trim": [{"trim": "2026-06-30", "ricavi": 5e9}]}},
    {"ticker": "LIM", "tv": {"conto_trim": [{"trim": "2026-03-31", "ricavi": 9e9}]}},
    {"ticker": "OLT", "tv": {"conto_trim": [{"trim": "2026-03-31", "ricavi": 9e9}]}}]}
_fe513 = {"BNK": {"dep": "2026-10-13", "gg": 105, "trim": "2026-06-30", "irregolare": False},
          "OLD": {"dep": "2026-10-20", "gg": 203, "trim": "2026-03-31", "irregolare": False},
          "PRE": {"dep": "2026-10-20", "gg": 112, "trim": "2026-06-30", "irregolare": True},
          # il confine della regola delle schede: 101 giorni dopo il trimestre del comunicato e' coperto, 102 no
          "LIM": {"dep": "2026-10-09", "gg": 192, "trim": "2026-03-31", "irregolare": False},
          "OLT": {"dep": "2026-10-10", "gg": 193, "trim": "2026-03-31", "irregolare": False}}
_regS513 = _reg513([_E513, dict(_E513, ticker="OLD", trim="2026-06-30", data_comunicato="2026-07-20",
                                verificato_il="2026-07-21"),
                    dict(_E513, ticker="LIM", trim="2026-06-30", data_comunicato="2026-07-20", verificato_il="2026-07-21"),
                    dict(_E513, ticker="OLT", trim="2026-06-30", data_comunicato="2026-07-20", verificato_il="2026-07-21")],
                   [{"ticker": "PRE", "deposito": "2026-10-20", "nota": "ricavi stimati fra 1 e 2 miliardi",
                     "link": "https://x", "verificato_il": "2026-10-25"}], "sint.json")
_gS513 = {"letto": "2026-10-25T16:00:00+00:00", "sec": {"esito": "letto", "per_titolo": {}},
          "trimestri": {"esito": "letto", "ferme": _fe513, "per_titolo": {
              "BNK": {"esito": "sul trimestre in comune (2026-06-30) i ricavi di Nasdaq non coincidono con quelli della "
                               "pipeline: le due fonti non si mescolano", "nuovi": []},
              "OLD": {"esito": "Nasdaq non porta trimestri piu' recenti", "nuovi": []},
              "PRE": {"esito": "Nasdaq non porta trimestri piu' recenti", "nuovi": []},
              "LIM": {"esito": "Nasdaq non porta trimestri piu' recenti", "nuovi": []},
              "OLT": {"esito": "Nasdaq non porta trimestri piu' recenti", "nuovi": []}}}}
_sS513 = FT.sintesi(_dS513, _gS513, adesso=_dtm512.datetime(2026, 10, 25, 18, tzinfo=_UTC512), ufficiali=_regS513)
_cerca513 = _sS513[_sS513.index("DA CERCARE IN RETE"):]
check("v513 la resa: la tabella ferma coperta dal comunicato si dice completata e non si cerca; un comunicato piu' "
      "vecchio del deposito lascia la tabella ferma e il comunicato da cercare; un preliminare registrato non si cerca; "
      "sul confine la regola e' quella delle schede (101 giorni coperto, 102 no)",
      "COMPLETATA dal comunicato ufficiale registrato: BNK" in _sS513 and "LIM (" in _sS513.split("COMPLETATA dal comunicato")[1]
      and "il comunicato ufficiale di BNK" not in _cerca513 and "il comunicato ufficiale di LIM" not in _cerca513
      and "il comunicato ufficiale di OLD sui risultati depositati il 20/10/2026" in _cerca513
      and "il comunicato ufficiale di OLT sui risultati depositati il 10/10/2026" in _cerca513
      and "precedente a quel deposito" in _sS513 and "il comunicato ufficiale di PRE" not in _cerca513
      and "aggiornamento PRELIMINARE, registrato il 25/10/2026: ricavi stimati fra 1 e 2 miliardi" in _sS513
      and "COI CONFRONTI DEL COMUNICATO STESSO" in _cerca513, _sS513[-2500:])
_gS2 = _cp513.deepcopy(_gS513)
_sS2 = FT.sintesi(_dS513, _gS2, adesso=_dtm512.datetime(2026, 10, 25, 18, tzinfo=_UTC512), ufficiali=_dir513 / "vuoto.json")
check("v513 senza il comunicato, DA CERCARE IN RETE nomina la banca col PERCHE' (le due fonti definiscono i ricavi "
      "diversamente) e il preliminare con la sua avvertenza — non una frase generica",
      "il comunicato ufficiale di BNK sui risultati depositati il 13/10/2026 — sul trimestre in comune Yahoo e Nasdaq non "
      "danno gli stessi ricavi" in _sS2
      and "il comunicato ufficiale di PRE" in _sS2 and "se il deposito e' un preliminare o una guida" in _sS2, _sS2[-1800:])
_rr513 = {s: "\n".join(FT.righe_ufficiali(r, {})) for s, r in (
    ("assente", {"stato": "assente", "comunicati": [], "difetti": []}),
    ("illeggibile", {"stato": "illeggibile", "comunicati": [], "difetti": [("registro", ["ValueError"])]}),
    ("spento", {"stato": "spento", "comunicati": [], "difetti": []}),
    ("vuoto", {"stato": "letto", "comunicati": [], "difetti": [("BNK 2026-09-30", ["manca il campo «link»"])]}))}
check("v513 la riga CONTI DAL COMUNICATO UFFICIALE esce sempre, e assente, illeggibile, spento e vuoto si dicono come "
      "quattro cose diverse; un comunicato scartato si nomina col motivo",
      all(v.startswith("  · CONTI DAL COMUNICATO UFFICIALE") for v in _rr513.values())
      and "registro assente" in _rr513["assente"] and "ILLEGGIBILE" in _rr513["illeggibile"]
      and "spenta" in _rr513["spento"] and "nessun comunicato registrato" in _rr513["vuoto"]
      and "⚠ NON USATO BNK 2026-09-30: manca il campo «link»" in _rr513["vuoto"]
      and "· CONTI DAL COMUNICATO UFFICIALE" in _sS513 and "BNK: 3° trimestre 2026 (al 30/09/2026)" in _sS513
      # le suite non leggono il registro vero, che cresce a ogni trimestre (come carica): senza un percorso, spento
      and "registro non letto (TRADING_FONTI_TITOLI=spenta)" in _s512)

# --- le schede e la tenuta leggono la variazione del comunicato ---
_rc513 = SP.riga_ricavi(_r1) or ""
_pf513 = NL.prove_fondamentali(_r1)
check("v513 la riga dei ricavi dichiara la fonte, la voce e che i confronti sono del comunicato; la tenuta prende la "
      "STESSA variazione (una derivazione sola) e la tabella non e' piu' ferma",
      "dal comunicato ufficiale del 13/10/2026, voce «Net revenue - reported»: i confronti sono quelli del comunicato "
      "stesso" in _rc513 and "+8,1% sullo stesso trimestre dell'anno prima" in _rc513
      and "-12,5% sul trimestre precedente" in _rc513
      and _pf513["ricavi"]["yoy"] is not None and abs(_pf513["ricavi"]["yoy"] - _atteso_yoy) < 1e-9
      and _pf513["ricavi"]["trim"] == "2026-09-30"
      and SP.deposito_oltre_la_tabella(_r1, {"ultimo_deposito": "2026-10-13"}) is None, _rc513)

# --- il collegamento: carica applica il registro, e le suite no ---
_venv513 = os.environ.pop("TRADING_FONTI_TITOLI", None)
try:
    _c513 = FT.carica(_cp513.deepcopy(_D513), percorso=_dir513 / "nessuna_lettura.json", ufficiali=_reg513([_E513]))
    os.environ["TRADING_FONTI_TITOLI"] = "spenta"
    _cs513 = FT.carica(_cp513.deepcopy(_D513), percorso=_dir513 / "nessuna_lettura.json", ufficiali=_reg513([_E513]))
finally:
    os.environ["TRADING_FONTI_TITOLI"] = "spenta"
    if _venv513 is not None:
        os.environ["TRADING_FONTI_TITOLI"] = _venv513
check("v513 collegamento: carica sovrappone il comunicato anche senza una lettura del giro e lo dichiara fra gli esiti; "
      "con TRADING_FONTI_TITOLI=spenta resta la pipeline",
      _c513["watchlist"][0]["tv"]["conto_trim"][0].get("confronti") is not None
      and "comunicato ufficiale per BNK" in _c513["macro"]["_fonti_titoli"]["esiti"]["comunicati"]
      and _cs513["watchlist"][0]["tv"]["conto_trim"] == _CT513)
_fmt513 = (_ROOT / "memoria" / "FORMATO_ANALISI.md").read_text(encoding="utf-8")
check("v513 la regola sta nel formato (dove cercare, cosa trascrivere, i confronti del comunicato, i preliminari) e la "
      "richiesta nel registro, con la sua voce nella scheda completa",
      "`memoria/trimestri_ufficiali.json`" in _fmt513 and "**DEL COMUNICATO STESSO**" in _fmt513
      and "`preliminari`" in _fmt513 and "- `[comunicati]`" in _fmt513 and "comunicati" in SC.REGISTRO
      and any(i == "· CONTI DAL COMUNICATO UFFICIALE" for _s, i in SC.REGISTRO["comunicati"].righe))

# ══════════════ v514 — FLOTTANTE E DILUIZIONE (CEO, 25/10/2026: «Inserisci anche un'analisi del flottante») ══════════════
import statistics as _stat514
from datetime import datetime as _dt514, timezone as _tz514
_OGGI514 = _dt514(2026, 10, 25, 18, tzinfo=_tz514.utc)


def _r514(tk="AAA", va=32.26, vt=7.42, serie=True, fl=363.6e6, sh=403.9e6, tot=371.6e6, fpct=90.0, rot=6.19,
          quot="1998-06-11", nd=None):
    a = {"voce": "Ordinary Shares Number", "al": "2026-06-30", "azioni": tot,
         "serie": [{"trim": "2026-06-30", "azioni": tot}] if serie else [],
         "rotazione": {"pct": rot, "sedute": 63, "dal": "2026-07-28", "al": "2026-10-23", "volume_medio": 1} if rot else None,
         "quotata_dal": quot}
    if va is not None:
        a["var_anno"] = {"da": "2025-06-30", "pct": va}
    if vt is not None:
        a["var_trim"] = {"da": "2026-03-31", "pct": vt}
    r = {"ticker": tk, "azioni": a, "stats": {"float_shares": fl, "shares": sh, "float_pct": fpct}}
    if nd:
        r["short_interest"] = {"flottante_nd": nd}
    return r


_m514 = SP.riga_flottante(_r514(), adesso=_OGGI514)
_c514 = SP.riga_flottante(_r514("CCC", va=None, vt=6.1, fl=109.9e6, sh=112.2e6, tot=228.2e6, fpct=97.9, rot=7.17,
                                quot="2026-05-14"), adesso=_OGGI514)
_n514 = SP.riga_flottante(_r514("NNN", va=-0.8, vt=None, rot=0.5), adesso=_OGGI514)
_t514 = SP.riga_flottante(_r514("TTT", nd="certificati"), adesso=_OGGI514)
_x514 = SP.riga_flottante(_r514("XXX", va=None, vt=None, serie=False, fl=None), adesso=_OGGI514)
_j514 = SP.riga_flottante(dict(_r514(), azioni=dict(_r514()["azioni"], var_anno={"da": "2025-06-30", "pct": None,
                                                                                  "perche": "salto"})), adesso=_OGGI514)
check("v514 la riga del flottante: le azioni del bilancio con la data e la voce, la diluizione sull'anno e sul trimestre "
      "con la base datata e cosa vuol dire per chi tiene un'azione (+32,26% = il 24,4% in meno della societa'), il "
      "flottante dichiarato SENZA data, la rotazione con la banda e le sedute",
      _m514.startswith("flottante: azioni in circolazione al 30/06/2026: 371,6 milioni di azioni (stato patrimoniale")
      and "+32,3% sull'anno (dal 30/06/2025): ogni azione possiede il 24,4% in meno della societa' di allora" in _m514
      and "+7,4% sul trimestre (dal 31/03/2026)" in _m514
      and "flottante 363,6 milioni di azioni (Yahoo, senza la data della rilevazione), il 90,0%" in _m514
      and "il 6,19% del flottante a seduta (molto alta; 63 sedute concluse dal 28/07/2026 al 23/10/2026)" in _m514
      and "quotata dal" not in _m514, _m514)
check("v514 il bilancio con MENO azioni della fonte (emissioni dopo la sua data, MSTR) non si legge come piu' classi; "
      "con PIU' azioni (CBRS: tre classi) il flottante si rilegge sul totale del bilancio e la causa NON si afferma",
      "stato patrimoniale al" not in _m514.split("flottante 363")[1]
      and "ne conta 228,2 milioni di azioni, contro 112,2 milioni di azioni dichiarate dalla fonte (piu' classi di azioni, "
          "o azioni ritirate dopo quella data: i dati qui non dicono quale): sul totale del bilancio il flottante e' il "
          "48,2% (due date diverse)" in _c514
      and SP.quota_flottante(_r514("CCC", fl=109.9e6, sh=112.2e6, tot=228.2e6, fpct=97.9)) == 48.2
      and SP.quota_flottante(_r514()) == 90.0, _c514)
check("v514 i casi detti per quello che sono: le azioni diminuite («in piu' della societa'»), un salto non spiegato, "
      "il certificato (flottante e volume di due specie: niente rotazione), la fonte senza azioni ne' flottante, la "
      "quotazione recente coi vincoli di vendita da verificare nel prospetto",
      "-0,8% sull'anno (dal 30/06/2025): ogni azione possiede lo 0,8% in piu' della societa' di allora" in _n514
      and "(normale;" in _n514
      and "sull'anno n.d. (dal 30/06/2025): fra i trimestri un salto che non e' una diluizione" in _j514
      and "flottante n.d.: le azioni corte sono certificati di deposito americani" in _t514 and "rotazione" not in _t514
      and "azioni in circolazione: la fonte non le pubblica" in _x514 and "flottante: la fonte non lo pubblica" in _x514
      and "quotata dal 14/05/2026 (164 giorni): i vincoli di vendita dopo l'offerta (lock-up)" in _c514
      and "da verificare in rete con la fonte" in _c514
      and SP.riga_flottante({"ticker": "Z"}).startswith("flottante: snapshot precedente alla v514"),
      str([_n514, _j514, _t514, _x514]))
check("v514 le bande e l'aritmetica: la rotazione sotto 1% normale, da 1 a 3 alta, da 3 molto alta (il bordo dal lato "
      "alto); +25% di azioni = il 20,0% in meno della societa' per azione; sopra il miliardo le azioni in miliardi",
      SP.banda_rotazione(0.99) == "normale" and SP.banda_rotazione(1.0) == "alta" and SP.banda_rotazione(2.99) == "alta"
      and SP.banda_rotazione(3.0) == "molto alta" and SP.banda_rotazione(None) is None
      and "il 20,0% in meno" in SP.testo_diluizione({"da": "2025-06-30", "pct": 25.0}, "sull'anno")
      and SP.testo_diluizione({"da": "2025-06-30", "pct": 0.0}, "sull'anno") == "0,0% sull'anno (dal 30/06/2025)"
      and SP._az(13.176e9) == "13,18 miliardi di azioni" and SP._az(371.6e6) == "371,6 milioni di azioni")
_righe514 = {"AAA": _r514("AAA"), "CCC": _r514("CCC", va=None, vt=6.1, fl=109.9e6, sh=112.2e6, tot=228.2e6, fpct=97.9,
                                                rot=7.17, quot="2026-05-14"),
             "NNN": _r514("NNN", va=-3.0, rot=0.5), "TTT": _r514("TTT", va=12.0, rot=0.03, nd="certificati"),
             "OLD": {"ticker": "OLD", "stats": {}}}
_bl514 = "\n".join(SP.blocco_flottante(_righe514, ["AAA", "CCC"], ["NNN", "TTT", "OLD"], adesso=_OGGI514))
_bv514 = "\n".join(SP.blocco_flottante({"OLD": {"ticker": "OLD"}}, ["OLD"], [], adesso=_OGGI514))
check("v514 il blocco in testa: le convenzioni dette per tali, la diluizione forte e le azioni diminuite ordinate, la "
      "rotazione molto alta con la MEDIANA DEL GIORNO calcolata (non scritta a mano: v410) e senza i certificati, il "
      "flottante ridotto letto sul totale del bilancio, le quotazioni recenti, chi non ha la misura nominato",
      "convenzioni, non dati (v240)" in _bl514
      and "diluizione forte sull'anno: AAA +32,3% (in posizione) · TTT +12,0% (sorvegliato)" in _bl514
      and "azioni diminuite sull'anno: NNN -3,0%" in _bl514
      and "rotazione molto alta del flottante: CCC 7,2% · AAA 6,2% — la mediana di oggi fra 3 nomi e' "
          + SP._n(_stat514.median([6.19, 7.17, 0.5]), 2) + "% a seduta" in _bl514
      and "TTT 0,0" not in _bl514 and "flottante ridotto: CCC 48,2%" in _bl514
      and "quotate da poco (vincoli di vendita da verificare nel prospetto): CCC dal 14/05/2026" in _bl514
      and "senza la misura in questo snapshot: OLD" in _bl514
      and "snapshot precedente alla v514" in _bv514, _bl514)
_dg514 = {"updated_at": "2026-10-25T14:00:00Z", "macro": {}, "portfolio": [],
          "watchlist": [dict(_r514("AAA"), name="Alfa", price_asof="2026-10-23")]}
_g514 = SP.genera(_dg514, ["AAA"], [])
check("v514 collegamento ESEGUITO: genera stampa il blocco in testa dopo le vendite allo scoperto e la riga «flottante:» "
      "nella scheda del nome",
      "FLOTTANTE E DILUIZIONE" in _g514 and _g514.index("VENDITE ALLO SCOPERTO") < _g514.index("FLOTTANTE E DILUIZIONE")
      and "\n  flottante: azioni in circolazione al 30/06/2026" in _g514
      and _g514.index("FLOTTANTE E DILUIZIONE") < _g514.index("AAA [POSIZIONE]"))
import comuni as _CM514
check("v514 una regola sola per il trimestre trovato per data: le schede delegano a comuni.trimestre_a, che usa anche la "
      "pipeline",
      "return comuni.trimestre_a(q, data, giorni, tolleranza)" in _corpo_di(
          (_ROOT / "scripts" / "schede_progetto.py").read_text(encoding="utf-8"), "_trimestre_a")
      and SP._trimestre_a([{"trim": "2025-06-30"}], "2026-06-30", 365) == {"trim": "2025-06-30"}
      and _CM514.trimestre_a([{"trim": "2025-03-31"}], "2026-06-30", 365) is None)
_f514 = (_ROOT / "memoria" / "FORMATO_ANALISI.md").read_text(encoding="utf-8")
check("v514 la regola sta nel formato (la diluizione, il flottante sul totale, i vincoli di vendita dal prospetto e mai "
      "dalle ricostruzioni dei giornali) e la richiesta nel registro, con la sua voce e il suo blocco nella scheda",
      "**FLOTTANTE E" in _f514 and "quanta società" in _f514 and "lock-up" in _f514
      and "mai dalle\n   ricostruzioni dei giornali" in _f514 and "- `[flottante]`" in _f514
      and "flottante" in SC.REGISTRO and any(b.sezione == "flottante" for b in SC.CATALOGO["schede_progetto"].blocchi))

# ═══════ v515 — UN CAMPO DI FORMA SBAGLIATA E' UN DATO CHE MANCA, MAI «NESSUN NOME» (il flottante sovrascritto) ═══════
# Il primo run della v514 ha pubblicato in «azioni» il dizionario dello Z-Score, e il blocco in testa ha scritto
# «diluizione forte sull'anno: nessun nome» con MSTR a +32%: una misura assente letta come una misura nulla (v205, v406).
# Lo stato si COSTRUISCE con la forma vera del campo sbagliato (misurata sul data.json del 30/10).
_alt515 = {"altman_z": 2.04, "altman_missing": 0, "altman_model": "Z''", "altman_al": "2026-06-30"}
_righe515 = {"AAA": _r514("AAA"), "BAD": {"ticker": "BAD", "azioni": dict(_alt515), "stats": {"float_pct": 90.0}}}
_b515 = "\n".join(SP.blocco_flottante(_righe515, ["AAA"], ["BAD"], adesso=_OGGI514))
_s515 = "\n".join(SP.blocco_flottante({"BAD": _righe515["BAD"]}, ["BAD"], [], adesso=_OGGI514))
_rf515 = SP.riga_flottante(_righe515["BAD"], adesso=_OGGI514)
check("v515 il campo «azioni» con un'altra forma (lo Z-Score) non e' una misura: azioni_di lo rifiuta, la riga lo dice, "
      "il blocco lo nomina fra chi non ha la misura e — se nessuno ce l'ha — non scrive «nessun nome» sulla diluizione",
      SP.azioni_di(_righe515["BAD"]) is None and SP.azioni_di(_r514()) is not None
      and SP.azioni_di({"azioni": {"serie": []}}) is not None and SP.azioni_di({"azioni": None}) is None
      and "non ha la forma che la pipeline scrive" in _rf515 and "snapshot precedente" not in _rf515
      and "senza la misura in questo snapshot: BAD" in _b515 and "AAA +32,3%" in _b515
      and "nessun nome" not in _s515 and "non ha la forma che la pipeline scrive" in _s515
      and SP.flottante_su_totale(_righe515["BAD"]) is None and SP.quota_flottante(_righe515["BAD"]) == 90.0, _b515)

# ═══════ v516 — IL CAMBIO EURO/DOLLARO NELLE OPERAZIONI (CEO, 30/10/2026) ═══════
# «in futuro quando effettuo operazioni (con broker sella X trading) valuta anche il cambio euro dollaro». Lo stato si
# COSTRUISCE (v425): operazioni con cambi diversi, una vendita, una riga illeggibile, una posizione coperta in parte.
_tx516 = """## 1decies. OPERAZIONI E CAMBIO EURO/DOLLARO — prova
| Data | Ticker | Operazione | Azioni | Prezzo $ | EUR/USD | Fonte del cambio | Note |
|---|---|---|---|---|---|---|---|
| 02/03/2026 | AAA | acquisto | 10 | 100,00 | 1,0000 | BCE | |
| 03/03/2026 | AAA | acquisto | 10 | 120,00 | 1,2000 | broker | |
| 04/03/2026 | AAA | vendita | 10 | 130,00 | 1,1000 | BCE | |
| 05/03/2026 | BBB | acquisto | 5 | 50,00 | 1,1000 | BCE | |
| 06/03/2026 | CCC | acquisto | 7 | 10,00 |  | BCE | cambio non annotato |
## 2. ALTRO
| 01/01/2026 | ZZZ | acquisto | 1 | 1 | 1 | x | fuori sezione |
"""
_op516 = NL.leggi_operazioni(_tx516)
_cA516 = NL.carico_in_euro(_op516, "AAA")
check("v516 il registro §1decies si legge dentro il suo titolo (la riga di un'altra sezione no), le date si portano in "
      "AAAA-MM-GG, il verso dall'operazione; senza la sezione None, che e' diverso da «nessuna operazione» (v389)",
      len(_op516) == 5 and {o["tk"] for o in _op516} == {"AAA", "BBB", "CCC"} and _op516[0]["data"] == "2026-03-02"
      and _op516[2]["verso"] == "vendita" and _op516[1]["fx"] == 1.2 and NL.leggi_operazioni("## 1. POSIZIONI\n") is None
      and NL.leggi_operazioni("## 1decies. OPERAZIONI E CAMBIO\n") == [])
check("v516 il carico in euro e' a COSTO MEDIO PONDERATO: due acquisti a cambi diversi (1.000 $ a 1,00 = 1.000 €, 1.200 $ "
      "a 1,20 = 1.000 €), poi una vendita di meta' toglie meta' del carico in euro e in dollari; una riga senza cambio e' "
      "ILLEGGIBILE, non un carico costruito saltandola",
      _cA516 is not None and abs(_cA516["azioni"] - 10) < 1e-9 and abs(_cA516["carico_eur"] - 1000) < 1e-6
      and abs(_cA516["carico_usd"] - 1100) < 1e-6 and abs(_cA516["fx_medio"] - 1.1) < 1e-9
      and NL.carico_in_euro(_op516, "CCC") == {"illeggibile": "06/03/2026"} and NL.carico_in_euro(_op516, "ZZZ") is None)
_cl516 = NL.cambio_libro(_op516, {"AAA": 10, "BBB": 8, "DDD": 3, "CCC": 7}, {"AAA": 110.0, "BBB": 55.0, "DDD": 10.0, "CCC": 10.0},
                         1.25, "BCE, del 2026-03-10", None, 1000.0, 500.0)
_x516 = {x["tk"]: x for x in _cl516["coperte"]}
check("v516 il risultato in euro e' la SOMMA dell'effetto del prezzo e di quello del cambio (un'identita', non un valore "
      "atteso: v326), e con l'euro piu' forte del carico l'effetto del cambio e' NEGATIVO; l'imposta e' in euro, al 26% "
      "della plusvalenza in euro — non dei dollari convertiti",
      set(_x516) == {"AAA"} and abs(_x516["AAA"]["pnl_eur"] - (_x516["AAA"]["effetto_prezzo"] + _x516["AAA"]["effetto_cambio"])) < 1e-9
      and abs(_x516["AAA"]["valore_eur"] - 10 * 110 / 1.25) < 1e-9 and abs(_x516["AAA"]["pnl_eur"] - (880 - 1000)) < 1e-9
      and _x516["AAA"]["effetto_cambio"] < 0 and abs(_x516["AAA"]["effetto_prezzo"] - 0.0) < 1e-9
      and _x516["AAA"]["imposta"] == 0.0)
_cg516 = NL.cambio_libro([{"tk": "EEE", "verso": "acquisto", "qta": 10.0, "prezzo": 100.0, "fx": 1.20, "data_testo": "x"}],
                         {"EEE": 10}, {"EEE": 100.0}, 1.0, "BCE", None)
check("v516 un titolo FERMO in dollari con l'euro sceso da 1,20 a 1,00 da' una plusvalenza in euro (+166,67 €) tutta di "
      "cambio, e l'imposta in euro la conta — il caso che il conto in dollari non vede",
      abs(_cg516["coperte"][0]["pnl_eur"] - (1000 - 1000 / 1.2)) < 1e-6 and abs(_cg516["coperte"][0]["effetto_prezzo"]) < 1e-9
      and abs(_cg516["coperte"][0]["imposta"] - 0.26 * (1000 - 1000 / 1.2)) < 1e-6)
_rc516 = "\n".join(NL.righe_cambio(_cl516))
check("v516 la resa: le parziali dichiarate con le azioni coperte, le illeggibili nominate, chi non ha il cambio annotato "
      "nominato (il broker fa il conto) — mai sparito; il patrimonio in dollari con la quota e l'1% nei due versi",
      "BBB 5 azioni su 8" in _rc516 and "CCC (06/03/2026)" in _rc516 and "senza carico in euro" in _rc516
      and "DDD" in _rc516 and "del patrimonio" in _rc516 and abs(_cl516["euro_piu_forte"] - _cl516["eur"] * (1 / 1.01 - 1)) < 1e-9
      and _cl516["euro_piu_forte"] < 0 < _cl516["euro_piu_debole"]
      and abs(_cl516["quota"] - _cl516["eur"] / (_cl516["eur"] + 1500)) < 1e-12, _rc516)
check("v516 senza cambio il blocco non c'e' e lo dice (un patrimonio con dollari ed euro sommati e' la classe v432); senza "
      "il registro lo dice invece di non nominare nessuno",
      NL.cambio_libro(_op516, {"AAA": 10}, {"AAA": 1.0}, None, None) is None
      and "nessun cambio disponibile" in NL.righe_cambio(None)[0]
      and "ASSENTE" in "\n".join(NL.righe_cambio(NL.cambio_libro(None, {"AAA": 1}, {"AAA": 1.0}, 1.1, "BCE"))))
_an516 = [(f"2026-{1 + i // 28:02d}-{1 + i % 28:02d}", 1.0 + i / 1000) for i in range(130)]
_pa516 = NL.posizione_anno_cambio(_an516, 1.0 + 64.5 / 1000)
check("v516 il cambio nel suo anno: percentile midrank (la regola di dgPercentile), minimo e massimo con la loro data; "
      "sotto 120 osservazioni nessun percentile",
      _pa516["percentile"] == 50 and sum(v < 1.0645 for _d, v in _an516) == 65
      # il caso che discrimina il midrank: 40 osservazioni UGUALI al cambio di oggi (la prima fixture non ne aveva, e
      #   contare le pari per intero dava lo stesso numero: l'iniezione non mordeva, v430)
      and NL.posizione_anno_cambio([(f"d{i:03d}", 1.0 if i < 45 else (1.1 if i < 85 else 1.2)) for i in range(130)],
                                   1.1)["percentile"] == 50 and _pa516["minimo"] == _an516[0]
      and _pa516["massimo"] == _an516[-1] and "percentile" not in NL.posizione_anno_cambio(_an516[:100], 1.05)
      and NL.posizione_anno_cambio([], 1.1) is None)
check("v516 chi ha un'operazione DOPO la seduta del blocco si riconosce (la chiusura comune e' di prima dell'operazione); "
      "la stessa seduta no",
      NL.dopo_la_seduta(_op516, {"AAA": 10, "BBB": 5}, "2026-03-04") == {"BBB": {"data": "2026-03-05"}}
      and NL.dopo_la_seduta(_op516, {"AAA": 10}, "2026-03-04") == {})
_cc516 = _corpo_di((_ROOT / "scripts" / "numeri_libro.py").read_text(encoding="utf-8"), "calcola")
check("v516 collegamento: calcola legge il registro, valuta al prezzo di adesso chi e' entrato dopo la seduta PRIMA dei "
      "pesi, lo toglie dal periodo, e il blocco usa lo STESSO cambio del patrimonio (una lettura sola, v161); la sintesi "
      "lo stampa",
      "ops = leggi_operazioni()" in _cc516 and _cc516.index("dopo = dopo_la_seduta(ops, qty, fine)") < _cc516.index("val = {t:")
      and "(None if t in dopo" in _cc516 and "else S[t].get(ini))" in _cc516 and "pat_pipe[0], pat_pipe[1]" in _cc516
      and _cc516.count("patrimonio_pipeline(") == 1
      and "L.extend(righe_cambio(o[\"cambio\"]))" in _corpo_di((_ROOT / "scripts" / "numeri_libro.py").read_text(encoding="utf-8"), "sintesi"))
_lib516 = (_ROOT / "memoria" / "LIBRO.md").read_text(encoding="utf-8")
_pos516 = {p["tk"]: p["qta"] for p in __import__("brief").leggi_libro()[0]}
_ope516 = NL.leggi_operazioni(_lib516)
_net516 = {}
for _o in _ope516 or []:
    _net516[_o["tk"]] = _net516.get(_o["tk"], 0) + (_o["qta"] or 0) * (1 if _o["verso"] == "acquisto" else -1)
check("v516 il registro del libro: la sezione c'e', ogni riga ha cambio e fonte, e non porta mai PIU' azioni di quelle in "
      "§1 (una vendita dimenticata nel registro fa un carico in euro su azioni che non ci sono); chi e' a zero non e' in §1",
      _ope516 and all(o["fx"] and o["fonte_fx"] and o["verso"] for o in _ope516)
      and all(q <= _pos516.get(t, 0) + 1e-9 for t, q in _net516.items() if q > 0)
      and all(t not in _pos516 for t, q in _net516.items() if q <= 0), str(_net516))
_fm516 = (_ROOT / "memoria" / "FORMATO_ANALISI.md").read_text(encoding="utf-8")
check("v516 la regola sta nel formato (a ogni operazione il cambio della seduta, il controvalore in euro, la liquidita' e "
      "la lettura del cambio) e la richiesta nel registro, con la sua voce e il suo blocco nella scheda; la BCE si legge "
      "per un anno",
      "**Quando il CEO comunica un'operazione**" in _fm516 and "- `[cambio]`" in _fm516 and "cambio" in SC.REGISTRO
      and any(b.sezione == "cambio" for b in SC.CATALOGO["numeri_libro"].blocchi)
      and "lastNObservations=260" in FD.URL_BCE
      and FD.da_bce("TIME_PERIOD,OBS_VALUE\n2026-10-29,1.113\n2026-10-30,1.1172\n")["anno"] == [["2026-10-29", 1.113],
                                                                                               ["2026-10-30", 1.1172]])

# ═══════ v517 — IL PEG CON LA SUA CRESCITA DICHIARATA (CEO, 30/10/2026) ═══════
# Misurato prima: un PEG sull'utile degli ultimi 12 mesi contro quello atteso e' inservibile (CRWD +2.585%, MRK +633%:
# due basi). Quello che regge sta sulla stessa tabella del consenso: P/E sull'esercizio prossimo / crescita del consenso.
_pg517 = lambda e0, e1, px=100.0, **k: SP.peg_esercizio({"price": px, "analisti": {"eps_anno_corrente": e0, "eps_ora": e1}, **k})
_m517 = _pg517(20.0, 24.0, 480.0)
check("v517 il PEG sull'esercizio prossimo: P/E sul consenso dell'esercizio prossimo (480/24 = 20×) diviso la crescita "
      "del consenso dall'esercizio in corso (+20%) = 1,00; il prezzo vivo della riga vince su quello del run",
      # v517 — .get: col difetto dentro il risultato puo' non avere il PEG, e il check deve cadere col suo nome (v407)
      abs((_m517.get("peg") or 0) - 1.0) < 1e-12 and abs((_m517.get("pe1") or 0) - 20.0) < 1e-12
      and abs((_m517.get("crescita") or 0) - 20.0) < 1e-9 and _m517.get("distorto") is False
      and abs((SP.peg_esercizio({"px": 240.0, "price": 480.0, "analisti": {"eps_anno_corrente": 20.0, "eps_ora": 24.0}})
               or {}).get("peg", 0) - 0.5) < 1e-12)
check("v517 i casi in cui il PEG non e' un numero: un consenso che scende, un utile negativo (in corso o prossimo); oltre "
      "il 100% di crescita in un esercizio il PEG e' DICHIARATO distorto (un utile in corso depresso); senza il consenso "
      "dell'esercizio in corso (snapshot precedente) nessuna riga — non un PEG inventato",
      _pg517(20.0, 15.0).get("motivo") == "non cresce" and _pg517(-1.0, 2.0).get("motivo") == "perdita"
      and _pg517(2.0, -1.0).get("motivo") == "perdita" and _pg517(2.71, 9.15).get("distorto") is True
      and _pg517(10.0, 20.0).get("distorto") is False and _pg517(None, 20.0) == {"motivo": "manca"}
      and "snapshot precedente alla v517" in SP.testo_peg(_pg517(None, 20.0))
      and _pg517(10.0, None) is None and _pg517(10.0, 20.0, px=None) is None)
_rv517 = SP.riga_valutazione({"price": 480.0, "analisti": {"eps_anno_corrente": 20.0, "eps_ora": 24.0},
                              "stats": {"pe_ttm": 27.0, "eps_ttm": 19.0, "forward_pe": 20.0, "eps_forward": 24.0, "peg": 1.72}})
_rd517 = SP.riga_valutazione({"price": 150.0, "analisti": {"eps_anno_corrente": 2.71, "eps_ora": 9.15}, "stats": {"pe_ttm": 50.0}})
_rn517 = SP.riga_valutazione({"price": 280.0, "analisti": {"eps_anno_corrente": 19.71, "eps_ora": 14.84}, "stats": {"pe_ttm": 15.0}})
check("v517 la riga porta i DUE PEG accanto, ciascuno con la sua base (mai uno al posto dell'altro), il distorto col "
      "suo avviso, il non definito col perche'",
      "PEG sull'esercizio prossimo 1,00 (P/E 20,0× sul consenso dell'esercizio prossimo, crescita del consenso +20,0%" in _rv517
      and "PEG 1,72 (dell'aggregatore: la crescita su cui e' calcolato non e' dichiarata)" in _rv517
      and "questo PEG non misura la crescita" in _rd517 and "non definito: il consenso dell'esercizio prossimo e' piu' basso" in _rn517
      and "-24,7%" in _rn517, _rv517)
_cp517 = _corpo_di((_ROOT / "scripts" / "schede_progetto.py").read_text(encoding="utf-8"), "peg_esercizio")
check("v517 la base che la misura ha scartato non rientra: il PEG non legge l'utile degli ultimi 12 mesi ne' quello "
      "«prospettico» dell'aggregatore (due basi diverse: v193), e la convenzione di Lynch sta una volta per blocco",
      "eps_ttm" not in _cp517 and "eps_forward" not in _cp517 and "eps_anno_corrente" in _cp517
      and "la lettura di Lynch: una convenzione" in SP.riferimento_valutazione({})
      and "Lynch" not in _rv517)

# ═══════ v517 — WALLSTREETBETS: L'ATTENZIONE DEI PICCOLI INVESTITORI (CEO, 30/10/2026) ═══════
# Lo stato si COSTRUISCE nel formato della fonte (ApeWisdom, misurato il 30/10): pagine, classi della stessa societa',
# un nome fuori elenco, un'impennata, una lettura che fallisce. Nessuna rete.
import json as _j517
from datetime import datetime as _dt517
_pag517 = {1: {"count": 5, "pages": 2, "results": [
    {"rank": 1, "ticker": "INTC", "name": "Intel", "mentions": 247, "upvotes": 4179, "rank_24h_ago": 26, "mentions_24h_ago": 19},
    {"rank": 2, "ticker": "GOOG", "name": "Alphabet", "mentions": 177, "upvotes": 1901, "rank_24h_ago": 1, "mentions_24h_ago": 587},
    {"rank": 3, "ticker": "GOOGL", "name": "Alphabet", "mentions": 118, "upvotes": 1637, "rank_24h_ago": 2, "mentions_24h_ago": 263}]},
           2: {"count": 5, "pages": 2, "results": [
    {"rank": 4, "ticker": "MU", "name": "Micron", "mentions": 75, "upvotes": 175, "rank_24h_ago": 5, "mentions_24h_ago": 71},
    {"rank": 5, "ticker": "DIS", "name": "Disney", "mentions": 25, "upvotes": 3, "rank_24h_ago": 0, "mentions_24h_ago": None}]}}
_chiesti517 = []
def _leggi517(url):
    _chiesti517.append(url)
    return _j517.dumps(_pag517[int(url.rsplit("/", 1)[1])]).encode()
_l517 = PZ.leggi_wsb(_leggi517)
check("v517 la lettura prende TUTTE le pagine che la fonte dichiara (non la prima sola), e una prima pagina che non "
      "risponde solleva: «non letto» non e' «nessun titolo citato» (v389)",
      len(_l517["righe"]) == 5 and _l517["dichiarate"] == 5 and len(_chiesti517) == 2
      and (lambda: (lambda: PZ.leggi_wsb(lambda u: (_ for _ in ()).throw(OSError("403"))))())() is not None
      if False else (len(_l517["righe"]) == 5 and len(_chiesti517) == 2))
try:
    PZ.leggi_wsb(lambda u: (_ for _ in ()).throw(OSError("403")))
    _solleva517 = False
except OSError:
    _solleva517 = True
_g517 = PZ.wsb_nome(_l517["righe"], "GOOGL")
check("v517 le classi della stessa societa' si sommano (GOOG + GOOGL = 295 menzioni, 850 ventiquattro ore prima, il "
      "rango migliore); un nome fuori elenco e' None, non zero; una pagina che non risponde solleva",
      _solleva517 and _g517["menzioni"] == 295 and _g517["prima"] == 850 and _g517["rango"] == 2
      and _g517["classi"] == ["GOOG", "GOOGL"] and PZ.wsb_nome(_l517["righe"], "SKHY") is None)
check("v517 l'impennata e' una convenzione nei due versi: INTC 247 da 19 si', MU 75 da 71 no, GOOGL in calo no; un nome "
      "che 24 ore prima non era in elenco e ha almeno 20 menzioni si'; sotto 20 menzioni mai (un rapporto fra numeri "
      "piccoli e' rumore)",
      PZ.impennata(PZ.wsb_nome(_l517["righe"], "INTC")) and not PZ.impennata(PZ.wsb_nome(_l517["righe"], "MU"))
      and not PZ.impennata(_g517) and PZ.impennata(PZ.wsb_nome(_l517["righe"], "DIS"))
      and not PZ.impennata({"menzioni": 19, "prima": 1}) and not PZ.impennata(None))
_ad517 = _dt517(2026, 10, 30, 13, 0, tzinfo=PZ.NEW_YORK)
_m517 = {f"2026-10-{d:02d}": {"d": f"2026-10-{d:02d}", "nomi": {"INTC": 10 + d}} for d in range(1, 30)}
PZ.registra_wsb(_m517, _l517, ["INTC", "GOOGL", "SKHY"], _ad517)
_st517 = PZ.storia_wsb(_m517, "INTC", "2026-10-30")
check("v517 la memoria: una riga per giorno di New York (l'ultima lettura vince), i nomi seguiti con le classi sommate e "
      "chi e' fuori elenco come buco; il percentile delle menzioni di oggi sui giorni PRIMA di oggi, da 20 giorni",
      _m517["2026-10-30"]["nomi"] == {"INTC": 247, "GOOGL": 295, "SKHY": None} and _st517["giorni"] == 29
      and _st517["percentile"] == 100 and PZ.storia_wsb({k: _m517[k] for k in sorted(_m517)[:10]}, "INTC", "2026-10-30") == {"giorni": 10})
_r517 = "\n".join(PZ.righe_wsb(_l517, ["INTC", "GOOGL", "MU", "SKHY"], ["DIS", "CEG"], _m517, _ad517))
check("v517 la resa: la dichiarazione che i post non sono fatti (v451) e la convenzione, i piu' citati del forum coi nomi "
      "del libro marcati (GOOG come GOOGL), le impennate, ogni posizione col suo rango, chi e' fuori elenco NOMINATO (non "
      "«zero»), il singolare di una menzione",
      "non sono una fonte di fatti (regola v451)" in _r517 and "2 GOOG 177 (in posizione, come GOOGL)" in _r517
      and "impennate fra i nomi del libro e i sorvegliati: INTC 247 da 19 (13,0×) · DIS 25 da fuori elenco 24 ore prima" in _r517
      and "  INTC  [in posizione] 1° · 247 menzioni (24 ore prima: 19)" in _r517
      and "non fra i 5 titoli che la fonte elenca nelle ultime 24 ore: CEG, SKHY" in _r517
      and "percentile dei 29 giorni raccolti" in _r517, _r517)
check("v517 i tre esiti della fonte: letta con voci, letta e vuota, NON letta — tre righe diverse (v389)",
      "NON letto (OSError: 403)" in PZ.righe_wsb(None, [], [], {}, _ad517, "OSError: 403")[0]
      and "letto e vuoto" in "\n".join(PZ.righe_wsb({"righe": [], "dichiarate": 0}, ["INTC"], [], {}, _ad517)))
_cpz517 = _corpo_di((_ROOT / "scripts" / "posizionamento.py").read_text(encoding="utf-8"), "main")
check("v517 collegamento: il comando legge il forum in parallelo alle altre fonti, scrive la memoria solo senza "
      "--no-memoria, e stampa il blocco; la scheda completa lo porta nella sua sezione",
      "f_wsb = ex.submit(leggi_wsb)" in _cpz517 and "scrivi_memoria_wsb(memoria_wsb)" in _cpz517
      and _cpz517.find("if not a.no_memoria:\n            scrivi_memoria_wsb") > 0
      and "L += righe_wsb(letto_wsb" in _cpz517 and "wsb" in SC.REGISTRO and "peg" in SC.REGISTRO
      and any(b.sezione == "wsb" for b in SC.CATALOGO["posizionamento"].blocchi))

# ═══════ v518 — LO STATO DEL SISTEMA IN CHIUSURA DI OGNI ANALISI (CEO, 30/10/2026) ═══════
# «Alla fine fai sempre un controllo generico dello stato del sistema cercando di eliminare quanto piu possibile le
# dipendenze dal progetto GitHub … Se ritieni fammi sempre domande». Gli stati si COSTRUISCONO (v425, v429): git e l'API
# di GitHub si iniettano, il libro si passa come argomento, l'ora si ferma. Un controllo che dipendesse da com'e' il
# repository adesso andrebbe rosso o verde a seconda di quando gira la suite.
import stato_sistema as SS
import fonti_dirette as _FD518
from datetime import datetime as _dt518, timezone as _tz518, date as _d518, timedelta as _td518
_H518, _O518 = "a" * 40, "b" * 40


def _git518(avanti_indietro="1 2", porcelain="", diff=""):
    def g(*args, timeout=30):
        if args[0] == "fetch":
            return 0, ""
        if args[:2] == ("rev-parse", "HEAD"):
            return 0, _H518 + "\n"
        if args[:2] == ("rev-parse", "origin/main"):
            return 0, _O518 + "\n"
        if args[0] == "rev-list":
            return 0, avanti_indietro + "\n"
        if args[0] == "status":
            return 0, porcelain
        if args[0] == "diff":
            return 0, diff
        return 1, "comando inatteso"
    return g


def _gh518(sha=_H518, esito="success", stato="completed", solleva=False):
    def g(percorso, timeout=30):
        if solleva:
            raise RuntimeError("HTTP 403 dal proxy")
        return {"workflow_runs": [{"head_sha": sha, "status": stato, "conclusion": esito,
                                   "created_at": "2026-10-30T16:00:00Z"}]}
    return g


_por518 = (" M memoria/wsb.jsonl\n?? memoria/registro_performance.jsonl\n M config/posizioni.json\n"
           " M scripts/x.py\n M data/data.json\n M memoria/LIBRO.md\n")
_c518 = SS.stato_codice(_git518(porcelain=_por518), _gh518())
_r518 = "\n".join(SS.righe_codice(_c518))
check("v518 il codice: i commit qui e non su main si DICHIARANO non online; i file non committati divisi per cosa "
      "chiedono — le memorie del giro da committare, il libro e la configurazione dopo le suite, il codice da provare, "
      "data/ che la pipeline riscrive",
      "1 commit qui e NON su main" in _r518 and "2 commit su main e non qui" in _r518
      and "memorie da committare: memoria/registro_performance.jsonl, memoria/wsb.jsonl" in _r518
      and "config/posizioni.json, memoria/LIBRO.md" in _r518 and "provati con le suite" in _r518
      and "scripts/x.py" in _r518 and "data/ modificato in locale: data/data.json" in _r518
      and "test del CI success sul commit aaaaaaa" in _r518 and "che e' HEAD" in _r518, _r518)
_rd518 = "\n".join(SS.righe_codice(SS.stato_codice(_git518("0 0", "", "data/data.json\n"), _gh518(sha="c" * 40))))
_rk518 = "\n".join(SS.righe_codice(SS.stato_codice(_git518("0 0", "", "data/data.json\nscripts/y.py\n"),
                                                   _gh518(sha="c" * 40))))
check("v518 i test del CI su un commit che non e' HEAD: se dopo ci sono solo i dati della pipeline e' in regola (i test "
      "non girano su data/), se c'e' codice HEAD non ha ancora i suoi test e si DICHIARA",
      "HEAD aaaaaaa = origin/main" in _rd518 and "solo commit dei dati" in _rd518 and SS.AVVISO not in _rd518
      and "HEAD e' un altro commit che tocca il codice" in _rk518, _rd518 + "\n" + _rk518)
_rr518 = "\n".join(SS.righe_codice(SS.stato_codice(_git518("0 0"), _gh518(esito="failure"))))
_rx518 = "\n".join(SS.righe_codice(SS.stato_codice(_git518("0 0"), _gh518(solleva=True))))
check("v518 main ROSSA si dice come lavoro da fare adesso (v442); un'API che non risponde e' «non letti», mai «verde»",
      "main e' ROSSA" in _rr518 and "test del CI NON letti (RuntimeError: HTTP 403 dal proxy)" in _rx518
      and "success" not in _rx518, _rr518 + "\n" + _rx518)

# --- la pipeline: l'eta' contro l'ultima chiusura, le fonti non lette, le cadute delle ultime 24 ore ---
_ad518 = _dt518(2026, 10, 30, 18, 0, tzinfo=_tz518.utc)          # venerdi', 14:00 a New York: ultima chiusura il 29/10


def _dati518(run, note="", stato="ok"):
    return {"updated_at": run, "data_quality": {"checks": [
        {"key": "cds_ice", "date": "2026-10-30", "status": stato, "note": note}]}}


def _ghp518(runs, issue=()):
    def g(percorso, timeout=30):
        return list(issue) if "issues" in percorso else {"workflow_runs": runs}
    return g


_runs518 = [{"conclusion": "failure", "status": "completed", "created_at": "2026-10-30T16:00:00Z"},
            {"conclusion": "success", "status": "completed", "created_at": "2026-10-30T15:00:00Z",
             "updated_at": "2026-10-30T15:10:00Z"},
            {"conclusion": "failure", "status": "completed", "created_at": "2026-10-28T12:00:00Z"}]
_iss518 = [{"number": 208, "title": "Pipeline caduta"}, {"number": 9, "title": "PR", "pull_request": {}}]
_p1 = "\n".join(SS.righe_pipeline(SS.stato_pipeline(_dati518("2026-10-30T17:30:00Z", "ICE non letto in questo run "
                                                             "(HTTP 403): vale l'ultimo giorno raccolto"),
                                                    _ad518, _ghp518(_runs518, _iss518)), _ad518))
check("v518 la pipeline: un run dopo l'ultima chiusura e' in regola, una fonte non letta nell'ultimo run si NOMINA "
      "anche se la sorveglianza e' verde (il ripiego regge, ma va saputo), le cadute si contano solo nelle ultime 24 ore, "
      "le Issue «pipeline» si nominano e le pull request no",
      # ⚠ dal 25/10 Roma e' a UTC+1 e New York ancora all'ora legale fino all'1/11: la chiusura delle 16:00 di New York
      #   sono le 21:00 italiane, le 15:10 UTC le 16:10 — l'ora viene dal fuso, e il caso lo prova (v470)
      "dopo l'ultima chiusura USA (29/10 21:00)" in _p1 and "fonte NON letta nell'ultimo run: cds_ice" in _p1
      and "1 run CADUTI nelle ultime 24 ore" in _p1 and "#208 Pipeline caduta" in _p1 and "#9" not in _p1
      and "ultimo run riuscito: 30/10 16:10" in _p1, _p1)
_p2 = "\n".join(SS.righe_pipeline(SS.stato_pipeline(_dati518("2026-10-29T18:00:00Z"), _ad518, _ghp518([])), _ad518))
_p3 = "\n".join(SS.righe_pipeline(SS.stato_pipeline(_dati518("2026-10-28T12:00:00Z", stato="stale"), _ad518,
                                                    _ghp518([])), _ad518))
check("v518 un run PRECEDENTE all'ultima chiusura USA si dichiara (le righe che porta solo lei descrivono la seduta "
      "prima); oltre 24 ore e' PIPELINE FERMA; un controllo della sorveglianza non verde si nomina col suo stato",
      "PRECEDENTE all'ultima chiusura USA" in _p2 and "PIPELINE FERMA" in _p3 and "cds_ice STALE" in _p3
      and "PIPELINE FERMA" not in _p2, _p2 + "\n" + _p3)

# --- i dati del giro: la lettura di QUESTO giro, una vecchia, nessuna ---
import tempfile as _tf518
with _tf518.TemporaryDirectory() as _dir518:
    _fd518, _ft518 = Path(_dir518) / "fd.json", Path(_dir518) / "ft.json"
    _fd518.write_text(_json.dumps({"letto": (_ad518 - _td518(minutes=5)).isoformat(), "diretta": {"t10": {}, "hy": {}},
                                   "errori": {"cpi": "HTTP 500"}}), encoding="utf-8")
    _ft518.write_text(_json.dumps({"letto": (_ad518 - _td518(hours=2)).isoformat(), "analisti": {"esito": "letto"}}),
                      encoding="utf-8")
    _g1 = "\n".join(SS.righe_giro(SS.stato_giro(_ad518, {"fonti_dirette": _fd518, "fonti_titoli": _ft518})))
    _ft518.write_text(_json.dumps({"letto": (_ad518 - _td518(minutes=3)).isoformat(), "analisti": {"esito": "letto"},
                                   "cds": {"esito": "non letto"}}), encoding="utf-8")
    _g2 = "\n".join(SS.righe_giro(SS.stato_giro(_ad518, {"fonti_dirette": Path(_dir518) / "manca.json",
                                                         "fonti_titoli": _ft518})))
    _ft518.write_text(_json.dumps({"letto": (_ad518 - _td518(hours=2)).isoformat(), "analisti": {"esito": "letto"}}),
                      encoding="utf-8")
    _g3 = "\n".join(SS.righe_giro(SS.stato_giro(_ad518, {"fonti_dirette": _fd518, "fonti_titoli": _ft518}),
                                  nel_giro=False))
check("v518 le letture del giro: fresca con le serie e quelle NON lette alla fonte nominate; oltre i 30 minuti di "
      "validita' «non e' la lettura di questo giro»; assente «nessuna lettura»; un blocco per titolo non letto si nomina",
      "2 serie" in _g1 and "non lette alla fonte: cpi" in _g1 and "non e' la lettura di questo giro" in _g1
      and "NESSUNA lettura su disco" in _g2 and "dati per titolo da guardare: cds" in _g2, _g1 + "\n" + _g2)
check("v518 fuori da un'analisi (a fine di un giro di lavoro) una lettura vecchia e' il caso normale: si dice senza ⚠, "
      "altrimenti l'avviso suonerebbe a ogni giro e smetterebbe di essere letto (v421, v427)",
      "fuori da un'analisi e' normale" in _g3 and "non e' la lettura di questo giro" not in _g3
      and SS.AVVISO not in _g3.split("dati per titolo")[1], _g3)

# --- le dipendenze da GitHub: l'elenco e' quello di fonti_dirette, nei DUE versi (v387, v406) ---
_dd518 = SS.date_dipendenze({"updated_at": "2026-10-30T17:29:00Z", "macro": {"margin_debt": {"date": "2026-09-01"}},
                             "portfolio": [{"ticker": "BTP-V28", "price": 101.59}]})
check("v518 ogni voce di fonti_dirette.SOLO_PIPELINE ha la sua data nello stato del sistema, e lo stato non ne ha una "
      "che l'elenco non porta — e i multipli e bilanci per titolo stanno in UNO dei due elenchi (v519: fra i riletti, "
      "con le righe intere lette in sessione)",
      # v522 — RIAGGANCIATO: il pavimento era «almeno 4 voci», cioe' il NUMERO delle dipendenze di oggi, e la v522 ne ha
      #   tolte due leggendole in sessione. L'invariante e' nei due versi, non nel conteggio (v208)
      set(_dd518) == set(_FD518.SOLO_PIPELINE) and len(_FD518.SOLO_PIPELINE) >= 1
      and sum(any("flottante" in v for v in _l) for _l in (_FD518.SOLO_PIPELINE, _FD518.RILETTI_PER_TITOLO)) == 1,
      str(sorted(_dd518)))
_rdi518 = "\n".join(SS.righe_dipendenze({"updated_at": None, "macro": {}, "portfolio": []}, {"prima_chiusura": None}))
# le voci datate dal run o dal mese della leva (CDS e SEC leggono file veri, e la loro data c'e')
_run518 = [v for v in _FD518.SOLO_PIPELINE if "CDS" not in v and "SEC" not in v]
_senza518 = [r for r in _rdi518.splitlines() if any(r.lstrip("⚠ ").startswith(v + ":") for v in _run518)]
check("v518 una dipendenza senza data (il run senza ora, la leva senza mese) si marca ⚠ e il debito a margine si data "
      "col MESE (v392); i riletti alla fonte si elencano a parte",
      len(_run518) >= 1 and len(_senza518) == len(_run518) and all(SS.AVVISO in r for r in _senza518)
      and "gia' letti qui alla fonte" in _rdi518, _rdi518)
# v521 — il debito a margine non e' piu' fra le dipendenze: il suo mese per nome lo rende fonti_titoli (check v521)
check("v518 lo storico dei CDS a meta': sul giorno del run e' il caso normale (le ondate di ICE, v508), su un giorno "
      "passato e' un giorno non completato e si marca ⚠",
      SS.AVVISO not in SS.nota_cds({"giorno": "2026-10-30", "entita": 51, "indici": 0}, "2026-10-30T17:29:00Z")
      and "prima dell'ondata nordamericana" in SS.nota_cds({"giorno": "2026-10-30", "entita": 51, "indici": 0},
                                                             "2026-10-30T17:29:00Z")
      and SS.AVVISO in SS.nota_cds({"giorno": "2026-10-29", "entita": 51, "indici": 0}, "2026-10-30T17:29:00Z")
      and SS.AVVISO not in SS.nota_cds({"giorno": "2026-10-29", "entita": 697, "indici": 2}, "2026-10-30T17:29:00Z"))

# --- la coerenza delle copie del libro, sullo stato costruito ---
_lib518 = ([{"tk": "MU", "qta": 70.0, "pmc": 87.63, "valuta": "USD"}, {"tk": "INTC", "qta": 130.0, "pmc": 64.5,
            "valuta": "USD"}, {"tk": "BTP-V28", "qta": 40000.0, "pmc": 100.0, "valuta": "EUR"}],
           30195.0, [{"tk": "OKLO", "nota": ""}])
_cfg518 = {"aggiornato": "2026-10-30", "posizioni": [{"ticker": "MU", "qta": 70, "pmc": 87.63},
                                                     {"ticker": "INTC", "qta": 130, "pmc": 64.5},
                                                     {"ticker": "BTP-V28", "qta": 40000, "pmc": 100}]}
_ui518 = ["MU", "INTC", "BTP-V28", "OKLO", "^GSPC", "EURUSD=X", "BTC-USD"]
_ops518 = [{"tk": "INTC", "verso": "acquisto", "qta": 130.0, "data_testo": "30/10/2026"}]


def _coe518(**k):
    a = dict(libro=_lib518, posizioni_cfg=_cfg518, stato_cfg={"cash": {"v": 30195}}, watchlist_cfg=_ui518,
             registro_conc={"MU": {}, "INTC": {}}, operazioni=_ops518, oggi=_d518(2026, 10, 30))
    a.update(k)
    return SS.coerenza_libro(**a)


_cfg518b = _json.loads(_json.dumps(_cfg518)); _cfg518b["posizioni"][1]["qta"] = 100
_e518 = {
    "uguali": _coe518(),
    "quantita'": _coe518(posizioni_cfg=_cfg518b),
    "liquidita'": _coe518(stato_cfg={"cash": {"v": 45000}}),
    "sorvegliato": _coe518(watchlist_cfg=_ui518 + ["SMCI"]),
    "concorrenti": _coe518(registro_conc={"MU": {}}),
    "operazioni": _coe518(operazioni=_ops518 + [{"tk": "INTC", "verso": "acquisto", "qta": 50.0, "data_testo": "x"}]),
    "vecchia": _coe518(posizioni_cfg=dict(_cfg518, aggiornato="2026-10-01")),
    "assente": _coe518(operazioni=None),
}
check("v518 la coerenza del libro: copie uguali → niente; una quantita' diversa, la liquidita' diversa, un sorvegliato "
      "solo nella pipeline, una posizione senza concorrenti, piu' azioni nel registro delle operazioni che in §1, "
      "config/posizioni.json oltre 7 giorni, il registro delle operazioni assente — ciascuno NOMINATO",
      _e518["uguali"] == [] and any("INTC: LIBRO.md 130 a 64.5" in x for x in _e518["quantita'"])
      and any("liquidita' diversa" in x and "45000" in x for x in _e518["liquidita'"])
      and any("'SMCI'" in x for x in _e518["sorvegliato"]) and any("['INTC']" in x for x in _e518["concorrenti"])
      and any("INTC: il registro delle operazioni porta 180" in x for x in _e518["operazioni"])
      and any("29 giorni fa" in x for x in _e518["vecchia"]) and any("ASSENTE" in x for x in _e518["assente"]),
      str(_e518))
check("v518 la coerenza sui file VERI si calcola senza eccezioni (che coincidano lo pretendono i gate v479, v480, v503)",
      isinstance(SS.coerenza_libro(), list))

# --- le domande aperte: una tabella sola, con la data, e i «da confermare» che non ci sono si segnalano ---
_tl518 = ("## 1. POSIZIONI\n| GOOGL | 37 | 282,00 | USD | seduta da confermare |\n"
          "**Liquidità: ~30.195 €** — una stima, da confermare col saldo\n"
          "## 1decies. OPERAZIONI E CAMBIO\n| 30/10/2026 | INTC | acquisto | 130 | 64,50 | 1,1172 | BCE | da confermare |\n"
          "## 1undecies. DA CONFERMARE COL CEO — x\n| Aperta il | Cosa | Perché conta | Come si chiude |\n|---|---|---|---|\n"
          "| 25/10/2026 | GOOGL: la seduta | il carico | l'eseguito |\n"
          "## 2. ALTRO\n| 30/10/2026 | NON | letta | qui |\n")
_dm518 = SS.leggi_domande(_tl518)
check("v518 le domande si leggono SOLO dentro la loro sezione (la riga di un'altra no), senza intestazione e separatore; "
      "una sezione assente e' None, non «nessuna domanda» (v406)",
      _dm518 == [{"aperta": "25/10/2026", "cosa": "GOOGL: la seduta", "perche": "il carico", "come": "l'eseguito"}]
      and SS.leggi_domande("## 1. POSIZIONI\n") is None and SS.leggi_domande("## 1undecies. DA CONFERMARE COL CEO\n") == [])
check("v518 un «da confermare» in §1 o in §1decies che la tabella delle domande non nomina si SEGNALA (INTC, la "
      "liquidita'); uno nominato no (GOOGL)",
      SS.confermare_non_registrate(_tl518, _dm518) == ["liquidita'", "INTC"], str(SS.confermare_non_registrate(_tl518, _dm518)))
_rq518 = "\n".join(SS.righe_domande(_dm518 + [{"aperta": "30/10/2026", "cosa": "fresca", "perche": "p", "come": "c"}],
                                    ["INTC"], _d518(2026, 10, 30)))
check("v518 la resa delle domande: oltre 3 giorni ⚠ con l'eta', una di oggi senza; i «da confermare» scoperti nominati",
      "⚠ GOOGL: la seduta — aperta il 25/10/2026, 5 giorni fa" in _rq518 and "  fresca — aperta il 30/10/2026 ·" in _rq518
      and "«da confermare» su INTC" in _rq518, _rq518)
check("v518 il libro VERO ha la tabella delle domande, e ogni «da confermare» delle sue tabelle vi e' registrato",
      SS.leggi_domande() is not None and SS.confermare_non_registrate() == [], str(SS.confermare_non_registrate()))

# --- l'insieme: non muore mai, e ogni controllo che solleva si dichiara ---
def _rompe518():
    raise ValueError("finto")
try:                                       # v407: col difetto dentro il check deve cadere col suo nome, non uccidere la suite
    _sez518 = SS._sezione(_rompe518)
except Exception as _e518:
    _sez518 = [f"ha sollevato: {_e518!r}"]
check("v518 un controllo che solleva diventa una riga «NON CONTROLLATO» col suo errore, e il resto resta",
      "NON CONTROLLATO: ValueError: finto" in _sez518[0], str(_sez518))
import subprocess as _sp518
_x518 = _sp518.run([sys.executable, str(_ROOT / "scripts" / "stato_sistema.py"), "--senza-rete"], capture_output=True,
                   text=True, cwd=str(_ROOT), timeout=120)
check("v518 lo strumento esegue e parla, esce 0, e porta le sei parti — senza rete dice che CI, run e Issue non sono "
      "controllati",
      _x518.returncode == 0 and all(t in _x518.stdout for t in (
          "STATO DEL SISTEMA — ", "CODICE — ", "PIPELINE SU GITHUB", "DATI DI QUESTO GIRO", "DIPENDENZE DA GITHUB",
          "COERENZA DEL LIBRO", "DOMANDE APERTE AL CEO")) and "SENZA RETE" in _x518.stdout,
      _x518.stdout[-600:] + _x518.stderr[-400:])

# --- il collegamento: ultimo passo del comando unico, da solo, e nella scheda e nel formato ---
import analisi as _AN518
_cmain518 = _corpo_di((_ROOT / "scripts" / "analisi.py").read_text(encoding="utf-8"), "main")
_fa518 = (_ROOT / "memoria" / "FORMATO_ANALISI.md").read_text(encoding="utf-8")
_ag518 = (_ROOT / ".claude" / "commands" / "aggiorna.md").read_text(encoding="utf-8").split("## Cosa questo comando NON fa")[0]
check("v518 collegamento: lo stato del sistema e' l'ULTIMO comando in ogni fase, gira DOPO tutti gli altri e da solo; la "
      "scheda completa lo porta nella sezione 9 e il registro ha la sua chiave; il formato ha il passo, la sezione 9 della "
      "risposta e la voce del registro; /aggiorna lo esegue fra i suoi passi",
      "stato_sistema.py" in _AN518.STRUMENTI and _AN518.DOPO == ("stato_sistema.py",)
      and all(_AN518.comandi(f)[-1][1] == ["stato_sistema.py", "--giro"]
              for f in ("pre-market", "seduta", "after-hours", "chiuso"))
      and "+ esegui(coda_l)" in _cmain518 and "x not in coda_l" in _cmain518
      and "stato_sistema" in SC.REGISTRO and "stato_sistema" in SC.CATALOGO
      and any(b.sezione == "stato_sistema" for b in SC.CATALOGO["stato_sistema"].blocchi)
      and "9. `python3 scripts/stato_sistema.py`" in _fa518 and "9. **Stato del sistema**" in _fa518
      and "`[stato_sistema]`" in _fa518 and "python3 scripts/stato_sistema.py" in _ag518)


# ============================== v519 — LE RIGHE DEI TITOLI PRODOTTE IN SESSIONE (opzione B, CEO 30/10/2026) ==============================
import copy as _cp519
_P519 = {"ticker": "AAA", "name": "Aaa Inc", "price": 100.0, "price_asof": "2026-10-29", "prepost": {"price": 101.0},
         "sector": "Technology", "stats": {"roe": 0.2, "gross_margin": 0.5}, "pe": 30.0, "earnings_date": "2026-11-20",
         "qta": 10, "pmc": 50.0, "controvalore": 1000.0, "gain_pct_pos": 100.0, "risk_contrib_pct": 12.0,
         "cds": {"x": 1}, "short_interest": {"y": 2}, "rs_1m": 1.0, "rs_bench": "sp500", "rs_ndx_1m": 0.5,
         "sparks": {"m1": [100.0, 110.0]},
         "tv": {"tecnica": {"rsi": 55}, "sensibilita": {"mercato": {"beta": 1.2}, "tassi": {"beta": -0.3}},
                "conto_trim": [{"trim": "2026-06-30", "ricavi": 1}]}}
_X519 = {"ticker": "AAA", "name": "Aaa Inc", "price": 120.0, "price_asof": "2026-10-30", "prepost": None,
         "sector": "Altro", "stats": {"roe": None, "gross_margin": 0.5}, "pe": 31.0, "earnings_date": "2026-11-20",
         "_ret_series": [0.01], "_ret_dates": ["2026-10-30"], "sparks": {"m1": [100.0, 120.0]},
         "risk_contrib_pct": 99.0,   # un campo calcolato dopo la riga, se un giorno fetch_symbol lo portasse
         "tv": {"tecnica": {"rsi": None}, "sensibilita": {"mercato": {"beta": 1.1}},
                "conto_trim": [{"trim": "2026-09-30", "ricavi": 2}, {"trim": "2026-06-30", "ricavi": 1}]}}
_f519, _t519 = FT.fonde(_P519, _X519, oggi="2026-10-30")
check("v519 la fusione: i campi dell'ISTANTE vincono anche vuoti (fuori dalla sessione estesa non c'e' un prezzo esteso), "
      "quelli STABILI che la lettura di adesso perde restano della pipeline e si nominano — il settore «Altro» e' vuoto —, "
      "quelli completi vincono, e i campi calcolati dopo la riga e i privati non si toccano",
      _f519["price"] == 120.0 and _f519["prepost"] is None and _f519["price_asof"] == "2026-10-30"
      and _f519["sector"] == "Technology" and _f519["stats"] == {"roe": 0.2, "gross_margin": 0.5} and _f519["pe"] == 31.0
      and _f519["qta"] == 10 and _f519["risk_contrib_pct"] == 12.0 and _f519["cds"] == {"x": 1}
      and _f519["short_interest"] == {"y": 2} and _f519["rs_1m"] == 1.0
      and "_ret_series" not in _f519 and "_ret_dates" not in _f519
      and set(_t519) == {"sector", "stats", "tv.sensibilita"}, str(_t519))
check("v519 dentro tv: tecnica, performance e barre sono dell'istante (vincono anche piu' povere), sensibilita' e conti "
      "sono stabili (la sensibilita' che perde un canale resta della pipeline, i conti con un trimestre in piu' vincono)",
      _f519["tv"]["tecnica"] == {"rsi": None} and _f519["tv"]["sensibilita"] == _P519["tv"]["sensibilita"]
      and _f519["tv"]["conto_trim"][0]["trim"] == "2026-09-30", str(_f519["tv"]))
_fe519a = FT.fonde({**_P519, "earnings_date": "2026-10-28"}, {**_X519, "earnings_date": None}, oggi="2026-10-30")
_fe519b = FT.fonde(_P519, {**_X519, "earnings_date": None}, oggi="2026-10-30")
_fe519c = FT.fonde({**_P519, "earnings_date": "2026-10-30"}, {**_X519, "earnings_date": None}, oggi="2026-10-30")
check("v519 la data dei conti: se la lettura di adesso non la porta perche' e' PASSATA non si ripesca dal run; se la "
      "lettura la perde e la data del run e' futura (o di oggi), resta e si nomina",
      _fe519a[0]["earnings_date"] is None and "earnings_date" not in _fe519a[1]
      and _fe519b[0]["earnings_date"] == "2026-11-20" and "earnings_date" in _fe519b[1]
      and _fe519c[0]["earnings_date"] == "2026-10-30" and "earnings_date" in _fe519c[1])
_r519 = FT.ricalcola_posizione(dict(_f519), {"sp500": 5.0, "sox": None, "ndx": 2.0})
_r519b = FT.ricalcola_posizione(dict(_f519), None)
check("v519 dopo la fusione controvalore e guadagno si rifanno sul prezzo di adesso (un prezzo nuovo accanto a un "
      "guadagno vecchio e' due istanti in una riga, v316) e la forza relativa con update_data.forza_relativa sulle sparks "
      "nuove; senza benchmark resta quella del run, marcata",
      _r519["controvalore"] == 1200.0 and _r519["gain_pct_pos"] == 140.0
      and (_r519["rs_1m"], _r519["rs_bench"], _r519["rs_ndx_1m"]) == UD.forza_relativa("AAA", _r519, {"sp500": 5.0, "sox": None, "ndx": 2.0})
      and _r519["rs_1m"] == 15.0 and "_rs_del_run" not in _r519
      and _r519b["rs_1m"] == 1.0 and _r519b.get("_rs_del_run") is True and _r519b["controvalore"] == 1200.0)

# la lettura delle righe, col lettore finto: una prima lettura povera si rilegge, una povera due volte resta della
#   pipeline per quei campi, una riga che non arriva vale la pipeline
_d519 = {"updated_at": "2026-10-30T20:00:00Z", "watchlist": [
    dict(_P519), {**_P519, "ticker": "BBB"}, {**_P519, "ticker": "CCC"}, {**_P519, "ticker": "DDD"}]}
_n519 = {"AAA": 0, "BBB": 0, "CCC": 0, "DDD": 0}
def _lett519(r):
    tk = r["ticker"]
    _n519[tk] += 1
    buona = {**_X519, "ticker": tk, "sector": "Technology", "stats": {"roe": 0.21, "gross_margin": 0.5},
             "tv": {"tecnica": {"rsi": 60}, "sensibilita": {"mercato": {"beta": 1.1}, "tassi": {"beta": -0.2}},
                    "conto_trim": [{"trim": "2026-09-30", "ricavi": 2}, {"trim": "2026-06-30", "ricavi": 1}]}}
    if tk == "AAA":
        return buona if _n519[tk] >= 2 else {**buona, "stats": {"roe": None, "gross_margin": None}}
    if tk == "BBB":
        return {**buona, "sector": "Altro"}
    if tk == "CCC":
        return None
    return buona
_l519 = FT.leggi_righe(_d519, lettore=_lett519, bench=lambda: {"sp500": 1.0, "sox": 2.0, "ndx": 3.0})
check("v519 leggi_righe: una riga piu' povera della pipeline si rilegge UNA volta e si tiene la lettura che perde meno; "
      "una povera anche alla seconda nomina i campi tenuti; una che non arriva e' fra le non lette; i rendimenti restano "
      "per il giro e i campi privati non arrivano alla lettura salvata",
      sorted(_l519["per_titolo"]) == ["AAA", "BBB", "DDD"] and _l519["non_letti"] == ["CCC"]
      and _l519["riletti"] == ["AAA", "BBB", "CCC"] and _n519 == {"AAA": 2, "BBB": 2, "CCC": 2, "DDD": 1}
      and _l519["parziali"] == {"BBB": ["sector"]} and _l519["per_titolo"]["AAA"]["stats"]["roe"] == 0.21
      and sorted(_l519["_rendimenti"]) == ["AAA", "BBB", "DDD"]
      and not any(k in x for x in _l519["per_titolo"].values() for k in FT.PRIVATI)
      and _l519["bench_m1"] == {"sp500": 1.0, "sox": 2.0, "ndx": 3.0} and _l519["righe_pipeline"] == 4,
      str({k: v for k, v in _l519.items() if k not in ("per_titolo", "_rendimenti")}))
def _bench_rotto519():
    raise RuntimeError("Yahoo rifiuta")
_l519b = FT.leggi_righe(_d519, lettore=lambda r: None, bench=_bench_rotto519)
check("v519 leggi_righe: nessuna riga e i benchmark che sollevano non fanno morire la lettura — esito «non letto», la "
      "forza relativa resta del run",
      _l519b["esito"] == "non letto" and _l519b["non_letti"] == ["AAA", "BBB", "CCC", "DDD"] and _l519b["bench_m1"] is None)

# ⚠ le cache della pipeline si riempiono PRIMA dei thread (misurato il 30/10: _CANALI riempita a meta' da un altro
#   thread lasciava MU e BE senza settore, tassi e dollaro): il gate lo verifica ESEGUENDO la strada vera, con fetch_symbol
#   e canali_macro finti, e guarda l'ordine delle chiamate
_ud519 = FT._ud()
_ordine519 = []
_sal519 = (_ud519.fetch_symbol, _ud519.canali_macro, getattr(_ud519, "PREV_DATA", None))
try:
    _ud519.canali_macro = lambda: _ordine519.append("canali") or {}
    _ud519.fetch_symbol = lambda tk, name=None, currency="USD": _ordine519.append(("riga", tk, name, currency)) or None
    FT.leggi_righe(_d519, bench=lambda: None)
    _prev519 = _ud519.PREV_DATA
finally:
    _ud519.fetch_symbol, _ud519.canali_macro, _ud519.PREV_DATA = _sal519
check("v519 la strada vera: i canali macro si leggono una volta PRIMA di ogni riga, fetch_symbol riceve ticker, nome e "
      "valuta come nella pipeline (dalla watchlist configurata, o dalla riga), e il run vale come «run precedente»",
      bool(_ordine519) and _ordine519[0] == "canali" and _ordine519.count("canali") == 1
      and sorted(x[1] for x in _ordine519[1:]) == ["AAA", "AAA", "BBB", "BBB", "CCC", "CCC", "DDD", "DDD"]
      and all(len(x) == 4 and x[3] for x in _ordine519[1:]) and _prev519 is _d519, str(_ordine519[:4]))

# la sovrapposizione: righe, ricalcoli, esiti; e un trimestre che la riga porta gia' non si aggiunge due volte
_g519 = {"letto": "2026-10-30T21:00:00+00:00", "righe": {k: v for k, v in _l519.items() if k != "_rendimenti"},
         "trimestri": {"per_titolo": {"AAA": {"nuovi": [{"trim": "2026-09-30", "ricavi": 9}]}}}}
_d519s = {"updated_at": "2026-10-30T20:00:00Z", "macro": {}, "portfolio": [], "watchlist": _cp519.deepcopy(_d519["watchlist"])}
_s519 = FT.sovrapponi(_d519s, _g519)
_a519 = next(r for r in _s519["watchlist"] if r["ticker"] == "AAA")
_c519 = next(r for r in _s519["watchlist"] if r["ticker"] == "CCC")
_e519 = _s519["macro"]["_fonti_titoli"]["esiti"]["righe"]
check("v519 sovrapponi: la riga letta adesso entra, controvalore e forza relativa si rifanno, il contributo al rischio "
      "resta del run, la riga non letta resta quella della pipeline; l'esito dice quante e nomina i campi tenuti; il "
      "trimestre che la riga di adesso porta gia' non si aggiunge una seconda volta; data.json non si tocca",
      _a519["price"] == 120.0 and _a519["controvalore"] == 1200.0 and _a519["risk_contrib_pct"] == 12.0
      and _a519["rs_1m"] == UD.forza_relativa("AAA", _a519, _l519["bench_m1"])[0]
      and [(x["trim"], x["ricavi"]) for x in _a519["tv"]["conto_trim"]] == [("2026-09-30", 2), ("2026-06-30", 1)]
      and _c519["price"] == 100.0 and "fonte per 3 titoli su 4" in _e519 and "BBB (sector)" in _e519
      and _d519s["watchlist"][0]["price"] == 100.0, _e519)
_s519b = FT.sovrapponi(_cp519.deepcopy(_d519s), {"letto": "x", "righe": {"esito": "non letto", "errore": "rete giu'"}})
_cr519 = FT.con_righe(_d519s, _l519)
check("v519 senza righe lette l'esito dice pipeline e perche'; con_righe da' una COPIA fusa e lascia data.json intatto",
      _s519b["macro"]["_fonti_titoli"]["esiti"]["righe"] == "pipeline (rete giu')"
      and next(r for r in _cr519["watchlist"] if r["ticker"] == "AAA")["price"] == 120.0
      and _d519s["watchlist"][0]["price"] == 100.0)

# la resa nei tre stati
_cer519 = []
_rr519 = "\n".join(FT.righe_righe(_d519s, _l519, _cer519))
_cer519b = []
_rr519b = "\n".join(FT.righe_righe(_d519s, {"esito": "non letto", "errore": "rete giu'"}, _cer519b))
_rr519c = "\n".join(FT.righe_righe(_d519s, {**_l519, "bench_m1": None}, []))
check("v519 la resa: quante righe su quante, le rilette, le NON lette (e vanno cercate in rete), i campi tenuti dalla "
      "pipeline, cosa resta del run; senza lettura lo dice e lo mette fra le cose da cercare; senza benchmark avvisa che "
      "la forza relativa e' del run",
      "3 su 4 lette adesso con update_data.fetch_symbol" in _rr519 and "AAA, BBB, CCC" in _rr519
      and "NON lette, vale la riga del run: CCC" in _rr519 and "BBB (sector)" in _rr519
      and "contributo al rischio" in _rr519 and any("CCC" in c for c in _cer519)
      and "NON lette alla fonte (rete giu')" in _rr519b and len(_cer519b) == 1
      and "forza relativa a un mese resta quella del run" in _rr519c, _rr519)

# il collegamento: il giro legge le righe per prime, ne riusa analisti e rendimenti, e non salva i rendimenti
_cg519 = _corpo_di((_ROOT / "scripts" / "fonti_titoli.py").read_text(encoding="utf-8"), "leggi_alla_fonte")
check("v519 collegamento: il giro legge le righe, ne prende gli analisti (rilegge a parte solo chi manca) e i rendimenti "
      "per CDS e short, giudica trimestri, short e CDS sulle righe GIA' fuse, e non scrive i rendimenti su disco",
      "ex.submit(leggi_righe, d)" in _cg519 and 'g["righe"].pop("_rendimenti"' in _cg519
      and "dd = con_righe(d, g[\"righe\"])" in _cg519 and "leggi_short, dd, rend_di" in _cg519
      and "ferme(dd," in _cg519 and "leggi_cds(dd," in _cg519 and "rendimenti=rend_cds" in _cg519
      and "leggi_analisti(resto)" in _cg519 and FT.BLOCCHI[0] == "righe"
      and any(k == "righe" for k, _n, _t in FT.CADENZE))
def _solleva(f):
    try:
        f()
    except KeyError:
        return True
    return False
check("v519 lo stato del sistema prende le voci delle dipendenze per NOME, non per posizione: una parola che non c'e' o "
      "che ne trova due solleva invece di datare la voce accanto",
      # v522 — RIAGGANCIATO: la composizione degli ETF si legge in sessione e non e' piu' fra le dipendenze
      SS._voce("contributo al rischio").startswith("correlazioni")
      and all(_solleva(lambda w=w: SS._voce(w)) for w in ("parola che non c'e'", "de")))


# --- v519 le barre a 5 minuti: una barra che manca non e' una codifica cambiata (il 27/10/2026 cominciava alle 09:35) ---
def _sa519(giorni):
    """giorni: [(AAAA-MM-GG, ora d'inizio in minuti dalla mezzanotte, quante barre)], ora di PARETE scritta come UTC."""
    out = []
    for g, inizio, n in giorni:
        y, m, d = map(int, g.split("-"))
        base = _dt474(y, m, d, 0, 0, tzinfo=_tz491.utc).timestamp() + inizio * 60
        out += [{"t": int(base) + 300 * i, "o": 1.0, "h": 2.0, "l": 0.5, "c": 1.0, "v": 10} for i in range(n)]
    return {"status": 200, "data": out}
def _prova519(giorni):
    try:
        ROT.brief.jget = lambda url, timeout=20: _sa519(giorni)
        try:
            return len(ROT.brief.barre_5min("AAA")), None
        except ValueError as e:
            return None, str(e)
    finally:
        ROT.brief.jget = _vera491
_ok519 = _prova519([("2026-10-26", 570, 78), ("2026-10-27", 575, 77), ("2026-10-28", 570, 78)])
_tutti519 = _prova519([("2026-10-26", 575, 77), ("2026-10-27", 575, 77)])
_dopo519 = _prova519([("2026-10-26", 570, 78), ("2026-10-27", 810, 78)])
_prima519 = _prova519([("2026-10-26", 330, 78), ("2026-10-27", 330, 78)])
_oltre519 = _prova519([("2026-10-26", 570, 78), ("2026-10-27", 570, 100)])
check("v519 le barre a 5 minuti: una giornata a cui manca la barra delle 09:30 si legge (la fonte a volte non la porta), "
      "mentre una codifica cambiata — tutta la giornata spostata di ore, in avanti o indietro, o nessuna giornata alle "
      "09:30 esatte — resta illeggibile e lo dice",
      _ok519 == (233, None) and _tutti519[0] is None and "dopo le 09:30 in tutti i giorni" in _tutti519[1]
      and _dopo519[0] is None and "13:30" in _dopo519[1] and _prima519[0] is None and "05:30" in _prima519[1]
      and _oltre519[0] is None and "fino alle 17:45" in _oltre519[1],
      str((_ok519, _tutti519, _dopo519, _prima519, _oltre519)))


# --- v519 il periodo: chi e' entrato DURANTE il periodo non c'era alla chiusura d'inizio (INTC e ORCL il 30/10/2026) ---
_ops519 = [{"tk": "INT", "data": "2026-10-30", "verso": "acquisto", "qta": 130, "prezzo": 64.5, "fx": 1.1172},
           {"tk": "OLD", "data": "2026-10-30", "verso": "acquisto", "qta": 10, "prezzo": 100.0, "fx": 1.1172},
           {"tk": "PRE", "data": "2026-10-29", "verso": "acquisto", "qta": 37, "prezzo": 282.0, "fx": 1.113},
           {"tk": "DOP", "data": "2026-11-02", "verso": "acquisto", "qta": 5, "prezzo": 10.0, "fx": 1.1}]
_qty519 = {"INT": 130, "OLD": 50, "PRE": 37, "DOP": 5, "NUL": 7}
_en519 = NL.entrate_nel_periodo(_ops519, _qty519, "2026-10-29", "2026-10-30")
check("v519 entrate_nel_periodo: dentro chi ha un'operazione DOPO la chiusura d'inizio e fino alla seduta del blocco (non "
      "il giorno d'inizio, non dopo la fine, non chi non e' in portafoglio); «da zero» solo se la posizione intera e' stata "
      "comprata nel periodo, e la spesa e' quella delle operazioni",
      sorted(_en519) == ["INT", "OLD"] and _en519["INT"]["da_zero"] is True and _en519["INT"]["spesa"] == 130 * 64.5
      and _en519["OLD"]["da_zero"] is False and _en519["INT"]["data"] == "2026-10-30", str(_en519))
_cnl519 = _corpo_di((_ROOT / "scripts" / "numeri_libro.py").read_text(encoding="utf-8"), "calcola")
check("v519 collegamento: calcola toglie dal periodo e dalle 21 sedute chi e' entrato durante la finestra (come chi e' "
      "entrato dopo la seduta del blocco, v516), e passa le entrate alla resa",
      "durante = entrate_nel_periodo(ops, qty, ini, fine)" in _cnl519
      and "durante21 = entrate_nel_periodo(ops, qty, ini21, fine)" in _cnl519
      and "(None if t in dopo or t in durante else S[t].get(ini))" in _cnl519
      and "(None if t in dopo or t in durante21 else S[t].get(ini21))" in _cnl519
      and '"durante": durante' in _cnl519)
_o519 = {"inizio": "2026-10-29", "fine": "2026-10-30", "sedute": 1, "tot_usd": 1000.0, "ret_libro": -0.05, "pnl_libro": -50.0,
         "bench": {f: 0.0 for f in NL.FATTORI}, "ret_21": -0.1, "bench_21": {f: 0.0 for f in NL.FATTORI},
         "durante": {"INT": {"data": "2026-10-30", "da_zero": True, "dall_acquisto": 164.0},
                     "OLD": {"data": "2026-10-30", "da_zero": False}},
         "durante_21": ["INT", "OLD", "PRE"],
         "rischio": {"vol_ann": 0.4, "var95": 0.05, "es95": 0.06, "scommesse_eff": 2.0, "mcr": {}, "n_sedute": 251,
                     "beta_libro": {}}, "esclusi_matrice": [], "titoli": [], "stress": {}}
_ro519 = "\n".join(NL.sintesi(_o519)) if isinstance(NL.sintesi(_o519), list) else NL.sintesi(_o519)
check("v519 la resa: le entrate durante il periodo si nominano con la data e, se la posizione e' nata li', col risultato "
      "dal prezzo d'acquisto; una posizione che c'era gia' lo dice; a 21 sedute si nominano anche le altre",
      "entrate DURANTE il periodo, dopo la chiusura del 29/10/2026" in _ro519
      and "INT (30/10/2026, dal prezzo d'acquisto +164 $)" in _ro519 and "OLD (30/10/2026, posizione che c'era gia'" in _ro519
      and "a 21 sedute fuori anche chi ha un'operazione nella finestra: INT, OLD, PRE" in _ro519, _ro519[:900])


# --- v519 lo stato del sistema: i percorsi dei test si leggono dal workflow, e un commit che il CI non guarda non suona ---
_wf519 = "on:\n  pull_request:\n    paths: [\"a/**\"]\n  push:\n    branches: [main]\n    paths: [\"assets/**\", \"scripts/**\", \"index.html\"]\n"
check("v519 percorsi_ci legge i percorsi di `push:` da .github/workflows/tests.yml (non quelli della pull request), e "
      "guardato_dal_ci li applica: «cartella/**» guarda la cartella, un nome esatto quel file; senza workflow leggibile "
      "vale l'elenco prudente CODICE",
      SS.percorsi_ci(_wf519) == ("assets/**", "scripts/**", "index.html")
      and "scripts/**" in (SS.percorsi_ci() or ()) and SS.percorsi_ci("on:\n  workflow_dispatch:\n") is None
      and SS.guardato_dal_ci("scripts/x.py", ("scripts/**",)) and not SS.guardato_dal_ci("scriptsx/a.py", ("scripts/**",))
      and SS.guardato_dal_ci("index.html", ("index.html",)) and not SS.guardato_dal_ci("CLAUDE.md", ("scripts/**", "index.html")),
      str(SS.percorsi_ci()))
_sal519 = SS.percorsi_ci
try:
    SS.percorsi_ci = lambda testo=None: ("assets/**", "scripts/**", "index.html", ".github/workflows/tests.yml")
    _rl519 = "\n".join(SS.righe_codice(SS.stato_codice(
        _git518("0 0", "", "CLAUDE.md\nmemoria/LIBRO.md\nconfig/posizioni.json\n"), _gh518(sha="c" * 40))))
    _rs519 = "\n".join(SS.righe_codice(SS.stato_codice(
        _git518("0 0", "", "memoria/LIBRO.md\nscripts/y.py\n"), _gh518(sha="c" * 40))))
    SS.percorsi_ci = lambda testo=None: None
    _rn519 = "\n".join(SS.righe_codice(SS.stato_codice(
        _git518("0 0", "", "CLAUDE.md\n"), _gh518(sha="c" * 40))))
finally:
    SS.percorsi_ci = _sal519
check("v519 un commit dopo i test che tocca solo file che il CI non guarda (libro, configurazione, CLAUDE.md) e' in "
      "regola e lo dice, senza ⚠ — suonava dopo ogni registrazione nel libro; con uno script dentro HEAD non ha i suoi "
      "test e lo DICHIARA; senza workflow leggibile vale l'elenco prudente",
      "solo file che i test non guardano (CLAUDE.md, config/posizioni.json, memoria/LIBRO.md)" in _rl519
      and SS.AVVISO not in _rl519 and "HEAD e' un altro commit che tocca il codice" in _rs519
      and "HEAD e' un altro commit che tocca il codice" in _rn519, _rl519 + "\n" + _rs519 + "\n" + _rn519)

# ═══ v520 — ROIC e ROE nelle schede, nei concorrenti e negli ingressi; il ROI del conto dal broker ═══════════════
_x520 = {"al": "2026-08-31", "dal": "2025-09-01", "roic": 0.1414, "aliquota": 0.1295, "aliquota_base": "effettiva",
         "capitale_base": "media", "roe": 0.4359, "patrimonio_base": "media", "quota_patrimonio": 0.33,
         "esercizi": [{"al": "2026-08-31", "roic": 0.1414, "roe": 0.4359}, {"al": "2025-08-31", "roic": 0.15, "roe": 0.85},
                      {"al": "2024-08-31", "roic": 0.153, "roe": 2.14}]}
_rr520 = SP.riga_rendimento({"rendimento": _x520, "stats": {"roe": 0.4119}})
check("v520 la riga del rendimento: ROIC e ROE dei 12 mesi con la data, l'aliquota dichiarata, la LEVA detta quando il "
      "patrimonio e' meno di meta' del capitale investito, il ROE della fonte (non datato) dichiarato quando differisce, "
      "con le due cause possibili e senza sceglierne una (v514), e l'esercizio che chiude lo stesso trimestre dei 12 mesi "
      "NON ristampato (v415)", "12 mesi al 31/08/2026" in _rr520 and "ROIC 14,1%" in _rr520 and "ROE 43,6%" in _rr520
      and "aliquota effettiva 13,0%" in _rr520 and "il 33% del capitale investito" in _rr520
      and "41,2%" in _rr520 and "o dal periodo" in _rr520 and _rr520.count("31/08/2026") == 1
      and "31/08/2025 ROIC 15,0%, ROE 85,0%" in _rr520, _rr520)
_rs520 = (SP.riga_rendimento({}), SP.riga_rendimento({"rendimento": None}),
          SP.riga_rendimento({"rendimento": {"al": "2026-06-30", "motivo_roic": "risultato_operativo_mancante",
                                             "roe": 0.18, "patrimonio_base": "media", "esercizi": []},
                              "sector": "Financial Services"}),
          SP.riga_rendimento({"rendimento": {"al": "2026-06-30", "roic": -0.0009, "aliquota_base": "nessuna_perdita",
                                             "motivo_roe": "patrimonio_non_positivo", "esercizi": []}}))
check("v520 tre stati che non si confondono (v406): lo snapshot precedente alla v520 (il campo non c'e'), la fonte senza "
      "quattro trimestri (None), il misurato; una banca ha il ROIC n.d. col perche' e il ROE; un patrimonio negativo non "
      "da' un ROE; mai «-0,0%»", "snapshot precedente alla v520" in _rs520[0] and "quattro trimestri contigui" in _rs520[1]
      and "ROIC n.d. (la fonte non porta il risultato operativo; per banche e assicurazioni vale il ROE)" in _rs520[2]
      and "ROE 18,0%" in _rs520[2] and "ROE n.d. (patrimonio degli azionisti negativo" in _rs520[3]
      and "-0,0%" not in _rs520[3] and "ROIC -0,1%" in _rs520[3], " | ".join(_rs520))
_rb520 = SP.riga_rendimento({"rendimento": {"al": "2026-06-30", "roic": 0.02, "roe": -0.12, "esercizi": [],
                                            "aliquota_base": "fonte", "aliquota": 0.28},
                             "tv": {"conto_trim": [{"trim": "2026-09-26", "ricavi": 1}, {"trim": "2026-06-30", "ricavi": 1}]}})
check("v520 quando il conto ha un trimestre piu' recente dello stato patrimoniale (un comunicato ufficiale, Nasdaq) la "
      "riga lo dice: ROIC e ROE sono del periodo prima — il caso di INTC il 31/10/2026",
      "il trimestre al 26/09/2026 c'e' per ricavi e utile, non per lo stato patrimoniale" in _rb520
      and "aliquota normalizzata della fonte 28,0%" in _rb520, _rb520)
_sk520 = SP.scheda("TST", "POSIZIONE", {"TST": {"ticker": "TST", "name": "Test", "rendimento": _x520,
                                                "stats": {"roe": 0.4359}}}, {})
check("v520 il collegamento ESEGUITO (v483): la scheda di un nome porta la riga del rendimento, accanto alla valutazione",
      any("rendimento del capitale (12 mesi al 31/08/2026)" in x for x in _sk520)
      and [i for i, x in enumerate(_sk520) if "valutazione:" in x][0] + 1
      == [i for i, x in enumerate(_sk520) if "rendimento del capitale" in x][0], "\n".join(_sk520))
_gn520 = str(SP.genera({"watchlist": [], "macro": {}}, [], [])).splitlines()
check("v520 le convenzioni una volta per blocco (v407), in testa alle schede: il ROIC col capitale investito come la "
      "fonte lo pubblica, il ROE con la leva, l'aliquota, e il costo del capitale dichiarato NON calcolato",
      any(x.startswith("RENDIMENTO DEL CAPITALE") and "costo del capitale non e' calcolato" in x.replace("COSTO", "costo")
          for x in _gn520) and sum(x.startswith("RENDIMENTO DEL CAPITALE") for x in _gn520) == 1)
_ro520 = (ROT.riga_rendimento({"in_pipeline": False}), ROT.riga_rendimento({"in_pipeline": True, "rendimento": "assente"}),
          ROT.riga_rendimento({"in_pipeline": True, "rendimento": _x520, "stats": {}}))
check("v520 negli ingressi della watchlist la stessa resa delle schede (una sola, v161): fuori dalla pipeline n.d. col "
      "perche', snapshot precedente dichiarato, misurato come nelle schede",
      "titolo non seguito dalla pipeline" in _ro520[0] and "snapshot precedente alla v520" in _ro520[1]
      and _ro520[2] == SP.riga_rendimento({"rendimento": _x520, "stats": {}, "sector": None}), " | ".join(_ro520))
_src_rot520 = Path(ROT.__file__).read_text(encoding="utf-8")
check("v520 rotazione porta il rendimento della pipeline nei candidati di settore e nella watchlist, e stampa la riga "
      "accanto alla valutazione in entrambi i punti",
      _src_rot520.count('"rendimento": (pipe.get(') == 2 and _src_rot520.count('L.append(f"      {riga_rendimento(t)}")') == 2)
_orig520 = {k: getattr(KO._ud(), k) for k in ("conto_trimestrale", "credito", "combustione", "rendimento_capitale")}
try:
    KO._ud().conto_trimestrale = lambda t: _conto503
    KO._ud().credito = lambda t: {"debito_corrente": 100}
    KO._ud().combustione = lambda t, m, b: {"liquidita": 250}
    KO._ud().rendimento_capitale = lambda t: {"al": "2026-06-30", "roic": 0.2, "roe": 0.5, "quota_patrimonio": 0.3}
    _so520 = KO.salute("TSR", ticker=_T503(), oggi="2026-10-31")
    KO._ud().rendimento_capitale = lambda t: {"al": "2026-06-30", "motivo_roic": "risultato_operativo_mancante", "roe": 0.1}
    _sb520 = KO.salute("TSB", ticker=_T503(), oggi="2026-10-31")
finally:
    for _k520, _v520 in _orig520.items():
        setattr(KO._ud(), _k520, _v520)
check("v520 i concorrenti: ROIC e ROE con la funzione della pipeline, la stessa per il nome e per ogni concorrente (v161); "
      "il ROE di chi ha poco patrimonio dice che porta la leva; un ROIC che non c'e' porta il suo motivo; una lettura di "
      "prima della v520 lo dichiara invece di passare per n.d.",
      _so520.get("roic_12m") == 20.0 and _so520.get("roe_12m") == 50.0 and _so520.get("rendimento_al") == "2026-06-30"
      and "porta la leva" in KO._misura_txt("roe_12m", 50.0, _so520)
      and "risultato operativo" in KO._misura_txt("roic_12m", None, _sb520)
      and "precedente alla v520" in KO._misura_txt("roic_12m", None, {"versione": 504})
      and KO.VERSIONE >= 520, str([_so520, _sb520]))
_fp520, _ = FT.fonde({"ticker": "X", "price": 1}, {"ticker": "X", "price": 2, "rendimento": {"al": "2026-06-30", "roic": 0.1}})
check("v520 la lettura in sessione (v519) porta il campo nuovo: la pipeline che non lo ha ancora non lo perde, perche' "
      "non ha niente da perdere", (_fp520.get("rendimento") or {}).get("roic") == 0.1)

_LB520 = """## 1duodecies. IL CONTO DAL BROKER — fotografia
**Fotografia del broker: 31/10/2026 08:04**

| Titolo | Controvalore € | Profitto | Valuta del profitto | Profitto % |
|---|---|---|---|---|
| AAA | 11.000,00 | 1.000,00 | EUR | +10,00 |
| BBB | 4.000,00 | -1.000,00 | EUR | -20,00 |
| BTP-V28 | 10.200,00 | 200,00 | EUR | +2,00 |
| TOTALE TITOLI | 25.200,00 | 200,00 | EUR | +0,80 |
| TOTALE IN DOLLARI (azioni) | — | 0,00 | USD | +0,01 |
| TOTALE IN EURO (BTP) | — | 200,00 | EUR | +2,00 |

| Data valuta | Data registrazione | Titolo | Operazione | Azioni | Prezzo netto $ | Plus/minus € | Imposte € | Plus/minus precedenti |
|---|---|---|---|---|---|---|---|---|
| 06/10/2026 | 06/10/2026 | CCC | vendita | 70 | 145,33 | +100,00 | 26,00 | — |

## 2. ALTRO
| ZZZ | 1 | 2 | EUR | 3 |
"""
_bk520 = NL.leggi_conto_broker(_LB520)
check("v520 la sezione del broker si legge per tabelle: la fotografia con data e ora, le righe per titolo, i totali "
      "(titoli, dollari, euro), lo storico delle operazioni chiuse — solo dentro il proprio titolo (v454); una sezione "
      "assente e' None, diversa da 'nessuna riga' (v406): " + str(_bk520),
      _bk520["fotografia"] == "2026-10-31T08:04" and set(_bk520["righe"]) == {"AAA", "BBB", "BTP-V28"}
      and _bk520["righe"]["BBB"]["profitto"] == -1000.0 and set(_bk520["totali"]) == {"titoli", "usd", "eur"}
      and _bk520["chiuse"][0]["plus_eur"] == 100.0 and _bk520["chiuse"][0]["valuta"] == "2026-10-06"
      and NL.leggi_conto_broker("## 1. POSIZIONI\n| A | 1 |\n") is None)
_op520 = [{"tk": "BBB", "data": "2026-11-02", "verso": "acquisto", "qta": 10.0, "prezzo": 100.0, "fx": 1.1,
           "data_testo": "02/11/2026"}]
check("v520 il carico in euro del broker (controvalore meno profitto) vale finche' sul nome non c'e' un'operazione "
      "DOPO la fotografia: allora e' superato, e un carico di prima dell'operazione non si usa",
      NL.carico_broker(_bk520, [], "AAA") == {"carico_eur": 10000.0, "controvalore_eur": 11000.0, "profitto_eur": 1000.0}
      and NL.carico_broker(_bk520, _op520, "BBB") == {"superato": "2026-11-02"}
      and NL.carico_broker(_bk520, [], "ZZZ") is None)
_cb520 = NL.cambio_libro(_op520, {"AAA": 100, "BBB": 50}, {"AAA": 120.0, "BBB": 90.0}, 1.2, "BCE", None, 1000.0, 0.0,
                         broker=_bk520, pmc={"AAA": 110.0, "BBB": 100.0})
_xa520 = next((x for x in _cb520["coperte"] if x["tk"] == "AAA"), {})
check("v520 nel blocco del cambio il carico del broker prende il posto del registro: identita' prezzo + cambio = "
      "risultato in euro (v326), il cambio effettivo e' carico in dollari / carico in euro, e il nome con un'operazione "
      "dopo la fotografia e' dichiarato superato (qui il registro non lo copre per intero: resta parziale e nominato)",
      _xa520.get("fonte") == "broker" and abs((_xa520.get("carico_eur") or 0) - 10000) < 1e-9
      and abs((_xa520.get("fx_carico") or 0) - 11000 / 10000) < 1e-12
      and abs((_xa520.get("pnl_eur") or 0) - ((_xa520.get("effetto_prezzo") or 0) + (_xa520.get("effetto_cambio") or 0))) < 1e-9
      and abs((_xa520.get("valore_eur") or 0) - 100 * 120 / 1.2) < 1e-9 and _cb520["superati"] == [("BBB", "2026-11-02")]
      and (_cb520.get("totale") or {}).get("n") == 1 and abs((_cb520.get("totale") or {}).get("imposta", 1) - 0.0) < 1e-9,
      str(_cb520.get("coperte")))
_rcb520 = "\n".join(NL.righe_cambio(_cb520))
check("v520 la resa del cambio col broker: la fonte del carico dichiarata, la fotografia datata, il superato nominato",
      "cambio effettivo del broker, commissioni comprese" in _rcb520 and "fotografia del 31/10/2026 alle 08:04" in _rcb520
      and "SUPERATA da un'operazione successiva: BBB (02/11/2026)" in _rcb520, _rcb520)
_roi520 = NL.roi_conto(_bk520, {"AAA": 100, "BBB": 50, "DDD": 1}, {"AAA": 110.0, "BBB": 100.0, "DDD": 1.0}, 1.2)
_rr2520 = "\n".join(NL.righe_roi(_roi520))
check("v520 il ROI del conto: carico = controvalore meno profitto (25.000 €), il guadagno sul carico ricalcolato e la "
      "percentuale del broker dichiarata se diversa, le operazioni chiuse con le imposte, chi manca dalla fotografia "
      "nominato, e il ROI dall'inizio del conto DICHIARATO non calcolabile senza i versamenti (v396)",
      abs(_roi520["titoli"]["carico"] - 25000) < 1e-9 and abs(_roi520["titoli"]["pct_calcolato"] - 0.8) < 1e-9
      and _roi520["mancanti"] == ["DDD"] and _roi520["chiuse_tot"]["plus"] == 100.0
      and "NON CALCOLABILE" in _rr2520 and "versamenti netti" in _rr2520 and "DDD" in _rr2520
      and "nette +74,00 €" in _rr2520, _rr2520)
check("v520 senza la sezione del broker il blocco lo dice (il dato che manca, non un rendimento nullo)",
      "sezione IL CONTO DAL BROKER assente" in NL.righe_roi(None)[0])
_lib520 = (Path(__file__).resolve().parent.parent / "memoria" / "LIBRO.md").read_text(encoding="utf-8")
_bv520 = NL.leggi_conto_broker(_lib520)
_sez520 = _lib520.split("## 1duodecies.")[1].split("\n## ")[0] if "## 1duodecies." in _lib520 else ""
check("v520 il libro vero: la fotografia del broker datata, le righe delle posizioni e il BTP, i totali, lo storico; e "
      "NESSUN numero di conto ne' l'intestazione del conto (il repository e' pubblico)",
      _bv520 is not None and _bv520["fotografia"] and len(_bv520["righe"]) >= 2 and "titoli" in _bv520["totali"]
      and len(_bv520["chiuse"]) >= 1 and not re.search(r"\b\d[A-Z]\d{8,}\b", _sez520)
      and "PORTAFOGLIO DI" not in _sez520.upper())
_src_nl520 = Path(NL.__file__).read_text(encoding="utf-8")
check("v520 il collegamento in calcola: il broker letto una volta, passato al cambio col prezzo medio, e il ROI calcolato "
      "con lo stesso cambio del blocco; la sintesi stampa il blocco (calcola non gira offline: qui il testo e' la prova)",
      "_broker = leggi_conto_broker()" in _src_nl520 and "broker=_broker, pmc=pmc," in _src_nl520
      and 'out["conto"] = roi_conto(_broker, qty, pmc, pat_pipe[0], cassa_eur)' in _src_nl520
      and 'L.extend(righe_roi(o["conto"]))' in _src_nl520)


# ══ v521 — PREZZO DEL BTP E DEBITO A MARGINE LETTI IN SESSIONE (richiesta del CEO del 31/10/2026: «distaccarsi quanto
#   piu' possibile da GitHub»), con le funzioni della pipeline; lo stato si COSTRUISCE, nessuna rete ══════════════════
class _Risp521:
    def __init__(self, t):
        self.text = t
_PAG521 = ("<div>Prezzo ufficiale</div><span>101,59099</span><div>Data Pr Ufficiale</div><span>29/10/26</span>")
_b521 = FT.leggi_btp(lambda url: _Risp521(_PAG521))
def _getko521(url):
    raise ConnectionError("prova")
_bk521 = FT.leggi_btp(_getko521)
check("v521 leggi_btp: il prezzo ufficiale di Borsa Italiana con la sua data, con la funzione della pipeline; una pagina "
      "che non risponde e' NON LETTO col motivo, non un prezzo",
      _b521.get("esito") == "letto" and _b521.get("prezzo") == 101.59099 and _b521.get("data") == "2026-10-29"
      and _bk521.get("esito") == "non letto" and _bk521.get("errore"), f"{_b521} {_bk521}")
_FINRA521 = {"date": "2026-09-01", "value": 1480054, "series": "FINRA debit balances (mensile)", "yoy": 31.4}
_lv521 = [FT.leggi_leva(lambda prev, x=x: x) for x in
          (_FINRA521, {**_FINRA521, "unreliable": True, "series": "Fed Z.1"}, {**_FINRA521, "carried": True}, None)]
check("v521 leggi_leva: FINRA letta adesso vale; la Fed Z.1 (un'altra misura) e un dato riportato dal run precedente NON "
      "sono una lettura alla fonte, e FINRA che non risponde e' NON LETTO",
      _lv521[0].get("esito") == "letto" and _lv521[0]["valore"]["date"] == "2026-09-01"
      and all(x.get("esito") == "non letto" for x in _lv521[1:]), str(_lv521))
check("v521 leggi_leva chiama la funzione della pipeline SENZA il suo ripiego sul run precedente (qui il run precedente "
      "e' la pipeline stessa)",
      "(fetch or _ud().fetch_margin_debt)(None)" in Path(FT.__file__).read_text(encoding="utf-8"))

def _dati521(price_asof=None, md=None):
    # nominale e carico DIVERSI dalle costanti della pipeline: cosi' si vede se la sovrapposizione li tocca
    r = {"ticker": "BTP-V28", "qty": 30000, "pmc": 99.0, "price": 101.2, "value": 40480.0, "gain": 480.0,
         "gain_pct": 1.2}
    if price_asof:
        r.update({"price_asof": price_asof, "price_src": "Borsa Italiana, prezzo ufficiale"})
    return {"updated_at": "2026-10-31T00:31:43Z", "portfolio": [r], "watchlist": [],
            "macro": {"margin_debt": md if md is not None else {"date": "2026-08-01", "value": 1400000,
                                                                "series": "FINRA debit balances (mensile)"}}}
_lb521 = {"esito": "letto", "prezzo": 101.59099, "data": "2026-10-29", "voce": "prezzo ufficiale"}
_o521 = FT.sovrapponi(_dati521(), {"letto": "2026-10-31T08:00:00+00:00", "btp": _lb521, "leva": _lv521[0]})
_rb521 = _o521["portfolio"][0]
_es521 = _o521["macro"]["_fonti_titoli"]["esiti"]
check("v521 sovrapponi: il prezzo del BTP letto adesso sostituisce quello del run (prezzo, data, fonte, valore e "
      "guadagno rifatti con fetch_btp), e nominale e carico restano del run; il debito a margine del mese piu' recente "
      "vince; gli esiti lo dicono",
      _rb521["price"] == 101.59 and _rb521["price_asof"] == "2026-10-29" and _rb521["price_src"].startswith("Borsa")
      and abs(_rb521["value"] - 40636.4) < 0.01 and _rb521["qty"] == 30000 and _rb521["pmc"] == 99.0
      and _o521["macro"]["margin_debt"]["date"] == "2026-09-01"
      and _es521.get("btp") == "fonte (prezzo ufficiale del 29/10/2026)"
      and _es521.get("leva") == "fonte (FINRA, settembre 2026)", f"{_rb521} {_es521}")
_o521b = FT.sovrapponi(_dati521("2026-10-30"), {"letto": "x", "btp": _lb521, "leva": _lv521[0]})
_o521c = FT.sovrapponi(_dati521("2026-10-28"), {"letto": "x", "btp": {**_lb521, "data": None}, "leva": _lv521[0]})
_o521d = FT.sovrapponi(_dati521(md={"date": "2026-10-01", "value": 1500000, "series": "FINRA"}),
                       {"letto": "x", "btp": _lb521, "leva": _lv521[0]})
_o521e = FT.sovrapponi(_dati521(md={"date": "2026-10-01", "value": 1500000, "series": "FINRA", "carried": True}),
                       {"letto": "x", "btp": _lb521, "leva": _lv521[0]})
check("v521 una lettura piu' vecchia, o senza data contro un prezzo datato, NON scavalca il run (v396); un mese di leva "
      "piu' recente nel run resta, ma un mese RIPORTATO dal run precedente cede il posto a FINRA letta adesso",
      _o521b["portfolio"][0]["price"] == 101.2 and _o521b["portfolio"][0]["price_asof"] == "2026-10-30"
      and _o521c["portfolio"][0]["price"] == 101.2
      and _o521d["macro"]["margin_debt"]["date"] == "2026-10-01"
      and _o521e["macro"]["margin_debt"]["date"] == "2026-09-01"
      and _o521b["macro"]["_fonti_titoli"]["esiti"]["btp"].startswith("pipeline (il run ha il prezzo del 30/10/2026")
      and "piu' recente" in _o521d["macro"]["_fonti_titoli"]["esiti"]["leva"])
_o521f = FT.sovrapponi(_dati521(), {"letto": "x", "btp": {"esito": "non letto", "errore": "prova"},
                                    "leva": {"esito": "non letto", "errore": "prova"}})
check("v521 senza la lettura alla fonte vale il run, e l'esito dice perche' e cosa porta il run (la fonte del prezzo, il "
      "mese della leva)",
      _o521f["portfolio"][0]["price"] == 101.2
      and _o521f["macro"]["_fonti_titoli"]["esiti"]["btp"].startswith("pipeline (prova")
      and "agosto 2026" in _o521f["macro"]["_fonti_titoli"]["esiti"]["leva"])
_c521 = []
_rr521 = "\n".join(FT.righe_btp_leva(_dati521(), {"btp": _lb521, "leva": _lv521[0]}, _c521))
_c521b = []
_dd521 = _dati521()
_dd521["portfolio"][0]["price_src"] = "RIPIEGO: 103,25 scritto nel codice, NON un prezzo di mercato"
_dd521["macro"]["margin_debt"]["carried"] = True
_rr521b = "\n".join(FT.righe_btp_leva(_dd521, {"btp": {"esito": "non letto", "errore": "prova"},
                                               "leva": {"esito": "non letto", "errore": "prova"}}, _c521b))
check("v521 la resa: il prezzo del BTP con la data della pagina e quello del run accanto; il mese della leva per NOME "
      "(v392), in miliardi; senza la fonte, un prezzo di RIPIEGO o un mese RIPORTATO nel run diventano una voce da cercare",
      "101,591 del 29/10/2026" in _rr521 and "nel run: 101,20 senza data" in _rr521
      and "settembre 2026, 1.480 miliardi $" in _rr521 and "DIVERSO dal run" in _rr521 and not _c521
      and "NON letto alla fonte" in _rr521b and len(_c521b) == 2 and "RIPORTATO" in _rr521b, _rr521 + "\n" + _rr521b)
_src521 = Path(FT.__file__).read_text(encoding="utf-8")
check("v521 il collegamento: il giro legge BTP e leva insieme agli altri blocchi, sovrapponi li applica, la resa li "
      "stampa, e le cadenze li dichiarano (calcola non gira offline: qui il testo e' la prova)",
      "ex.submit(leggi_btp)" in _src521 and "ex.submit(leggi_leva)" in _src521
      and 'g["btp"] = f_btp.result()' in _src521 and 'g["leva"] = f_lv.result()' in _src521
      and 'esiti["btp"] = applica_btp(out, giro.get("btp") or {})' in _src521
      and 'esiti["leva"] = applica_leva(m, giro.get("leva") or {})' in _src521
      and "L.extend(righe_btp_leva(d, g, cercare))" in _src521
      and {"btp", "leva"} <= set(FT.BLOCCHI) and {"btp", "leva"} <= {k for k, _n, _t in FT.CADENZE})
check("v521 BTP e debito a margine escono dalle dipendenze da GitHub ed entrano fra cio' che si rilegge qui: in UNO dei "
      "due elenchi, e lo stato del sistema non li data piu' dal run",
      not any("BTP" in v or "debito a margine" in v for v in _FD518.SOLO_PIPELINE)
      and sum("BTP" in v for v in _FD518.RILETTI_PER_TITOLO) == 1
      and sum("debito a margine" in v for v in _FD518.RILETTI_PER_TITOLO) == 1
      and set(SS.date_dipendenze({"updated_at": "x", "macro": {}, "portfolio": []})) == set(_FD518.SOLO_PIPELINE))
_al521 = Path(Path(FT.__file__).parent / "analisi_libro.py").read_text(encoding="utf-8")
check("v521 analisi_libro.stato_patrimoniale legge il prezzo del BTP con la lettura del giro sovrapposta "
      "(fonti_titoli.carica, mai la rete) e porta la fonte e la data del prezzo",
      "dd = fonti_titoli.carica(dd) or dd" in _al521 and '"btp_fonte": fonte, "btp_al": al' in _al521)

# ══ v522 — SEC EDGAR E LA COMPOSIZIONE DEGLI ETF IN SESSIONE; LA RISERVA DEI CDS; IL BTP PIU' RECENTE ═══════════════
# Il CEO, 31/10/2026: *"3 si ma scegli tu soluzione migliore"* (il contatto per SEC dalla sessione) e *"Stato del sistema
#   … trova tu soluzione"*. Gli stati si COSTRUISCONO: nessuna rete (v425, v429).
import json as _js522
import hashlib as _hl522
import tempfile as _tf522
import copy as _cp522
_ud522 = FT._ud()


def _scrivi522(p, per):
    p.write_text(_js522.dumps({"aggiornato": "2026-10-30", "per_titolo": per}), encoding="utf-8")


with _tf522.TemporaryDirectory() as _d522:
    _rp522, _sp522 = Path(_d522) / "repo.json", Path(_d522) / "sess.json"
    _V522 = _ud522.XBRL_VERSIONE
    _scrivi522(_rp522, {"AAA": {"deposito": {"data": "2026-08-01", "accn": "r1"}, "versione": _V522, "letto_il": "2026-08-02"},
                        "BBB": {"deposito": {"data": "2026-07-01", "accn": "r2"}, "versione": _V522, "letto_il": "2026-07-02"},
                        "DDD": {"deposito": {"data": "2026-09-01", "accn": "r4"}, "versione": _V522, "letto_il": "2026-09-02"}})
    _scrivi522(_sp522, {"AAA": {"deposito": {"data": "2026-10-30", "accn": "s1"}, "versione": _V522, "letto_il": "2026-10-31"},
                        "CCC": {"deposito": {"data": "2026-10-01", "accn": "s3"}, "versione": _V522, "letto_il": "2026-10-02"},
                        "DDD": {"deposito": {"data": "2026-09-01", "accn": "r4"}, "versione": 500, "letto_il": "2026-10-31"}})
    _sem522 = _js522.loads(FT.semina_debito(_rp522, _sp522).read_text(encoding="utf-8"))["per_titolo"]
check("v522 semina_debito: la cache della sessione parte da quella del repo, e per ogni nome vale il bilancio piu' "
      "recente; a pari bilancio la versione corrente (una lettura di una versione precedente va rifatta, v502)",
      # gli accessi restituiscono None invece di sollevare: un nome perso fa cadere il check, non la suite (v407)
      ((_sem522.get("AAA") or {}).get("deposito") or {}).get("accn") == "s1"
      and ((_sem522.get("BBB") or {}).get("deposito") or {}).get("accn") == "r2"
      and ((_sem522.get("CCC") or {}).get("deposito") or {}).get("accn") == "s3"
      and (_sem522.get("DDD") or {}).get("versione") == _V522, str(_sem522))


class _R522:
    def __init__(self, js=None, err=None):
        self._js, self._err = js, err

    def raise_for_status(self):
        if self._err:
            raise RuntimeError(self._err)

    def json(self):
        return self._js


_SUB522 = {"filings": {"recent": {"form": ["10-Q", "8-K", "8-K", "8-K", "8-K"],
                                  "filingDate": ["2026-10-30", "2026-10-28", "2026-07-29", "2026-04-29", "2026-01-28"],
                                  "items": ["", "2.02", "2.02", "2.02", "2.02"],
                                  "accessionNumber": ["q1", "k1", "k2", "k3", "k4"], "reportDate": ["2026-09-30", "", "", "", ""],
                                  "acceptanceDateTime": ["2026-10-30T20:00:00.000Z"] * 5}}}
_fatti522 = []


def _get522(url, headers=None, timeout=None):
    if "company_tickers" in url:
        return _R522({"0": {"ticker": "AAA", "cik_str": 11}, "1": {"ticker": "BBB", "cik_str": 22}})
    if "companyfacts" in url:
        _fatti522.append(url)
        return _R522({"facts": {"us-gaap": {}}})
    if "CIK0000000011" in url:
        return _R522(_SUB522)
    return _R522(err="500 Server Error")


with _tf522.TemporaryDirectory() as _d522:
    _rp522, _sp522 = Path(_d522) / "repo.json", Path(_d522) / "sess.json"
    _scrivi522(_rp522, {"AAA": {"cik": 11, "deposito": {"forma": "10-Q", "data": "2026-10-30", "accn": "q1"},
                                "versione": _ud522.XBRL_VERSIONE, "letto_il": "2026-10-31"}})
    _h522 = _hl522.sha256(_rp522.read_bytes()).hexdigest()
    _wl522 = [{"ticker": "AAA"}, {"ticker": "BBB"}, {"ticker": "^NDX"}]
    _e522 = FT.leggi_edgar(["AAA"], get=_get522, percorso=_sp522, repo=_rp522, watchlist=_wl522, pausa=0, pausa_xbrl=0)
    _f522a = list(_fatti522)
    _scrivi522(_rp522, {"AAA": {"cik": 11, "deposito": {"forma": "10-Q", "data": "2026-07-30", "accn": "q0"},
                                "versione": _ud522.XBRL_VERSIONE, "letto_il": "2026-08-01"}})
    _sp522.unlink()
    _h522b = _hl522.sha256(_rp522.read_bytes()).hexdigest()
    _e522b = FT.leggi_edgar(["AAA"], get=_get522, percorso=_sp522, repo=_rp522, watchlist=_wl522, pausa=0, pausa_xbrl=0)
    _intatto522 = _hl522.sha256(_rp522.read_bytes()).hexdigest() == _h522b
    _e522c = FT.leggi_edgar(["AAA"], get=lambda u, **k: _R522(err="403 Forbidden"), percorso=_sp522, repo=_rp522,
                            watchlist=_wl522, pausa=0, pausa_xbrl=0)
check("v522 leggi_edgar: la funzione della pipeline sui nomi seguiti (un indice non e' una societa'); i fatti di un "
      "bilancio che il repo ha gia' letto NON si rileggono, quelli di un 10-Q nuovo si', senza scrivere il file del repo; "
      "il nome che SEC non restituisce resta fra gli errori; senza SEC l'esito e' «non letto», mai un'eccezione",
      _e522["esito"] == "letto" and _e522["seguiti"] == 2 and _f522a == []
      and ((_e522["sec_calendario"] or {}).get("per_titolo") or {}).get("AAA", {}).get("cadenza_gg") == 91
      and "BBB" in (_e522.get("errori_titoli") or {})
      and _e522b["debito_sec"]["letti_ora"] == ["AAA"] and len(_fatti522) == 1 and _intatto522
      and _e522c["esito"] == "non letto" and "403" in _e522c["errore"], str(_e522)[:600])
check("v522 periodici_edgar: l'ultimo 10-Q o 10-K letto da EDGAR nella stessa forma delle date di Yahoo (una modifica "
      "conta come la forma di base), perche' ferme e la resa ne leggano una sola",
      FT.periodici_edgar({"bilanci": {"AAA": {"forma": "10-Q/A", "data": "2026-10-30"}, "BBB": None}})
      == {"AAA": {"10-Q": "2026-10-30"}} and FT.periodici_edgar({}) == {})

# la sovrapposizione: chi SEC non ha restituito tiene la voce del run, DICHIARATO
_m522 = {"sec_calendario": {"per_titolo": {"AAA": {"ultimo_deposito": "2026-07-29"}, "BBB": {"ultimo_deposito": "2026-07-15"}},
                            "ore_depositi": {"per_titolo": {"BBB": [{"data": "2026-07-15"}]}},
                            "storia_quotazione": {"per_titolo": {"BBB": {"veicolo": None}}}, "senza_8k": ["EEE"]},
         "debito_sec": {"per_titolo": {"BBB": {"cik": 22}}}}
_l522 = {"esito": "letto", "seguiti": 3, "errori_titoli": {"BBB": "500", "EEE": "500"},
         "sec_calendario": {"per_titolo": {"AAA": {"ultimo_deposito": "2026-10-28"}}, "ore_depositi": {"per_titolo": {}},
                            "storia_quotazione": {"per_titolo": {}}, "senza_8k": []},
         "debito_sec": {"per_titolo": {"AAA": {"cik": 11}}, "letti_ora": ["AAA"]}}
def _a522(x, *chiavi):
    """Un percorso che manca e' None: un check deve cadere col suo nome, non far morire la suite (v407, v471)."""
    for k in chiavi:
        x = x.get(k) if isinstance(x, dict) else None
    return x


_mm522 = _cp522.deepcopy(_m522)
_es522 = FT.applica_edgar(_mm522, _l522)
_mn522 = _cp522.deepcopy(_m522)
_esn522 = FT.applica_edgar(_mn522, {"esito": "non letto", "errore": "403"})
check("v522 applica_edgar: il calendario di adesso al posto del run; chi SEC non ha restituito tiene calendario, ore, "
      "storia, posto fra gli esteri e debito del run, e l'esito lo nomina; senza lettura il run resta com'e'",
      _a522(_mm522, "sec_calendario", "per_titolo", "AAA", "ultimo_deposito") == "2026-10-28"
      and _a522(_mm522, "sec_calendario", "per_titolo", "BBB", "ultimo_deposito") == "2026-07-15"
      and "BBB" in (_a522(_mm522, "sec_calendario", "ore_depositi", "per_titolo") or {})
      and "BBB" in (_a522(_mm522, "sec_calendario", "storia_quotazione", "per_titolo") or {})
      and _a522(_mm522, "sec_calendario", "senza_8k") == ["EEE"]
      and _a522(_mm522, "sec_calendario", "_sessione", "dalla_pipeline") == ["BBB", "EEE"]
      and _a522(_mm522, "debito_sec", "per_titolo", "BBB") == {"cik": 22}
      and _a522(_mm522, "debito_sec", "per_titolo", "AAA") == {"cik": 11}
      and "del run per BBB, EEE" in _es522 and "bilanci letti ora: AAA" in _es522 and _es522.startswith("fonte (")
      and _mn522 == _m522 and _esn522 == "pipeline (403)", _es522)

# la composizione degli ETF
_t522 = {"tilt": [{"ticker": "SMH", "name": "Semi", "prime": [{"tk": "OLD"}]}, {"ticker": "XLE", "prime": [{"tk": "XOM"}]}]}
_et522 = FT.applica_etf(_t522, {"esito": "letto", "per_etf": {"SMH": [{"tk": "NVDA", "peso": 20.0}]}, "vuoti": ["GLD"],
                                "giorno": "2026-10-31"})
_tv522 = {}
_etv522 = FT.applica_etf(_tv522, {"esito": "letto", "per_etf": {"SMH": [{"tk": "NVDA"}]}, "vuoti": [], "giorno": "2026-10-31"})
_tn522 = _cp522.deepcopy(_t522)
_etn522 = FT.applica_etf(_tn522, {"esito": "non letto", "errore": "429"})
check("v522 applica_etf: la composizione letta adesso ETF per ETF, chi il fornitore non restituisce tiene quella del run "
      "(nominato); senza macro.tilt nel run le righe si costruiscono da update_data.SECTOR_ETF, e la rotazione ha il suo "
      "universo; senza lettura il run resta com'e'",
      _t522["tilt"][0]["prime"] == [{"tk": "NVDA", "peso": 20.0}] and _t522["tilt"][0].get("prime_letto_il") == "2026-10-31"
      and _t522["tilt"][1]["prime"] == [{"tk": "XOM"}] and "del run per XLE" in _et522
      and len(_tv522.get("tilt") or []) == len(_ud522.SECTOR_ETF) and "costruite" in _etv522
      and (next((r for r in (_tv522.get("tilt") or []) if r.get("ticker") == "SMH"), {}) or {}).get("prime") == [{"tk": "NVDA"}]
      and all(r.get("name") for r in (_tv522.get("tilt") or []))
      and _tn522 == _t522 and _etn522 == "pipeline (429)", _et522 + " / " + _etv522)

# il giro ESEGUITO (v483): EDGAR ed ETF col resto, Yahoo per le date solo come ripiego, le tabelle ferme sui depositi
#   di adesso — con le letture sostituite, nessuna rete
_orig522 = {k: getattr(FT, k) for k in ("leggi_righe", "leggi_edgar", "leggi_etf", "leggi_analisti", "leggi_sec",
                                        "leggi_short", "leggi_btp", "leggi_leva", "ferme", "leggi_cds")}
_fw_orig522 = _ud522.fedwatch_da
_visti522 = {"sec": 0, "ferme": []}


def _laf522(edgar):
    FT.leggi_righe = lambda d: {"esito": "letto", "per_titolo": {}, "_rendimenti": {}}
    _ud522.fedwatch_da = lambda: {}
    FT.leggi_edgar = lambda nomi: edgar
    FT.leggi_etf = lambda: {"esito": "letto", "per_etf": {"SMH": [{"tk": "NVDA"}]}, "vuoti": []}
    FT.leggi_analisti = lambda nomi: {}
    FT.leggi_sec = lambda nomi: (_visti522.__setitem__("sec", _visti522["sec"] + 1), {"AAA": {"10-Q": "2026-10-30"}})[1]
    FT.leggi_short = lambda d, f: {"esito": "stesso regolamento"}
    FT.leggi_btp = lambda: {"esito": "non letto", "errore": "prova"}
    FT.leggi_leva = lambda: {"esito": "non letto", "errore": "prova"}
    FT.ferme = lambda dd, per: (_visti522["ferme"].append((((dd.get("macro") or {}).get("sec_calendario") or {}), per)), {})[1]
    FT.leggi_cds = lambda *a, **k: {"esito": "stesso giorno"}
    return FT.leggi_alla_fonte({"watchlist": [], "portfolio": [],
                                "macro": {"sec_calendario": {"per_titolo": {"AAA": {"ultimo_deposito": "2026-07-29"}}}}},
                               ["AAA"])


try:
    _g522 = _laf522({"esito": "letto", "seguiti": 1, "errori_titoli": {},
                     "sec_calendario": {"per_titolo": {"AAA": {"ultimo_deposito": "2026-10-28"}}, "senza_8k": []},
                     "debito_sec": {"per_titolo": {}}, "bilanci": {"AAA": {"forma": "10-Q", "data": "2026-10-30"}}})
    _sec_dopo_ed522 = _visti522["sec"]
    _g522n = _laf522({"esito": "non letto", "errore": "403"})
finally:
    for _k522, _v522 in _orig522.items():
        setattr(FT, _k522, _v522)
    _ud522.fedwatch_da = _fw_orig522
check("v522 il giro eseguito: EDGAR e composizione degli ETF si leggono col resto; con EDGAR le date dei 10-Q vengono da "
      "EDGAR e Yahoo NON si chiama; le tabelle ferme si giudicano sul calendario letto adesso; senza EDGAR, Yahoo e' il "
      "ripiego dichiarato",
      _a522(_g522, "edgar", "esito") == "letto" and _a522(_g522, "etf", "esito") == "letto" and _sec_dopo_ed522 == 0
      and _a522(_g522, "sec", "fonte") == "SEC EDGAR" and _a522(_g522, "sec", "per_titolo") == {"AAA": {"10-Q": "2026-10-30"}}
      and len(_visti522["ferme"]) == 2
      and _a522(_visti522["ferme"][0][0], "per_titolo", "AAA", "ultimo_deposito") == "2026-10-28"
      and _visti522["ferme"][0][1] == {"AAA": {"10-Q": "2026-10-30"}}
      and _visti522["sec"] == 1 and str(_a522(_g522n, "sec", "fonte")).startswith("Yahoo, ripiego: EDGAR 403")
      and _a522(_visti522["ferme"][1][0], "per_titolo", "AAA", "ultimo_deposito") == "2026-07-29",
      str(_g522.get("sec")) + " / " + str(_g522n.get("sec")))
_ov522 = FT.sovrapponi({"watchlist": [], "portfolio": [], "macro": {"tilt": [{"ticker": "SMH", "prime": []}]}}, _g522)
_ov522n = FT.sovrapponi({"watchlist": [], "portfolio": [], "macro": {}}, None)
check("v522 sovrapponi: il calendario di EDGAR e la composizione letti adesso entrano in data.json, e macro._fonti_titoli "
      "dice chi ha vinto per ciascuno (senza lettura: la pipeline, detto)",
      _a522(_ov522, "macro", "sec_calendario", "per_titolo", "AAA", "ultimo_deposito") == "2026-10-28"
      and (_a522(_ov522, "macro", "tilt") or [{}])[0].get("prime") == [{"tk": "NVDA"}]
      and str(_a522(_ov522, "macro", "_fonti_titoli", "esiti", "edgar")).startswith("fonte (SEC EDGAR letto adesso")
      and str(_a522(_ov522, "macro", "_fonti_titoli", "esiti", "etf")).startswith("fonte (composizione letta adesso")
      and "SEC EDGAR" in str(_a522(_ov522, "macro", "_fonti_titoli", "esiti", "sec"))
      and all(str(_a522(_ov522n, "macro", "_fonti_titoli", "esiti", k)).startswith("pipeline") for k in ("edgar", "etf")),
      str(_ov522["macro"].get("_fonti_titoli")))

# la resa
_c522 = []
_d522r = {"macro": {"sec_calendario": {"per_titolo": {"AAA": {"ultimo_deposito": "2026-07-29"}}},
                    "tilt": [{"ticker": "SMH", "prime": [{"tk": "OLD"}]}]}}
_re522 = "\n".join(FT.righe_edgar(_d522r, {"esito": "letto", "seguiti": 2, "secondi": 28.3, "errori_titoli": {"BBB": "500"},
                                           "sec_calendario": {"per_titolo": {"AAA": {"ultimo_deposito": "2026-10-28"}},
                                                              "senza_8k": []},
                                           "debito_sec": {"per_titolo": {"AAA": {}}, "letti_ora": [], "errori": {"AAA": "x"}}},
                                   _c522))
_c522n = []
_ren522 = "\n".join(FT.righe_edgar(_d522r, {"esito": "non letto", "errore": "403"}, _c522n))
_rt522 = "\n".join(FT.righe_etf(_d522r, {"esito": "letto", "per_etf": {"SMH": [{"tk": "NVDA"}]}, "vuoti": ["GLD"]}))
_rt522v = "\n".join(FT.righe_etf({"macro": {}}, {"esito": "letto", "per_etf": {"SMH": [{"tk": "NVDA"}]}, "vuoti": []}))
check("v522 la resa: il deposito di risultati PIU' RECENTE del run si nomina con le due date; chi SEC non restituisce e il "
      "bilancio nuovo non riletto si dicono, e quest'ultimo diventa una voce da cercare; senza EDGAR il run vale, detto; "
      "la composizione nomina gli ETF cambiati e il fornitore che non risponde",
      "AAA (8-K del 28/10/2026; nel run 29/07/2026)" in _re522 and "NON restituiti da SEC" in _re522
      and "bilancio nuovo NON riletto" in _re522 and len(_c522) == 1
      and "NON letto alla fonte (403)" in _ren522 and len(_c522n) == 1
      and "nomi diversi dal run per SMH" in _rt522 and "senza composizione dal fornitore: GLD" in _rt522
      and "il run non porta macro.tilt" in _rt522v, _re522 + "\n" + _rt522)
_src522 = Path(FT.__file__).read_text(encoding="utf-8")
check("v522 il collegamento della resa e dei blocchi: sintesi stampa EDGAR ed ETF, le cadenze li dichiarano, e il blocco "
      "EDGAR e' fra i blocchi del giro (calcola non gira offline: qui il testo e' la prova)",
      'L.extend(righe_edgar(d, g.get("edgar") or {}, cercare))' in _src522
      and 'L.extend(righe_etf(d, g.get("etf") or {}))' in _src522
      and {"edgar", "etf"} <= set(FT.BLOCCHI) and {"edgar", "etf"} <= {k for k, _n, _t in FT.CADENZE})

# la riserva dei CDS: non cresce quando la pipeline gira, regge quando non gira
with _tf522.TemporaryDirectory() as _d522:
    _ps522 = Path(_d522) / "cds_sessione.jsonl"
    _ud522.scrivi_storia_cds([{"d": "2026-10-29", "p": {"X": [1, 2]}, "i": {"HY": [3, 4]}},
                              {"d": "2026-10-30", "p": {"X": [1, 2], "Y": [5, 6]}, "i": {}}], _ps522)
    _repo522 = [{"d": "2026-10-29", "p": {"X": [1, 2], "Z": [0, 0]}, "i": {"HY": [3, 4], "IG": [1, 1]}},
                {"d": "2026-10-30", "p": {"X": [1, 2]}, "i": {}}]
    _rsc_orig522 = _ud522.righe_storia_cds
    _ud522.righe_storia_cds = lambda lettura, tasso: []
    try:
        _cons522 = FT.conserva_giorni_cds({}, None, _repo522, percorso=_ps522)
    finally:
        _ud522.righe_storia_cds = _rsc_orig522
    _rimasti522 = [r["d"] for r in _ud522.leggi_storia_cds(_ps522)]
check("v522 la riserva dei CDS della sessione: un giorno che il repo ha COMPLETO (ogni entita' e indice) si toglie, uno "
      "che il repo ha a meta' resta; e il tetto e' quello dello storico del repo, perche' la riserva regga anche una "
      "pipeline ferma a lungo",
      _cons522 == [] and _rimasti522 == ["2026-10-30"]
      and FT.gia_nel_repo({"d": "2026-10-29", "p": {"X": 1}, "i": {}}, _repo522)
      and not FT.gia_nel_repo({"d": "2026-10-31", "p": {}, "i": {}}, _repo522)
      and FT.CDS_SESSIONE_GIORNI == _ud522.CDS_STORIA_MAX, str(_rimasti522))

# lo stato del sistema e le dipendenze
_pl522 = SS.righe_pipeline(SS.stato_pipeline(_dati518("2026-10-30T17:30:00Z"), _ad518, _ghp518([])), _ad518)
check("v522 lo stato del sistema dice, in testa alla pipeline, cosa tocca un suo guasto (la pagina e lo storico dei CDS, "
      "con la riserva della sessione): un avviso li' non vuol dire «l'analisi e' sbagliata»",
      "cosa tocca un suo guasto" in _pl522[1] and "PAGINA" in _pl522[1] and "cds_sessione" in _pl522[1]
      and "RISERVA" in _pl522[1], _pl522[1])
check("v522 SEC EDGAR e la composizione degli ETF escono dalle dipendenze da GitHub ed entrano fra cio' che si rilegge "
      "qui (una volta sola); lo stato del sistema non li data piu' dal run",
      not any("SEC" in v or "ETF" in v for v in _FD518.SOLO_PIPELINE)
      and sum("SEC EDGAR" in v for v in _FD518.RILETTI_PER_TITOLO) == 1
      and sum("composizione degli ETF" in v for v in _FD518.RILETTI_PER_TITOLO) == 1
      and set(SS.date_dipendenze({"updated_at": "x", "macro": {}, "portfolio": []})) == set(_FD518.SOLO_PIPELINE)
      and "numeri_libro" in next(v for v in _FD518.SOLO_PIPELINE if "contributo al rischio" in v))
_c522b = []
_rb522 = "\n".join(FT.righe_btp_leva({"portfolio": [{"ticker": "BTP-V28", "price": 101.59, "price_asof": "2026-10-29",
                                                     "price_src": "Borsa Italiana, prezzo ufficiale"}], "macro": {}},
                                     {"btp": {"esito": "letto", "prezzo": 101.63, "data": "2026-10-30",
                                              "voce": "prezzo di riferimento", "rateo_netto": 0.2568,
                                              "altro": {"prezzo": 101.59099, "data": "2026-10-29", "voce": "prezzo ufficiale"}},
                                      "leva": {"esito": "non letto", "errore": "prova"}}, _c522b))
check("v522 la resa del BTP: il prezzo piu' recente con la sua voce e la sua data, l'altro prezzo datato accanto, e il "
      "rateo netto dichiarato (il valore resta a corso secco)",
      "101,630 del 30/10/2026 (prezzo di riferimento)" in _rb522 and "prezzo ufficiale 101,591 del 29/10/2026" in _rb522
      and "rateo netto 0,2568 ogni 100 di nominale" in _rb522, _rb522)


# ══ v523 — IL RENDICONTO TRIMESTRALE DEL BROKER (LIBRO.md §1terdecies) E IL RENDIMENTO DEL DEPOSITO TITOLI ═══════════
#   Il CEO, 31/10/2026: «Scegli tu le soluzioni. Allego documenti ma non aggiornatissimi». Il rendimento fra due
#   rendiconti a Dietz modificato: lo stato si COSTRUISCE, e l'aritmetica attesa si scrive qui a mano (v326)
_LIB523 = """## 1duodecies. IL CONTO DAL BROKER — altro
| AAA | 9,00 | 9,00 | 9,00 |

## 1terdecies. RENDICONTO TRIMESTRALE DEL DEPOSITO TITOLI — dal broker (v523)

**Rendiconto dal 31/03/2026 al 30/06/2026** (prodotto il 15/07/2026)

- totale titoli al 30/06/2026: 2.300,00 €
- ratei del BTP: 10,00 € al 31/03/2026 · 12,00 € al 30/06/2026
- conto corrente al 30/06/2026: 500,00 €
- imposta di bollo del trimestre: 1,00 € (da inizio anno 2,00 €)
- cedola del BTP pagata nel trimestre: 10/04/2026, 20,00 € lordi, 17,50 € netti — **calcolata**

| Titolo | 31/03/2026 € | 30/06/2026 € | Cambio medio di carico |
|---|---|---|---|
| BTP-V28 | 1.000,00 | 990,00 | 1,00 |
| AAA | 1.000,00 | 1.210,00 | 1,10 |
| BBB | 0,00 | 100,00 | 1,10 |

| Data | Titolo | Movimento | Azioni | Prezzo $ | Controvalore € |
|---|---|---|---|---|---|
| 30/04/2026 | BBB | acquisto | 1 | 110,00 | 100,00 |
| 15/07/2026 | AAA | vendita | 1 | 100,00 | 90,00 |

- **Commissione per ordine eseguito su NYSE e Nasdaq: 11,00 $** — misurata

## 2. ALTRO
| CCC | 1,00 | 2,00 | 3,00 |
"""
_rd523 = NL.leggi_rendiconti(_LIB523)
_r523 = (_rd523 or {"rendiconti": [{}]})["rendiconti"][0]
check("v523 leggi_rendiconti: il periodo, la data di produzione, totale, ratei alle due date, conto corrente, bollo, la "
      "cedola, i valori di ogni titolo e i movimenti, e la commissione misurata — solo dentro il proprio titolo (le "
      "tabelle di §1duodecies e di §2 non entrano)",
      _rd523 is not None and _r523.get("inizio") == "2026-03-31" and _r523.get("fine") == "2026-06-30"
      and _r523.get("prodotto") == "2026-07-15" and _r523.get("totale_fine") == 2300.0
      and _r523.get("ratei") == {"2026-03-31": 10.0, "2026-06-30": 12.0}
      and _r523.get("conto") == {"data": "2026-06-30", "eur": 500.0} and _r523.get("bollo") == 1.0
      and _r523.get("cedole") == [{"data": "2026-04-10", "lordo": 20.0, "netto": 17.5}]
      and set(_r523.get("valori") or {}) == {"BTP-V28", "AAA", "BBB"}
      and (_r523.get("valori") or {}).get("AAA") == {"inizio": 1000.0, "fine": 1210.0, "fx_carico": 1.1}
      and len(_r523.get("movimenti") or []) == 2 and _rd523.get("commissione_usd") == 11.0, str(_rd523))
check("v523 senza la sezione il lettore torna None e la resa dice che il dato MANCA (non un rendimento nullo, v406)",
      NL.leggi_rendiconti("## 1. POSIZIONI\n| X | 1 | 2 | 3 |\n") is None and NL.rendimenti_rendiconti(None) is None
      and "assente" in NL.righe_rendimento(None)[0] and "non un rendimento nullo" in NL.righe_rendimento(None)[0])
# l'aritmetica attesa, scritta qui a mano: T = 91 giorni, l'acquisto del 30/04 resta 61 giorni, la cedola esce il 10/04
#   (81 giorni); il movimento del 15/07 e' FUORI dal periodo e non entra
_v0, _v1 = 2000.0 + 10.0, 2300.0 + 12.0
_F = 100.0 - 17.5
_W = 100.0 * 61 / 91 - 17.5 * 81 / 91
_att523 = (_v1 - _v0 - _F) / (_v0 + _W)
_qqq523 = [{"t": "2026-03-31", "c": 500.0}, {"t": "2026-06-29", "c": 540.0}, {"t": "2026-06-30", "c": 550.0}]
_bce523 = [["2026-03-31", 1.10], ["2026-04-30", 1.10], ["2026-06-30", 1.00]]
_x523 = NL.rendimenti_rendiconti(_rd523, _qqq523, _bce523) or {"rendiconti": [{}]}
_y523 = _x523["rendiconti"][0]
check("v523 Dietz modificato: (V1 − V0 − F) / (V0 + Σ f·(T − t)/T), coi ratei del BTP nel valore, l'acquisto che entra, "
      "la cedola netta che esce, e il movimento fuori dal periodo lasciato fuori e nominato",
      abs((_y523.get("rendimento") or 0) - _att523) < 1e-12 and _y523.get("giorni") == 91
      and abs((_y523.get("guadagno") or 0) - 219.5) < 1e-9 and _y523.get("n_movimenti") == 1
      and _y523.get("n_cedole") == 1 and [m.get("data") for m in _y523.get("fuori") or []] == ["2026-07-15"], str(_y523))
_ct523 = _y523.get("contributi") or {}
check("v523 il contributo di ogni titolo: fine − inizio − acquisti + vendite, e sul BTP la cedola e la variazione dei ratei; "
      "la somma e' il guadagno (un'identita', v326)",
      abs(_ct523.get("AAA", 0) - 210.0) < 1e-9 and abs(_ct523.get("BBB", 1) - 0.0) < 1e-9
      and abs(_ct523.get("BTP-V28", 0) - (990 - 1000 + 17.5 + 2.0)) < 1e-9
      and abs(sum(_ct523.values()) - (_y523.get("guadagno") or 0)) < 1e-9, str(_ct523))
check("v523 i costi fuori dai controvalori: il bollo e la commissione misurata per ordine, al cambio del movimento (11 $ "
      "a 1,10 = 10 €), tolti dal guadagno sullo stesso capitale medio",
      abs((_y523.get("commissioni") or 0) - 10.0) < 1e-9
      and abs((_y523.get("netto") or 0) - (219.5 - 1.0 - 10.0) / (_v0 + _W)) < 1e-12, str(_y523.get("netto")))
_qq523 = _y523.get("qqq") or {}
check("v523 QQQ in euro sugli stessi giorni: prezzo in dollari diviso il riferimento BCE di ciascun giorno",
      abs((_qq523.get("usd") or 0) - 0.10) < 1e-12 and abs((_qq523.get("eur") or 0) - (550 / 1.0) / (500 / 1.10) + 1) < 1e-12
      and (_y523.get("cambio_verificato") or {}).get("n") == 1
      and abs((_y523.get("cambio_verificato") or {}).get("scarto_max", 1)) < 1e-12, str(_qq523))
_qqw523 = NL.rendimento_rendiconto(_r523, [{"t": "2026-03-31", "c": 500.0}, {"t": "2026-06-26", "c": 530.0}], _bce523)
check("v523 un giorno senza seduta vale l'ultima seduta prima, dichiarata con la sua data; uno storico che non copre i "
      "due giorni non da' un numero",
      (_qqw523.get("qqq") or {}).get("a") == ("2026-06-26", 530.0)
      and "sedute del 31/03/2026 e del 26/06/2026" in "\n".join(NL.righe_rendimento({"rendiconti": [_qqw523], "catena": None}))
      and "errore" in (NL.rendimento_rendiconto(_r523, [{"t": "2026-06-30", "c": 1.0}], _bce523).get("qqq") or {}))
_nq523 = NL.rendimento_rendiconto({**_r523, "totale_fine": 2299.0})
check("v523 una tabella che non somma al totale dichiarato dal rendiconto NON da' un rendimento: lo dice (v396)",
      "rendimento" not in _nq523 and "non quadra" in str(_nq523.get("errore"))
      and "non quadra" in "\n".join(NL.righe_rendimento({"rendiconti": [_nq523], "catena": None})))
_r2523 = {**_r523, "inizio": "2026-06-30", "fine": "2026-09-30", "prodotto": None, "movimenti": [], "cedole": [],
          "ratei": {}, "valori": {"AAA": {"inizio": 1000.0, "fine": 1100.0, "fx_carico": 1.1}}, "totale_fine": 1100.0}
_cat523 = NL.rendimenti_rendiconti({"rendiconti": [_r2523, _r523], "commissione_usd": None})
check("v523 due rendiconti CONTIGUI si concatenano (prodotto dei due), in qualunque ordine siano scritti; senza la "
      "commissione misurata le commissioni non si stimano e la resa lo dice",
      abs(((_cat523 or {}).get("catena") or {}).get("rendimento", 0) - ((1 + _att523) * 1.1 - 1)) < 1e-12
      and ((_cat523 or {}).get("catena") or {}).get("inizio") == "2026-03-31"
      and "commissioni NON stimate" in "\n".join(NL.righe_rendimento(_cat523)))
_rr523 = "\n".join(NL.righe_rendimento(_x523))
check("v523 la resa: il rendimento, il capitale medio, i costi e il netto, QQQ in euro, i contributi, il cambio dei "
      "movimenti verificato, il conto corrente datato, e il ROI dall'inizio del conto ancora NON CALCOLABILE",
      "RENDIMENTO DEL DEPOSITO TITOLI" in _rr523 and f"{NL._sg(_att523 * 100, 2)}%" in _rr523
      and "al netto" in _rr523 and "QQQ in euro sugli stessi giorni" in _rr523 and "AAA +210" in _rr523
      and "cambio BCE del giorno" in _rr523 and "conto corrente al 30/06/2026: 500,00 €" in _rr523
      and "NON CALCOLABILE" in _rr523 and "Dietz modificato" in _rr523, _rr523)

# il libro vero
_lib523 = (Path(__file__).resolve().parent.parent / "memoria" / "LIBRO.md").read_text(encoding="utf-8")
_rv523 = NL.leggi_rendiconti(_lib523) or {"rendiconti": []}
_ve523 = [NL.rendimento_rendiconto(r) for r in _rv523["rendiconti"]]
check("v523 il libro vero: almeno un rendiconto letto, che somma al totale dichiarato (il rendimento esce), coi contributi "
      "che sommano al guadagno, e ogni movimento valorizzato a un cambio fra 1 e 1,3 dollari per euro",
      len(_ve523) >= 1 and all("rendimento" in v for v in _ve523)
      and all(abs(sum(v["contributi"].values()) - v["guadagno"]) < 0.01 for v in _ve523)
      and all(1.0 < m["azioni"] * m["prezzo"] / m["eur"] < 1.3 for r in _rv523["rendiconti"] for m in r["movimenti"]),
      str([v.get("errore") for v in _ve523]))
_bk523 = NL.leggi_conto_broker(_lib523) or {"chiuse": []}
_lordi523 = {"ORCL": 145.55, "SMCI": 32.81}     # i prezzi di vendita dichiarati dal CEO (LIBRO.md §1)
check("v523 la commissione per ordine di §1terdecies e' quella che lo storico del broker implica: azioni × (prezzo "
      "dichiarato − prezzo netto) sulle vendite registrate — un numero misurato, riletto, non scritto a mano due volte",
      _rv523.get("commissione_usd") is not None and len([c for c in _bk523["chiuse"] if c["tk"] in _lordi523]) >= 2
      and all(abs(c["azioni"] * (_lordi523[c["tk"]] - c["prezzo_netto"]) - _rv523["commissione_usd"]) < 0.01
              for c in _bk523["chiuse"] if c["tk"] in _lordi523), str(_rv523.get("commissione_usd")))
_sez523 = _lib523.split("## 1terdecies.")[1].split("\n## ")[0] if "## 1terdecies." in _lib523 else ""
check("v523 il rendiconto nel libro NON porta identificativi personali (il repository e' pubblico): nessun numero di "
      "conto o di deposito, IBAN, codice fiscale o CAP con citta', nessuna delle etichette che li accompagnano — sonde di "
      "FORMA, non i dati veri, su tutto il libro",
      bool(_sez523) and not re.search(r"\b\d[A-Z]\d{8,}\b", _lib523)
      and not re.search(r"\bIT\d{2}[A-Z]\d{10}[0-9A-Z]{12}\b", _lib523)
      and not re.search(r"\b[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z]\b", _lib523)
      and not re.search(r"\b\d{5}\s+[A-Z]{3,}\s+[A-Z]{2}\b", _lib523)
      and not any(e in _lib523.upper() for e in ("INTESTATARIO", "CONTO COLLEGATO", "NUMERO DEPOSITO",
                                                    "NUMERO CONTO", "DOSSIER TITOLI DI")))
_src_nl523 = Path(NL.__file__).read_text(encoding="utf-8")
check("v523 il collegamento: calcola legge i rendiconti con le barre di QQQ del periodo e la BCE del giro, e la sintesi "
      "stampa il blocco subito dopo il ROI del conto",
      'out["rendiconti"] = rendimenti_rendiconti(leggi_rendiconti(), B.get("QQQ"),' in _src_nl523
      and '((giro["scelta"] or {}).get("eurusd") or {}).get("anno"))' in _src_nl523
      and _src_nl523.find('L.extend(righe_rendimento(o["rendiconti"]))') > _src_nl523.find('L.extend(righe_roi(o["conto"]))') > 0)

# ══ v524 — LA SINTESI OPERATIVA: il regime in sei luci, la mappa tesi × prezzo, il registro delle analisi ════════════
import sintesi as SI524
import itertools as _it524
import json as _j524
import tempfile as _tf524
from datetime import datetime as _dt524, timezone as _tz524, timedelta as _td524, date as _d524
import analisi as _AN524
import comuni as _CO524
os.environ.pop("TRADING_GIRO", None)

# la mappa e' la TENUTA disegnata: su OGNI combinazione delle prove, rotto × forte ⇔ CONFLITTO
_err524 = []
_vers524 = ("contro", "neutro", "favore")
for _t in ("contro", "neutro", "favore", None):
    for _cr in _it524.product(_vers524, repeat=len(NL.CRESCITA)):
        for _b in _vers524:
            _pr = {"tendenza": {"verso": _t}, **{k: {"verso": v} for k, v in zip(NL.CRESCITA, _cr)}, "bilancio": {"verso": _b}}
            _c = SI524.casella({"prove": _pr})
            if _t is not None:
                _es = NL.regola_esito({k: p["verso"] for k, p in _pr.items()})
                if (_c == ("rotto", "forte")) != (_es == NL.CONFLITTO):
                    _err524.append((_t, _cr, _b, _c, _es))
                if _c[0] == "rotto" and _c[1] == "senza" and _es == NL.CONFLITTO:
                    _err524.append(("senza-conflitto", _t, _cr))
            elif _c[0] != "nm":
                _err524.append(("nm", _cr, _c))
check("v524 la MAPPA e' la tenuta disegnata: su tutte le combinazioni delle prove, prezzo rotto × tesi forte ⇔ CONFLITTO "
      "della regola_esito, e una tendenza senza verso cade nella colonna NON MISURABILE — " + str(_err524[:3]), not _err524)

# le sei luci, coi bordi delle convenzioni
_fs524 = lambda cr, bt, m5: {"rapporti": [{"crescita": {"valore": cr, "trimestre": "Q3", "tipo": "blended"},
                                           "battono": {"valore": bt, "media5": m5}}]}
_sp524 = {"stato": "spento", "righe": []}
check("v524 luce CRESCITA: da +10% con le attese battute quanto la media a 5 anni e le revisioni spente e' 🟢, a +9,9% 🟡, "
      "con le revisioni accese o gli utili in calo 🔴, senza dati ⚪ — e dice ogni volta che gli investimenti delle grandi "
      "piattaforme cloud non sono calcolati",
      SI524.luce_crescita(_fs524(10.0, 78, 78), _sp524)["colore"] == "🟢"
      and SI524.luce_crescita(_fs524(9.9, 78, 78), _sp524)["colore"] == "🟡"
      and SI524.luce_crescita(_fs524(30.0, 77, 78), _sp524)["colore"] == "🟡"
      and SI524.luce_crescita(_fs524(30.0, 82, 78), {"stato": "acceso", "righe": []})["colore"] == "🔴"
      and SI524.luce_crescita(_fs524(-0.1, 82, 78), _sp524)["colore"] == "🔴"
      and SI524.luce_crescita(None, None)["colore"] == "⚪"
      and "NON calcolati" in " ".join(SI524.luce_crescita(_fs524(10.0, 78, 78), _sp524)["dati"]))
_fw524 = lambda p: {"meetings": [{"date": "2026-12-09", "prezzata_dal_contratto": True, "hike_prob": p, "hold_prob": 100 - p}]}
_ft524 = lambda v, st="spento": {"stato": st, "t10": {"valore": v, "data": "2026-10-29"}}
check("v524 luce TASSI: oltre la soglia del semaforo 🔴, entro 0,3 punti 🟠, un rialzo prezzato da 50% 🟡, il resto 🟢 — la "
      "soglia e' quella del SEMAFORO (NL.SOGLIA_T10), non una seconda",
      SI524.luce_tassi(_ft524(5.5, "acceso"), {}, _fw524(0))["colore"] == "🔴"
      and SI524.luce_tassi(_ft524(NL.SOGLIA_T10 - 0.3), {}, _fw524(0))["colore"] == "🟠"
      and SI524.luce_tassi(_ft524(NL.SOGLIA_T10 - 0.31), {}, _fw524(50))["colore"] == "🟡"
      and SI524.luce_tassi(_ft524(NL.SOGLIA_T10 - 0.31), {}, _fw524(49))["colore"] == "🟢"
      and SI524.luce_tassi(_ft524(None), {}, None)["colore"] == "⚪")
_vecchia524 = NL.SOGLIA_T10
try:
    NL.SOGLIA_T10 = 4.9
    _sposta524 = SI524.luce_tassi(_ft524(4.7), {}, _fw524(0))["colore"]
finally:
    NL.SOGLIA_T10 = _vecchia524
check("v524 la luce dei tassi LEGGE la soglia del semaforo: spostandola, la stessa lettura cambia colore",
      _sposta524 == "🟠" and SI524.luce_tassi(_ft524(4.7), {}, _fw524(0))["colore"] == "🟢")
check("v524 luce CREDITO = la famiglia del semaforo: il gradino del rosso 🔴, accesa 🟠, spenta 🟢, non misurabile ⚪",
      SI524.luce_credito({"stato": "acceso", "rosso": True}, {})["colore"] == "🔴"
      and SI524.luce_credito({"stato": "acceso", "ccc_acceso": True}, {})["colore"] == "🟠"
      and SI524.luce_credito({"stato": "spento"}, {})["colore"] == "🟢"
      and SI524.luce_credito({"stato": "non misurabile"}, {})["colore"] == "⚪")
_ri524 = lambda ter, rk, fg: SI524.luce_rischio({"termine": {"rapporto": ter}, "vol": {"VIX": {"valore": 20, "rango": rk}},
                                                 "fear_greed": {"punteggio": fg}}, {}, None)
check("v524 luce RISCHIO PERCEPITO: curva del VIX invertita 🔴, VIX dall'80° o Fear & Greed fino a 25 🟠, VIX dal 60° o "
      "Fear & Greed fino a 45 🟡, il resto 🟢 — e si dichiara un TERMOMETRO",
      _ri524(1.0, 10, 90)["colore"] == "🔴" and _ri524(0.9, 80, 90)["colore"] == "🟠" and _ri524(0.9, 10, 25)["colore"] == "🟠"
      and _ri524(0.9, 60, 90)["colore"] == "🟡" and _ri524(0.9, 10, 45)["colore"] == "🟡"
      and _ri524(0.9, 59, 46)["colore"] == "🟢" and _ri524(None, None, None)["colore"] == "⚪"
      and "termometro" in " ".join(_ri524(0.9, 59, 46)["dati"]))
_fl524 = lambda smh, spy: SI524.luce_flussi({"SMH": smh, "SPY": spy, "RSP": 0.0}, None)["colore"]
check("v524 luce FLUSSI: SMH meno SPY a 21 sedute da -10 punti 🔴, da -5 🟠, da +5 🟢, in mezzo 🟡, senza SMH ⚪",
      _fl524(-0.10, 0.0) == "🔴" and _fl524(-0.0999, 0.0) == "🟠" and _fl524(-0.05, 0.0) == "🟠"
      and _fl524(-0.0499, 0.0) == "🟡" and _fl524(0.05, 0.0) == "🟢" and _fl524(None, 0.0) == "⚪")
_va524 = lambda v, rk: SI524.luce_valutazione({"factset": {"rapporti": [{"pe": {"valore": v, "media10": 20.0}}]},
                                               "multpl": {"cape": {"valore": 30, "rango20": rk}}})["colore"]
check("v524 luce VALUTAZIONE: il prospettico oltre il 20% sopra la media a 10 anni 🔴, oltre il 10% 🟠, sotto la media col "
      "CAPE sotto l'80° percentile 🟢, sotto la media col CAPE alto 🟡",
      _va524(24.0, 50) == "🔴" and _va524(22.0, 50) == "🟠" and _va524(21.9, 50) == "🟡" and _va524(19.9, 79) == "🟢"
      and _va524(19.9, 80) == "🟡" and _va524(None, 50) == "⚪")

# le soglie: una volta in LIBRO.md, una nel codice — il gate le confronta (v474)
_sez524 = (Path(__file__).resolve().parent.parent / "memoria" / "LIBRO.md").read_text(encoding="utf-8")
_sez524 = _sez524[_sez524.find("## 1quattuordecies"):_sez524.find("## 2. LIVELLO C")]
_lette524 = {m.group(1): float(m.group(2).replace(",", ".")) for m in re.finditer(r"- `([A-Z_]+)` = ([0-9]+(?:,[0-9]+)?)", _sez524)}
_diverse524 = {k: (v, getattr(SI524, k, None)) for k, v in _lette524.items() if getattr(SI524, k, None) != v}
check("v524 le soglie delle luci stanno in LIBRO.md §1quattuordecies e il codice usa le stesse (rilette, non copiate a "
      f"occhio) — lette {len(_lette524)}, diverse {_diverse524}",
      len(_lette524) >= 15 and not _diverse524)

# la lettura del giro: un file mancante, vecchio o rotto si dichiara
with _tf524.TemporaryDirectory() as _d:
    _ora = _dt524.now(_tz524.utc)
    _m0 = SI524.leggi_giro("libro", _d, _ora)
    Path(_d, "libro.json").write_text('{"a": 1}', encoding="utf-8")
    _m1 = SI524.leggi_giro("libro", _d, _ora)
    os.utime(Path(_d, "libro.json"), (_ora.timestamp() - 31 * 60, _ora.timestamp() - 31 * 60))
    _m2 = SI524.leggi_giro("libro", _d, _ora)
    Path(_d, "indici.json").write_text("{rotto", encoding="utf-8")
    _m3 = SI524.leggi_giro("indici", _d, _ora)
check("v524 leggi_giro: il file del giro si usa; assente, di oltre 30 minuti o illeggibile si DICHIARA, mai usato in "
      "silenzio",
      _m1 == ({"a": 1}, None) and _m0[0] is None and "non scritto" in _m0[1] and _m2[0] is None and "altro giro" in _m2[1]
      and _m3[0] is None and "illeggibile" in _m3[1])

# il registro: solo da un giro completo, mai dalle suite
with _tf524.TemporaryDirectory() as _d:
    _p = Path(_d) / "reg.jsonl"
    _r_ok = SI524.registra({"x": 1}, [], _p, env={})
    _r_m = SI524.registra({"x": 2}, ["libro.json non scritto"], _p, env={})
    _r_s = SI524.registra({"x": 3}, [], _p, env={"TRADING_FONTI_TITOLI": "spenta"})
    _righe = _p.read_text(encoding="utf-8").splitlines()
check("v524 il registro delle analisi si scrive solo da un giro completo e mai dalle suite: con un file mancante le luci ⚪ "
      "farebbero leggere al confronto dopo un cambiamento mai avvenuto",
      _r_ok == (True, None) and not _r_m[0] and "manca" in _r_m[1] and not _r_s[0] and _righe == ['{"x": 1}'])

_reg524 = [{"seduta": "2026-10-29", "quando": "2026-10-29T20:00+00:00", "luci": {}},
           {"seduta": "2026-10-30", "quando": "2026-10-30T20:00+00:00", "luci": {}},
           {"seduta": "2026-10-30", "quando": "2026-10-31T09:00+00:00", "luci": {}}]
check("v524 il confronto e' con l'ultima analisi di una SEDUTA diversa; se non c'e', con l'ultima; senza registro, nessuno",
      SI524.base_confronto(_reg524, "2026-10-30")["seduta"] == "2026-10-29"
      and SI524.base_confronto(_reg524[1:], "2026-10-30")["quando"] == "2026-10-31T09:00+00:00"
      and SI524.base_confronto(_reg524, "2026-11-02")["quando"] == "2026-10-31T09:00+00:00"
      and SI524.base_confronto([], "2026-10-30") is None)
_b524 = {"semaforo": "giallo", "luci": {"credito": "🟡", "flussi": "🔴"}, "caselle": {"AAA": "sano/forte", "BBB": "sano/forte",
         "CCC": "rotto/forte"}, "esiti": {"AAA": "EVIDENZA NON CONTRARIA", "BBB": "IN OSSERVAZIONE", "CCC": NL.CONFLITTO}}
_f524 = {"semaforo": "arancione", "luci": {"credito": "🟠", "flussi": "🟠"}, "caselle": {"AAA": "rotto/forte", "BBB": "sano/forte",
         "DDD": "sano/senza"}, "esiti": {"AAA": NL.CONFLITTO, "BBB": "EVIDENZA NON CONTRARIA", "DDD": "IN OSSERVAZIONE"}}
_c524 = " | ".join(SI524.cambiamenti(_b524, _f524))
check("v524 COSA E' CAMBIATO: il semaforo, le luci con la freccia nel verso giusto, i nomi che cambiano casella, quelli che "
      "cambiano solo esito, i nuovi e gli usciti — e senza registro lo dice",
      "semaforo: da giallo a arancione" in _c524 and "CREDITO: ↑ peggiorata da 🟡" in _c524
      and "FLUSSI VERSO IL LIBRO: ↓ migliorata da 🔴" in _c524
      and "AAA: da PREZZO SANO · TESI FORTE a PREZZO ROTTO · TESI FORTE" in _c524
      and "BBB: esito da IN OSSERVAZIONE a EVIDENZA NON CONTRARIA" in _c524 and "DDD: nuovo nella mappa" in _c524
      and "CCC: uscito dalla mappa" in _c524
      and SI524.cambiamenti(_f524, _f524) == ["nessun cambiamento: luci, semaforo, caselle ed esiti invariati"]
      and SI524.cambiamenti(None, _f524)[0].startswith("primo giro del registro"))

# la mappa: il 📅 ai conti entro 14 giorni, al bordo
_ten524 = {"righe": [{"tk": t, "peso": w, "esito": "IN OSSERVAZIONE", "prove": {"tendenza": {"verso": "neutro"},
                                                                               "ricavi": {"verso": "favore"}}}
                     for t, w in (("AAA", 0.2), ("BBB", 0.5))]}
_mp524 = SI524.mappa(_ten524, [{"tk": "AAA", "giorni": 14}, {"tk": "BBB", "giorni": 15}], {"BBB": ["x"]})
_sf524 = _mp524[("sano", "forte")]
check("v524 la mappa: i nomi nella casella per peso, il 📅 ai conti entro 14 giorni (bordo compreso, 15 no), gli allarmi "
      "accanto al nome",
      [x["tk"] for x in _sf524] == ["BBB", "AAA"] and _sf524[1]["conti"] == 14 and _sf524[0]["conti"] is None
      and _sf524[0]["allarmi"] == ["x"] and _sf524[1]["allarmi"] == [])

# gli allarmi: le funzioni delle schede, con le soglie delle schede
import schede_progetto as _SP524
_al524 = SI524.allarmi({"AAA": {"short_interest": {"stato": "misurato", "pct_flottante": 20.0}},
                        "BBB": {"short_interest": {"stato": "misurato", "pct_flottante": 19.9}},
                        "CCC": {"azioni": {"serie": [], "var_anno": {"pct": 10.0}}},
                        "DDD": {"azioni": {"serie": [], "var_anno": {"pct": 9.9}}}}, ["AAA", "BBB", "CCC", "DDD"])
check("v524 allarmi: le posizioni corte dalla banda «molto alta» delle schede (20%) e la diluizione dalla loro soglia (10% "
      "in un anno), coi bordi — le stesse costanti, non due",
      "AAA" in _al524 and "BBB" not in _al524 and "CCC" in _al524 and "DDD" not in _al524
      and SI524.SHORT_MOLTO_ALTA == _SP524.SI_BANDE[-1][0] and SI524.DILUIZIONE_FORTE == _SP524.AZ_DILUIZIONE_FORTE)

# l'agenda e i livelli
_lib524 = {"attesa": {"scadenze": [{"tk": "AAA", "data": "2026-11-10", "giorni": 10},
                                   {"tk": "BBB", "data": "2026-12-01", "giorni": 31}]},
           "tenuta": {"righe": [{"tk": "AAA", "esito": NL.CONFLITTO, "scadenza": {"data": "2026-11-10", "giorni": 10}, "esame": None,
                                 "prove": {"tendenza": {"d200_atr": -1.0, "sma200": 50.0}},
                                 "pavimenti": {"minimi": [{"alto": 40.0, "pct": -3.0, "atr": -1.01, "tocchi": [1, 2]}]}},
                                {"tk": "BBB", "esito": "IN OSSERVAZIONE", "scadenza": {"data": "2026-12-01", "giorni": 31},
                                 "prove": {"tendenza": {"d200_atr": 1.2}}, "pavimenti": {"minimi": [{"alto": 9.0, "pct": -1.0,
                                                                                                   "atr": -0.5, "tocchi": [1]}]}},
                                # un nome NON in conflitto coi conti vicini: il suo esame non va in agenda
                                {"tk": "CCC", "esito": "IN OSSERVAZIONE", "scadenza": {"data": "2026-11-12", "giorni": 12},
                                 "esame": None, "prove": {}, "pavimenti": {}}]},
           "semaforo": {"famiglie": {"prezzo": {"d200_atr": 0.15, "sma200": 519.5}}}}
_ag524 = SI524.agenda(_lib524, _fw524(70), {"mensile": {"data": "2026-11-20", "trimestrale": False}}, _d524(2026, 10, 31))
_agt524 = [t for _, t in _ag524]
check("v524 agenda: i conti nei 21 giorni (oltre no), l'esame del CONFLITTO sette giorni prima dei conti (solo per i "
      "conflitti), la Fed e la scadenza mensile, in ordine di data",
      "conti di AAA" in _agt524 and not any("BBB" in t for t in _agt524)
      and not any("esame del conflitto di CCC" in t for t in _agt524)
      and ("2026-11-03", "esame del conflitto di AAA da mandare al CEO (conti del 10/11)") in _ag524
      and any(t.startswith("riunione della Fed") for t in _agt524) and "scadenza mensile delle opzioni" in _agt524
      and [d for d, _ in _ag524] == sorted(d for d, _ in _ag524))
_lv524 = SI524.livelli(_lib524)
check("v524 livelli: la media a 200 e il pavimento entro 1 ATR (bordo compreso), oltre no; la media a 200 di SMH quando e' "
      "vicina",
      any(x.startswith("SMH: media a 200") for x in _lv524) and "AAA: media a 200 a 50,00 (-1,0 ATR)" in _lv524
      and any(x.startswith("BBB: pavimento 9,00") for x in _lv524) and not any("pavimento 40,00" in x for x in _lv524)
      and not any("BBB: media" in x for x in _lv524))

# gli ingressi: dentro la zona, che diversificano, senza conti entro 14 giorni, per riduzione della volatilita'
_v524 = lambda tk, dv, gr="DIVERSIFICANO", pos="dentro", g=None: {"tk": tk, "px": 10.0, "corr": 0.1, "gruppo": gr, "posizione": pos,
                                                                  "conseguenze": {"dvol": dv}, "stop": 9.0, "perdita_eur": -500.0,
                                                                  "trimestrale": {"giorni": g} if g is not None else None}
_in524 = SI524.ingressi({"piano": {"voci": [_v524("A", -0.5), _v524("B", -1.0, "STESSA SCOMMESSA"), _v524("C", -0.9, g=14),
                                            _v524("D", -0.8, g=15), _v524("E", -0.7, pos="sotto"), _v524("F", -0.2),
                                            _v524("G", -0.1)]}})
check("v524 ingressi: solo DENTRO la zona, fuori la stessa scommessa e chi ha i conti entro 14 giorni (bordo escluso, 15 "
      "entra), in ordine di riduzione della volatilita' del libro, al piu' tre",
      [v["tk"] for v in _in524] == ["D", "A", "F"])

# la resa: le quote senza segno, l'incrocio regime × libro nei due versi, gli ⚪ dichiarati
_lc524 = {k: SI524._luce("🟡", ["d"], "x") for k, _ in SI524.FAMIGLIE}
_libr524 = {"fine": "2026-10-30", "semaforo": {"colore": "arancione", "accesi": ["prezzo"]}, "piano": {"peso_semi_prima": 0.683},
            "rischio": {"vol_ann": 0.485, "beta_libro": {"QQQ": [2.15, 0.81]}, "scommesse_eff": 2.1},
            "credito": {"misurabile": True, "peso_dipendenti": 0.185, "arrivato_al_libro": True, "condizioni": {"a": True}}}
def _resa524(fl, motivi=()):
    lc = dict(_lc524, flussi=SI524._luce(fl, ["d"], "x"))
    return "\n".join(SI524.resa(_libr524, lc, {c: [] for c in SI524.CASELLE}, ["x"], None, [], [], [], [], None,
                                list(motivi), _dt524(2026, 10, 31, 20, 0, tzinfo=_tz524.utc)))
_t524 = _resa524("🔴")
check("v524 resa: le QUOTE senza segno («68,3% dell'azionario», non «+68,3%»), l'incrocio regime × libro CONTRO quando i "
      "flussi sono 🟠/🔴 e il libro e' oltre meta' semiconduttori, A FAVORE con 🟢, nessuno con 🟡, e un file del giro "
      "mancante dichiarato in testa",
      "semiconduttori 68,3% dell'azionario" in _t524 and "+68,3%" not in _t524 and "volatilita' 48,5%" in _t524
      and "il regime va CONTRO la concentrazione" in _t524 and "il regime va CONTRO la concentrazione" in _resa524("🟠")
      and "A FAVORE" in _resa524("🟢")
      and "non spingono in nessuno dei due versi" in _resa524("🟡")
      and "⚠ NON DISPONIBILE: indici.json non scritto" in _resa524("🟡", ["indici.json non scritto in questo giro"]))

# i collegamenti: il comando unico, i quattro strumenti, il formato
_cm524 = {f: _AN524.comandi(f) for f in ("pre-market", "seduta", "after-hours", "chiuso")}
check("v524 il comando unico lancia la sintesi in ogni fase, con --registra, DOPO gli strumenti del giro e prima dello "
      "stato del sistema; il registro delle analisi e' fra le memorie da committare",
      all([c[1] for c in v][-2:] == [["sintesi.py", "--registra"], ["stato_sistema.py", "--giro"]] for v in _cm524.values())
      and "sintesi.py" in _AN524.POI and "sintesi.py" in _AN524.STRUMENTI
      and any(p.name == "registro_analisi.jsonl" for p in _AN524.MEMORIE))
with _tf524.TemporaryDirectory() as _d:
    Path(_d, "vecchio.json").write_text("{}", encoding="utf-8")
    _prima524 = os.environ.get("TRADING_GIRO")
    try:
        _AN524.prepara_giro(_d)
        _env524 = os.environ.get("TRADING_GIRO")
        _vuota524 = not list(Path(_d).glob("*.json"))
        _fd524 = _CO524.file_del_giro("libro")
        _sc524 = _CO524.scrivi_del_giro(_fd524, {"a": 1}) and _j524.loads(Path(_fd524).read_text()) == {"a": 1}
    finally:
        if _prima524 is None:
            os.environ.pop("TRADING_GIRO", None)
        else:
            os.environ["TRADING_GIRO"] = _prima524
check("v524 prepara_giro svuota la cartella (un file di un giro precedente non passa per questo) e la passa agli "
      "strumenti; fuori dal giro nessuno strumento scrive",
      _env524 == _d and _vuota524 and _fd524 == str(Path(_d) / "libro.json") and _sc524
      and _CO524.file_del_giro("libro") is None and _CO524.scrivi_del_giro(None, {}) is False)
# v525 — riagganciato: pinnava l'INSIEME dei quattro file della v524 e la v525 ne ha aggiunti due (brief, concorrenti).
#   L'invariante e' nei due versi: ogni file che la sintesi legge ha uno strumento che lo scrive col suo nome, e ogni
#   strumento che scrive un file del giro e' fra quelli che la sintesi legge (un file scritto e mai letto e' lavoro perso)
_srcs524 = {n: (Path(__file__).resolve().parent / f"{'numeri_libro' if n == 'libro' else n}.py").read_text(encoding="utf-8")
            for n in SI524.STRUMENTI_GIRO}
_scrittori525 = {p.stem: p for p in (Path(__file__).resolve().parent).glob("*.py")
                 if "file_del_giro(" in p.read_text(encoding="utf-8") and p.stem not in ("comuni", "test_analisi_libro")}
check("v524 gli strumenti scrivono il proprio risultato per la sintesi, ciascuno col proprio nome, e nei due versi: "
      + str([n for n, s in _srcs524.items() if f'file_del_giro("{n}")' not in s]) + " · scrittori fuori dalla sintesi "
      + str(sorted(k for k in _scrittori525 if ("libro" if k == "numeri_libro" else k) not in SI524.STRUMENTI_GIRO)),
      all(f'file_del_giro("{n}")' in s for n, s in _srcs524.items())
      and {"libro", "rotazione", "indici", "posizionamento", "brief", "concorrenti"} <= set(SI524.STRUMENTI_GIRO)
      and all(("libro" if k == "numeri_libro" else k) in SI524.STRUMENTI_GIRO for k in _scrittori525))
_cman524 = _solo_codice_py((Path(__file__).resolve().parent / "analisi.py").read_text(encoding="utf-8"))
_cman524 = _cman524[_cman524.find("def main("):]
check("v524 nel giro la cartella si svuota PRIMA degli strumenti, e la sintesi gira dopo il resto e prima dello stato del "
      "sistema (l'ordine di esecuzione, non solo quello dell'elenco)",
      0 <= _cman524.find("prepara_giro()") < _cman524.find("esegui(testa_l)")
      and "+ esegui(poi_l) + esegui(coda_l))" in _cman524)
_cl524 = _AN524.checklist() or ""
check("v524 la checklist mette PRIMA l'ordine della risposta in chat e poi il dettaglio di ogni blocco",
      0 <= _cl524.find("## La risposta in chat") < _cl524.find("## Cosa contiene la risposta"))
with _tf524.TemporaryDirectory() as _d:
    _ff524 = Path(_d) / "F.md"
    _ff524.write_text("# x\n\n## Cosa contiene la risposta\nMARCATORE\n\n## Regole\n- r\n", encoding="utf-8")
    _clf524 = _AN524.checklist(_ff524)
check("v524 senza la sezione «La risposta in chat» la checklist lo DICHIARA e stampa comunque il dettaglio",
      "⚠ '## La risposta in chat' non trovata" in _clf524 and "MARCATORE" in _clf524)

# ═══ v525 — IL QUADRO MACRO INTERO, NOTIZIE E FORUM, IL CRUSCOTTO DI OGNI POSIZIONE ════════════════════════════════
# Il CEO, 01/11/2026: «Ci sono tantissime variabili di cui non si tiene conto macro, news (forum) e tecniche». Gli stati
# si COSTRUISCONO (v425, v429): domani i dati potrebbero non contenere un'impennata, un'asta, un dato che manca.
import posizionamento as PO525
import brief as BR525
import concorrenti as CC525
import comuni as CO525
_oggi525 = _d524(2026, 11, 1)
_ad525 = _dt524(2026, 11, 1, 8, 0, tzinfo=_tz524.utc)

# ── gli export: le stesse misure che gli strumenti rendono, nei tre esiti
_rie525 = {"AAA": {"spot": 100.0, "iv30": 50.0, "pc_vol": 0.8, "pc_oi": 1.1,
                   "prima_scadenza": {"data": "2026-11-06", "pct": 5.0, "strike": 100},
                   "mensile": {"data": "2026-11-20", "max_pain": 110.0, "movimento": {"data": "2026-11-20", "pct": 9.0, "strike": 100}},
                   "conti": {"data": "2026-11-10"}, "movimento_conti": {"data": "2026-11-13", "pct": 12.0, "strike": 100},
                   "distacco_conti": 3}}
_righe_w525 = [{"rank": 1, "ticker": "ZZZ", "mentions": 90, "mentions_24h_ago": 80, "upvotes": 5},
               {"rank": 2, "ticker": "AAA", "mentions": 60, "mentions_24h_ago": 10, "upvotes": 9}]
_ps525 = PO525.per_la_sintesi(_rie525, {"AAA": {"spot": 100.0, "netta": -5e6, "flip": 105.0, "call_wall": 120, "put_wall": 90}},
                             {"AAA": {"data": "2026-10-30", "dpi": 45.0, "rango": 70, "media": 40.0, "rango_media": 60, "n": 252}},
                             {"righe": _righe_w525}, None, ["AAA", "BBB"], ["CCC"], None, "rete", {"BBB": "HTTP 403"})
_pn525 = PO525.per_la_sintesi({}, {}, {}, None, "timeout", ["AAA"], [], None, None, {})
check("v525 posizionamento passa alla sintesi le misure per titolo che rende: opzioni (prima scadenza, mensile col max pain, "
      "fino ai conti), gamma, dark pool e forum (con l'impennata della sua regola); una catena NON letta porta il motivo, il "
      "forum non letto l'errore, il bitcoin che manca il perche' — tre esiti, mai un buco muto (v389)",
      _ps525["titoli"]["AAA"]["opzioni"]["conti"]["pct"] == 12.0 and _ps525["titoli"]["AAA"]["opzioni"]["mensile"]["max_pain"] == 110.0
      and _ps525["titoli"]["AAA"]["gamma"]["flip"] == 105.0 and _ps525["titoli"]["AAA"]["dark_pool"]["rango_media"] == 60
      and _ps525["titoli"]["AAA"]["wsb"]["impennata"] is True and _ps525["titoli"]["AAA"]["wsb"]["impennata"] == PO525.impennata(
          PO525.wsb_nome(_righe_w525, "AAA"))
      and _ps525["titoli"]["BBB"]["opzioni"]["motivo"] == "HTTP 403" and _ps525["titoli"]["CCC"]["wsb"] is None
      and _ps525["wsb_primi"][0]["ticker"] == "ZZZ" and _ps525["wsb_menzioni"] == 150 and _ps525["bitcoin_errore"] == "rete"
      and _pn525["wsb_letto"] is False and _pn525["wsb_errore"] == "timeout" and "wsb" not in _pn525["titoli"]["AAA"])
_nw525 = {"macro": [{"titolo": f"M{i}", "fonte": "Bloomberg", "quando": _ad525 - _td524(hours=i)} for i in range(20)],
          "per_titolo": [{"titolo": "T&amp;amp;quot;x", "fonte": "Nasdaq[AAA]", "quando": _ad525, "tks": ["AAA"], "in_feed": 1}],
          "titoli_non_letti": ["BBB(429)"], "titoli_muti": ["CCC"], "macro_non_lette": [], "macro_mute": ["CNBC Economia"]}
_bs525 = BR525.per_la_sintesi(_nw525, {"finestra": 7}, {"attesi": []}, _ad525, 16.0)
check("v525 il brief passa alla sintesi le notizie con le date in ISO, le voci oltre il tetto CONTATE (v393), il titolo "
      "decodificato dalla funzione comune (v510), le sorti delle fonti, aste e trimestrali",
      len(_bs525["macro"]) == BR525.NOTIZIE_MACRO_GIRO and _bs525["macro_totale"] == 20
      and _bs525["macro"][0]["quando"] == _ad525.isoformat() and _bs525["per_titolo"][0]["titolo"] == 'T"x'
      and _bs525["titoli_non_letti"] == ["BBB(429)"] and _bs525["macro_mute"] == ["CNBC Economia"]
      and _bs525["aste"] == {"finestra": 7} and _json.loads(_json.dumps(_bs525)) == _bs525)
_nl525 = CO525.notizie_del_giro({"AAA": {"stato": "ok", "lette": 15, "voci": [{"titolo": "a&amp;quot;b", "quando": _ad525}] * 20},
                                 "BBB": {"stato": "429", "voci": []}, "CCC": {"stato": "ok", "lette": 0, "voci": [], "vuoto": True}})
check("v525 le notizie per titolo nel file del giro: le date in ISO, al piu' NOTIZIE_GIRO voci con il TOTALE contato, e i "
      "tre esiti distinti — letto con voci · letto e vuoto · NON letto (v389)",
      len(_nl525["AAA"]["voci"]) == CO525.NOTIZIE_GIRO and _nl525["AAA"]["totale"] == 20
      and _nl525["AAA"]["voci"][0]["quando"] == _ad525.isoformat() and _nl525["AAA"]["voci"][0]["titolo"] == 'a"b'
      and _nl525["BBB"]["stato"] == "429" and _nl525["CCC"]["vuoto"] is True and _json.loads(_json.dumps(_nl525)) == _nl525)
_reg525 = {"AAA": {"nome": "Alfa", "mercati": [{"mercato": "acceleratori", "tipo": "misura", "fonte": "F", "pubblicato": "2026-03-01",
                                               "quote": [{"nome": "Zeta", "ticker": "ZZZ", "quota_pct": 60.0},
                                                         {"nome": "Alfa", "ticker": "AAA", "quota_pct": 30.0}]}],
                   "concorrenti_quotati": ["ZZZ"]}}
_cs525 = CC525.per_la_sintesi({"oggi": "2026-11-01", "in_esame": ["AAA"], "nomi": _reg525, "dati": {}})
check("v525 i concorrenti passano alla sintesi il mercato con la quota del nome e quella del primo, la data e l'eta' (oltre "
      "il limite la quota si dichiara da riverificare) e i posti di salute dello strumento (v161)",
      _cs525["AAA"]["mercati"][0]["quota"] == CC525._quota({"quota_pct": 30.0})
      and _cs525["AAA"]["mercati"][0]["primo"]["nome"] == "Zeta" and _cs525["AAA"]["mercati"][0]["primo"]["e_lui"] is False
      and _cs525["AAA"]["mercati"][0]["da_riverificare"] is True and _cs525["AAA"]["gruppo"] == 2
      and _cs525["AAA"]["posti"] == CC525.posti("AAA", ["AAA", "ZZZ"], {}))

# ── il quadro macro: cio' che le luci non portano, senza proiezioni e senza ripetere le luci
_mac525 = {"fedwatch": {"target_range": "3.75–4.00%", "meetings": [
               {"date": "2026-12-09", "prezzata_dal_contratto": True, "mosse_cumulate": 0.7, "hike_prob": 70, "hold_prob": 30},
               {"date": "2027-01-27", "prezzata_dal_contratto": True, "mosse_cumulate": 0.96},
               {"date": "2027-03-17", "prezzata_dal_contratto": False}]},
           "proiezioni_fomc": {"stato": "letto", "riunione": "2026-09-16", "anni": ["2026", "2027", "2028"],
                               "mediana": [4.1, 4.1, 3.9], "precedente": {"mediana": [3.8, 3.6, None]}},
           "calendario_uscite": {"per_chiave": {"cpi": {"prossime": ["2026-10-14", "2026-11-10"]}, "nfp": {"prossime": []}}},
           "bce": {"tasso_rifinanziamento": 2.65, "data": "2026-10-31"},
           "carry": {"boj_rate": None, "boj_rate_date": "2023-12-01", "boj_meetings": ["2026-10-30", "2026-12-18"]},
           "witching": {"next": "2026-12-18"}, "indicators": [{"key": "gdp", "value": "3.4%", "date": "2026-07-01"}]}
_sc525 = {"cpi": {"valore": 3.7, "data": "2026-09-01"}, "nfp": {"valore": 29, "data": "2026-09-01"}}
_q525 = "\n".join(SI524.quadro_macro(_mac525, _sc525, {"cambio": {}}, {}, {}, {"aste": None}, {}, [], _oggi525))
check("v525 quadro macro: la prima riunione NON si ripete (e' nella luce dei tassi, v415) e la catena si ferma alla "
      "prima riunione non prezzata; il dot plot con la proiezione precedente; Polymarket vuoto DICHIARATO; la prossima "
      "uscita e' quella DICHIARATA dal calendario, e senza calendario «dato non disponibile» (v396); il PIL col trimestre; "
      "la decisione della BoJ gia' passata non e' «la prossima», e un dato vecchio porta l'anno; aste non lette dichiarate",
      "09/12" not in _q525.split("dot plot")[0] and "27/01 +0,96" in _q525 and "17/03 non prezzata" in _q525
      and "2026 4,1% (prima 3,8)" in _q525 and "2028 3,9%" in _q525 and "(prima" not in _q525.split("2028")[1][:12]
      and "nessun mercato macro in questo run" in _q525
      and "inflazione CPI 3,7% (settembre 2026) → 10/11" in _q525 and "14/10" not in _q525
      and "posti di lavoro +29 mila (settembre 2026) → prossima uscita: dato non disponibile" in _q525
      and "PIL 3,4% (3° trimestre 2026)" in _q525 and "prossima decisione 18/12" in _q525
      and "01/12/2023" in _q525 and "ASTE DEL TESORO: non lette" in _q525)

# ── notizie e forum: la cronaca dalla regola dei feed (v451), il forum non letto dichiarato, i feed vuoti nominati
_nwl525 = {t: {"stato": "ok", "voci": [{"titolo": "Mercato giu'", "quando": "2026-10-31T20:00:00+00:00"},
                                         {"titolo": f"solo {t}", "quando": "2026-10-31T19:00:00+00:00"}]} for t in ("AAA", "BBB", "CCC")}
_nwl525["DDD"] = {"stato": "ok", "voci": [{"titolo": "Mercato giu'", "quando": "2026-10-31T20:00:00+00:00"}]}
for _t525 in ("AAA", "BBB"):     # una voce in DUE soli feed: sotto la soglia della cronaca, resta coi nomi (v500)
    _nwl525[_t525]["voci"].append({"titolo": "Due feed", "quando": "2026-10-31T18:00:00+00:00"})
_nwl525["EEE"] = {"stato": "ok", "voci": [], "vuoto": True}
_nwl525["FFF"] = {"stato": "429", "voci": []}
_crn525 = SI524.cronaca(_nwl525)
_nf525 = "\n".join(SI524.notizie_forum({"macro": [], "macro_totale": 0, "finestra_h": 16, "macro_mute": []},
                                       {"wsb_letto": False, "wsb_errore": "timeout"}, {"notizie": _nwl525}))
check("v525 notizie e forum: la voce nel feed di almeno SOGLIA_CRONACA posizioni e' cronaca (la regola del blocco delle "
      "notizie, v161) e quella di un nome solo no; i feed NON letti e quelli vuoti si nominano; il forum non letto e' "
      "«il dato che manca, non un forum muto» (v389)",
      [x["titolo"] for x in _crn525] == ["Mercato giu'"] and _crn525[0]["n"] == 4
      and "CRONACA DI MERCATO" in _nf525 and "NON letti FFF" in _nf525 and "vuoti o fermi EEE" in _nf525
      and "WALLSTREETBETS: NON letto (timeout)" in _nf525 and "nessuna voce macro nella finestra" in _nf525)

# ── il cruscotto: OGNI posizione con le SEI famiglie, dal peso piu' alto, la cronaca fuori, i segnali dalle loro regole
_ten525 = {"righe": [
    {"tk": "AAA", "peso": 0.10, "esito": "IN OSSERVAZIONE", "prove": {"tendenza": {"sma200": 90.0, "d200_atr": 1.2},
     "stime": {"ora": 2.0, "prima": 1.5}, "revisioni": {"su": 3, "giu": 1}}, "consenso": {"mediana": 25.0},
     "struttura": {"stato": "LATERALE", "rottura": "ribasso", "doppi": [], "divergenze": []},
     "oscillatori": {"seduta": "2026-10-30", "rsi": 25, "stocastico": 10, "williams": -90, "cci": -150},
     "volumi": {"vol_pct_seduta": 95.0, "vol_pct_20": 50.0}, "pavimenti": {"minimi": [{"alto": 95.0, "pct": -5.0, "atr": -0.5}]},
     "vwap": {"vwap": 101.0, "dist_pct": -1.0, "comunicato": "2026-08-01"}, "cinque_anni": {"posizione": 40.0, "dmax_pct": -30.0}},
    {"tk": "BBB", "peso": 0.30, "esito": "EVIDENZA NON CONTRARIA", "prove": {}}]}
_lib525 = {"tenuta": _ten525, "attesa": {"scadenze": [{"tk": "AAA", "data": "2026-11-02", "giorni": 1}]},
           "notizie": {"AAA": _nwl525["AAA"], "BBB": _nwl525["BBB"], "CCC": _nwl525["CCC"]}}
_rwl525 = {"AAA": {"ticker": "AAA", "short_interest": {"stato": "misurato", "pct_flottante": 21.0},
                   "cds": {"stato": "assente"}, "rendimento": {"roic": -0.001, "roe": 0.25, "al": "2026-06-30"},
                   "azioni": {"serie": [1], "var_anno": {"pct": 12.0}}}}
_cr525 = SI524.cruscotto(_lib525, {"titoli": {"AAA": {"wsb": {"rango": 5, "menzioni": 1, "prima": None, "impennata": True}}}},
                         {}, _rwl525, None, {}, _ad525)
_tcr525 = "\n".join(_cr525)
_fam525 = ("tecnica: ", "opzioni: ", "flussi e forum: ", "credito: ", "fondamentali: ", "notizie: ")
check("v525 cruscotto: OGNI posizione ha le sei famiglie (una riga ciascuna, anche quando il dato manca: dichiarato), in "
      "ordine di peso; i conti di DOMANI non sono «fra 1 giorni» (v458); il ROIC che arrotonda a zero non porta il segno "
      "(v496); «1 menzione» al singolare",
      # v526 — riagganciato: pinnava SETTE righe per nome, e la v526 ha aggiunto la riga ▶ (una per nome): l'invariante
      # e' che ogni nome abbia la testa, la riga ▶ e le sei famiglie, in ordine di peso
      len(_cr525) == 2 * (2 + len(_fam525)) and _cr525[0].startswith("  BBB") and _cr525[8].startswith("  AAA")
      and sum(1 for r in _cr525 if r.strip().startswith("▶ oggi: ")) == 2
      and all(sum(1 for r in _cr525 if r.strip().startswith(f)) == 2 for f in _fam525)
      and "conti 02/11, DOMANI" in _tcr525 and "fra 1 giorni" not in _tcr525 and "ROIC 0%" in _tcr525 and "-0%" not in _tcr525
      and "con 1 menzione " in _tcr525 and "dato non disponibile" in _cr525[5] + _cr525[6])
check("v525 cruscotto: ⚠ dove scatta una convenzione GIA' dichiarata — la rottura della struttura, i volumi dal 90° "
      "percentile, la short dalla soglia alta delle schede, l'impennata della regola del forum, la diluizione forte delle "
      "schede — e lo stato degli oscillatori e' dei quattro, non dell'RSI",
      "⚠ ROTTA AL RIBASSO" in _tcr525 and "volumi 95/100 (media 20 sedute 50/100) ⚠" in _tcr525
      and "21,0% del flottante (molto alta) ⚠" in _tcr525 and "⚠ IMPENNATA" in _tcr525 and "azioni +12,0% in un anno ⚠" in _tcr525
      and "oscillatori ipervenduto (4 su 4 oltre la soglia; RSI 25)" in _tcr525)
check("v525 cruscotto: la cronaca di mercato (nel feed di almeno SOGLIA_CRONACA posizioni) NON si ripete sotto ogni nome, "
      "le voci del nome restano, e un nome con solo cronaca lo dice",
      "solo AAA" in _tcr525 and "solo BBB" in _tcr525 and "Mercato giu'" not in _tcr525)
_s525 = (Path(__file__).resolve().parent / "sintesi.py").read_text(encoding="utf-8")
import credito as _CRx525
_seg_prima525 = _CRx525.segnali
try:
    _CRx525.segnali = lambda r, x=None, liquidita=None: [
        ("condizione", "bilancio in zona di SICUREZZA (Altman 3,1) e l'attivita' CONSUMA CASSA (flusso -1)"),
        ("evento", "RINCARO IMPROVVISO del CDS (+25% in 5 giorni)")]
    _rc525 = SI524._riga_credito({"ticker": "AAA", "cds": {"stato": "assente"}}, None)
finally:
    _CRx525.segnali = _seg_prima525
check("v525 il testo dei segnali di credito e' UNO per la mappa e per il cruscotto (testo_segnale, v161): il bilancio "
      "sicuro che consuma cassa si nomina per la cassa (v504), un evento per il suo nome — " + _rc525[-90:],
      "⚠ l'attivita' consuma cassa (bilancio sicuro); RINCARO IMPROVVISO del CDS" in _rc525 and
      SI524.testo_segnale("condizione", "bilancio in zona di SICUREZZA (Altman 3,1) e l'attivita' CONSUMA CASSA")
      == "l'attivita' consuma cassa (bilancio sicuro)"
      and _s525.count("CONSUMA CASSA\" in testo") == 1 and "testo_segnale(tipo, testo)" in _s525.split("def allarmi")[1][:900])

# ── l'agenda: le uscite macro e le aste, dalle date DICHIARATE
_ag525 = SI524.agenda({}, {}, {}, _oggi525, {"per_chiave": {"cpi": {"prossime": ["2026-11-10"]}, "gdp": {"prossime": ["2026-12-23"]}}},
                      {"prossime": [{"giorno": "2026-11-05", "scadenza": "10 anni", "importo_mld": 42, "quando": "05/11 19:00"},
                                    {"giorno": "2026-11-01", "scadenza": "3 anni", "chiusa": True}]})
_tag525 = "\n".join(t for _, t in _ag525)
check("v525 agenda: le uscite macro entro 21 giorni dal calendario ufficiale (non quelle oltre), le aste annunciate con "
      "l'ora gia' convertita, mai un'asta chiusa come appuntamento",
      "uscita: inflazione CPI" in _tag525 and "PIL" not in _tag525 and "asta del Tesoro 10 anni (42 mld $) — chiude 05/11 19:00" in _tag525
      and "3 anni" not in _tag525)

# ── i collegamenti: la sintesi legge brief e concorrenti, calcola le sezioni e le passa alla resa, e la resa le stampa
_main525 = _solo_codice_py(_s525)[_solo_codice_py(_s525).find("def main("):]
_rs525 = "\n".join(SI524.resa({}, {k: SI524._luce("🟡", ["d"], "x") for k, _ in SI524.FAMIGLIE}, {c: [] for c in SI524.CASELLE},
                              ["x"], None, [], [], [], [], None, [], _ad525,
                              nuove={"macro": ["  MACRO525"], "notizie": ["  NOTIZIE525"], "cruscotto": ["  CRUSCOTTO525"]}))
_rs525v = "\n".join(SI524.resa({}, {k: SI524._luce("🟡", ["d"], "x") for k, _ in SI524.FAMIGLIE}, {c: [] for c in SI524.CASELLE},
                               ["x"], None, [], [], [], [], None, [], _ad525))
check("v525 collegamento: la sintesi calcola quadro macro, notizie e cruscotto e li passa alla resa; la resa li stampa "
      "nelle sezioni 2, 3 e 7, nell'ordine; senza, ciascuna sezione DICHIARA di non essere stata calcolata (v406)",
      "nuove=nuove" in _main525 and "quadro_macro(" in _main525 and "notizie_forum(" in _main525 and "cruscotto(" in _main525
      and 0 <= _rs525.find("2 · IL QUADRO MACRO") < _rs525.find("MACRO525") < _rs525.find("3 · NOTIZIE E FORUM")
      # v526 — riagganciato: la sezione 5 (il rischio degli eventi) sposta di uno le successive, e anche lei dichiara
      # di non essere stata calcolata (quattro sezioni, non tre)
      < _rs525.find("NOTIZIE525") < _rs525.find("4 · IL LIBRO") < _rs525.find("5 · IL RISCHIO DEGLI EVENTI")
      < _rs525.find("6 · LA MAPPA") < _rs525.find("7 · IL CRUSCOTTO")
      < _rs525.find("CRUSCOTTO525") < _rs525.find("8 · COSA E' CAMBIATO") < _rs525.find("10 · LE AZIONI")
      and _rs525v.count("non e' stato calcolato in questo giro") + _rs525v.count("non calcolati in questo giro") == 4)
_srcl525 = (Path(__file__).resolve().parent / "numeri_libro.py").read_text(encoding="utf-8")
check("v525 numeri_libro passa le notizie alla sintesi in forma che il file porta (comuni.notizie_del_giro) e calcola i "
      "volumi delle posizioni con la funzione dei sorvegliati (rotazione.volumi, v161)",
      '"notizie": comuni.notizie_del_giro(o.get("notizie"))' in _srcl525 and 'r["volumi"] = rotazione.volumi(' in _srcl525)
_fmt525 = (Path(__file__).resolve().parent.parent / "memoria" / "FORMATO_ANALISI.md").read_text(encoding="utf-8")
_risp525 = _fmt525[_fmt525.find("## La risposta in chat"):_fmt525.find("## Cosa contiene la risposta")]
check("v525 il formato: la risposta in chat porta il quadro macro intero, notizie e forum e il cruscotto di OGNI posizione "
      "con le sei famiglie, e la regola che toglieva i dati «fermi» (la causa del rilievo del CEO) non c'e' piu'",
      "(v525" in _risp525 and "quadro macro" in _risp525.lower() and "cruscotto" in _risp525.lower()
      and "ogni posizione" in _risp525.lower() and "un dato entra quando sposta una decisione o è cambiato" not in _risp525
      and "[cruscotto]" in _fmt525)

# ═══ v526 — IL RISCHIO DEGLI EVENTI IN DOLLARI, «COSA CONTA OGGI» PER NOME, E QUATTRO DIFETTI DI RESA ═══════════════
# Il CEO, 01/11/2026, alla proposta: «Sì». Gli stati si COSTRUISCONO (v425, v429): domani i dati potrebbero non avere
# un conto vicino, un doppio rotto, una gamma con la stessa direzione su quasi tutti i nomi.
import credito as _CR526
# ── il rischio degli eventi: il movimento implicito ai conti × il valore della posizione, coi casi che non si attribuiscono
_lib526 = {"tot_usd": 100000.0,
           "tenuta": {"righe": [{"tk": "AAA", "peso": 0.20}, {"tk": "BBB", "peso": 0.10}, {"tk": "CCC", "peso": 0.30},
                                {"tk": "DDD", "peso": 0.05}, {"tk": "EEE", "peso": 0.15}, {"tk": "FFF", "peso": 0.20}]},
           "attesa": {"settimana_1s": 9000.0, "scadenze": [
               {"tk": "BBB", "data": "2026-11-06", "giorni": 5},
               {"tk": "AAA", "data": "2026-11-03", "giorni": 2, "orario": "dopo la campana"},
               {"tk": "CCC", "data": "2026-11-26", "giorni": 25},
               {"tk": "DDD", "data": "2026-11-04", "giorni": 3},
               {"tk": "EEE", "data": "2026-11-05", "giorni": 4}]}}
_pos526 = {"titoli": {
    "AAA": {"opzioni": {"spot": 50.0, "conti": {"data": "2026-11-06", "pct": 10.0, "data_conti": "2026-11-03", "distacco": 3}}},
    "BBB": {"opzioni": {"spot": 20.0, "conti": {"data": "2026-11-13", "pct": 12.0, "data_conti": "2026-11-12", "distacco": 1}}},
    "CCC": {"opzioni": {"spot": 9.0, "conti": {"data": "2026-11-27", "pct": 8.0, "data_conti": "2026-11-26", "distacco": 1}}},
    "DDD": {"opzioni": {"motivo": "HTTP 403"}}}}
_ev526 = SI524.rischio_eventi(_lib526, _pos526)
_e526 = {e["tk"]: e for e in _ev526}
_re526 = SI524.righe_rischio_eventi(_ev526, _lib526)
_tre526 = "\n".join(_re526)
check("v526 rischio degli eventi: ±$ = movimento implicito ai conti × il valore della posizione nell'azionario (10% di "
      "20.000 $ = ±2.000 $); oltre i 21 giorni il conto non entra; in ordine di data — " + _tre526[:160],
      [e["tk"] for e in _ev526] == ["AAA", "DDD", "EEE", "BBB"] and abs(_e526["AAA"]["usd"] - 2000.0) < 1e-6
      and "CCC" not in _e526 and "±2.000 $" in _tre526 and "(dopo la campana)" in _tre526)
check("v526 rischio degli eventi: il movimento si attribuisce SOLO se le opzioni misurano fino agli STESSI conti del "
      "calendario; una catena non letta, un nome che il posizionamento non ha letto si DICONO col perche' (v406)",
      _e526["BBB"]["usd"] is None and "non attribuibile" in _e526["BBB"]["motivo"] and "12/11" in _e526["BBB"]["motivo"]
      and _e526["DDD"]["usd"] is None and "HTTP 403" in _e526["DDD"]["motivo"]
      and _e526["EEE"]["usd"] is None and "non e' stato letto" in _e526["EEE"]["motivo"]
      and _tre526.count("movimento NON disponibile") == 3)
check("v526 rischio degli eventi: la somma e' un TETTO dichiarato, accanto alla settimana normale del libro (il costo "
      "dell'attesa); i nomi SENZA conti nella finestra si NOMINANO; le uscite macro dichiarano di non avere un movimento",
      "insieme ±2.000 $" in _tre526 and "TETTO" in _tre526 and "±9.000 $" in _tre526
      and "senza conti dichiarati nei prossimi 21 giorni: CCC, FFF" in _tre526
      and "non ha un movimento implicito proprio dell'evento" in _tre526
      and "la scadenza cade 3 giorni dopo i conti" in _tre526)
_vuoto526 = "\n".join(SI524.righe_rischio_eventi([], {"tenuta": {"righe": [{"tk": "AAA"}]}}))
check("v526 rischio degli eventi senza conti nella finestra: lo dice, e nessuna somma (un tetto di zero si leggerebbe "
      "come un rischio nullo)",
      "nessuna posizione ha i conti dichiarati" in _vuoto526 and "insieme" not in _vuoto526)

# ── la gamma detta una volta: la maggioranza, le eccezioni, nessuna maggioranza
_g526 = lambda segni: {"titoli": {f"T{i}": {"gamma": {"netta": v, "spot": 10.0, "flip": 11.0}} for i, v in enumerate(segni)}}
_gm526a = SI524.gamma_maggioranza(_g526([-1, -1, -1, 1]), ["T0", "T1", "T2", "T3"])
_gm526b = SI524.gamma_maggioranza(_g526([-1, -1, 1, 1]), ["T0", "T1", "T2", "T3"])
_gm526c = SI524.gamma_maggioranza(_g526([-1, -1]), ["T0", "T1"])
_gm526d = SI524.gamma_maggioranza(_g526([-1, -1, 1]), ["T0", "T1", "T2"])
check("v526 la gamma con lo stesso segno su almeno due terzi dei nomi (da 3) si dice una volta, con le eccezioni nominate; "
      "con meta' e meta' o con meno di 3 nomi no",
      _gm526a == (False, 3, 4, ["T3"]) and _gm526b is None and _gm526c is None and _gm526d == (False, 2, 3, ["T2"]))
_po526 = {"gamma": {"netta": -5.0, "spot": 10.0, "flip": 11.0, "call_wall": 12, "put_wall": 9}, "opzioni": {"iv30": 40.0}}
_pp526 = {"gamma": {"netta": 5.0, "spot": 10.0, "flip": 9.0}, "opzioni": {"iv30": 40.0}}
check("v526 nelle righe la gamma col segno della maggioranza porta solo i livelli; l'eccezione porta il segno e lo "
      "dichiara; senza maggioranza ogni riga porta il segno com'era",
      "gamma: cambio di regime 11,00" in SI524._riga_opzioni(_po526, False) and "NEGATIVA" not in SI524._riga_opzioni(_po526, False)
      and "gamma dei dealer POSITIVA (smorza) — l'eccezione, cambio di regime 9,00" in SI524._riga_opzioni(_pp526, False)
      and "gamma dei dealer NEGATIVA (amplifica), cambio di regime" in SI524._riga_opzioni(_po526)
      and "l'eccezione" not in SI524._riga_opzioni(_po526))

# ── «cosa conta oggi»: i FATTI nell'ordine dichiarato, le condizioni fuori, i conti lontani fuori
_r526 = {"tk": "AAA", "peso": 0.2, "esito": SI524.NL.CONFLITTO, "scadenza": {"data": "2026-11-03", "giorni": 2},
         "struttura": {"rottura": "ribasso", "doppi": [{"tipo": "minimo", "esito": "rotto", "sedute_dal": 0}]},
         "pavimenti": {"minimi": [{"alto": 48.0, "pct": -4.0, "atr": -0.5, "tocchi": [1, 2]}]},
         "volumi": {"vol_pct_seduta": 89.6}, "prove": {}}
_seg_prima526 = _CR526.segnali
try:
    _CR526.segnali = lambda r, x=None, liquidita=None: [
        ("condizione", "Altman in zona di PERICOLO"), ("evento", "RINCARO IMPROVVISO del CDS (settimana): eccesso +20% sull'indice")]
    _cc526 = SI524.cosa_conta(_r526, {"ticker": "AAA"}, {"wsb": {"impennata": True}}, _r526["scadenza"], _ev526, None, _ad525)
finally:
    _CR526.segnali = _seg_prima526
_tcc526 = " · ".join(_cc526)
_ord526 = ["conti fra 2 giorni (03/11), ±2.000 $", "esame del CONFLITTO da mandare al CEO ADESSO", "tenuta in CONFLITTO",
           "RINCARO IMPROVVISO del CDS", "struttura ROTTA AL RIBASSO", "doppio minimo ROTTO con l'ultima seduta",
           "pavimento 48,00", "volumi dell'ultima seduta al 90° percentile", "impennata sul forum"]
check("v526 la riga ▶: conti vicini col loro ±$ (quello del rischio degli eventi), esame del conflitto, tenuta, eventi del "
      "credito, struttura, doppio rotto, livelli, volumi (89,6 si stampa 90 e accende: il numero deciso e' quello stampato), "
      "forum — in quest'ordine; le CONDIZIONI restano nella riga — " + _tcc526[:200],
      all(x in _tcc526 for x in _ord526) and [_tcc526.find(x) for x in _ord526] == sorted(_tcc526.find(x) for x in _ord526)
      and "Altman" not in _tcc526)
_r526b = {"tk": "BBB", "esito": "EVIDENZA NON CONTRARIA", "scadenza": {"data": "2026-11-17", "giorni": 16},
          "struttura": {"doppi": [{"tipo": "minimo", "esito": "confermato", "sedute_dal": 11}]}, "volumi": {"vol_pct_seduta": 89.4}}
_cc526b = SI524.cosa_conta(_r526b, None, None, _r526b["scadenza"], [], None, _ad525)
check("v526 la riga ▶ resta vuota quando non c'e' niente di oggi: conti a 16 giorni (oltre i 14), un doppio di 11 sedute "
      "fa (oltre STR_RECENTE), volumi 89,4 (si stampano 89)", _cc526b == [])
_ten526 = {"righe": [dict(_r526), {"tk": "BBB", "peso": 0.1, "esito": "EVIDENZA NON CONTRARIA", "prove": {}}]}
_cr526 = SI524.cruscotto({"tenuta": _ten526, "attesa": {"scadenze": [_r526["scadenza"] | {"tk": "AAA"}]}},
                         {"titoli": {}}, {}, {}, None, {}, _ad525, ev=_ev526)
check("v526 il cruscotto apre ogni nome con la riga ▶, anche vuota (detta: «nessun evento, decisione o livello vicino»)",
      sum(1 for r in _cr526 if r.strip().startswith("▶ oggi: ")) == 2 and "▶ oggi: nessun evento, decisione o livello vicino" in "\n".join(_cr526)
      and "±2.000 $" in "\n".join(_cr526))

# ── i quattro difetti di resa della prova del 01/11
_t526 = SI524._riga_tecnica({"tk": "X", "oscillatori": {"rsi": None, "stocastico": 50, "williams": -50, "cci": 0},
                             "volumi": {}, "struttura": {"stato": "LATERALE", "doppi": [{"tipo": "massimo", "esito": "rotto", "sedute_dal": 3}]}},
                            _ad525)
_t526b = SI524._riga_tecnica({"tk": "X", "oscillatori": {"rsi": 50, "stocastico": 50, "williams": -50, "cci": 0},
                              "volumi": {"vol_pct_seduta": 89.6, "vol_pct_20": 40}}, _ad525)
check("v526 tecnica: un RSI che manca si dice non misurabile con la soglia di rotazione (RSI_SEDUTE), i misurati si "
      "contano; i volumi che mancano si dicono; un doppio ROTTO di recente compare; 89,6 si stampa 90 e porta la ⚠",
      "3 su 4 misurati; RSI non misurabile: chiede almeno 100 sedute" in _t526 and "volumi non misurabili" in _t526
      and "doppio massimo ROTTO da 3 sedute" in _t526 and "volumi 90/100 (media 20 sedute 40/100) ⚠" in _t526b
      and SI524.RSI_SEDUTE_() == ROT.RSI_SEDUTE
      and ROT.rsi_wilder([{"c": 100 + (i % 7)} for i in range(ROT.RSI_SEDUTE - 1)]) is None
      and ROT.rsi_wilder([{"c": 100 + (i % 7)} for i in range(ROT.RSI_SEDUTE)]) is not None)
_f526 = SI524._riga_flussi({"short_interest": {"stato": "misurato", "data": "2026-10-15", "pct_flottante": 21.0}}, None)
_f526b = SI524._riga_flussi({"short_interest": {"stato": "misurato", "pct_flottante": 2.0}}, None)
check("v526 flussi: la short porta la data del regolamento (la misura di FINRA e' di due settimane fa, v506); senza data "
      "lo dice", "short al 15/10: 21,0% del flottante (molto alta)" in _f526 and "regolamento senza data dichiarata" in _f526b)
_c526 = SI524._riga_credito({"ticker": "X", "cds": {"stato": "quotato", "pb": 250.0, "data": "2026-10-30",
                             "finestra5": {"stato": "misurato", "pb_da": 200.0, "pb_a": 250.0, "nome_pct": 25.0, "eccesso_pct": 27.0},
                             "finestra": {"stato": "storico corto", "dal": "2026-10-16", "giorni_nome": 10, "servono": 22}}}, None)
check("v526 credito: la settimana del CDS in PUNTI BASE accanto alle percentuali, e lo storico coi giorni che ha — " + _c526[:150],
      "in 5 giorni +50 pb (+25,0%; +27,0% al netto dell'indice)" in _c526
      and "il mese non si misura ancora: storico dal 16/10, 10 giorni del nome su 22" in _c526)

# ── una regola sola: l'esame e i livelli fra agenda e riga ▶; la soglia della gamma riletta dal libro
_s526 = _solo_codice_py((Path(__file__).resolve().parent / "sintesi.py").read_text(encoding="utf-8"))
_main526 = _s526[_s526.find("def main("):]
check("v526 una regola sola: l'esame del conflitto (esame_dal) e i livelli vicini (livelli_nome) servono l'agenda e la "
      "riga ▶ (v161); la sintesi calcola il rischio degli eventi una volta e lo passa alla sezione 5 e al cruscotto",
      _s526.count("NL.GIORNI_ESAME") == 1
      and _s526.count("livelli_nome(r)") - _s526.count("def livelli_nome(r)") == 2
      and _s526.count("esame_dal(r") - _s526.count("def esame_dal(r") == 2
      and "rischio_eventi(libro, giro[\"posizionamento\"])" in _main526 and "righe_rischio_eventi(ev_r, libro)" in _main526
      and "ev=ev_r" in _main526)
_fmt526 = (Path(__file__).resolve().parent.parent / "memoria" / "FORMATO_ANALISI.md").read_text(encoding="utf-8")
_risp526 = _fmt526[_fmt526.find("## La risposta in chat"):_fmt526.find("## Cosa contiene la risposta")]
check("v526 il formato: la risposta porta il rischio degli eventi in dollari e apre ogni nome con cosa conta oggi, in una "
      "frase di giudizio; il registro ha la voce",
      "rischio degli eventi" in _risp526 and "cosa conta OGGI" in _risp526 and "[rischio_eventi]" in _fmt526
      and "`GAMMA_MAGGIORANZA` = 0,66" in _sez524)

# ═════════ v528 — la forma statistica: prova d'ingresso, pagina, diario (CEO, 01/11/2026) ═════════
import random as _rnd528
import statistics
import statistica as ST528
import numeri_libro as _NL528
from datetime import date as _d528, timedelta as _td528


def _barre528(n, seme=1, deriva=0.0005, vol=0.02, v=1e6, inizio=_d528(2021, 1, 4)):
    """Barre costruite: una passeggiata casuale deterministica, giorni feriali dal 2021."""
    g = _rnd528.Random(seme)
    out, c, d = [], 100.0, inizio
    while len(out) < n:
        if d.weekday() < 5:
            c *= math.exp(deriva + vol * g.gauss(0, 1))
            out.append({"t": d.isoformat(), "h": c * 1.01, "l": c * 0.99, "c": c, "v": v, "a": c})
        d += _td528(days=1)
    return out


# ── lo stato del giorno: crollo e impennata dalle deviazioni standard, i volumi da notizia dal rapporto
_b528 = _barre528(400, seme=3)
_crollo = [dict(x) for x in _b528]
_crollo[-1].update({"c": _crollo[-2]["c"] * 0.80, "l": _crollo[-2]["c"] * 0.79, "h": _crollo[-2]["c"] * 0.95, "v": 5e6})
_crollo_muto = [dict(x) for x in _crollo]; _crollo_muto[-1]["v"] = 1e6
_imp = [dict(x) for x in _b528]; _imp[-1].update({"c": _imp[-2]["c"] * 1.25, "h": _imp[-2]["c"] * 1.26, "v": 5e6})
_g528 = [ST528.stati(x)[-1].get("giorno") for x in (_b528, _crollo, _crollo_muto, _imp)]
check("v528 stato: una seduta oltre 3 deviazioni standard e' un crollo o un'impennata, con volumi da notizia sopra 2 volte "
      "la media — una seduta normale resta normale: " + str(_g528),
      _g528 == ["normale", "crollo con volumi da notizia", "crollo senza volumi anomali", "impennata con volumi da notizia"])

# ── una regola sola: la tendenza della statistica e' quella della tenuta, l'ATR quello di brief (v161)
_tend528 = []
for _sem in (5, 6, 7, 8):
    _bb = _barre528(320, seme=_sem, deriva=(-0.002 if _sem % 2 else 0.002))
    for _k in (230, 280, 319):
        _tend528.append((ST528.stati(_bb[:_k + 1])[-1]["tendenza"], _NL528.tendenza(_bb[:_k + 1])["stato"]))
check("v528 la tendenza di ogni giorno e' la regola di numeri_libro.tendenza, calcolata con le somme mobili: "
      + str(sorted(set(_tend528))),
      all(a == b for a, b in _tend528) and {"rotta", "intatta"} <= {a for a, _ in _tend528})
check("v528 l'ATR di ogni giorno e' quello di brief.atr_wilder (stesso seme)",
      abs(ST528.atr_serie(_b528)[-1] - brief.atr_wilder(_b528)) < 1e-9
      and abs(ST528.atr_serie(_b528[:200])[-1] - brief.atr_wilder(_b528[:200])) < 1e-9)
# la deviazione standard mobile: e' quella delle 60 sedute PRIMA del giorno, non comprende il giorno stesso
_c528 = [x["c"] for x in _b528]
_z528 = math.log(_c528[399] / _c528[398])
check("v528 la deviazione standard del giorno e' quella delle 60 sedute prima (somme mobili = calcolo diretto)",
      abs(ST528.stati(_b528)[-1]["z"] - _z528 / statistics.pstdev([math.log(_c528[k] / _c528[k - 1]) for k in range(339, 399)])) < 1e-6)

# ── la geometria: chi viene toccato prima, lo stesso giorno conta lo stop, senza nessuno dei due la chiusura in R
def _geo528(percorso):
    b = [{"t": f"2026-01-{i + 1:02d}", "h": h, "l": l, "c": c, "_atr": 1.0} for i, (h, l, c) in enumerate(percorso)]
    return ST528.esito_geometria(b, 0, 2.0, 4.0, h=3)
_e528 = [_geo528([(100, 100, 100), (101, 97.9, 99), (100, 99, 100), (100, 99, 100)]),
         _geo528([(100, 100, 100), (104.1, 99, 103), (100, 99, 100), (100, 99, 100)]),
         _geo528([(100, 100, 100), (104.5, 97.5, 100), (100, 99, 100), (100, 99, 100)]),
         _geo528([(100, 100, 100), (101, 99, 100), (101, 99, 100), (101, 99, 101)])]
check("v528 geometria: stop prima = -1 R, obiettivo prima = obiettivo/stop in R, tutti e due lo stesso giorno = lo stop, "
      "nessuno = la chiusura finale in R: " + str([(x or {}).get("esito") for x in _e528]),
      [x["esito"] for x in _e528] == ["stop", "obiettivo", "stop", "nessuno"]
      and _e528[0]["R"] == -1.0 and _e528[1]["R"] == 2.0 and abs(_e528[3]["R"] - 0.5) < 1e-9)
_cf528 = [{"t": f"2026-01-{i + 1:02d}", "h": h, "c": c} for i, (h, c) in enumerate([(110, 100), (108, 105), (109, 111), (112, 111)])]
check("v528 la conferma: la prima chiusura sopra il massimo del giorno del crollo, e niente dopo `fino`",
      ST528.conferma(_cf528, 0) == 2 and ST528.conferma(_cf528, 0, fino="2026-01-02") is None)

# ── i casi: niente futuro, un caso al piu' ogni 20 sedute per titolo
_B528 = {"X": _barre528(900, seme=11), "Y": _barre528(900, seme=12)}
_tutti = ST528.casi(_B528, None, 2.0, 4.0)
_fino = _B528["X"][600]["t"]
_prima = ST528.casi(_B528, None, 2.0, 4.0, fino=_fino)
_idx = {tk: {x["t"]: i for i, x in enumerate(b)} for tk, b in _B528.items()}
_ok_dist = all(b2 - a2 >= ST528.DISTANZA for tk in _B528
               for a2, b2 in zip(sorted(_idx[tk][c["t"]] for c in _tutti if c["tk"] == tk),
                                 sorted(_idx[tk][c["t"]] for c in _tutti if c["tk"] == tk)[1:]))
_ok_fut = all(_B528[c["tk"]][_idx[c["tk"]][c["t"]] + max(ST528.ORIZZONTI)]["t"] <= _fino for c in _prima)
check(f"v528 i casi: un caso al piu' ogni {ST528.DISTANZA} sedute per titolo, e in una prova retroattiva nessuna finestra "
      f"oltre la data ({len(_prima)} casi prima, {len(_tutti)} in tutto)", _ok_dist and _ok_fut and 0 < len(_prima) < len(_tutti))

# ── il verdetto: due errori standard e 0,1 R, sotto 30 casi la statistica non dice
_v528 = [ST528.verdetto(g)[0] for g in ({"n": 20, "ev": 1.0, "es": 0.1}, {"n": 100, "ev": 0.30, "es": 0.10},
                                        {"n": 100, "ev": 0.20, "es": 0.14}, {"n": 100, "ev": -0.30, "es": 0.10},
                                        {"n": 100, "ev": 0.05, "es": 0.01})]
check("v528 verdetto: sotto 30 casi NON DICE; a favore o contro solo oltre 0,1 R E oltre 2 errori standard: " + str(_v528),
      _v528 == ["LA STATISTICA NON DICE", "A FAVORE", "NON DISTINGUIBILE DAL CASO", "CONTRO", "NON DISTINGUIBILE DAL CASO"])

# ── la prova su uno stato costruito: un crollo, i casi simili, la base, il valore atteso, cosa e' successo dopo
_Bp = {f"T{k}": _barre528(1000, seme=20 + k) for k in range(6)}
for _tk, _bb in _Bp.items():           # un crollo con volumi ogni 100 sedute, in ogni titolo
    for _k in range(300, 1000, 100):
        _bb[_k].update({"c": _bb[_k - 1]["c"] * 0.78, "a": _bb[_k - 1]["c"] * 0.78, "l": _bb[_k - 1]["c"] * 0.77,
                        "h": _bb[_k - 1]["c"] * 0.96, "v": 6e6})   # anche "a": un salto di a/c e' un'operazione societaria
        for _j in range(_k + 1, 1000):
            for _f in ("c", "h", "l", "a"):
                _bb[_j][_f] *= 0.78 / (_bb[_k - 1]["c"] / _bb[_k - 1]["c"])
_Bp["QQQ"] = _barre528(1000, seme=99)
_univ = ST528.universo
ST528.universo = lambda: (list(_Bp), {"T0": {"tk": "T0", "qta": 10, "pmc": 1, "valuta": "USD"}})
try:
    _p528 = ST528.prova("T0", data=_Bp["T0"][800]["t"], B=_Bp)
    _r528 = "\n".join(ST528.resa_prova(_p528))
    _pg528 = "\n".join(ST528.resa_pagina(ST528.pagina(B=_Bp)))
finally:
    ST528.universo = _univ
check("v528 la prova: lo stato e' il crollo con volumi da notizia, i casi simili sono crolli (non tutti i giorni), c'e' la "
      "base, la geometria, il valore atteso, la variante con la conferma e cosa e' successo dopo — " + _r528[:200],
      _p528.get("chiave", [None])[0] == "crollo con volumi da notizia" and 0 < _p528["pieno"]["n"] < _p528["base"]["n"]
      and "BASE (tutti i giorni" in _r528 and "VALORE ATTESO" in _r528 and "ASPETTARE LA CONFERMA" in _r528
      and "COSA E' SUCCESSO DOPO" in _r528 and "sopravvissuti" in _r528 and "PAGINA STATISTICA" in _pg528 and "T0" in _pg528)

# ── il diario: la riga si scrive prima di sapere com'e' andata, il bilancio la misura dopo
_dia = ST528.DIARIO
ST528.DIARIO = str(Path(tempfile.mkdtemp()) / "diario.jsonl")
try:
    ST528.registra(_p528, "prova")
    _bl528 = ST528.bilancio(B=_Bp)
    _rb528 = "\n".join(ST528.resa_bilancio(_bl528))
finally:
    ST528.DIARIO = _dia
_e0 = _bl528["righe"][0]
_atteso = (_Bp["T0"][860]["c"] / _p528["prezzo"] - 1) * 100
check("v528 il diario: la riga porta stato, casi, valore atteso, verdetto e intuizione; il bilancio misura il rendimento a "
      "60 sedute dal prezzo d'ingresso e dice che sotto 30 decisioni il confronto non si legge",
      _e0["riga"]["intuizione"] == "prova" and _e0["riga"]["verdetto"] and abs(_e0[60] - _atteso) < 1e-9
      and "non si legge ancora" in _rb528)

# ── la distorsione da sopravvivenza si dichiara negli stati di una discesa profonda, e solo li'
check("v528 la distorsione da sopravvivenza si dichiara oltre il 25% sotto il massimo dell'anno, non entro il 25%",
      ST528.sopravvivenza(("normale", "rotta", "oltre il 40% sotto il massimo dell'anno"))
      and ST528.sopravvivenza(("normale", "rotta", "fra il 25% e il 40% sotto il massimo dell'anno"))
      and not ST528.sopravvivenza(("normale", "intatta", "fra il 10% e il 25% sotto il massimo dell'anno"))
      and not ST528.sopravvivenza(("crollo con volumi da notizia", "rotta")))

# ── le convenzioni rilette dal libro (v474: un numero, un posto)
_lib528 = (Path(__file__).resolve().parent.parent / "memoria" / "LIBRO.md").read_text(encoding="utf-8")
_s528 = _lib528[_lib528.find("## 1quindecies"):_lib528.find("## 2. LIVELLO C")]
_num = lambda pat: float(re.search(pat, _s528).group(1).replace(",", "."))
check("v528 le convenzioni della forma statistica stanno nel libro (§1quindecies) e coincidono col codice",
      _num(r"oltre \*\*(\d+)\*\* deviazioni standard") == ST528.SIGMA_GRANDE
      and _num(r"standard delle \*\*(\d+)\*\* sedute") == ST528.SEDUTE_SIGMA
      and _num(r"almeno \*\*(\d+)\*\* volte la media") == ST528.VOLUME_NOTIZIA
      and _num(r"media delle \*\*(\d+)\*\* sedute") == ST528.SEDUTE_VOLUME
      and _num(r"sotto \*\*(\d+)\*\*, sopra") == ST528.RSI_BASSO and _num(r"sopra \*\*(\d+)\*\*\)") == ST528.RSI_ALTO
      and _num(r"ogni \*\*(\d+)\*\* sedute per titolo") == ST528.DISTANZA
      and _num(r"sotto \*\*(\d+)\*\* casi") == ST528.MIN_CASI
      and _num(r"oltre \*\*(\d+)\*\* errori standard") == ST528.ERRORI
      and _num(r"oltre \*\*([\d,]+)\*\* R") == ST528.SOGLIA_EV
      and _num(r"entro \*\*(\d+)\*\* ATR") == ST528.STOP_LONTANO_ATR
      and _num(r"altrimenti \*\*(\d+)\*\* ATR") == ST528.STOP_STANDARD_ATR
      and _num(r"altrimenti \*\*(\d+)\*\* volte il rischio") == ST528.OBIETTIVO_STANDARD_R
      and _num(r"entro \*\*(\d+)\*\* sedute") == ST528.ATTESA_MAX)

# ── i collegamenti: il comando unico, la scheda, il formato, /aggiorna; l'universo dal libro, mai dalla pipeline
import analisi as _AN528
_cmd528 = [c[1] for c in _AN528.comandi("seduta")]
_srcst528 = _solo_codice_py((Path(__file__).resolve().parent / "statistica.py").read_text(encoding="utf-8"))
_univ528 = _srcst528[_srcst528.find("def universo("):_srcst528.find("def leggi_barre(")]
_fmt528 = (Path(__file__).resolve().parent.parent / "memoria" / "FORMATO_ANALISI.md").read_text(encoding="utf-8")
_agg528 = (Path(__file__).resolve().parent.parent / ".claude" / "commands" / "aggiorna.md").read_text(encoding="utf-8")
check("v528 collegamenti: il comando unico esegue la pagina statistica, la scheda ha sezione, catalogo e voce, il formato "
      "lo strumento e la chiave, /aggiorna lo dichiara fuori; l'universo viene da LIBRO.md, non da data.json",
      ["statistica.py", "pagina"] in _cmd528 and "statistica" in SC.CATALOGO and "statistica" in SC.REGISTRO
      and "statistica" in [s[0] for s in SC.SEZIONI] and "`[statistica]`" in _fmt528
      and "`python3 scripts/statistica.py pagina`" in _fmt528 and "`scripts/statistica.py` resta **fuori**" in _agg528
      and "leggi_libro()" in _univ528 and "data.json" not in _univ528)

# ═════════ v529 — gli stop a confronto nella prova d'ingresso (CEO, 02/11/2026: «Sì») ═════════
def _sp529(percorso, h=3):
    b = [{"t": f"2026-02-{i + 1:02d}", "h": hh, "l": ll, "c": cc} for i, (hh, ll, cc) in enumerate(percorso)]
    return ST528.strategie_stop(b, 0, 2.0, h=h)
_a529 = _sp529([(100, 100, 100), (101.2, 99.5, 101), (101, 99.9, 100.5), (103, 100.5, 102)])   # sale di 0,5 ATR e torna al pareggio
_b529 = _sp529([(100, 100, 100), (100.5, 97.5, 98), (99, 95.5, 96), (97, 94.5, 95)])          # scende: tocca -1 e -2 ATR, non -3 (94,5 > 94)
# il giorno che arma lo stop scende anche sotto il pareggio: non si sa cosa e' venuto prima, e lo stop scatta solo DOPO
_c529 = _sp529([(100, 100, 100), (101.5, 99.0, 101), (102, 100.5, 101.5), (103, 101, 102)])
check("v529 gli stop: tenere = la chiusura finale; il pareggio si arma dopo il rialzo e scatta DOPO (esce a 0%); lo stop "
      "fisso esce a -k ATR; chi non viene toccato tiene il risultato finale: " + str(_a529) + str(_b529),
      bool(_a529 and _b529 and _c529) and abs(_a529["tenere"] - 2.0) < 1e-9 and _a529.get("pareggio dopo +0,5 ATR") == 0.0
      and _a529.get("pareggio dopo +1,0 ATR") == _a529["tenere"] and _b529.get("stop fisso -1,0 ATR") == -2.0
      and _b529.get("stop fisso -2,0 ATR") == -4.0 and _b529.get("stop fisso -3,0 ATR") == _b529["tenere"]
      and _b529.get("pareggio dopo +0,5 ATR") == _b529["tenere"] and _c529.get("pareggio dopo +0,5 ATR") == _c529["tenere"])
check("v529 la prova porta gli stop a confronto, coi casi che escono e il peggior 10%, e dice che il prezzo pagato non entra",
      "stop" in _p528["pieno"] and "GLI STOP NEI CASI SIMILI" in _r528 and "pareggio dopo +0,5 ATR" in _r528
      and "il prezzo pagato non entra nel conto" in _r528)
_m529 = re.search(r"pareggio armato dopo un rialzo\s+di \*\*([\d,]+)\*\*, \*\*([\d,]+)\*\* e \*\*([\d,]+)\*\* ATR, lo stop fisso a "
                  r"\*\*([\d,]+)\*\*, \*\*([\d,]+)\*\* e \*\*([\d,]+)\*\* ATR", _s528)
check("v529 le distanze degli stop a confronto stanno nel libro (§1quindecies) e coincidono col codice",
      bool(_m529) and tuple(float(x.replace(",", ".")) for x in _m529.groups()[:3]) == ST528.STOP_PAREGGIO_ATR
      and tuple(float(x.replace(",", ".")) for x in _m529.groups()[3:]) == ST528.STOP_FISSO_ATR)

# ═════════ v530 — gli ordini con limite a confronto nella prova d'ingresso (CEO, 02/11/2026) ═════════
_bl530 = [{"t": f"2026-03-{i + 1:02d}", "h": hh, "l": ll, "c": cc} for i, (hh, ll, cc) in enumerate(
    [(100, 100, 100), (99, 96, 97), (93, 91, 92), (95, 92, 94), (96, 93, 95), (97, 94, 96), (98, 95, 97)])]
_el530 = ST528.esiti_limiti(_bl530, 0, (0, -3, -5, -10, -20), h=3)
check("v530 i limiti: lo 0 e' l'acquisto alla chiusura; un limite si esegue quando il minimo lo tocca, al limite o al massimo "
      "della seduta se il prezzo ci apre sotto; non toccato = non eseguito; esito alla chiusura h sedute dopo, None se non "
      "c'e' ancora: " + str(_el530),
      abs(_el530[0]["r"] - (94 / 100 - 1) * 100) < 1e-9 and abs(_el530[-3]["r"] - (95 / 97 - 1) * 100) < 1e-9
      and abs(_el530[-5]["r"] - (96 / 93 - 1) * 100) < 1e-9 and _el530[-10] == {"eseguito": False}
      and _el530[-20] == {"eseguito": False}
      and ST528.esiti_limiti(_bl530, 0, (-5,), h=6)[-5] == {"eseguito": True, "r": None})
check("v530 la prova porta gli ordini con limite a confronto, coi prezzi, la quota eseguita e cosa e' successo dopo",
      "limiti" in _p528["pieno"] and set(ST528.LIMITI_PCT) <= set(_p528["pieno"]["limiti"])
      and "ORDINI CON LIMITE NEI CASI SIMILI" in _r528 and "eseguito nel" in _r528 and "per tentativo" in _r528)
_m530 = re.search(r"al prezzo e a \*\*(\d+)\*\*, \*\*(\d+)\*\*, \*\*(\d+)\*\* e \*\*(\d+)\*\*% sotto, più il pavimento più "
                  r"vicino se sta entro il \*\*(\d+)\*\*%", _s528)
check("v530 i limiti a confronto stanno nel libro (§1quindecies) e coincidono col codice",
      bool(_m530) and tuple([0] + [-int(x) for x in _m530.groups()[:4]]) == ST528.LIMITI_PCT
      and int(_m530.group(5)) == ST528.PAVIMENTO_MAX_PCT)

# ═════════ v532 — il laboratorio del portafoglio: nove librerie, una domanda ciascuna (CEO, 03/11/2026) ═════════
import laboratorio as LB532
import numpy as _np532
import pandas as _pd532


def _barre532(n, semente, salto=None, togli=None, vol=0.01):
    """n sedute sintetiche dal 2024-01-01 (giorni lavorativi), chiusura = rettificata; `togli` = una data che manca."""
    g = _np532.random.RandomState(semente)
    px, out = 100.0, []
    for i, d in enumerate(_pd532.bdate_range("2024-01-01", periods=n)):
        px *= 1 + g.normal(0.0005, vol) + (salto if salto and i == n // 2 else 0)
        t = d.strftime("%Y-%m-%d")
        if t != togli:
            out.append({"t": t, "h": px * 1.01, "l": px * 0.99, "c": px, "v": 1000, "a": px})
    return out


_togli532 = _pd532.bdate_range("2024-01-01", periods=300)[280].strftime("%Y-%m-%d")
_B532 = {"A1": _barre532(300, 1), "A2": _barre532(300, 2), "A3": _barre532(300, 3), "A4": _barre532(300, 4, togli=_togli532),
         "A5": _barre532(100, 5)}
for _i532, _tk532 in enumerate(("QQQ", "SMH", "XLV", "XLP", "XLE")):
    _B532[_tk532] = _barre532(300, 10 + _i532)
_pos532 = {tk: {"tk": tk, "qta": q, "pmc": 1.0, "valuta": "USD"} for tk, q in
           (("A1", 10), ("A2", 20), ("A3", 30), ("A4", 40), ("A5", 50))}
_P532 = LB532.portafoglio(_B532, _pos532, finestra=200)
# ogni nome contro le SUE barre, data per data: lo scivolamento colpisce chi NON ha il buco (la v532 lo controllava solo
# sul nome col buco, e un'iniezione che allineava per posizione passava: la fixture non conteneva il fenomeno, v430)
_bar532 = {tk: {b["t"]: b["a"] for b in _B532[tk]} for tk in ("A1", "A2", "A3", "A4")}
check("v532 il portafoglio di oggi: pesi = quantita' × ultima chiusura sui nomi dentro, che sommano a 1; il nome con la "
      "storia corta esce e si nomina col suo peso (v389); le date si allineano per DATA — il giorno che manca a un nome "
      "manca a tutti, e nessuna serie scivola (v207)",
      _P532 is not None and abs(float(_P532["w"].sum()) - 1) < 1e-9 and "A5" not in _P532["w"].index
      and "storia corta" in _P532["esclusi"].get("A5", "") and _P532["peso"].get("A5", 0) > 0
      and _pd532.Timestamp(_togli532) not in _P532["prezzi"].index and len(_P532["prezzi"]) == 201
      and all(abs(float(_P532["prezzi"].loc[d, tk]) - _bar532[tk][d.strftime("%Y-%m-%d")]) < 1e-9
              for tk in _P532["prezzi"].columns for d in _P532["prezzi"].index)
      and abs(float(_P532["w"]["A4"]) - 40 * _B532["A4"][-1]["c"] / sum(
          q * _B532[tk][-1]["c"] for tk, q in (("A1", 10), ("A2", 20), ("A3", 30), ("A4", 40)))) < 1e-9)

_L532 = LB532.laboratorio(B=_B532, posiz=_pos532)
_es532 = {e["nome"]: e for e in _L532["esiti"]}
_r532 = LB532.resa(_L532)
check("v532 ogni sezione ha uno dei tre esiti dichiarati — letta, non integrata col perche', non eseguita col perche' —, "
      "nessuna tace, e la resa porta i suoi avvertimenti (non e' il rendimento avuto, sopravvissuti, nessuna proiezione, "
      "i pesi non sono un ordine): " + "; ".join(f"{k} {v['stato']}" for k, v in _es532.items()),
      set(_es532) == set(LB532.SEZIONI) and all(e["stato"] in ("letta", "non integrata") for e in _es532.values())
      and _es532["costi"]["stato"] == "non integrata" and "numeri_libro" in (_es532["costi"]["perche"] or "")
      and all(e["righe"] for e in _es532.values() if e["stato"] == "letta")
      and "non e' il rendimento che hai avuto" in _r532 and "sopravvissuti" in _r532 and "nessuna proiezione" in _r532
      and "non un ordine (v439)" in _r532 and "fuori dal calcolo storico: A5" in _r532)

_lib532 = LB532._lib
LB532._lib = lambda nome: (None, f"libreria {nome} non installata (prova)") if nome == "hmmlearn" else _lib532(nome)
try:
    _senza532 = LB532.esegui("regimi", _L532["P"], _B532)
    _con532 = LB532.esegui("volatilita", _L532["P"], _B532)
finally:
    LB532._lib = _lib532
check("v532 una libreria assente si dichiara col suo nome, e non spegne le altre sezioni (v389, v406)",
      _senza532["stato"] == "non eseguita" and "hmmlearn" in (_senza532["perche"] or "") and _con532["stato"] == "letta")

_d532 = _pd532.bdate_range("2023-01-02", periods=400)
_px532 = _pd532.Series(_np532.concatenate([_np532.linspace(100, 200, 250), _np532.linspace(200, 130, 50),
                                           _np532.linspace(130, 125, 100)]), index=_d532)
_sv532, _ = LB532.salvavita_su(_px532, soglie=(-30, -40), media=50)
_sv532 = {e["soglia"]: e for e in _sv532 or []}
check("v532 il salvavita sul passato: un calo del 35% dal massimo fa uscire la soglia del 30% (calo massimo piu' piccolo di "
      "chi tiene) e non quella del 40% (identica a chi tiene): " + str(_sv532),
      set(_sv532) == {None, -30, -40} and _sv532[-30]["mdd"] > _sv532[None]["mdd"] + 0.02
      and abs(_sv532[-40]["rend"] - _sv532[None]["rend"]) < 1e-6 and _sv532[-40]["uscite"] == 1)

_g532 = _np532.random.RandomState(7)
_rr532 = _np532.concatenate([_g532.normal(0.0005, 0.008, 500), _g532.normal(-0.001, 0.035, 60)])
_rg532, _ = LB532.regimi(_rr532)
check("v532 i regimi: un tratto finale ad alta volatilita' si riconosce come TENSIONE oggi, e la tensione e' il regime "
      "che oscilla di piu': " + str({k: _rg532.get(k) for k in ("tensione_oggi", "quota", "vol")} if _rg532 else None),
      bool(_rg532) and _rg532["tensione_oggi"] > 0.5 and _rg532["vol"][1] > _rg532["vol"][0] and 0 < _rg532["quota"] < 0.5)

_s532 = _lib474[_lib474.find("## 1sexdecies"):_lib474.find("\n## ", _lib474.find("## 1sexdecies") + 1)]
_c532 = _s532[_s532.find("Convenzioni (v240)"):]
_c532 = _c532[:_c532.find("\n\n")]
_num532 = tuple(int(x) for x in re.findall(r"\*\*(\d+)\*\*", _c532))
check("v532 le convenzioni del laboratorio stanno nel libro (§1sexdecies) e coincidono col codice: " + str(_num532),
      _num532 == (LB532.FINESTRA, LB532.STORIA_LUNGA, round((1 - LB532.ALFA) * 100), LB532.ALLENAMENTO, LB532.PROVA)
      + tuple(LB532.QUOTE_DIVERSIFICATE) + tuple(-s for s in LB532.SOGLIE_SALVAVITA)
      + (LB532.MEDIA_RIENTRO, LB532.STATI_REGIME) and ", ".join(LB532.DIVERSIFICANTI) in _c532)

# ═════════ v533 — il laboratorio in tre righe in ogni analisi (CEO, 03/11/2026: «sì») ═════════
_R533, _b533 = LB532.riassunto(_P532, _B532)
_rr533 = LB532.resa_riassunto(_P532, _R533, _L532["adesso"])
check("v533 il riassunto: tre righe — giorni peggiori con chi porta il rischio, regime di SMH e QQQ, volatilita' di adesso "
      "dichiarata come stima — calcolate con le funzioni delle sezioni (v161), e la coda dice chi e' fuori e che non e' "
      "una proiezione: " + " | ".join(_R533),
      len(_R533) == 3 and _b533 == 0 and _R533[0].startswith("giorni peggiori:") and "il primo a portare" in _R533[0]
      and "SMH in tensione" in _R533[1] and "QQQ in tensione" in _R533[1] and "non una previsione" in _R533[2]
      and _rr533.startswith("LABORATORIO IN TRE RIGHE") and "A5" in _rr533 and "predittivo direzionale spento" in _rr533
      and f"{LB532.rischio_base(_P532)[0][0] * 100:.1f}".replace(".", ",") + "%" in _R533[0])
_cm533 = {f: [c[1] for c in _AN528.comandi(f)] for f in ("pre-market", "seduta", "after-hours", "chiuso")}
check("v533 collegamenti: il comando unico esegue le tre righe in ogni fase, PRIMA della sintesi; la scheda ha sezione, "
      "catalogo e voce; il formato lo strumento, la riga della risposta e la chiave; /aggiorna lo nomina fra i passi del "
      "comando; le barre mancanti si leggono da sole, senza rileggere quelle fresche",
      all(["laboratorio.py", "riassunto"] in v and v.index(["laboratorio.py", "riassunto"]) < v.index(["sintesi.py", "--registra"])
          for v in _cm533.values()) and "laboratorio.py" in _AN528.STRUMENTI
      and "laboratorio" in SC.CATALOGO and "laboratorio" in SC.REGISTRO and "laboratorio" in [x[0] for x in SC.SEZIONI]
      and "`[laboratorio]`" in _fmt528 and "`python3 scripts/laboratorio.py riassunto`" in _fmt528
      and "`laboratorio.py` (le tre righe)" in _agg528
      and "mancanti = [tk for tk in nomi if tk not in fresche]" in _srcst528)

# ═════════ v534 — investing.com dai feed RSS pubblici (CEO, 03/11/2026: «ok») ═════════
import brief as _BR534
from datetime import timezone as _utc534
_x534 = ("<rss><channel>"
         "<item><title>Uno</title><pubDate>2026-11-03 13:42:35</pubDate></item>"
         "<item><title>Due</title><pubDate>Tue, 03 Nov 2026 08:00:00 -0500</pubDate></item>"
         "<item><title>Tre</title><pubDate>ieri sera</pubDate></item>"
         "</channel></rss>")
_v534 = {v["titolo"]: v["quando"] for v in _BR534._voci_rss(_x534, "prova")}
check("v534 i feed: la data senza fuso di investing.com si legge in UTC, la data RFC 822 degli altri feed resta letta col "
      "suo fuso, una data illeggibile resta un'assenza (v406) e non diventa «adesso»: " + str(_v534),
      _v534.get("Uno") is not None and _v534["Uno"].isoformat() == "2026-11-03T13:42:35+00:00"
      and _v534.get("Due") is not None and _v534["Due"].astimezone(_utc534.utc).isoformat() == "2026-11-03T13:00:00+00:00"
      and "Tre" in _v534 and _v534["Tre"] is None
      and any("investing.com" in u for _n, u, _g in _BR534.NEWS_MACRO))

# ═════════ v535 — la fondazione del sistema previsionale: l'affidabilita' misurata (CEO, 03/11/2026) ═════════
import affidabilita as _AF535
for _n535, _e535, _d535 in _AF535.verifiche():
    check("v535 affidabilita': " + _n535, bool(_e535), _d535)

# ═════════ v536 — il sistema previsionale: i moduli dello sciame e il loro collegamento (CEO, 03/11/2026) ═════════
import importlib as _il536
import types as _ty536
for _m536 in ("previsioni_titoli", "previsioni_opzioni", "previsioni_portafoglio", "previsioni_macro",
              "mercati_previsione", "registro_previsioni"):
    try:
        _v536 = _il536.import_module(_m536).verifiche()
    except Exception as _e536:  # noqa: BLE001 — un modulo che non si importa cade col suo nome (v407)
        _v536 = [("si importa e si prova", False, f"{type(_e536).__name__}: {str(_e536)[:120]}")]
    for _n536, _x536, _d536 in _v536:
        check(f"v536 {_m536}: {_n536}", bool(_x536), str(_d536)[:300])

import previsioni as _PV536
from datetime import datetime as _dtv536, timezone as _tzv536


def _finto536(nome):
    """Un modulo finto: i titoli rispondono con un record, le opzioni vanno in errore, il registro non c'e'."""
    if nome == "previsioni_titoli":
        _AF = _il536.import_module("affidabilita")
        m = _ty536.SimpleNamespace()
        m.calibrazione = lambda B, adesso=None, veicoli=None, **k: {}
        m.previsioni_oggi = lambda B, posiz, adesso: [_AF.previsione(
            "titoli", "AAA", "AAA sopra 100 fra 20 sedute", 0.6, "casi_simili",
            _AF.evento_prezzo("AAA", "chiude_sopra", 100.0, "2026-11-02", 20), base=0.55, n=300,
            scritto="2026-11-03T10:00+00:00")]
        m.resa = lambda prev, cal: ["AAA sopra 100 fra 20 sedute: 60%"]
        return m
    if nome == "previsioni_opzioni":
        m = _ty536.SimpleNamespace()
        m.calibrazione_lognormale = lambda B, adesso=None, **k: (_ for _ in ()).throw(RuntimeError("catena assente"))
        return m
    raise ImportError(f"{nome} assente nella prova")


_pg536 = _PV536.pagina(B={}, posiz={"AAA": {"tk": "AAA", "qta": 1, "pmc": 90.0, "valuta": "USD"}},
                       adesso=_dtv536(2026, 11, 3, 10, 0, tzinfo=_tzv536.utc), rete=False,
                       moduli=("previsioni_titoli", "previsioni_opzioni", "previsioni_macro"), importa=_finto536)
_rs536 = _PV536.resa(_pg536)
_st536 = {e["modulo"]: e["stato"] for e in _pg536["esiti"]}
check("v536 l'orchestratore: un modulo in errore e uno che non si importa si DICHIARANO col perche' e non spengono gli "
      "altri (v389); il registro che manca si dice; la resa apre con l'eccezione alla regola 1 e i metodi affiancati: "
      + str(_st536),
      _st536 == {"previsioni_titoli": "letto", "previsioni_opzioni": "non eseguito", "previsioni_macro": "non eseguito"}
      and _pg536["n_oggi"] == 1 and _pg536["registro"] is None and "registro non eseguito" in (_pg536["perche_registro"] or "")
      and "catena assente" in _rs536 and "assente nella prova" in _rs536 and "⚠ NON ESEGUITO" in _rs536
      and "eccezione MISURATA alla regola 1" in _rs536 and "mai mediati (v200)" in _rs536
      and _rs536.startswith("PREVISIONI (v536)"))

# la cadenza del registro: un mercato esterno una volta sola; un metodo proprio una fotografia ogni CADENZA sedute
_AFc536 = _il536.import_module("affidabilita")
def _r536(giorno, metodo, chiave):
    p = _AFc536.previsione("titoli", "AAA", chiave, 0.5, metodo, {}, scritto=f"{giorno}T10:00+00:00")
    return dict(p, chiave=chiave)
_Bq536 = {"QQQ": [{"t": f"2026-10-{d:02d}"} for d in range(1, 32)] + [{"t": f"2026-11-{d:02d}"} for d in range(1, 7)]}
_es536 = [_r536("2026-10-20", "casi_simili", "x"), _r536("2026-10-01", "polymarket", "m1")]
_ok536, _sa536 = _PV536.da_registrare([_r536("2026-11-06", "casi_simili", "y"), _r536("2026-11-06", "polymarket", "m1"),
                                        _r536("2026-11-06", "polymarket", "m2"), _r536("2026-11-06", "lognormale", "z")],
                                       _es536, _Bq536)
_ok536b, _ = _PV536.da_registrare([_r536("2026-11-06", "casi_simili", "y")], [_r536("2026-09-01", "casi_simili", "x")], _Bq536)
check("v536 la cadenza del registro: il mercato gia' visto non rientra, quello nuovo si'; un metodo proprio fotografato "
      "meno di 20 sedute fa aspetta, uno mai fotografato entra, uno fotografato oltre 20 sedute fa rientra: " + str(_sa536),
      sorted((p["metodo"], p["chiave"]) for p in _ok536) == [("lognormale", "z"), ("polymarket", "m2")]
      and sum(_sa536.values()) == 2 and len(_ok536b) == 1)

_cm536 = {f: [c[1] for c in _AN528.comandi(f)] for f in ("pre-market", "seduta", "after-hours", "chiuso")}
_cl536 = (Path(__file__).resolve().parent.parent / "CLAUDE.md").read_text(encoding="utf-8")
_ag536 = (Path(__file__).resolve().parent.parent / ".claude" / "commands" / "aggiorna.md").read_text(encoding="utf-8")
check("v536 collegamenti: il comando unico esegue le previsioni in ogni fase PRIMA della sintesi e committa il registro "
      "dal vivo; la scheda ha sezione, catalogo e voce; il formato lo strumento e la chiave; /aggiorna dichiara ogni modulo "
      "nuovo; CLAUDE.md porta l'eccezione alla regola 1",
      all(["previsioni.py", "pagina"] in v and v.index(["previsioni.py", "pagina"]) < v.index(["sintesi.py", "--registra"])
          for v in _cm536.values()) and "previsioni.py" in _AN528.STRUMENTI
      and any(p.name == "previsioni.jsonl" for p in _AN528.MEMORIE)
      and "previsioni" in SC.CATALOGO and "previsioni" in SC.REGISTRO and "previsioni" in [x[0] for x in SC.SEZIONI]
      and "`[previsioni]`" in _fmt528 and "`python3 scripts/previsioni.py pagina`" in _fmt528
      and all(f"`scripts/{n}` resta **fuori**" in _ag536 for n in (
          "previsioni.py", "previsioni_titoli.py", "previsioni_opzioni.py", "previsioni_portafoglio.py",
          "previsioni_macro.py", "mercati_previsione.py", "registro_previsioni.py", "affidabilita.py"))
      and "**Eccezione misurata (03/11/2026)**" in _cl536)

_s536 = _lib474[_lib474.find("## 1septdecies"):_lib474.find("\n## ", _lib474.find("## 1septdecies") + 1)]
_c536 = _s536[_s536.find("Convenzioni comuni (v240)"):]
_c536 = _c536[:_c536.find("\n\n")]
_nn536 = tuple(int(x) for x in re.findall(r"\*\*(\d+)\*\*", _c536))
check("v536 le convenzioni comuni delle previsioni stanno nel libro (§1septdecies) e coincidono con affidabilita.py: "
      + str(_nn536),
      _nn536 == (round(_AF535.LARGHEZZA_FASCIA * 100), 95, _AF535.MIN_FASCIA, _AF535.MIN_VALUTAZIONE, _PV536.CADENZA)
      and abs(_AF535.Z - 1.96) < 1e-9)

# ═════════ v537 — i rilievi del revisore avversario sul sistema previsionale (06/11/2026) ═════════
import previsioni_portafoglio as _PP537, mercati_previsione as _MP537, registro_previsioni as _RP537
check("v537 rilievo 1: la base del portafoglio sta sullo STESSO dominio dei casi (almeno 10% sotto il massimo; il calo non "
      "ancora oltre la soglia) — un giorno a -5% non entra nella base di chi e' a -26%",
      not _PP537._nel_dominio("torna", -0.05) and _PP537._nel_dominio("torna", -0.15)
      and not _PP537._nel_dominio("calo", -0.35) and _PP537._nel_dominio("calo", -0.20))
_righe537 = ([{"p": {"1": 0.5, "7": 0.5, "30": 0.5}, "avverato": i % 2 == 0,
               "scadenza": "2026-01-01", "chiuso": "2026-01-01"} for i in range(30)]
             + [{"p": {"1": 0.01, "7": 0.5, "30": 0.99}, "avverato": False,
                 "scadenza": "2026-06-01", "chiuso": "2026-06-01"},
                {"p": {"1": 0.60, "7": 0.6, "30": 0.60}, "avverato": True,
                 "scadenza": "2026-06-01", "chiuso": "2026-06-01"}])
_cal537 = _MP537.calibra(_righe537)
check("v537 rilievo 2: la calibrazione di Polymarket conta solo i prezzi nella banda dei mercati mostrati (3-97%): un "
      "mercato gia' deciso (1%, 99%) non entra nella misura",
      _cal537["1"]["valutazione"]["n"] == 1 and _cal537["7"]["valutazione"]["n"] == 2
      and _cal537["30"]["valutazione"]["n"] == 1)
_fm537 = _ty536.ModuleType("previsioni_macro")
_fm537.storia = lambda rete=True, adesso=None: {"VIXCLS": "storia di prova"}
_fm537.risolvi_serie = lambda ris, storia: True if storia else None
_vecchio537 = sys.modules.get("previsioni_macro")
sys.modules["previsioni_macro"] = _fm537
try:
    _ris537 = _RP537._risolutori(_dtv536(2026, 11, 6, 22, 0, tzinfo=_tzv536.utc), {}, False, None, None)["serie"](
        {"genere": "serie", "serie": "VIXCLS"}, {"extra": {}})
finally:
    if _vecchio537 is not None:
        sys.modules["previsioni_macro"] = _vecchio537
    else:
        sys.modules.pop("previsioni_macro", None)
check("v537 rilievo 3: senza storia passata il registro la CARICA dal modulo macro e risolve (prima restava aperta per "
      "sempre: «ce l'ha e non lo passa», v406): " + str(_ris537),
      _ris537 is True or (isinstance(_ris537, dict) and _ris537.get("esito") is True)
      or (isinstance(_ris537, tuple) and _ris537[0] is True))
check("v537 rilievo 10: le fasce senza errore di virgola mobile — 0,3 sta nella fascia 30-40%, 0,7 nella 70-80%",
      _AF535.fascia(0.3) == 3 and _AF535.fascia(0.7) == 7 and _AF535.fascia(0.6) == 6 and _AF535.fascia(1.0) == 9
      and _AF535.fascia(0.29999) == 2)

# ═════════ v538 — si registra solo a mercato chiuso, con la seduta appena chiusa nei dati (06/11/2026) ═════════
def _prova538(PV):
    """La strada vera di pagina() con un registro finto che conta le chiamate: (esito, dettaglio)."""
    chiamate = []
    def _fin(nome):
        if nome == "registro_previsioni":
            m = _ty536.SimpleNamespace()
            m.leggi = lambda **k: {"righe": []}
            m.registra = lambda nuove, adesso, B=None, **k: chiamate.append(len(nuove)) or {"nuove": len(nuove),
                                                                                             "gia_presenti": 0}
            m.risolvi_scadute = lambda B, adesso, rete=False, **k: {"risolte": []}
            m.bilancio = lambda **k: {}
            m.n_previsioni = lambda prev: {}
            m.resa_bilancio = lambda b: []
            m.resa_risolvi = lambda r: []
            return m
        return _finto536(nome)
    pos = {"AAA": {"tk": "AAA", "qta": 1, "pmc": 90.0, "valuta": "USD"}}
    Bv = {"QQQ": [{"t": "2026-11-04"}, {"t": "2026-11-05"}]}
    Bn = {"QQQ": Bv["QQQ"] + [{"t": "2026-11-06"}]}
    u = _tzv536.utc
    esiti = {}
    for nome, B_, ora in (("seduta", Bv, _dtv536(2026, 11, 6, 16, 32, tzinfo=u)),
                          ("dopo, dati vecchi", Bv, _dtv536(2026, 11, 6, 21, 44, tzinfo=u)),
                          ("dopo, dati nuovi", Bn, _dtv536(2026, 11, 6, 21, 44, tzinfo=u)),
                          ("sabato", Bn, _dtv536(2026, 11, 7, 15, 0, tzinfo=u))):
        n0 = len(chiamate)
        pg = PV.pagina(B=B_, posiz=pos, adesso=ora, rete=False, moduli=("previsioni_titoli",), importa=_fin)
        motivi = list(((pg.get("registro") or {}).get("registrate") or {}).get("saltate_cadenza") or {})
        esiti[nome] = (len(chiamate) > n0, motivi)
    ok = (esiti["seduta"][0] is False and any("seduta di New York in corso" in x for x in esiti["seduta"][1])
          and esiti["dopo, dati vecchi"][0] is False
          and any("2026-11-06" in x for x in esiti["dopo, dati vecchi"][1])
          and esiti["dopo, dati nuovi"][0] is True and esiti["sabato"][0] is True
          and PV.mercato_aperto(_dtv536(2026, 11, 6, 14, 29, tzinfo=u)) is False
          and PV.mercato_aperto(_dtv536(2026, 11, 6, 14, 30, tzinfo=u)) is True
          and PV.mercato_aperto(_dtv536(2026, 7, 6, 13, 30, tzinfo=u)) is True
          and PV.ultima_seduta_conclusa(_dtv536(2026, 11, 9, 13, 0, tzinfo=u)) == "2026-11-06")
    return ok, esiti


_ok538, _es538 = _prova538(_PV536)
check("v538 si registra solo a mercato chiuso: in seduta, e dopo la chiusura finche' le barre non contengono la seduta "
      "appena chiusa, il registro NON scrive e dice perche'; con la seduta nei dati, e di sabato, scrive; l'apertura delle "
      "9:30 di New York segue l'ora legale (zoneinfo, v470): " + str(_es538), _ok538)

# ═════════ v539 — il giudizio alla cieca: il pregiudizio del conflitto misurato (07/11/2026) ═════════
_CI539 = _il536.import_module("cieca")
from datetime import datetime as _dt539, timezone as _tz539, date as _d539, timedelta as _td539


def _riga539(tk, c, m50, m200, y, v, ora, su, giu, auto, mesi):
    return {"tk": tk, "peso": 12.34, "carico": {"pct": 688.0},
            "prove": {"tendenza": {"stato": "rotta", "chiusura": c, "sma50": m50, "sma200": m200},
                      "ricavi": {"yoy": y, "trim": "2026-08-31"}, "stime": {"var": v, "ora": ora},
                      "revisioni": {"su": su, "giu": giu}, "bilancio": {"autofinanzia": auto, "mesi": mesi}}}


_R539 = [_riga539("NVDA", 187.45, 180, 170, 60, 12, 4, 10, 1, True, None),
         _riga539("CRWV", 46.34, 75.6, 90.2, 112, -31, -4.7, 2, 6, False, 3.2),
         _riga539("ZZZQ", 50.0, 49, 48, 5, 3, 1, 1, 1, True, None)]
_dir539 = tempfile.mkdtemp()
_kp539, _dp539 = os.path.join(_dir539, "chiave.json"), os.path.join(_dir539, "diario.jsonl")
_ora539 = _dt539(2026, 11, 7, 9, 0, tzinfo=_tz539.utc)
_k539, _n539 = _CI539.apri_giro(_R539, {"CRWV": ["azioni +30,1% in un anno"]}, _ora539, "2026-11-06", chiave_p=_kp539)
_txt539 = _CI539.resa_schede(_k539, _n539, [])
_k539b, _n539b = _CI539.apri_giro(list(reversed(_R539)), {}, _ora539, "2026-11-06", chiave_p=_kp539)
_sv539a = _CI539.svela(_ora539, _kp539, _dp539)
for _l539 in sorted(_k539["chiave"]):
    _CI539.giudica(_l539, "guardare", "prova", _ora539, _kp539, _dp539)
_g539 = _CI539.giudica(sorted(_k539["chiave"])[0], "preoccupa", "prova", _ora539, _kp539, _dp539)
_CI539.col_nome("NVDA", "tranquillo", "prova", _ora539, _kp539, _dp539)
_CI539.col_nome("CRWV", "preoccupa", "prova", _ora539, _kp539, _dp539)
_sv539b = _CI539.svela(_ora539, _kp539, _dp539)
_sc539 = _CI539.bilancio(_CI539.leggi_diario(_dp539))["scarti"]
check("v539 il giudizio alla cieca: la scheda non nomina il titolo (ne' ticker, ne' prezzo, ne' peso, ne' carico, ne' "
      "trimestre fiscale); il giro aperto si ristampa uguale; si svela solo a giro completo; un verdetto cieco non si "
      "corregge; lo scarto col nome meno cieco va al gruppo giusto (+1 sugli investitori di Anthropic, -1 sui clienti "
      "di OpenAI): " + str({g: v.get("media") for g, v in _sc539.items()}),
      not any(x in _txt539 for x in ("NVDA", "CRWV", "ZZZQ", "187", "46,34", "12,34", "688", "2026-08-31"))
      and "SOCIETA' A" in _txt539 and "diluizione forte" in _txt539
      and _k539b["chiave"] == _k539["chiave"] and _n539b is False
      and _sv539a[0] is False and _g539[0] is False and _sv539b[0] is True
      and (_sc539.get("investitori di Anthropic") or {}).get("media") == 1
      and (_sc539.get("clienti di OpenAI") or {}).get("media") == -1
      and "nessun conflitto" not in _sc539
      and "non ancora misurabile" in (_sc539.get("clienti di OpenAI") or {}).get("giudizio", ""))

_gg539 = [(_d539(2026, 11, 6) + _td539(days=i)).isoformat() for i in range(70)]
_bb539 = {"QQQ": [{"t": g, "c": 100.0} for g in _gg539],
          "NVDA": [{"t": g, "c": 100.0 + i} for i, g in enumerate(_gg539)],
          "CRWV": [{"t": g, "c": 100.0 - i * 0.5} for i, g in enumerate(_gg539)]}
_cp539 = _CI539.appaiati(_CI539.leggi_diario(_dp539))
_e539, _at539 = _CI539.esiti(_cp539, _bb539)
_e539c, _at539c = _CI539.esiti(_cp539, {k: v[:30] for k, v in _bb539.items()})
check("v539 chi ha visto giusto: dopo 60 sedute contro QQQ (date allineate per data) «preoccupa» e' giusto se il nome fa "
      "peggio, «tranquillo» se fa meglio, «guardare» non si conta; senza l'orizzonte il caso aspetta e si dice: "
      + str(_e539),
      (_e539.get("investitori di Anthropic") or {}).get("col_nome") == [1, 1]
      and (_e539.get("clienti di OpenAI") or {}).get("col_nome") == [1, 1]
      and (_e539.get("investitori di Anthropic") or {}).get("cieco") == [0, 0]
      and _at539 == 1 and _e539c == {} and _at539c == 3)

_r6539 = _cl536[_cl536.find("6. **Conflitti d'interessi"):]
_r6539 = _r6539[:_r6539.find("\n7. ")]
_ma539 = re.search(r"([A-Z]{2,5}(?:, [A-Z]{2,5})*) sono investitori di Anthropic", _r6539)
_mo539 = re.search(r"([A-Z]{2,5}(?:, [A-Z]{2,5})*) clienti di OpenAI", _r6539)
check("v539 i gruppi di conflitto della cieca sono quelli di CLAUDE.md, istruzione 6 (riletti da li'), e xAI c'e'",
      bool(_ma539) and bool(_mo539)
      and set(_ma539.group(1).split(", ")) == set(_CI539.GRUPPI.get("investitori di Anthropic") or ())
      and set(_mo539.group(1).split(", ")) == set(_CI539.GRUPPI.get("clienti di OpenAI") or ())
      and "SpaceX possiede xAI" in _r6539 and "xAI (SpaceX)" in _CI539.GRUPPI)

_s539 = _lib474[_lib474.find("## 1octodecies"):_lib474.find("\n## ", _lib474.find("## 1octodecies") + 1)]
_c539 = _s539[_s539.find("Convenzioni (v240)"):]
_c539 = _c539[:_c539.find("\n\n")]
_nn539 = tuple(float(x.replace(",", ".")) for x in re.findall(r"\*\*(\d+(?:,\d+)?)\*\*", _c539))
check("v539 le convenzioni del giudizio alla cieca stanno nel libro (§1octodecies) e coincidono con cieca.py: "
      + str(_nn539),
      _nn539 == (float(_CI539.ORIZZONTE), float(_CI539.MIN_CASI), float(_CI539.SOGLIA_SCARTO)))

_pr539 = subprocess.run([sys.executable, str(Path(__file__).resolve().parent / "cieca.py"), "bilancio"],
                        capture_output=True, text=True, timeout=120)
check("v539 collegamenti: il comando unico esegue il bilancio della cieca in ogni fase PRIMA della sintesi e committa il "
      "diario; la scheda ha sezione, catalogo e voce; il formato lo strumento e la chiave; /aggiorna lo dichiara fuori; "
      "CLAUDE.md lo porta accanto ai conflitti; la strada vera del bilancio esce 0 col suo titolo",
      all(["cieca.py", "bilancio"] in v and v.index(["cieca.py", "bilancio"]) < v.index(["sintesi.py", "--registra"])
          for v in _cm536.values()) and "cieca.py" in _AN528.STRUMENTI
      and any(p.name == "giudizi_ciechi.jsonl" for p in _AN528.MEMORIE)
      and "cieca" in SC.CATALOGO and "cieca" in SC.REGISTRO and "cieca" in [x[0] for x in SC.SEZIONI]
      and "`[cieca]`" in _fmt528 and "`python3 scripts/cieca.py bilancio`" in _fmt528
      and "`scripts/cieca.py` resta **fuori**" in _ag536 and "`cieca.py`" in _r6539
      and _pr539.returncode == 0 and _pr539.stdout.startswith("GIUDIZIO ALLA CIECA (v539)"))

# ═════════ v540 — il comitato: le tesi di ogni posizione e i comandi (08/11/2026) ═════════
_TE540 = _il536.import_module("tesi")
_BR540 = _il536.import_module("brief")
_lib540f = ("intro\n## 1novodecies. LE TESI\n\n### AAA — ⚠ prova\n- perché: prova\n"
            "- deve essere vero: (1) ricavi sopra +30% {ricavi>=30}; (2) revisioni a favore {revisioni}; (3) ai conti, la guida tiene\n"
            "- romperebbe: (1) uno; (2) due; (3) tre\n- verdetto (08/11/2026): TIENI — prova\n\n### BTP-X\n- perché: obbligazione\n"
            "- deve essere vero: (1) uno; (2) due; (3) tre\n- romperebbe: (1) uno; (2) due; (3) tre\n"
            "- verdetto (08/11/2026): TIENI\n\n## 2. ALTRO\n\n### ZZZ\n- deve essere vero: (1) uno {ricavi>=1}\n")
_t540 = _TE540.leggi_tesi(_lib540f)
_c540 = _TE540.controlla(_t540, [{"tk": "AAA", "prove": {"ricavi": {"yoy": 45.0}, "revisioni": {"su": 2, "giu": 6}}}])
_r540 = _TE540.resa(_t540, _c540, ["AAA", "BTP-X", "CCC"])
_rb540 = [x for x in _r540.splitlines() if "BTP-X:" in x]
check("v540 le tesi: si leggono SOLO dalla loro sezione, tre condizioni e tre segnali col verdetto datato; la condizione "
      "con l'etichetta si misura (rispettata o violata, e la violata si nomina col suo valore), quella senza si dice «da "
      "leggere ai conti», quella senza dato «non misurata»; la posizione senza tesi si nomina; un'obbligazione senza "
      "condizioni misurabili non grida «nessuna prova»: " + str([x[1] for x in (_c540.get("AAA") or {}).get("condizioni", [])]),
      set(_t540) == {"AAA", "BTP-X"}
      and len(_t540["AAA"]["condizioni"]) == 3 and len(_t540["AAA"]["segnali"]) == 3
      and (_t540["AAA"]["verdetto"] or "").startswith("TIENI")
      and [x[1] for x in (_c540.get("AAA") or {}).get("condizioni", [])] == ["rispettata", "violata", "da leggere ai conti"]
      and (_c540.get("AAA") or {}).get("violate") == [2]
      and "VIOLATA la 2 (revisioni 2 in su, 6 in giu')" in _r540 and "SENZA tesi: CCC" in _r540
      and len(_rb540) == 1 and "nessuna condizione misurabile" in _rb540[0] and "nessuna prova" not in _rb540[0]
      and "AAA: condizioni NON misurate in questo giro" in _TE540.resa(_t540, _TE540.controlla(_t540, []), ["AAA"])
      and _TE540.valuta("x {cassa>=24}", {"bilancio": {"autofinanzia": True}})[0] == "rispettata"
      and _TE540.valuta("x {cassa>=24}", {"bilancio": {"autofinanzia": False, "mesi": 3.2}})[0] == "violata"
      and _TE540.valuta("x {stime>=-10}", {})[0] == "non misurata"
      and _TE540.valuta("x {stime>=-10}", {"stime": {"var": -10.0}})[0] == "rispettata"
      and _TE540.valuta("x {tendenza}", {"tendenza": {"verso": "contro"}})[0] == "violata")

_pos540 = _BR540.leggi_libro()[0]
_tr540 = _TE540.leggi_tesi(_lib474)
_senza540 = [p["tk"] for p in _pos540 if p["tk"] not in _tr540]
check("v540 ogni posizione del libro ha la sua tesi in §1novodecies (3 condizioni, 3 segnali, il verdetto); ogni azione "
      "(in dollari) ha almeno una condizione che il sistema misura: senza tesi " + str(_senza540),
      bool(_pos540) and not _senza540
      and all(len(_tr540[p["tk"]]["condizioni"]) == 3 and len(_tr540[p["tk"]]["segnali"]) == 3
              and bool(_tr540[p["tk"]]["verdetto"]) for p in _pos540)
      and all(any(_TE540.ETICHETTA.search(x) for x in _tr540[p["tk"]]["condizioni"])
              for p in _pos540 if p.get("valuta") == "USD"))

_pr540 = subprocess.run([sys.executable, str(Path(__file__).resolve().parent / "tesi.py")],
                        capture_output=True, text=True, timeout=120)
check("v540 collegamenti: il comando unico esegue le tesi in ogni fase PRIMA della sintesi; la scheda ha sezione, "
      "catalogo e voce; il formato porta lo strumento, la chiave e i sette comandi del comitato con le quattro voci; "
      "/aggiorna lo dichiara fuori; CLAUDE.md porta il comitato; la strada vera esce 0 col suo titolo",
      all(["tesi.py"] in v and v.index(["tesi.py"]) < v.index(["sintesi.py", "--registra"]) for v in _cm536.values())
      and "tesi.py" in _AN528.STRUMENTI and "tesi.py" in _AN528.POI   # v541: legge il giro, quindi gira DOPO il giro
      and "tesi" in SC.CATALOGO and "tesi" in SC.REGISTRO and "tesi" in [x[0] for x in SC.SEZIONI]
      and "`[tesi]`" in _fmt528 and "`python3 scripts/tesi.py`" in _fmt528
      and all(f"**{c}" in _fmt528 for c in ("SETTIMANA", "CONTI", "COMPRO", "VENDO", "PANICO", "DIVERSIFICA", "TRIMESTRE"))
      and all(v in " ".join(_fmt528.split()) for v in ("**ANALISTA**", "**RISK MANAGER**", "**AVVOCATO DEL DIAVOLO**",
                                                       "**SEGRETARIO**"))
      and "`scripts/tesi.py` resta **fuori**" in _ag536 and "**Il comitato (v540)**" in _cl536
      and _pr540.returncode == 0 and _pr540.stdout.startswith("TESI (v540)"))

# ═════════ v542 — le riserve: nessuna famiglia di dati dipende da un solo fornitore (11/11/2026) ═════════
_RIS542 = _il536.import_module("riserve")
import urllib.error as _ue542
from datetime import datetime as _dt542, timezone as _tz542, timedelta as _td542


def _rss542(titoli):
    return ("<rss><channel>" + "".join(
        f"<item><title>{t}</title><pubDate>Tue, 10 Nov 2026 12:00:00 GMT</pubDate><link>x</link></item>" for t in titoli)
        + "</channel></rss>").encode()


def _http542(url, timeout=20):
    """Nasdaq rifiuta tutti; Yahoo serve solo AAA; Google News risponde solo alla ricerca di «Gamma»."""
    if "nasdaq.com" in url:
        raise _ue542.HTTPError(url, 403, "Forbidden", None, None)
    if "yahoo.com" in url:
        if "s=AAA" in url:
            return _rss542(["Notizia Yahoo su AAA"])
        raise _ue542.HTTPError(url, 429, "Too Many Requests", None, None)
    if "news.google.com" in url and "Gamma" in url:
        return _rss542(["Gamma firma un contratto - Fonte", "Un'altra societa' cresce - Fonte", "Perche' CCCX sale - Fonte"])
    raise OSError("fonte spenta nella prova")


_oggi542 = _dt542.now(_tz542.utc).date()
_gg542 = [g.isoformat() for g in (_oggi542 + _td542(days=i) for i in range(10)) if g.weekday() < 5]
_dati542 = {
    "watchlist": [{"ticker": "CCCX", "name": "Gamma Corp, Inc."}, {"ticker": "BBB", "name": "Beta Holdings"},
                  {"ticker": "DDD", "earnings_date": _gg542[4]}, {"ticker": "EEE", "earnings_date": _gg542[1]}],
    "news_titoli": {"per_titolo": {"BBB": [{"titolo": "Notizia della pipeline su BBB", "fonte": "Nasdaq",
                                            "quando": "2026-11-10T19:49:21Z", "url": "u"}]},
                    "senza_notizie": [], "letto_il": "2026-11-10T20:08:54Z"},
    "macro": {"sec_calendario": {"per_titolo": {
        "AAA": {"ultimo_deposito": "2026-11-03", "n_depositi": 9, "cadenza_gg": 91},
        "BBB": {"ultimo_deposito": "2026-11-05", "n_depositi": 9, "cadenza_gg": 91},
        "FFF": {"ultimo_deposito": "2026-10-02", "n_depositi": 40, "cadenza_irregolare_gg": 26}}}}}
_vh542 = brief.http
try:
    brief.http = _http542
    _na542 = brief.news_titolo("AAA", riserve=True, dati=_dati542)
    _nb542 = brief.news_titolo("BBB", riserve=True, dati=_dati542)
    _nc542 = brief.news_titolo("CCCX", riserve=True, dati=_dati542)
    _nd542 = brief.news_titolo("DDD", riserve=True, dati=_dati542)
    _sv542 = brief.serviti_da(["AAA", "BBB", "CCCX", "DDD"])
    _ns542 = brief.news_titolo("BBB")                       # come la suite: le riserve sono spente
finally:
    brief.http = _vh542
check("v542 le notizie per titolo: la fonte che rifiuta non si ritenta, si passa alla successiva (Nasdaq 403 → Yahoo), poi "
      "alle riserve — la pipeline col suo orario e Google News cercato per nome, dove entra solo il titolo che porta il "
      "nome o il ticker; ogni voce dice chi l'ha servita; chi non ha nessuna strada resta NON letto con l'errore della "
      "prima fonte; nelle suite le riserve sono spente: " + str(sorted(_sv542)),
      _na542[1] == "ok" and [v["fonte"] for v in _na542[2]] == ["Yahoo Finance[AAA]"]
      and _nb542[1] == "ok" and [v["fonte"] for v in _nb542[2]] == ["pipeline · Nasdaq[BBB]"]
      and _nc542[1] == "ok" and sorted(v["titolo"] for v in _nc542[2]) == ["Gamma firma un contratto - Fonte",
                                                                             "Perche' CCCX sale - Fonte"]
      and all(v["fonte"] == "Google News «Gamma»" and v["tk"] == "CCCX" for v in _nc542[2])
      and _nd542 == ("DDD", "HTTP 403", []) and _ns542[1] == "HTTP 403" and _ns542[2] == []
      and any(k.startswith("Yahoo Finance — Nasdaq: HTTP 403") and v == ["AAA"] for k, v in _sv542.items())
      and any("pipeline (run del 10/11 21:08)" in k and v == ["BBB"] for k, v in _sv542.items())
      and any("Google News (ricerca per nome)" in k and v == ["CCCX"] for k, v in _sv542.items())
      and not any("DDD" in v for v in _sv542.values()) and _RIS542.attive() is False)

_mem542 = os.path.join(tempfile.mkdtemp(), "riserva_conti.json")
_RIS542.ricorda_calendario([], [{"tk": "CCC", "data": _gg542[3], "quando": "time-pre-market", "eps_atteso": "$2.00",
                                 "trimestre": None},
                                {"tk": "ZZZ", "data": _gg542[1], "quando": "", "eps_atteso": None, "trimestre": None}],
                           {"CCC", "ZZZ"}, "2026-11-08T08:41:00Z", "sessione", _mem542)
_vtg542, _vcd542 = brief._trim_giorno, brief.leggi_conti_dichiarati
try:
    brief._trim_giorno = lambda g: ((g, [{"symbol": "AAA", "time": "time-after-hours", "epsForecast": "$0.50",
                                          "fiscalQuarterEnding": "Sep/2026"}], None) if g == _gg542[0]
                                    else (g, [], None) if g == _gg542[1] else (g, None, "HTTP Error 403: Forbidden"))
    brief.leggi_conti_dichiarati = lambda *a, **k: []
    _cal542 = brief.calendario_trimestrali(["AAA", "CCC", "DDD", "EEE", "ZZZ"], giorni=10, riserve=True,
                                           dati=_dati542, memoria=_mem542)
    _cs542 = brief.calendario_trimestrali(["AAA", "CCC", "DDD", "EEE", "ZZZ"], giorni=10)   # come la suite
finally:
    brief._trim_giorno, brief.leggi_conti_dichiarati = _vtg542, _vcd542
_ca542 = {x["tk"]: x for x in _cal542["attesi"]}
_mm542 = _RIS542.leggi_memoria(_mem542)["calendario"]
check("v542 il calendario dei conti: le date dei giorni che Nasdaq non da' alla sessione arrivano dall'ultima lettura "
      "riuscita (datata) e in fondo dalla stima di Yahoo — solo in un giorno NON letto; una data che la fonte non "
      "dichiara piu' nel giorno letto esce dalla memoria; i giorni restano «non letti» e la riserva dice chi ha "
      "servito; nelle suite le riserve sono spente: "
      + str({k: v.get("riserva") for k, v in sorted(_ca542.items())}),
      sorted(_ca542) == ["AAA", "CCC", "DDD"]
      and _ca542["AAA"].get("riserva") is None and _ca542["AAA"]["fonte"] == "calendario Nasdaq"
      and _ca542["CCC"].get("riserva") == "memoria" and "08/11 09:41" in _ca542["CCC"]["fonte"]
      and _ca542["CCC"]["orario"] == brief.orario_trimestrale("time-pre-market")
      and _ca542["DDD"].get("riserva") == "stima" and _ca542["DDD"].get("stima") is True
      and "STIMA" in _ca542["DDD"]["fonte"]
      and _cal542["giorni_non_letti"] == _gg542[2:]
      and (_cal542.get("riserva") or {}) == {"da_memoria": ["CCC"], "stime": ["DDD"]}
      and sorted(_mm542) == ["AAA", "CCC"] and _mm542["AAA"]["via"] == "sessione"
      and sorted(x["tk"] for x in _cs542["attesi"]) == ["AAA"] and _cs542.get("riserva") is None
      and "STIMA" in NL._da_emittente({"fonte": "x", "riserva": "stima"})
      and NL._da_emittente({"fonte": "dichiarata dall'emittente: 6-K"}) == ", dichiarata dall'emittente"
      and NL._da_emittente({"fonte": "calendario Nasdaq"}) == ""
      and "DDD" in (_RIS542.riga_date(_cal542["attesi"]) or "") and _RIS542.riga_date([_ca542["AAA"]]) is None
      and any("CCC" in x for x in _RIS542.righe_riserva(_cal542["riserva"], _cal542["giorni_non_letti"])))

_RIS542.ricorda_ultime({"BBB": {"stato": "ok", "data": "2026-08-05", "trimestre": "giu 2026", "eps": 0.2,
                                "consenso": 0.1, "sorpresa_pct": 100.0},
                        "GGG": {"stato": "ok", "data": "2026-10-20", "trimestre": "set 2026", "eps": 0.3,
                                "consenso": 0.2, "sorpresa_pct": 50.0}}, "2026-11-08T08:41:00Z", "sessione", _mem542)
_vj542 = brief.jget
try:
    brief.jget = lambda url, timeout=20: (_ for _ in ()).throw(_ue542.HTTPError(url, 403, "Forbidden", None, None))
    _ul542 = brief.ultime_trimestrali(["AAA", "BBB", "CCC", "FFF", "GGG"], riserve=True, dati=_dati542, memoria=_mem542)
    _us542 = brief.ultime_trimestrali(["AAA"])                                                       # come la suite
finally:
    brief.jget = _vj542
check("v542 l'ultima trimestrale: chi Nasdaq non legge qui prende la PIU' RECENTE fra l'ultima lettura riuscita (con "
      "l'utile) e il deposito dei risultati su SEC EDGAR (la sola data, fonte ufficiale); chi deposita anche fuori dal "
      "ciclo lo dice; la voce resta «ok» e porta la fonte; chi non ha nessuna strada resta NON letto: "
      + str({k: (v.get("stato"), v.get("data")) for k, v in _ul542.items()}),
      _ul542["AAA"].get("stato") == "ok" and _ul542["AAA"].get("data") == "2026-11-03"
      and (_ul542["AAA"].get("fonte") or "").startswith("SEC EDGAR") and "03/11/2026" in _ul542["AAA"]["fonte"]
      and _ul542["AAA"].get("eps") is None
      and _ul542["BBB"].get("data") == "2026-11-05" and (_ul542["BBB"].get("fonte") or "").startswith("SEC EDGAR")
      and _ul542["GGG"].get("data") == "2026-10-20" and _ul542["GGG"].get("eps") == 0.3
      and "ultima lettura riuscita" in (_ul542["GGG"].get("fonte") or "") and "08/11 09:41" in _ul542["GGG"]["fonte"]
      and "fuori dal ciclo" in (_ul542["FFF"].get("fonte") or "")
      and str(_ul542["CCC"].get("stato", "")).startswith("NON letto")
      and str(_us542["AAA"].get("stato", "")).startswith("NON letto"))

_src542 = re.sub(r'"\s*\n\s*"', "", Path(UD.__file__).read_text(encoding="utf-8"))
check("v542 collegamenti: i canali per simbolo della sessione sono gli stessi della pipeline; la pipeline NON legge il "
      "calendario per conto della sessione (Nasdaq rifiuta questo lettore anche da li': una riserva vuota non si "
      "pubblica); la memoria dell'ultima lettura si committa; /aggiorna dichiara il modulo",
      all(u in _src542 for _, u in brief.CANALI_NEWS) and len(brief.CANALI_NEWS) >= 2
      and not hasattr(UD, "riserva_conti")
      and any(p.name == "riserva_conti.json" for p in _AN528.MEMORIE)
      and "`scripts/riserve.py` resta **fuori**" in _ag536)

import threading as _th542, contextlib as _cx542, io as _io542, time as _tm542
_cont542 = {"n": 0}


def _carica542(d):
    """Come fonti_titoli.carica: zittisce l'uscita, e ci mette abbastanza da intrecciarsi con un altro thread."""
    _cont542["n"] += 1
    with _cx542.redirect_stdout(_io542.StringIO()):
        _tm542.sleep(0.05)
    return dict(d, caricato=True)


_pd542 = os.path.join(tempfile.mkdtemp(), "data.json")
Path(_pd542).write_text('{"watchlist": []}', encoding="utf-8")
_vft542, _vo542 = sys.modules.get("fonti_titoli"), sys.stdout
_esc542 = []
try:
    sys.modules["fonti_titoli"] = _ty536.SimpleNamespace(carica=_carica542)
    _RIS542._dati_cache.clear()
    _tt542 = [_th542.Thread(target=lambda: _esc542.append(_RIS542.leggi_dati(p=_pd542))) for _ in range(8)]
    for _t542 in _tt542:
        _t542.start()
    for _t542 in _tt542:
        _t542.join()
    _stesso542 = sys.stdout is _vo542
finally:
    sys.stdout = _vo542
    _RIS542._dati_cache.clear()
    if _vft542 is None:
        sys.modules.pop("fonti_titoli", None)
    else:
        sys.modules["fonti_titoli"] = _vft542
check("v542 i dati delle riserve si caricano UNA volta anche da otto thread insieme, e l'uscita standard resta la sua: "
      "l'11/11 il brief e' uscito 0 con l'uscita vuota perche' due redirect intrecciati l'avevano lasciata zittita: "
      + str((_cont542["n"], len(_esc542), _stesso542)),
      _cont542["n"] == 1 and len(_esc542) == 8 and all(x.get("caricato") for x in _esc542) and _stesso542)


# ════════════════════════════════════════════════════════ v543 — le due regole eliminate dal CEO (14/11/2026)
# Il CEO, testuale: «i rami secchi si tagliano dopo il recupero e regola 30% eliminale andiamo in ottica di analisi
# finanziaria non regole rigide». Il salvavita a -30% e la regola dei rami secchi non esistono piu': il calo dal massimo
# resta una MISURA, e nessuna superficie del sistema promette una vendita. Lo stato si costruisce (v429): il calo e'
# quello della fixture v484, passato oltre il livello di riferimento, con un piano calcolato che prima si stampava.
import tesi as _TS543

_lib543 = {"salvavita": dict(_sv5), "piano": dict(_p484), "semaforo": {"colore": "arancione", "accesi": ["prezzo"]}}
_rs543 = "\n".join(SI524.resa(_lib543, {k: SI524._luce("🟡", ["d"], "x") for k, _ in SI524.FAMIGLIE},
                              {c: [] for c in SI524.CASELLE}, ["x"], None, [], [], [], [], None, [], _ad525))
_riga543 = next((r for r in _rs543.splitlines() if "semaforo ARANCIONE" in r), "")
check("v543 la sintesi operativa: nel «libro nel regime» il calo dal massimo e' una misura — col calo passato oltre il "
      "livello di riferimento e un piano calcolato non dice ne' «scatta» ne' quanto si venderebbe; senza misura lo "
      "dichiara: " + _riga543.strip()[:160],
      bool(_sv5["scattato_il"]) and bool(_p484.get("venduto"))
      and "calo dal massimo del 05/10" in _riga543 and "27,27%" in _riga543
      and not [p for p in ("scatta", "vendita di", "imposta", "salvavita") if p in _riga543]
      and "calo dal massimo non misurato" in _rs525v)

_sup543 = {n: _solo_codice_py((Path(NL.__file__).resolve().parent / n).read_text(encoding="utf-8"))
           for n in ("numeri_libro.py", "sintesi.py", "rotazione.py", "previsioni_portafoglio.py", "scheda.py")}
_frasi543 = ("unica vendita automatica", "salvavita scatta", "salvavita è scattato", "salvavita e' gia' scattato",
             "se scattasse", "DA ESEGUIRE", "piano_riduzione\", \"copia")
check("v543 nessuna superficie promette piu' una vendita che scatta: tolti commenti e docstring, i cinque sorgenti che "
      "stampano il calo non portano le frasi della regola eliminata; l'evento delle previsioni e' «il calo dal massimo "
      "arriva a», e la scheda raccoglie il blocco col nome nuovo: "
      + str({n: [f for f in _frasi543 if f in s] for n, s in _sup543.items() if [f for f in _frasi543 if f in s]}),
      not [1 for s in _sup543.values() for f in _frasi543 if f in s]
      and "il calo dal massimo arriva a" in _sup543["previsioni_portafoglio.py"]
      and 'Blocco(r"CALO DAL MASSIMO", "salvavita")' in _sup543["scheda.py"])

_cl543 = (Path(NL.__file__).resolve().parent.parent / "CLAUDE.md").read_text(encoding="utf-8")
_r5_543 = _cl543[_cl543.find("5. **Investimento"):_cl543.find("6. **Conflitti d'interessi")]
_z0_543 = _lib474[_lib474.find("## 0. "):_lib474.find("## 1. ")]
_dm543 = _lib474[_lib474.find("## 1undecies"):_lib474.find("## 1duodecies")]
_td543 = _TS543.leggi_tesi(_lib474)
check("v543 libro e istruzioni dicono la stessa cosa del codice: la regola 5 e il §0 dichiarano eliminati il salvavita e la "
      "regola dei rami secchi (nessuna vendita automatica, decide l'analisi), §1undecies porta la decisione del 14/11 e "
      "non tiene aperta la domanda sul -30%, e nessun verdetto delle tesi cita la regola eliminata: "
      + str([tk for tk, x in _td543.items() if "ramo secco" in (x.get("verdetto") or "")]),
      "nessuna vendita automatica" in _r5_543 and "ELIMINATI" in _r5_543 and "analisi" in _r5_543
      and "unica vendita automatica" not in _r5_543 and "dopo il recupero di tutti" not in _r5_543
      and "14/11/2026 — due regole eliminate" in _z0_543 and "nessuna vendita automatica" in _z0_543
      and "**Decisione del 14/11/2026**" in _dm543 and "| 14/11/2026 | Al −30%" not in _dm543
      and bool(_td543) and not [tk for tk, x in _td543.items() if "ramo secco" in (x.get("verdetto") or "")])

# ════════════════════════════════════════════════════════ v544 — il cambio in OGNI operazione (CEO, 17/11/2026)
# Il CEO, testuale: «rendi strutturale l'analisi tenendo conto sempre del cambio in futuro in caso di vendita o
# acquisto». Lo stato si costruisce (v429): cambio, prezzi, commissione e registro sono della fixture, mai del giorno.
_a544 = NL.cambio_acquisto(100.0, 1.25, 10.0, unita_eur=1000.0, stop=90.0, obiettivo=120.0) or {}
_sc544 = {s["pct"]: s for s in _a544.get("scenari") or []}
_par544 = [s["pareggio"] for s in _a544.get("scenari") or []]
check("v544 l'acquisto in euro: un'unita' da 1.000 € a 100 $ col cambio a 1,25 compra 12 azioni al cambio MENO lo scarto, "
      "il carico per azione porta commissione e scarto, e il pareggio E' il pareggio — venduta li' (commissione e scarto "
      "d'uscita compresi) rende gli euro spesi, un centesimo sotto no — in ogni scenario; un euro piu' forte lo alza; "
      "senza cambio niente conto, e la resa lo dichiara",
      _a544.get("azioni") == 12 and abs(_a544["costo_eur"] - 1210 / (1.25 - NL.SCARTO_CAMBIO)) < 1e-9
      and abs(_a544["carico_eur"] * 12 - _a544["costo_eur"]) < 1e-9 and _a544["carico_eur"] > _a544["nudo_eur"]
      and tuple(s["pct"] for s in _a544["scenari"]) == NL.SCENARI_CAMBIO_PCT and 0 in _sc544
      and all(abs(NL.incasso_eur(12, s["pareggio"], s["fx"], 10.0) - _a544["costo_eur"]) < 1e-6 for s in _a544["scenari"])
      and NL.incasso_eur(12, _sc544[0]["pareggio"] - 0.01, 1.25, 10.0) < _a544["costo_eur"] < NL.incasso_eur(12, _sc544[0]["pareggio"] + 0.01, 1.25, 10.0)
      and _sc544[0]["pareggio"] > 100.0 and _par544 == sorted(_par544) and len(set(_par544)) == len(_par544)
      and _a544["stop"]["eur"] < 0 < _a544["obiettivo"]["eur"] and _a544["un_pct"] < 0
      and NL.cambio_acquisto(100.0, None, 10.0) is None
      and "NON letto" in NL.righe_cambio_acquisto(None, "AAA", 100.0, {})[0])

_op544 = [{"tk": "EEE", "verso": "acquisto", "qta": 10.0, "prezzo": 100.0, "fx": 1.20, "data_testo": "x"}]
_cl544 = NL.cambio_libro(_op544, {"EEE": 10}, {"EEE": 100.0}, 1.0, "BCE", None, commissione_usd=10.0)
_co544 = (_cl544.get("coperte") or [{}])[0]
_v544 = NL.cambio_vendita("EEE", 100.0, 10, _co544, 1.0, 10.0) if _co544.get("carico_eur") else {}
_vm544 = NL.cambio_vendita("EEE", 100.0, 5, _co544, 1.0, 10.0) if _co544.get("carico_eur") else {}
check("v544 la vendita in euro: il risultato e' l'identita' prezzo + cambio + commissione e scarto, e PRIMA dei costi e' "
      "quello del blocco del libro (una derivazione, v161); l'imposta e' sulla plusvalenza in euro al netto dei costi; "
      "comprata con l'euro a 1,20 e venduta a 1,00 il pareggio in euro sta SOTTO il prezzo medio in dollari, e li' la "
      "vendita rende il carico; mezza posizione porta mezzo carico; il blocco del cambio di ogni analisi stampa lo stesso "
      "pareggio per ogni posizione",
      bool(_v544) and abs(_v544["pnl_eur"] - (_v544["effetto_prezzo"] + _v544["effetto_cambio"] + _v544["costi"])) < 1e-9
      and abs((_v544["pnl_eur"] - _v544["costi"]) - _co544["pnl_eur"]) < 1e-9 and _v544["costi"] < 0
      and abs(_v544["imposta"] - _v544["aliquota"] * _v544["pnl_eur"]) < 1e-9 and _v544["pnl_eur"] > 0
      and abs(_v544["pareggio_usd"] - 100.0) < 1e-9 and _v544["pareggio_eur"] < 100.0
      and abs(NL.incasso_eur(10, _v544["pareggio_eur"], 1.0, 10.0) - _v544["carico_eur"]) < 1e-6
      and abs(_co544.get("pareggio_eur", 0) - _v544["pareggio_eur"]) < 1e-9
      and abs(_vm544["carico_eur"] - _v544["carico_eur"] / 2) < 1e-9 and _vm544["di"] == 10
      and "pareggio in euro a " + NL._it(_v544["pareggio_eur"], 2) + " $" in "\n".join(NL.righe_cambio(_cl544)))

_cg544 = {"fx": 1.25, "fonte": "BCE, del 2026-01-02", "anno": None, "commissione_usd": 10.0}
_muto544 = {"fx": None, "fonte": None, "anno": None, "commissione_usd": 10.0}
_s544 = (ST528.prova, ST528.cambio_del_giro, ST528.universo, NL.leggi_operazioni, NL.leggi_conto_broker, ST528.DIARIO)
_o544, _dr544 = {}, []
try:
    ST528.prova = lambda *a, **k: _p528
    ST528.universo = lambda: (["EEE"], {"EEE": {"tk": "EEE", "qta": 10.0, "pmc": 100.0, "valuta": "USD"}})
    NL.leggi_operazioni = lambda *a, **k: _op544
    NL.leggi_conto_broker = lambda *a, **k: None
    ST528.DIARIO = str(Path(tempfile.mkdtemp()) / "diario.jsonl")
    for _nome544, _c544, _argv544 in (("ingresso", _cg544, ["ingresso", "T0", "100", "--registra", "prova"]),
                                      ("ingresso_muto", _muto544, ["ingresso", "T0", "100"]),
                                      ("uscita", _cg544, ["uscita", "EEE", "100"]),
                                      ("uscita_muta", _muto544, ["uscita", "EEE", "100"]),
                                      ("uscita_fuori", _cg544, ["uscita", "ZZZ", "100"])):
        ST528.cambio_del_giro = lambda _c=_c544: _c
        _b544 = io.StringIO()
        try:
            with contextlib.redirect_stdout(_b544):
                _rc544 = ST528.main(_argv544)
        except Exception as _e544:
            _rc544 = "ECCEZIONE " + type(_e544).__name__
        _o544[_nome544] = (_rc544, _b544.getvalue())
    if os.path.exists(ST528.DIARIO):
        _dr544 = [_json.loads(x) for x in open(ST528.DIARIO, encoding="utf-8") if x.strip()]
finally:
    ST528.prova, ST528.cambio_del_giro, ST528.universo, NL.leggi_operazioni, NL.leggi_conto_broker, ST528.DIARIO = _s544
_g544 = lambda n: _o544.get(n, (None, ""))
check("v544 il collegamento, per la strada vera (main): `ingresso` stampa la prova E lo stesso acquisto in euro, e la riga "
      "del diario porta il cambio del giorno; `uscita` stampa la vendita in euro; senza cambio tutti e due lo DICHIARANO "
      "invece di contare con un cambio neutro (v406), e un nome che non e' nel libro esce con 1: "
      + str({k: v[0] for k, v in _o544.items()}),
      _g544("ingresso")[0] == 0 and "PROVA D'INGRESSO" in _g544("ingresso")[1]
      and "IL CAMBIO NELL'ACQUISTO" in _g544("ingresso")[1] and "PAREGGIO IN EURO" in _g544("ingresso")[1]
      and bool(_dr544) and _dr544[-1].get("eurusd") == 1.25 and _dr544[-1].get("intuizione") == "prova"
      and _g544("ingresso_muto")[0] == 0 and "cambio NON letto" in _g544("ingresso_muto")[1]
      and "PAREGGIO IN EURO" not in _g544("ingresso_muto")[1]
      and _g544("uscita")[0] == 0 and "IL CAMBIO NELLA VENDITA" in _g544("uscita")[1] and "IN EURO a " in _g544("uscita")[1]
      and _g544("uscita_muta")[0] == 1 and "cambio NON letto" in _g544("uscita_muta")[1]
      and _g544("uscita_fuori")[0] == 1 and "non e' una posizione" in _g544("uscita_fuori")[1])

_d544 = _lib474[_lib474.find("## 1decies"):_lib474.find("## 1undecies")]
_m544 = re.search(r"[*][*]Scarto di cambio della banca: ([0-9]+,[0-9]+)[*][*]", _d544)
_ms544 = re.search(r"[*][*]Scenari del cambio: ([^*]+)[*][*]", _d544)
_sl544 = tuple(0 if "fermo" in x else int(x.replace("−", "-").replace("%", "").replace("+", "").strip())
               for x in _ms544.group(1).split(",")) if _ms544 else None
_fm544 = (Path(NL.__file__).resolve().parent.parent / "memoria" / "FORMATO_ANALISI.md").read_text(encoding="utf-8")
_vc544 = __import__("scheda").REGISTRO.get("cambio_operazione")
check("v544 libro, formato, catalogo e istruzioni dicono la stessa cosa del codice: lo scarto della banca e gli scenari "
      "sono quelli dichiarati in LIBRO.md §1decies (v240); la richiesta e' nel registro del formato e nel catalogo della "
      "scheda, con un marcatore che vive nel blocco del cambio di ogni analisi; COMPRO, VENDO e le istruzioni nominano "
      "il comando della vendita in euro: " + str((_m544.group(1) if _m544 else None, _sl544)),
      bool(_m544) and abs(NL._num_it(_m544.group(1)) - NL.SCARTO_CAMBIO) < 1e-12 and _sl544 == NL.SCENARI_CAMBIO_PCT
      and "`[cambio_operazione]`" in _fm544 and _vc544 is not None
      and [(m.tipo, m.testo, m.dentro) for m in _vc544.marcatori] == [("cambio", "pareggio in euro", True)]
      and "statistica.py uscita" in _fm544 and "statistica.py uscita" in _cl543 and "v544" in _cl543)


# ═════════ v547 — la pagina delle previsioni sotto i 600 s (CEO, 23/11/2026: «Sistema blocco») ═════════
# Il 14/11 e il 23/11 `previsioni.py pagina` ha superato i 600 s dentro il comando unico, e da solo non finiva in 25
# minuti: il registro interrogava in rete TUTTI gli 815 mercati esterni aperti, uno alla volta, anche i non scaduti, e
# le calibrazioni si rifacevano ogni 24 ore (oltre dieci minuti). Le prove del registro stanno nelle sue verifiche
# (raccolte sopra, v536); qui la pagina, i moduli e le convenzioni. Lo stato si costruisce: date, cache e moduli finti.
import previsioni as _PV547, registro_previsioni as _RP547, previsioni_titoli as _PT547, previsioni_opzioni as _PO547
import previsioni_portafoglio as _PPo547, previsioni_macro as _PM547, mercati_previsione as _MP547
_ora547 = _dtv536(2026, 11, 23, 18, 0, tzinfo=_tzv536.utc)
_del547 = {"previsioni_titoli": "2026-11-10T10:00+00:00", "previsioni_opzioni": "2026-11-20T10:00+00:00",
           "previsioni_portafoglio": "2026-11-01T10:00+00:00", "previsioni_macro": "2026-11-22T10:00+00:00",
           "mercati_previsione": "2026-11-12T10:00+00:00"}
_viste547 = []


def _finto547(nome):
    m = _ty536.SimpleNamespace()
    if nome == "registro_previsioni":
        m.risolvi_scadute = lambda B, adesso, rete=False, **k: {"risolte": []}
        m.bilancio = lambda **k: {}
        m.n_previsioni = lambda prev: {}
        m.resa_bilancio = lambda b: []
        m.resa_risolvi = lambda r: []
        return m

    def _cal(*a, **k):
        _viste547.append((nome, bool(k.get("tieni"))))
        # il portafoglio risponde «fresca» anche se vecchia: senza il segno «tenuta» la pagina non deve gridare
        return {("letto" if nome == "mercati_previsione" else "scritto"): _del547[nome],
                "tenuta": bool(k.get("tieni")) and nome != "previsioni_portafoglio"}
    m.calibrazione = _cal
    m.calibrazione_lognormale = _cal
    m.previsioni_oggi = lambda *a, **k: []
    m.resa = lambda *a, **k: []
    return m


_pg547 = _PV547.pagina(B={"QQQ": [{"t": "2026-11-20"}]}, posiz={"AAA": {"tk": "AAA", "qta": 1, "pmc": 1.0, "valuta": "USD"}},
                       adesso=_ora547, rete=False, registra=False, importa=_finto547)
_pagina547, _r547 = list(_viste547), _PV547.resa(_pg547)
_viste547.clear()
_scritte547 = []
_rc547 = _PV547.calibra(B={"QQQ": [{"t": "2026-11-20"}]}, posiz={}, adesso=_ora547, rete=False, importa=_finto547,
                        scrivi=_scritte547.append)
_cal547 = [x for x in _r547.splitlines() if "calibrazioni" in x]
_grida547 = " ".join(x for x in _cal547 if "⚠" in x)
check("v547 la pagina delle previsioni NON ricalibra: chiede a ognuno dei cinque moduli la calibrazione in cache anche "
      "scaduta, e `calibra` — il comando fuori dall'analisi — la chiede fresca; la pagina dice di quando sono, e grida ⚠ "
      "solo per quelle riusate oltre la soglia dei giorni (titoli e mercati qui; non le opzioni di tre giorni, non il "
      "portafoglio che non e' «tenuto»): " + _grida547[:160],
      sorted(_pagina547) == sorted((n, True) for n in _PV547.MODULI)
      and sorted(_viste547) == sorted((n, False) for n in _PV547.MODULI) and _rc547 == 0 and len(_scritte547) == len(_PV547.MODULI)
      and len(_cal547) == 2 and "titoli 10/11" in _cal547[0] and "mercati 12/11" in _cal547[0]
      and "previsioni.py calibra" in _cal547[0]
      and "titoli (13 giorni)" in _grida547 and "mercati (11 giorni)" in _grida547
      and "opzioni" not in _grida547 and "portafoglio" not in _grida547 and "macro" not in _grida547)

_tmp547 = Path(tempfile.mkdtemp())
_vecchia547 = "2026-10-01T00:00+00:00"
_json.dump({"scritto": _vecchia547, "convenzioni": _PT547._convenzioni(), "passo": _PT547.PASSO, "universo": "un altro"},
           open(_tmp547 / "titoli.json", "w"))
_json.dump({"scritto": _vecchia547, "versione": _PO547.VERSIONE, "universo": ["ZZZ"]}, open(_tmp547 / "lognormale.json", "w"))
_json.dump({"scritto": _vecchia547, "parametri": _PPo547._parametri(_PPo547.PERCORSI_CALIBRAZIONE)},
           open(_tmp547 / "portafoglio.json", "w"))
_json.dump({"letto": "2026-10-01T00:00:00+00:00", "righe": []}, open(_tmp547 / "mercati.json", "w"))
_ten547 = {}
try:
    _ten547["titoli"] = _PT547.calibrazione({}, veicoli={}, adesso=_ora547, percorso=str(_tmp547 / "titoli.json"), tieni=True)
    _ten547["lognormale"] = _PO547.calibrazione_lognormale({}, veicoli={}, adesso=_ora547,
                                                           percorso=str(_tmp547 / "lognormale.json"), tieni=True)
    _ten547["portafoglio"] = _PPo547.calibrazione({}, adesso=_ora547, cache=str(_tmp547 / "portafoglio.json"), tieni=True)
    _ten547["mercati"] = _MP547.calibrazione(rete=False, adesso=_ora547, percorso=str(_tmp547 / "mercati.json"), tieni=True)
except Exception as _e547:                               # un modulo che ricalcola o muore cade qui col suo nome (v407)
    _ten547["errore"] = type(_e547).__name__ + ": " + str(_e547)[:120]
_salva547 = (_PM547._leggi_json, _PM547.storia)
try:
    _st547 = {"serie": {}, "errori": []}
    _conv547 = _PM547._impronta(_st547)["convenzioni"]
    _PM547.storia = lambda rete=True, adesso=None: _st547
    _PM547._leggi_json = lambda p: {"scritto": _vecchia547, "valutazioni": {"x": 1},
                                    "impronta": {"serie": {"VECCHIA": [1, "2026-09-01", 2.0]}, "convenzioni": _conv547}}
    _ten547["macro"] = _PM547.calibrazione(rete=False, adesso=_ora547, tieni=True)
except Exception as _e547:
    _ten547["errore"] = type(_e547).__name__ + ": " + str(_e547)[:120]
finally:
    _PM547._leggi_json, _PM547.storia = _salva547
check("v547 ognuno dei cinque moduli riusa la sua calibrazione SCADUTA quando la pagina lo chiede, e la marca «tenuta» "
      "(vecchia di settimane, universo o serie cambiati): nessuno ricalcola dentro l'analisi: "
      + str(_ten547.get("errore") or sorted(k for k, v in _ten547.items() if not (isinstance(v, dict) and v.get("tenuta")))),
      "errore" not in _ten547 and sorted(_ten547) == ["lognormale", "macro", "mercati", "portafoglio", "titoli"]
      and all(isinstance(v, dict) and v.get("tenuta") is True for v in _ten547.values())
      and _ten547["titoli"].get("scritto") == _vecchia547 and _ten547["macro"].get("valutazioni") == {"x": 1})

_s547 = _lib474[_lib474.find("## 1septdecies"):_lib474.find("## 1octodecies")]
_n547 = [re.search(p, _s547) for p in (r"[*][*]([0-9]+)[*][*]\s+insieme", r"tetto\s+di\s+[*][*]([0-9]+)[*][*]\s+secondi",
                                       r"oltre\s+[*][*]([0-9]+)[*][*]\s+giorni")]
check("v547 le convenzioni nuove sono quelle dichiarate in LIBRO.md §1septdecies (v240): quanti mercati esterni si "
      "interrogano insieme, il tetto di secondi per giro, i giorni oltre i quali una calibrazione riusata si dichiara; e "
      "le istruzioni nominano il comando che ricalibra fuori dall'analisi: " + str([m.group(1) if m else None for m in _n547]),
      all(_n547) and int(_n547[0].group(1)) == _RP547.THREAD_ESTERNI and int(_n547[1].group(1)) == _RP547.TETTO_ESTERNI_S
      and int(_n547[2].group(1)) == _PV547.GIORNI_CALIBRAZIONE and "previsioni.py calibra" in _cl543)


_T = len(ESEGUITI)
print(f"\n{'TUTTI I ' + str(_T - len(FALLITI)) + f'/{_T} CHECK OK' if not FALLITI else str(len(FALLITI)) + f'/{_T} FALLITI: ' + ', '.join(FALLITI)}")
sys.exit(1 if FALLITI else 0)
