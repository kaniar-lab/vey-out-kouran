"""Véy out kouran : coût électrique estimé du PC. Lancer avec pythonw (option --discret : sans ouvrir la fenêtre)."""
import logging, os, sys
from logging.handlers import RotatingFileHandler

sys.dont_write_bytecode = True
import coeur, serveur, tarifs, windows

DOSSIER = os.path.join(os.environ["LOCALAPPDATA"], "VeyOutKouran")
SECOURS = os.path.join(os.environ["APPDATA"], "VeyOutKouran")


def main():
    if windows.deja_lance():
        if "--discret" not in sys.argv:
            windows.montrer_existant()
        return
    os.makedirs(DOSSIER, exist_ok=True)
    journal = logging.getLogger("veyoutkouran")
    journal.addHandler(RotatingFileHandler(os.path.join(DOSSIER, "journal.log"), maxBytes=100_000,
                                           backupCount=1, encoding="utf-8", delay=True))
    try:
        stock = coeur.Stock(DOSSIER, SECOURS)
        machine = windows.machine()
        if stock.nouveau:
            stock.changer_reglages(machine)
        capteurs = windows.Capteurs()
        suivi = coeur.Suivi(stock, capteurs)

        def relever():
            suivi.relever()
            return suivi.direct

        catalogue = tarifs.Catalogue(DOSSIER, stock, journal)
        catalogue.surveiller()
        icone = None
        s = serveur.demarrer(stock, suivi, lambda: icone.quitter(),
                             windows.Demarrage(os.path.abspath(__file__)), catalogue, machine)
        url = f"http://127.0.0.1:{s.server_port}/"
        icone = windows.Icone(capteurs, relever, stock.ecrire, url, journal)
        if "--discret" not in sys.argv:
            windows.ouvrir(url)
        icone.boucle()
        relever()
        stock.fermer()
    except Exception:
        journal.exception("Arrêt imprévu")
        raise


if __name__ == "__main__":
    main()
