"""Relevé des prix de l'électricité sur trois sources publiques, une fois par semaine au plus.
Chaque source est indépendante : si l'une échoue, ses derniers prix connus sont conservés."""
import csv, html, io, json, os, re, threading, time, unicodedata, zlib
from datetime import date, datetime
from urllib.parse import urljoin
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser

ICI = os.path.dirname(os.path.abspath(__file__))
AGENT = "VeyOutKouran/1.0 (usage personnel, un releve par semaine)"
CRE = "https://www.cre.fr/fileadmin/Documents/Open_data/Marches_de_detail/"
SOURCES = {
    "cre": {"nom": "Commission de régulation de l'énergie (CRE)",
            "page": "https://www.data.gouv.fr/datasets/historique-des-tarifs-reglementes-de-vente-delectricite-pour-les-consommateurs-residentiels"},
    "reunion": {"nom": "EDF Réunion",
                "page": "https://reunion.edf.fr/particulier/decouvrir-nos-tarifs-services/tarifs-particuliers"},
    "marche": {"nom": "Hello Watt",
               "page": "https://www.hellowatt.fr/contrat-electricite/fournisseur-electricite-moins-cher"},
}
SEMAINE = 7 * 86400


def lire_web(url):
    racine = "/".join(url.split("/")[:3])
    robots = RobotFileParser()
    robots.parse(urlopen(Request(racine + "/robots.txt", headers={"User-Agent": AGENT}), timeout=20)
                 .read().decode("utf-8", "replace").splitlines())
    if not robots.can_fetch(AGENT, url):
        raise ValueError("ce site n'autorise plus la lecture automatique")
    with urlopen(Request(url, headers={"User-Agent": AGENT}), timeout=30) as r:
        return r.read(5_000_000)


def prix(texte):
    v = float(re.sub(r"[^\d,.]", "", texte).replace(",", "."))
    if not 0.05 <= v <= 0.8:
        raise ValueError(f"prix invraisemblable ({v})")
    return round(v, 4)


def ident(texte):
    t = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")


def tarifs_cre(base_csv, hphc_csv, auj):
    def en_vigueur(brut, kva):
        jour = lambda s: datetime.strptime(s.strip(), "%d/%m/%Y").date()
        for l in csv.DictReader(io.StringIO(brut.decode("utf-8-sig")), delimiter=";"):
            if l["P_SOUSCRITE"].strip() == str(kva) and jour(l["DATE_DEBUT"]) <= auj and (
                    not l["DATE_FIN"].strip() or jour(l["DATE_FIN"]) >= auj):
                return l, jour(l["DATE_DEBUT"]).isoformat()
        raise ValueError("aucun tarif en vigueur trouvé")
    offres = []
    for ident_, kva, nom in (("edf-bleu", 6, "3 à 6 kVA"), ("edf-bleu-9", 9, "9 kVA et plus")):
        (b, effet), (h, _) = en_vigueur(base_csv, kva), en_vigueur(hphc_csv, kva)
        offres.append({"id": ident_, "nom": f"EDF, Tarif Bleu réglementé ({nom})", "reglemente": True, "effet": effet,
                       "base": prix(b["PART_VARIABLE_TTC"]), "hp": prix(h["PART_VARIABLE_HP_TTC"]),
                       "hc": prix(h["PART_VARIABLE_HC_TTC"])})
    return offres


def tarifs_reunion(pdf, effet):
    """Lit les nombres du PDF avec leur position, puis reconstitue les lignes du tableau."""
    mots = []
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", pdf, re.S):
        try:
            flux = zlib.decompressobj().decompress(m[1])
        except zlib.error:
            continue
        for bloc in re.findall(rb"BT(.*?)ET", flux, re.S):
            pos = re.search(rb"([-\d.]+)\s+([-\d.]+)\s+Tm", bloc)
            txt = b"".join(re.findall(rb"\(((?:[^()\\]|\\.)*)\)", bloc)).decode("latin-1").strip()
            if pos and re.fullmatch(r"\d+(,\d\d)?\*{0,2}", txt):
                mots.append((float(pos[1]), float(pos[2]), txt.rstrip("*")))
    prix_lus = [m for m in mots if re.fullmatch(r"\d\d,\d\d", m[2])]
    lignes = []
    for x, y, t in sorted(prix_lus, key=lambda m: -m[1]):
        if lignes and abs(lignes[-1][0] - y) < 4:
            lignes[-1][1].append((x, t))
        else:
            lignes.append((y, [(x, t)]))
    lignes = [[prix(str(float(t.replace(",", ".")) / 100)) for _, t in sorted(l)] for _, l in lignes if len(l) == 3]
    # Attendu : 3, 6, 9... kVA avec Base, Heures pleines, Heures creuses.
    if len(lignes) < 3 or lignes[0] != lignes[1] or any(not hc < base < hp for base, hp, hc in lignes[:3]):
        raise ValueError("la grille PDF a changé de forme")
    return [{"id": i, "nom": f"EDF Réunion, Tarif Bleu ({n})", "reglemente": True, "effet": effet,
             "base": l[0], "hp": l[1], "hc": l[2]}
            for i, n, l in (("edf-reunion", "3 à 6 kVA", lignes[0]), ("edf-reunion-9", "9 kVA et plus", lignes[2]))]


def tarifs_marche(page):
    propre = lambda s: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()
    offres, grilles, fin = {}, {}, 0
    for t in re.finditer(r"<table.*?</table>", page, re.S):
        lignes = [[propre(c) for c in re.findall(r"<t[hd]\b.*?</t[hd]>", l, re.S)]
                  for l in re.findall(r"<tr.*?</tr>", t[0], re.S)]
        avant = re.findall(r"Grille Tarifaire (.+?) / (Base|Heures Creuses)", propre(page[fin:t.start()]))
        fin = t.end()
        entete = lignes[0] if lignes else []
        if "Fournisseur" in entete and any(c.startswith("Prix du kWh") for c in entete):
            for l in lignes[1:]:
                if len(l) == len(entete) and re.fullmatch(r"\d,\d{2,5} ?€", l[-1]) and "réglementé" not in l[1]:
                    i = ident(l[0] + " " + l[1])
                    offres.setdefault(i, {"id": i, "nom": f"{l[0]}, {l[1]}", "base": prix(l[-1])})
        elif avant and any("Tarif HP" in c for c in entete):
            six = next((l for l in lignes if l[0] == "6" and len(l) == 4), None)
            if six:
                grilles[ident(avant[-1][0])] = (prix(six[2]), prix(six[3]))
    for nom, (hp, hc) in grilles.items():
        for i, o in offres.items():
            if nom in i:
                o["hp"], o["hc"] = hp, hc
    if len(offres) < 5:
        raise ValueError("la page du comparateur a changé de forme")
    return sorted(offres.values(), key=lambda o: ident(o["nom"]))


def relever(source, auj=None, lire=lire_web):
    if source == "cre":
        return tarifs_cre(lire(CRE + "Option_Base.csv"),
                          lire(CRE + "Option_HPHC.csv"), auj or date.today())
    if source == "reunion":
        page = lire(SOURCES["reunion"]["page"]).decode("utf-8", "replace")
        m = re.search(r'href="([^"]*residentiel_TTC_Reunion_(\d\d)(\d\d)(\d{4})\.pdf)"', page, re.I)
        if not m:
            raise ValueError("lien vers la grille introuvable")
        return tarifs_reunion(lire(urljoin(SOURCES["reunion"]["page"], m[1])), f"{m[4]}-{m[3]}-{m[2]}")
    return tarifs_marche(lire(SOURCES["marche"]["page"]).decode("utf-8", "replace"))


class Catalogue:
    def __init__(self, dossier, stock, journal=None, lire=lire_web):
        self.chemin = os.path.join(dossier, "tarifs.json")
        self.stock, self.journal, self.lire, self.verrou = stock, journal, lire, threading.Lock()
        for f in (self.chemin, os.path.join(ICI, "tarifs-initiaux.json")):
            try:
                with open(f, encoding="utf-8") as h:
                    self.donnees = json.load(h)
                break
            except (OSError, ValueError):
                self.donnees = {}

    def offre(self, ident_):
        for d in self.donnees.values():
            for o in d["offres"]:
                if o["id"] == ident_:
                    return o

    def vue(self):
        zones = [("France métropolitaine", ("cre", "marche")), ("La Réunion", ("reunion",))]
        r = {"zones": [], "sources": {}}
        for nom, cles in zones:
            r["zones"].append({"nom": nom, "offres": [{**o, "source": c} for c in cles
                                                      for o in self.donnees.get(c, {}).get("offres", [])]})
        for c, s in SOURCES.items():
            d = self.donnees.get(c, {})
            r["sources"][c] = {**s, "releve": d.get("releve"), "erreur": d.get("erreur")}
        return r

    def mettre_a_jour(self, force=False):
        with self.verrou:
            for c in SOURCES:
                ancien = self.donnees.get(c, {"offres": []})
                if not force and time.time() - ancien.get("ts", 0) < SEMAINE:
                    continue
                try:
                    neuf = relever(c, lire=self.lire)
                except Exception as e:  # réseau coupé, page modifiée... : on garde l'existant
                    self.donnees[c] = {**ancien, "erreur": f"Dernier essai échoué : {e}"}
                    if self.journal:
                        self.journal.warning("Tarifs %s : %s", c, e)
                    continue
                choisie = self.stock.reglages["offre"]
                if choisie not in [o["id"] for o in neuf]:  # offre retirée du comparateur
                    neuf += [o for o in ancien["offres"] if o["id"] == choisie]
                self.donnees[c] = {"offres": neuf, "ts": time.time(), "releve": date.today().isoformat()}
                self._appliquer(neuf, choisie)
            tmp = self.chemin + ".tmp"
            with open(tmp, "w", encoding="utf-8") as h:
                json.dump(self.donnees, h, ensure_ascii=False, indent=1)
            os.replace(tmp, self.chemin)

    def _appliquer(self, offres, choisie):
        """Un tarif réglementé change pour tous ses clients ; un contrat de marché signé, non."""
        for o in offres:
            if o["id"] == choisie and o.get("reglemente"):
                self.stock.changer_reglages({"prix_base": o["base"], "prix_hp": o["hp"], "prix_hc": o["hc"]})

    def surveiller(self):
        def boucle():
            time.sleep(60)
            while True:
                if self.stock.reglages["maj_auto"]:
                    try:
                        self.mettre_a_jour()
                    except Exception:
                        self.journal.exception("Mise à jour des tarifs")
                time.sleep(6 * 3600)
        threading.Thread(target=boucle, daemon=True).start()
