#!/usr/bin/env python3
"""v535 — L'AFFIDABILITA' DI UNA PREVISIONE: la misura comune a tutti i metodi del sistema previsionale.

Decisione del CEO del 03/11/2026: un sistema previsionale «stile Polymarket» — per ogni evento una probabilita' e la
percentuale di affidabilita' — con l'ECCEZIONE MISURATA alla sua istruzione permanente n.1 («nessuna proiezione»): le
previsioni entrano SOLO come probabilita', separate dai fatti, ognuna col suo metodo, la sua base, il suo intervallo e
l'affidabilita' MISURATA — prima sul passato senza guardare il futuro, poi dal vivo dal registro. Mai una media di metodi
diversi (v200): i metodi stanno affiancati.

Una previsione e' una probabilita' su un evento che si risolve in SI' o NO entro una scadenza. La sua affidabilita' non
si dichiara: si misura, nello stesso modo per ogni metodo (v161, una grandezza una derivazione):
- BRIER: la media di (p - esito)², 0 e' perfetto, 0,25 e' dire sempre 50%;
- LOG-LOSS (v568): la media di -log(p assegnata all'esito vero), con p ritagliata a [1e-6, 1-1e-6]:
  punisce la sovraconfidenza molto piu' del Brier (dire 99% e sbagliare costa ~4,6, non ~0,98);
  dire sempre 50% vale ln2 = 0,693;
- la BASE: la frequenza dell'evento senza condizioni (tutti i giorni), calcolata anch'essa solo col passato, e il
  Brier di chi dice sempre la base;
- l'ABILITA' (Brier skill score) = 1 - Brier / Brier della base: sopra zero il metodo sa qualcosa in piu' della base,
  sotto zero fa peggio di chi ripete la media;
- le FASCE DI CALIBRAZIONE: delle previsioni date fra il 60 e il 70%, quante si sono avverate, con l'intervallo di
  Wilson al 95% — e' la «% di affidabilita'» che il CEO chiede: quando il metodo dice 65%, succede davvero circa 65
  volte su 100?
- l'ERRORE DI CALIBRAZIONE (ECE): la distanza media, pesata per numerosita', fra le probabilita' dette e le frequenze
  avverate, fascia per fascia;
- v570/v571 ORIZZONTI SOVRAPPOSTI E CLUSTER: N casi NON sono N prove indipendenti. valuta(orizzonte=h,
  passo=PASSO, date=..., rho=...): per ogni data con M previsioni M_eff = M/(1+(M-1)rho) (rho = correlazione
  intra-data dei RESIDUI ORIENTATI (ciclo 3: segno(p-1/2)*(y-p), vedi stima_rho — sugli esiti grezzi due
  previsioni opposte sulla stessa data facevano crollare rho a 0 e gonfiavano N_eff, e p diverse per data lo
  gonfiavano), stimata con stima_rho o dichiarata RHO_DICHIARATA=0,57 dove non misurabile), poi
  N_eff = somma(M_eff)/max(1, h/passo). Retrocompatibile: senza date/passo/rho resta N_eff = N/h (h=1: N).
  Intervalli di fascia anche su N_eff (basso_eff/alto_eff); `misurabile` richiede N_eff >= MIN_VALUTAZIONE.
  ECE v571: fasce EQUIPOPOLATE (numero di fasce dal N_eff, mai tagliando p uguali), perche' l'ECE a fasce
  fisse con N_eff piccolo e' distorto verso l'alto dal rumore; l'ECE grezzo a fasce fisse resta in ece_grezzo.
  Ciclo 3: con N_eff < MIN_ECE_N_EFF (30) l'ECE e' None (non misurabile, dichiarato in ece_metodo);
  ece_grezzo resta solo come diagnostico dichiarato a fasce fisse, non interpretabile come ECE.
  PREDITTIVO DIREZIONALE SPENTO/DECLASSATO (v571): queste misure sono descrittive, non validano una
  previsione direzionale; restano prezzi di mercato, bande opzioni e bootstrap a deriva zero descrittivo;
- su n previsioni insieme: quante se ne attendono (la somma delle p) e la probabilita' che se ne avverino almeno k
  (Poisson-binomiale: vale se gli eventi fossero indipendenti — non lo sono del tutto, e lo si dice).

Lo SCHEMA comune: `previsione(...)` costruisce il record che ogni metodo restituisce e che il registro conserva; il
campo `risolutore` descrive l'evento in modo che si possa risolvere DA SOLO con i dati (barre, serie FRED, registro
della performance, mercato esterno) — `evento_prezzo`, `evento_serie`, `evento_portafoglio`, `evento_esterno`.
Le soglie qui sotto sono convenzioni dichiarate (v240).

Modulo puro: nessuna rete, nessun file. Le rese testuali usano il formattatore unico (statistica._n), importato solo
quando serve.
"""
import math
from datetime import datetime, timezone

LARGHEZZA_FASCIA = 0.10      # le fasce di calibrazione: 0-10%, 10-20%, … 90-100%
Z = 1.96                     # intervallo di Wilson al 95%
MIN_FASCIA = 20              # sotto, la frequenza di una fascia non si legge: «non misurabile»
MIN_VALUTAZIONE = 100        # sotto, l'affidabilita' di un metodo non e' ancora misurabile, e lo si dice
RHO_DICHIARATA = 0.57        # v571: correlazione intra-data dichiarata dove non stimabile (mai nascosta: rho_nota)
MIN_ECE_N_EFF = 30           # ciclo 3: sotto N_eff 30 l'ECE non e' misurabile (None dichiarato); resta ece_grezzo
                             #   diagnostico a fasce fisse, da non leggere come ECE (convenzione dichiarata, v240)
SOGLIA_ABILITA = 0.02        # v537: un'abilita' dentro ±0,02 non distingue il metodo dalla base (v405: l'etichetta non
                             #   afferma piu' del dato)

METODI = {                   # il nome di ogni metodo come lo legge il CEO (i metodi stanno affiancati, mai mediati)
    "casi_simili": "casi simili (5 anni dei nomi seguiti)",
    "base": "base (tutti i giorni, senza condizioni)",
    "lognormale": "modello lognormale con la volatilita' realizzata",
    "opzioni": "opzioni (probabilita' neutrale al rischio, dal prezzo delle opzioni)",
    "polymarket": "Polymarket (quanto paga il mercato)",
    "kalshi": "Kalshi (quanto paga il mercato)",
    "fedwatch": "FedWatch (contratti sui Fed Funds)",
    "serie_storiche": "serie storiche (FRED, casi simili della serie)",
    "simulazione": "simulazione dai rendimenti storici (bootstrap a blocchi)",
}
FAMIGLIE = ("titoli", "portafoglio", "macro", "mercato")


# ───────────────────────── le misure ─────────────────────────

def wilson(k, n, z=Z):
    """(basso, alto) dell'intervallo di Wilson per k successi su n prove; None se n = 0."""
    if not n:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - m), min(1.0, c + m)


def _esiti(ys):
    return [1.0 if bool(y) else 0.0 for y in ys]


def _valida(ps, ys, basi=None):
    """v568: lunghezze uguali e p in [0, 1], o ValueError. Prima zip troncava in silenzio:
    una previsione senza esito (o viceversa) spariva dalla misura senza dirlo."""
    ps = [float(p) for p in ps]
    ys = _esiti(ys)
    if len(ps) != len(ys):
        raise ValueError(f"ps e ys di lunghezza diversa: {len(ps)} previsioni, {len(ys)} esiti")
    for p in ps:
        if not 0.0 <= p <= 1.0:
            raise ValueError(f"probabilita' fuori da [0, 1]: {p}")
    if basi is not None:
        basi = [float(b) for b in basi]
        if len(basi) != len(ps):
            raise ValueError(f"basi di lunghezza diversa: {len(basi)} basi, {len(ps)} previsioni")
        for b in basi:
            if not 0.0 <= b <= 1.0:
                raise ValueError(f"base fuori da [0, 1]: {b}")
    return ps, ys, basi


def brier(ps, ys):
    """Media di (p - esito)²; None se non ci sono previsioni."""
    ps, ys, _ = _valida(ps, ys)
    if not ps:
        return None
    return sum((p - y) ** 2 for p, y in zip(ps, ys)) / len(ps)


def log_loss(ps, ys, eps=1e-6):
    """Media di -log(p dell'esito vero), p ritagliata a [eps, 1-eps] (il ritaglio e' dichiarato:
    senza, una sola previsione certa e sbagliata varrebbe infinito). None se non ci sono previsioni."""
    ps, ys, _ = _valida(ps, ys)
    if not ps:
        return None
    tot = 0.0
    for p, y in zip(ps, ys):
        q = min(max(p, eps), 1 - eps)
        tot += -math.log(q) if y else -math.log(1 - q)
    return tot / len(ps)


def fascia(p, larghezza=LARGHEZZA_FASCIA):
    """L'indice della fascia di p: 0,65 → 6 (60-70%); p = 1 sta nell'ultima."""
    # v537 (revisore, rilievo 10): int(0,3/0,1) = 2 in virgola mobile; si arrotonda prima di prendere la parte intera
    k = int(math.floor(round(float(p) / larghezza, 9)))
    return min(k, int(round(1 / larghezza)) - 1)



def residuo_orientato(p, y):
    """Il residuo y-p ORIENTATO verso il lato previsto: segno(p-1/2)*(y-p). Per p<1/2 l'evento si ribalta
    (y' = 1-y, p' = 1-p, residuo -(y-p)): una previsione e la sua opposta sulla stessa data (p e 1-p, esiti
    complementari) hanno lo STESSO residuo orientato, come hanno lo stesso Brier e la stessa log-loss.
    p = 1/2 non ha lato: orientamento +1 dichiarato (da ps/ys/date una coppia opposta a p=1/2 e' indistinguibile
    da due eventi indipendenti, e non si inventa la distinzione)."""
    r = (1.0 if bool(y) else 0.0) - float(p)
    return -r if float(p) < 0.5 else r


def stima_rho(ys, date, ps=None):
    """(rho, nota): correlazione intra-data (ICC a una via) dei RESIDUI ORIENTATI segno(p-1/2)*(y-p)
    raggruppati per data (ciclo 3). Sugli esiti grezzi rho era falso in due direzioni: previsioni opposte
    stessa data (y complementari) lo facevano crollare a 0 — N_eff contava 2 prove dove l'evento e' uno —
    e p sistematicamente diverse per data (date «facili» p~0,9 tutte SI', date «difficili» p~0,1 tutte NO)
    lo gonfiavano a 1 anche con residui identici ovunque. Il residuo orientato toglie entrambe le meccaniche.
    Senza ps i residui non sono orientabili: rho dichiarata, mai stimata sugli esiti grezzi in silenzio.
    Non misurabile (meno di 2 date con almeno 2 casi, o varianza nulla) -> (RHO_DICHIARATA, nota dichiarata).
    rho negativa si tronca a 0 (dichiarato nella nota): un cluster non puo' valere piu' dei suoi casi in
    questa misura prudenziale."""
    ys = _esiti(ys)
    if ps is None:
        return RHO_DICHIARATA, (f"rho non stimabile (senza p i residui non si orientano; sugli esiti grezzi "
                                f"crolla/gonfia con previsioni opposte): dichiarata {RHO_DICHIARATA}")
    ps, ys, _ = _valida(ps, ys)
    date = list(date) if date is not None else []
    if date and len(date) != len(ys):
        raise ValueError(f"date di lunghezza diversa: {len(date)} date, {len(ys)} esiti")
    gruppi = {}
    for p, y, d in zip(ps, ys, date):
        gruppi.setdefault(str(d)[:10], []).append(residuo_orientato(p, y))
    multi = {d: g for d, g in gruppi.items() if len(g) >= 2}
    if len(multi) < 2:
        return RHO_DICHIARATA, f"rho non stimabile (date con almeno 2 casi: {len(multi)}): dichiarata {RHO_DICHIARATA}"
    tutti = [r for g in multi.values() for r in g]
    n, k = len(tutti), len(multi)
    media = sum(tutti) / n
    ss_tra = sum(len(g) * (sum(g) / len(g) - media) ** 2 for g in multi.values())
    ss_dentro = sum(sum((r - sum(g) / len(g)) ** 2 for r in g) for g in multi.values())
    # tolleranza: residui uguali in matematica (0,1 da p=0,9/Y=1 e da p=0,1/Y=0) differiscono in virgola
    # mobile di ~1e-17: varianza totale sotto 1e-12 e' nulla, non una correlazione perfetta misurata.
    if ss_tra + ss_dentro <= 1e-12 or n <= k:
        return RHO_DICHIARATA, (f"rho non stimabile (residui orientati a varianza nulla: nessuna correlazione "
                                f"misurabile): dichiarata {RHO_DICHIARATA}")
    if ss_dentro <= 1e-12:
        return 1.0, f"rho stimata = 1 (residui orientati identici dentro ogni data, {k} date)"
    ms_tra, ms_dentro = ss_tra / (k - 1), ss_dentro / (n - k)
    m0 = (n - sum(len(g) ** 2 for g in multi.values()) / n) / (k - 1)
    if m0 <= 0 or ms_tra + (m0 - 1) * ms_dentro <= 0:
        return RHO_DICHIARATA, f"rho non stimabile (gruppi degeneri): dichiarata {RHO_DICHIARATA}"
    rho = (ms_tra - ms_dentro) / (ms_tra + (m0 - 1) * ms_dentro)
    nota = f"rho stimata (ICC intra-data dei residui orientati y-p su {k} date, {n} casi)"
    if rho < 0:
        nota += f"; grezza {rho:.2f} negativa, troncata a 0 (prudenziale: un cluster non vale piu' dei suoi casi)"
    return min(1.0, max(0.0, rho)), nota


def _m_eff(date_sel, rho):
    """Somma sulle date di M/(1+(M-1)rho): i casi effettivi prima del divisore di sovrapposizione temporale."""
    conteggi = {}
    for d in date_sel:
        conteggi[str(d)[:10]] = conteggi.get(str(d)[:10], 0) + 1
    return sum(m / (1 + (m - 1) * rho) for m in conteggi.values()), len(conteggi)


def valuta(ps, ys, basi=None, larghezza=LARGHEZZA_FASCIA, min_fascia=MIN_FASCIA, min_valutazione=MIN_VALUTAZIONE,
           orizzonte=None, passo=None, date=None, rho=None):
    """La misura dell'affidabilita' di un metodo su previsioni RISOLTE (descrittiva: predittivo direzionale
    spento/declassato v571).
    ps: le probabilita' dette; ys: gli esiti (vero/falso); basi: la base AL MOMENTO di ogni previsione (senza futuro).
    Senza basi la base e' la frequenza delle stesse previsioni (in-campione): lo si dichiara in 'base_dichiarata'.
    v571 cluster: date = data di ogni previsione (cluster dello stesso giorno), passo = sedute fra due date
    della griglia, rho = correlazione intra-data dei residui orientati (None con date: stimata da stima_rho
    sulle p, o dichiarata 0,57). ECE: None dichiarato se N_eff < MIN_ECE_N_EFF (30); ece_grezzo resta
    diagnostico a fasce fisse, non un ECE interpretabile.
    N_eff = [somma_date M/(1+(M-1)rho)] / max(1, orizzonte/passo). Senza date/passo/rho: retrocompatibile
    N_eff = N/orizzonte (orizzonte assente/1: N_eff = N, dichiarato).
    {'n','n_eff','orizzonte','passo','rho','rho_nota','date_cluster','divisore','sovrapposizione','avverate',
    'brier','brier_base','abilita','log_loss','log_loss_base','log_loss_skill','ece','ece_grezzo','ece_metodo',
    'fasce':[{da,a,n,n_eff,p_media,frequenza,basso,alto,basso_eff,alto_eff,misurabile}],'misurabile',
    'base_dichiarata','declassata'}."""
    ps, ys, basi = _valida(ps, ys, basi)
    n = len(ps)
    if date is not None:
        date = list(date)
        if len(date) != n:
            raise ValueError(f"date di lunghezza diversa: {len(date)} date, {n} previsioni")
    if rho is not None and not 0.0 <= float(rho) <= 1.0:
        raise ValueError(f"rho fuori da [0, 1]: {rho}")
    h = max(1, int(orizzonte)) if orizzonte else 1
    cluster = date is not None or passo is not None or rho is not None
    if cluster:
        passo_eff = max(1.0, float(passo)) if passo else 1.0
        divisore = max(1.0, h / passo_eff)
        if date is not None:
            if rho is None:
                rho_eff, rho_nota = stima_rho(ys, date, ps=ps)
            else:
                rho_eff, rho_nota = float(rho), "rho passata dal chiamante (stimata o dichiarata li')"
            m_eff, n_date = _m_eff(date, rho_eff)
        else:
            rho_eff = float(rho) if rho is not None else RHO_DICHIARATA
            rho_nota = "date non passate: nessun cluster per data, solo divisore temporale"
            m_eff, n_date = float(n), None
        n_eff = m_eff / divisore
        sovr = (f"cluster per data: {n_date if n_date is not None else 'n.d.'} date, rho {rho_eff:.2f} "
                f"({rho_nota}); M_eff per data M/(1+(M-1)rho), divisore sovrapposizione "
                f"max(1, {h}/{passo_eff:g}) = {divisore:.2f}: N_eff circa {n_eff:.1f} su N={n}; "
                "intervalli su N ottimisti, leggere basso_eff/alto_eff")
    else:
        passo_eff, divisore, rho_eff, rho_nota, n_date = None, float(h), None, "cluster non dichiarato", None
        n_eff = n / h
        sovr = (f"orizzonte {h} sedute: casi sovrapposti, N_eff circa {n_eff:.0f} blocchi "
                f"non sovrapposti su N={n}; intervalli su N ottimisti, leggere basso_eff/alto_eff"
                if h > 1 else "orizzonte non dichiarato o 1 seduta: N_eff = N, intervalli "
                              "Wilson come limite inferiore dell'incertezza se i casi si sovrappongono")
    out = {"n": n, "n_eff": n_eff, "orizzonte": h, "passo": passo_eff, "rho": rho_eff, "rho_nota": rho_nota,
           "date_cluster": n_date, "divisore": divisore, "sovrapposizione": sovr,
           "avverate": int(sum(ys)), "brier": brier(ps, ys), "brier_base": None, "abilita": None,
           "log_loss": log_loss(ps, ys), "log_loss_base": None, "log_loss_skill": None,
           "ece": None, "ece_grezzo": None, "ece_metodo": None,
           "fasce": [], "misurabile": n_eff >= min_valutazione,
           "declassata": "descrittiva (v571): predittivo direzionale spento/declassato, non una validazione",
           "base_dichiarata": "la base di ogni previsione, calcolata col solo passato" if basi is not None
           else "la frequenza delle stesse previsioni (in campione)"}
    if not n:
        return out
    if basi is None:
        f = sum(ys) / n
        basi = [f] * n
    out["brier_base"] = brier(basi, ys)
    out["log_loss_base"] = log_loss(basi, ys)
    if out["brier_base"]:
        out["abilita"] = 1 - out["brier"] / out["brier_base"]
    if out["log_loss_base"]:
        out["log_loss_skill"] = 1 - out["log_loss"] / out["log_loss_base"]
    gruppi = {}
    for j, (p, y) in enumerate(zip(ps, ys)):
        gruppi.setdefault(fascia(p, larghezza), []).append(j)
    ece_grezzo = 0.0
    for k in sorted(gruppi):
        idx = gruppi[k]
        m = len(idx)
        avv = sum(ys[j] for j in idx)
        pm = sum(ps[j] for j in idx) / m
        fr = avv / m
        lo, hi = wilson(avv, m)
        if cluster and date is not None:
            m_eff = _m_eff([date[j] for j in idx], rho_eff)[0] / divisore
        elif cluster:
            m_eff = m / divisore
        else:
            m_eff = m / h
        lo_e, hi_e = wilson(fr * m_eff, m_eff) if m_eff else (None, None)
        out["fasce"].append({"da": round(k * larghezza, 10), "a": round((k + 1) * larghezza, 10), "n": m,
                             "n_eff": m_eff, "p_media": pm, "frequenza": fr, "basso": lo, "alto": hi,
                             "basso_eff": lo_e, "alto_eff": hi_e, "misurabile": m_eff >= min_fascia})
        ece_grezzo += m / n * abs(pm - fr)
    out["ece_grezzo"] = ece_grezzo
    # ciclo 3: sotto N_eff 30 l'ECE non e' misurabile — anche equipopolata, con 1-2 fasce il rumore (o la
    # cancellazione dentro la fascia unica) si traveste da calibrazione perfetta o pessima. ece = None
    # dichiarato; ece_grezzo resta SOLO diagnostico a fasce fisse, detto in ece_metodo, non da leggere come ECE.
    if n_eff < MIN_ECE_N_EFF:
        out["ece"] = None
        out["ece_metodo"] = (f"ECE non misurabile: N_eff circa {n_eff:.1f} < {MIN_ECE_N_EFF} (ciclo 3); "
                             f"ece_grezzo a fasce fisse resta solo diagnostico dichiarato, non interpretabile come ECE")
        return out
    # v571 ECE equipopolata: fasce di uguale numerosita' (p uguali mai separate), numero di fasce dal N_eff:
    # con N_eff piccolo poche fasce, cosi' il rumore di una fascia sottile non si traveste da miscalibrazione.
    n_fasce_ece = min(10, max(1, int(n_eff // 10)))
    per_p = {}
    for p, y in zip(ps, ys):
        per_p.setdefault(p, []).append(y)
    blocchi, corrente, obiettivo = [], [], n / n_fasce_ece
    for p in sorted(per_p):
        corrente.append((p, per_p[p]))
        if sum(len(g) for _, g in corrente) >= obiettivo and len(blocchi) < n_fasce_ece - 1:
            blocchi.append(corrente)
            corrente = []
    if corrente:
        blocchi.append(corrente)
    ece = 0.0
    for blocco in blocchi:
        m = sum(len(g) for _, g in blocco)
        pm = sum(p * len(g) for p, g in blocco) / m
        fr = sum(sum(g) for _, g in blocco) / m
        ece += m / n * abs(pm - fr)
    out["ece"] = ece
    out["ece_metodo"] = (f"equipopolata su {len(blocchi)} fasce (N_eff circa {n_eff:.1f}: "
                         f"{n_fasce_ece} fasce al massimo, p uguali mai separate); grezza a fasce fisse in ece_grezzo")
    return out

def fascia_di(p, valutazione):
    """La fascia di calibrazione in cui cade una previsione nuova, dalla valutazione del suo metodo; None se il metodo
    non ha previsioni in quella fascia."""
    if not valutazione:
        return None
    k = fascia(p)
    return next((f for f in valutazione["fasce"] if abs(f["da"] - k * LARGHEZZA_FASCIA) < 1e-9), None)


def quante_si_avverano(ps):
    """Su n previsioni insieme: {'n', 'attese': somma delle p, 'almeno': [P(almeno k) per k = 0..n]} —
    Poisson-binomiale, che suppone gli eventi INDIPENDENTI (non lo sono del tutto: i titoli si muovono insieme)."""
    dist = [1.0]
    for p in ps:
        p = float(p)
        nuova = [0.0] * (len(dist) + 1)
        for k, q in enumerate(dist):
            nuova[k] += q * (1 - p)
            nuova[k + 1] += q * p
        dist = nuova
    almeno = [sum(dist[k:]) for k in range(len(dist))]
    return {"n": len(ps), "attese": sum(float(p) for p in ps), "almeno": almeno}


# ───────────────────────── lo schema comune ─────────────────────────

def evento_prezzo(tk, tipo, soglia, dal, sedute, media=None):
    """Un evento sul prezzo di un titolo o di un riferimento, risolvibile dalle barre:
    tipo: 'chiude_sopra' (la chiusura della seduta n. `sedute` dopo `dal` sopra la soglia) · 'tocca_su' (un massimo
    sopra o alla soglia entro `sedute`) · 'tocca_giu' (un minimo sotto o alla soglia entro `sedute`) ·
    'chiude_sopra_media' (una chiusura sopra la media a `media` sedute entro `sedute`; soglia ignorata)."""
    assert tipo in ("chiude_sopra", "tocca_su", "tocca_giu", "chiude_sopra_media")
    return {"genere": "prezzo", "tk": tk, "tipo": tipo, "soglia": soglia, "dal": dal, "sedute": int(sedute),
            "media": media}


def evento_serie(serie, tipo, soglia, dal, sedute):
    """Un evento su una serie FRED giornaliera (spread, rendimenti, volatilita'): 'tocca_sopra' · 'tocca_sotto' ·
    'finisce_sopra' entro `sedute` osservazioni dopo `dal`."""
    assert tipo in ("tocca_sopra", "tocca_sotto", "finisce_sopra")
    return {"genere": "serie", "serie": serie, "tipo": tipo, "soglia": soglia, "dal": dal, "sedute": int(sedute)}


def evento_portafoglio(tipo, soglia, dal, sedute, nomi=None):
    """Un evento sul portafoglio: 'calo_dal_massimo' (il calo dal massimo della misura del salvavita arriva alla
    soglia, negativa, entro `sedute`) · 'torna_al_massimo' (la misura torna al massimo entro `sedute`) ·
    'tutti_al_carico' (ognuno dei `nomi` tocca il proprio carico entro `sedute`; soglia = {ticker: carico})."""
    assert tipo in ("calo_dal_massimo", "torna_al_massimo", "tutti_al_carico")
    return {"genere": "portafoglio", "tipo": tipo, "soglia": soglia, "dal": dal, "sedute": int(sedute),
            "nomi": list(nomi) if nomi else None}


def evento_esterno(fonte, id_mercato, esito_atteso, scade, url=None):
    """Un evento di un mercato di previsione esterno (Polymarket, Kalshi, FedWatch): si risolve con l'esito che il
    mercato dichiara. esito_atteso: l'esito di cui p e' la probabilita' (per esempio 'Yes')."""
    return {"genere": "esterno", "fonte": fonte, "id": str(id_mercato), "esito_atteso": esito_atteso, "scade": scade,
            "url": url}


def previsione(famiglia, soggetto, evento, probabilita, metodo, risolutore, scade=None, base=None, n=None,
               intervallo=None, extra=None, scritto=None):
    """Il record di una previsione, uguale per tutti i metodi. evento: la frase che legge il CEO («NVDA sopra 203,80 fra
    20 sedute»); probabilita' in [0, 1]; base: la base dello stesso evento (senza condizioni); n: i casi su cui poggia;
    intervallo: (basso, alto) se il metodo lo ha; scade: la data indicativa (AAAA-MM-GG) — l'evento si risolve dal
    risolutore, non da questa data."""
    assert famiglia in FAMIGLIE, famiglia
    assert metodo in METODI, metodo
    p = float(probabilita)
    assert 0.0 <= p <= 1.0, p
    scritto = scritto or datetime.now(timezone.utc).isoformat(timespec="minutes")
    chiave = f"{soggetto}|{evento}"
    return {"id": f"{scritto[:10]}|{chiave}|{metodo}", "scritto": scritto, "famiglia": famiglia, "soggetto": soggetto,
            "evento": evento, "chiave": chiave, "probabilita": p, "metodo": metodo, "base": base, "n": n,
            "intervallo": list(intervallo) if intervallo else None, "scade": scade, "risolutore": risolutore,
            "extra": extra or {}, "esito": None, "risolto_il": None}


def risolvi(prev, esito, quando):
    """La previsione con l'esito: True/False, o None con il perche' in extra['non_risolta'] (un dato mancante non e' un
    NO, v205)."""
    r = dict(prev)
    r["esito"] = None if esito is None else bool(esito)
    r["risolto_il"] = quando
    return r


# ───────────────────────── le rese ─────────────────────────

def _p(x, d=0):
    from statistica import _n
    return "n.d." if x is None else _n(100 * x, d) + "%"


def riga_affidabilita(p, valutazione, metodo=None):
    """La frase dell'affidabilita' di una previsione nuova: la fascia in cui cade, quante volte si e' avverata, su
    quanti casi, con l'intervallo; e l'abilita' del metodo contro la base. Le assenze si dicono."""
    nome = METODI.get(metodo, metodo or "il metodo")
    if not valutazione or not valutazione.get("n"):
        return f"affidabilita' di {nome}: non ancora misurata (nessuna previsione risolta)"
    f = fascia_di(p, valutazione)
    if not f:
        testo = f"nella fascia {_p(fascia(p) * LARGHEZZA_FASCIA)}-{_p((fascia(p) + 1) * LARGHEZZA_FASCIA)} il metodo non ha previsioni risolte"
    elif not f["misurabile"]:
        # v571 (fix bug testo): il numero che decide e' N_eff, non il n grezzo
        from statistica import _n as _nn
        testo = (f"nella fascia {_p(f['da'])}-{_p(f['a'])} N_eff circa {_nn(f.get('n_eff', f['n']), 1)} "
                 f"(n grezzo {f['n']}): non misurabile")
    else:
        _eff = f.get("basso_eff") is not None and abs(f.get("n_eff", f["n"]) - f["n"]) > 0.05
        testo = (f"quando {nome} ha detto {_p(f['da'])}-{_p(f['a'])}, e' successo nel {_p(f['frequenza'])} dei casi "
                 f"(N_eff circa {__import__('statistica')._n(f.get('n_eff', f['n']), 1)}, n grezzo {f['n']}"
                 + (f", fra {_p(f['basso_eff'])} e {_p(f['alto_eff'])} su N_eff)" if _eff
                    else f", fra {_p(f['basso'])} e {_p(f['alto'])})"))
    from statistica import _n
    ab = valutazione.get("abilita")
    sk = ("" if ab is None else f" · contro la base: abilita' {_n(ab, 2, True)} "
          f"({'sa qualcosa in piu' if ab > SOGLIA_ABILITA else ('non si distingue' if ab >= -SOGLIA_ABILITA else 'fa peggio')} della base)")
    ll, llb, lls = valutazione.get("log_loss"), valutazione.get("log_loss_base"), valutazione.get("log_loss_skill")
    if ll is not None:
        sk += (f" · log-loss {_n(ll, 3)} (base {_n(llb, 3)}, skill {_n(lls, 2, True)})" if llb is not None
               else f" · log-loss {_n(ll, 3)}")
    if not valutazione.get("misurabile"):
        sk += (f" · ⚠ N_eff circa {_n(valutazione.get('n_eff', valutazione['n']), 1)} (n grezzo {valutazione['n']}), "
               f"sotto le {MIN_VALUTAZIONE} effettive: affidabilita' non ancora solida")
    return testo + sk + " · descrittiva: predittivo direzionale spento/declassato (v571)"


def verifiche():
    """Le prove della fondazione, senza rete: (nome, esito, dettaglio)."""
    V = []
    lo, hi = wilson(50, 100)
    V.append(("wilson: 50 su 100 sta fra circa 40 e 60%", 0.40 < lo < 0.41 and 0.59 < hi < 0.60, f"{lo:.4f}-{hi:.4f}"))
    V.append(("brier: sempre 50% su esiti misti vale 0,25", abs(brier([0.5] * 4, [1, 0, 1, 0]) - 0.25) < 1e-12, ""))
    # un metodo perfettamente calibrato: in ogni fascia la frequenza avverata e' vicina alla p detta
    ps, ys = [], []
    for k in range(10):
        p = (k + 0.5) / 10
        for i in range(200):
            ps.append(p)
            ys.append(i < round(p * 200))
    v = valuta(ps, ys, basi=[0.5] * len(ps))
    V.append(("valuta: un metodo calibrato ha ECE quasi zero e abilita' positiva contro la base del 50%",
              v["ece"] < 0.01 and v["abilita"] > 0.3 and all(f["misurabile"] for f in v["fasce"]),
              f"ece {v['ece']:.4f} abilita' {v['abilita']:.3f}"))
    # un metodo sovraconfidente (dice 90% quando succede il 50%) deve mostrare ECE alto e abilita' negativa
    v2 = valuta([0.9] * 200, [i % 2 == 0 for i in range(200)], basi=[0.5] * 200)
    V.append(("valuta: un metodo sovraconfidente ha ECE alto e abilita' negativa (fa peggio della base)",
              v2["ece"] > 0.35 and v2["abilita"] < 0, f"ece {v2['ece']:.3f} abilita' {v2['abilita']:.3f}"))
    V.append(("log-loss: dire sempre 50% vale ln2, come il Brier vale 0,25",
              abs(log_loss([0.5] * 4, [1, 0, 1, 0]) - math.log(2)) < 1e-12
              and abs(v["log_loss_base"] - math.log(2)) < 1e-9, f"{log_loss([0.5] * 4, [1, 0, 1, 0]):.6f}"))
    # sovraconfidente: dice 99% e sbaglia meta' delle volte. Il Brier resta sotto 0,5,
    # la log-loss esplode sopra ln2: e' la misura che non perdona la certezza sbagliata.
    ps_sc, ys_sc = [0.99] * 200, [i % 2 == 0 for i in range(200)]
    v_sc = valuta(ps_sc, ys_sc, basi=[0.5] * 200)
    V.append(("log-loss: il sovraconfidente (99% quando succede il 50%) e' punito piu' che dal Brier",
              v_sc["log_loss"] > 2.0 and v_sc["log_loss"] > v_sc["log_loss_base"]
              and v_sc["brier"] < 0.5 and v_sc["log_loss"] / math.log(2) > v_sc["brier"] / 0.25,
              f"log-loss {v_sc['log_loss']:.3f} contro base {v_sc['log_loss_base']:.3f}, brier {v_sc['brier']:.3f}"))
    V.append(("log-loss: p=1 sbagliata non vale infinito (ritaglio eps dichiarato)",
              abs(log_loss([1.0], [0]) - (-math.log(1e-6))) < 1e-9, f"{log_loss([1.0], [0]):.3f}"))
    def _solleva(fn):
        try:
            fn()
            return False
        except ValueError:
            return True
    V.append(("valuta: lunghezze diverse o p fuori [0,1] sollevano ValueError, niente troncamento zip",
              _solleva(lambda: valuta([0.5, 0.5], [1]))
              and _solleva(lambda: valuta([0.5], [1], basi=[0.5, 0.5]))
              and _solleva(lambda: valuta([1.2], [1]))
              and _solleva(lambda: brier([0.5], [1, 0]))
              and _solleva(lambda: log_loss([-0.1], [0])), ""))
    v_ov = valuta([0.6] * 400, [i % 5 < 3 for i in range(400)], basi=[0.5] * 400, orizzonte=20)
    _f_ov = v_ov["fasce"][0]
    V.append(("v570 sovrapposizione: N=400 orizzonte 20 → N_eff 20, non misurabile, intervallo eff piu' largo",
              v_ov["n_eff"] == 20 and not v_ov["misurabile"]
              and (_f_ov["alto_eff"] - _f_ov["basso_eff"]) > (_f_ov["alto"] - _f_ov["basso"])
              and "N_eff" in v_ov["sovrapposizione"], f"N_eff {v_ov['n_eff']}"))
    V.append(("v570 senza orizzonte: N_eff = N dichiarato, non nascosto",
              valuta([0.5] * 10, [1, 0] * 5)["n_eff"] == 10
              and "N_eff = N" in valuta([0.5] * 10, [1, 0] * 5)["sovrapposizione"], ""))
    # v571 accettazione cluster: 1 titolo, 50 prove, passo 20, h 20 -> N_eff 50 (nessuna sovrapposizione residua)
    from datetime import date as _date, timedelta as _td
    _d50 = [str(_date(2020, 1, 1) + _td(days=20 * i)) for i in range(50)]
    _v1 = valuta([0.6] * 50, [i % 2 for i in range(50)], orizzonte=20, passo=20, date=_d50, rho=0.57)
    V.append(("v571 cluster: 1 titolo 50 prove passo 20 h 20 -> N_eff = 50", abs(_v1["n_eff"] - 50) < 1e-9,
              f"N_eff {_v1['n_eff']:.2f}"))
    # 25 titoli rho=1, 50 date, h 60 passo 20 -> 50 date effettive / 3 = 16,7
    _ps, _ys, _dd = [], [], []
    for _j in range(50):
        for _t in range(25):
            _ps.append(0.6); _ys.append(_j % 2); _dd.append(_d50[_j])
    _v2 = valuta(_ps, _ys, orizzonte=60, passo=20, date=_dd, rho=1.0)
    V.append(("v571 cluster: 25 titoli rho=1, 50 date, h 60 passo 20 -> N_eff circa 16,7",
              abs(_v2["n_eff"] - 50 / 3) < 1e-9 and _v2["date_cluster"] == 50, f"N_eff {_v2['n_eff']:.2f}"))
    _rho_st, _nota_st = stima_rho(_ys, _dd, ps=_ps)
    V.append(("v571/ciclo3 rho stimata sui residui orientati: residui identici dentro la data -> rho = 1; "
              "una data sola o senza p -> dichiarata 0,57 (mai sugli esiti grezzi in silenzio)",
              _rho_st == 1.0 and stima_rho([1, 0], ["2020-01-01"] * 2, ps=[0.6, 0.4])[0] == RHO_DICHIARATA
              and stima_rho(_ys, _dd)[0] == RHO_DICHIARATA, _nota_st))
    # ciclo 3, scenario eventi opposti: 40 date, per data una previsione e la sua opposta (p 0,6/0,4, esiti
    # complementari): l'evento indipendente e' UNO per data. Sugli esiti grezzi rho crollava a 0 e N_eff
    # valeva 80; sui residui orientati la coppia ha lo stesso residuo, rho = 1, M_eff = 1, N_eff = 40.
    _po, _yo, _do = [], [], []
    for _j in range(40):
        _d = str(_date(2020, 1, 1) + _td(days=20 * _j))
        _po += [0.6, 0.4]; _yo += [_j % 2, 1 - _j % 2]; _do += [_d, _d]
    _vo = valuta(_po, _yo, orizzonte=20, passo=20, date=_do)
    V.append(("ciclo3 eventi opposti stessa data: rho non crolla (residui orientati identici nella coppia), "
              "N_eff <= 40 su N=80 (un evento per data, non due prove)",
              _vo["rho"] == 1.0 and _vo["n_eff"] <= 40 and abs(_vo["n_eff"] - 40) < 1e-9,
              f"rho {_vo['rho']} N_eff {_vo['n_eff']:.1f} su N={_vo['n']}"))
    # e non si gonfia: date «facili» p=0,9 tutte SI' alternate a date «difficili» p=0,1 tutte NO — esiti grezzi
    # identici dentro la data (rho grezza 1), residui orientati tutti +0,1 (varianza nulla): dichiarata, non 1.
    _pg, _yg, _dg = [], [], []
    for _j in range(20):
        _d = str(_date(2020, 1, 1) + _td(days=20 * _j))
        _p = 0.9 if _j % 2 else 0.1
        _pg += [_p] * 5; _yg += [1 if _j % 2 else 0] * 5; _dg += [_d] * 5
    _rho_g, _nota_g = stima_rho(_yg, _dg, ps=_pg)
    V.append(("ciclo3 rho non si gonfia con p diverse per data: residui orientati a varianza nulla -> "
              "dichiarata 0,57, non 1 come sugli esiti grezzi",
              _rho_g == RHO_DICHIARATA and "varianza nulla" in _nota_g, _nota_g))
    # ciclo 3 ECE: sotto N_eff 30 e' None dichiarato (ece_grezzo solo diagnostico); a 30 torna misurabile.
    _ve29 = valuta([0.6] * 29, [i % 2 for i in range(29)])
    _ve30 = valuta([0.6] * 30, [i % 2 for i in range(30)])
    V.append(("ciclo3 ECE None se N_eff < 30 (anche N_eff 20 da sovrapposizione), ece_grezzo dichiarato "
              "diagnostico; a N_eff = 30 l'ECE torna un numero",
              _ve29["ece"] is None and _ve29["ece_grezzo"] is not None and "non misurabile" in _ve29["ece_metodo"]
              and "diagnostico" in _ve29["ece_metodo"] and v_ov["ece"] is None and _ve30["ece"] is not None,
              f"N_eff 29: ece {_ve29['ece']} grezzo {_ve29['ece_grezzo']:.3f}; N_eff 30: ece {_ve30['ece']:.3f}"))
    _v_ll = valuta([0.9] * 100 + [0.1] * 100, [1] * 90 + [0] * 10 + [1] * 10 + [0] * 90, basi=[0.5] * 200)
    V.append(("v571 log-loss skill ed ECE equipopolata dichiarata",
              _v_ll["log_loss_skill"] is not None and _v_ll["log_loss_skill"] > 0
              and "equipopolata" in _v_ll["ece_metodo"] and _v_ll["ece"] < 0.05,
              f"log-loss {_v_ll['log_loss']:.3f} base {_v_ll['log_loss_base']:.3f} skill {_v_ll['log_loss_skill']:.3f} "
              f"ECE {_v_ll['ece']:.3f} grezza {_v_ll['ece_grezzo']:.3f}"))
    _riga = riga_affidabilita(0.6, _v2, "casi_simili")
    V.append(("v571 riga_affidabilita mostra N_eff (non il n grezzo come numero decisivo) e log-loss",
              "N_eff" in _riga and "log-loss" in _riga and "1250 casi" not in _riga, _riga[:120]))
    q = quante_si_avverano([0.5, 0.5])
    V.append(("quante_si_avverano: due monete — attese 1, almeno una 75%, entrambe 25%",
              abs(q["attese"] - 1) < 1e-12 and abs(q["almeno"][1] - 0.75) < 1e-12 and abs(q["almeno"][2] - 0.25) < 1e-12, ""))
    r = previsione("titoli", "NVDA", "NVDA sopra 203,80 fra 20 sedute", 0.62, "casi_simili",
                   evento_prezzo("NVDA", "chiude_sopra", 203.80, "2026-11-03", 20), base=0.58, n=600,
                   scritto="2026-11-03T15:00+00:00")
    V.append(("schema: il record porta metodo, base, risolutore e l'id per giorno, chiave e metodo",
              r["id"] == "2026-11-03|NVDA|NVDA sopra 203,80 fra 20 sedute|casi_simili" and r["risolutore"]["sedute"] == 20
              and r["esito"] is None, r["id"]))
    try:
        previsione("titoli", "X", "x", 1.2, "casi_simili", {})
        fuori = False
    except AssertionError:
        fuori = True
    V.append(("schema: una probabilita' fuori da [0, 1] non entra", fuori, ""))
    return V


if __name__ == "__main__":
    import sys
    ok = True
    for nome, esito, dettaglio in verifiche():
        print(("PASS  " if esito else "FAIL  ") + nome + (f" — {dettaglio}" if dettaglio else ""))
        ok &= bool(esito)
    sys.exit(0 if ok else 1)
