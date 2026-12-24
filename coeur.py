"""Calcul du coût et stockage compact. Aucune dépendance à Windows ici."""
import json, os, re, shutil, sqlite3, threading, time
from datetime import date, datetime, timedelta

ETATS = ["utilisation", "inactif", "verrouille", "ecran_eteint", "veille"]
COMPOSANTS = ["cpu", "gpu", "reste", "ecran"]
JOURS_DETAIL_HORAIRE = 90
PAS = 300  # découpage des longues durées, en secondes

VERSION = "1.1.0"

DEFAUTS = {
    "pret": False,  # premier réglage fait
    "sombre": False,
    "offre": "edf-bleu", "maj_auto": True,
    "tarif": "base", "prix_base": 0.2001, "prix_hp": 0.2142, "prix_hc": 0.1589,
    "plages_hc": "22:00-06:00",
    "cpu_repos": 24.0, "cpu_max": 76.0, "gpu_defaut": 15.0, "reste": 25.0,
    "rendement": 88.0, "ecran": 25.0, "veille": 3.0,
    "minutes_inactif": 5.0, "correction": 100.0,
}
BORNES = {
    "prix_base": (0, 5), "prix_hp": (0, 5), "prix_hc": (0, 5),
    "cpu_repos": (0, 500), "cpu_max": (1, 1000), "gpu_defaut": (0, 1000),
    "reste": (0, 500), "rendement": (50, 100), "ecran": (0, 500),
    "veille": (0, 100), "minutes_inactif": (1, 240), "correction": (30, 300),
}


def profil(type_pc, cpu=""):
    """Valeurs de départ, en watts, selon le type de PC et le nom du processeur. Ordres de grandeur, réglables."""
    if type_pc == "portable":
        puissant = re.search(r"\d(H|HX|HS|HK)\b", cpu)
        return {"cpu_repos": 4.0, "cpu_max": 60.0 if puissant else 25.0, "gpu_defaut": 2.0,
                "reste": 6.0, "ecran": 6.0, "veille": 1.0}
    if "5700X" in cpu:
        maxi = 76.0
    else:
        maxi = 140.0 if re.search(r"\d(K|KF|KS|X|X3D|XT)\b", cpu) else 80.0
    return {"cpu_repos": 24.0, "cpu_max": maxi, "gpu_defaut": 15.0, "reste": 25.0, "ecran": 25.0, "veille": 3.0}


def lire_plages(texte):
    """'22:30-06:30, 12:00-14:00' -> [(1350, 390), (720, 840)] en minutes."""
    plages = []
    for bloc in filter(None, (b.strip() for b in texte.split(","))):
        m = re.fullmatch(r"(\d{1,2})[:hH](\d{2})\s*-\s*(\d{1,2})[:hH](\d{2})", bloc)
        if not m:
            raise ValueError(f"Plage horaire illisible : {bloc}")
        h1, m1, h2, m2 = map(int, m.groups())
        if h1 > 24 or h2 > 24 or m1 > 59 or m2 > 59:
            raise ValueError(f"Plage horaire impossible : {bloc}")
        plages.append(((h1 * 60 + m1) % 1440, (h2 * 60 + m2) % 1440))
    return plages


def valider(recu, actuels):
    r = dict(actuels)
    if recu.get("type_pc") in ("fixe", "portable"):
        r.update(profil(recu["type_pc"], str(recu.get("cpu", ""))))
    for cle in ("pret", "sombre"):
        if cle in recu:
            r[cle] = bool(recu[cle])
    for cle, (bas, haut) in BORNES.items():
        if cle in recu:
            try:
                v = float(recu[cle])
            except (TypeError, ValueError):
                raise ValueError("Une valeur n'est pas un nombre.")
            if not bas <= v <= haut:
                raise ValueError(f"Valeur hors limites : {v:g} (entre {bas} et {haut}).")
            r[cle] = v
    if "tarif" in recu:
        if recu["tarif"] not in ("base", "hphc"):
            raise ValueError("Tarif inconnu.")
        r["tarif"] = recu["tarif"]
    if "offre" in recu:
        r["offre"] = str(recu["offre"])[:120]
    if "maj_auto" in recu:
        r["maj_auto"] = bool(recu["maj_auto"])
    if "plages_hc" in recu:
        r["plages_hc"] = str(recu["plages_hc"])[:200]
    if r["tarif"] == "hphc" and not lire_plages(r["plages_hc"]):
        raise ValueError("Indique au moins une plage d'heures creuses.")
    if r["cpu_max"] < r["cpu_repos"]:
        raise ValueError("Le maximum du processeur doit dépasser sa valeur au repos.")
    return r


def prix_kwh(ts, r):
    if r["tarif"] == "base":
        return r["prix_base"]
    t = time.localtime(ts)
    m = t.tm_hour * 60 + t.tm_min
    for a, b in lire_plages(r["plages_hc"]):
        if (a <= m < b) if a < b else (m >= a or m < b):
            return r["prix_hc"]
    return r["prix_hp"]


def puissances(charge, gpu, ecrans_allumes, r):
    """Watts à la prise par composant. charge: 0..1 ; gpu: watts mesurés ou None."""
    charge = min(1.0, max(0.0, charge))
    # Un Ryzen monte vite en puissance dès les premiers cœurs : courbe concave.
    cpu = r["cpu_repos"] + (r["cpu_max"] - r["cpu_repos"]) * charge ** 0.55
    k = r["correction"] / 100
    alim = k / (r["rendement"] / 100)  # pertes de l'alimentation
    return [cpu * alim, (r["gpu_defaut"] if gpu is None else gpu) * alim,
            r["reste"] * alim, r["ecran"] * ecrans_allumes * k]


class Stock:
    def __init__(self, dossier, secours=None):
        os.makedirs(dossier, exist_ok=True)
        self.chemin = os.path.join(dossier, "consommation.db")
        self.secours = secours and os.path.join(secours, "consommation-sauvegarde.db")
        self.verrou = threading.RLock()
        self.attente = {}
        self._ouvrir()
        with self.verrou:
            brut = dict(self.db.execute("SELECT cle, valeur FROM reglage"))
        self.reglages = dict(DEFAUTS)
        for k, v in brut.items():
            if k in DEFAUTS:
                self.reglages[k] = json.loads(v)
        self.nouveau = not brut and not self.db.execute("SELECT 1 FROM jour LIMIT 1").fetchone()
        if "pret" not in brut and not self.nouveau:
            self.reglages["pret"] = True  # installation d'avant l'écran d'accueil
        self.entretien()

    def _ouvrir(self):
        if not os.path.exists(self.chemin) and self.secours and os.path.exists(self.secours):
            shutil.copy2(self.secours, self.chemin)
        try:
            self._connecter()
        except sqlite3.DatabaseError:
            self.db.close()
            os.replace(self.chemin, self.chemin + ".abime")
            if self.secours and os.path.exists(self.secours):
                shutil.copy2(self.secours, self.chemin)
            self._connecter()

    def _connecter(self):
        self.db = sqlite3.connect(self.chemin, check_same_thread=False)
        if self.db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise sqlite3.DatabaseError("base abîmée")
        col = ("etat INTEGER, sec REAL, cpu REAL, gpu REAL, reste REAL, ecran REAL, cout REAL")
        self.db.executescript(f"""
            CREATE TABLE IF NOT EXISTS heure (t INTEGER, {col}, PRIMARY KEY (t, etat)) WITHOUT ROWID;
            CREATE TABLE IF NOT EXISTS jour (t TEXT, {col}, PRIMARY KEY (t, etat)) WITHOUT ROWID;
            CREATE TABLE IF NOT EXISTS reglage (cle TEXT PRIMARY KEY, valeur TEXT);""")

    def ajouter(self, debut, fin, etat, watts):
        """Ajoute une durée à puissance constante, répartie sur les bonnes heures."""
        with self.verrou:
            t = debut
            while t < fin:
                suite = min(fin, (int(t) // PAS + 1) * PAS)
                sec = suite - t
                wh = [w * sec / 3600 for w in watts]
                cout = sum(wh) / 1000 * prix_kwh(t, self.reglages)
                ligne = [sec, *wh, cout]
                jour = time.strftime("%Y-%m-%d", time.localtime(t))
                for cle in (("heure", int(t) // 3600 * 3600, etat), ("jour", jour, etat)):
                    a = self.attente.setdefault(cle, [0.0] * 6)
                    for i, v in enumerate(ligne):
                        a[i] += v
                t = suite

    def ecrire(self):
        with self.verrou:
            if not self.attente:
                return
            with self.db:
                for (table, t, etat), v in self.attente.items():
                    self.db.execute(
                        f"INSERT INTO {table} VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(t, etat) DO UPDATE SET "
                        "sec=sec+excluded.sec, cpu=cpu+excluded.cpu, gpu=gpu+excluded.gpu, "
                        "reste=reste+excluded.reste, ecran=ecran+excluded.ecran, cout=cout+excluded.cout",
                        (t, etat, *v))
            self.attente.clear()

    def entretien(self, maintenant=None):
        """Supprime le détail horaire ancien (les totaux par jour restent) et sauvegarde."""
        limite = int((maintenant or time.time()) - JOURS_DETAIL_HORAIRE * 86400)
        with self.verrou:
            self.ecrire()
            with self.db:
                self.db.execute("DELETE FROM heure WHERE t < ?", (limite,))
            if self.secours:
                os.makedirs(os.path.dirname(self.secours), exist_ok=True)
                copie = sqlite3.connect(self.secours)
                try:
                    self.db.backup(copie)
                finally:
                    copie.close()

    def changer_reglages(self, recu):
        with self.verrou:
            self.reglages = valider(recu, self.reglages)
            with self.db:
                self.db.executemany("INSERT OR REPLACE INTO reglage VALUES (?,?)",
                                    [(k, json.dumps(v)) for k, v in self.reglages.items()])

    def fermer(self):
        with self.verrou:
            self.ecrire()
            self.db.close()

    # ---- lecture -------------------------------------------------------
    def periode(self, genre, decalage, auj=None):
        auj = auj or date.today()
        if genre == "jour":
            d1 = auj + timedelta(days=decalage); d2 = d1 + timedelta(days=1)
        elif genre == "semaine":
            d1 = auj - timedelta(days=auj.weekday()) + timedelta(weeks=decalage); d2 = d1 + timedelta(days=7)
        elif genre == "mois":
            n = auj.year * 12 + auj.month - 1 + decalage
            d1 = date(n // 12, n % 12 + 1, 1); d2 = date((n + 1) // 12, (n + 1) % 12 + 1, 1)
        elif genre == "annee":
            d1 = date(auj.year + decalage, 1, 1); d2 = date(d1.year + 1, 1, 1)
        else:
            raise ValueError("Période inconnue.")
        a, b = d1.isoformat(), d2.isoformat()
        somme = "SUM(sec), SUM(cpu+gpu+reste+ecran)/1000, SUM(cout)"
        with self.verrou:
            self.ecrire()
            q = self.db.execute
            etats = q(f"SELECT etat, {somme} FROM jour WHERE t>=? AND t<? GROUP BY etat", (a, b)).fetchall()
            comp = q("SELECT SUM(cpu)/1000, SUM(gpu)/1000, SUM(reste)/1000, SUM(ecran)/1000 "
                     "FROM jour WHERE t>=? AND t<?", (a, b)).fetchone()
            if genre == "jour":
                t1, t2 = (int(datetime(d.year, d.month, d.day).timestamp()) for d in (d1, d2))
                lus = {r[0]: r[1:] for r in q(f"SELECT t, {somme} FROM heure WHERE t>=? AND t<? GROUP BY t", (t1, t2))}
                cles = list(range(t1, t2, 3600))
                noms = [time.strftime("%H", time.localtime(c)) for c in cles]
            elif genre == "annee":
                lus = {r[0]: r[1:] for r in q(f"SELECT substr(t,1,7), {somme} FROM jour WHERE t>=? AND t<? GROUP BY 1", (a, b))}
                cles = noms = [f"{d1.year}-{m:02d}" for m in range(1, 13)]
            else:
                lus = {r[0]: r[1:] for r in q(f"SELECT t, {somme} FROM jour WHERE t>=? AND t<? GROUP BY t", (a, b))}
                cles = noms = [(d1 + timedelta(days=i)).isoformat() for i in range((d2 - d1).days)]
            premier = q("SELECT MIN(t) FROM jour").fetchone()[0]
        barres = [dict(zip(("nom", "sec", "kwh", "cout"), (n, *lus.get(c, (0, 0, 0))))) for c, n in zip(cles, noms)]
        par_etat = {ETATS[e]: {"sec": s, "kwh": k, "cout": c} for e, s, k, c in etats}
        return {"genre": genre, "debut": a, "fin": (d2 - timedelta(days=1)).isoformat(), "barres": barres,
                "etats": par_etat, "composants": dict(zip(COMPOSANTS, (v or 0 for v in comp))),
                "cout": sum(v["cout"] for v in par_etat.values()), "kwh": sum(v["kwh"] for v in par_etat.values()),
                "sec": sum(v["sec"] for v in par_etat.values()),
                "detail_expire": genre == "jour" and bool(par_etat) and not lus,
                "avant": bool(premier and premier < a), "apres": decalage < 0}

    def resume(self, maintenant=None):
        """Coût du jour, du mois, et projections d'après la moyenne des 30 derniers jours."""
        now = maintenant or time.time()
        auj = date.fromtimestamp(now)
        with self.verrou:
            self.ecrire()
            q = lambda s, *p: self.db.execute(s, p).fetchone()[0] or 0
            jour = q("SELECT SUM(cout) FROM jour WHERE t=?", auj.isoformat())
            mois = q("SELECT SUM(cout) FROM jour WHERE t>=?", auj.replace(day=1).isoformat())
            debut = q("SELECT MIN(t) FROM heure")
            depuis = max(debut, int(now - 30 * 86400) // 3600 * 3600)
            recent = q("SELECT SUM(cout) FROM heure WHERE t>=?", depuis)
        jours = (now - depuis) / 86400 if debut else 0
        r = {"jour": jour, "mois": mois, "jours_suivis": jours, "fin_mois": None, "an": None}
        if jours >= 1:
            moyenne = recent / jours
            n = auj.year * 12 + auj.month
            fin = date(n // 12, n % 12 + 1, 1)
            restant = (datetime(fin.year, fin.month, 1).timestamp() - now) / 86400
            r["fin_mois"] = mois + moyenne * restant
            r["an"] = moyenne * 365
        return r


class Suivi:
    """Transforme les relevés des capteurs en durées, états et watts."""
    def __init__(self, stock, capteurs):
        self.stock, self.capteurs = stock, capteurs
        self.direct = None
        self.historique = []
        self.dernier = capteurs.horloges()
        self.ecriture = self.menage = self.dernier[0]

    def relever(self):
        eveil, total = self.capteurs.horloges()  # sans / avec le temps de veille
        dt = eveil - self.dernier[0]
        endormi = (total - self.dernier[1]) - dt
        self.dernier = (eveil, total)
        if dt <= 0 and endormi <= 0:
            return
        now, r = time.time(), self.stock.reglages
        m = self.capteurs.mesurer()
        if endormi > 3:
            self.stock.ajouter(now - dt - endormi, now - dt, 4, [0, 0, r["veille"] * r["correction"] / 100, 0])
        if not m["ecran_allume"]:
            etat = 3
        elif m["verrouille"]:
            etat = 2
        elif m["inactif_s"] >= r["minutes_inactif"] * 60:
            etat = 1
        else:
            etat = 0
        w = puissances(m["charge"], m["gpu"], m["nb_ecrans"] if m["ecran_allume"] else 0, r)
        if dt > 0:
            self.stock.ajouter(now - dt, now, etat, w)
        prix = prix_kwh(now, r)
        self.historique = (self.historique + [round(sum(w), 1)])[-120:]
        self.direct = {"watts": sum(w), "etat": ETATS[etat], "composants": dict(zip(COMPOSANTS, w)),
                       "prix": prix, "euro_heure": sum(w) / 1000 * prix, "gpu_mesure": m["gpu"] is not None,
                       "charge": m["charge"], "historique": self.historique}
        if eveil - self.ecriture >= 120 or endormi > 3:
            self.stock.ecrire(); self.ecriture = eveil
        if eveil - self.menage >= 86400:
            self.stock.entretien(); self.menage = eveil
