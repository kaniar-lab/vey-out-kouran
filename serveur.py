"""Tableau de bord local : accessible seulement depuis ce PC."""
import json, os, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from coeur import VERSION

ICI = os.path.dirname(os.path.abspath(__file__))
LOGOS = {"/logo-ecran.png", "/logo-ecran-nuit.png"}
POLICES = {"/polices/" + f: f for f in os.listdir(os.path.join(ICI, "polices")) if f.endswith(".woff2")}


def demarrer(stock, suivi, quitter, demarrage, catalogue, machine=None, ports=range(47615, 47625)):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def repondre(self, code, corps, genre="application/json"):
            if not isinstance(corps, bytes):
                corps = json.dumps(corps).encode()
            self.send_response(code)
            self.send_header("Content-Type", genre + ("; charset=utf-8" if genre.startswith(("text/", "application/")) else ""))
            self.send_header("Content-Length", str(len(corps)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(corps)

        def hote_ok(self):
            if self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}":
                return True
            self.repondre(403, {"erreur": "Accès refusé."})

        def reglages(self):
            return {**stock.reglages, "demarrage": demarrage.lire(), "version": VERSION, **(machine or {}),
                    "gpu_mesure": bool(suivi.direct and suivi.direct["gpu_mesure"])}

        def do_GET(self):
            if not self.hote_ok():
                return
            u = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            if u.path == "/":
                with open(os.path.join(ICI, "tableau.html"), "rb") as f:
                    page = f.read()
                if stock.reglages["sombre"]:  # dès le premier affichage, sans éclair blanc
                    page = page.replace(b'<html lang="fr">', b'<html lang="fr" data-sombre>', 1)
                self.repondre(200, page, "text/html")
            elif u.path == "/favicon.ico":
                with open(os.path.join(ICI, "eclair-euro.ico"), "rb") as f:
                    self.repondre(200, f.read(), "image/x-icon")
            elif u.path in LOGOS:
                with open(os.path.join(ICI, "logo", u.path[1:]), "rb") as f:
                    self.repondre(200, f.read(), "image/png")
            elif u.path in POLICES:
                with open(os.path.join(ICI, "polices", POLICES[u.path]), "rb") as f:
                    self.repondre(200, f.read(), "font/woff2")
            elif u.path == "/api/tarifs":
                self.repondre(200, catalogue.vue())
            elif u.path == "/api/direct":
                self.repondre(200, suivi.direct)
            elif u.path == "/api/periode":
                try:
                    d = stock.periode(q.get("genre", "jour"), max(-5000, min(0, int(q.get("decalage", 0)))))
                except (ValueError, OverflowError):
                    return self.repondre(400, {"erreur": "Période invalide."})
                o, r = catalogue.offre(stock.reglages["offre"]), stock.reglages
                self.repondre(200, {"periode": d, "resume": stock.resume(), "tarif": {
                    "offre": o["nom"] if o else "Prix saisi à la main", "option": r["tarif"],
                    "base": r["prix_base"], "hp": r["prix_hp"], "hc": r["prix_hc"]}})
            elif u.path == "/api/reglages":
                self.repondre(200, self.reglages())
            else:
                self.repondre(404, {"erreur": "Introuvable."})

        def do_POST(self):
            # L'en-tête maison empêche un site web d'agir sur le programme.
            if not self.hote_ok():
                return
            if self.headers.get("X-Kouran") != "1":
                return self.repondre(403, {"erreur": "Accès refusé."})
            if self.path == "/api/quitter":
                self.repondre(200, {"ok": True})
                quitter()
            elif self.path == "/api/tarifs":
                catalogue.mettre_a_jour(force=True)
                self.repondre(200, catalogue.vue())
            elif self.path == "/api/reglages":
                try:
                    recu = json.loads(self.rfile.read(min(10000, int(self.headers.get("Content-Length", 0)))))
                    if not isinstance(recu, dict):
                        raise ValueError("Réglages illisibles.")
                    if "type_pc" in recu:
                        recu["cpu"] = (machine or {}).get("cpu", "")
                    stock.changer_reglages(recu)
                    if "demarrage" in recu:
                        demarrage.ecrire(bool(recu["demarrage"]))
                except (ValueError, OSError) as e:
                    return self.repondre(400, {"erreur": str(e)})
                self.repondre(200, self.reglages())
            else:
                self.repondre(404, {"erreur": "Introuvable."})

    class S(ThreadingHTTPServer):
        daemon_threads = True
        allow_reuse_address = False

    for port in ports:
        try:
            s = S(("127.0.0.1", port), H)
            break
        except OSError:
            continue
    else:
        raise OSError("Aucun port local disponible.")
    # Réveil toutes les 60 s seulement ; une connexion est servie aussitôt.
    threading.Thread(target=s.serve_forever, args=(60,), daemon=True).start()
    return s
