"""Capteurs et icône Windows, via les fonctions officielles du système (ctypes)."""
import ctypes as C, os, subprocess, sys, time, webbrowser, winreg
from ctypes import wintypes as W

u32, k32, s32, wts = (C.WinDLL(n, use_last_error=True) for n in ("user32", "kernel32", "shell32", "wtsapi32"))
LRESULT = C.c_ssize_t
WNDPROC = C.WINFUNCTYPE(LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
NOM = "VeyOutKouran"


class GUID(C.Structure):
    _fields_ = [("a", W.DWORD), ("b", W.WORD), ("c", W.WORD), ("d", C.c_ubyte * 8)]

class WNDCLASS(C.Structure):
    _fields_ = [("style", W.UINT), ("proc", WNDPROC), ("x", C.c_int), ("y", C.c_int), ("inst", W.HINSTANCE),
                ("icon", W.HANDLE), ("cursor", W.HANDLE), ("fond", W.HANDLE), ("menu", W.LPCWSTR), ("nom", W.LPCWSTR)]

class ICONE(C.Structure):
    _fields_ = [("taille", W.DWORD), ("hwnd", W.HWND), ("id", W.UINT), ("flags", W.UINT), ("msg", W.UINT),
                ("icon", W.HANDLE), ("bulle", W.WCHAR * 128), ("etat", W.DWORD), ("masque", W.DWORD),
                ("info", W.WCHAR * 256), ("version", W.UINT), ("titre", W.WCHAR * 64), ("iflags", W.DWORD),
                ("guid", GUID), ("ballon", W.HANDLE)]

class ALIM(C.Structure):
    _fields_ = [("guid", GUID), ("n", W.DWORD), ("valeur", W.DWORD)]

class SAISIE(C.Structure):
    _fields_ = [("n", W.UINT), ("t", W.DWORD)]


def sig(f, res, *args):
    f.restype, f.argtypes = res, args

sig(u32.DefWindowProcW, LRESULT, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
sig(u32.CreateWindowExW, W.HWND, W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, C.c_int, C.c_int, C.c_int, C.c_int,
    W.HWND, W.HANDLE, W.HINSTANCE, W.LPVOID)
sig(u32.LoadImageW, W.HANDLE, W.HINSTANCE, W.LPCWSTR, W.UINT, C.c_int, C.c_int, W.UINT)
sig(u32.CreatePopupMenu, W.HANDLE)
sig(u32.AppendMenuW, W.BOOL, W.HANDLE, W.UINT, C.c_size_t, W.LPCWSTR)
sig(u32.SetMenuDefaultItem, W.BOOL, W.HANDLE, W.UINT, W.UINT)
sig(u32.TrackPopupMenu, C.c_int, W.HANDLE, W.UINT, C.c_int, C.c_int, C.c_int, W.HWND, W.LPVOID)
sig(u32.DestroyMenu, W.BOOL, W.HANDLE)
sig(u32.SetForegroundWindow, W.BOOL, W.HWND)
sig(u32.PostMessageW, W.BOOL, W.HWND, W.UINT, W.WPARAM, W.LPARAM)
sig(u32.DestroyWindow, W.BOOL, W.HWND)
sig(u32.SetTimer, C.c_size_t, W.HWND, C.c_size_t, W.UINT, W.LPVOID)
sig(u32.RegisterPowerSettingNotification, W.HANDLE, W.HANDLE, C.POINTER(GUID), W.DWORD)
sig(u32.FindWindowW, W.HWND, W.LPCWSTR, W.LPCWSTR)
sig(u32.GetMessageW, C.c_int, C.POINTER(W.MSG), W.HWND, W.UINT, W.UINT)
sig(u32.DispatchMessageW, LRESULT, C.POINTER(W.MSG))
sig(wts.WTSRegisterSessionNotification, W.BOOL, W.HWND, W.DWORD)
sig(s32.Shell_NotifyIconW, W.BOOL, W.DWORD, C.POINTER(ICONE))
sig(k32.GetModuleHandleW, W.HMODULE, W.LPCWSTR)
sig(k32.GetCurrentProcess, W.HANDLE)
sig(k32.SetPriorityClass, W.BOOL, W.HANDLE, W.DWORD)
sig(k32.CreateMutexW, W.HANDLE, W.LPVOID, W.BOOL, W.LPCWSTR)
sig(k32.GetTickCount64, C.c_ulonglong)
sig(k32.QueryUnbiasedInterruptTime, W.BOOL, C.POINTER(C.c_ulonglong))
sig(k32.GetSystemTimes, W.BOOL, *[C.POINTER(C.c_ulonglong)] * 3)


class Nvidia:
    """Puissance réelle de la carte, lue dans le pilote NVIDIA déjà installé."""
    def __init__(self):
        self.lib, self.cartes, self.essai = None, [], -1e9

    def watts(self):
        if not self.cartes:
            if time.monotonic() - self.essai < 60:
                return None
            self.essai = time.monotonic()
            self._ouvrir()
        total, v = 0.0, C.c_uint()
        for h in self.cartes:
            if self.lib.nvmlDeviceGetPowerUsage(h, C.byref(v)):
                self.cartes = []  # pilote mis à jour ou redémarré : nouvel essai plus tard
                self.lib.nvmlShutdown()
                return None
            total += v.value / 1000
        return total if self.cartes else None

    def _ouvrir(self):
        try:
            self.lib = self.lib or C.CDLL(os.path.join(os.environ["SystemRoot"], "System32", "nvml.dll"))
        except OSError:
            return
        if self.lib.nvmlInit_v2():
            return
        n = C.c_uint()
        self.lib.nvmlDeviceGetCount_v2(C.byref(n))
        for i in range(n.value):
            h = C.c_void_p()
            if not self.lib.nvmlDeviceGetHandleByIndex_v2(i, C.byref(h)):
                self.cartes.append(h)


class Capteurs:
    def __init__(self):
        self.nvidia, self.verrouille, self.ecran_allume = Nvidia(), False, True
        self.temps = self._temps()

    def _temps(self):
        a, b, c = (C.c_ulonglong() for _ in range(3))
        k32.GetSystemTimes(C.byref(a), C.byref(b), C.byref(c))
        return a.value, b.value + c.value

    def horloges(self):
        v = C.c_ulonglong()
        k32.QueryUnbiasedInterruptTime(C.byref(v))
        return v.value / 1e7, k32.GetTickCount64() / 1000

    def mesurer(self):
        libre, total = self._temps()
        dl, dt = libre - self.temps[0], total - self.temps[1]
        self.temps = (libre, total)
        s = SAISIE(C.sizeof(SAISIE))
        u32.GetLastInputInfo(C.byref(s))
        return {"charge": 1 - dl / dt if dt > 0 else 0.0, "gpu": self.nvidia.watts(),
                "inactif_s": ((k32.GetTickCount64() - s.t) & 0xFFFFFFFF) / 1000,
                "verrouille": self.verrouille, "ecran_allume": self.ecran_allume,
                "nb_ecrans": max(1, u32.GetSystemMetrics(80))}


class ETAT_ALIM(C.Structure):
    _fields_ = [("secteur", C.c_ubyte), ("batterie", C.c_ubyte), ("pct", C.c_ubyte), ("sys", C.c_ubyte),
                ("reste", W.DWORD), ("plein", W.DWORD)]


def machine():
    """Fixe ou portable, et nom du processeur : sert seulement à choisir les valeurs de départ."""
    a = ETAT_ALIM()
    portable = bool(k32.GetSystemPowerStatus(C.byref(a))) and not a.batterie & 128
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
            cpu = winreg.QueryValueEx(k, "ProcessorNameString")[0].strip()
    except OSError:
        cpu = ""
    return {"type_pc": "portable" if portable else "fixe", "cpu": cpu}


class Demarrage:
    """Lancement avec Windows, pour cet utilisateur seulement."""
    CLE = r"Software\Microsoft\Windows\CurrentVersion\Run"

    def __init__(self, script):
        py = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        self.commande = f'"{py}" "{script}" --discret'

    def lire(self):
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.CLE) as k:
                return winreg.QueryValueEx(k, NOM)[0] == self.commande
        except OSError:
            return False

    def ecrire(self, actif):
        if actif == self.lire():
            return
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self.CLE) as k:
            if actif:
                winreg.SetValueEx(k, NOM, 0, winreg.REG_SZ, self.commande)
            else:
                try:
                    winreg.DeleteValue(k, NOM)
                except FileNotFoundError:
                    pass


def deja_lance():
    global _mutex
    _mutex = k32.CreateMutexW(None, False, "Local\\" + NOM)
    return C.get_last_error() == 183


def montrer_existant():
    for _ in range(20):
        h = u32.FindWindowW(NOM, None)
        if h:
            return u32.PostMessageW(h, 0x8002, 0, 0)
        time.sleep(0.25)


def ouvrir(url):
    for base in ("ProgramFiles(x86)", "ProgramFiles"):
        edge = os.path.join(os.environ.get(base, ""), r"Microsoft\Edge\Application\msedge.exe")
        if os.path.exists(edge):
            subprocess.Popen([edge, f"--app={url}", "--window-size=1240,900"], close_fds=True)
            return
    webbrowser.open(url)


class Icone:
    """Fenêtre invisible : icône près de l'horloge, minuterie, événements de session et d'écran."""
    def __init__(self, capteurs, relever, sauver, url, journal):
        self.c, self.relever, self.sauver, self.url, self.journal = capteurs, relever, sauver, url, journal
        k32.SetPriorityClass(k32.GetCurrentProcess(), 0x4000)  # priorité basse
        self.proc = WNDPROC(self._message)
        inst = k32.GetModuleHandleW(None)
        cl = WNDCLASS(proc=self.proc, inst=inst, nom=NOM)
        if not u32.RegisterClassW(C.byref(cl)):
            raise C.WinError(C.get_last_error())
        self.barre_creee = u32.RegisterWindowMessageW("TaskbarCreated")
        self.hwnd = u32.CreateWindowExW(0, NOM, NOM, 0, 0, 0, 0, 0, None, None, inst, None)
        if not self.hwnd:
            raise C.WinError(C.get_last_error())
        ico = os.path.join(os.path.dirname(os.path.abspath(__file__)), "eclair-euro.ico")
        self.icone = ICONE(taille=C.sizeof(ICONE), hwnd=self.hwnd, id=1, flags=7, msg=0x8001,
                           icon=u32.LoadImageW(None, ico, 1, 0, 0, 0x10 | 0x40), bulle="Véy out kouran")
        s32.Shell_NotifyIconW(0, C.byref(self.icone))
        wts.WTSRegisterSessionNotification(self.hwnd, 0)
        ecran = GUID(0x6FE69556, 0x704A, 0x47A0, (C.c_ubyte * 8)(0x8F, 0x24, 0xC2, 0x8D, 0x93, 0x6F, 0xDA, 0x47))
        u32.RegisterPowerSettingNotification(self.hwnd, C.byref(ecran), 0)
        u32.SetTimer(self.hwnd, 1, 5000, None)

    def _message(self, h, m, w, l):
        try:
            if m == 0x113:  # minuterie
                self._releve()
            elif m == 0x8001 and l in (0x202, 0x203):  # clic
                if l == 0x202:
                    ouvrir(self.url)
            elif m == 0x8001 and l == 0x205:
                self._menu()
            elif m == 0x8002:
                ouvrir(self.url)
            elif m == 0x2B1 and w in (7, 8):  # verrouillage / déverrouillage
                self._releve()
                self.c.verrouille = w == 7
            elif m == 0x218:  # alimentation
                if w == 0x8013 and l:
                    allume = C.cast(l, C.POINTER(ALIM)).contents.valeur != 0
                    if allume != self.c.ecran_allume:
                        self._releve()
                        self.c.ecran_allume = allume
                elif w == 4:  # mise en veille
                    self._releve(); self.sauver()
                return 1
            elif m == 0x16 and w:  # arrêt de Windows
                self._releve(); self.sauver()
                return 0
            elif m == self.barre_creee:
                s32.Shell_NotifyIconW(0, C.byref(self.icone))
            elif m == 0x10:  # quitter
                s32.Shell_NotifyIconW(2, C.byref(self.icone))
                u32.DestroyWindow(h)
                return 0
            elif m == 2:
                u32.PostQuitMessage(0)
                return 0
        except Exception:
            self.journal.exception("Erreur pendant le suivi")
        return u32.DefWindowProcW(h, m, w, l)

    def _releve(self):
        d = self.relever()
        if d:
            self.icone.bulle = f"Véy out kouran : environ {d['watts']:.0f} W"
            s32.Shell_NotifyIconW(1, C.byref(self.icone))

    def _menu(self):
        menu = u32.CreatePopupMenu()
        u32.AppendMenuW(menu, 0, 1, "Ouvrir le tableau de bord")
        u32.AppendMenuW(menu, 0x800, 0, None)
        u32.AppendMenuW(menu, 0, 2, "Quitter")
        u32.SetMenuDefaultItem(menu, 1, 0)
        p = W.POINT()
        u32.GetCursorPos(C.byref(p))
        u32.SetForegroundWindow(self.hwnd)
        choix = u32.TrackPopupMenu(menu, 0x100 | 0x80, p.x, p.y, 0, self.hwnd, None)
        u32.DestroyMenu(menu)
        if choix == 1:
            ouvrir(self.url)
        elif choix == 2:
            self.quitter()

    def quitter(self):
        u32.PostMessageW(self.hwnd, 0x10, 0, 0)

    def boucle(self):
        msg = W.MSG()
        while u32.GetMessageW(C.byref(msg), None, 0, 0) > 0:
            u32.DispatchMessageW(C.byref(msg))
