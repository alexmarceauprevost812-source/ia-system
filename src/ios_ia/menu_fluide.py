"""Menu fluide d'ios-ia : icônes à gauche et écriture lettre par lettre.

Remplace les menus Tk natifs du bouton « ＋ » (Ajouter des fichiers, Mon espace,
Connexions). Tout est dessiné au Canvas : pas d'image à fournir, pas de Pillow.

Un menu se décrit par une liste d'entrées (voir ``commande``, ``cascade``,
``separateur``, ``titre``). La même liste peut aussi devenir un ``tk.Menu`` classique
avec ``vers_menu_tk`` (utile pour les menus qui restent natifs).
"""

from __future__ import annotations

from typing import Callable, Iterable, Union

try:
    import tkinter as tk
    from tkinter import font as tkfont
except ImportError:  # Python minimal : le module reste importable.
    tk = None
    tkfont = None


# --- Description des entrées ------------------------------------------------------

def commande(label: str, action: Callable[[], None], icone: str = "", actif: bool = True) -> dict:
    return {"type": "commande", "label": label, "action": action, "icone": icone, "actif": actif}


def cascade(label: str, entrees: Union[list, Callable[[], list]], icone: str = "") -> dict:
    """``entrees`` peut être une liste ou une fonction qui la fabrique au survol."""

    return {"type": "cascade", "label": label, "entrees": entrees, "icone": icone, "actif": True}


def separateur() -> dict:
    return {"type": "separateur"}


def titre(label: str) -> dict:
    return {"type": "titre", "label": label}


def _liste(entrees) -> list:
    return list(entrees() if callable(entrees) else entrees)


def vers_menu_tk(parent, entrees: Iterable[dict], couleurs: dict):
    """Fabrique un ``tk.Menu`` natif à partir des mêmes entrées."""

    menu = tk.Menu(parent, tearoff=0, bg=couleurs["surface"], fg=couleurs["text"],
                   activebackground=couleurs["accent"], activeforeground="#160B02")
    for entree in _liste(entrees):
        genre = entree["type"]
        if genre == "separateur":
            menu.add_separator()
        elif genre == "titre":
            menu.add_command(label=entree["label"], state="disabled")
        elif genre == "cascade":
            menu.add_cascade(label=entree["label"], menu=vers_menu_tk(menu, entree["entrees"], couleurs))
        else:
            menu.add_command(label=entree["label"], command=entree["action"],
                             state="normal" if entree.get("actif", True) else "disabled")
    return menu


# --- Icônes dessinées (18 × 18) ---------------------------------------------------

def dessiner_icone(canvas, nom: str, x: float, y: float, couleur: str, tag: str, taille: float = 18) -> None:
    """Dessine l'icône ``nom`` centrée sur (x, y)."""

    s = taille / 18.0

    def P(px, py):
        return x + (px - 9) * s, y + (py - 9) * s

    def ligne(*points, largeur=1.6, **options):
        coords = []
        for px, py in points:
            coords.extend(P(px, py))
        canvas.create_line(*coords, fill=couleur, width=largeur * s, capstyle="round",
                           joinstyle="round", tags=tag, **options)

    def forme(*points, plein=False, largeur=1.6):
        coords = []
        for px, py in points:
            coords.extend(P(px, py))
        canvas.create_polygon(*coords, outline=couleur, fill=couleur if plein else "",
                              width=largeur * s, joinstyle="round", tags=tag)

    def rond(cx, cy, r, plein=False, largeur=1.6):
        x0, y0 = P(cx - r, cy - r)
        x1, y1 = P(cx + r, cy + r)
        canvas.create_oval(x0, y0, x1, y1, outline=couleur, fill=couleur if plein else "",
                           width=largeur * s, tags=tag)

    def arc(cx, cy, r, debut, etendue, largeur=1.6):
        x0, y0 = P(cx - r, cy - r)
        x1, y1 = P(cx + r, cy + r)
        canvas.create_arc(x0, y0, x1, y1, start=debut, extent=etendue, style="arc",
                          outline=couleur, width=largeur * s, tags=tag)

    if nom == "fichiers":  # page cornée avec un petit +
        forme((3, 1.5), (10.5, 1.5), (14.5, 5.5), (14.5, 16.5), (3, 16.5))
        ligne((10.5, 1.5), (10.5, 5.5), (14.5, 5.5))
        ligne((8.75, 8), (8.75, 14))
        ligne((5.75, 11), (11.75, 11))
    elif nom == "espace":  # dossier
        forme((1.5, 4), (7, 4), (8.5, 6), (16.5, 6), (16.5, 15), (1.5, 15))
        ligne((1.5, 8.5), (16.5, 8.5))
    elif nom == "connexions":  # prise électrique
        ligne((6.5, 1.5), (6.5, 5))
        ligne((11.5, 1.5), (11.5, 5))
        forme((4, 5), (14, 5), (14, 8.5), (11, 12), (7, 12), (4, 8.5))
        ligne((9, 12), (9, 14.5), (12.5, 16.5))
    elif nom == "plus":
        rond(9, 9, 7.2)
        ligne((9, 5.5), (9, 12.5))
        ligne((5.5, 9), (12.5, 9))
    elif nom == "image":
        forme((1.5, 3), (16.5, 3), (16.5, 15), (1.5, 15))
        rond(6, 7, 1.4, plein=True)
        ligne((2, 14), (7, 9.5), (10, 12), (12.5, 10), (16, 13.5))
    elif nom == "video":
        forme((1.5, 3), (16.5, 3), (16.5, 15), (1.5, 15))
        forme((7.2, 6.3), (12.2, 9), (7.2, 11.7), plein=True, largeur=1)
    elif nom == "musique":
        ligne((7, 13.5), (7, 3), (15, 1.8), (15, 12))
        rond(5, 13.5, 2.2, plein=True)
        rond(13, 12, 2.2, plein=True)
    elif nom == "document":
        forme((3, 1.5), (10.5, 1.5), (14.5, 5.5), (14.5, 16.5), (3, 16.5))
        ligne((10.5, 1.5), (10.5, 5.5), (14.5, 5.5))
        ligne((5.8, 9), (11.8, 9))
        ligne((5.8, 12), (11.8, 12))
    elif nom == "eclair":
        forme((10.5, 1.5), (4, 10), (8.5, 10), (7, 16.5), (14, 7.5), (9.5, 7.5), plein=True, largeur=1)
    elif nom == "retirer":  # corbeille
        ligne((2.5, 4.5), (15.5, 4.5))
        ligne((7, 4.5), (7, 2.2), (11, 2.2), (11, 4.5))
        forme((4.2, 4.5), (13.8, 4.5), (12.8, 16.2), (5.2, 16.2))
        ligne((7.6, 7.5), (7.8, 13.2))
        ligne((10.4, 7.5), (10.2, 13.2))
    elif nom == "ouvrir":  # flèche qui sort d'une boîte
        ligne((7, 3), (3, 3), (3, 15), (15, 15), (15, 11))
        ligne((9, 9), (15.5, 2.5))
        ligne((10.5, 2.5), (15.5, 2.5), (15.5, 7.5))
    elif nom == "joindre":  # trombone
        ligne((12, 6), (12, 13))
        arc(9.5, 13, 2.5, 180, 180)
        ligne((7, 13), (7, 4.5))
        arc(10, 4.5, 3, 0, 180)
        ligne((13, 4.5), (13, 6))
    elif nom == "fond":  # écran
        forme((1.5, 2.5), (16.5, 2.5), (16.5, 12.5), (1.5, 12.5))
        ligne((9, 12.5), (9, 15.5))
        ligne((5.5, 15.8), (12.5, 15.8))
        ligne((3.5, 11), (7.5, 7), (10, 9.5), (12, 7.5), (15, 10.5), largeur=1.2)
    elif nom == "debrancher":
        ligne((6.5, 1.5), (6.5, 5))
        ligne((11.5, 1.5), (11.5, 5))
        forme((4, 5), (14, 5), (14, 8.5), (11, 12), (7, 12), (4, 8.5))
        ligne((2, 16), (16, 2), largeur=1.8)
    else:  # point par défaut
        rond(9, 9, 2.4, plein=True)


ICONES_PAR_GENRE = {"image": "image", "vidéo": "video", "musique": "musique", "document": "document"}


# --- Le menu ----------------------------------------------------------------------

class MenuFluide:
    """Menu flottant dessiné : icônes à gauche, survol orange, texte qui s'écrit."""

    HAUTEUR_LIGNE = 34
    HAUTEUR_SEPARATEUR = 11
    HAUTEUR_TITRE = 26
    MARGE = 6
    ICONE_X = 22          # centre de l'icône
    TEXTE_X = 44          # début du texte
    PAS_MS = 16           # une image d'animation (≈ 60 i/s)
    LETTRES_PAR_PAS = 2   # vitesse de l'écriture
    DECALAGE_LIGNE = 3    # chaque ligne commence un peu après la précédente (en pas)
    DELAI_CASCADE_MS = 140

    def __init__(self, root, entrees, couleurs: dict, police: str = "Segoe UI",
                 parent: "MenuFluide | None" = None, animer: bool = True):
        self.root = root
        self.couleurs = couleurs
        self.police_nom = police
        self.parent = parent
        self.animer = animer
        self.entrees = _liste(entrees)
        self.fenetre = None
        self.canvas = None
        self.lignes: list[dict] = []
        self.survol: int | None = None
        self.enfant: "MenuFluide | None" = None
        self._attente_cascade = None
        self._animation = None
        self._pas = 0
        self.ferme = False

    # ---- ouverture ---------------------------------------------------------------

    def ouvrir(self, x: int, y: int, ancre_gauche: int | None = None) -> None:
        """Ouvre le menu près de (x, y). ``ancre_gauche`` : bord gauche du parent (cascade)."""

        c = self.couleurs
        maitre = self.parent.fenetre if self.parent else self.root
        self.fenetre = tk.Toplevel(maitre)
        self.fenetre.withdraw()
        self.fenetre.overrideredirect(True)
        try:
            self.fenetre.attributes("-topmost", True)
        except tk.TclError:
            pass
        self.fenetre.configure(bg=c["accent"])
        self.police = tkfont.Font(family=self.police_nom, size=10)
        self.police_titre = tkfont.Font(family=self.police_nom, size=8, weight="bold")

        largeur_texte = 0
        for entree in self.entrees:
            if entree["type"] in ("commande", "cascade"):
                largeur_texte = max(largeur_texte, self.police.measure(entree["label"]))
            elif entree["type"] == "titre":
                largeur_texte = max(largeur_texte, self.police_titre.measure(entree["label"].upper()))
        largeur = max(200, self.TEXTE_X + largeur_texte + 40)
        hauteur = self.MARGE * 2 + sum(self._hauteur(e) for e in self.entrees)

        self.canvas = tk.Canvas(self.fenetre, width=largeur, height=hauteur, bg=c["surface"],
                                highlightthickness=0, bd=0)
        self.canvas.pack(padx=1, pady=1)
        self.largeur, self.hauteur = largeur + 2, hauteur + 2
        self._dessiner()

        # Position : reste dans l'écran ; s'ouvre vers le haut près de la barre des tâches.
        ecran_l = self.root.winfo_screenwidth()
        ecran_h = self.root.winfo_screenheight()
        if x + self.largeur > ecran_l - 4:
            x = (ancre_gauche - self.largeur + 4) if ancre_gauche is not None else ecran_l - self.largeur - 4
        if y + self.hauteur > ecran_h - 48:
            y = max(4, (y - self.hauteur) if self.parent is None else ecran_h - 48 - self.hauteur)
        self.fenetre.geometry(f"{self.largeur}x{self.hauteur}+{max(0, x)}+{max(0, y)}")
        self.fenetre.deiconify()
        self.fenetre.lift()

        self.canvas.bind("<Motion>", self._mouvement)
        self.canvas.bind("<Leave>", self._sortie)
        self.canvas.bind("<ButtonRelease-1>", self._clic)
        if self.parent is None:
            self.fenetre.bind("<ButtonPress>", self._clic_dehors, add="+")
            self.fenetre.bind("<Escape>", lambda _e: self.fermer_tout())
            self.fenetre.bind("<Up>", lambda _e: self._clavier(-1))
            self.fenetre.bind("<Down>", lambda _e: self._clavier(1))
            self.fenetre.bind("<Return>", lambda _e: self._clavier_valider())
            self.fenetre.bind("<Right>", lambda _e: self._clavier_valider(cascade_seulement=True))
            self.fenetre.bind("<Left>", lambda _e: self._clavier_gauche())
            self.root.after(15, self._prendre_souris)
        self._demarrer_animation()

    def _prendre_souris(self) -> None:
        if self.ferme:
            return
        try:
            self.fenetre.focus_force()
            self.fenetre.grab_set()
        except tk.TclError:
            self.root.after(30, self._prendre_souris)

    def _hauteur(self, entree: dict) -> int:
        return {"separateur": self.HAUTEUR_SEPARATEUR, "titre": self.HAUTEUR_TITRE}.get(
            entree["type"], self.HAUTEUR_LIGNE)

    def _dessiner(self) -> None:
        c, cv = self.couleurs, self.canvas
        y = self.MARGE
        largeur = int(cv["width"])
        for index, entree in enumerate(self.entrees):
            h = self._hauteur(entree)
            ligne = {"entree": entree, "y0": y, "y1": y + h, "texte_id": None, "fond_id": None,
                     "visible": 0, "tag": f"ligne{index}", "icone_tag": f"icone{index}"}
            genre = entree["type"]
            if genre == "separateur":
                cv.create_line(14, y + h / 2, largeur - 14, y + h / 2, fill=c["border"])
            elif genre == "titre":
                ligne["texte_id"] = cv.create_text(16, y + h / 2 + 2, anchor="w", text="",
                                                   fill=c["muted"], font=self.police_titre)
                ligne["complet"] = entree["label"].upper()
            else:
                ligne["fond_id"] = cv.create_rectangle(4, y + 2, largeur - 4, y + h - 2, outline="",
                                                       fill="", tags=ligne["tag"])
                couleur_texte = c["text"] if entree.get("actif", True) else c["muted"]
                ligne["texte_id"] = cv.create_text(self.TEXTE_X, y + h / 2, anchor="w", text="",
                                                   fill=couleur_texte, font=self.police)
                ligne["complet"] = entree["label"]
                ligne["icone_couleur"] = c["accent"] if entree.get("actif", True) else c["muted"]
                if genre == "cascade":
                    ligne["fleche_id"] = cv.create_text(largeur - 16, y + h / 2, text="›",
                                                        fill=c["muted"], font=(self.police_nom, 13))
            self.lignes.append(ligne)
            y += h

    # ---- animation : icônes qui apparaissent, texte lettre par lettre --------------

    def _demarrer_animation(self) -> None:
        if not self.animer:
            for index, ligne in enumerate(self.lignes):
                if ligne.get("texte_id"):
                    ligne["visible"] = len(ligne["complet"])
                    self.canvas.itemconfigure(ligne["texte_id"], text=ligne["complet"])
                self._dessiner_icone(index, 1.0)
            return
        self._pas = 0
        self._tic()

    def _tic(self) -> None:
        if self.ferme:
            return
        fini = True
        rang = 0
        for index, ligne in enumerate(self.lignes):
            if not ligne.get("texte_id"):
                continue
            debut = rang * self.DECALAGE_LIGNE
            rang += 1
            pas_ligne = self._pas - debut
            if pas_ligne < 0:
                fini = False
                continue
            # Icône : grossit doucement de 40 % à 100 % en 8 pas (effet « pop »).
            if ligne["entree"]["type"] != "titre":
                t = min(1.0, pas_ligne / 8)
                echelle = 0.4 + 0.6 * (1 - (1 - t) ** 3) + 0.12 * (t < 1) * t
                self._dessiner_icone(index, min(echelle, 1.12) if t < 1 else 1.0)
            total = len(ligne["complet"])
            visible = min(total, pas_ligne * self.LETTRES_PAR_PAS)
            if visible != ligne["visible"]:
                ligne["visible"] = visible
                curseur = "▍" if visible < total else ""
                self.canvas.itemconfigure(ligne["texte_id"], text=ligne["complet"][:visible] + curseur)
            if visible < total or pas_ligne < 8:
                fini = False
        self._pas += 1
        if not fini:
            self._animation = self.root.after(self.PAS_MS, self._tic)
        else:
            self._animation = None

    def _dessiner_icone(self, index: int, echelle: float) -> None:
        ligne = self.lignes[index]
        entree = ligne["entree"]
        if entree["type"] not in ("commande", "cascade"):
            return
        self.canvas.delete(ligne["icone_tag"])
        couleur = "#160B02" if self.survol == index else ligne["icone_couleur"]
        ligne["echelle"] = echelle
        dessiner_icone(self.canvas, entree.get("icone") or "", self.ICONE_X,
                       (ligne["y0"] + ligne["y1"]) / 2, couleur, ligne["icone_tag"], 18 * echelle)

    # ---- survol et clics -----------------------------------------------------------

    def _ligne_a(self, y: float) -> int | None:
        for index, ligne in enumerate(self.lignes):
            if ligne["y0"] <= y < ligne["y1"] and ligne["entree"]["type"] in ("commande", "cascade"):
                return index
        return None

    def _mouvement(self, event) -> None:
        self._surligner(self._ligne_a(event.y))

    def _sortie(self, _event) -> None:
        # On garde la cascade ouverte quand la souris va vers le sous-menu.
        if self.enfant is None:
            self._surligner(None)

    def _surligner(self, index: int | None) -> None:
        if index == self.survol:
            return
        c, cv = self.couleurs, self.canvas
        ancien, self.survol = self.survol, index
        if ancien is not None:
            l = self.lignes[ancien]
            cv.itemconfigure(l["fond_id"], fill="")
            actif = l["entree"].get("actif", True)
            cv.itemconfigure(l["texte_id"], fill=c["text"] if actif else c["muted"])
            if l.get("fleche_id"):
                cv.itemconfigure(l["fleche_id"], fill=c["muted"])
            self._dessiner_icone(ancien, l.get("echelle", 1.0))
        if self._attente_cascade:
            self.root.after_cancel(self._attente_cascade)
            self._attente_cascade = None
        if index is not None:
            l = self.lignes[index]
            if l["entree"].get("actif", True):
                cv.itemconfigure(l["fond_id"], fill=c["accent"])
                cv.itemconfigure(l["texte_id"], fill="#160B02")
                if l.get("fleche_id"):
                    cv.itemconfigure(l["fleche_id"], fill="#160B02")
                self._dessiner_icone(index, l.get("echelle", 1.0))
            if l["entree"]["type"] == "cascade":
                self._attente_cascade = self.root.after(self.DELAI_CASCADE_MS,
                                                        lambda i=index: self._ouvrir_cascade(i))
                return
        if self.enfant is not None and index is not None:
            self.enfant.fermer()
            self.enfant = None

    def _ouvrir_cascade(self, index: int) -> None:
        self._attente_cascade = None
        if self.ferme or self.survol != index:
            return
        if self.enfant is not None:
            if self.enfant.index_parent == index:
                return
            self.enfant.fermer()
        ligne = self.lignes[index]
        enfant = MenuFluide(self.root, ligne["entree"]["entrees"], self.couleurs, self.police_nom,
                            parent=self, animer=self.animer)
        enfant.index_parent = index
        self.enfant = enfant
        x = self.fenetre.winfo_rootx() + self.largeur - 3
        y = self.fenetre.winfo_rooty() + ligne["y0"] - self.MARGE
        enfant.ouvrir(x, y, ancre_gauche=self.fenetre.winfo_rootx())

    def _clic(self, event) -> None:
        index = self._ligne_a(event.y)
        if index is None:
            return
        entree = self.lignes[index]["entree"]
        if not entree.get("actif", True):
            return
        if entree["type"] == "cascade":
            self._ouvrir_cascade(index) if self.survol == index else self._surligner(index)
            return
        action = entree["action"]
        racine = self.racine()
        racine.fermer_tout()
        self.root.after(10, action)  # après la fermeture : les fenêtres de fichiers s'ouvrent bien

    def _clic_dehors(self, event) -> None:
        for menu in self.racine().chaine():
            f = menu.fenetre
            if f is None:
                continue
            x0, y0 = f.winfo_rootx(), f.winfo_rooty()
            if x0 <= event.x_root < x0 + menu.largeur and y0 <= event.y_root < y0 + menu.hauteur:
                return
        self.fermer_tout()

    # ---- clavier -------------------------------------------------------------------

    def _menu_actif(self) -> "MenuFluide":
        menu = self.racine()
        while menu.enfant is not None and menu.enfant.survol is not None:
            menu = menu.enfant
        return menu

    def _clavier(self, sens: int) -> None:
        menu = self._menu_actif()
        choix = [i for i, l in enumerate(menu.lignes)
                 if l["entree"]["type"] in ("commande", "cascade") and l["entree"].get("actif", True)]
        if not choix:
            return
        if menu.survol not in choix:
            menu._surligner(choix[0] if sens > 0 else choix[-1])
        else:
            menu._surligner(choix[(choix.index(menu.survol) + sens) % len(choix)])

    def _clavier_valider(self, cascade_seulement: bool = False) -> None:
        menu = self._menu_actif()
        if menu.survol is None:
            return
        entree = menu.lignes[menu.survol]["entree"]
        if entree["type"] == "cascade":
            menu._ouvrir_cascade(menu.survol)
            if menu.enfant is not None:
                menu.enfant._clavier_premier()
        elif not cascade_seulement:
            action = entree["action"]
            self.fermer_tout()
            self.root.after(10, action)

    def _clavier_premier(self) -> None:
        self.root.after(1, lambda: self.racine()._clavier(1))

    def _clavier_gauche(self) -> None:
        menu = self._menu_actif()
        if menu.parent is not None:
            menu.parent.enfant = None
            menu.fermer()

    # ---- fermeture -----------------------------------------------------------------

    def racine(self) -> "MenuFluide":
        menu = self
        while menu.parent is not None:
            menu = menu.parent
        return menu

    def chaine(self) -> list["MenuFluide"]:
        menus, menu = [], self
        while menu is not None:
            menus.append(menu)
            menu = menu.enfant
        return menus

    def fermer(self) -> None:
        if self.ferme:
            return
        self.ferme = True
        if self.enfant is not None:
            self.enfant.fermer()
            self.enfant = None
        for attente in (self._animation, self._attente_cascade):
            if attente:
                try:
                    self.root.after_cancel(attente)
                except tk.TclError:
                    pass
        if self.fenetre is not None:
            try:
                if self.parent is None:
                    self.fenetre.grab_release()
                self.fenetre.destroy()
            except tk.TclError:
                pass

    def fermer_tout(self) -> None:
        self.racine().fermer()
